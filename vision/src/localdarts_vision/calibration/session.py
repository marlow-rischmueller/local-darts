"""Sitzungskompensation (Drift) per SIFT im Board-Bereich; gilt nur im Speicher."""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .model import CalibrationError, CameraCalibration

MASK_RADIUS_MM = 175.0  # etwas größer als der Doppelring
MASK_POLY_POINTS = 90
SUPPORT_RADII_MM = (50.0, 100.0, 165.0)
SUPPORT_ANGLES = 12
SIFT_CONTRAST_THRESHOLD = 0.02
LOWE_RATIO = 0.8
MIN_MATCHES = 12
MIN_INLIERS = 10
RANSAC_THRESHOLD_PX = 3.0
MASK_MARGIN_PX = 10


@dataclass(frozen=True)
class DriftConfig:
    max_drift_px: float = 12.0


@dataclass(frozen=True)
class SessionCalibration:
    base: CameraCalibration
    homography: np.ndarray
    correction: np.ndarray
    drift_px: float


def _board_mask(shape: tuple[int, int], base: CameraCalibration, margin_px: float) -> np.ndarray:
    ang = np.linspace(0.0, 2 * math.pi, MASK_POLY_POINTS, endpoint=False)
    ring = np.stack([MASK_RADIUS_MM * np.sin(ang), MASK_RADIUS_MM * np.cos(ang)], axis=1)
    poly = np.round(base.to_image(ring)).astype(np.int32)
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [poly], 255)
    k = int(round(2 * margin_px)) | 1
    return cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))


def _gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def compensate(
    base: CameraCalibration,
    reference_image: np.ndarray,
    frame: np.ndarray,
    config: DriftConfig = DriftConfig(),
) -> SessionCalibration:
    ref, cur = _gray(reference_image), _gray(frame)
    sift = cv2.SIFT_create(contrastThreshold=SIFT_CONTRAST_THRESHOLD)
    kp1, d1 = sift.detectAndCompute(ref, _board_mask(ref.shape, base, MASK_MARGIN_PX))
    kp2, d2 = sift.detectAndCompute(cur, _board_mask(cur.shape, base, MASK_MARGIN_PX + config.max_drift_px))
    if d1 is None or d2 is None or len(kp1) < MIN_MATCHES or len(kp2) < MIN_MATCHES:
        raise CalibrationError("zu wenige Merkmale im Board-Bereich für die Driftbestimmung")
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(d1, d2, k=2)
    good = [m[0] for m in pairs if len(m) == 2 and m[0].distance < LOWE_RATIO * m[1].distance]
    if len(good) < MIN_MATCHES:
        raise CalibrationError(f"zu wenige Merkmalspaare ({len(good)}) für die Driftbestimmung")
    src = np.float32([kp1[m.queryIdx].pt for m in good])
    dst = np.float32([kp2[m.trainIdx].pt for m in good])
    corr, inl = cv2.findHomography(src, dst, cv2.RANSAC, RANSAC_THRESHOLD_PX)
    if corr is None or inl is None or int(inl.sum()) < MIN_INLIERS:
        raise CalibrationError("Driftbestimmung nicht belastbar (zu wenige Inlier)")
    if not np.all(np.isfinite(corr)) or abs(corr[2, 2]) < 1e-12:
        raise CalibrationError("Driftbestimmung ergab ungültige Korrektur")
    corr = corr / corr[2, 2]

    support = [(0.0, 0.0)]
    for r in SUPPORT_RADII_MM:
        for k in range(SUPPORT_ANGLES):
            a = 2 * math.pi * k / SUPPORT_ANGLES
            support.append((r * math.sin(a), r * math.cos(a)))
    before = base.to_image(np.array(support))
    v = corr @ np.vstack([before.T, np.ones(len(before))])
    after = (v[:2] / v[2]).T
    drift = float(np.linalg.norm(after - before, axis=1).max())
    if drift > config.max_drift_px:
        raise CalibrationError(f"Drift {drift:.1f} px überschreitet Grenze {config.max_drift_px:.1f} px")
    return SessionCalibration(base, corr @ base.homography, corr, drift)
