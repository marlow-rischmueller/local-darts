"""PK-04: Sitzungskompensation (Drift) per SIFT im Board-Bereich."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from calib_helpers import render_scene, tilted_homography, translation, write_board_json
from localdarts_vision.calibration import (
    CalibrationError,
    DriftConfig,
    compensate,
    load_calibration,
)
from localdarts_vision.calibration.session import ExcessiveDrift

POINTS_MM = np.array([[0.0, 0.0], [100.0, 50.0], [-120.0, 60.0], [40.0, -150.0], [0.0, 160.0], [-90.0, -90.0]])


@pytest.fixture(scope="module")
def h_ref() -> np.ndarray:
    return tilted_homography()


@pytest.fixture
def base(tmp_path: Path, h_ref: np.ndarray):
    path = write_board_json(tmp_path / "board.json", h_ref)
    return load_calibration(path), path


@pytest.fixture(scope="module")
def reference(h_ref: np.ndarray) -> np.ndarray:
    return render_scene(h_ref, textured=True, with_background=True)


def _expected(h_ref: np.ndarray, dx: float, dy: float) -> np.ndarray:
    v = (translation(dx, dy) @ h_ref) @ np.vstack([POINTS_MM.T, np.ones(len(POINTS_MM))])
    return (v[:2] / v[2]).T


def test_whole_image_shift_is_corrected_within_one_pixel(base, h_ref, reference) -> None:
    cal, _ = base
    dx, dy = 7.0, -5.0
    frame = render_scene(translation(dx, dy) @ h_ref, textured=True, with_background=True, bg_shift=(dx, dy))
    res = compensate(cal, reference, frame)
    got = (res.homography @ np.vstack([POINTS_MM.T, np.ones(len(POINTS_MM))]))
    got = (got[:2] / got[2]).T
    assert np.abs(got - _expected(h_ref, dx, dy)).max() <= 1.0
    assert res.drift_px == pytest.approx(np.hypot(dx, dy), abs=2.0)
    assert res.base is cal


def test_only_board_moved_background_unchanged_is_detected(base, h_ref, reference) -> None:
    # Gegenfall: Hintergrund identisch, nur die Scheibe ist verschoben.
    cal, _ = base
    dx, dy = -6.0, 4.0
    frame = render_scene(translation(dx, dy) @ h_ref, textured=True, with_background=True)
    res = compensate(cal, reference, frame)
    got = (res.homography @ np.vstack([POINTS_MM.T, np.ones(len(POINTS_MM))]))
    got = (got[:2] / got[2]).T
    assert np.abs(got - _expected(h_ref, dx, dy)).max() <= 1.0
    assert res.drift_px > 3.0


def test_unchanged_frame_gives_identity(base, reference, h_ref) -> None:
    cal, _ = base
    res = compensate(cal, reference, reference.copy())
    assert res.drift_px < 0.5
    assert np.allclose(res.correction / res.correction[2, 2], np.eye(3), atol=1e-2)


def test_too_large_drift_raises(base, h_ref, reference) -> None:
    cal, _ = base
    frame = render_scene(translation(60.0, 0.0) @ h_ref, textured=True, with_background=True, bg_shift=(60.0, 0.0))
    with pytest.raises(ExcessiveDrift, match="überschreitet Grenze 20.0 px"):
        compensate(cal, reference, frame, DriftConfig(max_drift_px=20.0))


def test_base_calibration_and_file_stay_unchanged(base, h_ref, reference) -> None:
    cal, path = base
    h_before = cal.homography.copy()
    file_before = path.read_bytes()
    dx, dy = 5.0, 5.0
    frame = render_scene(translation(dx, dy) @ h_ref, textured=True, with_background=True, bg_shift=(dx, dy))
    res = compensate(cal, reference, frame)
    assert np.array_equal(cal.homography, h_before)
    assert np.array_equal(res.base.homography, h_before)
    assert path.read_bytes() == file_before
    assert not np.allclose(res.homography, h_before)
    assert load_calibration(path).homography.tolist() == cal.homography.tolist()


def test_failed_compensation_leaves_base_unchanged(base, h_ref, reference) -> None:
    cal, path = base
    h_before = cal.homography.copy()
    file_before = path.read_bytes()
    frame = render_scene(translation(80.0, 0.0) @ h_ref, textured=True, with_background=True, bg_shift=(80.0, 0.0))
    with pytest.raises(CalibrationError):
        compensate(cal, reference, frame, DriftConfig(max_drift_px=10.0))
    assert np.array_equal(cal.homography, h_before)
    assert path.read_bytes() == file_before
