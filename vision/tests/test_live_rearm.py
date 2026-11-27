"""P1.1 mit synthetischen Bildsätzen und injizierter Bildquelle."""
from __future__ import annotations

import io
import json
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from localdarts_vision import live
from localdarts_vision.detection import DartDetected, DartQuality, FusedDart
from localdarts_vision.live_capture import CaptureError
from machine_helpers import make_calibrations, render_all
from test_live_worker import (  # noqa: F401 - fixtures
    CAMERAS, CAM_OK, DT, EMPTY, S20, SEED, Scene, SpyMachine, _strict, _synchronous_worker,
    calibration_dir, isolated, make_worker, stub_compensate, wait_until,
)
from test_p12a_confirmed_reference import HINT, confirm, start


CAMERA = "S16"
RESET_FIELDS = (
    "_machine", "_compensation", "_capture_pair", "_board_had_darts", "_ambiguity_episode",
    "_base_at", "_base_metadata", "_reference_at", "_reference_metadata", "_reference_version",
    "_active_reference", "_leer_binding", "_untrusted", "_next_arm", "_last_error", "_status_key",
    "_standby", "_reference_confirmed", "_confirm_hint_binding", "_recapture", "_status_sent",
)


def send(worker, kind, binding, **extra):
    worker._handle_line(json.dumps({"type": kind, "binding": binding, **extra}))


def fresh(monkeypatch, source_factory=None):
    monkeypatch.setattr(live, "compensate", stub_compensate)
    worker = live._Worker(SimpleNamespace(fps=10, devices=[0, 1, 2]), io.StringIO(), io.StringIO(),
                          io.StringIO(), source_factory, lambda: 0.0, lambda _s: None)
    worker._calibrations = make_calibrations()
    worker._references = render_all(EMPTY, SEED, 0)
    return worker


def output(worker):
    return [_strict(line) for line in worker._stdout.getvalue().splitlines()]


def test_w1_rearm_is_equivalent_to_fresh_worker_when_unconfirmed(monkeypatch):
    previous = fresh(monkeypatch)
    send(previous, "reset_visit", 1, visit_id="A")
    frames = render_all(EMPTY, SEED, 1)
    previous._step(frames, 0.0, previous._rebinds)
    occupied = render_all(Scene((S20,)), SEED, 2)
    for index in range(1, 19):
        previous._step(occupied, index * DT, previous._rebinds)
    assert previous._machine._known, "Spiel A hinterlässt einen erkannten Dart"
    previous._step(None, 19 * DT, previous._rebinds)
    assert previous._untrusted
    previous._ambiguity_episode = True
    previous._recapture = {"request_id": "A", "binding": 1, "check": SimpleNamespace(measurements={})}
    old_machine = previous._machine
    previous._started -= live.WAIT_STATUS_S + 1  # Spiel A ist älter als die Anlauffrist.

    send(previous, "rearm", 2, context={"match_id": "B"})
    abort = [m for m in output(previous) if m["type"] == "reference_recapture"]
    assert [(m["request_id"], m["binding"], m["state"]) for m in abort] == [("A", 1, "failed")]
    previous._stdout.seek(0)
    previous._stdout.truncate()

    clean = fresh(monkeypatch)
    for worker in (previous, clean):
        send(worker, "reset_visit", 3, visit_id="B")
        worker._step(None, 10.0 - DT, worker._rebinds)
        worker._step(frames, 10.0, worker._rebinds)
    assert previous._machine is not old_machine
    for worker in (previous, clean):
        assert worker._machine.state == "RUHE"
        assert worker._machine.board is None and not worker._machine._known
        for cid in CAMERAS:
            np.testing.assert_array_equal(worker._machine._empty[cid], frames[cid])
        for index in range(1, 22):
            worker._step(frames, 10.0 + index * DT, worker._rebinds)

    def comparable(worker):
        return [{k: v for k, v in m.items() if k not in ("seq", "binding")} for m in output(worker)]

    assert comparable(previous) == comparable(clean)
    assert [m["evidence"] for m in output(previous) if m["type"] == "board"] == [HINT]


def test_w2_same_source_and_no_pre_rearm_frames_for_arm(monkeypatch):
    before, in_flight, after = [render_all(EMPTY, SEED, number) for number in (1, 2, 3)]
    source_calls = []
    reads = iter([before, in_flight, after, None])

    class Source:
        def start(self):
            source_calls.append("start")

        def frames(self):
            frames = next(reads)
            if frames is in_flight:
                send(worker, "rearm", 2)
            if frames is None:
                worker._stop.set()
            return frames

        def status(self):
            return CAM_OK

    source = Source()

    def factory(devices):
        source_calls.append(tuple(devices))
        return source

    worker = fresh(monkeypatch, factory)
    monkeypatch.setattr(worker, "_load_calibration", lambda: None)
    send(worker, "reset_visit", 1, visit_id="A")
    worker._run()
    assert source_calls == [(0, 1, 2), "start"]
    assert worker._source is source
    for cid in CAMERAS:
        np.testing.assert_array_equal(worker._machine._empty[cid], after[cid])


def test_w3_standby_keeps_reading_and_reports_camera_loss_without_detection(monkeypatch):
    worker = fresh(monkeypatch)
    frames = render_all(EMPTY, SEED, 0)
    send(worker, "reset_visit", 1, visit_id="A")
    worker._step(frames, 0.0, worker._rebinds)

    def forbidden(*_args):
        pytest.fail("Standby hat den Automaten aufgerufen")

    monkeypatch.setattr(worker, "_arm", forbidden)
    monkeypatch.setattr(worker._machine, "feed", forbidden)
    camera_status = dict(CAM_OK)
    worker._source = SimpleNamespace(status=lambda: camera_status)
    past = len(output(worker))
    send(worker, "standby", 2)
    worker._step(frames, DT, worker._rebinds)
    camera_status[CAMERA] = {"status": "AUSGEFALLEN", "fps": 0.0}
    worker._step(None, 2 * DT, worker._rebinds)
    messages = output(worker)[past:]
    assert messages and {m["type"] for m in messages} == {"status"}
    assert all(m["ready"] is False and m["reason"] == "kein Spiel" for m in messages)
    assert messages[0]["cameras"][CAMERA]["status"] == "OK"
    assert messages[-1]["cameras"][CAMERA]["status"] == "AUSGEFALLEN"


@pytest.mark.parametrize("kind", ["rearm", "standby"])
def test_w4_nonincreasing_binding_is_ignored(kind):
    worker = _synchronous_worker()
    old_machine = worker._machine
    send(worker, kind, 1)
    send(worker, kind, 0)
    assert worker._machine is old_machine and worker._binding == 1
    assert worker._stderr.getvalue().count("nicht steigende Marke") == 2


@pytest.mark.parametrize("binding", [1, 2], ids=["veraltet", "steigend"])
def test_w4_only_new_rearm_during_feed_discards_pending_dart(monkeypatch, binding):
    worker = _synchronous_worker()
    frames = render_all(EMPTY, SEED, 0)
    entered, release = threading.Event(), threading.Event()
    hit = FusedDart(quality=DartQuality.SICHER, segment="S20", x_mm=0.0, y_mm=-100.0,
                    used_cameras=tuple(CAMERAS), spread_mm=0.0, wire_distance_mm=5.0,
                    observations=(), reason="test")

    def feed(_frames, at):
        entered.set()
        assert release.wait(5)
        return [DartDetected(at, hit)]

    def step():
        with worker._lock:
            worker._step(frames, DT, worker._rebinds)

    monkeypatch.setattr(worker._machine, "feed", feed)
    worker._async_input = True
    vision = threading.Thread(target=step)
    control = threading.Thread(target=worker._control_input)
    vision.start()
    control.start()
    try:
        assert entered.wait(5)
        send(worker, "rearm", binding)
        release.set()
        vision.join(5)
        darts = [m for m in output(worker) if m["type"] == "dart"]
        if binding == 2:
            assert not darts
            wait_until(lambda: worker._binding == 2, "rearm nach feed übernommen", timeout=2)
            assert worker._machine is None
        else:
            assert [m["binding"] for m in darts] == [1]
    finally:
        release.set()
        worker._stop.set()
        vision.join(5)
        control.join(5)


def test_w5_reset_field_list_and_process_state(monkeypatch):
    baseline = fresh(monkeypatch)
    worker = fresh(monkeypatch)
    send(worker, "standby", 11)
    for attr in RESET_FIELDS:
        if attr not in ("_standby", "_reference_confirmed", "_recapture"):
            setattr(worker, attr, object())
    worker._seq, worker._ambiguity_captures, worker._recapture_seen = 19, 4, {"seen"}
    source, calibration, references = object(), worker._calibrations, worker._references
    worker._source = source
    journal = []
    worker._capture = capture = SimpleNamespace(journal=lambda *entry: journal.append(entry))
    context = {"match_id": "B"}

    send(worker, "rearm", 12, context=context)
    assert worker._binding == 12 and worker._rebinds == 2 and worker._context == context
    assert {attr: getattr(worker, attr) for attr in RESET_FIELDS} == {
        attr: getattr(baseline, attr) for attr in RESET_FIELDS}
    assert (worker._seq, worker._ambiguity_captures, worker._recapture_seen) == (19, 4, {"seen"})
    assert worker._source is source and worker._calibrations is calibration
    assert worker._references is references and worker._capture is capture
    assert journal == [("input", {"type": "rearm", "binding": 12, "context": context})]


def test_rearm_reports_archive_failure_while_aborting_old_reference_under_new_mark():
    worker = _synchronous_worker(confirmed=False)
    worker._recapture = {"request_id": "A", "binding": 1, "check": SimpleNamespace(measurements={})}

    def fail(_direction, _message):
        raise CaptureError("Testarchiv ausgefallen")

    worker._capture = SimpleNamespace(journal=fail)
    send(worker, "rearm", 2)

    assert worker._machine is None and worker._recapture is None and worker._capture_broken
    failed = next(m for m in output(worker) if m["type"] == "reference_recapture")
    assert failed["binding"] == 1 and failed["state"] == "failed"
    status = output(worker)[-1]
    assert status["type"] == "status" and status["binding"] == 2 and status["ready"] is False
    assert "Testarchiv ausgefallen" in status["reason"]


def test_server_managed_worker_waits_for_initial_binding_before_arm(monkeypatch):
    monkeypatch.setenv("LOCALDARTS_LIVE_MANAGED", "1")
    worker = fresh(monkeypatch)
    frames = render_all(EMPTY, SEED, 0)
    worker._step(frames, 0.0, worker._rebinds)
    assert worker._machine is None
    assert output(worker)[-1]["reason"] == "kein Spiel"
    send(worker, "reset_visit", 1, visit_id="A")
    worker._step(frames, DT, worker._rebinds)
    assert worker._machine is not None and output(worker)[-1]["ready"] is True


@pytest.mark.parametrize("change", ["none", "generation", "active_loss", "standby_loss", "missing_metadata"])
def test_confirmed_reference_survives_only_uninterrupted_camera_generations(make_worker, tmp_path, change):
    worker = start(make_worker, tmp_path)
    assert confirm(worker, "confirmed")["state"] == "succeeded"
    machine_a = SpyMachine.instances[-1]
    confirmed = {cid: image.copy() for cid, image in machine_a._empty.items()}
    if change == "none":
        version = machine_a.reference_version
        worker.show(Scene((S20,)), 0.8)
        worker.show(EMPTY, 1.6)
        worker.settle()
        assert machine_a.reference_version > version, "Spiel A hat das Vergleichsbild automatisch erneuert"
    if change in ("generation", "missing_metadata"):
        worker.source.frame_metadata = lambda: {
            cid: {"source_t": worker.source.at, "generation": 2 if cid == CAMERA else 1,
                  "identity_valid": True} for cid in CAMERAS
            if change != "missing_metadata" or cid != CAMERA}
    if change == "active_loss":
        worker.show(EMPTY, DT, none=True)
        worker.settle()
        worker.show(EMPTY, 2 * DT)
        worker.settle()

    worker.send(type="standby", binding=2)
    worker.show(EMPTY, 2 * DT)
    wait_until(lambda: worker.messages("status")[-1]["reason"] == "kein Spiel", "Standby", timeout=2)
    if change == "standby_loss":
        worker.show(EMPTY, DT, none=True)
        worker.settle()
        worker.show(EMPTY, DT)
        worker.settle()

    count, past = len(SpyMachine.instances), len(worker.messages())
    worker.send(type="rearm", binding=3, context={"match_id": "B"})
    worker.send(type="reset_visit", binding=4, visit_id="B")
    worker.show(Scene((S20,)), 0.8)
    worker.settle()
    assert len(SpyMachine.instances) == count + 1
    machine = SpyMachine.instances[-1]
    if change == "none":
        for cid in CAMERAS:
            np.testing.assert_array_equal(machine._empty[cid], confirmed[cid])
        assert not any(m.get("board") == "LEER" or m.get("evidence") == HINT for m in worker.messages()[past:])
        worker.show(EMPTY, 2.0)
        worker.settle()
        assert any(m.get("board") == "LEER" and m["binding"] == 4 for m in worker.messages()[past:])
    else:
        gameplay = [m for m in worker.messages()[past:] if m["type"] in ("board", "dart")]
        assert [(m["type"], m.get("board"), m.get("evidence"), m["binding"]) for m in gameplay] == [
            ("board", "UNBEKANNT", HINT, 4)]
