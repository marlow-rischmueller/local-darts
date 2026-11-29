"""Windows worker containment, including a venv launcher's descendants."""

import ctypes as ct
import threading
from ctypes import wintypes as wt

CREATE_SUSPENDED = 0x00000004
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9


def resume_process(proc) -> None:
    # Popen closes the primary thread handle. Use the process handle, as in the vision Git helper.
    resume = ct.WinDLL("ntdll").NtResumeProcess
    resume.argtypes = (wt.HANDLE,)
    resume.restype = ct.c_long
    if resume(int(proc._handle)) != 0:
        raise RuntimeError("Worker-Prozess konnte nicht fortgesetzt werden")


class _BasicLimit(ct.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ct.c_int64), ("PerJobUserTimeLimit", ct.c_int64),
        ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ct.c_size_t),
        ("MaximumWorkingSetSize", ct.c_size_t), ("ActiveProcessLimit", wt.DWORD),
        ("Affinity", ct.c_size_t), ("PriorityClass", wt.DWORD), ("SchedulingClass", wt.DWORD),
    ]


class _IoCounters(ct.Structure):
    _fields_ = [(name, ct.c_uint64) for name in
                ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                 "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _ExtendedLimit(ct.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimit), ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ct.c_size_t), ("JobMemoryLimit", ct.c_size_t),
        ("PeakProcessMemoryUsed", ct.c_size_t), ("PeakJobMemoryUsed", ct.c_size_t),
    ]


class WindowsWorkerJob:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.argtypes = (ct.c_void_p, wt.LPCWSTR)
        kernel.CreateJobObjectW.restype = wt.HANDLE
        kernel.SetInformationJobObject.argtypes = (wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD)
        kernel.AssignProcessToJobObject.argtypes = (wt.HANDLE, wt.HANDLE)
        kernel.CloseHandle.argtypes = (wt.HANDLE,)
        self._kernel = kernel
        self._handle = kernel.CreateJobObjectW(None, None)
        if not self._handle:
            raise ct.WinError(ct.get_last_error())
        limits = _ExtendedLimit()
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(self._handle, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                              ct.byref(limits), ct.sizeof(limits)):
            error = ct.WinError(ct.get_last_error())
            self.close()
            raise error

    def attach_and_resume(self, proc) -> None:
        self._attach(int(proc._handle))
        resume_process(proc)

    def attach_current_process(self) -> None:
        current_process = self._kernel.GetCurrentProcess
        current_process.restype = wt.HANDLE
        self._attach(current_process())

    def _attach(self, process_handle) -> None:
        if not self._kernel.AssignProcessToJobObject(self._handle, process_handle):
            raise ct.WinError(ct.get_last_error())

    def close(self) -> None:
        with self._lock:
            if self._handle is not None:
                self._kernel.CloseHandle(self._handle)
                self._handle = None
