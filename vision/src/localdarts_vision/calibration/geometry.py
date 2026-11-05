"""Direkte Geometriemessung je Sektor (ohne Modellfit) und Basiswert je Kamera.

Die Messung erkennt Veränderung gegenüber einem Basiswert; sie beweist keine absolute Genauigkeit.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .board import SEGMENT_ORDER, BoardGeometry
from .model import CalibrationError, CameraCalibration

RADIAL_RAY_OFFSETS_DEG = (-5.0, -2.5, 0.0, 2.5, 5.0)
RADIAL_MIN_RAYS = 3
RADIAL_PAD_MM = 8.0
RADIAL_STEP_MM = 0.1
RING_MIN_CONTRAST = 30.0  # |R-G| Ring gegen Umgebung
WIRE_RADIUS_MM = 130.0  # Messradius des Sektordrahts (Einzelfelder schwarz/creme)
WIRE_HALF_WINDOW_DEG = 5.0
WIRE_STEP_DEG = 0.1
WIRE_PLATEAU_DEG = 2.5
WIRE_MIN_CONTRAST = 60.0  # Helligkeitsunterschied der Nachbarfelder
BLUR_SIGMA_PX = 0.8
QUANTILE = 0.9
MIN_SECTORS_USED = 14  # von 20; weniger: nicht auswertbar
MAX_BASELINE_DELTA_MM = 1.5
MAX_ABSOLUTE_ERROR_MM = 8.0  # ohne Basiswert; deckt die echten Kalibrierungen vom 05.11.2026 ab


@dataclass(frozen=True)
class GeometryMeasurement:
    geometry_error_mm: float | None  # None, wenn zu wenige Sektoren auswertbar
    sectors_used: int
    per_sector: np.ndarray  # (20, 2): radial, tangential in mm (NaN = nicht auswertbar)


@dataclass(frozen=True)
class CalibrationBaseline:
    camera_id: str
    geometry_error_mm: float
    measured_at: str
    calibration_created_at: str
    # Messwerte je Sektor (radial, tangential; None = nicht auswertbar). Ermöglichen den Vergleich als Vektorfeld:
    # eine Verschiebung kann das skalare 90-%-Quantil senken, das Differenzfeld erkennt sie trotzdem.
    per_sector_mm: tuple[tuple[float | None, float | None], ...] | None = None


def _remap(img: np.ndarray, pts: np.ndarray) -> np.ndarray:
    pts = pts.astype(np.float32)
    return cv2.remap(
        img, pts[:, 0].reshape(-1, 1), pts[:, 1].reshape(-1, 1), cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT, borderValue=np.nan,
    ).ravel()


def measure_geometry(
    calibration: CameraCalibration, frame: np.ndarray, geometry: BoardGeometry = BoardGeometry()
) -> GeometryMeasurement:
    """Radiale Abweichung der äußeren Doppelkante und tangentiale Abweichung des Sektordrahts je Sektor."""
    img = cv2.GaussianBlur(frame.astype(np.float32), (0, 0), BLUR_SIGMA_PX)
    red_green = img[..., 2] - img[..., 1]
    gray = img.mean(axis=2)
    n = len(SEGMENT_ORDER)
    per = np.full((n, 2), np.nan)
    lo, hi = geometry.double_inner_r, geometry.double_outer_r
    radii = np.arange(lo - RADIAL_PAD_MM, hi + RADIAL_PAD_MM, RADIAL_STEP_MM)
    pad = int(round(2.0 / RADIAL_STEP_MM))
    centre = (lo + hi) / 2.0
    angs = np.arange(-WIRE_HALF_WINDOW_DEG, WIRE_HALF_WINDOW_DEG, WIRE_STEP_DEG)
    for i in range(n):
        edges = []
        for off in RADIAL_RAY_OFFSETS_DEG:
            phi = math.radians(18.0 * i + off)
            prof = _remap(red_green, calibration.to_image(np.stack([radii * math.sin(phi), radii * math.cos(phi)], 1)))
            if not np.all(np.isfinite(prof)):
                continue
            mid = prof[np.abs(radii - centre) < 1.5].mean()
            outside = np.r_[prof[:pad], prof[-pad:]].mean()
            if abs(mid - outside) < RING_MIN_CONTRAST:
                continue
            above = np.where((prof - (mid + outside) / 2.0) * np.sign(mid - outside) > 0)[0]
            if len(above):
                edges.append(radii[above[-1]] - hi)
        if len(edges) >= RADIAL_MIN_RAYS:
            per[i, 0] = float(np.median(edges))
        phi = np.radians(18.0 * i + 9.0 + angs)
        wire = np.stack([WIRE_RADIUS_MM * np.sin(phi), WIRE_RADIUS_MM * np.cos(phi)], 1)
        prof = _remap(gray, calibration.to_image(wire))
        if np.all(np.isfinite(prof)):
            left = prof[angs < -WIRE_PLATEAU_DEG].mean()
            right = prof[angs >= WIRE_PLATEAU_DEG].mean()
            if abs(right - left) >= WIRE_MIN_CONTRAST:
                above = np.where((prof - (left + right) / 2.0) * np.sign(right - left) > 0)[0]
                if len(above):
                    per[i, 1] = math.radians(angs[above[0]]) * WIRE_RADIUS_MM
    err = np.hypot(per[:, 0], per[:, 1])
    used = int(np.isfinite(err).sum())
    value = float(np.nanquantile(err, QUANTILE)) if used >= MIN_SECTORS_USED else None
    return GeometryMeasurement(value, used, per)


def make_baseline(calibration: CameraCalibration, frame: np.ndarray) -> CalibrationBaseline:
    m = measure_geometry(calibration, frame)
    if m.geometry_error_mm is None:
        raise CalibrationError(f"Basiswert nicht messbar (nur {m.sectors_used} Sektoren auswertbar)")
    return CalibrationBaseline(
        calibration.camera_id,
        m.geometry_error_mm,
        datetime.now(timezone.utc).isoformat(timespec="seconds"),
        calibration.created_at,
        _pack(m.per_sector),
    )


def _pack(per: np.ndarray) -> tuple[tuple[float | None, float | None], ...]:
    return tuple(tuple(None if not math.isfinite(v) else float(v) for v in row) for row in per)


def _unpack(packed) -> np.ndarray:
    return np.array([[np.nan if v is None else v for v in row] for row in packed], dtype=float)


def change_from_baseline(baseline: CalibrationBaseline, measurement: GeometryMeasurement) -> float | None:
    """90-%-Quantil des Betrags der Sektor-Differenzvektoren gegen den Basiswert; None, wenn zu wenige Sektoren."""
    if baseline.per_sector_mm is None:
        if measurement.geometry_error_mm is None:
            return None
        return abs(measurement.geometry_error_mm - baseline.geometry_error_mm)  # Rückfall: nur skalar
    diff = measurement.per_sector - _unpack(baseline.per_sector_mm)
    mag = np.hypot(diff[:, 0], diff[:, 1])
    if int(np.isfinite(mag).sum()) < MIN_SECTORS_USED:
        return None
    return float(np.nanquantile(mag, QUANTILE))


def baseline_matches(baseline: CalibrationBaseline, calibration: CameraCalibration) -> bool:
    return baseline.camera_id == calibration.camera_id and baseline.calibration_created_at == calibration.created_at


def save_baseline(path, baseline: CalibrationBaseline) -> None:
    """Schreibt den Basiswert atomar in eine eigene Datei (nie in board.json)."""
    path = Path(path)
    if path.name == "board.json":
        raise CalibrationError("Basiswert darf nicht in board.json gespeichert werden")
    data = {
        "camera_id": baseline.camera_id,
        "geometry_error_mm": baseline.geometry_error_mm,
        "measured_at": baseline.measured_at,
        "calibration_created_at": baseline.calibration_created_at,
        "per_sector_mm": baseline.per_sector_mm,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load_baseline(path) -> CalibrationBaseline:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        value = float(data["geometry_error_mm"])
        if not math.isfinite(value) or value < 0:
            raise ValueError("geometry_error_mm")
        packed = data.get("per_sector_mm")
        if packed is not None:
            packed = tuple(tuple(None if v is None else float(v) for v in row) for row in packed)
            if len(packed) != len(SEGMENT_ORDER) or any(len(row) != 2 for row in packed):
                raise ValueError("per_sector_mm")
        return CalibrationBaseline(
            str(data["camera_id"]), value, str(data["measured_at"]), str(data["calibration_created_at"]), packed
        )
    except (OSError, UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        raise CalibrationError(f"Basiswert nicht lesbar: {path}: {exc}") from exc
