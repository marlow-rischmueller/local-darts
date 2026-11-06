"""PK-04: Orientierungsprüfung (SYS-10, SYS-11) mit synthetisch gezeichneter Scheibe."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from calib_helpers import (
    mirror_x,
    render_scene,
    rotation_mm,
    tilted_homography,
    write_board_json,
)
from localdarts_vision.calibration import (
    CalibrationStatus,
    is_mirrored,
    load_calibration,
    validate_orientation,
)


def _cal(tmp_path: Path, h: np.ndarray, name: str = "board.json"):
    cal = load_calibration(write_board_json(tmp_path / name, h))
    return cal


def test_correct_calibration_is_valid(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = _cal(tmp_path, h)
    frame = render_scene(h)
    assert is_mirrored(cal) is False
    res = validate_orientation(cal, frame)
    assert res.status is CalibrationStatus.GUELTIG, res.details
    assert res.rotation_steps == 0


def test_correct_calibration_with_noise_and_texture_is_valid(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = _cal(tmp_path, h)
    frame = render_scene(h, textured=True, with_background=True).astype(np.float32)
    frame += np.random.default_rng(3).normal(0, 6, frame.shape)
    res = validate_orientation(cal, np.clip(frame, 0, 255).astype(np.uint8))
    assert res.status is CalibrationStatus.GUELTIG, res.details


def test_mirrored_winding_is_detected(tmp_path: Path) -> None:
    h = tilted_homography()
    assert is_mirrored(_cal(tmp_path, h @ mirror_x())) is True
    assert is_mirrored(_cal(tmp_path, h)) is False


@pytest.mark.parametrize("steps", [1, 7, -1, -7])
def test_rotated_by_odd_number_of_sectors_is_not_valid(tmp_path: Path, steps: int) -> None:
    # SYS-11: Kreis passt weiterhin (kleiner Fitfehler), nur die Zahlen sind verdreht.
    h = tilted_homography()
    cal = _cal(tmp_path, h @ rotation_mm(steps))
    assert cal.rms_px is not None and cal.rms_px < 2.0
    res = validate_orientation(cal, render_scene(h))
    assert res.status is not CalibrationStatus.GUELTIG, res.details
    assert res.rotation_steps is None or res.rotation_steps % 2 == 1


def test_mirrored_image_with_correctly_converted_calibration_may_be_valid(tmp_path: Path) -> None:
    # SYS-10: Bild ist gespiegelt, Homographie rechnet die Spiegelung nachweislich korrekt um.
    h = tilted_homography()
    frame = render_scene(h, mirror=True)
    cal = _cal(tmp_path, h @ mirror_x())
    assert is_mirrored(cal) is True
    res = validate_orientation(cal, frame, mirrored_input=True)
    assert res.status is CalibrationStatus.GUELTIG, res.details


def test_rotated_calibration_on_mirrored_image_is_not_valid(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = _cal(tmp_path, h @ mirror_x() @ rotation_mm(1))
    res = validate_orientation(cal, render_scene(h, mirror=True))
    assert res.status is not CalibrationStatus.GUELTIG


def test_blank_frame_is_not_valid(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = _cal(tmp_path, h)
    frame = np.full((720, 1280, 3), 128, np.uint8)
    assert validate_orientation(cal, frame).status is not CalibrationStatus.GUELTIG


def test_validation_does_not_modify_frame(tmp_path: Path) -> None:
    h = tilted_homography()
    frame = render_scene(h)
    before = frame.copy()
    validate_orientation(_cal(tmp_path, h), frame)
    assert np.array_equal(frame, before)
