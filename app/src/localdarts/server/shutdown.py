"""Process-wide deadline for the server CLI."""

from contextlib import contextmanager
import logging
import os
import signal
import threading
import time


class Shutdown:
    # Leave time for the Windows launcher and process handles to finish within 5 s.
    LIMIT = 4.65
    WARNING_AT = 4.30

    def __init__(self) -> None:
        self.started: float | None = None
        self.server = None
        self._changed = threading.Event()
        self._finished = threading.Event()
        self._lock = threading.RLock()
        self._process_job = None

    def contain_worker_startup(self) -> None:
        if os.name != "nt":
            return
        from localdarts.live.windows_job import WindowsWorkerJob

        # Children belong to this job from creation, even before the bridge assigns
        # the suspended worker to its own job. Windows closes this handle at process exit.
        job = WindowsWorkerJob()
        try:
            job.attach_current_process()
        except OSError:
            job.close()
            raise
        self._process_job = job

    @property
    def deadline(self) -> float | None:
        return None if self.started is None else self.started + self.LIMIT

    def request(self, *_args) -> None:
        with self._lock:
            if self.started is None:
                self.started = time.monotonic()
                self._changed.set()
            if self.server is not None:
                self.server.should_exit = True

    def bind(self, server) -> None:
        with self._lock:
            self.server = server
            server.should_exit = self.started is not None

    def _watch(self) -> None:
        self._changed.wait()
        started = self.started
        if started is None:
            return
        if not self._finished.wait(max(0, started + self.WARNING_AT - time.monotonic())):
            # The output itself may be blocked. Keep the deadline independent of logging.
            threading.Thread(target=logging.getLogger(__name__).error,
                             args=("Stoppfrist erreicht; Server wird zwangsweise beendet.",),
                             daemon=True).start()
        time.sleep(max(0, started + self.LIMIT - time.monotonic()))
        os._exit(130)

    @contextmanager
    def handling_console(self):
        watchdog = threading.Thread(target=self._watch, name="server-shutdown", daemon=True)
        watchdog.start()
        with self._console_handler():
            try:
                yield
            finally:
                self._finished.set()
                self._changed.set()

    @contextmanager
    def _console_handler(self):
        if threading.current_thread() is not threading.main_thread():
            yield
            return
        previous = {sig: signal.signal(sig, self.request) for sig in (signal.SIGINT, signal.SIGTERM)}
        try:
            if os.name == "nt":
                with self._windows_console_handler():
                    yield
            else:
                yield
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)

    @contextmanager
    def _windows_console_handler(self):
        import ctypes
        from ctypes import wintypes

        handler_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        register = ctypes.WinDLL("kernel32", use_last_error=True).SetConsoleCtrlHandler
        register.argtypes = (handler_type, wintypes.BOOL)
        register.restype = wintypes.BOOL

        @handler_type
        def handle(event):
            # CTRL_C_EVENT, CTRL_BREAK_EVENT, CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT
            if event not in (0, 1, 2, 5, 6):
                return False
            self.request()
            if event in (2, 5, 6):
                self._finished.wait(self.LIMIT)
            return True

        if not register(handle, True):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            yield
        finally:
            register(handle, False)
