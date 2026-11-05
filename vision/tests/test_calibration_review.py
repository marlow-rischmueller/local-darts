"""PK-04 Nachbesserung nach Codex-Review 1: Gegenfälle zu Befunden 1 bis 4."""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
import pytest

from calib_helpers import (
    background,
    mirror_x,
    render_scene,
    tilted_homography,
    translation,
    write_board_json,
)
from localdarts_vision.calibration import (
    CalibrationError,
    CalibrationStatus,
    DriftConfig,
    compensate,
    is_mirrored,
    load_calibration,
    validate_orientation,
)


def _cal(tmp_path: Path, h: np.ndarray):
    return load_calibration(write_board_json(tmp_path / "board.json", h))


def _rot_z(deg: float) -> np.ndarray:
    a = math.radians(deg)
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])


# --- Befund 2: Spiegelung ---
def test_unmirrored_image_with_mirrored_homography_is_not_valid(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = _cal(tmp_path, h @ mirror_x())
    assert is_mirrored(cal)
    res = validate_orientation(cal, render_scene(h))
    assert res.status is CalibrationStatus.GESPIEGELT, res.details


def test_mirrored_image_with_unmirrored_homography_is_not_valid(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = _cal(tmp_path, h)
    res = validate_orientation(cal, render_scene(h, mirror=True), mirrored_input=True)
    assert res.status is CalibrationStatus.GESPIEGELT, res.details


def test_declared_mirror_matches_mirrored_homography(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = _cal(tmp_path, h @ mirror_x())
    res = validate_orientation(cal, render_scene(h, mirror=True), mirrored_input=True)
    assert res.status is CalibrationStatus.GUELTIG, res.details


# --- Befund 3: Ringgeometrie ---
@pytest.mark.parametrize(
    "name,matrix",
    [
        ("scale 103/166", np.diag([103 / 166, 103 / 166, 1.0])),
        ("scale 1.6", np.diag([1.6, 1.6, 1.0])),
        ("scale 0.8", np.diag([0.8, 0.8, 1.0])),
        ("rotation 6 deg", _rot_z(6.0)),
        ("rotation -6 deg", _rot_z(-6.0)),
    ],
)
def test_wrong_ring_geometry_is_not_valid(tmp_path: Path, name: str, matrix: np.ndarray) -> None:
    h = tilted_homography()
    res = validate_orientation(_cal(tmp_path, h @ matrix), render_scene(h))
    assert res.status is not CalibrationStatus.GUELTIG, f"{name}: {res.details}"


@pytest.mark.parametrize("dx,dy", [(10, 0), (-10, 0), (0, 10), (0, -10), (8, 8)])
def test_large_shift_is_not_valid(tmp_path: Path, dx: float, dy: float) -> None:
    h = tilted_homography()
    res = validate_orientation(_cal(tmp_path, translation(dx, dy) @ h), render_scene(h))
    assert res.status is not CalibrationStatus.GUELTIG, res.details


@pytest.mark.parametrize("color", [(30, 30, 200), (40, 150, 40), (205, 225, 235)])
def test_uniform_frames_are_not_valid(tmp_path: Path, color: tuple[int, int, int]) -> None:
    frame = np.full((720, 1280, 3), color, np.uint8)
    assert validate_orientation(_cal(tmp_path, tilted_homography()), frame).status is not CalibrationStatus.GUELTIG


def test_singles_coloured_like_rings_are_not_valid(tmp_path: Path) -> None:
    # Ganze Sektoren rot/grün gefüllt (Einzelfelder ringfarben): darf nicht als gültig gelten.
    h = tilted_homography()
    frame = render_scene(h)
    mask = render_scene(h, textured=False)
    red = np.zeros_like(frame)
    red[:] = (30, 30, 200)
    painted = np.where(np.abs(mask.astype(int) - 90).sum(axis=2, keepdims=True) > 0, red, frame)
    assert validate_orientation(_cal(tmp_path, h), painted).status is not CalibrationStatus.GUELTIG


# --- Befunde 1 und 4: Drift ---
def _scene(h: np.ndarray, **kw) -> np.ndarray:
    return render_scene(h, textured=True, with_background=True, **kw)


def test_board_moved_25px_in_front_of_unchanged_textured_background_raises(tmp_path: Path) -> None:
    h = tilted_homography()
    ref = _scene(h)
    frame = _scene(translation(25.0, 0.0) @ h)  # Hintergrund unverändert
    with pytest.raises(CalibrationError):
        compensate(_cal(tmp_path, h), ref, frame, DriftConfig(max_drift_px=12.0))


def test_background_features_do_not_vote_for_zero_drift(tmp_path: Path) -> None:
    h = tilted_homography()
    ref = _scene(h)
    frame = _scene(translation(18.0, -9.0) @ h)
    try:
        res = compensate(_cal(tmp_path, h), ref, frame, DriftConfig(max_drift_px=50.0))
    except CalibrationError:
        return  # ebenfalls zulässig: kein belastbares Ergebnis
    assert res.drift_px > 15.0


def test_local_texture_patch_cannot_determine_global_correction(tmp_path: Path) -> None:
    h = tilted_homography()
    flat = np.full((720, 1280, 3), 120, np.uint8)
    rng = np.random.default_rng(5)
    patch = rng.integers(0, 255, (20, 20, 3), dtype=np.uint8)
    ref = flat.copy()
    ref[350:370, 620:640] = patch
    frame = flat.copy()
    frame[356:376, 620:640] = patch  # 6 px verschoben
    with pytest.raises(CalibrationError):
        compensate(_cal(tmp_path, h), ref, frame)


def test_moving_object_over_part_of_the_board_does_not_corrupt_correction(tmp_path: Path) -> None:
    h = tilted_homography()
    ref = _scene(h)
    frame = ref.copy()
    frame[200:420, 330:600] = background(seed=11)[200:420, 330:600]  # verdeckt ein Drittel, Rest unverändert
    try:
        res = compensate(_cal(tmp_path, h), ref, frame)
    except CalibrationError:
        return
    assert res.drift_px < 1.5


# --- Review 2: kombinierte Toleranzen (Verschiebung + Skalierung) ---
def test_combined_shift_and_scale_error_is_not_valid(tmp_path: Path) -> None:
    h = tilted_homography()
    wrong = h @ translation(3.0, 0.0) @ np.diag([1.015, 1.015, 1.0])
    res = validate_orientation(_cal(tmp_path, wrong), render_scene(h))
    assert res.status is not CalibrationStatus.GUELTIG, res.details


# --- Basiswert je Kamera (Review 3, Manager-Entscheidung) ---
from dataclasses import replace  # noqa: E402

from localdarts_vision.calibration import (  # noqa: E402
    load_baseline,
    make_baseline,
    measure_geometry,
    save_baseline,
)


def _mm_shift(dx: float, dy: float) -> np.ndarray:
    return translation(dx, dy)


COUNTER_CASES = {
    "iso 3mm + 1.015": lambda h: h @ translation(3, 0) @ np.diag([1.015, 1.015, 1.0]),
    "aniso x 1.015": lambda h: h @ translation(3, 0) @ np.diag([1.015, 1.0, 1.0]),
    "aniso x 0.985": lambda h: h @ translation(3, 0) @ np.diag([0.985, 1.0, 1.0]),
    "aniso x 1.015 neg": lambda h: h @ translation(-3, 0) @ np.diag([1.015, 1.0, 1.0]),
    "aniso x 0.985 neg": lambda h: h @ translation(-3, 0) @ np.diag([0.985, 1.0, 1.0]),
    "aniso y 1.015": lambda h: h @ translation(0, 3) @ np.diag([1.0, 1.015, 1.0]),
    "aniso y 0.985": lambda h: h @ translation(0, 3) @ np.diag([1.0, 0.985, 1.0]),
    "aniso y 1.015 neg": lambda h: h @ translation(0, -3) @ np.diag([1.0, 1.015, 1.0]),
    "aniso y 0.985 neg": lambda h: h @ translation(0, -3) @ np.diag([1.0, 0.985, 1.0]),
    "rot +2 shift y": lambda h: h @ translation(0, 3) @ _rot_z(2.0),
    "rot -2 shift y": lambda h: h @ translation(0, 3) @ _rot_z(-2.0),
    "rot +2 shift x": lambda h: h @ translation(3, 0) @ _rot_z(2.0),
    "rot -2 shift -x": lambda h: h @ translation(-3, 0) @ _rot_z(-2.0),
    "rot +2 shift -y": lambda h: h @ translation(0, -3) @ _rot_z(2.0),
    "shift 3 x": lambda h: h @ translation(3, 0),
    "shift 3 -x": lambda h: h @ translation(-3, 0),
    "shift 3 y": lambda h: h @ translation(0, 3),
    "shift 3 -y": lambda h: h @ translation(0, -3),
}


def test_correct_calibration_is_valid_with_its_own_baseline(tmp_path: Path) -> None:
    h = tilted_homography()
    frame = render_scene(h)
    cal = _cal(tmp_path, h)
    base = make_baseline(cal, frame)
    res = validate_orientation(cal, frame, baseline=base)
    assert res.status is CalibrationStatus.GUELTIG, res.details
    assert res.baseline_used is True
    assert res.geometry_error_mm is not None and res.geometry_error_mm <= base.geometry_error_mm + 1.5


@pytest.mark.parametrize("name", sorted(COUNTER_CASES))
def test_review_counter_cases_are_not_valid_with_baseline(tmp_path: Path, name: str) -> None:
    h = tilted_homography()
    frame = render_scene(h)
    base = make_baseline(_cal(tmp_path, h), frame)
    res = validate_orientation(_cal(tmp_path, COUNTER_CASES[name](h)), frame, baseline=base)
    assert res.status is not CalibrationStatus.GUELTIG, f"{name}: {res.details}"


def test_without_baseline_result_reports_absolute_mode(tmp_path: Path) -> None:
    h = tilted_homography()
    res = validate_orientation(_cal(tmp_path, h), render_scene(h))
    assert res.status is CalibrationStatus.GUELTIG
    assert res.baseline_used is False
    assert res.geometry_error_mm is not None


def test_measure_geometry_correct_calibration_has_tiny_error(tmp_path: Path) -> None:
    h = tilted_homography()
    m = measure_geometry(_cal(tmp_path, h), render_scene(h))
    assert m.sectors_used == 20
    assert m.per_sector.shape == (20, 2)
    assert m.geometry_error_mm is not None and m.geometry_error_mm < 1.0


def test_measure_geometry_blank_frame_is_not_evaluable(tmp_path: Path) -> None:
    m = measure_geometry(_cal(tmp_path, tilted_homography()), np.full((720, 1280, 3), 128, np.uint8))
    assert m.geometry_error_mm is None and m.sectors_used < 14


def test_baseline_roundtrip_and_board_json_untouched(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = _cal(tmp_path, h)
    board_bytes = (tmp_path / "board.json").read_bytes()
    base = make_baseline(cal, render_scene(h))
    save_baseline(tmp_path / "baseline.json", base)
    assert load_baseline(tmp_path / "baseline.json") == base
    assert (tmp_path / "board.json").read_bytes() == board_bytes
    with pytest.raises(CalibrationError):
        save_baseline(tmp_path / "board.json", base)
    assert (tmp_path / "board.json").read_bytes() == board_bytes


@pytest.mark.parametrize("content", ["", "{", "[]", '{"camera_id": "S1"}', '{"camera_id":"S1","geometry_error_mm":"x","measured_at":"a","calibration_created_at":"b"}',
                                     '{"camera_id":"S1","geometry_error_mm":-1,"measured_at":"a","calibration_created_at":"b"}'])
def test_broken_baseline_file_raises(tmp_path: Path, content: str) -> None:
    (tmp_path / "baseline.json").write_text(content, encoding="utf-8")
    with pytest.raises(CalibrationError):
        load_baseline(tmp_path / "baseline.json")
    with pytest.raises(CalibrationError):
        load_baseline(tmp_path / "fehlt.json")


def test_baseline_of_other_calibration_is_rejected(tmp_path: Path) -> None:
    h = tilted_homography()
    frame = render_scene(h)
    cal = _cal(tmp_path, h)
    base = make_baseline(cal, frame)
    for other in (replace(cal, created_at="2026-11-01T00:00:00+00:00"), replace(cal, camera_id="S99")):
        res = validate_orientation(other, frame, baseline=base)
        assert res.status is not CalibrationStatus.GUELTIG
        assert res.status is CalibrationStatus.UNGUELTIG, res.details
