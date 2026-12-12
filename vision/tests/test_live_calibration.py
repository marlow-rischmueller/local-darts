"""F3.6b1: Kalibrierkommandos mit synthetischen Bildern und temporären Artefakten."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from contextlib import contextmanager
from datetime import datetime

import cv2
import numpy as np
import pytest

from localdarts_vision import live, live_calibration
from localdarts_vision.calibration import CalibrationError
from localdarts_vision.calibration import fit_cli
from localdarts_vision.calibration.session import ExcessiveDrift
from test_live_worker import CAMERAS, EMPTY, SEED, FakeSource, calibration_dir, isolated, make_worker, stub_compensate, wait_until
from machine_helpers import render_all

FIRST_CAMERA = next(iter(CAMERAS))


def write_camera(start, out, *, normal=1.5, cv=1.5, image=1.8):
    out.mkdir(parents=True)
    report = {"normal_rms_mm": normal, "cross_validation": {"rms_mm": cv}, "image_rms_mm": {"frame": image}}
    board = json.loads(start.read_text(encoding="utf-8"))
    board.update(fit=report, rms_px=0.75)
    (out / "board.json").write_text(json.dumps(board), encoding="utf-8")
    (out / "fit-report.json").write_text(json.dumps(report), encoding="utf-8")
    shutil.copyfile(start.with_name("board_reference.png"), out / "board_reference.png")


def manifest(directory):
    return {"dir": directory.name, "sha256": {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.rglob("*") if path.is_file()
    }}


@pytest.fixture
def setup(tmp_path, calibration_dir, make_worker, monkeypatch):
    root = tmp_path / "kalibrierungen"
    old = root / "alt"
    for camera in CAMERAS:
        write_camera(calibration_dir / camera / "board.json", old / camera)
    pointer = root / "active.json"
    pointer.write_text(json.dumps(manifest(old), indent=2), encoding="utf-8")
    monkeypatch.setenv("LOCALDARTS_LIVE_MANAGED", "1")
    # Ersetzte fit_cli.calibrate_fit gibt es nur in diesem Prozess: serieller Fit im Worker (H2-Standard).
    monkeypatch.setattr(live_calibration, "FIT_IN_PROCESSES", False)
    monkeypatch.setattr(FakeSource, "frame_metadata", lambda source: {
        camera: {"source_t": source.at, "generation": 1, "identity_valid": True} for camera in CAMERAS
    }, raising=False)

    @contextmanager
    def identity_reference_update(source, references):
        yield
        source.identity_references = references

    monkeypatch.setattr(FakeSource, "identity_reference_update", identity_reference_update, raising=False)

    def start(**kwargs):
        worker = make_worker(extra_args=["--calibration-pointer", str(pointer)], confirmed=False, **kwargs)
        wait_until(lambda: worker.source.blocked, "laufende Fake-Quelle", timeout=5)
        return worker

    return root, old, pointer, start


def result(worker, request_id, kind="calibration_result"):
    return wait_until(lambda: next((m for m in worker.messages(kind)
                                    if m["request_id"] == request_id), None), request_id, timeout=5)


def begin_capture(worker):
    worker.send(type="calibrate", request_id="capture", confirm_board_empty=True)
    worker.send(type="calibrate", request_id="pending", confirm_board_empty=True)
    assert result(worker, "pending")["ok"] is False
    # Der erste Abruf lief schon vor dem Kommando. Danach kommen 8 frische Sätze im Sekundentakt.
    for index in range(9):
        worker.source.push(float(index), images(index))
        worker.settle()


def images(index, *, moving=False):
    return {camera: np.full((64, 64, 3), index + (80 if moving and index == 4 else 0), np.uint8)
            for camera in CAMERAS}


def test_motion_aborts_without_fit_or_activation(setup, monkeypatch):
    root, old, pointer, start = setup
    previous = pointer.read_bytes()
    monkeypatch.setattr(fit_cli, "calibrate_fit", lambda **_: pytest.fail("Fit trotz Bewegung"))
    worker = start()
    worker.send(type="calibrate", request_id="capture", confirm_board_empty=True)
    worker.send(type="calibrate", request_id="pending", confirm_board_empty=True)
    assert result(worker, "pending")["ok"] is False
    for index in range(9):
        worker.source.push(float(index), images(index, moving=True))
        worker.settle()

    answer = result(worker, "capture")
    assert answer["ok"] is False and "Bewegung" in answer["reason"]
    assert set(root.iterdir()) == {old, pointer}
    assert pointer.read_bytes() == previous


@pytest.mark.parametrize("failure", ["exception", "normal", "cv", "image"])
def test_failed_fit_reports_each_camera_without_switching(setup, monkeypatch, failure):
    root, old, pointer, start = setup
    previous = pointer.read_bytes()
    bad = FIRST_CAMERA

    def fit(*, camera, images, start, out, confirm_board_empty):
        assert confirm_board_empty is True
        assert len(list(images.glob("*.png"))) == 8
        assert start == old / camera / "board.json"
        if camera == bad and failure == "exception":
            raise CalibrationError("Fit abgelehnt")
        overrides = {failure: 1.81} if camera == bad else {}
        write_camera(start, out, **overrides)

    monkeypatch.setattr(fit_cli, "calibrate_fit", fit)
    worker = start()
    begin_capture(worker)
    answer = result(worker, "capture")
    assert answer["ok"] is False
    assert set(answer["cameras"]) == set(CAMERAS)
    assert answer["cameras"][bad]["ok"] is False and answer["cameras"][bad]["reason"]
    assert all(answer["cameras"][cid] == {
        "ok": True, "normal_rms_mm": 1.5, "cv_rms_mm": 1.5, "reason": None,
    } for cid in CAMERAS if cid != bad)
    assert (root / answer["dir"]).is_dir()
    assert pointer.read_bytes() == previous
    worker.send(type="activate_calibration", request_id="failed", dir=answer["dir"])
    assert result(worker, "failed", "calibration_activated")["ok"] is False
    assert pointer.read_bytes() == previous


def test_fit_keeps_source_and_control_running_and_pauses_detection(setup, monkeypatch):
    root, old, pointer, start = setup
    previous = pointer.read_bytes()
    running, release = threading.Event(), threading.Event()

    def fit(*, camera, images, start, out, confirm_board_empty):
        running.set()
        assert release.wait(5)
        write_camera(start, out)

    monkeypatch.setattr(fit_cli, "calibrate_fit", fit)
    worker = start()
    begin_capture(worker)
    try:
        assert running.wait(5)
        worker.send(type="rearm", binding=1, context={"match_id": "test"})
        worker.send(type="activate_calibration", request_id="busy", dir=old.name)
        assert result(worker, "busy", "calibration_activated")["ok"] is False
        ready_frames = render_all(EMPTY, SEED, 10)
        worker.source.push(10., ready_frames)
        worker.settle()
        assert not any(m["type"] in ("dart", "board") or m.get("ready") for m in worker.messages())
        assert worker.source.started and not worker.source.stopped
    finally:
        release.set()
    answer = result(worker, "capture")
    assert answer["ok"] is True and (root / answer["dir"]).is_dir()
    progress = [(m["phase"], m["cameras"]) for m in worker.messages("calibration_progress")]
    camera_order = sorted(CAMERAS)
    assert progress == [
        ("capture", camera_order), *(("fit", [cid]) for cid in camera_order),
        ("check", camera_order), ("save", camera_order),
    ]
    assert pointer.read_bytes() == previous
    for at in (11., 12.):
        worker.source.push(at, ready_frames)
        worker.settle()
    assert wait_until(lambda: any(m["ready"] for m in worker.messages("status")),
                      "Erkennung nach Fit", timeout=5)
    worker.send(type="standby", binding=2)
    worker.send(type="activate_calibration", request_id="activate", dir=answer["dir"])
    assert result(worker, "activate", "calibration_activated")["ok"] is True
    assert json.loads(pointer.read_bytes()) == manifest(root / answer["dir"])


def test_new_capture_only_cleans_old_unreferenced_job_staging(setup):
    root, old, pointer, start = setup
    abandoned = ".2026-12-06_203042.tmp"
    recent = ".2026-12-06_203043.tmp"
    unrelated = [".2026-12-06_203044.tmp-bak", ".2026-12-99_203042.tmp", "2026-12-06_203042", ".other.tmp"]
    for name in [abandoned, recent, *unrelated]:
        directory = root / name
        directory.mkdir()
        (directory / "sample").write_text(name, encoding="utf-8")
        past = time.time() - (3500 if name == recent else 3700)
        os.utime(directory, (past, past))
    before = pointer.read_bytes()
    worker = start()
    worker.send(type="calibrate", request_id="first", confirm_board_empty=True)
    assert result(worker, "first", "calibration_progress")["phase"] == "capture"
    assert not (root / abandoned).exists()
    assert all((root / name / "sample").read_text(encoding="utf-8") == name for name in [recent, *unrelated])
    assert pointer.read_bytes() == before and json.loads(before) == manifest(old)


def test_cleanup_preserves_active_and_pointer_targets(tmp_path):
    paths = [tmp_path / f".2026-12-06_20304{n}.tmp" for n in range(4)]
    for path in paths:
        path.mkdir()
        past = time.time() - 3700
        os.utime(path, (past, past))
    pointer = tmp_path / "custom.json"
    pointer.write_text(json.dumps({"dir": paths[1].name}), encoding="utf-8")
    (tmp_path / "active.json").write_text(json.dumps({"dir": paths[2].name}), encoding="utf-8")

    live_calibration.cleanup_abandoned_jobs(pointer, paths[0])

    assert all(path.is_dir() for path in paths[:3])
    assert not paths[3].exists()


def test_existing_drift_limit_is_reported_and_clears_after_success(setup):
    _, old, pointer, start = setup
    before = pointer.read_bytes()
    allow = threading.Event()

    def compensate(*args):
        if not allow.is_set():
            raise ExcessiveDrift("Drift 15.0 px überschreitet Grenze 12.0 px")
        return stub_compensate(*args)

    worker = start(compensate=compensate)
    worker.send(type="rearm", binding=1, context={"match_id": "test"})
    frames = render_all(EMPTY, SEED, 1)
    for at in (1., 2.):
        worker.source.push(at, frames)
        worker.settle()
    drift = wait_until(lambda: next((s for s in worker.messages("status")
                                     if isinstance(s.get("calibration"), dict)
                                     and s["calibration"].get("drift_reason")), None), "Drifthinweis")
    assert drift["calibration"]["drift_reason"] == f"{min(CAMERAS)} · Drift 15.0 px überschreitet Grenze 12.0 px"
    assert drift["calibration"]["dir"] == old.name

    allow.set()
    for at in (12., 13.):
        worker.source.push(at, frames)
        worker.settle()
    worker.wait_ready()
    assert "drift_reason" not in worker.messages("status")[-1]["calibration"]
    assert pointer.read_bytes() == before


def test_capture_refuses_existing_timestamp_folder(setup, monkeypatch):
    root, old, pointer, start = setup

    class FixedClock:
        @staticmethod
        def now():
            return datetime(2026, 11, 30, 12, 34, 56)

    monkeypatch.setattr(live, "datetime", FixedClock)
    existing = root / "2026-11-30_123456"
    existing.mkdir()
    marker = existing / "marker"
    marker.write_bytes(b"vorhanden")
    worker = start()
    worker.send(type="calibrate", request_id="capture", confirm_board_empty=True)
    answer = result(worker, "capture")
    assert answer["ok"] is False and "existiert bereits" in answer["reason"]
    assert list(existing.iterdir()) == [marker] and marker.read_bytes() == b"vorhanden"
    assert set(root.iterdir()) == {old, pointer, existing}


@pytest.mark.parametrize("confirmation", [{}, {"confirm_board_empty": 1}, {"confirm_board_empty": False}])
def test_capture_requires_explicit_confirmation(setup, confirmation):
    root, old, pointer, start = setup
    worker = start()
    worker.send(type="calibrate", request_id="capture", **confirmation)
    answer = result(worker, "capture")
    assert answer["ok"] is False and "bestätig" in answer["reason"].lower()
    assert set(root.iterdir()) == {old, pointer}


def test_commands_reject_bound_game(setup):
    _, old, pointer, start = setup
    previous = pointer.read_bytes()
    worker = start()
    worker.send(type="rearm", binding=1, context={"match_id": "test"})
    worker.send(type="calibrate", request_id="capture", confirm_board_empty=True)
    worker.send(type="activate_calibration", request_id="activate", dir=old.name)
    for answer in (result(worker, "capture"), result(worker, "activate", "calibration_activated")):
        assert answer["ok"] is False and "Standby" in answer["reason"]
    assert pointer.read_bytes() == previous


def test_activation_replaces_pointer_atomically_reloads_and_survives_restart(setup, monkeypatch):
    root, old, pointer, start = setup
    previous = pointer.read_bytes()
    new = root / "neu"
    for camera in CAMERAS:
        write_camera(old / camera / "board.json", new / camera, normal=0.5)
    replace = os.replace
    replacements = []

    def observe(source, destination):
        if os.fspath(destination) == os.fspath(pointer):
            assert pointer.read_bytes() == previous
            assert source.parent == pointer.parent and source != pointer
            assert json.loads(source.read_text(encoding="utf-8")) == manifest(new)
            replacements.append(destination)
        replace(source, destination)

    worker = start()
    monkeypatch.setattr(os, "replace", observe)
    worker.send(type="activate_calibration", request_id="activate", dir=new.name)
    assert result(worker, "activate", "calibration_activated")["ok"] is True
    assert len(replacements) == 1
    status = wait_until(lambda: next((m for m in worker.messages("status")
                                      if m["calibration"]["dir"] == new.name), None), "neuer Status", timeout=5)
    assert all(entry["fit_rms_mm"] == 0.5 for entry in status["calibration"]["cameras"].values())
    worker.finish()
    restarted = start()
    restarted.source.push(1., images(1))
    status = wait_until(lambda: restarted.messages("status"), "Status nach Neustart", timeout=5)[-1]
    assert status["calibration"]["dir"] == new.name
    assert old.is_dir() and json.loads(pointer.read_bytes()) == manifest(new)
    monkeypatch.setattr(os, "replace", replace)
    restarted.send(type="activate_calibration", request_id="rollback", dir=old.name)
    assert result(restarted, "rollback", "calibration_activated")["ok"] is True
    assert json.loads(pointer.read_bytes()) == manifest(old) and new.is_dir()


@pytest.mark.parametrize("problem", ["foreign", "missing-camera", "missing-report", "bad-png", "replace"])
def test_activation_failure_preserves_pointer_and_loaded_calibration(setup, tmp_path, monkeypatch, problem):
    root, old, pointer, start = setup
    candidate = (tmp_path if problem == "foreign" else root) / "kandidat"
    for camera in CAMERAS:
        if problem != "missing-camera" or camera != FIRST_CAMERA:
            write_camera(old / camera / "board.json", candidate / camera)
    if problem == "missing-report":
        (candidate / FIRST_CAMERA / "fit-report.json").unlink()
    if problem == "bad-png":
        (candidate / FIRST_CAMERA / "board_reference.png").write_bytes(b"not a PNG")
    if problem == "replace":
        def fail(_source, _destination):
            raise OSError("replace fehlgeschlagen")
        monkeypatch.setattr(os, "replace", fail)
    previous = pointer.read_bytes()
    worker = start()
    worker.send(type="activate_calibration", request_id="activate",
                dir="../kandidat" if problem == "foreign" else candidate.name)
    answer = result(worker, "activate", "calibration_activated")
    assert answer["ok"] is False and answer["reason"]
    assert pointer.read_bytes() == previous
    assert set(root.iterdir()) == ({old, pointer} if problem == "foreign" else {old, pointer, candidate})
    worker.source.push(1., images(1))
    status = wait_until(lambda: worker.messages("status"), "alter Status", timeout=5)[-1]
    assert status["calibration"]["dir"] == old.name


def test_activation_with_unusable_veto_reference_preserves_loaded_contexts(setup, monkeypatch):
    root, old, pointer, start = setup
    previous = pointer.read_bytes()
    candidate = shutil.copytree(old, root / "kandidat")
    ok, png = cv2.imencode(".png", np.zeros((8, 8, 3), dtype=np.uint8))
    assert ok
    (candidate / FIRST_CAMERA / "board_reference.png").write_bytes(png.tobytes())
    instances = []
    install = live._Worker._install_calibration

    def observe_install(subject, directory, prepared):
        install(subject, directory, prepared)
        instances.append(subject)

    monkeypatch.setattr(live._Worker, "_install_calibration", observe_install)
    worker = start()
    subject = instances[0]
    calibrations, references, contexts = subject._calibrations, subject._references, subject._veto_contexts
    assert set(contexts) == set(CAMERAS)
    worker.send(type="activate_calibration", request_id="bad-context", dir=candidate.name)
    answer = result(worker, "bad-context", "calibration_activated")
    assert answer["ok"] is False and FIRST_CAMERA in answer["reason"]
    assert pointer.read_bytes() == previous
    assert subject._calibrations is calibrations and subject._references is references
    assert subject._veto_contexts is contexts and len(instances) == 1


def test_activation_updates_identity_references_on_running_source(setup):
    root, old, pointer, start = setup
    candidate = shutil.copytree(old, root / "kandidat")
    board_file = candidate / FIRST_CAMERA / "board.json"
    board = json.loads(board_file.read_text(encoding="utf-8"))
    board["points"]["bull"] = [635.0, 355.0]
    board_file.write_text(json.dumps(board), encoding="utf-8")
    reference_file = board_file.with_name("board_reference.png")
    image = cv2.imdecode(np.frombuffer(reference_file.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    image[0, 0] = (1, 2, 3)
    ok, png = cv2.imencode(".png", image)
    assert ok
    reference_file.write_bytes(png.tobytes())
    worker = start()
    source = worker.source
    worker.send(type="activate_calibration", request_id="new-identity", dir=candidate.name)
    assert result(worker, "new-identity", "calibration_activated")["ok"] is True
    assert source.started and not source.stopped
    references = getattr(source, "identity_references", {})
    assert references.keys() == CAMERAS.keys()
    np.testing.assert_array_equal(references[FIRST_CAMERA].points, [[635.0, 355.0]])
    np.testing.assert_array_equal(references[FIRST_CAMERA].image, image)
    assert json.loads(pointer.read_bytes()) == manifest(candidate)


def test_stop_during_fit_leaves_only_inactive_staging_directory(setup, monkeypatch):
    root, old, pointer, start = setup
    previous = pointer.read_bytes()
    running, release = threading.Event(), threading.Event()
    fit_threads = []
    target = root / "2026-11-30_123456"
    pending = root / f".{target.name}.tmp"

    class FixedClock:
        @staticmethod
        def now():
            return datetime(2026, 11, 30, 12, 34, 56)

    def fit(*, camera, images, start, out, confirm_board_empty):
        write_camera(start, out)
        if len(list(out.parent.glob("*/fit-report.json"))) == len(CAMERAS):
            fit_threads.append(threading.current_thread())
            running.set()
            assert release.wait(5)

    monkeypatch.setattr(live, "datetime", FixedClock)
    monkeypatch.setattr(fit_cli, "calibrate_fit", fit)
    worker = start()
    begin_capture(worker)
    try:
        assert running.wait(5)
        visible_during_fit = target.exists()
        worker.send(type="stop")
        worker.finish()
    finally:
        release.set()
    fit_threads[0].join(5)
    assert not fit_threads[0].is_alive()
    assert not visible_during_fit and not target.exists()
    assert pending.is_dir()
    restarted = start()
    restarted.send(type="activate_calibration", request_id="staged", dir=pending.name)
    assert result(restarted, "staged", "calibration_activated")["ok"] is False
    assert pointer.read_bytes() == previous


def test_duplicate_request_id_during_calibration_only_emits_original_result(setup, monkeypatch):
    _, _, _, start = setup
    monkeypatch.setattr(fit_cli, "calibrate_fit", lambda **args: write_camera(args["start"], args["out"]))
    worker = start()
    for request_id in ("capture", "capture", "different"):
        worker.send(type="calibrate", request_id=request_id, confirm_board_empty=True)
    assert result(worker, "different")["ok"] is False
    assert [m["request_id"] for m in worker.messages("calibration_result")] == ["different"]
    assert "capture" in worker.err.getvalue()
    for index in range(9):
        worker.source.push(float(index), images(index))
        worker.settle()
    assert result(worker, "capture")["ok"] is True
    assert [m["request_id"] for m in worker.messages("calibration_result")].count("capture") == 1


def test_repeated_request_id_after_completion_starts_no_second_capture(setup, monkeypatch):
    _, _, _, start = setup
    monkeypatch.setattr(fit_cli, "calibrate_fit", lambda **args: write_camera(args["start"], args["out"]))
    worker = start()
    begin_capture(worker)  # wartet, bis der Auftrag angenommen ist
    for index in range(9):
        worker.source.push(float(index), images(index))
        worker.settle()
    assert result(worker, "capture")["ok"] is True
    worker.send(type="calibrate", request_id="capture", confirm_board_empty=True)
    for index in range(9, 18):
        worker.source.push(float(index), images(index))
        worker.settle()
    assert [m["request_id"] for m in worker.messages("calibration_result")].count("capture") == 1
