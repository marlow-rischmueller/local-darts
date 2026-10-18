"""Gemeinsame Datentypen und die Schnittstelle für Frame-Quellen.

Alle Quellen (synthetisch, Replay, live) liefern `Frame`-Objekte über dieselbe
`FrameSource`-Schnittstelle. Damit erhält eine Erkennungspipeline reproduzierbar dieselben
Daten, egal ob sie aus Kameras oder aus einer Aufnahme stammen.
"""

from __future__ import annotations

import re
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np

# Status eines Frames. "missing": Die Quelle hat für diesen Lesevorgang kein Bild geliefert
# (z. B. Lesefehler der Kamera). Fehlende Frames werden nie durch andere Bilder ersetzt.
STATUS_OK = "ok"
STATUS_MISSING = "missing"
FRAME_STATUSES = (STATUS_OK, STATUS_MISSING)

# Kamera-IDs werden als Verzeichnisnamen verwendet: nur Kleinbuchstaben, damit sie auf
# Dateisystemen ohne Groß-/Kleinschreibung (macOS, Windows) eindeutig bleiben.
_CAMERA_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_WINDOWS_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)

CHANNELS_TO_PIXEL_FORMAT = {3: "bgr24", 1: "gray8"}
PIXEL_FORMAT_TO_CHANNELS = {v: k for k, v in CHANNELS_TO_PIXEL_FORMAT.items()}


def _validate_name(value: object, pattern: re.Pattern[str], what: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"Ungültige {what}: {value!r} (erlaubt: {pattern.pattern})")
    if value.lower() in _WINDOWS_RESERVED_NAMES:
        raise ValueError(f"Ungültige {what}: {value!r} ist unter Windows ein reservierter Name")
    return value


def validate_camera_id(value: object) -> str:
    return _validate_name(value, _CAMERA_ID_RE, "Kamera-ID")


def validate_session_id(value: object) -> str:
    return _validate_name(value, _SESSION_ID_RE, "Sitzungs-ID")


@dataclass(frozen=True, slots=True, eq=False)
class Frame:
    """Ein einzelnes Bild einer Kamera.

    `index` ist die Bildnummer je Kamera (lückenlos ab 0, auch fehlende Frames zählen mit).
    `t_mono_ns` ist der Zeitstempel in der monotonen Sitzungsuhr der Quelle (Abholzeitpunkt,
    nicht Belichtungszeitpunkt). `image` ist ein uint8-Array (H×W×3 BGR oder H×W Graustufen)
    oder `None`, wenn `status == "missing"`.
    """

    camera_id: str
    index: int
    t_mono_ns: int
    image: np.ndarray | None
    status: str = STATUS_OK

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK


@dataclass(frozen=True, slots=True)
class CameraInfo:
    """Beschreibung eines logischen Kamerastreams.

    `device`, `requested` und `parameters` sind frei strukturierte, JSON-fähige Angaben
    (Gerät/Backend, angeforderte bzw. tatsächliche Aufnahmeparameter). Sie dürfen keine
    absoluten Dateipfade oder Benutzernamen enthalten.
    """

    camera_id: str
    width: int
    height: int
    channels: int = 3
    fps_nominal: float | None = None
    position: str | None = None
    device: Mapping[str, Any] = field(default_factory=dict)
    requested: Mapping[str, Any] = field(default_factory=dict)
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        validate_camera_id(self.camera_id)
        for name in ("width", "height"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f"{name} muss eine positive Ganzzahl sein, nicht {value!r}")
        if self.channels not in CHANNELS_TO_PIXEL_FORMAT:
            raise ValueError(f"channels muss 1 oder 3 sein, nicht {self.channels!r}")

    @property
    def shape(self) -> tuple[int, ...]:
        if self.channels == 1:
            return (self.height, self.width)
        return (self.height, self.width, self.channels)

    @property
    def pixel_format(self) -> str:
        return CHANNELS_TO_PIXEL_FORMAT[self.channels]


class Clock(Protocol):
    """Monotone Sitzungsuhr einer Quelle (Nanosekunden, beliebiger Nullpunkt)."""

    name: str

    def now_ns(self) -> int: ...

    def describe(self) -> dict[str, Any]: ...


class PerfCounterClock:
    """Sitzungsuhr auf Basis von `time.perf_counter_ns()` – vorgesehen für Live-Quellen.

    Bewusst nicht `time.monotonic_ns()`: Unter Windows nutzt `time.monotonic()` bis
    einschließlich Python 3.12 `GetTickCount64()` mit ca. 15,6 ms Auflösung (erst Python 3.13
    wechselt auf QueryPerformanceCounter). `perf_counter` ist auf allen Plattformen monoton,
    systemweit und hochauflösend. Die tatsächliche Auflösung wird in `describe()` protokolliert.
    """

    name = "perf_counter_ns"

    def now_ns(self) -> int:
        return time.perf_counter_ns()

    def describe(self) -> dict[str, Any]:
        info = time.get_clock_info("perf_counter")
        return {
            "implementation": info.implementation,
            "resolution_s": info.resolution,
            "monotonic": info.monotonic,
            "adjustable": info.adjustable,
        }


class FrameSource(ABC):
    """Gemeinsame Schnittstelle für Frame-Quellen.

    Vertrag:
    - Vor `read()` wird `open()` aufgerufen, am Ende `close()` (am einfachsten über `with`).
      `close()` darf mehrfach aufgerufen werden.
    - `read()` liefert Frames aller Kameras in nicht fallender Reihenfolge von `t_mono_ns`
      und gibt `None` zurück, wenn die Quelle erschöpft ist.
    - Je Kamera ist `index` lückenlos aufsteigend ab 0; fehlende Bilder werden als Frame mit
      `status == "missing"` und `image is None` geliefert, nie stillschweigend ersetzt.
    - Alle Zeitstempel stammen aus `clock`.
    """

    @property
    @abstractmethod
    def cameras(self) -> tuple[CameraInfo, ...]: ...

    @property
    @abstractmethod
    def clock(self) -> Clock: ...

    def open(self) -> None:
        """Quelle öffnen; Standard: nichts zu tun."""

    @abstractmethod
    def read(self) -> Frame | None: ...

    def close(self) -> None:
        """Quelle schließen; Standard: nichts zu tun."""

    def capture_summary(self) -> dict[str, Any] | None:
        """JSON-fähige Erfassungsstatistik (z. B. Lesefehler, verworfene Frames) oder `None`.

        Der Recorder speichert sie als optionales Feld `capture` in `session.json`.
        """
        return None

    def __enter__(self) -> FrameSource:
        self.open()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def __iter__(self) -> Iterator[Frame]:
        while (frame := self.read()) is not None:
            yield frame
