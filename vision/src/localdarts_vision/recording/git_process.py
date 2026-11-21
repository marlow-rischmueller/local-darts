"""Bounded offline Git queries; output pipes must never extend the deadline."""
from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import time


class _WindowsJob:
    """Assign the suspended child before it can spawn, kill the entire job on exit."""

    def __init__(self):
        import ctypes as ct
        from ctypes import wintypes as wt

        class Basic(ct.Structure):
            _fields_ = [("ProcessTime", ct.c_int64), ("JobTime", ct.c_int64),
                        ("Flags", wt.DWORD), ("MinWorking", ct.c_size_t),
                        ("MaxWorking", ct.c_size_t), ("Active", wt.DWORD),
                        ("Affinity", ct.c_size_t), ("Priority", wt.DWORD),
                        ("Scheduling", wt.DWORD)]

        class IO(ct.Structure):
            _fields_ = [(name, ct.c_uint64) for name in
                        ("ReadOps", "WriteOps", "OtherOps", "ReadBytes", "WriteBytes", "OtherBytes")]

        class Extended(ct.Structure):
            _fields_ = [("Basic", Basic), ("IO", IO), ("ProcessMemory", ct.c_size_t),
                        ("JobMemory", ct.c_size_t), ("PeakProcess", ct.c_size_t), ("PeakJob", ct.c_size_t)]

        self.ct = ct
        self.kernel = ct.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.argtypes = [ct.c_void_p, wt.LPCWSTR]
        self.kernel.CreateJobObjectW.restype = wt.HANDLE
        self.kernel.SetInformationJobObject.argtypes = [wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD]
        self.kernel.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
        self.kernel.CloseHandle.argtypes = [wt.HANDLE]
        self.ntdll = ct.WinDLL("ntdll")
        self.ntdll.NtResumeProcess.argtypes = [wt.HANDLE]
        self.ntdll.NtResumeProcess.restype = ct.c_long
        self.handle = self.kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ct.WinError(ct.get_last_error())
        limits = Extended()
        limits.Basic.Flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.kernel.SetInformationJobObject(self.handle, 9, ct.byref(limits), ct.sizeof(limits)):
            self.close()
            raise ct.WinError(ct.get_last_error())

    def attach_and_resume(self, proc):
        if not self.kernel.AssignProcessToJobObject(self.handle, int(proc._handle)):
            raise self.ct.WinError(self.ct.get_last_error())
        if self.ntdll.NtResumeProcess(int(proc._handle)) != 0:
            raise OSError("Cannot resume Git process")

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def git_output(args: list[str], deadline: float) -> str:
    """One query under a shared deadline; inherited stdout of descendants is harmless."""
    job = _WindowsJob() if os.name == "nt" else None
    proc = None
    try:
        with tempfile.TemporaryFile() as output:
            options = {"creationflags": subprocess.CREATE_NO_WINDOW | 0x4} if job else {"start_new_session": True}
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=output,
                                    stderr=subprocess.DEVNULL, close_fds=True, **options)
            if job:
                job.attach_and_resume(proc)
            code = proc.wait(timeout=max(0, deadline - time.monotonic()))
            if code:
                raise subprocess.CalledProcessError(code, args)
            # A successfully exited wrapper can still have running descendants.
            if job:
                job.close()
            else:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            output.seek(0)
            data = output.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise OSError("Git output exceeds limit")
            return data.decode("utf8", errors="replace").strip()
    finally:
        if job:
            job.close()
        elif proc:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if proc and proc.poll() is None:
            proc.kill()
            proc.wait(timeout=0.5)
