"""Review 4 / N5: I11–I14, echte Worker-Schritte, beide Feed-Pfade.

Das aktive N4-Grenzverhalten ist ausdrücklich keine Sicherheitsgarantie.
"""
from pathlib import Path

import cv2
import numpy as np
import pytest

import test_pk16k_camera_outage as outage
from test_pk16k_camera_outage import Harness, IDS, no_hardware
from test_pk16k_assignment_invariants import use_feed

END = {"S15": (48, 120), "S16": (128, 170), "S20": (208, 120)}
MID = {"S15": (88, 95), "S16": (128, 120), "S20": (168, 95)}
TIP, GREY = (128, 70), (210, 210, 210)


def draw(original, name, cameras, index):
    frames = original("empty", index)
    for cid, image in frames.items():
        affected = cid in cameras
        end = END[cid]
        if name == "solo_first" and cid != "S15":
            continue
        if name in ("far_half", "tip_half") and affected:
            a, b = (TIP, MID[cid]) if name == "far_half" else (MID[cid], end)
            cv2.line(image, a, b, GREY, 6)
        elif name == "wide" and affected:
            cv2.line(image, TIP, end, GREY, 11)
        elif name == "sink":
            cv2.line(image, TIP, (end[0], end[1] + 12), GREY, 6)
        else:
            cv2.line(image, TIP, end, GREY, 6)
            if name == "glint" and affected:
                cv2.line(image, TIP, end, (255, 255, 255), 2)
            if name in ("second", "second_axial", "second_solo", "solo_second"):
                if name == "second_solo" and not affected:
                    continue
                vector = np.subtract(end, TIP).astype(float)
                unit = vector / np.hypot(*vector)
                shift = np.round(unit * 10 if name == "second_axial" and affected
                                 else np.array([-unit[1], unit[0]]) *
                                 (6 if name == "second_axial" else 4)).astype(int)
                cv2.line(image, tuple(np.add(TIP, shift)), tuple(np.add(end, shift)), GREY, 6)
    return frames


def run_pair(monkeypatch, timed, ticks, first, second, cameras):
    original = outage.images
    def frames(scene, index):
        return (draw(original, first if scene == "A" else second, cameras, index)
                if scene in ("A", "B") else original(scene, index))
    monkeypatch.setattr(outage, "images", frames)
    worker = Harness()
    machine = use_feed(worker, timed, monkeypatch)
    worker.hold("A", ticks)
    assert len(worker.messages("dart")) == 1
    booked = set(machine._known[0].axes_px)
    worker.hold("B", 18)
    assert not worker.worker._untrusted
    assert all(s["status"] == "FRISCH" for s in worker.source.status().values())
    return worker, machine, booked


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("ticks", (7, 18, 30, 50), ids=("0.7s", "1.8s", "3s", "5s"))
@pytest.mark.parametrize("cameras", (("S15",), ("S15", "S20")))
@pytest.mark.parametrize("side", ("far_half", "tip_half"))
def test_i11_partial_view_completion_never_books_twice(monkeypatch, timed, ticks, cameras, side):
    worker, machine, booked = run_pair(monkeypatch, timed, ticks, side, "full", cameras)
    assert set(cameras) <= booked
    assert len(worker.messages("dart")) == 1
    assert machine.state == "GESPERRT" and machine._board_evidence == "kamera_zuordnung_unklar"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("ticks", (7, 18, 30, 50))
def test_i12_single_camera_growth_never_books_twice(monkeypatch, timed, ticks):
    worker, machine, _ = run_pair(monkeypatch, timed, ticks, "full", "wide", ("S15",))
    assert len(worker.messages("dart")) == 1
    assert machine.state == "GESPERRT" and machine._board_evidence == "kamera_zuordnung_unklar"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("ticks", (7, 18, 30, 50))
def test_n4_active_limit_two_camera_growth_currently_books_twice(monkeypatch, timed, ticks):
    # Dokumentierte Grenze: dieselbe Achsenevidenz wie ein naher verdeckter
    # Folgedart. Hardware-Prüfpunkt: Belichtungs-/Lichtdrift in >=2 Kameras.
    worker, machine, _ = run_pair(monkeypatch, timed, ticks, "full", "wide", ("S15", "S20"))
    assert len(worker.messages("dart")) == 2
    assert machine.state == "RUHE"
    assert worker.messages("dart")[-1]["quality"] == "UNSICHER"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("ticks", (7, 18, 30, 50))
def test_i12b_single_view_known_dart_does_not_explain_growth(monkeypatch, timed, ticks):
    worker, machine, booked = run_pair(monkeypatch, timed, ticks, "solo_first", "solo_second", ())
    assert booked == {"S15"}
    assert len(worker.messages("dart")) == 2 and machine.state == "RUHE"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("ticks", (7, 18, 30, 50))
@pytest.mark.parametrize("second,cameras", (("second", ()), ("second_axial", ("S15",)),
                                            ("second_axial", ("S15", "S20")),
                                            ("second_solo", ("S15",))))
def test_i13_independent_following_dart_and_intended_solo_ambiguity(monkeypatch, timed, ticks, second, cameras):
    worker, machine, _ = run_pair(monkeypatch, timed, ticks, "full", second, cameras)
    solo = second == "second_solo"
    assert len(worker.messages("dart")) == (1 if solo else 2)
    assert machine.state == ("GESPERRT" if solo else "RUHE")
    if solo:
        assert machine._board_evidence == "kamera_zuordnung_unklar"


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("ticks", (7, 18, 30, 50))
@pytest.mark.parametrize("second,cameras", (("glint", ("S15",)), ("glint", ("S15", "S20")),
                                            ("glint", IDS), ("sink", IDS)))
def test_i14_glint_and_joint_sink_never_book_twice(monkeypatch, timed, ticks, second, cameras):
    worker, _, _ = run_pair(monkeypatch, timed, ticks, "full", second, cameras)
    assert len(worker.messages("dart")) == 1


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("offset,lean", ((2., False), (3., False), (4., False), (4., True)))
@pytest.mark.parametrize("hidden", (None, "S16"), ids=("all-views", "occluded-S16"))
def test_i13_close_following_dart_keeps_an_independent_view(monkeypatch, timed, offset, lean, hidden):
    from machine_helpers import Dart, Scene, S20, Sim, make_calibrations, render_all
    from localdarts_vision.detection import DetectionMachine, DartDetected, DartQuality
    machine = DetectionMachine(make_calibrations())
    sim = Sim(machine)
    if timed:
        def timed_feed(frames):
            at = sim.now
            events = machine.feed_timed(frames, at, {cid: at - k * .01 for k, cid in enumerate(IDS)})
            sim.events.extend(events)
            sim.index += 1
            return events
        monkeypatch.setattr(sim, "_feed", timed_feed)
    sim.set_reference()
    sim.hold(Scene(), 1.1)
    sim.hold(Scene((S20,)), .7)
    assert len([e for e in sim.events if isinstance(e, DartDetected)]) == 1
    following = Dart(offset, 130., tilt_deg=35., azimuth_deg=120.) if lean else Dart(offset, 130.)
    for _ in range(8):
        frames = render_all(Scene((S20, following)), sim.seed, sim.index)
        if hidden:
            frames[hidden] = render_all(Scene((S20,)), sim.seed, sim.index)[hidden]
        sim._feed(frames)
    hits = [e for e in sim.events if isinstance(e, DartDetected)]
    assert len(hits) == 2 and machine.state == "RUHE"
    assert hits[-1].dart.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("ticks", (7, 18, 30, 50))
@pytest.mark.parametrize("cameras", (("S15",), ("S15", "S20")))
def test_i11_worker_bridge_sqlite_completion_preserves_481_one_dart(monkeypatch, tmp_path, timed, ticks, cameras):
    # Gleiche Prozessgrenzen wie die R2/R3-Repros; nur Treiber/Prozess gefälscht.
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "app/src"))
    monkeypatch.syspath_prepend(str(root / "app/tests"))
    from test_live_bridge import Env
    from localdarts.storage import GameSession
    worker, _, _ = run_pair(monkeypatch, timed, ticks, "far_half", "full", cameras)
    env = Env(tmp_path)
    try:
        env.start()
        env.line({"type": "hello", "protocol": 1, "worker": "partial-view-test"})
        for row in worker.messages():
            env.line(row)
        state = env.view()
        assert state.scores["Anna"] == 481 and len(state.darts) == 1
        restored = GameSession.resume(env.store, env.mid, 200.).state()
        assert restored.scores["Anna"] == 481 and len(restored.darts) == 1
        assert not restored.armed
    finally:
        env.close()
