"""PK-04: echte Kalibrierungen und Leerbilder (nur lokal vorhanden, sonst übersprungen).

LOCALDARTS_TEST_DATA zeigt auf das `.local`-Verzeichnis des Hauptprojekts. Erwartet werden:
  <root>/oss_sandbox/dartscore_home/data/calibration/<Kamera>/board.json
  <root>/start_2026-11-05/leerbilder/d<Gerät>_<nn>.jpg   (Gerät 0=S16, 1=S20, 2=S15)
"""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from localdarts_vision.calibration import (
    CalibrationError,
    CalibrationStatus,
    compensate,
    is_mirrored,
    load_calibration,
    validate_orientation,
)

pytestmark = pytest.mark.replay

DEVICES = {0: "S16", 1: "S20", 2: "S15"}


def _root() -> Path:
    value = os.environ.get("LOCALDARTS_TEST_DATA")
    if not value:
        pytest.skip("LOCALDARTS_TEST_DATA nicht gesetzt (Verzeichnis .local mit echten Kalibrierungen/Leerbildern)")
    root = Path(value)
    if not root.is_dir():
        pytest.skip(f"LOCALDARTS_TEST_DATA={value} ist kein Verzeichnis")
    return root


def _read(path: Path) -> np.ndarray:
    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    assert img is not None, f"Bild nicht lesbar: {path}"
    return img


@pytest.fixture(params=sorted(DEVICES))
def real(request: pytest.FixtureRequest):
    root = _root()
    device = request.param
    cam = DEVICES[device]
    board = root / "oss_sandbox" / "dartscore_home" / "data" / "calibration" / cam / "board.json"
    images = sorted((root / "start_2026-11-05" / "leerbilder").glob(f"d{device}_*.jpg"))
    if not board.is_file():
        pytest.skip(f"Kalibrierung fehlt: {board}")
    if len(images) < 2:
        pytest.skip(f"weniger als 2 Leerbilder für Gerät {device} unter {root / 'start_2026-11-05' / 'leerbilder'}")
    return load_calibration(board), images


def test_real_calibration_is_valid_and_not_mirrored(real) -> None:
    cal, images = real
    assert is_mirrored(cal) is False
    res = validate_orientation(cal, _read(images[0]))
    assert res.status is CalibrationStatus.GUELTIG, f"{cal.camera_id}: {res.status} {res.details}"


def test_real_drift_against_board_reference_is_small(real) -> None:
    cal, images = real
    ref_path = Path(cal.source).parent / "board_reference.png"
    if not ref_path.is_file():
        pytest.skip(f"board_reference.png fehlt: {ref_path}")
    before_file = Path(cal.source).read_bytes()
    res = compensate(cal, _read(ref_path), _read(images[0]))
    print(f"REAL {cal.camera_id} drift_px={res.drift_px:.2f}")
    assert res.drift_px < 12.0, f"{cal.camera_id}: drift_px={res.drift_px}"
    assert Path(cal.source).read_bytes() == before_file


def test_real_drift_between_empty_frames_is_small(real) -> None:
    cal, images = real
    reference = _read(images[0])
    frame = _read(images[-1])
    res = compensate(cal, reference, frame)
    assert res.drift_px < 12.0, f"{cal.camera_id}: drift_px={res.drift_px}"


# --- Nachbesserung Review 1, Befund 8: bekannte Transformationen auf Realbilder ---
CONTROL_POINTS_MM = np.array(
    [[0.0, 0.0], [30.0, 20.0], [-80.0, 60.0], [135.0, -40.0], [-20.0, -150.0], [60.0, 140.0], [-140.0, -30.0]]
)


def _reference(cal) -> np.ndarray:
    path = Path(cal.source).parent / "board_reference.png"
    if not path.is_file():
        pytest.skip(f"board_reference.png fehlt: {path}")
    return _read(path)


def _known_transform(shape: tuple[int, int, int]) -> np.ndarray:
    h, w = shape[:2]
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 0.4, 1.004)  # 0,4 Grad, 0,4 % Skalierung
    m[:, 2] += (6.0, -4.0)
    return np.vstack([m, [0.0, 0.0, 1.0]])


def _project(m: np.ndarray, pts: np.ndarray) -> np.ndarray:
    v = m @ np.vstack([pts.T, np.ones(len(pts))])
    return (v[:2] / v[2]).T


def test_real_known_transformation_is_recovered_at_independent_points(real) -> None:
    cal, _ = real
    ref = _reference(cal)
    m = _known_transform(ref.shape)
    frame = cv2.warpPerspective(ref, m, (ref.shape[1], ref.shape[0]), flags=cv2.INTER_LINEAR)
    res = compensate(cal, ref, frame)
    expected = _project(m, cal.to_image(CONTROL_POINTS_MM))
    got = _project(res.homography, CONTROL_POINTS_MM)
    err = np.linalg.norm(got - expected, axis=1)
    assert err.max() <= 1.5, f"{cal.camera_id}: Kontrollpunktfehler {err.round(2)}"
    assert res.drift_px > 3.0  # eine Identitätskorrektur würde hier scheitern


def test_real_board_moved_in_front_of_unchanged_background_raises(real) -> None:
    cal, _ = real
    ref = _reference(cal)
    shift = np.array([[1, 0, 25.0], [0, 1, 0.0]], np.float32)
    moved = cv2.warpAffine(ref, shift, (ref.shape[1], ref.shape[0]), flags=cv2.INTER_LINEAR)
    ang = np.linspace(0, 2 * np.pi, 120, endpoint=False)
    rim = np.stack([172.0 * np.sin(ang), 172.0 * np.cos(ang)], axis=1)
    mask = np.zeros(ref.shape[:2], np.uint8)
    cv2.fillPoly(mask, [np.round(cal.to_image(rim) + (25.0, 0.0)).astype(np.int32)], 255)
    frame = np.where(mask[..., None] > 0, moved, ref)  # Scheibe verschoben, Hintergrund unverändert
    with pytest.raises(CalibrationError):
        compensate(cal, ref, frame)


def test_real_local_motion_only_raises(real) -> None:
    cal, _ = real
    ref = _reference(cal)
    frame = cv2.GaussianBlur(ref, (0, 0), 40)  # praktisch merkmalslos
    x, y = np.round(cal.to_image(np.array([[0.0, 0.0]]))[0]).astype(int)
    frame[y - 30 : y + 30, x - 30 + 6 : x + 30 + 6] = ref[y - 30 : y + 30, x - 30 : x + 30]  # nur ein Stück, 6 px
    with pytest.raises(CalibrationError):
        compensate(cal, ref, frame)


# --- Basiswert je Kamera ---
from dataclasses import replace  # noqa: E402

from localdarts_vision.calibration import make_baseline, measure_geometry  # noqa: E402


def _mm_translation(dx: float, dy: float) -> np.ndarray:
    return np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1.0]])


def test_real_calibration_with_own_baseline_is_valid(real) -> None:
    cal, images = real
    base = make_baseline(cal, _read(images[0]))
    res = validate_orientation(cal, _read(images[-1]), baseline=base)
    print(f"REAL {cal.camera_id} baseline={base.geometry_error_mm:.2f} now={res.geometry_error_mm}")
    assert res.status is CalibrationStatus.GUELTIG, f"{cal.camera_id}: {res.details}"
    assert res.baseline_used is True


@pytest.mark.parametrize("dx,dy", [(3.0, 0.0), (-3.0, 0.0), (0.0, 3.0), (0.0, -3.0)])
def test_real_calibration_shifted_3mm_is_not_valid_with_baseline(real, dx: float, dy: float) -> None:
    cal, images = real
    base = make_baseline(cal, _read(images[0]))
    shifted = replace(cal, homography=cal.homography @ _mm_translation(dx, dy))
    res = validate_orientation(shifted, _read(images[-1]), baseline=base)
    m = measure_geometry(shifted, _read(images[-1]))
    print(f"REAL3MM {cal.camera_id} ({dx},{dy}) base={base.geometry_error_mm:.2f} shifted={m.geometry_error_mm}")
    assert res.status is not CalibrationStatus.GUELTIG, f"{cal.camera_id}: {res.details}"


def test_real_absolute_limit_accepts_real_calibrations(real) -> None:
    cal, images = real
    res = validate_orientation(cal, _read(images[0]))
    assert res.status is CalibrationStatus.GUELTIG, f"{cal.camera_id}: {res.details}"
    assert res.baseline_used is False


# --- Review 4 ---
from localdarts_vision.calibration import load_baseline, save_baseline  # noqa: E402
from localdarts_vision.calibration.geometry import change_from_baseline  # noqa: E402


@pytest.mark.parametrize("factor", [1.35, 0.7, 0.5])
def test_real_brightness_change_keeps_baseline_valid(real, factor: float) -> None:
    cal, images = real
    frame = _read(images[0])
    base = make_baseline(cal, frame)
    changed = np.clip(frame.astype(np.float32) * factor, 0, 255).astype(np.uint8)
    res = validate_orientation(cal, changed, baseline=base)
    print(f"REALBRIGHT {cal.camera_id} x{factor}: {res.status.name} {res.details}")
    assert res.status is CalibrationStatus.GUELTIG, f"{cal.camera_id} x{factor}: {res.details}"


@pytest.mark.parametrize("dx,dy", [(3.0, 0.0), (-3.0, 0.0), (0.0, 3.0), (0.0, -3.0)])
def test_real_3mm_shift_exceeds_change_limit_directly(real, dx: float, dy: float) -> None:
    cal, images = real
    frame = _read(images[-1])
    base = make_baseline(cal, _read(images[0]))
    shifted = replace(cal, homography=cal.homography @ _mm_translation(dx, dy))
    change = change_from_baseline(base, measure_geometry(shifted, frame))
    assert change is None or change > 1.5, f"{cal.camera_id}: change={change}"


def test_real_baseline_is_bound_to_homography(real, tmp_path: Path) -> None:
    cal, images = real
    frame = _read(images[0])
    save_baseline(tmp_path / "baseline.json", make_baseline(cal, frame))
    loaded = load_baseline(tmp_path / "baseline.json")
    for deg in (36.0, -36.0):
        a = np.radians(deg)
        rot = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1.0]])
        res = validate_orientation(replace(cal, homography=cal.homography @ rot), frame, baseline=loaded)
        assert res.status is CalibrationStatus.UNGUELTIG, f"{cal.camera_id} {deg}: {res.details}"


def test_real_dart_like_occlusions_do_not_flag_geometry(real) -> None:
    cal, images = real
    frame = _read(images[0])
    base = make_baseline(cal, frame)
    covered = frame.copy()
    for angle in (9.5, 27.5, 45.5):
        a = np.radians(angle)
        x, y = np.round(cal.to_image(np.array([[130.0 * np.sin(a), 130.0 * np.cos(a)]]))[0]).astype(int)
        covered[max(y - 40, 0) : y, x : x + 8] = 20
    res = validate_orientation(cal, covered, baseline=base)
    assert res.status is CalibrationStatus.GUELTIG, f"{cal.camera_id}: {res.details}"
