"""G4: die beiden dichten Verdeckungsraster wieder 2/20, beide Pfade/Versätze."""
import cv2
import pytest

import test_pk16k_camera_outage as outage
from test_pk16k_camera_outage import no_hardware
from test_pk16k_assignment_invariants import use_feed
from pk16k_band_helpers import paths


def occluded(original, offset, scene, index):
    frames = original("empty", index)
    for k, cid in enumerate(outage.IDS):
        dx, dy = ((-80, 50), (0, 100), (80, 50))[k]
        if scene in ("first", "second", "throw", "tail") and cid in ("S15", "S16"):
            cv2.line(frames[cid], (128, 97), (128 + dx, 97 + dy), (210, 210, 210), 6)
        if scene in ("second", "throw", "tail") and cid in ("S15", "S20"):
            tip = (128 + offset[0], 97 - offset[1])
            cv2.line(frames[cid], tip, (tip[0] + dx, tip[1] + dy), (210, 210, 210), 6)
        if scene == "throw" and cid in ("S15", "S20"):
            cv2.rectangle(frames[cid], (100, 20), (160, 40), (150, 150, 150), -1)
        if scene == "tail" and cid == "S20":
            x = 15 if index % 2 else 100
            cv2.rectangle(frames[cid], (x, 20), (x + 60, 40), (150, 150, 150), -1)
    return frames


@paths
@pytest.mark.parametrize("delay", (0, 2))
@pytest.mark.parametrize("tail", (False, True), ids=("common", "later-single"))
def test_dense_occlusion_grid(monkeypatch, timed, delay, tail):
    original = outage.images
    blocked, booked = [], []
    for offset in outage.DENSE_GRID:
        with monkeypatch.context() as patch:
            patch.setattr(outage, "images", lambda scene, index:
                          occluded(original, offset, scene, index))
            worker = outage.Harness({"S20": delay} if delay else None)
            machine = use_feed(worker, timed, patch)
            worker.hold("first", 18)
            assert len(worker.messages("dart")) == 1
            worker.step("throw")
            if tail:
                worker.hold("tail", 5)
            worker.hold("second", 18)
            darts = worker.messages("dart")
            assert len(darts) <= 2
            assert all(d["quality"] != "SICHER" for d in darts[1:])
            if machine._board_evidence == "kamera_zuordnung_unklar":
                assert len(darts) == 1
                blocked.append(offset)
            else:
                assert len(darts) == 2 and machine.state == "RUHE"
                booked.append(offset)
    assert set(blocked) == {(-4, -3), (4, 3)}
    assert len(booked) == 18
