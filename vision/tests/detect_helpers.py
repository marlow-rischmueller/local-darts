"""Testhilfen für PK-05: synthetischer Dart-Renderer mit unabhängigem Orakel.

Ein Dart ist ein 3D-Körper: Spitze auf einem bekannten Boardpunkt (Millimeter, z = 0 ist die Boardebene,
+z zeigt zum Werfer), Schaft schräg aus der Boardebene (`tilt_deg` von der Normalen, `azimuth_deg`
im Uhrzeigersinn ab +y). Drei Lochkameras (Pinhole, ohne Verzeichnung) projizieren den Körper perspektivisch
auf eine gerenderte Scheibe aus `calib_helpers`. Die Homographie jeder Kamera (Board-mm -> Pixel, z = 0)
folgt aus Kamerapose und Brennweite und ist damit die EXAKTE Kalibrierung zur Szene. Die Wahrheit
(Spitze in mm) kommt aus der Szenenbeschreibung, nicht aus der Implementierung.

Kameras wie in der Praxis: oberhalb der Scheibe, flach über die Scheibe blickend, links oben, oben, rechts oben.
Annahme (siehe Bericht): Azimute -55, 0, +55 Grad, 330 mm horizontal von der Mitte, 140 mm über der Boardebene.
Die Kamera "oben" blickt dadurch sehr flach (stark gestauchte y-Achse), wie die echten Kalibrierungen.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Sequence

import cv2
import numpy as np

from calib_helpers import IMAGE_SIZE, ORDER, render_scene

CAMERA_IDS = ("S16", "S20", "S15")  # links oben, oben, rechts oben
AZIMUTHS_DEG = (-55.0, 0.0, 55.0)

# Helles Metall/Kunststoff: hebt sich von Scheibe (30..225) und dem verrauschten Hintergrund (110 +- 35) ab.
POINT_GRAY = (250, 250, 250)
SHAFT_GRAY = (240, 240, 240)
FLIGHT_GRAY = (255, 250, 245)
HAND_COLOR = (120, 150, 205)
# (Start, Ende) entlang der Achse ab Spitze in mm, Radius Start/Ende
POINT_SEG = (0.0, 10.0, 0.3, 2.0)
BARREL_SEG = (10.0, 48.0, 3.5, 3.5)
SHAFT_SEG = (48.0, 72.0, 2.5, 2.5)
FLIGHT_SEG = (72.0, 100.0, 3.0, 14.0)  # halbe Breite Start/Ende
DART_LENGTH_MM = 100.0


# ---------------------------------------------------------------------------------------------
# Kameras
# ---------------------------------------------------------------------------------------------
class CameraModel:
    def __init__(self, camera_id: str, azimuth_deg: float, distance_mm: float = 330.0,
                 height_mm: float = 140.0, focal_px: float = 560.0, size=IMAGE_SIZE) -> None:
        self.camera_id = camera_id
        self.size = size
        az = math.radians(azimuth_deg)
        self.center = np.array([distance_mm * math.sin(az), distance_mm * math.cos(az), height_mm])
        forward = -self.center / np.linalg.norm(self.center)
        right = np.cross(forward, [0.0, 0.0, 1.0])
        right /= np.linalg.norm(right)
        down = np.cross(forward, right)
        self.rot = np.vstack([right, down, forward])
        self.trans = -self.rot @ self.center
        self.k = np.array([[focal_px, 0, size[0] / 2.0], [0, focal_px, size[1] / 2.0], [0, 0, 1.0]])
        h = self.k @ np.column_stack([self.rot[:, 0], self.rot[:, 1], self.trans])
        self.homography = h / h[2, 2]

    def project(self, points3) -> np.ndarray:
        p = np.asarray(points3, dtype=float).reshape(-1, 3)
        cam = (self.rot @ p.T).T + self.trans
        pix = (self.k @ cam.T).T
        return pix[:, :2] / pix[:, 2:3]

    def calibration(self):
        from localdarts_vision.calibration import CameraCalibration

        return CameraCalibration(self.camera_id, self.homography.copy(), self.size, "2026-11-05T00:00:00+00:00",
                                 0.0, "synthetisch")


def make_rig(azimuths: Sequence[float] = AZIMUTHS_DEG, ids: Sequence[str] = CAMERA_IDS, **kwargs) -> dict[str, CameraModel]:
    return {cid: CameraModel(cid, az, **kwargs) for cid, az in zip(ids, azimuths)}


def calibrations(rig: dict[str, CameraModel]) -> dict:
    return {cid: cam.calibration() for cid, cam in rig.items()}


# ---------------------------------------------------------------------------------------------
# Board-Orakel (unabhängig von localdarts_vision.calibration)
# ---------------------------------------------------------------------------------------------
def board_point(number: int, radius_mm: float, offset_deg: float = 0.0) -> tuple[float, float]:
    """Punkt in der Mitte von Sektor `number` (+ Versatz in Grad im Uhrzeigersinn)."""
    ang = math.radians(ORDER.index(number) * 18.0 + offset_deg)
    return radius_mm * math.sin(ang), radius_mm * math.cos(ang)


def expected_label(x: float, y: float) -> str:
    r = math.hypot(x, y)
    if r >= 170.0:
        return "MISS"
    if r < 6.35:
        return "D25"
    if r < 15.9:
        return "S25"
    theta = math.degrees(math.atan2(x, y)) % 360.0
    number = ORDER[int(((theta + 9.0) % 360.0) // 18.0) % 20]
    if r >= 162.0:
        return f"D{number}"
    if 99.0 <= r < 107.0:
        return f"T{number}"
    return f"S{number}"


# ---------------------------------------------------------------------------------------------
# Dart
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class DartSpec:
    x: float
    y: float
    tilt_deg: float = 20.0       # Winkel der Schaftachse zur Boardnormalen
    azimuth_deg: float = 180.0   # Richtung der Neigung, Grad im Uhrzeigersinn ab +y
    lift_mm: float = 0.0         # Spitze über der Boardebene (0 = steckt; >0 = im Flug)
    roll_deg: float = 0.0        # Drehung der Flight um die Achse

    @property
    def tip3(self) -> np.ndarray:
        return np.array([self.x, self.y, self.lift_mm])

    @property
    def axis(self) -> np.ndarray:
        t, a = math.radians(self.tilt_deg), math.radians(self.azimuth_deg)
        return np.array([math.sin(t) * math.sin(a), math.sin(t) * math.cos(a), math.cos(t)])

    def moved(self, **kwargs) -> "DartSpec":
        data = {**self.__dict__, **kwargs}
        return DartSpec(**data)


def dart_line_px(cam: CameraModel, spec: DartSpec, length_mm: float = DART_LENGTH_MM):
    """Wahre Spitze und schaftferner Punkt im Bild (Pixel)."""
    pts = cam.project([spec.tip3, spec.tip3 + length_mm * spec.axis])
    return pts[0], pts[1]


def _poly(img: np.ndarray, pts: np.ndarray, color) -> None:
    cv2.fillPoly(img, [np.round(pts * 16.0).astype(np.int32)], color, lineType=cv2.LINE_AA, shift=4)


def _draw_dart(img: np.ndarray, cam: CameraModel, spec: DartSpec) -> None:
    u = spec.axis
    tip = spec.tip3
    # Flight: Fläche mit Querrichtung v (senkrecht zur Achse)
    v = np.cross(u, [0.0, 0.0, 1.0])
    v = v / np.linalg.norm(v) if np.linalg.norm(v) > 1e-6 else np.array([1.0, 0.0, 0.0])
    wv = np.cross(u, v)
    roll = math.radians(spec.roll_deg)
    v = math.cos(roll) * v + math.sin(roll) * wv
    s0, s1, h0, h1 = FLIGHT_SEG
    a, b = tip + s0 * u, tip + s1 * u
    flight = np.array([a + h0 * v, b + h1 * v, b - h1 * v, a - h0 * v])
    _poly(img, cam.project(flight), FLIGHT_GRAY)
    for (s0, s1, r0, r1), color in ((SHAFT_SEG, SHAFT_GRAY), (BARREL_SEG, POINT_GRAY), (POINT_SEG, POINT_GRAY)):
        a, b = tip + s0 * u, tip + s1 * u
        view = cam.center - (a + b) / 2.0
        w = np.cross(u, view)
        w /= np.linalg.norm(w)
        quad = np.array([a + r0 * w, b + r1 * w, b - r1 * w, a - r0 * w])
        _poly(img, cam.project(quad), color)


def draw_darts(img: np.ndarray, cam: CameraModel, darts: Sequence[DartSpec]) -> None:
    for spec in sorted(darts, key=lambda d: -np.linalg.norm(cam.center - d.tip3)):  # Ferne zuerst
        _draw_dart(img, cam, spec)


def draw_hand(img: np.ndarray, cam: CameraModel, scale: float = 1.0) -> None:
    """Große Fläche über der Scheibe (Hand/Arm); bei scale 1 weit über 60000 Pixel."""
    cx, cy = cam.project([[0.0, -20.0, 30.0]])[0]
    cv2.ellipse(img, (int(cx), int(cy)), (int(330 * scale), int(150 * scale)), -10, 0, 360, HAND_COLOR, -1,
                lineType=cv2.LINE_AA)


def tip_occluder(cam: CameraModel, spec: DartSpec, half_w: int = 16, half_h: int = 10) -> tuple:
    """Undurchsichtiges Rechteck (z. B. ein anderes Objekt) genau über der Dartspitze dieser Kamera."""
    tip = cam.project([spec.tip3])[0]
    return (cam.camera_id, float(tip[0]), float(tip[1]), half_w, half_h)


# ---------------------------------------------------------------------------------------------
# Szenen
# ---------------------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def _empty_cached(homography_key: tuple) -> np.ndarray:
    h = np.array(homography_key).reshape(3, 3)
    img = render_scene(h, textured=True, with_background=True)
    img.flags.writeable = False
    return img


def empty_frame(cam: CameraModel) -> np.ndarray:
    """Leere Scheibe aus Sicht der Kamera (schreibgeschützt; mit .copy() weiterverwenden)."""
    return _empty_cached(tuple(cam.homography.ravel().tolist()))


def render_view(cam: CameraModel, darts: Sequence[DartSpec] = (), *, hand: float = 0.0,
                occluders: Sequence[tuple] = (), gain: float = 1.0, offset: float = 0.0) -> np.ndarray:
    img = empty_frame(cam).copy()
    if darts:
        draw_darts(img, cam, darts)
    if hand > 0.0:
        draw_hand(img, cam, hand)
    for cid, cx, cy, hw, hh in occluders:
        if cid == cam.camera_id:
            cv2.rectangle(img, (int(cx - hw), int(cy - hh)), (int(cx + hw), int(cy + hh)), (60, 80, 110), -1)
    if gain != 1.0 or offset != 0.0:
        img = np.clip(img.astype(np.float32) * gain + offset, 0, 255).astype(np.uint8)
    return img


def add_noise(img: np.ndarray, sigma: float, seed: int) -> np.ndarray:
    if sigma <= 0:
        return img.copy()
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, sigma, img.shape).astype(np.float32)
    return np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)


_NOISE_POOL: dict = {}


def _noise_pool(sigma: float, seed: int, size, n: int) -> list[np.ndarray]:
    key = (sigma, seed, size, n)
    if key not in _NOISE_POOL:
        rng = np.random.default_rng(seed)
        _NOISE_POOL[key] = [np.round(rng.normal(0.0, sigma, (size[1], size[0], 3))).astype(np.int8) for _ in range(n)]
    return _NOISE_POOL[key]


class Sim:
    """Liefert Bildsätze (alle Kameras) für Szenenzustände; Rauschen aus einem Pool, Ergebnisse gecacht."""

    POOL = 6

    def __init__(self, rig: dict[str, CameraModel] | None = None, noise_sigma: float = 1.5, seed: int = 11) -> None:
        self.rig = rig or make_rig()
        self.sigma = noise_sigma
        self.seed = seed
        self._counter = 0
        self._cache: dict = {}

    def frames(self, darts: Sequence[DartSpec] = (), *, hand: float = 0.0, occluders: Sequence[tuple] = (),
               gain: float = 1.0, offset: float = 0.0, cameras: Sequence[str] | None = None,
               uniform: tuple | None = None) -> dict[str, np.ndarray]:
        idx = self._counter % self.POOL
        self._counter += 1
        out = {}
        for cid, cam in self.rig.items():
            if cameras is not None and cid not in cameras:
                continue
            key = (cid, tuple(darts), hand, tuple(occluders), gain, offset, uniform, idx)
            if key not in self._cache:
                if uniform is not None:
                    base = np.full((cam.size[1], cam.size[0], 3), uniform, np.uint8)
                else:
                    base = render_view(cam, darts, hand=hand, occluders=occluders, gain=gain, offset=offset)
                if self.sigma > 0:
                    noise = _noise_pool(self.sigma, self.seed + sum(map(ord, cid)), cam.size, self.POOL)[idx]
                    base = np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)
                self._cache[key] = base
            out[cid] = self._cache[key]
        return out


# ---------------------------------------------------------------------------------------------
# Exakte Beobachtungen (ohne Bildverarbeitung) für Fusionstests
# ---------------------------------------------------------------------------------------------
def _pt(p) -> tuple[float, float]:
    return float(p[0]), float(p[1])


def make_observation(cam: CameraModel, tip_px, far_px, *, area_px: int = 900):
    from localdarts_vision.detection import CameraObservation

    cal = cam.calibration()
    tip_px, far_px = np.asarray(tip_px, float), np.asarray(far_px, float)
    tip_mm = cal.to_board([tip_px])[0]
    axis_mm = cal.to_board([tip_px, far_px])
    return CameraObservation(cam.camera_id, True, "ok", area_px, _pt(tip_px), (_pt(tip_px), _pt(far_px)),
                             _pt(tip_mm), (_pt(axis_mm[0]), _pt(axis_mm[1])))


def exact_observation(cam: CameraModel, spec: DartSpec, *, sigma_px: float = 0.0, seed: int = 0,
                      hidden_px: float = 0.0):
    """Beobachtung eines Darts, geometrisch exakt (optional mit Pixelrauschen).

    hidden_px > 0: Spitze verdeckt, die sichtbare Spitze liegt hidden_px weiter oben auf dem Schaft
    (Achse bleibt richtig, Einzelspitze ist falsch)."""
    rng = np.random.default_rng(seed)
    tip, far = (np.array(p) for p in dart_line_px(cam, spec))
    direction = (far - tip) / np.linalg.norm(far - tip)
    tip = tip + direction * hidden_px
    if sigma_px > 0:
        tip = tip + rng.normal(0, sigma_px, 2)
        far = far + rng.normal(0, sigma_px, 2)
    return make_observation(cam, tip, far)


def line_observation(cam: CameraModel, tip_mm, direction_deg: float, length_mm: float = 150.0):
    """Beobachtung direkt in der Boardebene: Spitze und Achsenrichtung (Grad im Uhrzeigersinn ab +y)."""
    cal = cam.calibration()
    d = np.array([math.sin(math.radians(direction_deg)), math.cos(math.radians(direction_deg))])
    tip_mm = np.asarray(tip_mm, float)
    px = cal.to_image([tip_mm, tip_mm + length_mm * d])
    return make_observation(cam, px[0], px[1])


def not_found(cam: CameraModel, reason: str = "kein_dart"):
    from localdarts_vision.detection import CameraObservation

    return CameraObservation(cam.camera_id, False, reason, 0, None, None, None, None)


def point_line_distance(p, a, b) -> float:
    a, b, p = (np.asarray(v, float) for v in (a, b, p))
    d = (b - a) / np.linalg.norm(b - a)
    r = p - a
    return float(abs(r[0] * d[1] - r[1] * d[0]))


def angle_between_lines_deg(a0, a1, b0, b1) -> float:
    da = np.asarray(a1, float) - np.asarray(a0, float)
    db = np.asarray(b1, float) - np.asarray(b0, float)
    ang = abs(math.degrees(math.atan2(da[0] * db[1] - da[1] * db[0], da @ db)))
    return min(ang, 180.0 - ang)


# ---------------------------------------------------------------------------------------------
# Orakel-Hilfen für Toleranzen und Drahtabstand (unabhängig von localdarts_vision)
# ---------------------------------------------------------------------------------------------
def mm_bound(cam: CameraModel, spec: DartSpec, px: float) -> float:
    """Größter Millimeterfehler am Dart, den ein Bildfehler von `px` Pixeln (beliebige Richtung) verursacht."""
    cal = cam.calibration()
    tip = cam.project([spec.tip3])[0]
    truth = np.array([spec.x, spec.y])
    worst = 0.0
    for a in np.linspace(0.0, 2.0 * math.pi, 16, endpoint=False):
        p = tip + px * np.array([math.cos(a), math.sin(a)])
        worst = max(worst, float(np.linalg.norm(cal.to_board([p])[0] - truth)))
    return worst


def oracle_wire_distance(x: float, y: float) -> float:
    """Abstand zur nächsten Feldgrenze (Ringe 6.35/15.9/99/107/162/170 mm, Sektorgrenzen bei 9 + 18 k Grad).

    Gültig für 15.9 <= r <= 170 (Sektordrähte laufen vom äußeren Bull bis zum Doppelring)."""
    r = math.hypot(x, y)
    radial = min(abs(r - rho) for rho in (6.35, 15.9, 99.0, 107.0, 162.0, 170.0))
    theta = math.degrees(math.atan2(x, y)) % 360.0
    delta = min(abs(((theta - 9.0) % 18.0)), 18.0 - ((theta - 9.0) % 18.0))
    angular = r * math.sin(math.radians(delta))
    return min(radial, angular)


def truth_xy(spec: DartSpec) -> np.ndarray:
    return np.array([spec.x, spec.y])


def mm_dist(x, y, spec: DartSpec) -> float:
    return float(math.hypot(x - spec.x, y - spec.y))
