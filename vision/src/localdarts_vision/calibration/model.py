"""Kalibrierungsmodell: Homographie Board-Millimeter -> Bildpixel."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MAX_HOMOGRAPHY_CONDITION = 1e9
CALIBRATION_FILE = "board.json"


class CalibrationError(Exception):
    """Kalibrierung fehlt, ist fehlerhaft oder nicht verwendbar."""


def _project(h: np.ndarray, pts) -> np.ndarray:
    pts = np.asarray(pts, dtype=float).reshape(-1, 2)
    v = h @ np.vstack([pts.T, np.ones(len(pts))])
    return (v[:2] / v[2]).T


@dataclass(frozen=True)
class CameraCalibration:
    camera_id: str
    homography: np.ndarray
    image_size: tuple[int, int]
    created_at: str
    rms_px: float | None
    source: str

    def to_image(self, points_mm) -> np.ndarray:
        return _project(self.homography, points_mm)

    def to_board(self, points_px) -> np.ndarray:
        return _project(np.linalg.inv(self.homography), points_px)

    def mm_per_px(self, point_mm) -> float:
        """Lokaler Maßstab (geometrisches Mittel) in mm je Pixel am Boardpunkt."""
        h = self.homography
        p = np.asarray(point_mm, dtype=float).reshape(2)
        v = h @ np.array([p[0], p[1], 1.0])
        w = v[2]
        x, y = v[0] / w, v[1] / w
        jac = np.array(
            [[h[0, 0] - x * h[2, 0], h[0, 1] - x * h[2, 1]], [h[1, 0] - y * h[2, 0], h[1, 1] - y * h[2, 1]]]
        ) / w
        det = abs(float(np.linalg.det(jac)))
        if det <= 0.0 or not math.isfinite(det):
            raise CalibrationError("Kalibrierung am Punkt nicht umkehrbar")
        return 1.0 / math.sqrt(det)


def load_calibration(path) -> CameraCalibration:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise CalibrationError(f"Kalibrierung nicht lesbar: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CalibrationError(f"Kalibrierung hat falsche Form: {path}")
    try:
        h = np.array(data["homography"], dtype=float)
        size = data["image_size"]
        image_size = (int(size[0]), int(size[1]))
        camera_id = str(data.get("camera_id") or path.parent.name)
        rms = data.get("rms_px")
        rms_px = None if rms is None else float(rms)
        created_at = str(data.get("created_at") or "")
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise CalibrationError(f"Kalibrierung unvollständig oder fehlerhaft: {path}: {exc}") from exc
    if h.shape != (3, 3) or not np.all(np.isfinite(h)):
        raise CalibrationError(f"Homographie muss endliche 3x3-Matrix sein: {path}")
    scale = float(np.abs(h).max())
    if scale == 0.0:
        raise CalibrationError(f"Homographie ist singulär: {path}")
    sv = np.linalg.svd(h / scale, compute_uv=False)
    if sv[-1] <= 0.0 or sv[0] / sv[-1] > MAX_HOMOGRAPHY_CONDITION:
        raise CalibrationError(f"Homographie ist singulär: {path}")
    return CameraCalibration(camera_id, h, image_size, created_at, rms_px, str(path))


def load_calibrations(directory) -> dict[str, CameraCalibration]:
    root = Path(directory)
    result: dict[str, CameraCalibration] = {}
    try:
        folders = sorted(p for p in root.iterdir() if p.is_dir())
    except OSError as exc:
        raise CalibrationError(f"Kalibrierverzeichnis nicht lesbar: {root}: {exc}") from exc
    for folder in folders:
        file = folder / CALIBRATION_FILE
        if file.is_file():
            cal = load_calibration(file)
            if cal.camera_id in result:
                raise CalibrationError(f"Kamera-ID doppelt: {cal.camera_id}")
            result[cal.camera_id] = cal
    return result
