"""Protokollausgabe des Serverprozesses mit begrenzter Warteschlange."""

import copy
import logging
import os
import sys
import threading
import time
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
from queue import Empty, Full, Queue, ShutDown

from uvicorn.config import LOGGING_CONFIG
from uvicorn.logging import DefaultFormatter

_QueuedRecord = tuple[logging.LogRecord, tuple[logging.Handler, ...]]


class _LogFileHandler(logging.FileHandler):
    def handleError(self, record: logging.LogRecord) -> None:
        # Diagnose the write failure on the original stderr, outside the captured pipe.
        try:
            print(f"Schreibfehler im Serverprotokoll {self.baseFilename}: {sys.exception()}",
                  file=self.error_stream, flush=True)
        except (OSError, ValueError):
            pass


class _QueuedHandler(QueueHandler):
    def __init__(self, queue: Queue[_QueuedRecord], targets: tuple[logging.Handler, ...]) -> None:
        super().__init__(queue)
        self.targets = targets
        self.dropped = 0

    def prepare(self, record: logging.LogRecord) -> _QueuedRecord:
        # Im selben Prozess bleiben Argumente und Traceback für den Zielformatierer erhalten.
        return copy.copy(record), self.targets

    def enqueue(self, item: _QueuedRecord) -> None:
        try:
            self.queue.put_nowait(item)
        except Full:
            self.dropped += 1
        except ShutDown:
            pass

    def handleError(self, record: logging.LogRecord) -> None:
        # QueueHandler würde seinen eigenen Fehler synchron auf stderr ausgeben.
        self.dropped += 1


class _ServerLogListener(QueueListener):
    def __init__(self, queue: Queue[_QueuedRecord], root: _QueuedHandler,
                 uvicorn: _QueuedHandler | None = None) -> None:
        super().__init__(queue)
        self.root = root
        self.handlers_to_count = (root, uvicorn) if uvicorn is not None else (root,)
        self.file_listener = None
        self.stderr_capture = None

    @property
    def dropped(self) -> int:
        total = 0
        for handler in self.handlers_to_count:
            with handler.lock:
                total += handler.dropped
        return total

    def handle(self, item: _QueuedRecord) -> None:
        record, targets = item
        for handler in targets:
            if record.levelno >= handler.level:
                handler.handle(record)

    def dequeue(self, block: bool) -> _QueuedRecord:
        try:
            return super().dequeue(block)
        except ShutDown:
            dropped = self.dropped
            if dropped:
                record = logging.LogRecord(
                    "localdarts.server", logging.WARNING, __file__, 0,
                    "%d Log-Eintrag/Einträge verworfen", (dropped,), None,
                )
                self.handle((record, self.root.targets))
            raise Empty from None

    def stop(self) -> bool:
        deadline = time.monotonic() + 0.9
        captured = self.stderr_capture.stop(deadline) if self.stderr_capture else True
        # Queue.shutdown() lässt vorhandene Einträge abarbeiten und braucht keinen freien Platz für einen Sentinel.
        listeners = (self.file_listener, self) if self.file_listener else (self,)
        for listener in listeners:
            listener.queue.shutdown()
        for listener in listeners:
            listener._thread.join(timeout=max(0, deadline - time.monotonic()))
        return captured and all(not listener._thread.is_alive() for listener in listeners)

    def write_timeout(self, message: str) -> None:
        # Emergency path can run after the queues were closed. Only the notice thread uses it.
        target = self.file_listener.root.targets[0]
        target.handle(logging.LogRecord("localdarts.server", logging.ERROR, __file__, 0, message, (), None))


class _StderrCapture:
    """Drain raw stderr independently of both log sinks, including writes to fd 2."""

    def __init__(self) -> None:
        self._original = sys.stderr, sys.__stderr__
        encoding = sys.stderr.encoding or "utf-8"
        self._backup = os.dup(2)
        self.console = open(self._backup, "w", encoding=encoding, errors="backslashreplace", buffering=1)
        read_fd, write_fd = os.pipe()
        self._reader = open(read_fd, "r", encoding=encoding, errors="replace")
        os.dup2(write_fd, 2)
        os.close(write_fd)
        self._writer = open(2, "w", encoding=encoding, errors="backslashreplace", buffering=1, closefd=False)
        sys.stderr = sys.__stderr__ = self._writer

    def start(self, console: _QueuedHandler, file: _QueuedHandler) -> None:
        def read():
            with self._reader:
                for line in self._reader:
                    record = logging.LogRecord("stderr", logging.ERROR, __file__, 0, line.rstrip("\n"), (), None)
                    file.handle(record)
                    console.handle(record)

        self._thread = threading.Thread(target=read, name="server-stderr", daemon=True)
        self._thread.start()

    def stop(self, deadline: float) -> bool:
        self._writer.close()
        os.dup2(self._backup, 2)
        sys.stderr, sys.__stderr__ = self._original
        self._thread.join(timeout=max(0, deadline - time.monotonic()))
        return not self._thread.is_alive()


def start_server_logging(*, capacity: int = 10_000, log_file: Path | None = None,
                         capture_stderr: bool = False) -> _ServerLogListener:
    file_target = None
    file_error = None
    if log_file is not None:
        try:
            file_target = _LogFileHandler(log_file, encoding="utf-8")
        except OSError as exc:
            file_error = exc
    queue: Queue[_QueuedRecord] = Queue(maxsize=capacity)
    root = logging.getLogger()
    capture = _StderrCapture() if capture_stderr and file_target is not None else None
    console_stream = capture.console if capture else None
    fallback = logging.lastResort
    if capture and fallback:
        fallback = logging.StreamHandler(console_stream)
        fallback.setLevel(logging.lastResort.level)
        fallback.setFormatter(logging.lastResort.formatter)
    root_targets = tuple(root.handlers) or ((fallback,) if fallback else ())
    # Die Uvicorn-Standardausgabe für Fehler und Start-/Stoppmeldungen geht weiterhin auf stderr.
    target = logging.StreamHandler(console_stream)
    target.setFormatter(DefaultFormatter(LOGGING_CONFIG["formatters"]["default"]["fmt"]))
    root_queue = _QueuedHandler(queue, root_targets)
    uvicorn_queue = _QueuedHandler(queue, (target,))
    listener = _ServerLogListener(queue, root_queue, uvicorn_queue)
    file_queue = None
    if file_target is not None:
        file_target.error_stream = console_stream if capture else sys.stderr
        file_target.setFormatter(DefaultFormatter(LOGGING_CONFIG["formatters"]["default"]["fmt"], use_colors=False))
        records = Queue(maxsize=capacity)
        file_queue = _QueuedHandler(records, (file_target,))
        listener.file_listener = _ServerLogListener(records, file_queue)
        listener.file_listener.start()
    file_handlers = [file_queue] if file_queue else []
    uvicorn = logging.getLogger("uvicorn")
    uvicorn.handlers = [*file_handlers, uvicorn_queue]
    uvicorn.setLevel(logging.INFO)
    uvicorn.propagate = False
    uvicorn_error = logging.getLogger("uvicorn.error")
    uvicorn_error.handlers = []
    uvicorn_error.setLevel(logging.INFO)
    uvicorn_error.propagate = True

    root.handlers = [*file_handlers, root_queue]
    listener.start()
    if file_error is not None:
        uvicorn_error.warning("Logdatei %s konnte nicht geöffnet werden (%s). Protokollausgabe auf der Konsole.",
                              log_file, file_error)
    if capture is not None:
        listener.stderr_capture = capture
        capture.start(uvicorn_queue, file_queue)
    return listener
