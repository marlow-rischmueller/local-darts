"""Gemeinsame Konstanten und Hilfsfunktionen der Tests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

FIXED_UTC = datetime(2026, 10, 18, 16, 3, 12, 123456, tzinfo=timezone.utc)
THREE_CAMS = ("cam_a", "cam_b", "cam_c")


def fixed_wall_clock() -> datetime:
    return FIXED_UTC


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: dict) -> None:
    path.write_bytes((json.dumps(obj, indent=2) + "\n").encode("utf-8"))


# Bytegenau lesen/schreiben: read_text()/write_text() übersetzen Zeilenenden je nach
# Betriebssystem (Windows: CRLF) und würden das LF-Format v1 verfälschen bzw. CR verbergen.
def read_lines(path: Path) -> list[str]:
    return path.read_bytes().decode("utf-8").split("\n")[:-1]


def write_lines(path: Path, lines: list[str], *, trailing_newline: bool = True) -> None:
    text = "\n".join(lines) + ("\n" if trailing_newline else "")
    path.write_bytes(text.encode("utf-8"))


def raw_difference_labels(before, after, threshold, close_kernel_px=5):
    """E-40a oracle: independent threshold + baseline noise closing, before dart joins."""
    import cv2
    import numpy as np
    difference = np.abs(after.astype(np.int16) - before.astype(np.int16))
    changed = np.any(difference >= threshold, axis=2) if difference.ndim == 3 else difference >= threshold
    mask = changed.astype(np.uint8)
    k = max(1, int(close_kernel_px))
    if k > 1:
        kernel = np.ones((k, k), np.uint8)
        mask = cv2.erode(cv2.dilate(mask, kernel), kernel)
    return cv2.connectedComponents(mask, connectivity=8)[1]


def observe_with_raw_sources(monkeypatch, before, after, calibration, config=None):
    """Count source labels of actual fitted pixels, never using the reported counter."""
    import localdarts_vision.detection.observe as observation
    from localdarts_vision.detection import DetectionConfig
    config = DetectionConfig() if config is None else config
    used = []
    original = observation._core_width_px
    def measured(points, *args):
        used.append(points.copy())
        return original(points, *args)
    with monkeypatch.context() as patch:
        patch.setattr(observation, '_core_width_px', measured)
        result = observation.observe_camera(before, after, calibration, config)
    labels = raw_difference_labels(before, after, config.diff_threshold, config.close_kernel_px)
    sources = {int(labels[int(y), int(x)]) for x, y in used[-1]} - {0} if used else set()
    if result.found:
        assert len(used) == 1
    return result, sources
