"""Archivlücken sind fehlende Bilder; nur protokollierte Referenzannahme setzt zurück."""
import json

import cv2
import numpy as np
import pytest

from localdarts_vision.calibration import CameraCalibration
from localdarts_vision.detection import BoardChanged, BoardObservation, DartDetected, DetectionMachine
from localdarts_vision.evaluation.truth import state_dir
from replay_timing import ReplayClock
from test_pk16k_camera_outage import IDS, images, no_hardware


def record(root, name, start, kind="after", *, reset=False, confirmed=False):
    data = dict(kind=kind, cameras={cid: {"frames": [{"t": start + i * .1 - k * .01}
                                                    for i in range(3)]} for k, cid in enumerate(IDS)})
    if reset:
        data.update(ausloeser="abweichung_bestaetigt", flags=["zustand_verschoben_bestaetigt"],
                    abweichung={"darts_on_board": [1]})
    if confirmed:
        data["confirmed"] = {"outcome": "bestaetigt", "field": "S20"}
    folder = state_dir(root, name)
    folder.mkdir(parents=True)
    (folder / "state.json").write_text(json.dumps(data), encoding="utf-8")


def setup(root):
    h = np.array([[1., 0., 128.], [0., -1., 200.], [0., 0., 1.]])
    cals = {cid: CameraCalibration(cid, h.copy(), (256, 256), "synthetic", 0., "synthetic") for cid in IDS}
    machine = DetectionMachine(cals)
    machine.set_empty_reference(images("empty", 0))
    record(root, "empty", 10., "empty")
    clock = ReplayClock(root, IDS)
    clock.reference("empty")
    return machine, clock


def deliver(machine, clock, name, scene, timed):
    clock.select(name)
    events = []
    for index in range(18):
        frames = images("dart" if scene == "two" else scene, index)
        if scene == "two":
            far, empty = images("far_dart", index), images("empty", index)
            for cid in IDS:
                mask = np.any(cv2.absdiff(far[cid], empty[cid]) > 25, axis=2)
                frames[cid][mask] = far[cid][mask]
        events.extend(clock.feed(machine, frames, timed=timed, cyclic=True))
    return [e for e in events if isinstance(e, DartDetected)], events


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_recorded_continuous_common_motion_reaches_rest_with_two_hits(tmp_path, timed):
    machine, clock = setup(tmp_path)
    record(tmp_path, "first", 10.3)
    first, _ = deliver(machine, clock, "first", "dart", timed)
    record(tmp_path, "second", 10.6)
    second, _ = deliver(machine, clock, "second", "two", timed)
    assert len(first) == len(second) == 1
    assert machine.state == "RUHE" and not any(r["loss"] for r in clock.audit)


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_recorded_gap_blocks_unobserved_throw_and_annotation_is_not_a_reset(tmp_path, timed):
    machine, clock = setup(tmp_path)
    record(tmp_path, "unobserved", 12., confirmed=True)
    hits, events = deliver(machine, clock, "unobserved", "dart", timed)
    assert not hits and machine.state == "GESPERRT"
    assert any(isinstance(e, BoardChanged) and e.board is BoardObservation.UNBEKANNT for e in events)
    assert clock.audit[-1]["loss"] and not clock.audit[-1]["recorded_reset"]
    record(tmp_path, "automatic-before", 12.3, "before")
    hits, _ = deliver(machine, clock, "automatic-before", "dart", timed)
    assert not hits and machine.state == "GESPERRT"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_only_recorded_reference_acceptance_recovers_without_phantom_hit(tmp_path, timed):
    machine, clock = setup(tmp_path)
    record(tmp_path, "first", 10.3)
    first, _ = deliver(machine, clock, "first", "dart", timed)
    record(tmp_path, "accepted-before", 12.6, "before", reset=True)
    phantom, _ = deliver(machine, clock, "accepted-before", "dart", timed)
    assert len(first) == 1 and not phantom and machine.state == "RUHE"
    assert clock.audit[-1]["loss"] and clock.audit[-1]["recorded_reset"]
    record(tmp_path, "second", 12.9)
    second, _ = deliver(machine, clock, "second", "two", timed)
    assert len(second) == 1 and machine.state == "RUHE"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_gap_limit_itself_is_not_a_recording_loss(tmp_path, timed):
    machine, clock = setup(tmp_path)
    record(tmp_path, "at-limit", 11.2)
    hits, _ = deliver(machine, clock, "at-limit", "dart", timed)
    assert len(hits) == 1 and machine.state == "RUHE"
    assert not clock.audit[-1]["loss"]
