"""Live-Kameraquelle auf Basis von OpenCV `VideoCapture` (M1a Schritt 2).

Aufbau:
- `CameraSpec` trennt die **logische Kamera-ID** (Rolle, z. B. `cam_a`) vom **physischen
  Gerät** (Geräteindex + OpenCV-Backend) und enthält die angeforderten Aufnahmeparameter.
- `open()` öffnet alle Kameras nacheinander, fordert die Parameter an, liest die vom Backend
  gemeldeten Werte zurück und liest ein Probebild, um die tatsächliche Bildgröße zu bestimmen.
  Das Probebild wird nicht ausgeliefert. Schlägt eine Kamera fehl, werden alle bereits
  geöffneten Kameras wieder freigegeben.
- Beim ersten `read()` startet je Kamera ein Lesethread. Alle Threads legen ihre Frames in einen
  gemeinsamen, **begrenzten** Puffer; `read()` entnimmt sie in Zeitreihenfolge. Dadurch kann der
  Verbraucher (z. B. der Recorder mit PNG-Kodierung) kurzzeitig langsamer sein als die Kameras.

Zeitstempel: Der Zeitstempel eines Frames ist der Zeitpunkt, an dem `VideoCapture.read()` das
Bild an unsere Anwendung übergeben hat (Übernahmezeitpunkt in der Sitzungsuhr
`perf_counter_ns`), **nicht** der Belichtungszeitpunkt. Puffer in Kamera, Treiber und Backend
verschieben ihn um unbekannte Beträge. Zeitstempel und Einreihen in den Puffer geschehen unter
derselben Sperre; deshalb ist die Ausgabe über alle Kameras zeitlich sortiert.

Verluste werden nie verschwiegen und nie durch alte Bilder ersetzt. Jeder Leseversuch erhält
eine Bildnummer; ohne gültiges Bild wird er als fehlender Frame (`status = "missing"`)
geliefert. Die Ursache steht in den Zählern von `capture_summary()`:
- `read_failed`: `VideoCapture.read()` hat kein Bild geliefert,
- `invalid_frame`: Bild mit anderer Größe, Kanalzahl oder anderem Datentyp als beim Öffnen,
- `buffer_full`: Bild gelesen, aber verworfen, weil der Puffer voll war (Verbraucher zu langsam).

Definierte Fehlerzustände (die Quelle endet dann mit `LiveSourceError`, nachdem alle bereits
gepufferten Frames ausgeliefert sind): zu viele aufeinanderfolgende Lesefehler, eine Kamera
liefert länger als `stall_timeout_s` nichts, oder der Puffer läuft auch mit fehlenden Frames
über (`max_pending`; Verbraucher blockiert).
"""

from __future__ import annotations

import math
import threading
from collections import Counter, deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import cv2
import numpy as np

from .format import RecordingError
from .model import (
    CHANNELS_TO_PIXEL_FORMAT,
    STATUS_MISSING,
    STATUS_OK,
    CameraInfo,
    Clock,
    Frame,
    FrameSource,
    PerfCounterClock,
    validate_camera_id,
)

# Wählbare OpenCV-Backends. "auto" überlässt OpenCV die Wahl (macOS: AVFoundation,
# Windows: in der Regel Media Foundation). Das tatsächlich verwendete Backend wird gemeldet.
BACKENDS: dict[str, int] = {
    "auto": cv2.CAP_ANY,
    "avfoundation": cv2.CAP_AVFOUNDATION,
    "msmf": cv2.CAP_MSMF,
    "dshow": cv2.CAP_DSHOW,
    "v4l2": cv2.CAP_V4L2,
}

# Backends, bei denen FourCC erst nach Größe und FPS angefordert wird. DirectShow setzt beim
# Setzen der Größe das Format auf die Voreinstellung zurück (OV9732: YUY2 mit ca. 2–6 fps statt
# MJPG mit 30 fps; gemessen 19.10.2026, docs/m1a/README.md §16.4). Andere Backends bleiben
# bei FourCC → Größe → FPS, weil dort keine Messung eine Änderung begründet.
FOURCC_LAST_BACKENDS = frozenset({"dshow"})

REASON_OK = "ok"
REASON_READ_FAILED = "read_failed"
REASON_INVALID = "invalid_frame"
REASON_BUFFER_FULL = "buffer_full"
REASONS = (REASON_OK, REASON_READ_FAILED, REASON_INVALID, REASON_BUFFER_FULL)

STOP_FRAME_LIMIT = "frame_limit"
STOP_DURATION = "duration"
STOP_REQUESTED = "stop_requested"
STOP_INTERRUPTED = "interrupted"
STOP_ERROR = "error"
STOP_CLOSED = "closed"

TIMESTAMP_MEANING = (
    "Übernahmezeitpunkt in der Anwendung (Rückkehr von VideoCapture.read), "
    "nicht Belichtungszeitpunkt"
)


class LiveSourceError(RecordingError):
    """Kamera nicht verfügbar oder Live-Erfassung mit einem Fehler beendet."""


class CaptureLike(Protocol):
    """Teil der `cv2.VideoCapture`-Schnittstelle, den die Live-Quelle nutzt (Tests: Attrappe)."""

    def isOpened(self) -> bool: ...  # noqa: N802 (OpenCV-Namen)

    def set(self, prop_id: int, value: float) -> bool: ...

    def get(self, prop_id: int) -> float: ...

    def read(self) -> tuple[bool, np.ndarray | None]: ...

    def release(self) -> None: ...

    def getBackendName(self) -> str: ...  # noqa: N802


CaptureFactory = Callable[[int, int], CaptureLike]


def opencv_capture(device: int, api: int) -> CaptureLike:
    return cv2.VideoCapture(device, api)


@dataclass(frozen=True, slots=True)
class CameraSpec:
    """Logische Kamera und ihr Gerät samt angeforderter Parameter.

    `width`, `height`, `fps` und `fourcc` sind **Wünsche** an das Backend; `None` heißt
    „nicht anfordern“. Ob die Kamera sie umsetzt, zeigen erst die gemeldeten Werte und die
    tatsächliche Bildgröße.
    """

    camera_id: str
    device: int
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    fourcc: str | None = None
    backend: str = "auto"
    position: str | None = None

    def __post_init__(self) -> None:
        validate_camera_id(self.camera_id)
        if not isinstance(self.device, int) or isinstance(self.device, bool) or self.device < 0:
            raise ValueError(f"Geräteindex muss eine Ganzzahl >= 0 sein, nicht {self.device!r}")
        for name in ("width", "height"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, int) or isinstance(value, bool)
                                      or value <= 0):
                raise ValueError(f"{name} muss eine positive Ganzzahl oder None sein")
        if (self.width is None) != (self.height is None):
            raise ValueError("width und height nur gemeinsam anfordern")
        if self.fps is not None and not (math.isfinite(self.fps) and self.fps > 0):
            raise ValueError("fps muss > 0 oder None sein")
        if self.fourcc is not None and (len(self.fourcc) != 4 or not self.fourcc.isascii()
                                        or not self.fourcc.isprintable()):
            raise ValueError(f"FourCC muss aus 4 ASCII-Zeichen bestehen, nicht {self.fourcc!r}")
        if self.backend not in BACKENDS:
            raise ValueError(f"Unbekanntes Backend {self.backend!r} (erlaubt: {sorted(BACKENDS)})")

    def requested(self) -> dict[str, Any]:
        return {"width": self.width, "height": self.height, "fps": self.fps,
                "fourcc": self.fourcc, "backend": self.backend}


def decode_fourcc(value: float) -> str | None:
    """Wandelt `CAP_PROP_FOURCC` in vier Zeichen; `None`, wenn nicht gemeldet oder unlesbar."""
    try:
        code = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if code <= 0:
        return None
    chars = bytes((code >> (8 * i)) & 0xFF for i in range(4))
    text = chars.decode("ascii", errors="replace")
    return text if text.isprintable() and "�" not in text else f"0x{code & 0xFFFFFFFF:08x}"


def _number(value: float) -> int | float | None:
    """Gemeldeten OpenCV-Wert JSON-fähig machen (Ganzzahl, falls ganzzahlig; nie NaN)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    return int(value) if value.is_integer() else value


@dataclass(slots=True, eq=False)
class _Camera:
    spec: CameraSpec
    capture: CaptureLike
    info: CameraInfo
    thread: threading.Thread | None = None
    released: bool = False
    finished: bool = False
    stuck: bool = False
    next_index: int = 0
    consecutive_failures: int = 0
    last_activity_ns: int = 0
    lost_overrun: int = 0
    discarded_on_close: int = 0
    delivered: Counter = field(default_factory=Counter)
    timing: _Timing = field(default_factory=lambda: _Timing())


@dataclass(slots=True)
class _Timing:
    """Laufende Statistik der Übernahmezeitpunkte ausgelieferter ok-Frames (konstanter Speicher)."""

    count: int = 0
    first_ns: int = 0
    last_ns: int = 0
    min_ns: int | None = None
    max_ns: int | None = None

    def add(self, t_ns: int) -> None:
        if self.count:
            delta = t_ns - self.last_ns
            self.min_ns = delta if self.min_ns is None else min(self.min_ns, delta)
            self.max_ns = delta if self.max_ns is None else max(self.max_ns, delta)
        else:
            self.first_ns = t_ns
        self.last_ns = t_ns
        self.count += 1

    def summary(self) -> dict[str, Any] | None:
        if self.count < 2 or self.min_ns is None or self.max_ns is None:
            return None
        span = self.last_ns - self.first_ns
        mean_ns = span / (self.count - 1)
        return {
            "ok_frames": self.count,
            "fps_measured": round(1e9 / mean_ns, 3) if span > 0 else None,
            "interval_ms_mean": round(mean_ns / 1e6, 3),
            "interval_ms_min": round(self.min_ns / 1e6, 3),
            "interval_ms_max": round(self.max_ns / 1e6, 3),
        }


class LiveSource(FrameSource):
    """Liest 1–3 (technisch beliebig viele) Kameras über OpenCV, ein Lesethread je Kamera.

    Begrenzungen:
    - `frames_per_camera`: Leseversuche je Kamera (auch fehlgeschlagene zählen),
    - `duration_s`: Laufzeit ab dem ersten `read()`,
    - `stop()`: beendet die Erfassung; bereits gepufferte Frames werden noch ausgeliefert.

    Puffer: höchstens `buffer_frames` Bilder gleichzeitig im Speicher (bei 1280×720 BGR
    ca. 2,8 MB je Bild); insgesamt höchstens `max_pending` Einträge einschließlich fehlender
    Frames (Standard: `buffer_frames + 1024`).
    """

    def __init__(
        self,
        cameras: Sequence[CameraSpec],
        *,
        frames_per_camera: int | None = None,
        duration_s: float | None = None,
        buffer_frames: int = 60,
        max_pending: int | None = None,
        max_consecutive_failures: int = 30,
        read_retry_delay_s: float = 0.03,
        probe_timeout_s: float = 5.0,
        stall_timeout_s: float = 5.0,
        join_timeout_s: float = 3.0,
        clock: Clock | None = None,
        capture_factory: CaptureFactory = opencv_capture,
    ) -> None:
        specs = tuple(cameras)
        if not specs:
            raise ValueError("mindestens eine Kamera erforderlich")
        ids = [s.camera_id for s in specs]
        if len(set(ids)) != len(ids):
            raise ValueError(f"Kamera-IDs müssen eindeutig sein: {ids}")
        devices = [s.device for s in specs]
        if len(set(devices)) != len(devices):
            raise ValueError("Ein Gerät darf nur einer logischen Kamera zugeordnet sein")
        if frames_per_camera is not None and frames_per_camera <= 0:
            raise ValueError("frames_per_camera muss > 0 sein")
        if duration_s is not None and not (math.isfinite(duration_s) and duration_s > 0):
            raise ValueError("duration_s muss > 0 sein")
        if buffer_frames <= 0:
            raise ValueError("buffer_frames muss > 0 sein")
        pending = buffer_frames + 1024 if max_pending is None else max_pending
        if pending < buffer_frames:
            raise ValueError("max_pending muss >= buffer_frames sein")
        if max_consecutive_failures <= 0:
            raise ValueError("max_consecutive_failures muss > 0 sein")
        for name, value in (("read_retry_delay_s", read_retry_delay_s),
                            ("probe_timeout_s", probe_timeout_s),
                            ("stall_timeout_s", stall_timeout_s),
                            ("join_timeout_s", join_timeout_s)):
            if not value >= 0:
                raise ValueError(f"{name} muss >= 0 sein")

        self._specs = specs
        self._frames_per_camera = frames_per_camera
        self._duration_s = duration_s
        self._max_images = buffer_frames
        self._max_pending = pending
        self._max_failures = max_consecutive_failures
        self._retry_delay_s = read_retry_delay_s
        self._probe_timeout_ns = int(probe_timeout_s * 1e9)
        self._stall_timeout_ns = int(stall_timeout_s * 1e9)
        self._join_timeout_s = join_timeout_s
        self._clock: Clock = clock or PerfCounterClock()
        self._factory = capture_factory

        self._cond = threading.Condition()  # RLock: stop() darf auch aus read() kommen
        self._stop = threading.Event()
        self._queue: deque[tuple[Frame, str]] = deque()
        self._images = 0
        self._peak_images = 0
        self._peak_pending = 0
        self._cams: list[_Camera] = []
        self._by_id: dict[str, _Camera] = {}
        self._state = "new"  # new -> open -> running -> closed
        self._deadline_ns: int | None = None
        self._stop_reason: str | None = None
        self._error: str | None = None

    # --- FrameSource ----------------------------------------------------------------------

    @property
    def cameras(self) -> tuple[CameraInfo, ...]:
        if not self._cams:
            raise RuntimeError("LiveSource.open() wurde noch nicht erfolgreich aufgerufen")
        return tuple(c.info for c in self._cams)

    @property
    def clock(self) -> Clock:
        return self._clock

    def open(self) -> None:
        if self._state != "new":
            raise RuntimeError("LiveSource kann nur einmal geöffnet werden")
        opened: list[_Camera] = []
        try:
            for spec in self._specs:
                opened.append(self._open_camera(spec))
        except BaseException:
            for cam in opened:
                self._release(cam)
            self._state = "closed"
            raise
        self._cams = opened
        self._by_id = {c.spec.camera_id: c for c in opened}
        self._state = "open"

    def read(self) -> Frame | None:
        if self._state == "new":
            raise RuntimeError("LiveSource.open() wurde nicht aufgerufen")
        if self._state == "open":
            self._start()
        with self._cond:
            while True:
                if self._state == "running":
                    self._check_stall_locked()
                if self._queue:
                    frame, reason = self._queue.popleft()
                    if frame.image is not None:
                        self._images -= 1
                    cam = self._by_id[frame.camera_id]
                    cam.delivered[reason] += 1
                    if reason == REASON_OK:
                        cam.timing.add(frame.t_mono_ns)
                    return frame
                if self._error is not None:
                    raise LiveSourceError(self._error)
                if self._state == "closed" or all(c.finished for c in self._cams):
                    return None
                # Mit Zeitlimit warten: hält Strg+C (auch unter Windows) und die Prüfung auf
                # ausbleibende Kameras aktiv.
                self._cond.wait(timeout=0.2)

    def close(self) -> None:
        if self._state == "closed":
            return
        self.stop(STOP_CLOSED)
        for cam in self._cams:
            if cam.thread is not None:
                cam.thread.join(timeout=self._join_timeout_s)
                if cam.thread.is_alive():
                    # Lesethread hängt in VideoCapture.read(). Das Handle gibt der Thread selbst
                    # frei, sobald read() zurückkehrt (nie gleichzeitig aus zwei Threads).
                    cam.stuck = True
                    continue
            self._release(cam)
        with self._cond:
            for frame, _ in self._queue:
                self._by_id[frame.camera_id].discarded_on_close += 1
            self._queue.clear()
            self._images = 0
            self._state = "closed"
            self._cond.notify_all()

    def capture_summary(self) -> dict[str, Any]:
        with self._cond:
            return {
                "source": "opencv-videocapture",
                "timestamp": TIMESTAMP_MEANING,
                "stop_reason": self._stop_reason,
                "error": self._error,
                "limits": {"frames_per_camera": self._frames_per_camera,
                           "duration_s": self._duration_s},
                "buffer": {"max_images": self._max_images, "max_pending": self._max_pending,
                           "peak_images": self._peak_images, "peak_pending": self._peak_pending},
                "cameras": {c.spec.camera_id: _camera_summary(c) for c in self._cams},
            }

    # --- Steuerung ------------------------------------------------------------------------

    def stop(self, reason: str = STOP_REQUESTED) -> None:
        """Beendet die Erfassung (aus jedem Thread aufrufbar). Gepufferte Frames bleiben lesbar."""
        with self._cond:
            if self._stop_reason is None:
                self._stop_reason = reason
            self._stop.set()
            self._cond.notify_all()

    @property
    def stop_reason(self) -> str | None:
        return self._stop_reason

    @property
    def error(self) -> str | None:
        return self._error

    def buffer_fill(self) -> tuple[int, int]:
        """(Bilder im Puffer, Einträge im Puffer) – für Fortschrittsanzeigen."""
        with self._cond:
            return self._images, len(self._queue)

    # --- intern ---------------------------------------------------------------------------

    def _open_camera(self, spec: CameraSpec) -> _Camera:
        where = f"{spec.camera_id} (Gerät {spec.device}, Backend {spec.backend})"
        capture = self._factory(spec.device, BACKENDS[spec.backend])
        try:
            if not capture.isOpened():
                raise LiveSourceError(
                    f"{where}: Kamera konnte nicht geöffnet werden (nicht vorhanden, belegt "
                    "oder keine Berechtigung)"
                )
            accepted = self._request(capture, spec)
            reported = {
                "width": _number(capture.get(cv2.CAP_PROP_FRAME_WIDTH)),
                "height": _number(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                "fps": _number(capture.get(cv2.CAP_PROP_FPS)),
                "fourcc": decode_fourcc(capture.get(cv2.CAP_PROP_FOURCC)),
                "fourcc_raw": _number(capture.get(cv2.CAP_PROP_FOURCC)),
            }
            try:
                backend_name = str(capture.getBackendName())
            except cv2.error:
                backend_name = None
            image, attempts, failures = self._probe(capture, where)
        except BaseException:
            capture.release()
            raise
        channels = 1 if image.ndim == 2 else image.shape[2]
        height, width = image.shape[:2]
        fps_reported = reported["fps"]
        info = CameraInfo(
            camera_id=spec.camera_id,
            width=width,
            height=height,
            channels=channels,
            fps_nominal=float(fps_reported) if fps_reported and fps_reported > 0 else None,
            position=spec.position,
            device={"kind": "opencv", "index": spec.device,
                    "backend_requested": spec.backend, "backend": backend_name},
            requested=spec.requested(),
            parameters={
                "reported": reported,
                "set_accepted": accepted,
                "frame_size": {"width": width, "height": height, "channels": channels},
                "probe": {"attempts": attempts, "failures": failures},
                "note": "reported = Angaben des Backends, kein Nachweis des tatsächlichen Modus; "
                        "frame_size = Größe des ersten gelesenen Bildes",
            },
        )
        return _Camera(spec, capture, info)

    @staticmethod
    def _request(capture: CaptureLike, spec: CameraSpec) -> dict[str, bool]:
        """Fordert Parameter an. Reihenfolge FourCC → Größe → FPS [Annahme für MSMF,
        AVFoundation, V4L2], bei DirectShow Größe → FPS → FourCC (`FOURCC_LAST_BACKENDS`).
        `accepted` enthält die Rückgabewerte von `set()` in Aufrufreihenfolge."""
        accepted: dict[str, bool] = {}
        fourcc_last = spec.backend in FOURCC_LAST_BACKENDS

        def request_fourcc() -> None:
            if spec.fourcc is not None:
                accepted["fourcc"] = bool(capture.set(cv2.CAP_PROP_FOURCC,
                                                      cv2.VideoWriter_fourcc(*spec.fourcc)))

        if not fourcc_last:
            request_fourcc()
        if spec.width is not None and spec.height is not None:
            accepted["width"] = bool(capture.set(cv2.CAP_PROP_FRAME_WIDTH, spec.width))
            accepted["height"] = bool(capture.set(cv2.CAP_PROP_FRAME_HEIGHT, spec.height))
        if spec.fps is not None:
            accepted["fps"] = bool(capture.set(cv2.CAP_PROP_FPS, spec.fps))
        if fourcc_last:
            request_fourcc()
        return accepted

    def _probe(self, capture: CaptureLike, where: str) -> tuple[np.ndarray, int, int]:
        deadline = self._clock.now_ns() + self._probe_timeout_ns
        attempts = failures = 0
        while True:
            attempts += 1
            ok, image = capture.read()
            if ok and isinstance(image, np.ndarray) and image.dtype == np.uint8 and image.size:
                channels = 1 if image.ndim == 2 else (image.shape[2] if image.ndim == 3 else 0)
                if channels not in CHANNELS_TO_PIXEL_FORMAT:
                    raise LiveSourceError(f"{where}: nicht unterstütztes Bildformat "
                                          f"{image.shape}/{image.dtype}")
                return image, attempts, failures
            failures += 1
            if self._clock.now_ns() >= deadline or attempts >= 1000:
                raise LiveSourceError(
                    f"{where}: geöffnet, aber kein Bild erhalten ({attempts} Versuche)"
                )
            if self._retry_delay_s:
                self._stop.wait(self._retry_delay_s)

    def _start(self) -> None:
        with self._cond:
            if self._state != "open":
                return
            now = self._clock.now_ns()
            if self._duration_s is not None:
                self._deadline_ns = now + int(self._duration_s * 1e9)
            for cam in self._cams:
                cam.last_activity_ns = now
            self._state = "running"
            if self._stop.is_set():  # stop() vor dem ersten read(): nichts lesen
                for cam in self._cams:
                    cam.finished = True
                return
            for cam in self._cams:
                cam.thread = threading.Thread(target=self._run, args=(cam,),
                                              name=f"localdarts-live-{cam.spec.camera_id}",
                                              daemon=True)
                cam.thread.start()

    def _run(self, cam: _Camera) -> None:
        cam_id = cam.spec.camera_id
        limit_reason: str | None = None
        try:
            while not self._stop.is_set():
                if (self._frames_per_camera is not None
                        and cam.next_index >= self._frames_per_camera):
                    limit_reason = STOP_FRAME_LIMIT
                    break
                if self._deadline_ns is not None and self._clock.now_ns() >= self._deadline_ns:
                    limit_reason = STOP_DURATION
                    break
                ok, image = cam.capture.read()
                if not ok or not isinstance(image, np.ndarray):
                    reason = REASON_READ_FAILED
                elif image.dtype != np.uint8 or image.shape != cam.info.shape:
                    reason = REASON_INVALID
                else:
                    reason = REASON_OK
                if not self._push(cam, image if reason == REASON_OK else None, reason):
                    break
                if reason == REASON_OK:
                    cam.consecutive_failures = 0
                    continue
                cam.consecutive_failures += 1
                if cam.consecutive_failures >= self._max_failures:
                    self._fail(f"{cam_id}: {cam.consecutive_failures} aufeinanderfolgende "
                               "Lesefehler (Kamera getrennt oder gestört?)")
                    break
                if self._retry_delay_s:
                    self._stop.wait(self._retry_delay_s)
        except Exception as exc:  # noqa: BLE001 – Fehler sichtbar machen, Thread sauber beenden
            self._fail(f"{cam_id}: unerwarteter Fehler im Lesethread: {exc!r}")
        finally:
            self._release(cam)
            with self._cond:
                cam.finished = True
                # Der zuletzt endende Thread setzt den Stopgrund (unter der Sperre, daher
                # eindeutig), sofern nicht bereits stop() oder ein Fehler einen gesetzt hat.
                if (limit_reason is not None and self._stop_reason is None
                        and all(c.finished for c in self._cams)):
                    self._stop_reason = limit_reason
                self._cond.notify_all()

    def _push(self, cam: _Camera, image: np.ndarray | None, reason: str) -> bool:
        with self._cond:
            if self._error is not None:
                return False
            t_ns = self._clock.now_ns()
            cam.last_activity_ns = t_ns
            if len(self._queue) >= self._max_pending:
                cam.lost_overrun += 1
                self._fail_locked(
                    f"Puffer übergelaufen ({self._max_pending} Einträge): Verbraucher liest "
                    "nicht mehr; Erfassung abgebrochen"
                )
                return False
            if image is not None and self._images >= self._max_images:
                image, reason = None, REASON_BUFFER_FULL
            frame = Frame(cam.spec.camera_id, cam.next_index, t_ns, image,
                          STATUS_OK if image is not None else STATUS_MISSING)
            cam.next_index += 1
            self._queue.append((frame, reason))
            if image is not None:
                self._images += 1
                self._peak_images = max(self._peak_images, self._images)
            self._peak_pending = max(self._peak_pending, len(self._queue))
            self._cond.notify_all()
            return True

    def _check_stall_locked(self) -> None:
        if self._error is not None or not self._stall_timeout_ns:
            return
        now = self._clock.now_ns()
        for cam in self._cams:
            if not cam.finished and now - cam.last_activity_ns > self._stall_timeout_ns:
                self._fail_locked(f"{cam.spec.camera_id}: seit mehr als "
                                  f"{self._stall_timeout_ns / 1e9:g} s kein Leseergebnis "
                                  "(Kamera hängt?)")
                return

    def _fail(self, message: str) -> None:
        with self._cond:
            self._fail_locked(message)

    def _fail_locked(self, message: str) -> None:
        if self._error is None:
            self._error = message
        if self._stop_reason is None:
            self._stop_reason = STOP_ERROR
        self._stop.set()
        self._cond.notify_all()

    def _release(self, cam: _Camera) -> None:
        with self._cond:
            if cam.released:
                return
            cam.released = True
        cam.capture.release()


def _camera_summary(cam: _Camera) -> dict[str, Any]:
    delivered = {reason: cam.delivered.get(reason, 0) for reason in REASONS}
    return {
        "read_attempts": cam.next_index,
        "delivered": delivered,
        "delivered_total": sum(delivered.values()),
        "discarded_on_close": cam.discarded_on_close,
        "lost_overrun": cam.lost_overrun,
        "pickup_timing": cam.timing.summary(),
        "released": cam.released,
        "reader_stuck": cam.stuck,
    }
