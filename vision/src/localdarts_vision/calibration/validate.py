"""Orientierungsprüfung anhand der Rot/Grün-Abfolge der Doppel- und Triple-Ringe."""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np

from .board import SEGMENT_ORDER, sector_point
from .model import CameraCalibration

RING_RADII_MM = (103.0, 166.0)  # Mitte Triple- und Doppelring
ARC_OFFSETS_DEG = (-4.0, 0.0, 4.0)
BLUR_SIGMA_PX = 1.0
MIN_CONTRAST = 20.0  # minimaler |R-G|-Betrag, damit ein Sektor zählt
MIN_USABLE_SECTORS = 16
MIN_AGREEMENT = 0.85


class CalibrationStatus(Enum):
    GUELTIG = "gueltig"
    GESPIEGELT = "gespiegelt"
    ORIENTIERUNG_UNKLAR = "orientierung_unklar"
    DRIFT = "drift"
    UNGUELTIG = "ungueltig"


@dataclass(frozen=True)
class ValidationResult:
    status: CalibrationStatus
    rotation_steps: int | None
    details: str


def is_mirrored(calibration: CameraCalibration) -> bool:
    """True, wenn 20 -> 6 -> 3 im Bild gegen den Uhrzeigersinn umläuft."""
    a, b, c = calibration.to_image(np.array([sector_point(n, 100.0) for n in (20, 6, 3)]))
    cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
    return bool(cross < 0.0)  # Bild-y zeigt nach unten: positiv = im Uhrzeigersinn


def sector_scores(calibration: CameraCalibration, frame: np.ndarray) -> np.ndarray:
    """Median von R-G an den Ringmitten je Sektorposition (Index = Position im Uhrzeigersinn ab 20)."""
    img = cv2.GaussianBlur(frame.astype(np.float32), (0, 0), BLUR_SIGMA_PX)
    h, w = img.shape[:2]
    scores = np.zeros(len(SEGMENT_ORDER))
    for i in range(len(SEGMENT_ORDER)):
        samples = []
        for r in RING_RADII_MM:
            for off in ARC_OFFSETS_DEG:
                a = math.radians(18.0 * i + off)
                p = calibration.to_image(np.array([[r * math.sin(a), r * math.cos(a)]]))[0]
                x, y = int(round(p[0])), int(round(p[1]))
                if 0 <= x < w and 0 <= y < h:
                    samples.append(float(img[y, x, 2]) - float(img[y, x, 1]))  # BGR: R - G
        scores[i] = float(np.median(samples)) if samples else 0.0
    return scores


def validate_orientation(calibration: CameraCalibration, frame: np.ndarray) -> ValidationResult:
    if frame is None or frame.ndim != 3 or frame.shape[2] < 3 or frame.size == 0:
        return ValidationResult(CalibrationStatus.UNGUELTIG, None, "Farbbild (BGR) erforderlich")
    scores = sector_scores(calibration, frame)
    usable = np.abs(scores) >= MIN_CONTRAST
    n_usable = int(usable.sum())
    if n_usable < MIN_USABLE_SECTORS:
        return ValidationResult(
            CalibrationStatus.ORIENTIERUNG_UNKLAR,
            None,
            f"nur {n_usable} von 20 Sektoren mit ausreichendem Rot/Grün-Kontrast",
        )
    expected = np.where(np.arange(len(SEGMENT_ORDER)) % 2 == 0, 1.0, -1.0)  # gerade Position: rot
    agreement = float(np.mean(np.sign(scores[usable]) == expected[usable]))
    if agreement >= MIN_AGREEMENT:
        return ValidationResult(CalibrationStatus.GUELTIG, 0, f"Farbmuster passt ({agreement:.0%})")
    if 1.0 - agreement >= MIN_AGREEMENT:
        return ValidationResult(
            CalibrationStatus.ORIENTIERUNG_UNKLAR,
            1,
            "Farbmuster um eine ungerade Sektorzahl verdreht (genaue Zahl farblich nicht bestimmbar)",
        )
    return ValidationResult(
        CalibrationStatus.ORIENTIERUNG_UNKLAR, None, f"Farbmuster uneindeutig (Übereinstimmung {agreement:.0%})"
    )
