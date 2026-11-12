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


def changed_frames(worker, seconds=1.6):
    """Stable lighting change far beyond the old 60-pixel acceptance limit."""
    from machine_helpers import render_all
    for _ in range(round(seconds / DT)):
        frames = {cid: np.clip(image.astype(np.int16) + 60, 0, 255).astype(np.uint8)
                  for cid, image in render_all(EMPTY, 3, worker.index).items()}
        worker.source.push(worker.index * DT, frames)
        worker.index += 1


def test_changed_empty_scene_rebuilds_all_homographies_atomically(make_worker, tmp_path, monkeypatch):
    from localdarts_vision.calibration import SessionCalibration
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]
    calls = []
    def compensate(base, reference, current):
        calls.append(base.camera_id)
        h = base.homography.copy()
        h[0, 2] += 2
        return SessionCalibration(base, h, np.eye(3), 2.0)
    monkeypatch.setattr(worker.live, "compensate", compensate)
    request(worker)
    changed_frames(worker)
    worker.settle()
    assert result(worker)["state"] == "succeeded"
    assert set(calls) == set(CAMERAS) and len(calls) == 3
    new = SpyMachine.instances[-1]
    assert new is not old
    for cid in CAMERAS:
        assert new._calibrations[cid].homography[0, 2] == old._calibrations[cid].homography[0, 2] + 2
        assert not np.array_equal(new._empty[cid], old._empty[cid])


def test_compensation_failure_keeps_entire_old_machine(make_worker, tmp_path, monkeypatch):
    from localdarts_vision.calibration import CalibrationError
    worker = prepared(make_worker, tmp_path)
    old = SpyMachine.instances[0]
    reference, base, known = old._empty, old._base, old._known
    calls = []
    def compensate(*args):
        calls.append(args[0].camera_id)
        if len(calls) == 3:
            raise CalibrationError("Drift 15 px überschreitet Grenze 12 px")
        from test_live_worker import stub_compensate
        return stub_compensate(*args)
    monkeypatch.setattr(worker.live, "compensate", compensate)
    request(worker)
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert "Drift" in result(worker)["message"]
    assert old._empty is reference and old._base is base and old._known is known
    assert SpyMachine.instances[-1] is old


def test_motion_restarts_one_second_quiet_interval(make_worker, tmp_path):
    worker = prepared(make_worker, tmp_path)
    request(worker)
    worker.show(EMPTY, 0.7)
    changed_frames(worker, 0.2)
    worker.settle()
    assert worker.messages("reference_recapture")[-1]["state"] == "checking"
    changed_frames(worker, 0.7)
    worker.settle()
    assert worker.messages("reference_recapture")[-1]["state"] == "checking"
    changed_frames(worker, 0.5)
    worker.settle()
    done = result(worker)
    assert done["state"] == "succeeded" and done["measurements"]["quiet_s"] >= 1


def test_minimum_three_sets_must_belong_to_the_final_quiet_interval():
    from machine_helpers import make_calibrations, render_all
    from localdarts_vision.detection import DetectionMachine
    frames = render_all(EMPTY, 3, 0)
    machine = DetectionMachine(make_calibrations())
    machine.set_empty_reference(frames)
    metadata = lambda at: {cid: {"source_t": at, "generation": 1, "identity_valid": True} for cid in CAMERAS}
    check = ReferenceRecapture(machine, metadata(0), 0)
    assert not check.feed(frames, metadata(0.1), 0.1)
    changed = {cid: np.clip(image.astype(np.int16) + 60, 0, 255).astype(np.uint8)
               for cid, image in frames.items()}
    assert not check.feed(changed, metadata(0.2), 0.2)
    assert not check.feed(changed, metadata(1.2), 1.2)
    assert check.feed(changed, metadata(1.3), 1.3)


def test_single_missing_set_uses_outage_lock_until_new_leer(make_worker, tmp_path):
    worker = prepared(make_worker, tmp_path)
    machine = SpyMachine.instances[0]
    old = machine._empty
    before = len(worker.messages())
    request(worker)
    worker.show(EMPTY, DT, none=True)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert machine._empty is old
    assert machine.state == "GESPERRT"
    assert worker.messages("status")[-1]["ready"] is False
    worker.show(Scene((S20,)), 0.8)
    worker.settle()
    assert worker.messages("status")[-1]["ready"] is True
    assert not [m for m in worker.messages()[before:] if m["type"] == "dart"]
    worker.show(EMPTY, 1.8)
    worker.settle()
    assert any(m["type"] == "board" and m["board"] == "LEER" for m in worker.messages()[before:])
    worker.show(Scene((S20,)), 0.8)
    worker.settle()
    assert len([m for m in worker.messages()[before:] if m["type"] == "dart"]) == 1


def test_missing_set_while_request_is_queued_also_locks_normal_machine(tmp_path):
    import io
    from machine_helpers import make_calibrations, render_all
    from localdarts_vision.live import _Worker, build_parser
    args = build_parser().parse_args(["--calibration-dir", str(tmp_path)])
    output = io.StringIO()
    worker = _Worker(args, io.StringIO(), output, io.StringIO(), None, lambda: 2.0, None)
    worker._calibrations = make_calibrations()
    machine = SpyMachine(worker._calibrations)
    machine.set_empty_reference(render_all(EMPTY, 3, 0))
    worker._machine = machine
    worker._reference_pending_input = True  # announced; control thread has not acquired lock yet
    worker._step(None, 2.0, 0)
    assert worker._untrusted and machine.state == "GESPERRT"
    assert json.loads(output.getvalue().splitlines()[-1])["ready"] is False


def test_success_emits_confirmed_leer_and_repeats_it_after_weiter(make_worker, tmp_path):
    worker = prepared(make_worker, tmp_path)
    before = len(worker.messages())
    request(worker)
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert result(worker)["state"] == "succeeded"
    boards = [m for m in worker.messages()[before:] if m["type"] == "board"]
    assert len(boards) == 1 and boards[0]["board"] == "LEER" and boards[0]["evidence"] == "leerbild_neu"
    assert SpyMachine.instances[-1].confirmed_empty
    worker.bind(2, visit="v2")
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    assert any(m["binding"] == 2 and m["board"] == "LEER" for m in worker.messages("board"))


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


def requested_subject(worker, monkeypatch):
    """Expose the running worker only for fault injection/state assertions."""
    seen = []
    original = worker.live._Worker._start_recapture
    def start(subject, message):
        seen.append(subject)
        return original(subject, message)
    monkeypatch.setattr(worker.live._Worker, "_start_recapture", start)
    request(worker)
    wait_until(lambda: not seen[0]._reference_pending_input, "request input consumed", timeout=2)
    return seen[0]


def reference_state(subject):
    return (subject._machine, subject._compensation, subject._calibration_text,
            subject._base_at, subject._base_metadata, subject._reference_at,
            subject._reference_metadata, subject._active_reference)


def test_success_journal_failure_after_backup_never_leaves_partial_exchange(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    old = reference_state(subject)
    original = live_capture.CaptureStore.journal
    failed = []
    def journal(store, kind, event):
        if (not failed and event.get("type") == "reference_recapture"
                and event.get("state") == "succeeded"):
            failed.append(True)
            raise live_capture.CaptureError("injected success journal failure")
        return original(store, kind, event)
    monkeypatch.setattr(live_capture.CaptureStore, "journal", journal)
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert failed and list((tmp_path / "captures").rglob("capture.json")), "backup must have succeeded"
    done = result(worker)
    if done["state"] == "failed":
        assert reference_state(subject) == old
    else:
        assert subject._machine is not old[0]
        assert subject._reference_at == done["at"]
        assert subject._reference_metadata != old[6]


def test_backup_uses_origin_of_reference_renewed_after_removal(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    machine = SpyMachine.instances[0]
    renewed = {}
    original = SpyMachine.feed
    def feed(subject, frames, at):
        before = subject._empty
        events = original(subject, frames, at)
        if subject is machine and subject._empty is not before:
            renewed.update(at=at, metadata=worker.source.frame_metadata(), frames=dict(subject._empty))
        return events
    monkeypatch.setattr(SpyMachine, "feed", feed)
    worker.show(Scene((S20,)), 0.8)
    worker.settle()
    worker.show(EMPTY, 1.8)
    worker.settle()
    assert renewed and renewed["at"] > 0
    request(worker)
    worker.show(EMPTY, 1.6)
    worker.settle()
    done = result(worker)
    assert done["state"] == "succeeded"
    from pathlib import Path
    from localdarts_vision.recording.format import decode_png
    archive = Path(done["capture_ref"]["path"])
    data = json.loads((archive / "capture.json").read_text())
    assert data["before_at"] == renewed["at"]
    assert data["before_metadata"] == renewed["metadata"]
    for cid in CAMERAS:
        assert np.array_equal(decode_png((archive / f"before-{cid}.png").read_bytes()), renewed["frames"][cid])


def test_stop_in_final_camera_status_prevents_every_part_of_exchange(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    old = reference_state(subject)
    published = []
    original_publish, original_status = live_capture.CaptureStore.publish, worker.source.status
    def publish(store, **kwargs):
        ref = original_publish(store, **kwargs)
        published.append(ref)
        return ref
    def status():
        if published:
            subject._request_stop()
        return original_status()
    monkeypatch.setattr(live_capture.CaptureStore, "publish", publish)
    monkeypatch.setattr(worker.source, "status", status)
    worker.show(EMPTY, 1.6)
    worker.thread.join(5)
    assert not worker.thread.is_alive() and published
    assert reference_state(subject) == old
    assert not any(m["state"] == "succeeded" for m in worker.messages("reference_recapture"))


@pytest.mark.parametrize("exception", [live_capture.CaptureError, OSError])
def test_delivery_failure_after_exchange_reports_success_and_capture_outage(make_worker, tmp_path, monkeypatch, exception):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    old = reference_state(subject)
    def fail_delivery(*args):
        raise exception("injected delivery failure after installation")
    monkeypatch.setattr(subject, "_write_reference_result", fail_delivery)
    worker.show(EMPTY, 1.6)
    worker.settle()
    terminal = [m for m in worker.messages("reference_recapture") if m["state"] != "checking"]
    assert len(terminal) == 1 and terminal[0]["state"] == "succeeded"
    assert subject._machine is not old[0]
    assert subject._reference_at == terminal[0]["at"] == subject._base_at
    assert subject._reference_metadata is subject._base_metadata
    assert subject._active_reference == terminal[0]["capture_ref"]
    assert subject._capture_broken and worker.messages("status")[-1]["ready"] is False
    assert worker.messages("error")[-1]["code"] == "testdaten"


def test_candidate_preparation_failure_keeps_reference_and_compensation_together(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    old = reference_state(subject)
    original = SpyMachine.set_empty_reference
    def fail_bounds(machine, frames):
        if machine is not old[0]:
            raise ValueError("injected candidate reference allocation failure")
        return original(machine, frames)
    monkeypatch.setattr(SpyMachine, "set_empty_reference", fail_bounds)
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert result(worker)["state"] == "failed"
    assert reference_state(subject) == old


def test_permanent_journal_failure_before_exchange_reports_known_failure(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    old = reference_state(subject)
    def fail_journal(*args):
        raise live_capture.CaptureError("permanent journal failure")
    monkeypatch.setattr(live_capture.CaptureStore, "journal", fail_journal)
    worker.show(EMPTY, 1.6)
    wait_until(lambda: worker.messages("status")[-1]["ready"] is False, "capture outage")
    assert result(worker)["state"] == "failed"
    assert reference_state(subject) == old and subject._recapture is None
    assert subject._capture_broken


def test_timeout_journal_failure_keeps_control_thread_processing_followup(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    monkeypatch.setattr(ReferenceRecapture, "TIMEOUT_S", 0.2)
    subject = requested_subject(worker, monkeypatch)
    original = live_capture.CaptureStore.journal
    failed = []
    def journal(store, kind, event):
        if (not failed and event.get("type") == "reference_recapture"
                and event.get("state") == "failed" and "Zeitüberschreitung" in event.get("message", "")):
            failed.append(True)
            raise live_capture.CaptureError("injected timeout rejection journal failure")
        return original(store, kind, event)
    monkeypatch.setattr(live_capture.CaptureStore, "journal", journal)
    wait_until(lambda: failed, "timeout journal injection", timeout=2)
    worker.send(type="reference_recapture", request_id="r2", binding=1, confirmed=True)
    answer = wait_until(lambda: [m for m in worker.messages("reference_recapture")
                                 if m["request_id"] == "r2"], "followup rejected cleanly", timeout=2)[-1]
    assert answer["state"] == "failed"
    assert subject._capture_broken and worker.messages("status")[-1]["ready"] is False
    assert subject._recapture is None and subject._reference_pending_input is False


def test_terminal_emit_failure_always_clears_active_request(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    original = subject._emit
    def fail(message):
        if message.get("type") == "reference_recapture" and message.get("state") == "failed":
            raise live_capture.CaptureError("injected terminal emit failure")
        return original(message)
    monkeypatch.setattr(subject, "_emit", fail)
    with subject._lock:
        try:
            subject._end_recapture("failed", "abort")
        except live_capture.CaptureError:
            pass
        assert subject._recapture is None and subject._reference_pending_input is False


@pytest.mark.parametrize("phase", ["checking", "rejection", "rebind"])
def test_control_journal_errors_in_other_branches_do_not_strand_followup(make_worker, tmp_path, monkeypatch, phase):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    original = live_capture.CaptureStore.journal
    failed = []
    def journal(store, kind, event):
        if not failed and event.get("type") == "reference_recapture":
            failed.append(True)
            raise live_capture.CaptureError(f"injected {phase} journal failure")
        return original(store, kind, event)
    monkeypatch.setattr(live_capture.CaptureStore, "journal", journal)
    if phase == "checking":
        worker.send(type="reference_recapture", request_id="r1", binding=1, confirmed=True)
    elif phase == "rejection":
        worker.send(type="reference_recapture", request_id="bad", binding=1, confirmed=False)
    else:
        worker.send(type="bind", binding=2)
    wait_until(lambda: worker.messages("status")[-1]["ready"] is False, "reported capture failure", timeout=2)
    worker.send(type="reference_recapture", request_id="next", binding=subject._binding, confirmed=True)
    replies = wait_until(lambda: [m for m in worker.messages("reference_recapture") if m["request_id"] == "next"],
                         "following request handled", timeout=2)
    assert replies[-1]["state"] == "failed"
    wait_until(lambda: not subject._reference_pending_input, "input marker released", timeout=2)
    assert failed and subject._recapture is None and subject._pending_rebinds == 0


@pytest.mark.parametrize("error", [ValueError, OSError])
def test_unexpected_control_exception_does_not_kill_thread_or_leave_pending(make_worker, tmp_path, monkeypatch, error):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    original = subject._start_recapture
    def start(message):
        if message["request_id"] == "bad":
            raise error("injected control handler exception")
        return original(message)
    monkeypatch.setattr(subject, "_start_recapture", start)
    worker.send(type="reference_recapture", request_id="bad", binding=1, confirmed=True)
    wait_until(lambda: worker.messages("status")[-1]["ready"] is False, "control failure reported", timeout=2)
    worker.send(type="reference_recapture", request_id="next", binding=1, confirmed=True)
    replies = wait_until(lambda: [m for m in worker.messages("reference_recapture") if m["request_id"] == "next"],
                         "control survived unexpected exception", timeout=2)
    assert replies[-1]["state"] == "failed"
    wait_until(lambda: not subject._reference_pending_input, "pending flag cleared", timeout=2)
    assert subject._recapture is None


def test_rebind_queue_failure_rolls_back_announcement_and_keeps_reader_alive(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    original = subject._commands.put
    failed = []
    def put(command, *args, **kwargs):
        if command[0] == 2 and not failed:
            failed.append(True)
            raise ValueError("injected queue insertion failure")
        return original(command, *args, **kwargs)
    monkeypatch.setattr(subject._commands, "put", put)
    worker.send(type="bind", binding=2)
    wait_until(lambda: failed, "queue failure injected", timeout=2)
    wait_until(lambda: subject._pending_rebinds == 0, "rebind announcement rolled back", timeout=2)
    worker.send(type="bind", binding=3)
    wait_until(lambda: subject._binding == 3, "reader and control thread survived", timeout=2)
    assert subject._recapture is None and subject._reference_pending_input is False


@pytest.mark.parametrize("message_type", ["reference_recapture", "error", "status"])
def test_error_reporting_failure_does_not_kill_control_or_keep_request(make_worker, tmp_path, monkeypatch, message_type):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    original_emit = subject._emit
    failed = []
    def emit(message):
        if not failed and message.get("type") == message_type:
            failed.append(True)
            raise OSError("injected error-report delivery failure")
        return original_emit(message)
    monkeypatch.setattr(subject, "_emit", emit)
    subject._control_failed(live_capture.CaptureError("trigger capture failure"))
    assert failed and subject._capture_broken and subject._recapture is None
    worker.send(type="reference_recapture", request_id="next", binding=1, confirmed=True)
    replies = wait_until(lambda: [m for m in worker.messages("reference_recapture") if m["request_id"] == "next"],
                         "control survived error-report failure", timeout=2)
    assert replies[-1]["state"] == "failed"
    wait_until(lambda: not subject._reference_pending_input, "pending marker released", timeout=2)


def test_outage_output_failure_still_sets_untrusted(make_worker, tmp_path, monkeypatch):
    worker = prepared(make_worker, tmp_path)
    subject = requested_subject(worker, monkeypatch)
    original_emit = subject._emit
    def emit(message):
        if message.get("type") == "board":
            raise OSError("injected board output failure")
        return original_emit(message)
    monkeypatch.setattr(subject, "_emit", emit)
    with subject._lock, pytest.raises(OSError):
        subject._lose(worker.source.at)
    assert subject._untrusted and subject._recapture is None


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
    # v1 suppressed every LEER until reset_visit. Recovery must now arm an
    # empty game visit; the bridge protects visits that still have scored darts.
    assert not [m for m in worker.messages()[before:] if m["type"] == "dart"]
    assert [m["evidence"] for m in worker.messages("board") if m in worker.messages()[before:]] == ["leerbild_neu"]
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
    assert not [m for m in worker.messages()[before:] if m["type"] == "dart"]
    assert len([m for m in worker.messages()[before:] if m["type"] == "board"]) == 1


def test_false_user_confirmation_has_same_empty_board_limit_as_startup(make_worker, tmp_path):
    worker = prepared(make_worker, tmp_path)
    worker.show(Scene((S20,)), 0.8)
    worker.settle()
    machine = SpyMachine.instances[0]
    old, known = machine._empty, list(machine._known)
    assert known
    request(worker)
    worker.show(Scene((S20,)), 1.6)
    worker.settle()
    # Explicitly supersedes v1's old-reference pixel test: stable contents are
    # not proof of emptiness. The dialog owns that confirmation, as at startup.
    assert result(worker)["state"] == "succeeded"
    assert machine._empty is old and machine._known == known
    assert SpyMachine.instances[-1] is not machine
    assert len(worker.messages("dart")) == 1  # no synthesized hit during recovery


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


def test_removed_board_recapture_rebuilds_machine_and_emits_leer(make_worker, tmp_path):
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
    assert SpyMachine.instances[-1] is not machine and not SpyMachine.instances[-1]._known
    worker.show(EMPTY, 1.6)
    worker.settle()
    assert not [m for m in worker.messages()[before:] if m["type"] == "dart"]
    assert [m["evidence"] for m in worker.messages()[before:] if m["type"] == "board"] == ["leerbild_neu"]


def test_startup_contents_do_not_add_an_old_reference_acceptance_limit(make_worker, tmp_path):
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
    # v1 rejected a stable startup dart by comparing to the calibration image.
    # The authorized criterion is now the same as startup, including its limit.
    assert result(worker)["state"] == "succeeded"
    assert SpyMachine.instances[0]._empty is old
    assert SpyMachine.instances[-1] is not SpyMachine.instances[0]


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
    before = len(worker.messages())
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
    assert SpyMachine.instances[0].state == "GESPERRT"
    assert any(m["type"] == "status" and m["ready"] is False for m in worker.messages()[before:])
