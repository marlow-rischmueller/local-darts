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
