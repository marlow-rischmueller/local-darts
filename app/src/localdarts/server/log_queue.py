"""Protokollausgabe des Serverprozesses mit begrenzter Warteschlange."""

import copy
import logging
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
from queue import Empty, Full, Queue, ShutDown

from uvicorn.config import LOGGING_CONFIG
from uvicorn.logging import DefaultFormatter

_QueuedRecord = tuple[logging.LogRecord, tuple[logging.Handler, ...]]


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
    def __init__(self, queue: Queue[_QueuedRecord], root: _QueuedHandler, uvicorn: _QueuedHandler) -> None:
        super().__init__(queue)
        self.root = root
        self.uvicorn = uvicorn

    @property
    def dropped(self) -> int:
        total = 0
        for handler in (self.root, self.uvicorn):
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
        # Queue.shutdown() lässt vorhandene Einträge abarbeiten und braucht keinen freien Platz für einen Sentinel.
        self.queue.shutdown()
        self._thread.join(timeout=0.9)
        return not self._thread.is_alive()


def start_server_logging(*, capacity: int = 10_000, log_file: Path | None = None) -> _ServerLogListener:
    queue: Queue[_QueuedRecord] = Queue(maxsize=capacity)
    root = logging.getLogger()
    root_targets = tuple(root.handlers) or ((logging.lastResort,) if logging.lastResort else ())
    # Die Uvicorn-Standardausgabe für Fehler und Start-/Stoppmeldungen geht weiterhin auf stderr.
    target = logging.StreamHandler()
    target.setFormatter(DefaultFormatter(LOGGING_CONFIG["formatters"]["default"]["fmt"]))
    uvicorn_targets: tuple[logging.Handler, ...] = (target,)
    if log_file is not None:
        file_target = logging.FileHandler(log_file, encoding="utf-8")
        file_target.setFormatter(DefaultFormatter(LOGGING_CONFIG["formatters"]["default"]["fmt"], use_colors=False))
        root_targets += (file_target,)
        uvicorn_targets += (file_target,)
    root_queue = _QueuedHandler(queue, root_targets)
    uvicorn_queue = _QueuedHandler(queue, uvicorn_targets)
    uvicorn = logging.getLogger("uvicorn")
    uvicorn.handlers = [uvicorn_queue]
    uvicorn.setLevel(logging.INFO)
    uvicorn.propagate = False
    uvicorn_error = logging.getLogger("uvicorn.error")
    uvicorn_error.handlers = []
    uvicorn_error.setLevel(logging.INFO)
    uvicorn_error.propagate = True

    root.handlers = [root_queue]
    listener = _ServerLogListener(queue, root_queue, uvicorn_queue)
    listener.start()
    return listener
