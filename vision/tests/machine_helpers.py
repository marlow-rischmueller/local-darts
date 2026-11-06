"""Testhilfen für PK-05 Teil b: einfache Bildfolgen für den Zustandsautomaten mit injizierter Zeit.

Drei Lochkameras oberhalb der Scheibe. Dart = kurzer grauer Strich, der von der Spitze aus der Boardebene
ragt und perspektivisch projiziert wird. Hand = große Ellipse. Jedes Bild erhält festes, kleines Rauschen,
das nur vom Seed und der Bildnummer abhängt (zyklischer Vorrat), damit gleiche Folgen bitgleich sind.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

from calib_helpers import IMAGE_SIZE, render_scene
from localdarts_vision.calibration import CameraCalibration

CAMERAS = {"S16": -55.0, "S20": 0.0, "S15": 55.0}  # Azimut der Kamera, Grad im Uhrzeigersinn ab +y
DISTANCE_MM = 330.0
HEIGHT_MM = 140.0
FOCAL_PX = 560.0
DART_LENGTH_MM = 70.0
DART_WIDTH_PX = 5
DART_COLOR = (150, 150, 150)
HAND_COLOR = (120, 150, 205)
HAND_AXES_PX = (330, 170)
NOISE_AMPLITUDE = 3
NOISE_POOL = 8  # Rauschmuster je Kamera und Seed, zyklisch verwendet
DT = 0.1  # 10 Bilder je Sekunde


@dataclass(frozen=True)
class Dart:
    x: float
    y: float
    tilt_deg: float = 20.0
    azimuth_deg: float = 180.0

    def end_mm(self) -> np.ndarray:
        t, a = math.radians(self.tilt_deg), math.radians(self.azimuth_deg)
        return np.array([self.x, self.y, 0.0]) + DART_LENGTH_MM * np.array(
            [math.sin(t) * math.sin(a), math.sin(t) * math.cos(a), math.cos(t)]
        )


# Sektormitten im großen Einzelfeld (r = 130 mm), Wahrheit steht in der Szene.
S20 = Dart(0.0, 130.0)
S6 = Dart(130.0, 0.0)
S3 = Dart(0.0, -130.0)
S11 = Dart(-130.0, 0.0)


@dataclass(frozen=True)
class Scene:
    """Sichtbarer Zustand. `hand_on`: Kameras mit Hand (None = alle), `hidden_on`: Kameras ohne sichtbare Darts."""

    darts: tuple[Dart, ...] = ()
    hand: bool = False
    hand_shift_px: int = 0
    hand_on: tuple[str, ...] | None = None
    hidden_on: tuple[str, ...] = ()


EMPTY = Scene()


def _pose(azimuth_deg: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    az = math.radians(azimuth_deg)
    center = np.array([DISTANCE_MM * math.sin(az), DISTANCE_MM * math.cos(az), HEIGHT_MM])
    forward = -center / np.linalg.norm(center)
    right = np.cross(forward, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    rot = np.vstack([right, np.cross(forward, right), forward])
    k = np.array([[FOCAL_PX, 0, IMAGE_SIZE[0] / 2.0], [0, FOCAL_PX, IMAGE_SIZE[1] / 2.0], [0, 0, 1.0]])
    return rot, -rot @ center, k


def homography(camera_id: str) -> np.ndarray:
    rot, trans, k = _pose(CAMERAS[camera_id])
    h = k @ np.column_stack([rot[:, 0], rot[:, 1], trans])
    return h / h[2, 2]


def project(camera_id: str, point3) -> tuple[int, int]:
    rot, trans, k = _pose(CAMERAS[camera_id])
    p = k @ (rot @ np.asarray(point3, float) + trans)
    return int(round(p[0] / p[2])), int(round(p[1] / p[2]))


def make_calibrations() -> dict[str, CameraCalibration]:
    return {
        cid: CameraCalibration(cid, homography(cid), IMAGE_SIZE, "2026-11-05T00:00:00+00:00", 0.0, "synthetisch")
        for cid in CAMERAS
    }


@lru_cache(maxsize=None)
def _empty_image(camera_id: str) -> np.ndarray:
    img = render_scene(homography(camera_id), textured=True, with_background=True)
    img.flags.writeable = False
    return img


@lru_cache(maxsize=None)
def _noise(camera_id: str, seed: int, slot: int) -> tuple[np.ndarray, np.ndarray]:
    """Vorberechnetes Rauschen als positiver und negativer Anteil (hält die Tests unter 30 s)."""
    rng = np.random.default_rng([seed, slot, list(CAMERAS).index(camera_id)])
    w, h = IMAGE_SIZE
    noise = rng.integers(-NOISE_AMPLITUDE, NOISE_AMPLITUDE + 1, (h, w, 3), dtype=np.int16)
    return np.clip(noise, 0, None).astype(np.uint8), np.clip(-noise, 0, None).astype(np.uint8)


def render(camera_id: str, scene: Scene, seed: int, index: int) -> np.ndarray:
    img = _empty_image(camera_id).copy()
    if camera_id not in scene.hidden_on:
        for dart in scene.darts:
            tip = project(camera_id, (dart.x, dart.y, 0.0))
            cv2.line(img, tip, project(camera_id, dart.end_mm()), DART_COLOR, DART_WIDTH_PX, cv2.LINE_AA)
    if scene.hand and (scene.hand_on is None or camera_id in scene.hand_on):
        cx, cy = project(camera_id, (0.0, -20.0, 30.0))
        cv2.ellipse(img, (cx + scene.hand_shift_px, cy), HAND_AXES_PX, -10, 0, 360, HAND_COLOR, -1)
    plus, minus = _noise(camera_id, seed, index % NOISE_POOL)
    return cv2.subtract(cv2.add(img, plus), minus)


def render_all(scene: Scene, seed: int, index: int) -> dict[str, np.ndarray]:
    return {cid: render(cid, scene, seed, index) for cid in CAMERAS}


class Sim:
    """Spielt Szenen in einen Automaten ein; die Zeit läuft nur über die Bildnummer."""

    def __init__(self, machine, seed: int = 3) -> None:
        self.machine = machine
        self.seed = seed
        self.index = 0
        self.events: list = []

    @property
    def now(self) -> float:
        return self.index * DT

    def _feed(self, frames) -> list:
        out = self.machine.feed(frames, self.now)
        self.events.extend(out)
        self.index += 1
        return out

    def set_reference(self) -> None:
        self.machine.set_empty_reference(render_all(EMPTY, self.seed, self.index))
        self.index += 1

    def hold(self, scene: Scene, seconds: float, *, drop: tuple[str, ...] = ()) -> list:
        """Zeigt die Szene `seconds` lang. `drop`: Kameras, die im Bild-Dictionary fehlen."""
        out: list = []
        for _ in range(round(seconds / DT)):
            frames = render_all(scene, self.seed, self.index)
            for cid in drop:
                del frames[cid]
            out.extend(self._feed(frames))
        return out

    def hold_none(self, seconds: float) -> list:
        return self.hold_frames(None, seconds)

    def hold_frames(self, frames, seconds: float) -> list:
        """Füttert wiederholt dasselbe Objekt, z. B. None oder ein leeres Dictionary."""
        out: list = []
        for _ in range(round(seconds / DT)):
            out.extend(self._feed(frames))
        return out
