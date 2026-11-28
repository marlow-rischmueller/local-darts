"""L1: dieselbe Board-Umgebung für Spiel und Leerbildaufnahme (SIMULIERT/REPLAY)."""
from __future__ import annotations

from collections import deque
from dataclasses import replace
import json
import math
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from localdarts_vision.calibration import CameraCalibration, RadialProjection, SessionCalibration, load_calibrations
from localdarts_vision.detection import BoardChanged, BoardObservation, DetectionConfig, DetectionMachine, MachineConfig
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


def smooth_wall_change(frames):
    image = frames["S15"]
    y = np.arange(image.shape[0])
    shade = np.rint(35 * np.exp(-0.5 * (y / 33)**2)).astype(np.uint8)
    return {**frames, "S15": cv2.add(image, np.broadcast_to(shade[:, None, None], image.shape))}


@pytest.mark.parametrize("center,size,expected", [
    ((34, 34), (28, 28), {"S15"}),                # Kantenobjekt vor der Wand
    ((275, 235), (32, 24), {"S15"}),              # Hand am Board
    ((260, 300), (36, 4), {"S15"}),               # Dart am Board, eine Kamera genügt
    ((402, 256), (9, 14), {"S15"}),               # Board-Außenkante bei etwa 225 mm
])
def test_motion_counts_structured_changes(center, size, expected):
    machine, empty = motion_scene()
    changed = change(empty, center, size)
    assert machine._moving_cameras(empty, changed) == expected


def test_smooth_wall_change_is_suppressed_outside_board():
    machine, empty = motion_scene()
    changed = smooth_wall_change(empty)
    assert np.count_nonzero(machine._difference(machine._reduce(empty["S15"]),
                                                machine._reduce(changed["S15"])) > 12) >= 40
    assert not machine._moved(empty, changed)


def in_motion_region(machine, image, x, y):
    shape = machine._reduce(image).shape[:2]
    region, _ = machine._motion_region("S15", image.shape[:2], shape)
    return bool(region[y // 4, x // 4])


def test_full_resolution_dilation_and_configurable_radius():
    no_margin = MachineConfig(detection=DetectionConfig(motion_roi_dilate_px=0))
    smaller = replace(no_margin, detection=replace(no_margin.detection, motion_roi_radius_mm=210))
    for config, expected in ((MachineConfig(), True), (no_margin, False), (smaller, False)):
        machine, empty = motion_scene(config)
        assert in_motion_region(machine, empty["S15"], 447, 256) is expected
    machine, empty = motion_scene(smaller)
    assert not in_motion_region(machine, empty["S15"], 417, 256)
    machine, empty = motion_scene(no_margin)
    assert in_motion_region(machine, empty["S15"], 417, 256)


def test_motion_uses_the_current_homography():
    machine, empty = motion_scene()
    assert not in_motion_region(machine, empty["S15"], 475, 256)
    calibration = machine._calibrations["S15"]
    shift = np.array([[1, 0, 36], [0, 1, 0], [0, 0, 1]])
    machine._calibrations["S15"] = replace(calibration, homography=shift @ calibration.homography)
    assert in_motion_region(machine, empty["S15"], 475, 256)


def test_motion_uses_compensated_radial_projection():
    machine, empty = motion_scene()
    calibration = machine._calibrations["S15"]
    projection = RadialProjection(calibration.homography, (256, 256), 256, 0.12)
    calibration = replace(calibration, projection=projection)
    shift = np.array([[1, 0, 36], [0, 1, 0], [0, 0, 1]])
    machine._calibrations["S15"] = calibration
    assert not in_motion_region(machine, empty["S15"], 481, 256)
    machine._calibrations["S15"] = SessionCalibration(calibration, shift @ calibration.homography, shift, 36)
    assert in_motion_region(machine, empty["S15"], 481, 256)


def test_motion_uses_legacy_homography_and_falls_back_without_calibration():
    calibrated, empty = motion_scene()
    machine = DetectionMachine({**calibrated._calibrations, "S16": None})
    shaded = smooth_wall_change(empty)["S15"]
    background = dict.fromkeys(CAMERAS, shaded)
    board = change(empty, (275, 235), (32, 24), CAMERAS)
    assert machine._moving_cameras(empty, background) == {"S16"}
    assert machine._moving_cameras(empty, board) == set(CAMERAS)


@pytest.mark.parametrize("accepted", [True, False],
                         ids=["hintergrund", "board"])
def test_recapture_quiet_interval_with_alternating_frames(accepted):
    machine, empty = motion_scene()
    changed = smooth_wall_change(empty) if accepted else change(empty, (275, 235), (28, 28))

    def metadata(at):
        return {cid: {"source_t": at, "generation": 1, "identity_valid": True} for cid in CAMERAS}

    check = ReferenceRecapture(machine, metadata(0), 0)
    results = [check.feed(empty if i % 2 else changed, metadata(i / 4), i / 4) for i in range(1, 6)]
    assert results == [False, False, False, False, accepted]


@pytest.fixture(scope="module")
def steep_camera_scene():
    # Originalgeometrie aus Review 1, Gegenprobe mit 3930803.
    angle = math.radians(62)
    s, c = math.sin(angle), math.cos(angle)
    f, d, u, v = 1100, 650, 640, 360
    h = np.array([[f*c-u*s, 0, u*d], [-v*s, -f, v*d], [-s, 0, d]], float) / d
    lens = RadialProjection(h, (u, v), 640, 0.08)
    calibrations = {cid: CameraCalibration(cid, h, (1280, 720), "", None, "synthetic", lens) for cid in CAMERAS}
    base = np.full((720, 1280, 3), 100, np.uint8)

    def object_at(x, z, half_width, half_height):
        px = x + np.array([-half_width, half_width, half_width, -half_width])
        py = np.array([-half_height, -half_height, half_height, half_height])
        depth = d - s * px - c * z
        points = np.column_stack((u + f * (c * px - s * z) / depth, v - f * py / depth))
        image = base.copy()
        cv2.fillConvexPoly(image, np.rint(lens.distort(points)).astype(np.int32), (124, 124, 124))
        return image

    return calibrations, dict.fromkeys(CAMERAS, base), {
        "flight": object_at(-220, 135, 20, 20), "surround": object_at(305, 0, 8, 10),
    }


@pytest.mark.parametrize("name,full_count", [("flight", 41), ("surround", 148)])
def test_structured_motion_preserves_baseline_empty_timing(steep_camera_scene, name, full_count):
    calibrations, empty, objects = steep_camera_scene
    changed = {**empty, "S15": objects[name]}
    machine = DetectionMachine(calibrations)
    machine.set_empty_reference(empty)
    before, after = (machine._reduce(frames["S15"]) for frames in (empty, changed))
    diff = machine._difference(before, after) > machine._config.motion_threshold
    region, _ = machine._motion_region("S15", empty["S15"].shape[:2], diff.shape)
    assert np.count_nonzero(diff) == full_count
    assert not np.any(diff & region)
    assert machine._moving_cameras(empty, changed) == {"S15"}

    def metadata(at):
        return {cid: {"source_t": at, "generation": 1, "identity_valid": True} for cid in CAMERAS}

    probe = ReferenceRecapture(machine, metadata(0), 0)
    leer, ready = [], []
    for index in range(1, 16):
        at = index / 5
        frames = changed if index in (4, 5, 6) else empty
        for event in machine.feed_timed(frames, at, dict.fromkeys(CAMERAS, at)):
            if isinstance(event, BoardChanged) and event.board is BoardObservation.LEER:
                leer.append(event.at)
        if probe.feed(frames, metadata(at), at):
            ready.append(at)
    assert leer == [2.6]
    assert ready[0] == 2.4


def test_incompatible_radial_image_size_uses_full_motion_measure(steep_camera_scene):
    calibrations, empty, objects = steep_camera_scene
    cam = calibrations["S15"]
    small = replace(cam, projection=RadialProjection(cam.homography, (320, 180), 320, 0), image_size=(640, 360))
    machine = DetectionMachine({"S15": small})
    machine.set_empty_reference(empty)
    assert machine.feed({"S15": empty["S15"]}, 0.2) == []
    machine.feed({"S15": objects["flight"]}, 0.4)
    assert machine.state == "BEWEGUNG"


def test_first_feed_uses_prepared_radial_regions(steep_camera_scene, monkeypatch):
    calibrations, empty, _ = steep_camera_scene
    machine = DetectionMachine(calibrations)
    machine.set_empty_reference(empty)

    def unexpected_build(*_):
        pytest.fail("Radiale Bewegungsmaske wird beim ersten feed aufgebaut")

    monkeypatch.setattr(CameraCalibration, "undistort", unexpected_build)
    assert machine.feed(empty, 0.2) == []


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
