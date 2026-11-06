"""Kalibrierungsmodell: Homographie Board-Millimeter -> Bildpixel."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from functools import cached_property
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


def _finite_points(points) -> np.ndarray:
    try:
        pts = np.asarray(points, dtype=float).reshape(-1, 2)
    except (TypeError, ValueError) as exc:
        raise CalibrationError("Punkte müssen endliche Koordinatenpaare sein") from exc
    if not np.isfinite(pts).all():
        raise CalibrationError("Punkte müssen endlich sein")
    return pts


def _check_matrix(h: np.ndarray) -> None:
    if h.shape != (3, 3) or not np.isfinite(h).all():
        raise CalibrationError("Homographie muss endliche 3x3-Matrix sein")
    scale = float(np.abs(h).max())
    if scale == 0 or np.linalg.cond(h / scale) > MAX_HOMOGRAPHY_CONDITION:
        raise CalibrationError("Homographie ist singulär")


@dataclass(frozen=True)
class RadialProjection:
    homography_undistorted: np.ndarray
    center_px: tuple[float, float]
    scale_px: float
    k1: float
    k2: float = 0.0
    model: str = "homography_radial_v1"

    def __post_init__(self):
        _check_matrix(np.asarray(self.homography_undistorted))
        values = np.asarray([*self.center_px, self.scale_px, self.k1, self.k2], float)
        if (self.model != "homography_radial_v1" or len(self.center_px) != 2
                or not np.isfinite(values).all() or self.scale_px <= 0):
            raise CalibrationError("Ungültiges radiales Projektionsmodell")

    def to_dict(self) -> dict:
        return {"model": self.model, "homography_undistorted": self.homography_undistorted.tolist(),
                "center_px": list(self.center_px), "scale_px": self.scale_px,
                "k1": self.k1, "k2": self.k2}

    def distort(self, points) -> np.ndarray:
        v = _finite_points(points) - self.center_px
        r2 = np.sum(v * v, axis=1) / self.scale_px**2
        result = self.center_px + v * (1 + self.k1*r2 + self.k2*r2*r2)[:, None]
        if not np.isfinite(result).all() or np.any(1 + 3*self.k1*r2 + 5*self.k2*r2*r2 <= 0):
            raise CalibrationError("Radialabbildung nicht endlich oder nicht monoton")
        return result

    def undistort(self, points, image_size) -> np.ndarray:
        pts = _finite_points(points)
        v = pts - self.center_px
        rd = np.linalg.norm(v, axis=1) / self.scale_px
        corners = np.array([[0, 0], [image_size[0], 0], [0, image_size[1]], image_size])
        limit = 1.5 * float(np.linalg.norm(corners - self.center_px, axis=1).max()) / self.scale_px
        # Check the minimum of the radial derivative on the entire inverse domain.
        t = [0.0, limit**2]
        if self.k2 != 0:
            critical = -3*self.k1 / (10*self.k2)
            if 0 < critical < limit**2:
                t.append(critical)
        t = np.asarray(t)
        if np.min(1 + 3*self.k1*t + 5*self.k2*t*t) <= 0:
            raise CalibrationError("Radialabbildung im Bildbereich nicht monoton")
        if np.any(rd > limit*(1 + self.k1*limit**2 + self.k2*limit**4)):
            raise CalibrationError("Pixel außerhalb der inversen Projektionsdomäne")
        lo, hi = np.zeros_like(rd), np.full_like(rd, limit)
        r = np.minimum(rd, limit)
        for _ in range(60):
            residual = r*(1 + self.k1*r*r + self.k2*r**4) - rd
            converged = np.abs(residual) * self.scale_px < 1e-11
            if np.all(converged):
                return self.center_px + v*np.divide(r, rd, out=np.ones_like(r), where=rd > 0)[:, None]
            lo = np.where(residual < 0, r, lo)
            hi = np.where(residual >= 0, r, hi)
            trial = r - residual/(1 + 3*self.k1*r*r + 5*self.k2*r**4)
            r = np.where(converged, r, np.where((trial > lo) & (trial < hi), trial, (lo + hi)/2))
        raise CalibrationError("Inverse Radialabbildung konvergiert nicht")


@dataclass(frozen=True)
class CameraCalibration:
    camera_id: str
    homography: np.ndarray
    image_size: tuple[int, int]
    created_at: str
    rms_px: float | None
    source: str
    projection: RadialProjection | None = None
    metadata: dict = field(default_factory=dict, repr=False, compare=False)

    @property
    def mapping_homography(self) -> np.ndarray:
        """Homographie in der unverzeichneten Domäne (Legacy: rohe Bilddomäne)."""
        return self.homography if self.projection is None else self.projection.homography_undistorted

    @cached_property
    def _inverse_homography(self) -> np.ndarray:
        return np.linalg.inv(self.mapping_homography)

    def to_image(self, points_mm) -> np.ndarray:
        if self.projection is None:
            return _project(self.homography, points_mm)
        return self.projection.distort(_project(self.mapping_homography, _finite_points(points_mm)))

    def to_board(self, points_px) -> np.ndarray:
        if self.projection is None:
            return _project(self._inverse_homography, points_px)
        result = _project(self._inverse_homography, self.undistort(points_px))
        if not np.isfinite(result).all():
            raise CalibrationError("Projektionspunkt liegt im Unendlichen")
        return result

    def undistort(self, points_px) -> np.ndarray:
        if self.projection is None:
            return np.asarray(points_px, float).reshape(-1, 2)
        return self.projection.undistort(points_px, self.image_size)

    def cropped(self, offset_px, image_size) -> CameraCalibration:
        """Dieselbe vollständige Abbildung in lokalen Ausschnittkoordinaten."""
        dx, dy = offset_px
        shift = np.array([[1., 0., -dx], [0., 1., -dy], [0., 0., 1.]])
        projection = self.projection
        if projection is not None:
            projection = replace(projection, homography_undistorted=shift @ self.mapping_homography,
                                 center_px=tuple(np.asarray(projection.center_px) - [dx, dy]))
        return replace(self, homography=shift @ self.homography, projection=projection, image_size=image_size)

    def mm_per_px(self, point_mm) -> float:
        """Lokaler Maßstab (geometrisches Mittel) in mm je Pixel am Boardpunkt."""
        h = self.mapping_homography
        p = (_finite_points(point_mm).reshape(2) if self.projection is not None
             else np.asarray(point_mm, dtype=float).reshape(2))
        v = h @ np.array([p[0], p[1], 1.0])
        w = v[2]
        x, y = v[0] / w, v[1] / w
        jac = np.array(
            [[h[0, 0] - x * h[2, 0], h[0, 1] - x * h[2, 1]], [h[1, 0] - y * h[2, 0], h[1, 1] - y * h[2, 1]]]
        ) / w
        if self.projection is not None:
            model = self.projection
            d = np.array([x, y]) - model.center_px
            r2 = float(d @ d) / model.scale_px**2
            radial_jac = ((1 + model.k1*r2 + model.k2*r2*r2)*np.eye(2)
                          + (2*model.k1 + 4*model.k2*r2)*np.outer(d, d)/model.scale_px**2)
            self.projection.distort([[x, y]])  # finite, monotone local domain
            jac = radial_jac @ jac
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
    projection = None
    if "projection" in data:
        try:
            raw = data["projection"]
            projection = RadialProjection(np.asarray(raw["homography_undistorted"], float),
                                          tuple(raw["center_px"]), float(raw["scale_px"]),
                                          float(raw["k1"]), float(raw["k2"]), raw["model"])
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise CalibrationError(f"Projektionsmodell fehlerhaft: {exc}") from exc
    return CameraCalibration(camera_id, h, image_size, created_at, rms_px, str(path), projection, data)


def save_calibration(path, calibration: CameraCalibration, *, fit=None) -> None:
    """Speichert Modell und unveränderte Provenienz; liest keine Quelldatei nach."""
    data = dict(calibration.metadata)
    data.update(camera_id=calibration.camera_id, homography=calibration.homography.tolist(),
                image_size=list(calibration.image_size), created_at=calibration.created_at,
                rms_px=calibration.rms_px)
    if calibration.projection is not None:
        data.update(schema_version=2, projection=calibration.projection.to_dict(), undistorted=False)
    if fit is not None:
        data["fit"] = fit
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def load_calibrations(directory) -> dict[str, CameraCalibration]:
    root = Path(directory)
    result: dict[str, CameraCalibration] = {}
    try:
        folders = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_"))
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
