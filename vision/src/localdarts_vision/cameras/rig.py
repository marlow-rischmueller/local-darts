"""Paralleler Kamerabetrieb (CAM-001, CAM-005, CAM-007, EVT-15).

Je Gerät besitzt genau ein Lesethread das Handle: Er öffnet es, liest und gibt es frei. So läuft
`release()` nie während eines `read()`, und ein hängender Treiber trifft nur dieses eine Gerät.
Das Rig trifft keine Spielentscheidung; ein Ausfall zeigt sich nur im Status. Wiederöffnen
ausgefallener Geräte gehört nicht hierher.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from ..recording.live import (
    BACKENDS,
    CameraSpec,
    CaptureLike,
    opencv_capture,
    request_parameters,
)
from .health import FrameHealth, FrameStatus

CameraHandle = CaptureLike

STOP_TIMEOUT_S = 3.0
READ_RETRY_DELAY_S = 0.03
# Geräte öffnen wie in M1a nacheinander; ein hängendes Öffnen hält die anderen nur so lange auf.
OPEN_TURN_TIMEOUT_S = 10.0
OPEN_TURN_POLL_S = 0.05


def open_dshow(index: int) -> CameraHandle:
    """DirectShow mit MJPG 1280×720 30 fps; Reihenfolge der Anforderung wie in M1a."""
    capture = opencv_capture(index, BACKENDS["dshow"])
    try:
        if capture.isOpened():
            spec = CameraSpec(f"device_{index}", index, width=1280, height=720, fps=30.0,
                              fourcc="MJPG", backend="dshow")
            request_parameters(capture, spec)
    except BaseException:
        capture.release()
        raise
    return capture


@dataclass(eq=False)
class _Reader:
    device: int
    health: FrameHealth
    thread: threading.Thread | None = None
    latest: tuple[np.ndarray, float] | None = None
    error: str | None = None
    release_error: str | None = None


class CameraRig:
    """Liest mehrere Geräte parallel. Einmalig nutzbar: `start`, danach `stop`."""

    def __init__(self, devices: Sequence[int], open_camera: Callable[[int], CameraHandle],
                 health_factory: Callable[[], FrameHealth] = FrameHealth) -> None:
        if len(set(devices)) != len(devices):
            raise ValueError(f"Geräte müssen eindeutig sein: {list(devices)}")
        self._open_camera = open_camera
        self._readers = {device: _Reader(device, health_factory()) for device in devices}
        self._lock = threading.Lock()
        self._open_turn = threading.Lock()
        self._stop = threading.Event()
        self._started = False
        self._stop_finished = False

    def start(self) -> None:
        """Kehrt sofort zurück: Geöffnet wird im Lesethread, kein Gerät blockiert den Start."""
        with self._lock:
            if self._stop.is_set():
                raise RuntimeError("Ein gestopptes CameraRig kann nicht neu gestartet werden")
            if self._started:
                return
            self._started = True
            for reader in self._readers.values():
                reader.thread = threading.Thread(target=self._run, args=(reader,),
                                                 name=f"localdarts-rig-{reader.device}",
                                                 daemon=True)
                reader.thread.start()

    def stop(self) -> None:
        """Wartet begrenzt. Hängt ein `read`, gibt dessen Thread das Handle später selbst frei."""
        with self._lock:
            self._stop.set()
            threads = [r.thread for r in self._readers.values() if r.thread is not None]
        deadline = time.monotonic() + STOP_TIMEOUT_S
        for thread in threads:
            thread.join(max(0.0, deadline - time.monotonic()))
        with self._lock:
            self._stop_finished = True

    def latest(self, device: int) -> tuple[np.ndarray, float] | None:
        """Neuestes als FRISCH bewertetes Bild (nicht verändern) mit monotoner Zeit.

        Beschädigte, schwarze und eingefrorene Bilder erscheinen hier nicht: Sie treten einzeln
        auf, und zwischen `all_fresh` und `latest` könnte sonst genau eines liegen.
        """
        reader = self._readers.get(device)
        if reader is None:
            return None
        with self._lock:
            return reader.latest

    def snapshot(self) -> dict[int, dict]:
        with self._lock:
            return {device: self._describe(reader) for device, reader in self._readers.items()}

    def all_fresh(self) -> bool:
        return (self._started and not self._stop.is_set() and bool(self._readers)
                and all(r.health.status() is FrameStatus.FRISCH for r in self._readers.values()))

    def _describe(self, reader: _Reader) -> dict:
        entry = reader.health.snapshot()
        if self._stop.is_set() and entry["status"] == FrameStatus.FRISCH.value:
            entry["status"] = FrameStatus.NICHT_FRISCH.value
        thread = reader.thread
        entry["reader_stuck"] = self._stop_finished and thread is not None and thread.is_alive()
        entry["error"] = reader.error
        entry["release_error"] = reader.release_error
        return entry

    def _run(self, reader: _Reader) -> None:
        handle: CameraHandle | None = None
        try:
            handle = self._open_in_turn(reader.device)
            if handle is not None and not handle.isOpened():
                raise RuntimeError(f"Gerät {reader.device} konnte nicht geöffnet werden")
            while handle is not None and not self._stop.is_set():
                self._read_once(reader, handle)
        except Exception as exc:  # noqa: BLE001 – Ausfall im Status melden, Thread sauber beenden
            reader.error = repr(exc)
            reader.health.observe(None)
        finally:
            if handle is not None:
                self._release(reader, handle)

    def _open_in_turn(self, device: int) -> CameraHandle | None:
        """Öffnet das Gerät; `None`, wenn das Rig vorher gestoppt wurde."""
        has_turn = False
        deadline = time.monotonic() + OPEN_TURN_TIMEOUT_S
        while not (has_turn or self._stop.is_set() or time.monotonic() >= deadline):
            has_turn = self._open_turn.acquire(timeout=OPEN_TURN_POLL_S)
        try:
            return None if self._stop.is_set() else self._open_camera(device)
        finally:
            if has_turn:
                self._open_turn.release()

    def _read_once(self, reader: _Reader, handle: CameraHandle) -> None:
        ok, image = handle.read()
        taken_at = time.monotonic()
        frame = image if ok and isinstance(image, np.ndarray) else None
        status = reader.health.observe(frame)
        if status is FrameStatus.FRISCH:
            with self._lock:
                reader.latest = (frame, taken_at)
        if frame is None:
            self._stop.wait(READ_RETRY_DELAY_S)

    @staticmethod
    def _release(reader: _Reader, handle: CameraHandle) -> None:
        try:
            handle.release()
        except Exception as exc:  # noqa: BLE001 – andere Geräte dürfen davon nicht abhängen
            reader.release_error = repr(exc)
