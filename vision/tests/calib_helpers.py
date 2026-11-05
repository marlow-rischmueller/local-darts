"""Testhilfen für PK-04: synthetische Scheibe, unabhängig von der Implementierung gezeichnet.

Konvention: Homographie bildet Board-Millimeter auf Bildpixel ab, +y zeigt zur 20, im Uhrzeigersinn
folgen 1, 18, 4 ... Sektor mit Index i liegt bei i * 18 Grad im Uhrzeigersinn ab oben.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

ORDER = (20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5)
IMAGE_SIZE = (1280, 720)

# Texturraster: 2.5 px/mm, Mitte bei (500, 500), deckt +-200 mm ab.
TEX_SCALE = 2.5
TEX_SIZE = 1000
TEX_MATRIX = np.array([[TEX_SCALE, 0, 500.0], [0, -TEX_SCALE, 500.0], [0, 0, 1.0]])

BLACK = (30, 30, 30)
CREAM = (205, 225, 235)
RED = (30, 30, 200)
GREEN = (40, 150, 40)
SURROUND = (60, 60, 60)


def tilted_homography() -> np.ndarray:
    """Leicht perspektivische, nicht gespiegelte Ansicht (Board-mm -> Pixel)."""
    mm = np.float32([[-170, 170], [170, 170], [170, -170], [-170, -170]])
    px = np.float32([[330, 90], [950, 110], [980, 650], [300, 640]])
    return cv2.getPerspectiveTransform(mm, px).astype(float)


def translation(dx: float, dy: float) -> np.ndarray:
    return np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1.0]])


def mirror_x() -> np.ndarray:
    return np.diag([-1.0, 1.0, 1.0])


def rotation_mm(steps: int) -> np.ndarray:
    a = math.radians(18.0 * steps)
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])


def board_texture(mirror: bool = False, textured: bool = False, seed: int = 1) -> np.ndarray:
    idx = np.arange(TEX_SIZE, dtype=float)
    u, v = np.meshgrid(idx, idx)
    x = (u - 500.0) / TEX_SCALE
    y = (500.0 - v) / TEX_SCALE
    if mirror:
        x = -x
    r = np.hypot(x, y)
    theta = np.degrees(np.arctan2(x, y)) % 360.0
    sector = np.floor(((theta + 9.0) % 360.0) / 18.0).astype(int) % 20
    even = (sector % 2 == 0)[..., None]
    img = np.where(even, np.array(BLACK), np.array(CREAM))  # Einzelfelder
    ring = (((r >= 99.4) & (r < 107.4)) | ((r >= 162) & (r < 170)))[..., None]
    img = np.where(ring, np.where(even, np.array(RED), np.array(GREEN)), img)
    img = np.where((r < 15.9)[..., None], np.array(GREEN), img)
    img = np.where((r < 6.35)[..., None], np.array(RED), img)
    img = np.where((r >= 170)[..., None], np.array(SURROUND), img)
    img = img.astype(np.uint8)
    if textured:
        rng = np.random.default_rng(seed)
        n = cv2.GaussianBlur(rng.standard_normal((TEX_SIZE, TEX_SIZE)).astype(np.float32), (0, 0), 2.0)
        n = n / n.std() * 14.0
        img = np.clip(img.astype(np.float32) + n[..., None], 0, 255).astype(np.uint8)
    return img


def background(seed: int = 7) -> np.ndarray:
    w, h = IMAGE_SIZE
    rng = np.random.default_rng(seed)
    out = np.empty((h, w, 3), np.float32)
    for c in range(3):
        n = cv2.GaussianBlur(rng.standard_normal((h, w)).astype(np.float32), (0, 0), 3.0)
        out[..., c] = 110 + n / n.std() * 35.0
    return np.clip(out, 0, 255).astype(np.uint8)


def render_scene(
    homography: np.ndarray,
    *,
    mirror: bool = False,
    textured: bool = False,
    bg_shift: tuple[float, float] = (0.0, 0.0),
    with_background: bool = False,
) -> np.ndarray:
    """Zeichnet die Scheibe und projiziert sie per Homographie (mm -> px)."""
    w, h = IMAGE_SIZE
    tex = board_texture(mirror=mirror, textured=textured)
    m = homography @ np.linalg.inv(TEX_MATRIX)
    board = cv2.warpPerspective(tex, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0))
    mask = cv2.warpPerspective(np.full((TEX_SIZE, TEX_SIZE), 255, np.uint8), m, (w, h), flags=cv2.INTER_NEAREST)
    if with_background:
        shift = np.float32([[1, 0, bg_shift[0]], [0, 1, bg_shift[1]]])
        bg = cv2.warpAffine(background(), shift, (w, h), borderMode=cv2.BORDER_REFLECT_101)
    else:
        bg = np.full((h, w, 3), 90, np.uint8)
    return np.where((mask > 127)[..., None], board, bg).astype(np.uint8)


def write_board_json(path: Path, homography: np.ndarray, camera_id: str = "S20") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "camera_id": camera_id,
        "points": {"bull": [640.0, 360.0]},
        "homography": np.asarray(homography, float).tolist(),
        "image_size": list(IMAGE_SIZE),
        "undistorted": False,
        "lens_created_at": None,
        "rms_px": 1.0,
        "created_at": "2026-10-23T22:54:45+00:00",
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return path
