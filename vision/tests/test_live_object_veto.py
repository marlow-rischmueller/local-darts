"""P1.2b2: der Worker prüft die tatsächliche Leerbildaufnahme (SIMULIERT/REPLAY)."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from calib_helpers import render_scene, tilted_homography, write_board_json
from localdarts_vision import live
from localdarts_vision.detection import object_veto
from localdarts_vision.recording.format import decode_png
from test_live_worker import Worker, isolated, wait_until  # noqa: F401 - fixture
from test_object_veto import REAL, RUN, _line


CAMERAS = ("S15", "S16", "S20")
REQUEST = "c" * 32


@pytest.fixture(scope="module")
def board(tmp_path_factory):
    calibration = tmp_path_factory.mktemp("veto-calibration")
    homography = tilted_homography()
    empty = render_scene(homography, textured=True, with_background=True)
    dart = _line(empty.copy(), homography, (-40, -20), (-90, -60))
    for cid in CAMERAS:
        write_board_json(calibration / cid / "board.json", homography, cid)
        assert cv2.imwrite(str(calibration / cid / "board_reference.png"), empty)
    return calibration, dict.fromkeys(CAMERAS, empty), dict.fromkeys(CAMERAS, dart)


@pytest.fixture
def start_worker(tmp_path, monkeypatch, board):
    subjects = []
    workers = []
    run = live._Worker._run

    def observe(subject):
        subjects.append(subject)
        run(subject)

    monkeypatch.setattr(live._Worker, "_run", observe)

    def start(*, reference=None, calibration=None, confirmed=False, binding=1):
        worker = Worker(monkeypatch, calibration or board[0], confirmed=confirmed,
                        extra_args=["--test-data-dir", str(tmp_path / "captures")])
        workers.append(worker)
        worker.start()
        worker.generations = dict.fromkeys(CAMERAS, 1)
        worker.source.frame_metadata = lambda: {
            cid: {"source_t": worker.source.at, "generation": worker.generations[cid], "identity_valid": True}
            for cid in CAMERAS
        }
        worker.feed_at = 0.0
        frames = board[1] if reference is None else reference
        feed(worker, frames, 18, dt=0.5)
        worker.wait_ready()
        subject = subjects[0]
        worker.send(type="bind", binding=binding)
        wait_until(lambda: subject._binding == binding, "Bindung übernommen", timeout=2)
        feed(worker, frames)
        return worker, subject

    yield start
    for worker in workers:
        worker.close()


def feed(worker, frames, count=1, dt=0.125):
    for _ in range(count):
        worker.feed_at += dt
        worker.source.push(worker.feed_at, frames)
    worker.settle()


def request(worker, binding=1):
    worker.send(type="reference_recapture", binding=binding, request_id=REQUEST, confirmed=True)
    wait_until(lambda: recapture(worker), "Antwort auf Aufnahme", timeout=2)


def recapture(worker):
    return [m for m in worker.messages("reference_recapture") if m["request_id"] == REQUEST]


def terminal(worker):
    return next((m for m in recapture(worker) if m["state"] in ("succeeded", "failed")), None)


def finish(worker, frames):
    def advance():
        if terminal(worker) is None:
            feed(worker, frames)
        return terminal(worker)

    return wait_until(advance, "Ende der Aufnahme", timeout=7)


def no_new_empty(worker, since):
    assert not [m for m in worker.messages()[since:]
                if m.get("board") == "LEER" or m.get("evidence") == "leerbild_neu"]


def test_v1_confirmed_request_with_steckenden_darts_blocks_weiter(start_worker, board, tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "app" / "src"))
    monkeypatch.syspath_prepend(str(root / "app" / "tests"))
    from localdarts.game import ManualNext
    from test_live_bridge import Env, wait_for
    from test_live_restart_guard import _crash_and_restart

    env = Env(tmp_path)
    try:
        env.start()
        env.ready()
        env.board(1, "LEER")
        env.dart(2, "T20")
        _crash_and_restart(env)
        assert env.bridge.status()["visit_guard"]
        worker, subject = start_worker(reference=board[2], binding=env.binding())
        old = subject._machine, subject._machine._empty, subject._reference_confirmed, subject._active_reference
        assert old[2] is False
        cursor = before = len(worker.messages())

        def forward():
            nonlocal cursor
            lines = worker.messages()
            for message in lines[cursor:]:
                if message["type"] in ("reference_recapture", "board", "dart", "error"):
                    env.line(message)
            cursor = len(lines)

        capture = env.bridge.reference_recapture(
            env.mid, confirmed=True, base_revision=env.view().revision, request_id=REQUEST,
            reference_context_id=env.bridge.status()["reference_context_id"])
        binding = capture["binding"]
        worker.send(type="bind", binding=binding)
        wait_until(lambda: subject._binding == binding, "Aufnahmebindung", timeout=2)
        request(worker, binding)
        feed(worker, board[2], 10)
        done = finish(worker, board[2])
        assert done["state"] == "failed", done
        assert "Objekt im Board erkannt" in done["message"]
        assert "Darts/Hand entfernen" in done["message"]
        assert subject._machine is old[0] and subject._machine._empty is old[1]
        assert (subject._reference_confirmed, subject._active_reference) == old[2:]
        assert not worker.messages("error")
        assert not list((tmp_path / "captures").rglob("capture.json"))
        forward()
        status = env.bridge.status()
        assert status["reference_recapture"]["state"] == "failed"
        assert status["reference_recapture"]["message"] == done["message"]
        assert status["ready"]

        assert env.session.handle(ManualNext("weiter", 60.0, "v0001")).status == "ACCEPTED"
        env.bridge.notify_changed(env.mid)
        wait_for(lambda: env.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
        reset = env.proc.bindings()[-1]
        worker.send(**reset)
        wait_until(lambda: subject._binding == reset["binding"], "Bindung nach Weiter", timeout=2)
        feed(worker, board[2], 18)
        forward()
        no_new_empty(worker, before)
        assert env.view().current_visit_id == "v0002" and not env.view().armed
        assert env.bridge.status()["board_evidence"] == "leerbild_bestaetigen"
    finally:
        env.close()


def test_v2_empty_board_archives_exact_checked_candidate(start_worker, board, monkeypatch):
    worker, subject = start_worker()
    old = subject._machine
    candidate = board[1]
    later = {cid: cv2.subtract(image, (1, 1, 1, 0)) for cid, image in candidate.items()}
    checked = []
    started = threading.Event()
    evaluate = object_veto.evaluate_object_veto

    def measure(frames, contexts):
        checked.append(frames)
        started.set()
        t0 = time.perf_counter()
        try:
            return evaluate(frames, contexts)
        finally:
            print(f"SIMULIERT V2 Objektprüfung (3 Kameras) {time.perf_counter() - t0:.3f} s")

    monkeypatch.setattr(object_veto, "evaluate_object_veto", measure)
    request(worker)
    feed(worker, candidate, 10)
    assert started.wait(2), "Veto-Prüfung fehlt"
    done = finish(worker, later)
    assert done["state"] == "succeeded", done
    assert subject._machine is not old and subject._reference_confirmed
    wait_until(lambda: any(m.get("evidence") == "leerbild_neu" for m in worker.messages("board")),
               "LEER zur neuen Referenz", timeout=2)
    assert len(checked) == 1
    archive = Path(done["capture_ref"]["path"])
    veto = json.loads((archive / "capture.json").read_text(encoding="utf-8"))["detection"]["object_veto"]
    assert veto["decision"] == "ok" and set(veto["cameras"]) == set(CAMERAS)
    assert "object_veto" not in done["measurements"]
    assert len(list(archive.glob("*.png"))) == 6
    for cid in CAMERAS:
        assert np.array_equal(checked[0][cid], candidate[cid])
        assert not np.array_equal(checked[0][cid], later[cid])
        assert np.array_equal(decode_png((archive / f"after-{cid}.png").read_bytes()), checked[0][cid])
        assert veto["cameras"][cid]["reason"] == "ok"
        assert veto["cameras"][cid]["zones"]["board"]["l"] < object_veto.VETO_MIN_COMPONENT_PX
        assert veto["cameras"][cid]["drift_px"] is not None


def test_v3_one_camera_veto_keeps_previously_confirmed_reference(start_worker, board):
    worker, subject = start_worker(confirmed=True)
    old = subject._machine, subject._machine._empty, subject._reference_at
    before = len(worker.messages())
    frames = {**board[1], "S16": board[2]["S16"]}
    request(worker)
    feed(worker, frames, 10)
    done = finish(worker, frames)
    assert done["state"] == "failed" and "Kamera S16" in done["message"], done
    cameras = done["measurements"]["object_veto"]["cameras"]
    assert {cid: c["reason"] for cid, c in cameras.items()} == {
        "S15": "ok", "S16": "objekt_im_board", "S20": "ok"}
    assert cameras["S16"]["zones"]["board"]["l"] >= object_veto.VETO_MIN_COMPONENT_PX
    assert cameras["S16"]["drift_px"] is not None
    assert subject._machine is old[0] and subject._machine._empty is old[1]
    assert subject._reference_at == old[2] and subject._reference_confirmed
    no_new_empty(worker, before)


@pytest.mark.parametrize("fault", ["missing_context", "missing_k", "prepare_exception", "check_exception"])
def test_v4_uncheckable_camera_or_exception_is_visible_veto(start_worker, board, monkeypatch, fault):
    prepare = object_veto.prepare_contexts

    def broken_prepare(calibrations, references):
        if "S16" in calibrations:
            if fault == "missing_context":
                return {cid: ctx for cid, ctx in prepare(calibrations, references).items() if cid != "S16"}
            if fault == "missing_k":
                return prepare(calibrations, {cid: img for cid, img in references.items() if cid != "S16"})
            raise ValueError("Synthetischer Fehler beim Aufbau")
        return prepare(calibrations, references)

    def broken_check(*_):
        raise RuntimeError("Synthetischer Prüffehler")

    if fault == "check_exception":
        monkeypatch.setattr(object_veto, "evaluate_object_veto", broken_check)
    else:
        monkeypatch.setattr(object_veto, "prepare_contexts", broken_prepare)
    worker, subject = start_worker()
    old = subject._machine
    before = len(worker.messages())
    request(worker)
    feed(worker, board[1], 10)
    done = finish(worker, board[1])
    assert done["state"] == "failed", done
    assert "Objektprüfung nicht möglich" in done["message"]
    assert ("Synthetischer Prüffehler" if fault == "check_exception" else "Kamera S16") in done["message"]
    assert subject._machine is old and subject._reference_confirmed is False
    assert not worker.messages("error")
    no_new_empty(worker, before)


@pytest.fixture
def blocked_veto(monkeypatch):
    entered, release, returned = (threading.Event() for _ in range(3))
    calls = []

    def evaluate(frames, contexts):
        calls.append(frames)
        t0 = time.perf_counter()
        entered.set()
        try:
            assert release.wait(7), "Test hat die Objektprüfung nicht freigegeben"
            return object_veto.ObjectVetoResult("ok", {
                cid: object_veto.CameraVeto(cid, False, "ok") for cid in contexts})
        finally:
            print(f"SIMULIERT blockierende Fake-Objektprüfung {time.perf_counter() - t0:.3f} s")
            returned.set()

    monkeypatch.setattr(object_veto, "evaluate_object_veto", evaluate)
    yield entered, release, returned, calls
    release.set()


@pytest.mark.parametrize("kind", ["bind", "rearm", "standby", "stop"])
def test_v5_camera_reads_and_commands_continue_while_veto_is_blocked(start_worker, board, blocked_veto, kind):
    worker, subject = start_worker()
    old = subject._machine
    before = len(worker.messages())
    entered, release, returned, calls = blocked_veto
    request(worker)
    feed(worker, board[1], 10)
    assert entered.wait(2), "Veto-Prüfung fehlt"
    assert recapture(worker)[-1]["message"] == "Objektprüfung läuft"
    assert terminal(worker) is None and subject._machine is old
    taken = len(worker.source.taken)
    feed(worker, board[1], 3)
    assert len(worker.source.taken) == taken + 3 and not returned.is_set()

    t0 = time.perf_counter()
    worker.send(type=kind, binding=2)
    if kind == "stop":
        worker.thread.join(1)
        assert not worker.thread.is_alive() and worker.code == 0
        assert terminal(worker) is None
    else:
        wait_until(lambda: subject._binding == 2, f"{kind} während Objektprüfung", timeout=1)
        assert terminal(worker)["state"] == "failed" and "Spielbindung geändert" in terminal(worker)["message"]
        assert subject._machine is (old if kind == "bind" else None)
    elapsed = time.perf_counter() - t0
    print(f"SIMULIERT V5 {kind} unter blockierter Prüfung {elapsed:.3f} s")
    assert elapsed < 1.0 and not returned.is_set()

    if kind == "bind":
        worker.send(type="reference_recapture", binding=2, request_id="next", confirmed=True)

        def next_terminal():
            return next((m for m in worker.messages("reference_recapture")
                         if m["request_id"] == "next" and m["state"] in ("succeeded", "failed")), None)

        # Erst nach Registrierung der zweiten Anfrage Bilder liefern, dann bis zu ihrem Ende noch unter
        # blockierter erster Prüfung (Review-Manager: sonst Wettlauf, zweite Aufnahme endet erst nach Freigabe).
        wait_until(lambda: [m for m in worker.messages("reference_recapture") if m["request_id"] == "next"],
                   "Antwort auf zweite Aufnahme", timeout=2)

        def advance_next():
            if next_terminal() is None:
                feed(worker, board[1])
            return next_terminal()

        done = wait_until(advance_next, "Ende der zweiten Aufnahme", timeout=5)
        assert not returned.is_set()
        assert done["state"] == "failed" and "Vorherige Objektprüfung läuft noch" in done["message"], done
        assert len(calls) == 1, "höchstens eine aktive Objektprüfung"
    release.set()
    assert returned.wait(2)
    if kind != "stop":
        feed(worker, board[1], 3)
    else:
        assert terminal(worker) is None
    assert not any(m["state"] == "succeeded" for m in worker.messages("reference_recapture"))
    no_new_empty(worker, before)


@pytest.mark.parametrize("fault", ["missing", "generation", "timeout"])
def test_v6_loss_generation_or_deadline_during_veto_keeps_reference(start_worker, board, blocked_veto,
                                                                     monkeypatch, fault):
    worker, subject = start_worker()
    old = subject._machine, subject._machine._empty, subject._active_reference
    entered, release, returned, _ = blocked_veto
    before = len(worker.messages())
    request(worker)
    feed(worker, board[1], 10)
    assert entered.wait(2), "Veto-Prüfung fehlt"
    if fault == "missing":
        feed(worker, None)
    elif fault == "generation":
        worker.generations["S16"] += 1
        feed(worker, board[1])
    else:
        monkeypatch.setattr(live.ReferenceRecapture, "TIMEOUT_S", 0.001)
    done = wait_until(lambda: terminal(worker), "Ablehnung während Objektprüfung", timeout=2)
    expected = {"missing": "Bildquelle", "generation": "Kamera S16", "timeout": "Zeitüberschreitung"}
    assert done["state"] == "failed" and expected[fault] in done["message"], done
    assert not returned.is_set()
    release.set()
    assert returned.wait(2)
    feed(worker, board[1], 3)
    assert subject._machine is old[0] and subject._machine._empty is old[1]
    assert subject._active_reference == old[2] and subject._reference_confirmed is False
    no_new_empty(worker, before)


def pytest_generate_tests(metafunc):
    if "occupied_case" not in metafunc.fixturenames:
        return
    cases = [pytest.param(None, id="synthetisch")]
    local = os.environ.get("LOCALDARTS_TEST_DATA")
    live_data = os.environ.get("LOCALDARTS_LIVE501_DATA")
    if local and live_data:
        calibration = Path(local) / "kalibrierung" / "2026-11-06_abend"
        folder, phase, _ = REAL["dart_capture5"]
        capture = Path(live_data) / "captures" / RUN / folder
        if all((calibration / cid / "board_reference.png").is_file() and
               (capture / f"{phase}-{cid}.png").is_file() for cid in CAMERAS):
            cases.append(pytest.param((calibration, capture, phase), marks=pytest.mark.replay, id="capture-5"))
    metafunc.parametrize("occupied_case", cases)


def test_v1_occupied_capture_never_installs_as_reference(start_worker, board, occupied_case):
    if occupied_case is None:
        calibration, _, occupied = board
    else:
        calibration, capture, phase = occupied_case
        occupied = {cid: decode_png((capture / f"{phase}-{cid}.png").read_bytes()) for cid in CAMERAS}
        assert all(frame is not None for frame in occupied.values())
    worker, subject = start_worker(reference=occupied, calibration=calibration)
    machine, before = subject._machine, len(worker.messages())
    request(worker)
    feed(worker, occupied, 10)
    done = finish(worker, occupied)
    assert done["state"] == "failed" and "Objekt im Board erkannt" in done["message"], done
    assert subject._machine is machine and subject._reference_confirmed is False
    no_new_empty(worker, before)
