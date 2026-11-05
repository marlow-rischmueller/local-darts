"""PK-04: Laden, Transformationen und Skala der Kalibrierung."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from calib_helpers import tilted_homography, write_board_json
from localdarts_vision.calibration import CalibrationError, load_calibration, load_calibrations

AFFINE = np.array([[2.0, 0.0, 640.0], [0.0, -2.0, 360.0], [0.0, 0.0, 1.0]])  # 2 px/mm


def test_load_valid_file(tmp_path: Path) -> None:
    cal = load_calibration(write_board_json(tmp_path / "board.json", AFFINE, "S20"))
    assert cal.camera_id == "S20"
    assert cal.image_size == (1280, 720)
    assert cal.rms_px == pytest.approx(1.0)
    assert cal.created_at.startswith("2026-10-23")
    assert np.allclose(cal.homography, AFFINE)


def test_load_calibrations_directory(tmp_path: Path) -> None:
    write_board_json(tmp_path / "S15" / "board.json", AFFINE, "S15")
    write_board_json(tmp_path / "S20" / "board.json", tilted_homography(), "S20")
    cals = load_calibrations(tmp_path)
    assert set(cals) == {"S15", "S20"}
    assert cals["S20"].camera_id == "S20"


def test_roundtrip_affine_and_perspective(tmp_path: Path) -> None:
    pts = np.array([[0.0, 0.0], [100.0, 20.0], [-120.0, 80.0], [30.0, -165.0], [0.0, 170.0]])
    for h in (AFFINE, tilted_homography()):
        cal = load_calibration(write_board_json(tmp_path / "board.json", h))
        px = cal.to_image(pts)
        assert px.shape == (5, 2)
        assert np.allclose(cal.to_board(px), pts, atol=1e-6)
    cal = load_calibration(write_board_json(tmp_path / "board.json", AFFINE))
    assert np.allclose(cal.to_image(np.array([[0.0, 0.0], [10.0, 10.0]])), [[640.0, 360.0], [660.0, 340.0]])


def test_to_image_matches_independent_projection(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = load_calibration(write_board_json(tmp_path / "board.json", h))
    p = np.array([57.0, -33.0])
    v = h @ np.array([p[0], p[1], 1.0])
    assert np.allclose(cal.to_image(p[None, :])[0], v[:2] / v[2], atol=1e-6)


def test_mm_per_px_affine(tmp_path: Path) -> None:
    cal = load_calibration(write_board_json(tmp_path / "board.json", AFFINE))
    assert cal.mm_per_px(np.array([0.0, 0.0])) == pytest.approx(0.5, rel=1e-6)
    assert cal.mm_per_px(np.array([120.0, -40.0])) == pytest.approx(0.5, rel=1e-6)


def test_mm_per_px_perspective_is_between_directional_scales(tmp_path: Path) -> None:
    h = tilted_homography()
    cal = load_calibration(write_board_json(tmp_path / "board.json", h))
    p = np.array([40.0, 60.0])
    scales = []
    for d in ([1.0, 0.0], [0.0, 1.0], [0.7071, 0.7071], [0.7071, -0.7071]):
        a = cal.to_image(p[None, :])[0]
        b = cal.to_image((p + np.array(d))[None, :])[0]
        scales.append(np.linalg.norm(b - a) / np.linalg.norm(d))  # px pro mm
    value = cal.mm_per_px(p)
    assert 1.0 / max(scales) * 0.95 <= value <= 1.0 / min(scales) * 1.05


@pytest.mark.parametrize(
    "content",
    [
        "",
        "{ nicht json",
        "[]",
        "{}",
        json.dumps({"camera_id": "S1", "image_size": [1280, 720]}),
        json.dumps({"camera_id": "S1", "image_size": [1280, 720], "homography": [[1, 0], [0, 1]]}),
        json.dumps({"camera_id": "S1", "image_size": [1280, 720], "homography": [[1, 2, 3], [4, 5, 6], [7, 8, "x"]]}),
        json.dumps({"camera_id": "S1", "image_size": [1280, 720], "homography": [[0, 0, 0], [0, 0, 0], [0, 0, 1]]}),
        json.dumps({"camera_id": "S1", "image_size": [1280, 720], "homography": [[1, 2, 3], [2, 4, 6], [0, 0, 1]]}),
        json.dumps({"camera_id": "S1", "image_size": [1280, 720], "homography": [[1, 0, float("nan")], [0, 1, 0], [0, 0, 1]]}),
    ],
)
def test_broken_files_raise_calibration_error(tmp_path: Path, content: str) -> None:
    path = tmp_path / "board.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(CalibrationError):
        load_calibration(path)


def test_missing_file_raises_calibration_error(tmp_path: Path) -> None:
    with pytest.raises(CalibrationError):
        load_calibration(tmp_path / "gibt_es_nicht.json")


def test_binary_garbage_raises_calibration_error(tmp_path: Path) -> None:
    path = tmp_path / "board.json"
    path.write_bytes(b"\xff\xfe\x00\x01garbage")
    with pytest.raises(CalibrationError):
        load_calibration(path)


def test_non_ascii_path(tmp_path: Path) -> None:
    folder = tmp_path / "Kamera Ünïcödé 日本"
    cal = load_calibration(write_board_json(folder / "board.json", AFFINE, "S16"))
    assert cal.camera_id == "S16"
    assert set(load_calibrations(folder.parent)) == {"S16"}
