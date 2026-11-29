"""Best-effort process tree cleanup when Windows disallows another job."""

import _winapi
import ctypes as ct
import threading
import time
from collections import defaultdict
from ctypes import wintypes as wt

_SNAPSHOT_PROCESSES = 2
_PROCESS_TERMINATE = 1
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_WINDOWS_EPOCH = 116444736000000000  # 100 ns ticks from 1601 to 1970
_kernel = ct.WinDLL("kernel32", use_last_error=True)


class _ProcessEntry(ct.Structure):
    _fields_ = [
        ("size", wt.DWORD), ("usage", wt.DWORD), ("pid", wt.DWORD),
        ("heap", ct.c_size_t), ("module", wt.DWORD), ("threads", wt.DWORD),
        ("parent", wt.DWORD), ("priority", wt.LONG), ("flags", wt.DWORD),
        ("exe", wt.WCHAR * 260),
    ]


_kernel.CreateToolhelp32Snapshot.argtypes = (wt.DWORD, wt.DWORD)
_kernel.CreateToolhelp32Snapshot.restype = wt.HANDLE
_kernel.Process32FirstW.argtypes = _kernel.Process32NextW.argtypes = (wt.HANDLE, ct.POINTER(_ProcessEntry))
_kernel.GetProcessTimes.argtypes = (wt.HANDLE, *(ct.POINTER(ct.c_uint64),) * 4)


def _children() -> dict[int, list[int]]:
    snapshot = _kernel.CreateToolhelp32Snapshot(_SNAPSHOT_PROCESSES, 0)
    children = defaultdict(list)
    if snapshot == ct.c_void_p(-1).value:
        return children
    try:
        entry = _ProcessEntry(size=ct.sizeof(_ProcessEntry))
        more = _kernel.Process32FirstW(snapshot, ct.byref(entry))
        while more:
            children[entry.parent].append(entry.pid)
            more = _kernel.Process32NextW(snapshot, ct.byref(entry))
    finally:
        _winapi.CloseHandle(snapshot)
    return children


def _lifetime(handle: int) -> tuple[int, int]:
    created, exited, kernel, user = (ct.c_uint64() for _ in range(4))
    if not _kernel.GetProcessTimes(handle, ct.byref(created), ct.byref(exited), ct.byref(kernel), ct.byref(user)):
        raise ct.WinError(ct.get_last_error())
    return created.value, exited.value


class WindowsProcessTree:
    def __init__(self, pid: int, handle: int, *, terminate_root: bool) -> None:
        self._root = pid
        self._terminate_root = terminate_root
        self._handles = {pid: handle}
        self._lock = threading.Lock()
        self._stopped = threading.Event()
        threading.Thread(target=self._track, name="live-process-tree", daemon=True).start()

    def _track(self) -> None:
        # Retain handles and lineage after a venv launcher or interpreter exits.
        while not self._stopped.is_set():
            with self._lock:
                self._collect()
            self._stopped.wait(0.05)

    def _collect(self) -> None:
        before_snapshot = time.time_ns() // 100 + _WINDOWS_EPOCH
        children = _children()
        parents = list(self._handles)
        for parent in parents:
            if not children.get(parent):
                continue
            try:
                parent_created, parent_exited = _lifetime(self._handles[parent])
            except OSError:
                continue
            for pid in children[parent]:
                if pid in self._handles:
                    continue
                try:
                    handle = _winapi.OpenProcess(_PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                except OSError:
                    continue
                try:
                    created, _ = _lifetime(handle)
                    # A historical parent ID or a PID reused after the snapshot is insufficient.
                    if parent_created <= created <= min(parent_exited or before_snapshot, before_snapshot):
                        self._handles[pid] = handle
                        parents.append(pid)
                        continue
                except OSError:
                    pass
                _winapi.CloseHandle(handle)

    def close(self) -> None:
        self._stopped.set()
        with self._lock:
            if not self._handles:
                return
            for _ in range(2):
                self._collect()
                for pid, handle in self._handles.items():
                    if pid != self._root or self._terminate_root:
                        try:
                            _winapi.TerminateProcess(handle, 1)
                        except OSError:
                            pass  # The process may already have exited.
            for pid, handle in self._handles.items():
                if pid != self._root:
                    _winapi.CloseHandle(handle)
            self._handles.clear()
