"""E-47 / Design §6: beobachtbare Invarianten, beide öffentlichen Feed-Pfade.

I4 (auch H01A-02), I6-Matrix und I7-Archiv werden zusätzlich in den bestehenden
Motion-/Outage-Dateien geprüft. I10/P2 ist nicht beschlossen; hier gilt P1.
"""
import math

import cv2
import numpy as np
import pytest

import test_pk16k_camera_outage as outage
from localdarts_vision.detection import DartDetected, DetectionMachine
from test_pk16k_camera_outage import Harness, IDS, no_hardware


def use_feed(worker, timed, monkeypatch):
    machine = worker.worker._machine
    if not timed:
        monkeypatch.setattr(machine, "feed_timed", lambda frames, at, times: machine.feed(frames, at))
    return machine


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("skew", (0, 2, 4))
@pytest.mark.parametrize("lag", (2, 4, 7, 10, 18, 30, 50))
@pytest.mark.parametrize("pattern", ("disjoint", "overlap", "subthreshold", "perspective"))
def test_i1_one_physical_dart_is_never_booked_twice(monkeypatch, timed, skew, lag, pattern):
    original = outage.images
    if pattern == "perspective":
        def frames(scene, index):
            result = original("empty", index)
            if scene != "empty":
                for k, cid in enumerate(IDS):
                    angle = math.radians((40 if scene == "old" else 50) + k * 60)
                    end = (128 + round(90 * math.cos(angle)), 100 + round(90 * math.sin(angle)))
                    cv2.line(result[cid], (128, 100), end, (210, 210, 210), 6)
            return result
        monkeypatch.setattr(outage, "images", frames)
    worker = Harness({"S20": skew} if skew else None)
    machine = use_feed(worker, timed, monkeypatch)
    if pattern == "perspective":
        worker.hold("old", 18)
        worker.hold("new", lag, scenes={"S20": "old"})
        worker.hold("new", 18)
    else:
        worker.hold("dart", lag, lag=("S20",))
        if pattern != "disjoint":
            endpoint = (46, 117) if pattern == "overlap" else (47, 119)
            monkeypatch.setattr(outage, "images", lambda scene, index:
                                outage.review_overlap_frames(original, scene, index, endpoint))
        worker.hold("dart", 18)
    assert len(worker.messages("dart")) == 1, (pattern, lag, skew, machine.state)


def group_frames(original, leading, offset, scene, index):
    """Altdart optional in allen Sichten, Folgedart nur in S20."""
    result = outage.dense_frames(original, leading, offset, "first" if scene == "first" else "empty", index)
    if scene in ("second", "rectangle", "hand", "wobble"):
        result = outage.dense_frames(original, leading, offset, "first", index)
        tip = (128 + offset[0], 97 - offset[1])
        cv2.line(result["S20"], tip, (tip[0] - 60, tip[1] + 80), (210, 210, 210), 6)
    if scene in ("rectangle", "hand", "wobble"):
        for cid in IDS:
            if scene == "hand":
                cv2.rectangle(result[cid], (25, 30), (230, 230), (150, 180, 210), -1)
            elif scene == "rectangle":
                cv2.rectangle(result[cid], (100, 20), (160, 40), (150, 150, 150), -1)
            else:
                cv2.line(result[cid], (128, 97), (210, 160), (210, 210, 210), 6)
    return result


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("motion", ("rectangle", "hand", "wobble"))
@pytest.mark.parametrize("independent", (False, True), ids=("complement", "booked-view"))
def test_i2_i3_decision_depends_on_end_images_not_intermediate_motion(monkeypatch, timed, motion, independent):
    original = outage.images
    leading = IDS if independent else ("S15", "S16")
    monkeypatch.setattr(outage, "images", lambda scene, index:
                        group_frames(original, leading, (8, 0), scene, index))
    results = []
    for intermediate in (False, True):
        worker = Harness()
        machine = use_feed(worker, timed, monkeypatch)
        worker.hold("first")
        assert len(worker.messages("dart")) == 1
        if intermediate:
            worker.step(motion)
        worker.hold("second")
        results.append(([(r["segment"], r["quality"]) for r in worker.messages("dart")],
                        machine.state, machine.board, machine._board_evidence))
    assert results[0] == results[1]
    assert len(results[0][0]) == (2 if independent else 1)
    assert results[0][1] == ("RUHE" if independent else "GESPERRT")


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("offset", outage.DENSE_GRID)
@pytest.mark.parametrize("skew", (0, 2))
def test_i9_immediate_single_view_in_a_booked_unchanged_camera_is_booked(monkeypatch, timed, offset, skew):
    original = outage.images
    monkeypatch.setattr(outage, "images", lambda scene, index:
                        group_frames(original, IDS, offset, scene, index))
    worker = Harness({"S20": skew} if skew else None)
    machine = use_feed(worker, timed, monkeypatch)
    worker.hold("first")
    worker.hold("second")
    assert len(worker.messages("dart")) == 2, (offset, machine.state, machine._board_evidence)
    assert worker.messages("dart")[-1]["quality"] == "UNSICHER"
    assert machine.state == "RUHE"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_i9_distant_single_view_on_an_old_axis_line_is_booked(monkeypatch, timed):
    original = outage.images
    # Die neue Achsgerade geht durch die alte Spitze, die neue Spitze liegt
    # 100 mm entfernt. Eine bereits gebuchte unveränderte Sicht ist unabhängig.
    monkeypatch.setattr(outage, "images", lambda scene, index:
                        group_frames(original, IDS, (60, 80), scene, index))
    worker = Harness()
    machine = use_feed(worker, timed, monkeypatch)
    worker.hold("first")
    worker.hold("second")
    assert len(worker.messages("dart")) == 2 and machine.state == "RUHE"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_i2_later_single_camera_wobble_is_not_an_independent_dart(timed):
    from machine_helpers import Dart, Scene, make_calibrations, render_all, EMPTY
    machine = DetectionMachine(make_calibrations())
    empty = render_all(EMPTY, outage.SEED, 0)
    first = render_all(Scene((Dart(0., 130., tilt_deg=40.),)), outage.SEED, 1)
    changed = dict(first)
    changed["S16"] = render_all(Scene((Dart(0., 130., tilt_deg=50.),)), outage.SEED, 2)["S16"]
    machine.set_empty_reference(empty)
    events = []
    for index, frames in enumerate([first] * 18 + [changed] * 18):
        at = 1. + index * .1
        events.extend(machine.feed_timed(frames, at, {cid: at - k * .01 for k, cid in enumerate(IDS)})
                      if timed else machine.feed(frames, at))
    assert len([e for e in events if isinstance(e, DartDetected)]) == 1
    assert machine.state == "GESPERRT" and machine._board_evidence == "kamera_zuordnung_unklar"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("camera", IDS)
@pytest.mark.parametrize("skew", (0, 2, 4))
def test_i5_all_evaluations_respect_the_camera_time_barrier(monkeypatch, timed, camera, skew):
    worker = Harness({camera: skew} if skew else None)
    machine = use_feed(worker, timed, monkeypatch)
    evaluate, seen = machine._evaluate, []
    def checked(at, events):
        times = ({c: m["source_t"] for c, m in worker.source.frame_metadata().items()} if timed
                 else dict.fromkeys(IDS, at))
        assert min(times.values()) + 1e-9 >= machine._last_motion + machine._config.settle_s
        seen.append(at)
        evaluate(at, events)
    monkeypatch.setattr(machine, "_evaluate", checked)
    worker.hold("dart")
    assert len(seen) == 1 and len(worker.messages("dart")) == 1


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_i4_i6_i7_noise_loss_recovery_and_removal(monkeypatch, timed):
    worker = Harness()
    machine = use_feed(worker, timed, monkeypatch)
    worker.hold("dart")
    worker.step("dart", drop=("S16",))
    worker.hold("dart")
    assert machine.state == "GESPERRT" and not machine.confirmed_empty
    assert len(worker.messages("dart")) == 1
    worker.hold("empty")
    assert machine.confirmed_empty and len(worker.messages("dart")) == 1
    worker.hold("dart")
    assert len(worker.messages("dart")) == 2 and machine.state == "RUHE"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("skew", range(5))
@pytest.mark.parametrize("start", (1., 10., 100., 1000.))
def test_i8_no_wait_beyond_e41(monkeypatch, timed, skew, start):
    delays = []
    for reference in (True, False):
        worker = Harness({"S20": skew} if skew else None, start_at=start)
        use_feed(worker, timed and not reference, monkeypatch)
        began = worker.now
        for _ in range(20):
            worker.step("dart")
            if worker.messages("dart"):
                delays.append(round(worker.now - began - .1, 6))
                break
    assert len(delays) == 2
    extra = round(delays[1] - delays[0], 6)
    assert -.1 <= extra <= .4
    if skew <= 3:
        assert extra <= 0.


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("recover", ("empty", "reset"))
def test_i10_p1_is_explicitly_sticky_until_empty_or_reset(monkeypatch, timed, recover):
    # I10/P2 ist N/A. Dieser aktive Gegenvertrag verhindert versehentliches P2.
    original = outage.images
    monkeypatch.setattr(outage, "images", lambda scene, index:
                        outage.dense_frames(original, ("S20",), (4, 0), scene, index))
    worker = Harness()
    machine = use_feed(worker, timed, monkeypatch)
    worker.hold("first")
    worker.hold("second")
    assert machine.state == "GESPERRT" and len(worker.messages("dart")) == 1
    worker.hold("second", 50)
    assert machine.state == "GESPERRT" and machine._board_evidence == "kamera_zuordnung_unklar"
    if recover == "reset":
        machine.reset_visit()
        worker.hold("second")
        assert machine.state == "RUHE"
    else:
        worker.hold("empty")
        assert machine.confirmed_empty
    assert len(worker.messages("dart")) == 1
