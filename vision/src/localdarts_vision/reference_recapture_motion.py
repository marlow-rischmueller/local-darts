"""E-92: Bewegungsmaß ausschließlich für die manuelle Leerbildaufnahme."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import cv2
import numpy as np

from .calibration import CalibrationError, CameraCalibration, SessionCalibration
from .detection.machine import DetectionMachine, Frames


STRUCTURED_THRESHOLD_RATIO = 5 / 6  # Der Hochpass dämpft auch schmale, kontrastarme Objektkanten.
RECAPTURE_INSIDE_MIN_PX = 16  # HW1: maximal 9 bei leeren Paaren, 5 gegenüber dem ersten Satz.


@dataclass(frozen=True)
class MotionCount:
    changed_px: int
    roi_px: int
    structured_outside_px: int = 0
    comparable: bool = True
    masked: bool = False


@dataclass(frozen=True)
class MotionFrameSet:
    """One camera snapshot and its lazily reduced images for later comparisons."""

    images: Frames
    reduced: Frames = field(default_factory=dict)


class RecaptureMotion:
    def __init__(self, machine: DetectionMachine, *, base_calibrations: dict[str, CameraCalibration] | None = None):
        self._machine = machine
        self._config = machine._config
        self._base_calibrations = base_calibrations or {}
        self._regions = {}

    def moving_cameras(self, counts: dict[str, MotionCount], *, inside_limit: bool = True) -> set[str]:
        minimum = self._config.motion_min_px
        return {cid for cid, count in counts.items()
                if not count.comparable or count.changed_px + count.structured_outside_px >= minimum
                or (inside_limit and count.masked and count.changed_px >= RECAPTURE_INSIDE_MIN_PX)}

    def prepare(self) -> None:
        """Build the regions of the initially installed calibration without reading camera images."""
        step = max(1, self._config.scale_divisor)
        for cid, calibration in self._machine._calibrations.items():
            if calibration is not None:
                shape = calibration.image_size[::-1]
                self._region(cid, shape, tuple(max(1, size // step) for size in shape))

    def _small(self, frames: MotionFrameSet, cid: str) -> np.ndarray:
        if cid not in frames.reduced:
            frames.reduced[cid] = self._machine._reduce(frames.images[cid])
        return frames.reduced[cid]

    def measure(self, previous: Frames | MotionFrameSet, current: Frames | MotionFrameSet, *,
                inside_only: bool = False) -> dict[str, MotionCount]:
        """Rohänderungen innen und strukturierte Änderungen außen. Unpassende Paare gelten als bewegt."""
        previous = previous if isinstance(previous, MotionFrameSet) else MotionFrameSet(previous)
        current = current if isinstance(current, MotionFrameSet) else MotionFrameSet(current)
        counts = {}
        for cid in self._machine._calibrations:
            a, b = previous.images.get(cid), current.images.get(cid)
            if a is None or b is None or a.shape != b.shape or a.dtype != b.dtype:
                counts[cid] = MotionCount(0, 0, comparable=False)
                continue
            before, after = self._small(previous, cid), self._small(current, cid)
            region, pixels = self._region(cid, b.shape[:2], after.shape[:2])
            changed = self._machine._difference(before, after) > self._config.motion_threshold
            if region is None:
                counts[cid] = MotionCount(int(np.count_nonzero(changed)), pixels)
                continue
            structured = 0
            if not inside_only:
                outside = changed & ~region
                if outside.any():
                    structured = self._structured_motion(before, after, outside)
            counts[cid] = MotionCount(int(np.count_nonzero(changed & region)), pixels, structured, masked=True)
        return counts

    def measure_first(self, first: Frames | MotionFrameSet, current: Frames | MotionFrameSet) -> dict[str, MotionCount]:
        first = first if isinstance(first, MotionFrameSet) else MotionFrameSet(first)
        current = current if isinstance(current, MotionFrameSet) else MotionFrameSet(current)
        counts = self.measure(first, current, inside_only=True)
        # Keep the first frame fixed. A synchronous brightening/dimming of all
        # views may explain a broad change, but every local residual still counts.
        if not all(count.masked and count.changed_px >= 0.5 * count.roi_px for count in counts.values()):
            return counts
        adjusted = {}
        for cid, a in first.images.items():
            if cid not in counts:
                continue
            b = current.images[cid]
            samples = b[::16, ::16].astype(np.int16) - a[::16, ::16].astype(np.int16)
            offset = int(np.median(samples))
            if abs(offset) <= self._config.motion_threshold:
                return counts
            adjusted[cid] = cv2.add(a, (float(offset),) * 4)
        return self.measure(adjusted, current, inside_only=True)

    def _structured_motion(self, before: np.ndarray, after: np.ndarray, outside: np.ndarray) -> int:
        signed = cv2.subtract(after, before, dtype=cv2.CV_32F)
        smooth = cv2.GaussianBlur(signed, (0, 0), self._config.detection.motion_background_sigma_px)
        raw = signed[outside]
        residual = raw - smooth[outside]
        threshold = self._config.motion_threshold
        structured = ((np.abs(raw) > threshold) & (raw * residual > 0)
                      & (np.abs(residual) > threshold * STRUCTURED_THRESHOLD_RATIO))
        if structured.ndim == 2:
            structured = structured.any(axis=1)
        return int(np.count_nonzero(structured))

    def _region(self, cid: str, shape: tuple[int, int],
                reduced_shape: tuple[int, int]) -> tuple[np.ndarray | None, int]:
        calibration = self._machine._calibrations[cid]
        key = cid, shape, reduced_shape
        cached = self._regions.get(key)
        if cached is not None and cached[0] is calibration:
            return cached[1]
        # Ohne passende Geometrie bleibt das Vollbild die konservative Messfläche.
        region = None
        pixels = math.prod(reduced_shape)
        if calibration is not None and calibration.image_size == shape[::-1]:
            try:
                candidate = self._build_region(self._compensated(cid, calibration), shape, reduced_shape)
                area = int(np.count_nonzero(candidate))
                if area >= max(1, self._config.motion_min_px):
                    region, pixels = candidate, area
            except CalibrationError:
                pass
        result = region, pixels
        self._regions[key] = (calibration, result)
        return result

    def _compensated(self, cid: str, calibration: CameraCalibration | SessionCalibration) -> CameraCalibration:
        if isinstance(calibration, SessionCalibration):
            return calibration.calibration
        base = self._base_calibrations.get(cid)
        if calibration.projection is None or base is None:
            return calibration
        # Der Worker speichert H_Sitzung = Korrektur @ H_Basis. Dieselbe Korrektur gilt im radialen Modell.
        correction = calibration.homography @ np.linalg.inv(base.homography)
        projection = replace(calibration.projection, homography_undistorted=correction @ base.mapping_homography)
        return replace(calibration, projection=projection)

    def _build_region(self, calibration: CameraCalibration, shape: tuple[int, int],
                      reduced_shape: tuple[int, int]) -> np.ndarray:
        height, width = shape
        y, x = np.ogrid[:height, :width]
        inverse = calibration._inverse_homography
        projection = calibration.projection
        if projection is not None:
            # Pixel gleichen Abstands vom optischen Zentrum teilen sich die Inversion.
            cx, cy = projection.center_px
            dx, dy = x - cx, y - cy
            squared_radii, indices = np.unique(dx**2 + dy**2, return_inverse=True)
            radii = np.sqrt(squared_radii)
            radial_points = np.column_stack((cx + radii, np.full_like(radii, cy)))
            undistorted_radii = calibration.undistort(radial_points)[:, 0] - cx
            factors = np.divide(undistorted_radii, radii, out=np.ones_like(radii), where=radii > 0)
            factor = factors[indices].reshape(shape)
            x, y = cx + dx * factor, cy + dy * factor
        bx = inverse[0, 0] * x + inverse[0, 1] * y + inverse[0, 2]
        by = inverse[1, 0] * x + inverse[1, 1] * y + inverse[1, 2]
        scale = inverse[2, 0] * x + inverse[2, 1] * y + inverse[2, 2]
        # Der inverse homogene Faktor hat auf der Board-Seite das Vorzeichen des Bull-Projektionsfaktors.
        config = self._config.detection
        inside = ((scale * calibration.mapping_homography[2, 2] > 0)
                  & (np.hypot(bx, by) <= config.motion_roi_radius_mm * np.abs(scale)))
        full = inside.astype(np.uint8) * 255
        if config.motion_roi_dilate_px:
            size = 2 * config.motion_roi_dilate_px + 1
            full = cv2.dilate(full, np.ones((size, size), np.uint8))
        return cv2.resize(full, reduced_shape[::-1], interpolation=cv2.INTER_AREA) > 0
