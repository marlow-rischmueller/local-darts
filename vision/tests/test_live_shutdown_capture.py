"""SIMULIERT: stop under blocked native calls; opt-in, original-frame capture."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from localdarts_vision import live
from localdarts_vision.recording.format import decode_png
from test_live_worker import (
    CAMERAS, DT, EMPTY, SEED, S20, SETTLE_WAIT, Scene, SpyMachine, Worker,
    calibration_dir, isolated, make_worker, render_all, stub_compensate, wait_until,
)


@pytest.mark.parametrize("command", ["stop", "eof"])
@pytest.mark.parametrize("phase", ["start", "frames", "compensation", "feed", "stop"])
def test_stop_is_bounded_even_behind_rebind(monkeypatch, calibration_dir, phase, command):
    entered, release = threading.Event(), threading.Event()
    worker = Worker(monkeypatch, calibration_dir)
    if phase == "compensation":
        def block(*args):
            entered.set()
            release.wait(15)
            return stub_compensate(*args)
        monkeypatch.setattr(live, "compensate", block)
    elif phase == "feed":
        def block(self, frames, at):
            entered.set()
            release.wait(15)
            return []
        monkeypatch.setattr(SpyMachine, "feed", block)
    elif phase in ("start", "frames"):
        def block():
            entered.set()
            release.wait(15)
            return None
        setattr(worker.source, phase, block)
    else:
        def block():
            entered.set()
            release.wait(15)
        worker.source.stop = block
    try:
        worker.start()
        if phase in ("compensation", "feed"):
            worker.source.push(0.0, render_all(EMPTY, SEED, 0))
            worker.source.push(DT, render_all(EMPTY, SEED, 1))
        if phase != "stop":
            assert entered.wait(10)
        # A pending reset must never prevent reading the later stop/EOF.
        worker.send(type="reset_visit", visit_id="v2", binding=2)
        time.sleep(0.05)
        started = time.monotonic()
        if command == "stop":
            worker.send(type="stop")
        else:
            worker.stdin.close()
        worker.thread.join(1.75)
        assert not worker.thread.is_alive(), "stop/EOF waited for a blocked operation"
        assert time.monotonic() - started < 1.75
        assert worker.error is None
        lines = worker.out.snapshot()
        release.set()
        time.sleep(0.1)
        assert worker.out.snapshot() == lines, "abandoned computation emitted protocol after stop"
    finally:
        release.set()
        worker.close()


def test_cli_exits_without_external_kill_when_native_operation_never_returns(calibration_dir):
    # No rig or hardware: a fake frames() and fake stop() both hang forever.
    script = '''
import sys, threading
from localdarts_vision.live import main
class Source:
    def start(self): pass
    def stop(self): threading.Event().wait()
    def frames(self): threading.Event().wait()
    def status(self): return {}
raise SystemExit(main(sys.argv[1:], source_factory=lambda devices: Source()))
'''
    child_env = os.environ.copy()
    vision_src = str(Path(__file__).resolve().parents[1] / "src")
    child_env["PYTHONPATH"] = os.pathsep.join(
        part for part in (vision_src, child_env.get("PYTHONPATH")) if part)
    proc = subprocess.Popen([sys.executable, "-c", script, "--calibration-dir", str(calibration_dir)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf8", env=child_env)
    try:
        first_line = proc.stdout.readline()
        if not first_line:
            out, err = proc.communicate(timeout=3)
            pytest.fail(f"Worker exited before hello (exit={proc.returncode}); "
                        f"stdout={out!r}; stderr={err!r}")
        assert json.loads(first_line)["type"] == "hello"
        time.sleep(0.2)
        started = time.monotonic()
        out, err = proc.communicate('{"type":"reset_visit","visit_id":"v","binding":1}\n'
                                    '{"type":"stop"}\n', timeout=3)
        assert time.monotonic() - started < 2.5
        assert proc.returncode != 0
        assert "stopp_deadline" in err
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(3)


def test_capture_has_all_original_images_calibrations_and_binding_context(make_worker, tmp_path, calibration_dir):
    output = tmp_path / "capture"
    worker = make_worker(extra_args=["--test-data-dir", str(output)])
    worker.arm()
    worker.wait_ready()
    worker.send(type="reset_visit", visit_id="visit-17", binding=1,
                context={"match_id": "match-42", "visit_id": "visit-17", "command_prefix": "live:boot:1:"})
    wait_until(lambda: SpyMachine.instances[-1].reset_calls == 1, "binding")
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    expected_before = dict(SpyMachine.instances[-1]._base)
    worker.show(Scene((S20,)), SETTLE_WAIT)
    message = wait_until(lambda: worker.messages("dart"), "captured dart")[0]
    worker.finish()
    ref = message["capture_ref"]
    assert ref["binding"] == message["binding"] == 1 and ref["seq"] == message["seq"]
    capture_path = output / ref["run_id"] / ref["capture_id"]
    data = json.loads((capture_path / "capture.json").read_text(encoding="utf8"))
    assert data["ground_truth"] is None
    assert data["context"]["match_id"] == "match-42"
    assert data["context"]["visit_id"] == "visit-17"
    assert data["detection"]["segment"] == message["segment"]
    assert data["detection"]["observations"]
    assert set(data["frames"]) == {"before", "after"}
    assert data["before_at"] <= data["after_at"]
    assert data["compensation"]
    after_index = round(data["after_at"] / DT)
    for kind in ("before", "after"):
        assert set(data["frames"][kind]) == set(CAMERAS)
        for cid, meta in data["frames"][kind].items():
            raw = (capture_path / meta["file"]).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
            image = decode_png(raw)
            assert image.shape == expected_before[cid].shape
            if kind == "before":
                assert np.array_equal(image, expected_before[cid])
            else:
                assert np.array_equal(image, worker.source.taken[after_index][cid])
    run_dir = capture_path.parent
    manifest = json.loads((run_dir / "run.json").read_text(encoding="utf8"))
    for cid in CAMERAS:
        rel = f"calibration/{cid}/board.json"
        assert (run_dir / rel).read_bytes() == (calibration_dir / cid / "board.json").read_bytes()
        assert manifest["calibration_files"][rel] == hashlib.sha256((run_dir / rel).read_bytes()).hexdigest()
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf8").splitlines()]
    assert any(e["direction"] == "input" and e["message"].get("context", {}).get("match_id") == "match-42" for e in events)
    assert any(e["message"].get("capture_ref") == ref for e in events)
    assert any(e["message"]["type"] == "status" for e in events)
    previous = None
    for raw in (run_dir / "events.jsonl").read_bytes().splitlines(keepends=True):
        assert json.loads(raw)["prev_sha256"] == previous
        previous = hashlib.sha256(raw).hexdigest()
    assert message["debug"]["reason"] == data["detection"]["reason"]


def test_capture_refuses_path_in_repository_before_starting_source(make_worker, tmp_path):
    (tmp_path / ".git").mkdir()
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "captures")])
    wait_until(lambda: worker.messages("error"), "capture path error")
    assert not worker.source.started
    assert worker.messages("error")[-1]["code"] == "testdaten"
    worker.finish()


def test_capture_failure_is_visible_and_never_emits_success_dart(make_worker, tmp_path, monkeypatch):
    from localdarts_vision import live_capture
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "capture")])
    worker.arm()
    worker.wait_ready()
    def fail(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(live_capture, "encode_png", fail)
    worker.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: worker.messages("error"), "visible I/O error")
    assert worker.messages("error")[-1]["code"] == "testdaten"
    assert not worker.messages("dart")
    assert worker.messages("status")[-1]["ready"] is False
    worker.finish()
    assert worker.code != 0


def test_capture_run_never_overwrites_an_existing_run(tmp_path, calibration_dir):
    from localdarts_vision.live_capture import CaptureStore
    store = CaptureStore(tmp_path / "data", calibration_dir, CAMERAS, run_id="fixed")
    before = {p: p.read_bytes() for p in store.run_dir.rglob("*") if p.is_file()}
    with pytest.raises(FileExistsError):
        CaptureStore(tmp_path / "data", calibration_dir, CAMERAS, run_id="fixed")
    assert all(p.read_bytes() == value for p, value in before.items())


def test_capture_image_collision_and_codec_corruption_never_publish(tmp_path, calibration_dir, monkeypatch):
    from localdarts_vision import live_capture
    store = live_capture.CaptureStore(tmp_path / "data", calibration_dir, CAMERAS)
    frames = render_all(EMPTY, SEED, 0)
    kwargs = dict(binding=2, seq=7, before=frames, after=frames, detection={}, context={},
                  before_at=1, after_at=2, cameras={}, compensation={})
    original = live_capture.encode_png
    monkeypatch.setattr(live_capture, "encode_png", lambda *a, **kw: b"broken png")
    with pytest.raises(live_capture.CaptureError, match="PNG"):
        store.publish(**kwargs)
    assert not (store.run_dir / "binding-2-seq-7").exists()
    assert (store.run_dir / "binding-2-seq-7.partial").exists()
    monkeypatch.setattr(live_capture, "encode_png", original)
    # Even a previous incomplete attempt is retained and cannot be reused.
    with pytest.raises(live_capture.CaptureError):
        store.publish(**kwargs)
    assert (store.run_dir / "binding-2-seq-7.partial" / "before-S15.png").read_bytes() == b"broken png"


def test_capture_cancelled_after_encoding_retains_partial_and_no_success(tmp_path, calibration_dir, monkeypatch):
    from localdarts_vision import live_capture
    store = live_capture.CaptureStore(tmp_path / "data", calibration_dir, CAMERAS)
    frames = render_all(EMPTY, SEED, 0)
    stopped = threading.Event()
    original = live_capture.encode_png
    def cancel(*args, **kwargs):
        data = original(*args, **kwargs)
        stopped.set()
        return data
    monkeypatch.setattr(live_capture, "encode_png", cancel)
    with pytest.raises(live_capture.CaptureError, match="Stopp"):
        store.publish(binding=1, seq=1, before=frames, after=frames, detection={}, context={},
                      before_at=1, after_at=2, cameras={}, compensation={}, cancelled=stopped.is_set)
    assert not (store.run_dir / "binding-1-seq-1").exists()
    assert (store.run_dir / "binding-1-seq-1.partial").exists()


def test_capture_records_camera_outages_and_recovers_without_false_success(make_worker, tmp_path):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "data")])
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    worker.source.fail_next(OSError("unplugged fake camera"))
    wait_until(lambda: worker.messages("error"), "camera failure")
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    worker.finish()
    events_file = next((tmp_path / "data").glob("*/events.jsonl"))
    events = [json.loads(line)["message"] for line in events_file.read_text().splitlines()]
    assert any(e["type"] == "error" and e["code"] == "quelle" for e in events)
    assert any(e["type"] == "board" and e["board"] == "UNBEKANNT" for e in events)
    assert any(e["type"] == "status" and not e["ready"] for e in events)
    assert not [e for e in events if e["type"] == "dart"]


def test_capture_journal_failure_halts_forwarding_visibly(make_worker, tmp_path, monkeypatch):
    from localdarts_vision import live_capture
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "data")])
    worker.arm()
    worker.wait_ready()
    def fail(*args, **kwargs):
        raise live_capture.CaptureError("journal disk full")
    monkeypatch.setattr(live_capture.CaptureStore, "journal", fail)
    worker.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: worker.messages("error"), "visible journal error")
    assert worker.messages("error")[-1]["code"] == "testdaten"
    assert not worker.messages("dart")
    worker.finish()


def test_discarded_dart_capture_keeps_original_context_and_unique_sequence(make_worker, tmp_path):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "data")])
    worker.arm()
    worker.wait_ready()
    worker.send(type="reset_visit", visit_id="old-visit", binding=1,
                context={"match_id": "match", "visit_id": "old-visit"})
    wait_until(lambda: SpyMachine.instances[-1].reset_calls == 1, "binding 1")
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    entered, release = threading.Event(), threading.Event()
    SpyMachine.hold_dart = (entered, release)
    try:
        worker.show(Scene((S20,)), SETTLE_WAIT)
        assert entered.wait(10)
        worker.send(type="bind", binding=2, context={"match_id": "match", "visit_id": "new-visit"})
        time.sleep(0.1)
    finally:
        release.set()
        SpyMachine.hold_dart = None
    worker.settle()
    assert not worker.messages("dart")
    worker.finish()
    captures = list((tmp_path / "data").glob("*/binding-*-seq-*/capture.json"))
    assert len(captures) == 1
    captured = json.loads(captures[0].read_text())
    assert captured["binding"] == 1
    assert captured["context"]["visit_id"] == "old-visit"
    events = [json.loads(line) for line in (captures[0].parent.parent / "events.jsonl").read_text().splitlines()]
    assert any(e["message"].get("disposition") == "discarded" for e in events)


def test_default_source_metadata_belongs_to_returned_frame_and_identity(monkeypatch):
    from localdarts_vision.cameras import identity, source
    from test_live_source import FakeRig, Identify, PERMUTED, REFS
    rig = FakeRig()
    matches = tuple(identity.CameraMatch(d, cid, 200, 5, 0.5) for cid, d in PERMUTED.items())
    identified = identity.IdentityResult(identity.IdentityStatus.EINDEUTIG, PERMUTED, matches)
    original = source.IdentifiedRigSource.__init__
    def inject(self, devices, references):
        original(self, devices, references, rig=rig, identify_fn=Identify(identified))
    monkeypatch.setattr(source.IdentifiedRigSource, "__init__", inject)
    monkeypatch.setattr(identity, "load_references", lambda path: REFS)
    monkeypatch.setattr(live, "load_references", lambda path: REFS)  # F3.6b1: direkter Import
    images = live.default_source_factory("unused-fake-path")([0, 1, 2])
    images.start()
    try:
        assert set(images.frames()) == set(PERMUTED)
        metadata = images.frame_metadata()
        rig.frames()  # A newer rig snapshot must not change the saved frame timestamp.
        for cid, device in PERMUTED.items():
            assert metadata[cid]["device"] == device
            assert metadata[cid]["source_t"] == 1.0
            assert metadata[cid]["identity_evidence"]["inliers"] == 200
            assert metadata[cid]["identity_evidence"]["camera_id"] == cid
            assert images.frame_metadata()[cid]["source_t"] == 1.0
    finally:
        images.stop()
