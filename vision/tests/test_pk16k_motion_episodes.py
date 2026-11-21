"""PK-16k R3/R6-Reproduktionen: verdeckte Sichten, bewegungsinvariant; keine Kamera."""
from pathlib import Path

import cv2
import numpy as np
import pytest

import test_pk16k_camera_outage as outage
from localdarts_vision.detection import BoardObservation, DartDetected
from test_pk16k_camera_outage import Harness, IDS, no_hardware


def following_frames(original, scene, index):
    frames = original("empty" if scene == "empty" else "dart", index)
    if scene == "first":
        frames["S20"] = original("empty", index)["S20"]
    if scene in ("second", "common", "tail", "complete"):
        far, empty = original("far_dart", index), original("empty", index)
        for cid in (IDS if scene == "complete" else ("S15", "S20")):
            if cid == "S20":
                frames[cid] = empty[cid].copy()
            mask = np.any(cv2.absdiff(far[cid], empty[cid]) > 25, axis=2)
            frames[cid][mask] = far[cid][mask]
    if scene == "common":
        for cid in IDS:
            cv2.rectangle(frames[cid], (100, 20), (160, 40), (150, 150, 150), -1)
    if scene == "tail":
        x = 15 if index % 2 else 100
        cv2.rectangle(frames["S20"], (x, 20), (x + 60, 40), (150, 150, 150), -1)
    return frames


def following_worker(monkeypatch, timed, first_ticks, tail):
    original = outage.images
    monkeypatch.setattr(outage, "images", lambda scene, index: following_frames(original, scene, index))
    worker = Harness()
    if not timed:
        machine = worker.worker._machine
        monkeypatch.setattr(machine, "feed_timed", lambda frames, at, times: machine.feed(frames, at))
    worker.hold("first", first_ticks)
    assert len(worker.messages("dart")) == 1
    if tail:
        worker.step("common")
        worker.hold("tail", 5)
    worker.hold("second", 58)  # auch vier weitere Sekunden dürfen keine Sperre hinterlassen
    return worker


def assert_two_clean_hits(worker):
    machine = worker.worker._machine
    assert len(worker.messages("dart")) == 2, (machine.state, machine._board_evidence)
    assert machine.state == "RUHE"
    assert not worker.worker._untrusted
    assert all(row["status"] == "FRISCH" for row in worker.source.status().values())


@pytest.mark.parametrize("first_ticks", (18, 30, 50))
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_review6_occluded_old_view_does_not_block_two_new_views(monkeypatch, timed, first_ticks):
    assert_two_clean_hits(following_worker(monkeypatch, timed, first_ticks, tail=False))


@pytest.mark.parametrize("first_ticks", (18, 30, 50))
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_review6_later_single_motion_keeps_common_evidence(monkeypatch, timed, first_ticks):
    assert_two_clean_hits(following_worker(monkeypatch, timed, first_ticks, tail=True))


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_review7_motion_before_booking_cannot_release_a_later_old_view(monkeypatch, timed):
    worker = following_worker(monkeypatch, timed, 18, tail=True)
    assert_two_clean_hits(worker)
    worker.hold("complete")  # S16 liefert nun erst die verspätete Sicht des zweiten Darts.
    assert len(worker.messages("dart")) == 2
    assert worker.worker._machine.board is BoardObservation.UNBEKANNT


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("action", ("reset", "loss", "removal"))
def test_i3_reset_loss_and_removal_are_invariant_to_intermediate_motion(monkeypatch, timed, action):
    original = outage.images
    monkeypatch.setattr(outage, "images", lambda scene, index: following_frames(original, scene, index))
    results = []
    for intermediate in (False, True):
        worker = Harness()
        machine = worker.worker._machine
        if not timed:
            monkeypatch.setattr(machine, "feed_timed", lambda frames, at, times, m=machine: m.feed(frames, at))
        worker.hold("first")
        if intermediate:
            worker.step("common")
        if action == "reset":
            # Gleiche Reset-Basis in beiden Varianten; sonst bestätigt Reset
            # verschiedene Boardbilder und I3 wäre nicht anwendbar.
            worker.step("second")
            machine.reset_visit()
        elif action == "loss":
            worker.step("second", drop=IDS)
        else:
            worker.hold("empty")
            assert machine.confirmed_empty
        worker.hold("second")
        results.append(([(r["segment"], r["quality"]) for r in worker.messages("dart")],
                        machine.state, machine.board, machine._board_evidence))
    assert results[0] == results[1]


def test_review6_source_motion_is_after_booked_images_not_after_dispatch():
    worker = Harness()
    machine = worker.worker._machine
    events = []
    for at, scene, index in ((102.1, "first", 30), (102.6, "first", 31),
                             (102.7, "second", 32), (103.2, "second", 33)):
        times = {cid: at - (.2 if cid == "S20" else 0.) for cid in IDS}
        events.extend(machine.feed_timed(following_frames(outage.images, scene, index), at, times))
    darts = [event for event in events if isinstance(event, DartDetected)]
    assert len(darts) == 2
    assert darts[0].at == 102.6 and machine.state == "RUHE"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("lag_ticks", (10, 18, 30))
def test_review6_perspective_additional_review2_delays(timed, lag_ticks):
    # Derselbe unveränderte Review-2-Aufbau; zusätzliche 1/1,8/3-s-Fristen.
    outage.test_review2_perspective_delayed_wobble_is_not_a_new_dart(timed, lag_ticks)


@pytest.mark.parametrize("first_ticks", (18, 30, 50))
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("tail", (False, True), ids=("occluded", "later-single-motion"))
def test_review6_following_worker_lines_store_both_darts(monkeypatch, tmp_path, first_ticks, timed, tail):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "app/src"))
    monkeypatch.syspath_prepend(str(root / "app/tests"))
    from test_live_bridge import Env
    from localdarts.game import parse_segment
    from localdarts.storage import GameSession
    worker = following_worker(monkeypatch, timed, first_ticks, tail)
    assert_two_clean_hits(worker)
    env = Env(tmp_path)
    try:
        env.start()
        env.line({"type": "hello", "protocol": 1, "worker": "pk16k-review6"})
        for row in worker.messages():
            env.line(row)
        expected = 501 - sum(parse_segment(row["segment"]).points for row in worker.messages("dart"))
        restored = GameSession.resume(env.store, env.mid, 200.).state()
        assert (env.view().scores["Anna"], len(env.view().darts),
                restored.scores["Anna"], len(restored.darts)) == (expected, 2, expected, 2)
    finally:
        env.close()
