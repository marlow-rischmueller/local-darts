"""PK-14 Lagekorrektur je Szene oder Zustand.

`keine`: Kalibrierung unverändert. `szene`: je Szene einmal gegen Bild 0 des leeren Zustands.
`zustand`: je Zustand gegen Bild 0 des after-Zustands (misst die Bewegung innerhalb einer Szene).
Scheitert `compensate`, wird die Platzierung mit der unkorrigierten Kalibrierung gerechnet; der Fehler
steht in der Ergebniszeile und wird getrennt gezählt.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from ..calibration import CalibrationError, CameraCalibration, compensate

MODES = ("keine", "szene", "zustand")
LAGE_FRAME = 0

Reader = Callable[[str, str, int], np.ndarray]   # (state_id, Kamera, Bildnummer) -> BGR-Bild


@dataclass(frozen=True)
class LageResult:
    calibrations: dict[str, Any]
    drift_px: dict[str, float | None]
    fehler: str | None
    versatz_mm: dict[str, float] | None
    seconds: float


class LageProvider:
    def __init__(self, mode: str, base: Mapping[str, CameraCalibration],
                 references: Mapping[str, np.ndarray] | None = None) -> None:
        if mode not in MODES:
            raise ValueError(f"Unbekannter Lagemodus {mode!r}")
        if mode != "keine" and not references:
            raise ValueError("Lagekorrektur braucht Referenzbilder")
        self.mode = mode
        self.base = dict(sorted(base.items()))
        self.references = dict(references or {})
        self._cache: dict[tuple[str, str], tuple[dict, dict, str | None]] = {}

    def calibrations_for(self, placement: Any, reader: Reader) -> LageResult:
        started = time.perf_counter()
        if self.mode == "keine":
            return LageResult(dict(self.base), {}, None, None, 0.0)
        if self.mode == "szene":
            key = (placement.dataset_id, placement.scene_id)
            state_id = placement.empty_state_id
        else:
            key = (placement.dataset_id, placement.state_id)
            state_id = placement.state_id
        if self.mode == "szene" and key in self._cache:
            calibrations, drift, error = self._cache[key]
        else:
            calibrations, drift, error = self._compensate(state_id, reader)
            if self.mode == "szene":
                self._cache[key] = (calibrations, drift, error)
        versatz = None if error else self._offset(calibrations, placement)
        return LageResult(calibrations, drift, error, versatz, time.perf_counter() - started)

    def scene_calibrations(self, dataset_id: str, scene_id: str, empty_state_id: str | None,
                           reader: Reader) -> tuple[dict, float]:
        """Szenenkalibrierung unabhängig von Platzierungen; (Kalibrierungen, Sekunden)."""
        started = time.perf_counter()
        if self.mode != "szene":
            return dict(self.base), 0.0
        key = (dataset_id, scene_id)
        if key not in self._cache:
            self._cache[key] = self._compensate(empty_state_id, reader)
        return self._cache[key][0], time.perf_counter() - started

    def _compensate(self, state_id: str | None, reader: Reader):
        if state_id is None:
            return dict(self.base), {c: None for c in self.base}, "kein leerer Zustand vor der Szene"
        sessions: dict[str, Any] = {}
        drift: dict[str, float | None] = {}
        errors: list[str] = []
        for camera, base in self.base.items():
            try:
                session = compensate(base, self.references[camera], reader(state_id, camera, LAGE_FRAME))
            except (CalibrationError, cv2.error) as exc:
                drift[camera] = None
                errors.append(f"{camera}: {exc}")
                continue
            sessions[camera] = session
            drift[camera] = float(session.drift_px)
        if errors:
            return dict(self.base), drift, "; ".join(errors)
        return sessions, drift, None

    def _offset(self, calibrations: Mapping[str, Any], placement: Any) -> dict[str, float] | None:
        """Spitzenversatz in mm gegenüber `keine` an der bestätigten Position."""
        if placement.x_mm is None or placement.y_mm is None:
            return None
        point = np.array([placement.x_mm, placement.y_mm], float)
        result = {}
        for camera, calibration in calibrations.items():
            pixel = calibration.to_image([point])
            result[camera] = float(np.hypot(*(self.base[camera].to_board(pixel)[0] - point)))
        return result
