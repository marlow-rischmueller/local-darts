"""F3.6b1: Kalibrierkommandos mit synthetischen Bildern und temporären Artefakten."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
from datetime import datetime

import numpy as np
import pytest

from localdarts_vision import live
from localdarts_vision.calibration import CalibrationError
from localdarts_vision.calibration import fit_cli
from test_live_worker import CAMERAS, EMPTY, SEED, FakeSource, calibration_dir, isolated, make_worker, wait_until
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
    monkeypatch.setattr(FakeSource, "frame_metadata", lambda source: {
        camera: {"source_t": source.at, "generation": 1, "identity_valid": True} for camera in CAMERAS
    }, raising=False)

    def start():
        worker = make_worker(extra_args=["--calibration-pointer", str(pointer)], confirmed=False)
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
