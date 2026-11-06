"""PK-14 Gemeinsame Schnittstelle der Lokalisierungsverfahren und das Verfahren `pk05`.

Ein Verfahren bekommt Bilder, Kalibrierungen und höchstens die Positionen bereits steckender Darts aus
dem eigenen Vorlauf. Plan, Soll und Bestätigung erhält es nie.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol

import numpy as np

from ..detection import DetectionConfig, fuse, observe_camera
from ..detection.fuse import DartQuality, FusedDart


class Verdict(str, Enum):
    SICHER = "SICHER"
    UNSICHER = "UNSICHER"
    KEIN_TREFFER = "KEIN_TREFFER"


@dataclass(frozen=True)
class LocatorInput:
    before: Mapping[str, np.ndarray]
    after: Mapping[str, np.ndarray]
    calibrations: Mapping[str, Any]
    known_tips_mm: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class LocatorResult:
    verdict: Verdict
    x_mm: float | None
    y_mm: float | None
    field: str | None
    reason: str
    wire_distance_mm: float | None
    spread_mm: float | None
    used_cameras: tuple[str, ...]
    cameras: Mapping[str, Mapping[str, Any]]


class Locator(Protocol):
    name: str

    def locate(self, data: LocatorInput) -> LocatorResult: ...


_VERDICTS = {DartQuality.SICHER: Verdict.SICHER, DartQuality.UNSICHER: Verdict.UNSICHER,
             DartQuality.KEIN_TREFFER: Verdict.KEIN_TREFFER}


def camera_entry(observation: Any) -> dict[str, Any]:
    return {"found": bool(observation.found), "reason": observation.reason,
            "area_px": int(observation.area_px), "tip_mm": observation.tip_mm,
            "axis_mm": observation.axis_mm, "ambiguous": bool(observation.ambiguous),
            "tip_ambiguous": bool(observation.tip_ambiguous),
            "texture_unknown": bool(observation.texture_unknown),
            "axis_endpoint_error_mm": observation.axis_endpoint_error_mm}


def result_from_fused(fused: FusedDart, cameras: Mapping[str, Mapping[str, Any]] | None = None) -> LocatorResult:
    """Übersetzt das Ergebnis der Fusion (auch aus dem Automaten) in das gemeinsame Format."""
    if cameras is None:
        cameras = {o.camera_id: camera_entry(o) for o in fused.observations}
    verdict = _VERDICTS[fused.quality]
    if verdict is Verdict.KEIN_TREFFER:
        reasons = sorted({o.reason for o in fused.observations if o.reason})
        return LocatorResult(verdict, None, None, None, ",".join(reasons) or "kein_dart", None, None, (),
                             cameras)
    return LocatorResult(verdict, fused.x_mm, fused.y_mm, fused.segment, fused.reason or "ok",
                         fused.wire_distance_mm, fused.spread_mm, tuple(fused.used_cameras), cameras)


class Pk05Locator:
    """PK-05 Teil a: `observe_camera` je Kamera, dann `fuse`. `known_tips_mm` wird ignoriert."""

    name = "pk05"

    def __init__(self, config: DetectionConfig = DetectionConfig()) -> None:
        self.config = config
        self.last_timing: dict[str, Any] = {}

    def locate(self, data: LocatorInput) -> LocatorResult:
        observations = []
        entries: dict[str, dict[str, Any]] = {}
        camera_s: dict[str, float] = {}
        for camera in sorted(data.calibrations):
            started = time.perf_counter()
            observation = observe_camera(data.before[camera], data.after[camera], data.calibrations[camera],
                                         self.config)
            camera_s[camera] = time.perf_counter() - started
            observations.append(observation)
            entries[camera] = camera_entry(observation)
        started = time.perf_counter()
        fused = fuse(observations, self.config)
        self.last_timing = {"kameras": camera_s, "fusion": time.perf_counter() - started}
        return result_from_fused(fused, entries)


class Pk05cLocator(Pk05Locator):
    name = "pk05c"

    def __init__(self, config: DetectionConfig | None = None) -> None:
        super().__init__(config or DetectionConfig(position_method="supported_pair", axis_close=True))


class Pk05cHoughLocator(Pk05cLocator):
    name = "pk05c_hough"

    def __init__(self) -> None:
        super().__init__(DetectionConfig(axis_method="hough", position_method="supported_pair", axis_close=True))


REGISTRY: dict[str, Callable[[], Locator]] = {
    "pk05": Pk05Locator, "pk05c": Pk05cLocator, "pk05c_hough": Pk05cHoughLocator,
}
