"""P1.2b2: der Worker prüft die tatsächliche Leerbildaufnahme (SIMULIERT/REPLAY)."""
from __future__ import annotations

import copy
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
from localdarts_vision.calibration import compensate
from localdarts_vision.detection import object_veto
from localdarts_vision.live_capture import CaptureStore
from localdarts_vision.recording.format import decode_png
from localdarts_vision.reference_recapture_motion import RecaptureMotion
from test_live_worker import Worker, isolated, wait_until  # noqa: F401 - fixture
from test_object_veto import REAL, RUN, _line, _to_px


CAMERAS = ("S15", "S16", "S20")
REQUEST = "c" * 32
LIGHT_HINT = "Starke Helligkeitsänderung – Lichtring / Board-Licht prüfen."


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

    def start(*, reference=None, calibration=None, confirmed=False, binding=1, real_sleep=False,
              auto_reference=False):
        worker = Worker(monkeypatch, calibration or board[0], confirmed=confirmed,
                        real_sleep=real_sleep, auto_reference=auto_reference,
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


def number_ring_change(empty, *, contrast=46, width=3, wall=False):
    image = empty["S15"]
    mask = np.zeros(image.shape[:2], np.uint8)
    tip, flight = np.rint(_to_px(tilted_homography(), [(185, 0), (215, 0)])).astype(int)
    cv2.line(mask, tuple(tip), tuple(flight), 255, width, cv2.LINE_AA)
    delta = np.rint(mask * (contrast / 255)).astype(np.uint8)
    ring = cv2.add(image, np.broadcast_to(delta[..., None], image.shape))
    changed = dict.fromkeys(CAMERAS, ring)
    if wall:
        y, x = np.ogrid[:image.shape[0], :image.shape[1]]
        light = np.rint(33 * np.exp(-(x**2 + y**2) / (2 * 47**2))).astype(np.uint8)
        changed["S15"] = cv2.add(ring, np.broadcast_to(light[..., None], image.shape))
    return changed


def full_motion_counts(machine, previous, current):
    return {cid: np.count_nonzero(machine._difference(machine._reduce(previous[cid]), machine._reduce(current[cid]))
                                  > machine._config.motion_threshold) for cid in CAMERAS}


@pytest.mark.parametrize("wall,contrast,width,pixels,gradual", [
    (True, 46, 3, 36, False),
    (False, 46, 3, 36, False),
    (True, 33, 3, 16, True),
], ids=["wand-und-dart", "dart-ohne-wand", "schwaecherer-dart-schleichend"])
def test_r3_number_ring_dart_never_becomes_empty_reference(start_worker, board, monkeypatch,
                                                          wall, contrast, width, pixels, gradual):
    worker, subject = start_worker()
    old, before = subject._machine, len(worker.messages())
    empty = board[1]
    ring = number_ring_change(empty, contrast=contrast, width=width)
    changed = number_ring_change(empty, contrast=contrast, width=width, wall=wall)
    assert full_motion_counts(old, empty, ring) == dict.fromkeys(CAMERAS, pixels)
    if wall:
        assert full_motion_counts(old, empty, changed)["S15"] == pixels + 220

    request(worker)
    feed(worker, empty, 3)
    if gradual:
        previous = empty
        for level in range(4, contrast, 4):
            step = number_ring_change(empty, contrast=level, width=width)
            assert full_motion_counts(old, previous, step) == dict.fromkeys(CAMERAS, 0)
            feed(worker, step, dt=0.0625)
            previous = step
        assert full_motion_counts(old, previous, ring) == dict.fromkeys(CAMERAS, 0)
    feed(worker, changed, 18)
    assert terminal(worker) is None, terminal(worker)
    assert "candidate" not in subject._recapture
    monkeypatch.setattr(live.ReferenceRecapture, "TIMEOUT_S", 0.0)
    done = finish(worker, changed)
    assert done["state"] == "failed"
    assert "Zeitüberschreitung" in done["message"]
    assert "Board/Licht verändert sich während der Aufnahme – vom Board wegtreten" in done["message"]
    assert subject._machine is old and not subject._reference_confirmed
    no_new_empty(worker, before)


def test_r3_one_mask_per_calibration_for_the_entire_recapture(start_worker, board, blocked_veto, monkeypatch):
    worker, subject = start_worker()
    built = []
    build = RecaptureMotion._build_region

    def count(motion, calibration, shape, reduced_shape):
        built.append(calibration.camera_id)
        return build(motion, calibration, shape, reduced_shape)

    monkeypatch.setattr(RecaptureMotion, "_build_region", count)
    archive_before_final_frame(worker, subject, board[1], blocked_veto)
    assert finish(worker, board[1])["state"] == "succeeded"
    assert sorted(built) == sorted(CAMERAS)
    assert subject._reference_confirmed


def test_r4_recapture_starts_new_quiet_interval_when_first_shadow_leaves(start_worker, board, blocked_veto):
    worker, subject = start_worker()
    old, before = subject._machine, len(worker.messages())
    empty = board[1]
    shadow = {**empty, "S15": empty["S15"].copy()}
    patch = shadow["S15"][310:390, 600:690]
    patch[:] = cv2.subtract(patch, (40, 40, 40, 0))
    assert full_motion_counts(old, shadow, empty)["S15"] >= old._config.motion_min_px

    entered, release, returned, candidates = blocked_veto
    request(worker)
    feed(worker, shadow, 3)
    feed(worker, empty, 8)
    assert not entered.is_set()
    assert terminal(worker) is None
    feed(worker, empty)
    assert entered.wait(2), "Nach einer Sekunde Ruhe mit dem leeren Bild fehlt der Kandidat"
    assert len(candidates) == 1 and all(np.array_equal(candidates[0][cid], empty[cid]) for cid in CAMERAS)
    release.set()
    assert returned.wait(2)
    done = finish(worker, empty)
    assert done["state"] == "succeeded"
    assert done["measurements"]["quiet_s"] == 1.0
    assert subject._machine is not old and subject._reference_confirmed
    assert [event["board"] for event in worker.messages()[before:] if event.get("evidence") == "leerbild_neu"] == ["LEER"]


@pytest.mark.parametrize("stage", ["during_object_veto", "before_install"])
def test_r3_cumulative_number_ring_change_rejects_at_the_later_gates(start_worker, board, blocked_veto, stage):
    worker, subject = start_worker()
    old, before = subject._machine, len(worker.messages())
    empty = board[1]
    partial = number_ring_change(empty, contrast=27)
    dart = number_ring_change(empty, contrast=33)
    assert all(n < 16 for n in full_motion_counts(old, empty, partial).values())
    assert full_motion_counts(old, partial, dart) == dict.fromkeys(CAMERAS, 0)

    entered, release, returned, _ = blocked_veto
    request(worker)
    feed(worker, empty, 3)
    feed(worker, partial, 10)
    assert entered.wait(2)
    candidate = copy.deepcopy(subject._recapture["candidate"].machine)
    assert candidate.refresh_confirmed_empty(dart, worker.feed_at + 0.125)
    if stage == "before_install":
        release.set()
        assert returned.wait(2)

        def archived():
            if "archive" not in subject._recapture:
                feed(worker, partial)
            return "archive" in subject._recapture

        wait_until(archived, "Archiv und vorbereitendes Journal abgeschlossen", timeout=5)

    done = finish(worker, dart)
    assert done["state"] == "failed" and "Board während Leerbildaufnahme verändert" in done["message"]
    assert all(c["changed_px"] == 0 for c in motion_measurements(done, stage).values())
    assert done["measurements"]["motion"]["first_quiet_changed_px"] == dict.fromkeys(CAMERAS, 16)
    assert subject._machine is old and not subject._reference_confirmed
    no_new_empty(worker, before)


def test_r3_mask_build_keeps_camera_reads_and_rebind_available(start_worker, board, monkeypatch):
    worker, subject = start_worker()
    old, before = subject._machine, len(worker.messages())
    entered, release = threading.Event(), threading.Event()
    build = RecaptureMotion._build_region

    def slow(motion, calibration, shape, reduced_shape):
        entered.set()
        assert release.wait(5)
        return build(motion, calibration, shape, reduced_shape)

    monkeypatch.setattr(RecaptureMotion, "_build_region", slow)
    try:
        worker.send(type="reference_recapture", binding=1, request_id=REQUEST, confirmed=True)
        wait_until(lambda: subject._recapture is not None, "Aufnahme zur Maskenberechnung angenommen", timeout=2)
        for _ in range(3):
            worker.feed_at += 0.125
            worker.source.push(worker.feed_at, board[1])
        assert entered.wait(2)
        taken = len(worker.source.taken)
        for _ in range(3):
            worker.feed_at += 0.125
            worker.source.push(worker.feed_at, board[1])
        wait_until(lambda: len(worker.source.taken) >= taken + 3, "Kamerasätze während Maskenaufbau", timeout=1)
        worker.send(type="bind", binding=2)
        wait_until(lambda: subject._binding == 2, "Bindung während Maskenaufbau übernommen", timeout=1)
        assert terminal(worker)["state"] == "failed"
        assert subject._machine is old and not subject._reference_confirmed
        no_new_empty(worker, before)
    finally:
        release.set()


def motion_measurements(done, stage):
    motion = done["measurements"]["motion"]
    assert motion["stage"] == stage
    cameras = motion["cameras"]
    assert set(cameras) == set(CAMERAS)
    for counts in cameras.values():
        assert 0 <= counts["changed_px"] <= counts["roi_px"]
        assert counts["roi_px"] > 0
    return cameras


def test_l1_background_motion_during_veto_allows_recapture(start_worker, board, blocked_veto):
    worker, subject = start_worker()
    empty = board[1]
    image = empty["S15"]
    y, x = np.ogrid[:image.shape[0], :image.shape[1]]
    delta = np.rint(36 * np.exp(-(x**2 + y**2) / (2 * 45**2))).astype(np.uint8)
    image = cv2.add(image, np.broadcast_to(delta[:, :, None], image.shape))
    changed = {**empty, "S15": image}
    entered, release, returned, _ = blocked_veto
    request(worker)
    feed(worker, empty, 10)
    assert entered.wait(2)
    feed(worker, changed)
    assert terminal(worker) is None
    release.set()
    assert returned.wait(2)
    assert finish(worker, changed)["state"] == "succeeded"
    assert subject._reference_confirmed


@pytest.mark.parametrize("all_cameras", [False, True], ids=["eine-kamera", "alle-kameras"])
def test_l1_board_motion_during_veto_reports_counts_and_light_hint(start_worker, board, blocked_veto, all_cameras):
    worker, subject = start_worker()
    old = subject._machine
    empty = board[1]
    affected = CAMERAS if all_cameras else ("S15",)
    changed = {**empty, **{cid: 255 - empty[cid] for cid in affected}}
    entered, _, _, _ = blocked_veto
    request(worker)
    feed(worker, empty, 10)
    assert entered.wait(2)
    done = finish(worker, changed)
    assert done["state"] == "failed" and "Board während Leerbildaufnahme verändert" in done["message"]
    counts = motion_measurements(done, "during_object_veto")
    for cid, observed in counts.items():
        if cid in affected:
            assert 4 * observed["changed_px"] >= observed["roi_px"]
        else:
            assert observed["changed_px"] == 0
    assert (LIGHT_HINT in done["message"]) is all_cameras
    assert subject._machine is old and not subject._reference_confirmed


@pytest.mark.parametrize("during_preparation", [True, False], ids=["vorbereitung", "objektpruefung"])
def test_l1_unsupported_drift_reports_light_hint(start_worker, board, monkeypatch, during_preparation):
    worker, subject = start_worker()
    old = subject._machine
    if during_preparation:
        monkeypatch.setattr(live, "compensate", compensate)
    dark = {cid: np.zeros_like(image) for cid, image in board[1].items()}
    request(worker)
    feed(worker, dark, 10)
    done = finish(worker, dark)
    assert done["state"] == "failed"
    assert "zu wenige Merkmale" in done["message"] and LIGHT_HINT in done["message"]
    assert subject._machine is old and not subject._reference_confirmed


@pytest.fixture
def thin_change(board):
    empty = board[1]
    image = empty["S16"].copy()
    mask = np.zeros(image.shape[:2], np.uint8)
    cv2.line(mask, (500, 360), (600, 360), 255, 1)
    image[mask != 0] = 120
    return {**empty, "S16": image}


def test_b1_thin_change_during_veto_prevents_installation(start_worker, board, blocked_veto, thin_change):
    worker, subject = start_worker()
    old = subject._machine
    before = len(worker.messages())
    entered, release, returned, _ = blocked_veto
    empty, changed = board[1], thin_change
    assert not old._moved(empty, changed), "Änderung muss unter der verkleinerten Bewegungsschwelle bleiben"
    probe = live.DetectionMachine(subject._calibrations)
    probe.set_empty_reference(empty)
    probe.feed(changed, 0.0)
    assert probe._deviating_px("S16") > probe._config.empty_max_full_px
    assert not probe._near_empty(strict=True)
    del probe

    request(worker)
    feed(worker, empty, 10)
    assert entered.wait(2), "Veto-Prüfung fehlt"
    feed(worker, changed)
    assert not returned.is_set()
    release.set()
    assert returned.wait(2)
    done = finish(worker, changed)
    assert done["state"] == "failed" and "Board während Leerbildaufnahme verändert" in done["message"], done
    motion = motion_measurements(done, "before_archive")
    assert motion["S15"]["changed_px"] == motion["S20"]["changed_px"] == 0
    assert motion["S16"]["changed_px"] < old._config.motion_min_px
    assert LIGHT_HINT not in done["message"]
    veto = done["measurements"]["object_veto"]
    assert veto["decision"] == "ok" and set(veto["cameras"]) == set(CAMERAS)
    for camera in veto["cameras"].values():
        assert camera["reason"] == "ok" and camera["drift_px"] == 0.5
        assert camera["zones"] == {"board": {"n": 3, "l": 2}}
    assert subject._machine is old and not subject._reference_confirmed
    no_new_empty(worker, before)


@pytest.mark.parametrize("thin", [False, True], ids=["dart", "duenner-dart"])
def test_b2_dart_arriving_during_archive_prevents_installation(start_worker, board, blocked_veto,
                                                              monkeypatch, thin_change, thin):
    worker, subject = start_worker()
    old = subject._machine
    before = len(worker.messages())
    entered, release, returned, _ = blocked_veto
    occupied = thin_change if thin else board[2]
    archiving, finish_archive = threading.Event(), threading.Event()
    publish = CaptureStore.publish

    def delayed_publish(store, **kwargs):
        archiving.set()
        assert finish_archive.wait(5), "Test hat die Archivierung nicht freigegeben"
        return publish(store, **kwargs)

    monkeypatch.setattr(CaptureStore, "publish", delayed_publish)
    request(worker)
    feed(worker, board[1], 10)
    assert entered.wait(2)
    release.set()
    assert returned.wait(2)
    worker.feed_at += 0.125
    worker.source.push(worker.feed_at, board[1])
    try:
        assert archiving.wait(3), "Archivierung fehlt"
        # Die Fake-Kameras liefern den Dart bereits während des blockierenden Archivs.
        worker.feed_at += 0.125
        worker.source.push(worker.feed_at, occupied)
        assert terminal(worker) is None
    finally:
        finish_archive.set()
    done = finish(worker, occupied)
    feed(worker, occupied, 10)
    events = [(m["type"], m.get("board"), m.get("evidence"), m.get("segment"))
              for m in worker.messages()[before:] if m["type"] in ("board", "dart")]
    assert done["state"] == "failed" and "Board während Leerbildaufnahme verändert" in done["message"], (
        done["state"], done["message"], events)
    motion = motion_measurements(done, "before_install")
    if not thin:
        assert all(c["changed_px"] >= old._config.motion_min_px for c in motion.values())
    assert LIGHT_HINT not in done["message"]
    assert subject._machine is old and not subject._reference_confirmed
    no_new_empty(worker, before)


def archive_before_final_frame(worker, subject, empty, blocked_veto):
    entered, release, returned, _ = blocked_veto
    request(worker)
    feed(worker, empty, 10)
    assert entered.wait(2)
    release.set()
    assert returned.wait(2)

    def archive_ready():
        if subject._recapture is not None and "archive" in subject._recapture:
            return subject._recapture["check"]
        feed(worker, empty)
        return None

    check = wait_until(archive_ready, "Archiv und vorbereitendes Journal abgeschlossen", timeout=5)
    assert terminal(worker) is None and worker.source.idle()
    return check


def test_l1_low_contrast_movement_rejects_final_frame(start_worker, board, blocked_veto):
    worker, subject = start_worker()
    old = subject._machine
    before = len(worker.messages())
    empty = board[1]
    image = empty["S15"].copy()
    patch = image[300:340, 560:610]
    patch[:] = np.clip(patch.astype(np.int16) + 24, 0, 255)
    changed = {**empty, "S15": image}
    archive_before_final_frame(worker, subject, empty, blocked_veto)
    candidate = copy.deepcopy(subject._recapture["candidate"].machine)
    assert candidate.refresh_confirmed_empty(changed, worker.feed_at + 0.125)

    done = finish(worker, changed)
    assert done["state"] == "failed" and "Board während Leerbildaufnahme verändert" in done["message"]
    counts = motion_measurements(done, "before_install")
    assert counts["S15"]["changed_px"] >= old._config.motion_min_px
    assert subject._machine is old and not subject._reference_confirmed
    no_new_empty(worker, before)


@pytest.mark.parametrize("different_size", [False, True], ids=["zahlenring", "groessenwechsel"])
def test_l1_number_ring_dart_and_partial_size_diagnostics(start_worker, board, blocked_veto, different_size):
    worker, subject = start_worker()
    old = subject._machine
    before = len(worker.messages())
    empty = board[1]
    # Der Dart liegt vollständig außerhalb des 170-mm-Objektveto-Radius.
    ring = _line(empty["S15"].copy(), tilted_homography(), (190, 0), (224, 0), width=8)
    changed = {**empty, "S15": ring}
    if different_size:
        changed["S16"] = cv2.resize(empty["S16"], (640, 360))
    archive_before_final_frame(worker, subject, empty, blocked_veto)
    candidate = copy.deepcopy(subject._recapture["candidate"].machine)
    assert not candidate.refresh_confirmed_empty({**empty, "S15": ring}, worker.feed_at + 0.125)

    done = finish(worker, changed)
    assert done["state"] == "failed" and "Board während Leerbildaufnahme verändert" in done["message"]
    motion = done["measurements"]["motion"]
    assert motion["stage"] == "before_install" and set(motion["cameras"]) == set(CAMERAS)
    assert motion["cameras"]["S15"]["changed_px"] > 0
    assert motion["cameras"]["S20"]["changed_px"] == 0
    assert all(c["roi_px"] > 0 for cid, c in motion["cameras"].items() if cid != "S16")
    if different_size:
        assert motion["cameras"]["S16"] == {"changed_px": None, "roi_px": None, "structured_outside_px": None}
    else:
        assert motion["cameras"]["S16"]["changed_px"] == 0
    assert subject._machine is old and not subject._reference_confirmed
    no_new_empty(worker, before)


@pytest.mark.parametrize("camera_delay, lock_delay", [(0.0, 1.25), (0.4, 0.75)],
                         ids=["lesezeit", "kameraaufnahmezeit"])
def test_e83_frame_ages_while_waiting_for_worker_lock(start_worker, board, blocked_veto, monkeypatch,
                                                       camera_delay, lock_delay):
    worker, subject = start_worker()
    old = subject._machine, subject._machine._empty, subject._active_reference
    before = len(worker.messages())
    empty, occupied = board[1:]
    check = archive_before_final_frame(worker, subject, empty, blocked_veto)
    frame_read = threading.Event()
    received_at = worker.feed_at + 0.125 + camera_delay
    delayed_at = received_at + lock_delay
    source_t = received_at - camera_delay
    max_age = old[0]._config.max_frame_gap_s
    assert received_at - source_t <= max_age < delayed_at - source_t
    if camera_delay:
        assert delayed_at - received_at < max_age
    clock = subject._clock
    clock_floor = 0.0

    def clock_with_delay():
        at = max(clock(), clock_floor)
        if at == received_at:
            frame_read.set()
        return at

    metadata = worker.source.frame_metadata

    def timestamped_frames():
        stamps = metadata()
        if worker.source.at == received_at:
            stamps["S16"]["source_t"] = source_t
        return stamps

    monkeypatch.setattr(subject, "_clock", clock_with_delay)
    monkeypatch.setattr(worker.source, "frame_metadata", timestamped_frames)
    with subject._lock:
        worker.source.push(received_at, empty)
        assert frame_read.wait(2), "Letzter leerer Satz vor Erwerb von _lock gelesen"
        clock_floor = delayed_at
        worker.source.push(delayed_at, occupied)
        assert worker.source.at == received_at and terminal(worker) is None
        assert time.monotonic() - check.started < live.ReferenceRecapture.TIMEOUT_S
    worker.settle()
    done = terminal(worker)
    assert done is not None and done["state"] == "failed" and "Bildsatz zu alt" in done["message"], done
    assert subject._machine is old[0] and subject._machine._empty is old[1]
    assert subject._active_reference == old[2] and not subject._reference_confirmed
    no_new_empty(worker, before)


def test_e84_blocked_full_image_check_keeps_bind_and_stop_readable(start_worker, board, blocked_veto, monkeypatch):
    worker, subject = start_worker()
    before = len(worker.messages())
    empty = board[1]
    archive_before_final_frame(worker, subject, empty, blocked_veto)
    candidate = subject._recapture["candidate"].machine
    refresh = candidate.refresh_confirmed_empty
    entered, release = threading.Event(), threading.Event()
    commands_read = []
    handle_line = subject._handle_line

    def block_full_image_check(frames, at):
        entered.set()
        assert release.wait(5), "Test hat den Vollbildvergleich nicht freigegeben"
        return refresh(frames, at)

    def record_input(line):
        commands_read.append(json.loads(line)["type"])
        handle_line(line)

    monkeypatch.setattr(candidate, "refresh_confirmed_empty", block_full_image_check)
    monkeypatch.setattr(subject, "_handle_line", record_input)
    worker.source.push(worker.feed_at + 0.125, empty)
    try:
        assert entered.wait(2), "Vollbildvergleich nach Archivierung fehlt"
        lines = worker.out.snapshot()
        worker.send(type="bind", binding=2)
        t0 = time.monotonic()
        worker.send(type="stop")
        worker.thread.join(live.STOP_GRACE_S + 0.25)
        assert commands_read == ["bind", "stop"]
        assert not worker.thread.is_alive(), "Worker wartet nach Stop auf den Vollbildvergleich"
        assert time.monotonic() - t0 < live.STOP_GRACE_S + 0.25
        assert worker.code == 3 and worker.error is None and subject._shutting_down.is_set()
        assert not subject._run_done.is_set(), "Vollbildvergleich muss bis zum Worker-Ende blockiert bleiben"
    finally:
        release.set()
        assert subject._run_done.wait(2), "Vollbildvergleich nach Freigabe nicht beendet"
    assert worker.out.snapshot() == lines, "Protokollausgabe trotz Stop"
    assert terminal(worker) is None
    no_new_empty(worker, before)


def test_w1_deadline_is_checked_after_final_camera_metadata(start_worker, board, blocked_veto, monkeypatch):
    worker, subject = start_worker()
    old = subject._machine
    before = len(worker.messages())
    entered, release, returned, _ = blocked_veto
    metadata = worker.source.frame_metadata
    metadata_reads = []

    def pending_metadata():
        pending = subject._recapture
        if pending is not None and "archive" in pending:
            metadata_reads.append(worker.source.at)
            if len(metadata_reads) == 3:
                # _track_settle and the new frame's freshness check already ran.
                pending["check"].started -= live.ReferenceRecapture.TIMEOUT_S
        return metadata()

    monkeypatch.setattr(worker.source, "frame_metadata", pending_metadata)
    request(worker)
    feed(worker, board[1], 10)
    assert entered.wait(2)
    release.set()
    assert returned.wait(2)
    done = finish(worker, board[1])
    assert len(metadata_reads) == 3 and len(set(metadata_reads)) == 1
    assert done["state"] == "failed" and "Zeitüberschreitung" in done["message"], done
    assert subject._machine is old and not subject._reference_confirmed
    no_new_empty(worker, before)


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
        worker, subject = start_worker(reference=board[2], binding=env.binding(), real_sleep=True)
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


def test_v2_empty_board_archives_exact_checked_candidate(start_worker, board, monkeypatch, empty_case):
    calibration, candidate = frames_for_case(board[0], board[1], empty_case)
    worker, subject = start_worker(reference=candidate, calibration=calibration)
    old = subject._machine
    later = {cid: cv2.subtract(image, (1, 1, 1, 0)) for cid, image in candidate.items()}
    checked = []
    started = threading.Event()
    evaluate = object_veto.evaluate_object_veto
    prepare = subject._prepare_machine
    publish = CaptureStore.publish
    phase = {}

    # Die Einregelzeit wurde per Quellzeit vorgespult. Ab der Anfrage läuft der
    # Fake-Takt in Echtzeit, einschließlich Ruhezeit, SIFT und Archiv-I/O.
    origin = time.monotonic() - worker.source.at

    def deliver(frames):
        time.sleep(0.1)
        worker.source.push(time.monotonic() - origin, frames)
        worker.settle()

    def prepare_candidate(frames):
        phase["prepare_started"] = time.perf_counter()
        return prepare(frames)

    def measure(frames, contexts):
        checked.append(frames)
        t0 = time.perf_counter()
        phase["prepare"] = t0 - phase["prepare_started"]
        started.set()
        try:
            return evaluate(frames, contexts)
        finally:
            phase["veto"] = time.perf_counter() - t0

    def measure_archive(store, **kwargs):
        t0 = time.perf_counter()
        try:
            return publish(store, **kwargs)
        finally:
            phase["archive"] = time.perf_counter() - t0

    monkeypatch.setattr(subject, "_clock", lambda: time.monotonic() - origin)
    monkeypatch.setattr(subject, "_prepare_machine", prepare_candidate)
    monkeypatch.setattr(live, "compensate", compensate)
    monkeypatch.setattr(CaptureStore, "publish", measure_archive)
    monkeypatch.setattr(object_veto, "evaluate_object_veto", measure)
    t0 = time.perf_counter()
    request(worker)

    def advance(frames):
        if terminal(worker) is None:
            deliver(frames)
        return terminal(worker)

    wait_until(lambda: advance(candidate) or started.is_set(), "Start der Objektprüfung", timeout=12)
    assert started.wait(2), "Veto-Prüfung fehlt"
    done = wait_until(lambda: advance(later), "Ende der zeitgemessenen Aufnahme", timeout=12)
    label = "SIMULIERT" if empty_case is None else "REPLAY"
    print(f"{label} V2 Vorbereitung {phase.get('prepare', 0):.3f} s, Veto {phase.get('veto', 0):.3f} s, "
          f"Archivierung {phase.get('archive', 0):.3f} s, gesamt bis {done['state']} {time.perf_counter() - t0:.3f} s")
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
    # Match the live cadence while running the actual Veto on another thread.
    worker, subject = start_worker(confirmed=True, real_sleep=True)
    wait_until(lambda: any(m.get("board") == "LEER" and m.get("binding") == 1
                           for m in worker.messages("board")), "LEER vor der neuen Aufnahme")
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


@pytest.mark.parametrize("fault", ["missing_context", "missing_k", "prepare_exception", "check_exception", "missing_result"])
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
    elif fault == "missing_result":
        monkeypatch.setattr(object_veto, "evaluate_object_veto", lambda *_: object_veto.ObjectVetoResult("ok", {
            cid: object_veto.CameraVeto(cid, False, "ok") for cid in CAMERAS if cid != "S16"}))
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
    if fault == "missing_result":
        assert "Prüfergebnis fehlt" in done["message"]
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
                cid: object_veto.CameraVeto(cid, False, "ok", zones={"board": object_veto.ZoneMetric(3, 2)}, drift_px=0.5)
                for cid in contexts})
        finally:
            print(f"SIMULIERT blockierende Fake-Objektprüfung {time.perf_counter() - t0:.3f} s")
            returned.set()

    monkeypatch.setattr(object_veto, "evaluate_object_veto", evaluate)
    yield entered, release, returned, calls
    release.set()


@pytest.mark.parametrize("kind", ["bind", "rearm", "standby", "stop"])
def test_v5_camera_reads_and_commands_continue_while_veto_is_blocked(start_worker, board, blocked_veto, kind,
                                                                     monkeypatch):
    # K1b: Eine noch junge Vorpruefung wartet die naechste Aufnahme ab (test_v5b_*); hier gilt die blockierte
    # Pruefung sofort als haengend, damit der Neustarthinweis geprueft wird.
    monkeypatch.setattr(live, 'RECAPTURE_THREAD_HANG_S', 0.0)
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
        assert (done["state"] == "failed" and "Vorherige Objektprüfung läuft noch" in done["message"]
                and "Start-Live501.ps1 -Live" in done["message"]), done
        assert len(calls) == 1, "höchstens eine aktive Objektprüfung"
    release.set()
    assert returned.wait(2)
    if kind != "stop":
        feed(worker, board[1], 3)
    else:
        assert terminal(worker) is None
    assert not any(m["state"] == "succeeded" for m in worker.messages("reference_recapture"))
    no_new_empty(worker, before)


@pytest.mark.parametrize("owner", ["auto", "user"])
def test_v5b_next_request_waits_for_previous_veto_instead_of_failing(start_worker, board, blocked_veto, owner):
    """K1b Punkt 2: Läuft die Objektprüfung eines beendeten Versuchs (automatisch oder Nutzer) noch, wartet die neue
    Aufnahme kurz darauf und prüft dann selbst – kein alarmierender Text, nie zwei Prüfungen gleichzeitig."""
    entered, release, returned, calls = blocked_veto
    worker, subject = start_worker(auto_reference=owner == "auto")
    if owner == "auto":
        def auto_veto():
            if not entered.is_set():
                feed(worker, board[1])
            return entered.is_set()

        wait_until(auto_veto, "Objektprüfung des Auto-Versuchs", timeout=7)
        running = [m["request_id"] for m in worker.messages("reference_recapture")
                   if m["request_id"].startswith("auto-")][-1]
        request(worker)
        ended = [m for m in worker.messages("reference_recapture") if m["request_id"] == running]
        assert ended[-1]["state"] == "failed" and "Nutzeraufnahme" in ended[-1]["message"]
        current, binding = REQUEST, 1
    else:
        request(worker)
        feed(worker, board[1], 10)
        assert entered.wait(2), "Veto-Prüfung fehlt"
        worker.send(type="bind", binding=2)
        wait_until(lambda: terminal(worker), "Abbruch durch Bindung", timeout=2)
        current, binding = "next", 2
        worker.send(type="reference_recapture", binding=2, request_id=current, confirmed=True)

    def result():
        return next((m for m in worker.messages("reference_recapture")
                     if m["request_id"] == current and m["state"] in ("succeeded", "failed")), None)

    wait_until(lambda: [m for m in worker.messages("reference_recapture") if m["request_id"] == current],
               "Antwort auf neue Aufnahme", timeout=2)
    feed(worker, board[1], 12)                       # Ruhe > 1 s: Kandidat bereit, Vorprüfung blockiert noch
    assert result() is None, result()
    assert len(calls) == 1 and not returned.is_set(), "höchstens eine aktive Objektprüfung"
    release.set()
    assert returned.wait(2)

    def advance():
        if result() is None:
            feed(worker, board[1])
        return result()

    done = wait_until(advance, "Ende der neuen Aufnahme", timeout=7)
    assert done["state"] == "succeeded" and done["binding"] == binding, done
    assert len(calls) == 2, "eigene Objektprüfung nach der blockierten"
    texts = " ".join(m["message"] for m in worker.messages("reference_recapture"))
    assert "Live-Server" not in texts and "Start-Live501" not in texts
    assert subject._reference_confirmed


@pytest.mark.parametrize("fault", ["missing", "generation", "gap", "timeout"])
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
    elif fault == "gap":
        feed(worker, board[1], dt=old[0]._config.max_frame_gap_s + 0.1)
    else:
        monkeypatch.setattr(live.ReferenceRecapture, "TIMEOUT_S", 0.001)
    done = wait_until(lambda: terminal(worker), "Ablehnung während Objektprüfung", timeout=2)
    expected = {"missing": "Bildquelle", "generation": "Kamera S16", "gap": "Bildlücke",
                "timeout": "Zeitüberschreitung"}
    assert done["state"] == "failed" and expected[fault] in done["message"], done
    assert not returned.is_set()
    release.set()
    assert returned.wait(2)
    feed(worker, board[1], 3)
    assert subject._machine is old[0] and subject._machine._empty is old[1]
    assert subject._active_reference == old[2] and subject._reference_confirmed is False
    no_new_empty(worker, before)


def pytest_generate_tests(metafunc):
    if "occupied_case" in metafunc.fixturenames:
        arg, key, case_id = "occupied_case", "dart_capture5", "capture-5"
    elif "empty_case" in metafunc.fixturenames:
        arg, key, case_id = "empty_case", "leer_capture56", "capture-56"
    else:
        return
    cases = [pytest.param(None, id="synthetisch")]
    local = os.environ.get("LOCALDARTS_TEST_DATA")
    live_data = os.environ.get("LOCALDARTS_LIVE501_DATA")
    if local and live_data:
        calibration = Path(local) / "kalibrierung" / "2026-11-06_abend"
        folder, phase, _ = REAL[key]
        capture = Path(live_data) / "captures" / RUN / folder
        if all((calibration / cid / "board_reference.png").is_file() and
               (capture / f"{phase}-{cid}.png").is_file() for cid in CAMERAS):
            cases.append(pytest.param((calibration, capture, phase), marks=pytest.mark.replay, id=case_id))
    metafunc.parametrize(arg, cases)


def frames_for_case(calibration, frames, replay_case):
    if replay_case is None:
        return calibration, frames
    calibration, capture, phase = replay_case
    frames = {cid: decode_png((capture / f"{phase}-{cid}.png").read_bytes()) for cid in CAMERAS}
    assert all(frame is not None for frame in frames.values())
    return calibration, frames


def test_v1_occupied_capture_never_installs_as_reference(start_worker, board, occupied_case):
    calibration, occupied = frames_for_case(board[0], board[2], occupied_case)
    # Das echte Veto läuft parallel zu den Kameravergleichen. Der synthetische Fall nutzt den Live-Takt.
    worker, subject = start_worker(reference=occupied, calibration=calibration, real_sleep=occupied_case is None)
    machine, before = subject._machine, len(worker.messages())
    request(worker)
    feed(worker, occupied, 10)
    done = finish(worker, occupied)
    assert done["state"] == "failed" and "Objekt im Board erkannt" in done["message"], done
    assert subject._machine is machine and subject._reference_confirmed is False
    no_new_empty(worker, before)
