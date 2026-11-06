"""Direkte Geometriemessung je Sektor (ohne Modellfit) und Basiswert je Kamera.

Die Messung erkennt Veränderung gegenüber einem Basiswert; sie beweist keine absolute Genauigkeit.
"""
from __future__ import annotations

import hashlib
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
RING_MIN_CONTRAST = 30.0  # |R-G| Ring gegen Umgebung, nach Helligkeitsnormierung
EXPOSURE_TARGET = 110.0  # Zielhelligkeit der Einzelfelder nach der Normierung
EXPOSURE_RADII_MM = (60.0, 135.0)  # Einzelfeldproben zur Bestimmung der Belichtung
EXPOSURE_ANGLES_DEG = (-4.0, 4.0)
SATURATED = 250  # Kanalwerte ab hier gelten als gesättigt und werden bei der Helligkeit nicht gemittelt
WIRE_HYSTERESIS = 0.25  # Schmitt-Schwellen (relativ) für die Übergangszählung im Drahtprofil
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
    # Messwerte je Sektor (radial, tangential; None = nicht auswertbar). Pflicht: Der Vergleich erfolgt als
    # Vektorfeld, weil eine Verschiebung das skalare 90-%-Quantil senken kann.
    per_sector_mm: tuple[tuple[float | None, float | None], ...]
    homography_hash: str  # Bindung an die normalisierte Homographie
    image_size: tuple[int, int]


def _remap(img: np.ndarray, pts: np.ndarray) -> np.ndarray:
    pts = pts.astype(np.float32)
    return cv2.remap(
        img, pts[:, 0].reshape(-1, 1), pts[:, 1].reshape(-1, 1), cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT, borderValue=np.nan,
    ).ravel()


def _brightness(img: np.ndarray) -> np.ndarray:
    """Mittel der nicht gesättigten Kanäle (gesättigte Kanäle verfälschen sonst die Kantenlage)."""
    ok = img < SATURATED
    count = ok.sum(axis=2)
    mean_ok = (img * ok).sum(axis=2) / np.maximum(count, 1)
    return np.where(count > 0, mean_ok, img.mean(axis=2))


def _exposure_scale(calibration: CameraCalibration, gray: np.ndarray) -> float:
    """Faktor, der die mediane Helligkeit der Einzelfelder auf EXPOSURE_TARGET bringt (Belichtungsnormierung)."""
    pts = np.array(
        [
            (r * math.sin(math.radians(18.0 * i + a)), r * math.cos(math.radians(18.0 * i + a)))
            for i in range(len(SEGMENT_ORDER))
            for r in EXPOSURE_RADII_MM
            for a in EXPOSURE_ANGLES_DEG
        ]
    )
    values = _remap(gray.astype(np.float32), calibration.to_image(pts))
    values = values[np.isfinite(values)]
    if len(values) == 0 or float(np.median(values)) < 1.0:
        return 1.0
    return EXPOSURE_TARGET / float(np.median(values))


def _single_transition(prof: np.ndarray, left: float, right: float) -> bool:
    """True, wenn das Profil genau einen Übergang von `left` nach `right` hat (Schmitt-Trigger)."""
    t = (prof - left) / (right - left)
    state, changes = 0, 0
    for v in t:
        if state == 0 and v > 1.0 - WIRE_HYSTERESIS:
            state, changes = 1, changes + 1
        elif state == 1 and v < WIRE_HYSTERESIS:
            state, changes = 0, changes + 1
    return changes == 1 and state == 1


def homography_hash(calibration: CameraCalibration) -> str:
    if calibration.projection is not None:
        # Versioned full mapping binding; preserve the old byte string for legacy files.
        payload = {"projection": calibration.projection.to_dict(), "image_size": calibration.image_size,
                   "geometry_convention": "ring_midlines_and_sector_transitions_v1"}
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(text.encode("ascii")).hexdigest()
    h = calibration.homography
    scale = h[2, 2] if abs(h[2, 2]) > 1e-12 else float(np.linalg.norm(h))
    text = ",".join("%.8g" % v for v in (h / scale).ravel())
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def measure_geometry(
    calibration: CameraCalibration, frame: np.ndarray, geometry: BoardGeometry = BoardGeometry()
) -> GeometryMeasurement:
    """Radiale Abweichung der äußeren Doppelkante und tangentiale Abweichung des Sektordrahts je Sektor."""
    img = cv2.GaussianBlur(frame.astype(np.float32), (0, 0), BLUR_SIGMA_PX)
    gray = _brightness(img)
    scale = _exposure_scale(calibration, gray)
    gray = gray * scale
    red_green = (img[..., 2] - img[..., 1]) * scale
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
            pts = calibration.to_image(np.stack([radii * math.sin(phi), radii * math.cos(phi)], 1))
            best = None  # (Kontrast, Profil): Rot/Grün oder Helligkeit, je nachdem, was den Ring besser abhebt
            for signal in (red_green, gray):
                prof = _remap(signal, pts)
                if not np.all(np.isfinite(prof)):
                    continue
                mid = prof[np.abs(radii - centre) < 1.5].mean()
                outside = prof[-pad:].mean()  # Außenseite des Doppelrings
                contrast = abs(mid - outside)
                if contrast >= RING_MIN_CONTRAST and (best is None or contrast > best[0]):
                    best = (contrast, prof, mid, outside)
            if best is None:
                continue
            _, prof, mid, outside = best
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
            if abs(right - left) >= WIRE_MIN_CONTRAST and _single_transition(prof, left, right):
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
        homography_hash(calibration),
        calibration.image_size,
    )


def _pack(per: np.ndarray) -> tuple[tuple[float | None, float | None], ...]:
    return tuple(tuple(None if not math.isfinite(v) else float(v) for v in row) for row in per)


def _unpack(packed) -> np.ndarray:
    return np.array([[np.nan if v is None else v for v in row] for row in packed], dtype=float)


def change_from_baseline(baseline: CalibrationBaseline, measurement: GeometryMeasurement) -> float | None:
    """90-%-Quantil des Betrags der Sektor-Differenzvektoren gegen den Basiswert.

    None, wenn weniger als MIN_SECTORS_USED gemeinsame auswertbare Sektoren vorliegen oder das Ergebnis nicht endlich ist.
    """
    if baseline.per_sector_mm is None or len(baseline.per_sector_mm) != len(SEGMENT_ORDER):
        return None
    diff = measurement.per_sector - _unpack(baseline.per_sector_mm)
    mag = np.hypot(diff[:, 0], diff[:, 1])
    finite = np.isfinite(mag)
    if int(finite.sum()) < MIN_SECTORS_USED:
        return None
    value = float(np.quantile(mag[finite], QUANTILE))
    return value if math.isfinite(value) else None


def baseline_matches(baseline: CalibrationBaseline, calibration: CameraCalibration) -> bool:
    return (
        baseline.camera_id == calibration.camera_id
        and baseline.calibration_created_at == calibration.created_at
        and baseline.homography_hash == homography_hash(calibration)
        and tuple(baseline.image_size) == tuple(calibration.image_size)
    )


def save_baseline(path, baseline: CalibrationBaseline) -> None:
    """Schreibt den Basiswert atomar in eine eigene Datei (nie in board.json)."""
    path = Path(path)
    board = path.parent / "board.json"
    if path.name.casefold() == "board.json" or (board.exists() and path.exists() and os.path.samefile(path, board)):
        raise CalibrationError("Basiswert darf nicht in board.json gespeichert werden")
    data = {
        "camera_id": baseline.camera_id,
        "geometry_error_mm": baseline.geometry_error_mm,
        "measured_at": baseline.measured_at,
        "calibration_created_at": baseline.calibration_created_at,
        "per_sector_mm": baseline.per_sector_mm,
        "homography_hash": baseline.homography_hash,
        "image_size": list(baseline.image_size),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    os.replace(tmp, path)


def _finite(value) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nicht endliche Zahl")
    return number


def load_baseline(path) -> CalibrationBaseline:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        value = _finite(data["geometry_error_mm"])
        if value < 0:
            raise ValueError("geometry_error_mm")
        raw = data["per_sector_mm"]  # Pflichtfeld
        if not isinstance(raw, list) or len(raw) != len(SEGMENT_ORDER):
            raise ValueError("per_sector_mm")
        packed = []
        for row in raw:
            if not isinstance(row, list) or len(row) != 2:
                raise ValueError("per_sector_mm")
            packed.append(tuple(None if v is None else _finite(v) for v in row))
        if sum(all(v is not None for v in row) for row in packed) < MIN_SECTORS_USED:
            raise ValueError("zu wenige auswertbare Sektoren im Basiswert")
        size = data["image_size"]
        digest = data["homography_hash"]
        if not isinstance(digest, str) or not digest:
            raise ValueError("homography_hash")
        return CalibrationBaseline(
            str(data["camera_id"]),
            value,
            str(data["measured_at"]),
            str(data["calibration_created_at"]),
            tuple(packed),
            digest,
            (int(size[0]), int(size[1])),
        )
    except (OSError, UnicodeDecodeError, ValueError, KeyError, TypeError, IndexError) as exc:
        raise CalibrationError(f"Basiswert nicht lesbar: {path}: {exc}") from exc
