"""Paralleler Kamerabetrieb (CAM-001, CAM-005, CAM-006, CAM-007, EVT-15).

Ein einziger Öffner-Thread öffnet die Geräte nacheinander; jede Öffnung läuft in einem
Hilfsthread mit Zeitgrenze, damit ein hängender Treiber weder die anderen Geräte aufhält noch die
Fabrik parallel aufgerufen wird (außer ein nicht abbrechbarer, abgelaufener Aufruf läuft noch).
Danach besitzt je Gerät genau ein Lesethread das Handle: Er liest und gibt es frei. So läuft
`release()` nie während eines `read()`.

Grenze der Threads: Ein dauerhaft blockiertes `read()`/`open` lässt sich nicht abbrechen. Das Rig
meldet es als `reader_stuck`; das Handle wird erst mit dem Prozessende sicher frei. Die App muss
dem Nutzer dann einen Neustart anzeigen.

Bild, Zeit und Status eines Geräts werden unter einem Lock gemeinsam veröffentlicht. Das Rig
trifft keine Spielentscheidung; ein Ausfall zeigt sich nur im Status. Wiederöffnen ausgefallener
Geräte gehört nicht hierher.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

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
# Zeitgrenze je Öffnung; danach gilt das Gerät als AUSGEFALLEN und das nächste wird geöffnet.
OPEN_TIMEOUT_S = 10.0
# Ein `read()` länger als das gilt als hängend (`reader_stuck`); normal dauert es Millisekunden.
READ_STUCK_AFTER_S = 3.0
WAIT_SLICE_S = 0.02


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
    opener: threading.Thread | None = None  # Hilfsthread der Öffnung
    latest: tuple[np.ndarray, float] | None = None
    generation: int = 0
    confirmed_generation: int | None = None
    error: str | None = None
    release_error: str | None = None
    busy_since: float | None = None  # Beginn des laufenden `read()`
    open_abandoned: bool = False


@dataclass(eq=False)
class _OpenAttempt:
    """Übergabe zwischen Öffner-Thread und Hilfsthread; `lock` entscheidet, wem das Handle gehört."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    done: threading.Event = field(default_factory=threading.Event)
    abandoned: bool = False
    handle: CameraHandle | None = None
    error: str | None = None


class CameraRig:
    """Liest mehrere Geräte parallel. Einmalig nutzbar: `start`, danach `stop`."""

    def __init__(self, devices: Sequence[int], open_camera: Callable[[int], CameraHandle],
                 health_factory: Callable[[], FrameHealth] = FrameHealth, *,
                 open_timeout_s: float = OPEN_TIMEOUT_S,
                 stuck_after_s: float = READ_STUCK_AFTER_S,
                 stop_timeout_s: float = STOP_TIMEOUT_S) -> None:
        if len(set(devices)) != len(devices):
            raise ValueError(f"Geräte müssen eindeutig sein: {list(devices)}")
        self._open_camera = open_camera
        self._open_timeout_s = open_timeout_s
        self._stuck_after_s = stuck_after_s
        self._stop_timeout_s = stop_timeout_s
        self._readers = {device: _Reader(device, health_factory()) for device in devices}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._opener: threading.Thread | None = None
        self._started = False
        self._stop_finished = False

    def start(self) -> None:
        """Kehrt sofort zurück: Geöffnet wird im Öffner-Thread, kein Gerät blockiert den Start."""
        with self._lock:
            if self._stop.is_set():
                raise RuntimeError("Ein gestopptes CameraRig kann nicht neu gestartet werden")
            if self._started:
                return
            self._started = True
            if self._readers:
                self._opener = threading.Thread(target=self._open_all, name="localdarts-rig-open",
                                                daemon=True)
                self._opener.start()

    def stop(self) -> None:
        """Wartet begrenzt. Hängt ein `read`/`open`, bleibt `reader_stuck` wahr (siehe Modul)."""
        with self._lock:
            self._stop.set()
            opener = self._opener
        deadline = time.monotonic() + self._stop_timeout_s
        if opener is not None:
            self._join_all([opener], deadline)
        with self._lock:  # Nach `stop.set()` startet der Öffner keine Lesethreads mehr.
            threads = [t for r in self._readers.values() for t in (r.thread, r.opener)
                       if t is not None]
        self._join_all(threads, deadline)
        with self._lock:
            self._stop_finished = True

    def latest(self, device: int) -> tuple[np.ndarray, float] | None:
        """Aktuell frisches Bild (nicht verändern) mit monotoner Zeit des Inhalts, sonst `None`.

        Auch nach Stillstand, Ausfall und `stop` gibt es kein altes Bild.
        """
        reader = self._readers.get(device)
        if reader is None:
            return None
        with self._lock:
            return self._fresh(reader)

    def frames(self) -> dict[int, tuple[np.ndarray, float]] | None:
        """Konsistenter Gesamtsatz: für jedes Gerät ein aktuell frisches Bild, sonst `None`."""
        with self._lock:
            return self._fresh_set()

    def all_fresh(self) -> bool:
        """Wahr genau dann, wenn `latest` für jedes Gerät ein Bild liefert."""
        with self._lock:
            return self._fresh_set() is not None

    def generation(self, device: int) -> int | None:
        reader = self._readers.get(device)
        if reader is None:
            return None
        with self._lock:
            return reader.generation

    def confirm_identity(self, device: int, generation: int) -> bool:
        """Bestätigt nach erfolgreichem `identify` die Identität, aber nur für die aktuelle
        Generation. Eine Generation steigt bei jedem Lesefehler oder Ausfall; `generation` ist
        deshalb VOR dem Holen der Bilder zu lesen."""
        reader = self._readers.get(device)
        if reader is None:
            return False
        with self._lock:
            if reader.generation != generation:
                return False
            reader.confirmed_generation = generation
            return True

    def identity_valid(self, device: int) -> bool:
        reader = self._readers.get(device)
        if reader is None:
            return False
        with self._lock:
            return reader.confirmed_generation == reader.generation

    def ready(self) -> bool:
        """Alle Geräte frisch und Identität der aktuellen Generation bestätigt."""
        with self._lock:
            return (self._fresh_set() is not None
                    and all(r.confirmed_generation == r.generation
                            for r in self._readers.values()))

    def snapshot(self) -> dict[int, dict]:
        with self._lock:
            return {device: self._describe(reader) for device, reader in self._readers.items()}

    def read_consistent(self) -> dict[int, dict]:
        """Je Gerät unter einem einzigen Lock: `frame` (Bild und Zeit oder `None`), `generation`,
        `confirmed_generation` sowie alle Felder von `snapshot`. So gehören Bild und
        Identitätsstatus sicher zusammen."""
        with self._lock:
            return {device: {**self._describe(reader), "frame": self._fresh(reader),
                             "confirmed_generation": reader.confirmed_generation}
                    for device, reader in self._readers.items()}

    # --- Zustand (Aufrufer halten `self._lock`) -------------------------------------------------

    def _fresh(self, reader: _Reader) -> tuple[np.ndarray, float] | None:
        if not self._started or self._stop.is_set() or reader.latest is None:
            return None
        return reader.latest if reader.health.status() is FrameStatus.FRISCH else None

    def _fresh_set(self) -> dict[int, tuple[np.ndarray, float]] | None:
        if not self._readers:
            return None
        result = {}
        for device, reader in self._readers.items():
            entry = self._fresh(reader)
            if entry is None:
                return None
            result[device] = entry
        return result

    def _describe(self, reader: _Reader) -> dict:
        entry = reader.health.snapshot()
        if self._stop.is_set() and entry["status"] == FrameStatus.FRISCH.value:
            entry["status"] = FrameStatus.NICHT_FRISCH.value
        entry["generation"] = reader.generation
        entry["identity_valid"] = reader.confirmed_generation == reader.generation
        entry["reader_stuck"] = self._is_stuck(reader)
        entry["error"] = reader.error
        entry["release_error"] = reader.release_error
        return entry

    def _is_stuck(self, reader: _Reader) -> bool:
        busy = reader.busy_since
        if self._stop_finished and self._opener is not None and self._opener.is_alive():
            return True
        if busy is not None and time.monotonic() - busy > self._stuck_after_s:
            return True
        if reader.open_abandoned and reader.opener is not None and reader.opener.is_alive():
            return True
        return self._stop_finished and any(
            t is not None and t.is_alive() for t in (reader.thread, reader.opener))

    def _fail(self, reader: _Reader, error: str | None) -> None:
        """Ausfall unter `self._lock`: Bild verwerfen und Identität invalidieren."""
        if error is not None:
            reader.error = error
        reader.latest = None
        reader.generation += 1

    # --- Öffnen -----------------------------------------------------------------------------------

    def _open_all(self) -> None:
        for reader in self._readers.values():
            if self._stop.is_set():
                return
            handle = self._open_with_timeout(reader)
            if handle is None:
                continue
            with self._lock:
                if not self._stop.is_set():
                    reader.thread = threading.Thread(
                        target=self._read_loop, args=(reader, handle),
                        name=f"localdarts-rig-{reader.device}", daemon=True)
                    reader.thread.start()
                    continue
            self._release(reader, handle)  # Rig wurde während des Öffnens gestoppt.
            return

    def _open_with_timeout(self, reader: _Reader) -> CameraHandle | None:
        attempt = _OpenAttempt()
        helper = threading.Thread(target=self._open_helper, args=(reader, attempt),
                                  name=f"localdarts-rig-open-{reader.device}", daemon=True)
        deadline = time.monotonic() + self._open_timeout_s
        with self._lock:  # Stop-Prüfung, Registrierung und Start sind nicht von `stop` trennbar.
            if self._stop.is_set():
                return None
            reader.opener = helper
            helper.start()
        while not attempt.done.wait(WAIT_SLICE_S):
            timed_out = time.monotonic() >= deadline
            if timed_out or self._stop.is_set():
                with attempt.lock:
                    if attempt.done.is_set():
                        break
                    attempt.abandoned = True
                if timed_out and not self._stop.is_set():
                    reader.open_abandoned = True
                    with self._lock:
                        self._fail(reader, f"Öffnen nach {self._open_timeout_s:g} s ohne Antwort")
                        reader.health.observe(None)
                return None
        if attempt.handle is None:
            with self._lock:
                self._fail(reader, attempt.error)
                reader.health.observe(None)
        return attempt.handle

    def _open_helper(self, reader: _Reader, attempt: _OpenAttempt) -> None:
        handle: CameraHandle | None = None
        error: str | None = None
        with self._lock:  # Gestoppte oder aufgegebene Versuche rufen die Fabrik nie mehr auf.
            if self._stop.is_set() or attempt.abandoned:
                with attempt.lock:
                    attempt.done.set()
                return
        try:
            handle = self._open_camera(reader.device)
            if not handle.isOpened():
                error = f"Gerät {reader.device} konnte nicht geöffnet werden"
        except Exception as exc:  # noqa: BLE001 – Ausfall im Status melden
            error = repr(exc)
        with attempt.lock:
            keep = not attempt.abandoned and error is None
            if keep:
                attempt.handle = handle
            else:
                attempt.error = error
            attempt.done.set()
        if not keep and handle is not None:
            # Zu spät zurückgekehrt oder nicht geöffnet: sofort freigeben, nie mehr lesen.
            self._release(reader, handle)

    # --- Lesen ------------------------------------------------------------------------------------

    def _read_loop(self, reader: _Reader, handle: CameraHandle) -> None:
        try:
            while not self._stop.is_set():
                reader.busy_since = time.monotonic()
                ok, image = handle.read()
                reader.busy_since = None
                failed = self._publish(reader, image if ok else None)
                if failed:
                    self._stop.wait(READ_RETRY_DELAY_S)
        except Exception as exc:  # noqa: BLE001 – Ausfall im Status melden, Thread sauber beenden
            reader.busy_since = None
            with self._lock:
                self._fail(reader, repr(exc))
                reader.health.observe(None)
        finally:
            self._release(reader, handle)

    def _publish(self, reader: _Reader, image: object) -> bool:
        """Bewertet ein Bild und veröffentlicht Bild, Zeit und Status gemeinsam. Wahr bei Fehler."""
        frame = image if isinstance(image, np.ndarray) else None
        with self._lock:
            observation = reader.health.observe_detailed(frame)
            if observation.failed:
                self._fail(reader, None)
            elif (observation.status is FrameStatus.FRISCH
                  and (reader.latest is None or reader.latest[1] != observation.content_at)):
                reader.latest = (frame, observation.content_at)
        return observation.failed

    @staticmethod
    def _release(reader: _Reader, handle: CameraHandle) -> None:
        try:
            handle.release()
        except Exception as exc:  # noqa: BLE001 – andere Geräte dürfen davon nicht abhängen
            reader.release_error = repr(exc)

    @staticmethod
    def _join_all(threads: list[threading.Thread], deadline: float) -> None:
        """Wartet gemeinsam bis zur Frist; ein hängender Thread verbraucht sie nicht für andere."""
        while time.monotonic() < deadline and any(t.is_alive() for t in threads):
            for thread in threads:
                thread.join(0.005)
