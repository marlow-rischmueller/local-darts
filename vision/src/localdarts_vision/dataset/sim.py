"""Synthetische Kameras für Oberflächen- und Ablauftests (grob gezeichnetes Board, keine Hardware).

Gleiche Schnittstelle wie `LiveCameras`. Die Bilder sind ausdrücklich keine Daten für Messungen.
"""
from __future__ import annotations

import math
import time
from collections.abc import Mapping
from typing import Any

import cv2
import numpy as np

from ..calibration.board import SEGMENT_ORDER, BoardGeometry

CAMERAS = ("S15", "S16", "S20")
IMAGE_SIZE = (1280, 720)
CANVAS = 1000
CANVAS_RADIUS_MM = 240.0
NOISE_FRAMES = 6
_CREAM, _BLACK = (170, 215, 225), (35, 35, 35)
_RED, _GREEN = (50, 50, 200), (60, 140, 40)
_QUADS = {
    "S15": ((230, 40), (1060, 90), (1110, 680), (180, 640)),
    "S16": ((240, 90), (1050, 30), (1090, 640), (200, 690)),
    "S20": ((300, 30), (980, 30), (1120, 690), (160, 690)),
}


def _to_canvas(x_mm: np.ndarray, y_mm: np.ndarray) -> np.ndarray:
    scale = CANVAS / (2.0 * CANVAS_RADIUS_MM)
    return np.column_stack((CANVAS / 2.0 + x_mm * scale, CANVAS / 2.0 - y_mm * scale))


def _wedge(canvas: np.ndarray, index: int, radius: float, color: tuple[int, int, int]) -> None:
    angles = np.radians(np.linspace(18.0 * index - 9.0, 18.0 * index + 9.0, 12))
    points = _to_canvas(radius * np.sin(angles), radius * np.cos(angles))
    polygon = np.vstack((_to_canvas(np.zeros(1), np.zeros(1)), points))
    cv2.fillPoly(canvas, [np.rint(polygon).astype(np.int32)], color, cv2.LINE_AA)


def render_board() -> np.ndarray:
    geometry = BoardGeometry()
    canvas = np.full((CANVAS, CANVAS, 3), 90, np.uint8)
    center = (CANVAS // 2, CANVAS // 2)
    scale = CANVAS / (2.0 * CANVAS_RADIUS_MM)
    cv2.circle(canvas, center, round(225.0 * scale), (25, 25, 25), -1, cv2.LINE_AA)
    rings = ((geometry.double_outer_r, (_RED, _GREEN)), (geometry.double_inner_r, (_BLACK, _CREAM)),
             (geometry.triple_outer_r, (_RED, _GREEN)), (geometry.triple_inner_r, (_BLACK, _CREAM)))
    for radius, colors in rings:
        for index in range(len(SEGMENT_ORDER)):
            _wedge(canvas, index, radius, colors[index % 2])
    cv2.circle(canvas, center, round(geometry.outer_bull_r * scale), _GREEN, -1, cv2.LINE_AA)
    cv2.circle(canvas, center, round(geometry.bull_r * scale), _RED, -1, cv2.LINE_AA)
    return canvas


class SimCameras:
    def __init__(self, cameras: tuple[str, ...] = CAMERAS, seed: int = 7) -> None:
        self.cameras = tuple(cameras)
        self._rng = np.random.default_rng(seed)
        self._board = render_board()
        self._warp: dict[str, np.ndarray] = {}
        self._base: dict[str, np.ndarray] = {}
        corners = np.array([[0, 0], [CANVAS, 0], [CANVAS, CANVAS], [0, CANVAS]], np.float32)
        for camera in self.cameras:
            target = np.array(_QUADS[camera], np.float32)
            self._warp[camera] = cv2.getPerspectiveTransform(corners, target)
            self._base[camera] = cv2.warpPerspective(self._board, self._warp[camera], IMAGE_SIZE,
                                                     flags=cv2.INTER_AREA,
                                                     borderValue=(90, 90, 90))
        noise = self._rng.normal(0.0, 1.5, (NOISE_FRAMES, IMAGE_SIZE[1], IMAGE_SIZE[0], 1))
        self._noise = np.rint(noise).astype(np.int16)
        self._darts: dict[int, tuple[float, float]] = {}
        self._hand = False
        self._killed: set[str] = set()
        self._images: dict[str, np.ndarray] = {}

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def _project(self, camera: str, x_mm: float, y_mm: float) -> tuple[int, int]:
        point = _to_canvas(np.array([x_mm]), np.array([y_mm])).reshape(1, 1, 2).astype(np.float64)
        moved = cv2.perspectiveTransform(point, self._warp[camera]).ravel()
        return round(float(moved[0])), round(float(moved[1]))

    def _render(self, camera: str) -> np.ndarray:
        image = self._base[camera].copy()
        lean = {"S15": (70, -130), "S16": (-70, -130), "S20": (0, -150)}[camera]
        for x_mm, y_mm in self._darts.values():
            tip = self._project(camera, x_mm, y_mm)
            end = (tip[0] + lean[0], tip[1] + lean[1])
            cv2.line(image, tip, end, (240, 240, 240), 5, cv2.LINE_AA)
            cv2.line(image, tip, end, (30, 30, 200), 2, cv2.LINE_AA)
        if self._hand:
            cv2.rectangle(image, (400, 200), (900, 650), (120, 150, 200), -1)
        pick = int(self._rng.integers(NOISE_FRAMES))
        shift = int(self._rng.integers(IMAGE_SIZE[0]))
        noisy = image.astype(np.int16) + np.roll(self._noise[pick], shift, axis=1)
        return np.clip(noisy, 0, 255).astype(np.uint8)

    def poll(self) -> tuple[dict, dict]:
        now = time.monotonic()
        frames, health = {}, {}
        for camera in self.cameras:
            if camera in self._killed:
                self._images.pop(camera, None)
                health[camera] = {"status": "AUSGEFALLEN", "identity": False, "fps": 0.0,
                                  "reason": "simulierter Ausfall"}
                continue
            image = self._render(camera)
            self._images[camera] = image
            frames[camera] = (image, now)
            health[camera] = {"status": "FRISCH", "identity": True, "fps": 12.0, "reason": None}
        return frames, health

    def image(self, camera: str) -> np.ndarray | None:
        return self._images.get(camera)

    def devices(self) -> dict[str, Any]:
        return {camera: f"sim{index}" for index, camera in enumerate(self.cameras)}

    def info(self) -> dict[str, dict]:
        return {camera: {"device": f"sim{index}", "backend": "simuliert", "fourcc": None,
                         "width": IMAGE_SIZE[0], "height": IMAGE_SIZE[1], "fps_measured": None,
                         "identity": {"method": "simuliert", "inliers": None}}
                for index, camera in enumerate(self.cameras)}

    # --- Steuerung über /api/sim/* ------------------------------------------------------------------

    def place(self, payload: Mapping[str, Any]) -> None:
        x_mm, y_mm = float(payload["x_mm"]), float(payload["y_mm"])
        if not (math.isfinite(x_mm) and math.isfinite(y_mm)):
            raise ValueError("Koordinaten müssen endlich sein")
        self._darts[int(payload["dart"])] = (x_mm, y_mm)

    def remove(self, payload: Mapping[str, Any]) -> None:
        for dart in payload["darts"]:
            self._darts.pop(int(dart), None)

    def hand(self, payload: Mapping[str, Any]) -> None:
        self._hand = bool(payload["on"])

    def _camera(self, payload: Mapping[str, Any]) -> str:
        camera = payload["camera"]
        if camera not in self.cameras:
            raise ValueError(f"Unbekannte Kamera {camera!r}")
        return camera

    def kill_camera(self, payload: Mapping[str, Any]) -> None:
        self._killed.add(self._camera(payload))

    def restore_camera(self, payload: Mapping[str, Any]) -> None:
        self._killed.discard(self._camera(payload))
