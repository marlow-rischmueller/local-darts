"""Sitzungskompensation (Drift) per SIFT im Board-Bereich; gilt nur im Speicher."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import cached_property

import cv2
import numpy as np

from .board import BoardGeometry
from .model import CalibrationError, CameraCalibration

MASK_RADIUS_FRACTION = 0.98  # Anteil von double_outer_r: nur Merkmale auf der physischen Scheibe
MASK_POLY_POINTS = 90
SUPPORT_RADII_MM = (50.0, 100.0, 165.0)
SUPPORT_ANGLES = 12
SIFT_CONTRAST_THRESHOLD = 0.02
LOWE_RATIO = 0.8
MIN_MATCHES = 24
MIN_INLIERS = 24
MIN_INLIER_RATIO = 0.5  # Inlier / eindeutige Treffer
MIN_QUADRANTS = 3  # Quadranten um den Bull mit ausreichend Inliern
MIN_INLIERS_PER_QUADRANT = 8
MIN_QUADRANT_RADIUS_MM = 40.0  # nur Inlier abseits des Bull zählen: ein lokales Stück darf nicht genügen
RANSAC_THRESHOLD_PX = 3.0


class InsufficientDriftEvidence(CalibrationError):
    """Zu wenig passende Boardmerkmale für eine belastbare Driftbestimmung."""


class ExcessiveDrift(CalibrationError):
    """Gemessene Drift oberhalb der vorhandenen Kompensationsgrenze."""


@dataclass(frozen=True)
class DriftConfig:
    max_drift_px: float = 12.0


@dataclass(frozen=True)
class SessionCalibration:
    base: CameraCalibration
    homography: np.ndarray
    correction: np.ndarray
    drift_px: float

    @cached_property
    def calibration(self) -> CameraCalibration:
        """Kalibrierung mit der Korrektur in der Domäne des jeweiligen Modells."""
        projection = self.base.projection
        if projection is not None:
            projection = replace(projection, homography_undistorted=self.correction @ self.base.mapping_homography)
        return replace(self.base, homography=self.homography, projection=projection)

    @property
    def camera_id(self):
        return self.base.camera_id

    @property
    def image_size(self):
        return self.base.image_size

    def to_image(self, points_mm) -> np.ndarray:
        return self.calibration.to_image(points_mm)

    def to_board(self, points_px) -> np.ndarray:
        return self.calibration.to_board(points_px)

    def mm_per_px(self, point_mm) -> float:
        return self.calibration.mm_per_px(point_mm)

    def cropped(self, offset_px, image_size) -> CameraCalibration:
        return self.calibration.cropped(offset_px, image_size)


def _board_mask(shape: tuple[int, int], base: CameraCalibration) -> np.ndarray:
    radius = MASK_RADIUS_FRACTION * BoardGeometry().double_outer_r
    ang = np.linspace(0.0, 2 * math.pi, MASK_POLY_POINTS, endpoint=False)
    ring = np.stack([radius * np.sin(ang), radius * np.cos(ang)], axis=1)
    poly = np.round(base.to_image(ring)).astype(np.int32)
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [poly], 255)
    return mask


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
    kp1, d1 = sift.detectAndCompute(ref, _board_mask(ref.shape, base))
    kp2, d2 = sift.detectAndCompute(cur, _board_mask(cur.shape, base))
    if d1 is None or d2 is None or len(kp1) < MIN_MATCHES or len(kp2) < MIN_MATCHES:
        raise InsufficientDriftEvidence("zu wenige Merkmale im Board-Bereich für die Driftbestimmung")
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(d1, d2, k=2)
    best: dict[int, cv2.DMatch] = {}  # jedes Framemerkmal höchstens einmal (Mehrfachtreffer begrenzen)
    for m in pairs:
        if len(m) == 2 and m[0].distance < LOWE_RATIO * m[1].distance:
            if m[0].trainIdx not in best or m[0].distance < best[m[0].trainIdx].distance:
                best[m[0].trainIdx] = m[0]
    good = list(best.values())
    if len(good) < MIN_MATCHES:
        raise InsufficientDriftEvidence(f"zu wenige Merkmalspaare ({len(good)}) für die Driftbestimmung")
    src = np.float32([kp1[m.queryIdx].pt for m in good])
    dst = np.float32([kp2[m.trainIdx].pt for m in good])
    # RANSAC threshold is measured in undistorted pixels for radial models.
    fit_src, fit_dst = (src, dst) if base.projection is None else (base.undistort(src), base.undistort(dst))
    corr, inl = cv2.findHomography(fit_src, fit_dst, cv2.RANSAC, RANSAC_THRESHOLD_PX)
    if corr is None or inl is None:
        raise InsufficientDriftEvidence("Driftbestimmung nicht belastbar (keine Korrektur gefunden)")
    inliers = inl.ravel().astype(bool)
    if int(inliers.sum()) < MIN_INLIERS or inliers.sum() / len(good) < MIN_INLIER_RATIO:
        raise InsufficientDriftEvidence(f"Driftbestimmung nicht belastbar ({int(inliers.sum())} von {len(good)} Inliern)")
    rel = base.to_board(src[inliers])  # Board-mm um den Bull
    rel = rel[np.hypot(rel[:, 0], rel[:, 1]) >= MIN_QUADRANT_RADIUS_MM]
    quadrants = [
        int(np.sum(((rel[:, 0] >= 0) == qx) & ((rel[:, 1] >= 0) == qy)))
        for qx in (False, True)
        for qy in (False, True)
    ]
    if sum(q >= MIN_INLIERS_PER_QUADRANT for q in quadrants) < MIN_QUADRANTS:
        raise InsufficientDriftEvidence(f"Inlier nicht über die Scheibe verteilt (je Quadrant {quadrants})")
    if not np.all(np.isfinite(corr)) or abs(corr[2, 2]) < 1e-12:
        raise CalibrationError("Driftbestimmung ergab ungültige Korrektur")
    corr = corr / corr[2, 2]

    support = [(0.0, 0.0)]
    for r in SUPPORT_RADII_MM:
        for k in range(SUPPORT_ANGLES):
            a = 2 * math.pi * k / SUPPORT_ANGLES
            support.append((r * math.sin(a), r * math.cos(a)))
    before = base.to_image(np.array(support))
    undistorted = base.undistort(before)
    v = corr @ np.vstack([undistorted.T, np.ones(len(before))])
    after = (v[:2] / v[2]).T
    if base.projection is not None:
        after = base.projection.distort(after)
    drift = float(np.linalg.norm(after - before, axis=1).max())
    if drift > config.max_drift_px:
        raise ExcessiveDrift(f"Drift {drift:.1f} px überschreitet Grenze {config.max_drift_px:.1f} px")
    return SessionCalibration(base, corr @ base.homography, corr, drift)
