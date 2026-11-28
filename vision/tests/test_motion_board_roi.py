"""L1: dieselbe Board-Umgebung für Spiel und Leerbildaufnahme (SIMULIERT/REPLAY)."""
from __future__ import annotations

from collections import deque
from dataclasses import replace
import json
import os
from pathlib import Path

import numpy as np
import pytest

from localdarts_vision.calibration import CameraCalibration, RadialProjection, SessionCalibration, load_calibrations
from localdarts_vision.detection import DetectionConfig, DetectionMachine, MachineConfig
from localdarts_vision.recording.format import decode_png
from localdarts_vision.reference_recapture import ReferenceRecapture


CAMERAS = ("S15", "S16", "S20")
HOME_DATA = Path(os.environ.get("USERPROFILE", Path.home())) / "LocalDartsData"


def motion_scene(config=MachineConfig(), *, center=256):
    h = np.array([[0.65, 0, center], [0, -0.65, 256], [0, 0, 1]])
    calibrations = {cid: CameraCalibration(cid, h, (512, 512), "", None, "synthetisch") for cid in CAMERAS}
    machine = DetectionMachine(calibrations, config)
    frames = {cid: np.full((512, 512, 3), 30, np.uint8) for cid in CAMERAS}
    machine.set_empty_reference(frames)
    return machine, frames


def change(frames, center, size, cameras=("S15",)):
    x, y = center
    w, h = size
    result = frames.copy()
    for cid in cameras:
        result[cid] = frames[cid].copy()
        result[cid][y - h:y + h, x - w:x + w] = 200
    return result


@pytest.mark.parametrize("center,size,expected", [
    ((34, 34), (28, 28), set()),                   # Wand
    ((275, 235), (32, 24), {"S15"}),              # Hand am Board
    ((260, 300), (36, 4), {"S15"}),               # Dart am Board, eine Kamera genügt
    ((402, 256), (9, 14), {"S15"}),               # Board-Außenkante bei etwa 225 mm
])
def test_motion_counts_only_board_surroundings(center, size, expected):
    machine, empty = motion_scene()
    changed = change(empty, center, size)
    assert machine._moving_cameras(empty, changed) == expected


def test_full_resolution_dilation_and_configurable_radius():
    no_margin = MachineConfig(detection=DetectionConfig(motion_roi_dilate_px=0))
    smaller = replace(no_margin, detection=replace(no_margin.detection, motion_roi_radius_mm=210))
    for config, expected in ((MachineConfig(), True), (no_margin, False), (smaller, False)):
        machine, empty = motion_scene(config)
        assert machine._moved(empty, change(empty, (447, 256), (9, 18))) is expected
    machine, empty = motion_scene(smaller)
    assert not machine._moved(empty, change(empty, (417, 256), (8, 14)))
    machine, empty = motion_scene(no_margin)
    assert machine._moved(empty, change(empty, (417, 256), (8, 14)))


def test_motion_uses_the_current_homography():
    machine, empty = motion_scene()
    changed = change(empty, (475, 256), (12, 22))
    assert not machine._moved(empty, changed)
    calibration = machine._calibrations["S15"]
    shift = np.array([[1, 0, 36], [0, 1, 0], [0, 0, 1]])
    machine._calibrations["S15"] = replace(calibration, homography=shift @ calibration.homography)
    assert machine._moving_cameras(empty, changed) == {"S15"}


def test_motion_uses_compensated_radial_projection():
    machine, empty = motion_scene()
    calibration = machine._calibrations["S15"]
    projection = RadialProjection(calibration.homography, (256, 256), 256, 0.12)
    calibration = replace(calibration, projection=projection)
    shift = np.array([[1, 0, 36], [0, 1, 0], [0, 0, 1]])
    changed = change(empty, (481, 256), (10, 22))
    machine._calibrations["S15"] = calibration
    assert not machine._moved(empty, changed)
    machine._calibrations["S15"] = SessionCalibration(calibration, shift @ calibration.homography, shift, 36)
    assert machine._moving_cameras(empty, changed) == {"S15"}


def test_motion_uses_legacy_homography_and_falls_back_without_calibration():
    calibrated, empty = motion_scene()
    machine = DetectionMachine({**calibrated._calibrations, "S16": None})
    background = change(empty, (34, 34), (28, 28), CAMERAS)
    board = change(empty, (275, 235), (32, 24), CAMERAS)
    assert machine._moving_cameras(empty, background) == {"S16"}
    assert machine._moving_cameras(empty, board) == set(CAMERAS)


@pytest.mark.parametrize("center,accepted", [((34, 34), True), ((275, 235), False)],
                         ids=["hintergrund", "board"])
def test_recapture_quiet_interval_with_alternating_frames(center, accepted):
    machine, empty = motion_scene()
    changed = change(empty, center, (28, 28))

    def metadata(at):
        return {cid: {"source_t": at, "generation": 1, "identity_valid": True} for cid in CAMERAS}

    check = ReferenceRecapture(machine, metadata(0), 0)
    results = [check.feed(empty if i % 2 else changed, metadata(i / 4), i / 4) for i in range(1, 6)]
    assert results == [False, False, False, False, accepted]


@pytest.fixture(scope="module")
def hw1():
    root = Path(os.environ.get("LOCALDARTS_HW1_DATA", HOME_DATA / "hw1"))
    steps = [(path.parent, row) for path in sorted(root.glob("*/steps.jsonl"))
             for row in map(json.loads, path.read_text(encoding="utf-8").splitlines())
             if row["status"] == "complete"]
    calibration = HOME_DATA / "calibration" / "2026-11-06_abend"
    if not steps or not calibration.is_dir():
        pytest.skip("HW1-Aufnahmen oder passende Kalibrierung fehlen")
    return steps, load_calibrations(calibration)


@pytest.mark.replay
@pytest.mark.parametrize("step,expected", [("A1", False), ("A2", False), ("A9", False), ("A10", False),
                                           ("A14", False), ("A3", True), ("A12", True)])
def test_hw1_motion_at_point_two_and_two_point_six_seconds(hw1, step, expected):
    steps, calibrations = hw1
    attempts = [(session, row) for session, row in steps if row["step"] == step]
    if not attempts:
        pytest.skip(f"HW1-Aufnahme {step} fehlt")
    machine = DetectionMachine(calibrations)
    gaps = (1, 13)  # 5 Hz im HW1-Aufnahmeplan
    for session, row in attempts:
        recent = deque(maxlen=max(gaps))
        moved = dict.fromkeys(gaps, 0)
        for sample in row["samples"]:
            paths = {cid: session / sample["cameras"][cid]["file"] for cid in CAMERAS}
            try:
                frames = {cid: decode_png(path.read_bytes()) for cid, path in paths.items()}
            except FileNotFoundError as exc:
                pytest.skip(f"HW1-Bild fehlt: {exc.filename}")
            for gap in gaps:
                if len(recent) >= gap:
                    moved[gap] += bool(machine._moving_cameras(recent[-gap], frames))
            recent.append(frames)
        assert len(row["samples"]) > max(gaps)
        print(f"{step}/{row['attempt']}: bewegte Bildsatzpaare {moved}")
        assert all((count > 0) == expected for count in moved.values()), (step, row["attempt"], moved)
