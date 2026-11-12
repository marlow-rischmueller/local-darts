"""PK-16b SIMULIERT: fake source, real empty/motion logic; no camera access."""
import json

import numpy as np
import pytest

from localdarts_vision import live_capture
from test_live_worker import (
    CAMERAS, DT, EMPTY, S20, Scene, SpyMachine, calibration_dir, isolated,
    make_worker, wait_until,
)
from localdarts_vision.reference_recapture import ReferenceRecapture


def prepared(make_worker, tmp_path):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "captures")])
    worker.source.frame_metadata = lambda: {
        cid: {"source_t": worker.source.at, "generation": 1, "identity_valid": True}
        for cid in CAMERAS}
    worker.arm()
    worker.bind(1)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    return worker


def request(worker, **extra):
    worker.send(type="reference_recapture", request_id="r1", binding=1, confirmed=True, **extra)
    return wait_until(lambda: worker.messages("reference_recapture"), "recapture answer", timeout=3)[-1]


def result(worker):
    return wait_until(lambda: [m for m in worker.messages("reference_recapture")
                              if m["state"] in ("succeeded", "failed")], "recapture result", timeout=5)[-1]


def test_recapture_requires_new_multiframe_empty_evidence_and_archives_backup(make_worker, tmp_path, calibration_dir):
    worker = prepared(make_worker, tmp_path)
    machine = SpyMachine.instances[0]
    original = {p: p.read_bytes() for p in calibration_dir.rglob("board_reference.png")}
    old = {cid: image.copy() for cid, image in machine._empty.items()}
    before = len(worker.messages())
    assert request(worker)["state"] == "checking"
    worker.show(EMPTY, DT)
    worker.settle()
    assert not any(m["state"] == "succeeded" for m in worker.messages("reference_recapture"))
    worker.show(EMPTY, 1.6)
    worker.settle()
    done = result(worker)
    assert done["state"] == "succeeded"
    assert done["measurements"]["frames"] >= 3
    assert set(done["measurements"]["cameras"]) == set(CAMERAS)
    assert not [m for m in worker.messages()[before:] if m["type"] in ("board", "dart")]
    archive = done["capture_ref"]["path"]
    from pathlib import Path
    data = json.loads((Path(archive) / "capture.json").read_text())
    assert data["detection"]["kind"] == "reference_recapture"
    assert data["after_metadata"]
    for cid in CAMERAS:
        from localdarts_vision.recording.format import decode_png
        assert np.array_equal(decode_png((Path(archive) / f"before-{cid}.png").read_bytes()), old[cid])
    assert all(p.read_bytes() == raw for p, raw in original.items())
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert not [m for m in worker.messages()[before:] if m["type"] in ("board", "dart")]


def test_stuck_dart_never_becomes_reference_and_known_hits_survive(make_worker, tmp_path):
    worker = prepared(make_worker, tmp_path)
    worker.show(Scene((S20,)), 0.8)
    worker.settle()
    machine = SpyMachine.instances[0]
    old, known = machine._empty, list(machine._known)
    assert known
    request(worker)
    worker.show(Scene((S20,)), 1.6)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert machine._empty is old and machine._known == known


@pytest.mark.parametrize("problem", ["missing", "frozen", "stale", "generation", "no_metadata"])
def test_camera_freshness_is_required_for_every_camera(make_worker, tmp_path, problem):
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]._empty
    request(worker)
    if problem != "missing":
        frozen_at = worker.source.at
        worker.source.frame_metadata = lambda: {} if problem == "no_metadata" else {
            cid: {"source_t": (0.0 if problem == "stale" else frozen_at)
                  if cid == next(iter(CAMERAS)) else worker.source.at,
                  "generation": 2 if problem == "generation" and cid == next(iter(CAMERAS)) else 1,
                  "identity_valid": True}
            for cid in CAMERAS}
    worker.show(EMPTY, 1.6, none=problem == "missing")
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert not worker.messages("error"), "failure must be a recapture result, not a worker crash"
    assert SpyMachine.instances[0]._empty is old


def test_archive_error_preserves_reference(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]._empty
    request(worker)
    monkeypatch.setattr(live_capture, "encode_png", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert SpyMachine.instances[0]._empty is old


def test_rebinding_aborts_recapture_without_resetting_machine(make_worker, tmp_path):
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]._empty
    request(worker)
    worker.send(type="bind", binding=2)
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert SpyMachine.instances[0]._empty is old


def test_removed_board_recapture_keeps_hits_and_does_not_emit_leer(make_worker, tmp_path):
    worker = prepared(make_worker, tmp_path)
    worker.show(Scene((S20,)), 0.8)
    worker.settle()
    machine = SpyMachine.instances[0]
    worker.show(EMPTY, DT)
    worker.settle()
    known = list(machine._known)
    assert known
    before = len(worker.messages())
    request(worker)
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert result(worker)["state"] == "succeeded"
    assert machine._known == known
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert not [m for m in worker.messages()[before:] if m["type"] in ("dart", "board")]


def test_recapture_cannot_launder_a_dart_present_at_startup(make_worker, tmp_path):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "captures")])
    worker.source.frame_metadata = lambda: {
        cid: {"source_t": worker.source.at, "generation": 1, "identity_valid": True} for cid in CAMERAS}
    worker.show(Scene((S20,)), 1.6)
    worker.settle()
    worker.bind(1)
    worker.show(Scene((S20,)), 2 * DT)
    worker.settle()
    old = SpyMachine.instances[0]._empty
    request(worker)
    worker.show(Scene((S20,)), 1.6)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert SpyMachine.instances[0]._empty is old


def test_silent_source_times_out_without_touching_reference(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]._empty
    monkeypatch.setattr(ReferenceRecapture, "TIMEOUT_S", 0.15)
    request(worker)
    assert result(worker)["state"] == "failed"
    assert SpyMachine.instances[0]._empty is old


def test_recapture_rejects_rebinding_while_archiving(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]._empty
    publish = live_capture.CaptureStore.publish
    def rebind(store, **kwargs):
        ref = publish(store, **kwargs)
        worker.send(type="bind", binding=2)
        import time
        time.sleep(0.1)  # let reader announce rebind while vision holds its lock
        return ref
    monkeypatch.setattr(live_capture.CaptureStore, "publish", rebind)
    request(worker)
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert SpyMachine.instances[0]._empty is old


def test_duplicate_request_does_not_cancel_or_repeat_active_capture(make_worker, tmp_path):
    worker = prepared(make_worker, tmp_path)
    request(worker)
    worker.send(type="reference_recapture", request_id="r1", binding=1, confirmed=True)
    worker.show(EMPTY, 1.6)
    worker.settle()
    terminal = [m for m in worker.messages("reference_recapture") if m["state"] != "checking"]
    assert len(terminal) == 1 and terminal[0]["state"] == "succeeded"


@pytest.mark.parametrize("control", [
    {"confirmed": False, "binding": 1}, {"confirmed": True, "binding": 0},
    {"confirmed": True, "binding": 99}, {"confirmed": 1, "binding": 1},
])
def test_worker_checks_confirmation_and_binding_itself(make_worker, tmp_path, control):
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]._empty
    worker.send(type="reference_recapture", request_id="r1", **control)
    assert result(worker)["state"] == "failed"
    assert SpyMachine.instances[0]._empty is old


def test_worker_requires_archive(make_worker):
    worker = make_worker()
    worker.arm()
    worker.bind(1)
    request(worker)
    assert result(worker)["state"] == "failed"
    assert "Archiv" in result(worker)["message"]


def test_camera_loss_during_archive_prevents_commit(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]._empty
    publish = live_capture.CaptureStore.publish
    def lose_camera(store, **kwargs):
        ref = publish(store, **kwargs)
        worker.source.camera_status[next(iter(CAMERAS))]["status"] = "AUSFALL"
        return ref
    monkeypatch.setattr(live_capture.CaptureStore, "publish", lose_camera)
    request(worker)
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert SpyMachine.instances[0]._empty is old
