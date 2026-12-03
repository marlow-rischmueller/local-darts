"""Sekündliche CPU- und Speichermessung des eigenen Prozesses; CPU als Anteil am Gesamtsystem (alle Kerne)."""

import ctypes
import math
import os
import sys
import threading
from ctypes import wintypes


class _MemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _rss_mb() -> float | None:
    if sys.platform != "win32":
        return None
    try:
        current_process = ctypes.WinDLL("kernel32").GetCurrentProcess
        current_process.argtypes = ()
        current_process.restype = wintypes.HANDLE
        memory_info = ctypes.WinDLL("psapi").GetProcessMemoryInfo
        memory_info.argtypes = (wintypes.HANDLE, ctypes.POINTER(_MemoryCounters), wintypes.DWORD)
        memory_info.restype = wintypes.BOOL
        counters = _MemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        if memory_info(current_process(), ctypes.byref(counters), counters.cb):
            return counters.WorkingSetSize / (1024 * 1024)
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        pass
    return None


def _cpu_seconds() -> float | None:
    try:
        times = os.times()
    except OSError:
        return None
    total = times.user + times.system
    return total if math.isfinite(total) else None


class ProcessMetrics:
    """`now` ist die monotone Wandzeit unmittelbar vor der Abtastung."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sampled_at: float | None = None
        self._cpu: float | None = None

    def sample(self, now: float) -> dict | None:
        with self._lock:
            previous_at = self._sampled_at
            if previous_at is not None and now - previous_at < 1.0:
                return None
            total = _cpu_seconds()
            percent = None
            if previous_at is not None and total is not None and self._cpu is not None:
                # Anteil am Gesamtsystem wie im Task-Manager (0–100 %), nicht je Kern (HW2: 124 % auf 4 Kernen).
                cores = os.cpu_count() or 1
                percent = 100.0 * (total - self._cpu) / (now - previous_at) / cores
                percent = min(max(0.0, percent), 100.0)
            self._sampled_at, self._cpu = now, total
            return {"cpu_percent": percent, "rss_mb": _rss_mb()}
