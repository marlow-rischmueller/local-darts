"""PK-16c §4.3/9: REPLAY der Originalcaptures R1, ausschließlich lesend.

Gespeicherte before/after-Standbilder werden mit 10 Hz wiederholt. Das prüft
Entnahme und Ruhefrist, nicht Einschlagdynamik oder Kamerafrische.
"""
import dataclasses
import json
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from localdarts_vision.calibration import load_calibration
from localdarts_vision.detection import BoardObservation as B, DetectionMachine, MachineConfig
from machine_helpers import Sim
from test_detection_empty import empties, hits

CAMS = ("S15", "S16", "S20")
pytestmark = pytest.mark.replay


@pytest.fixture(scope="module")
def r1():
    root = os.environ.get("LOCALDARTS_LIVE501_DATA")
    if not root:
        pytest.skip("LOCALDARTS_LIVE501_DATA fehlt (Stamm mit captures/)")
    runs = sorted((Path(root) / "captures").glob("2026-11-07T172104*"))
    assert len(runs) == 1, f"R1 fehlt oder mehrdeutig unter {root}: {runs}"
    return runs[0]


def load(run, cap, which):
    frames = {}
    for cid in CAMS:
        path = run / cap / f"{which}-{cid}.png"
        frames[cid] = cv2.imread(str(path), cv2.IMREAD_COLOR)
        assert frames[cid] is not None, f"Pflichtcapture fehlt: {path}"
    return frames


@pytest.mark.parametrize("reference", ["binding-1-seq-2", "binding-2-seq-8"])
def test_03_09_r1_removal_and_next_dart(r1, reference):
    meta = json.loads((r1 / reference / "capture.json").read_text(encoding="utf-8"))
    calibrations = {
        cid: dataclasses.replace(
            load_calibration(r1 / "calibration" / cid / "board.json"),
            homography=np.asarray(meta["compensation"][cid]["homography"], dtype=float),
        ) for cid in CAMS
    }
    config = MachineConfig()
    machine = DetectionMachine(calibrations, config)
    sim = Sim(machine)
    ref = load(r1, reference, "before")
    machine.set_empty_reference(ref)
    sim.hold_frames(ref, 1.6)
    assert machine.confirmed_empty
    sim.hold_frames(load(r1, "binding-2-seq-8", "before"), 1.6)
    machine.reset_visit()
    sim.events.clear()
    for seq in (8, 9, 10):
        events = sim.hold_frames(load(r1, f"binding-2-seq-{seq}", "after"), 0.6)
        assert len(hits(events)) == 1, f"Vorbedingung: Dart {seq} fehlt: {events}"
    assert machine.board is B.BELEGT
    sim.events.clear()
    gone = sim.now
    sim.hold_frames(load(r1, "binding-7-seq-11", "after"), 2.0)
    assert not hits(sim.events), f"Phantomdart bei Entnahme: {hits(sim.events)}"
    assert len(empties(sim.events)) == 1, f"R1 bleibt nach Entnahme {machine.board}"
    assert gone + config.empty_confirm_s <= empties(sim.events)[0].at <= gone + 2.0
    assert machine.confirmed_empty
    sim.hold_frames(load(r1, "binding-8-seq-13", "before"), 1.6)
    assert machine.confirmed_empty
    machine.reset_visit()
    sim.events.clear()
    sim.hold_frames(load(r1, "binding-8-seq-13", "after"), 2.0)
    assert len(hits(sim.events)) == 1
    assert machine.board is B.BELEGT and not machine.confirmed_empty
