from __future__ import annotations

import hashlib
import json
import runpy
import signal
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from tools import hw_sitzung as hw
from localdarts_vision.cameras.identity import IdentityResult, IdentityStatus
from localdarts_vision.detection.object_veto import ObjectVetoResult
from localdarts_vision.recording.format import decode_png


class FakeRig:
    def __init__(self, clock):
        self.clock = clock
        self.started = self.stopped = 0
        self.missing = None
        self.interrupt_at = float("inf")
        self.assigned = {}
        self.gap = lambda _: False

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def read_consistent(self):
        if self.clock() >= self.interrupt_at:
            raise KeyboardInterrupt
        return {
            device: {
                "frame": None if device == self.missing or self.gap(self.clock()) else (
                    np.full((12, 16, 3), 31 + device, dtype=np.uint8),
                    self.clock() - 0.01 - device * 0.001,
                ),
                "generation": 0, "confirmed_generation": self.assigned.get(device),
                "status": "AUSGEFALLEN" if device == self.missing else "FRISCH",
                "error": "Gerät fehlt" if device == self.missing else None,
            }
            for device in hw.DEFAULT_DEVICES
        }

    def confirm_identity(self, device, generation):
        self.assigned[device] = generation
        return True


@pytest.fixture
def fake(tmp_path, monkeypatch):
    now = [100.0]
    clock = lambda: now[0]
    rig = FakeRig(clock)
    assignment = {"S15": 2, "S16": 0, "S20": 1}
    identifications = []

    def identify(frames, references):
        identifications.append(set(frames))
        return IdentityResult(IdentityStatus.EINDEUTIG, assignment, ())

    monkeypatch.setattr(hw, "make_rig", lambda: rig)
    monkeypatch.setattr(hw, "load_inputs", lambda _: ({}, {}, {"name": "fake"}))
    monkeypatch.setattr(hw, "identify", identify)
    monkeypatch.setattr(hw, "FRAME_SHAPE", (12, 16, 3))
    monkeypatch.setattr(hw, "STEPS", tuple(
        hw.Step(step.number, step.prompt, 1, step.board, step.zone, step.licht)
        for step in hw.STEPS[:2]
    ))
    seen = []

    def veto(frames, contexts):
        seen.append(frames)
        return ObjectVetoResult("ok", {})

    monkeypatch.setattr(hw, "evaluate_object_veto", veto)
    monkeypatch.setattr(hw, "detect_git_commit", lambda: {"commit": "f" * 40, "dirty": True})
    data = tmp_path / "Daten ü"
    find_git_root = hw.find_git_root

    def isolated_git_root(path):
        # Unterstützt auch TEMP unter .local. Marker innerhalb der Fixture bleiben wirksam.
        root = find_git_root(path)
        return root if root is not None and root.is_relative_to(tmp_path) else None

    monkeypatch.setattr(hw, "find_git_root", isolated_git_root)

    def run(*answers):
        replies = iter(answers)
        return hw.main(["--data-dir", str(data)], ask=lambda _: next(replies),
                       clock=clock, sleep=lambda delay: now.__setitem__(0, now[0] + delay))

    return SimpleNamespace(rig=rig, run=run, data=data, identifications=identifications, veto=seen)


def read_session(fake):
    session, = (fake.data / "hw1").iterdir()
    metadata = json.loads((session / "session.json").read_text(encoding="utf-8"))
    attempts = [json.loads(line) for line in (session / "steps.jsonl").read_text(encoding="utf-8").splitlines()]
    hashes = {}
    for line in (session / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        hashes[name] = digest
    assert hashes == {
        p.relative_to(session).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in session.rglob("*") if p.is_file() and p.name != "SHA256SUMS"
    }
    assert {name for name in hashes if name.endswith(".png")} == {
        camera["file"] for attempt in attempts for sample in attempt["samples"]
        for camera in sample["cameras"].values()
    }
    return session, metadata, attempts


def test_enter_repeat_skip_metadata_and_summary(fake, capsys):
    assert fake.run("", "w", "", "", "s") == 0
    session, metadata, attempts = read_session(fake)
    assert fake.rig.started == fake.rig.stopped == 1
    assert fake.identifications == [{0, 1, 2}]
    assert len(fake.veto) == 2
    assert metadata["status"] == "complete"
    assert metadata["tool"]["git"]["commit"] == "f" * 40
    assert metadata["cameras"]["S15"]["device"] == 2
    assert [(a["step"], a["attempt"], a["status"]) for a in attempts] == [
        ("A1", 1, "complete"), ("A1", 2, "complete"), ("A2", 1, "skipped")
    ]
    a = attempts[0]
    assert a["labels"] == {"board": "leer", "zone": "–", "licht": "normal"}
    assert a["started_utc"] <= a["ended_utc"]
    assert a["veto"]["decision"] == "ok"
    assert a["statistics"]["S15"]["mean_bgr"] == [33, 33, 33]
    assert a["statistics"]["S15"]["brightness"] == pytest.approx(33)
    assert len(a["samples"]) == 5 and len(attempts[1]["samples"]) == 5
    assert len(list(session.rglob("*.png"))) == 30
    assert not attempts[2]["samples"]
    times = [sample["cameras"]["S15"]["t_mono_ns"] for sample in a["samples"]]
    assert np.diff(times).tolist() == [200_000_000] * 4
    first = a["samples"][0]["cameras"]
    assert len({entry["t_mono_ns"] for entry in first.values()}) == 3
    assert first["S15"]["t_mono_ns"] > a["started_mono_ns"]
    assert np.all(decode_png((session / first["S15"]["file"]).read_bytes()) == 33)
    assert hw.main(["summary", str(session)]) == 0
    out = capsys.readouterr().out
    assert "leer" in out and "15 Bilder" in out and "33.0" in out and "Veto: ok" in out
    assert out.count("\a") == 2


@pytest.mark.parametrize("limit", ["budget", "free"])
def test_storage_abort(fake, monkeypatch, capsys, limit):
    if limit == "budget":
        monkeypatch.setattr(hw, "MAX_BYTES", 1)
    else:
        monkeypatch.setattr(hw.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    assert fake.run("") == 1
    assert fake.rig.stopped == 1
    assert not fake.data.exists()
    assert "Speicher" in capsys.readouterr().err


def test_ctrl_c_inside_step_preserves_previous_step(fake, capsys):
    fake.rig.interrupt_at = 101.5
    assert fake.run("", "", "") == 130
    _, metadata, attempts = read_session(fake)
    assert metadata["status"] == "interrupted"
    assert fake.rig.stopped == 1
    assert [(a["status"], len(a["samples"])) for a in attempts] == [
        ("complete", 5), ("interrupted", 2)
    ]
    assert "Strg+C" in capsys.readouterr().err


FAKE_HW1 = '''
import sys
import time
from pathlib import Path
from tools import hw_sitzung as hw
from test_hw_sitzung import FakeRig
from localdarts_vision.cameras.identity import IdentityResult, IdentityStatus
from localdarts_vision.detection.object_veto import ObjectVetoResult

rig = FakeRig(time.monotonic)
data = Path(sys.argv[2] if sys.argv[1] == "--data-dir" else sys.argv[1])
stop = rig.stop
def stop_and_mark():
    stop()
    (data.parent / "released").touch()
rig.stop = stop_and_mark
hw.make_rig = lambda: rig
hw.load_inputs = lambda _: ({}, {}, {"name": "fake"})
hw.identify = lambda *_: IdentityResult(IdentityStatus.EINDEUTIG, {"S15": 2, "S16": 0, "S20": 1}, ())
hw.FRAME_SHAPE = (12, 16, 3)
hw.STEPS = tuple(hw.Step(s.number, s.prompt, duration, s.board, s.zone, s.licht)
                 for s, duration in zip(hw.STEPS, (1, 6)))
hw.evaluate_object_veto = lambda *_: ObjectVetoResult("ok", {})
hw.detect_git_commit = lambda: {"commit": "f" * 40, "dirty": False}
if sys.argv[1] == "--data-dir":
    init = hw.SampleWriter.__init__
    write = hw.SampleWriter._write
    writers = 0

    def count_writers(self, *args, **kwargs):
        global writers
        writers += 1
        self.slow = writers == 2
        init(self, *args, **kwargs)

    def delayed_write(self, *args, **kwargs):
        if self.slow:
            (data.parent / "writer-active").touch()
            time.sleep(8)
        return write(self, *args, **kwargs)

    hw.SampleWriter.__init__ = count_writers
    hw.SampleWriter._write = delayed_write
raise SystemExit(hw.main(["--data-dir", str(data)]))
'''


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console events")
@pytest.mark.parametrize("mode,event", [("prompt", "ctrl-c"), ("capture", "break")])
def test_real_console_interrupt_closes_session(tmp_path, mode, event):
    (tmp_path / "fake_hw1.py").write_text(FAKE_HW1, encoding="utf-8")
    result = runpy.run_path(str(Path(__file__).with_name("t5_console_probe.py")))["run_probe"](
        tmp_path, "hw1", event, mode,
    )
    assert result["exit"] == 130 and result["elapsed"] < 2, result
    assert result["released"], result
    assert result["before"] == result["after"]
    _, metadata, attempts = read_session(SimpleNamespace(data=tmp_path / "data"))
    assert metadata["status"] == "interrupted"
    assert metadata["reason"] == "Strg+C"
    assert [a["status"] for a in attempts] == (["complete"] if mode == "prompt"
                                                else ["complete", "interrupted"])


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console events")
def test_hw1_start_script_interrupt_waits_for_delayed_writer(tmp_path):
    (tmp_path / "fake_hw1.py").write_text(FAKE_HW1, encoding="utf-8")
    result = runpy.run_path(str(Path(__file__).with_name("t5_console_probe.py")))["run_probe"](
        tmp_path, "hw1-powershell", "ctrl-c", "capture",
    )
    assert result["released"] and result["active"] == 0, result
    assert 5 < result["elapsed"] < 13, result
    assert result["before"] == result["after"]
    _, metadata, attempts = read_session(SimpleNamespace(data=tmp_path / "data"))
    assert metadata["status"] == "interrupted" and metadata["reason"] == "Strg+C"
    assert [a["status"] for a in attempts] == ["complete", "interrupted"]


def test_ctrl_c_during_png_write_keeps_only_complete_sets(fake, monkeypatch):
    write = hw.write_bytes_atomic

    def interrupt_after_write(path, data, **kwargs):
        write(path, data, **kwargs)
        if path.parts[-2:] == ("S16", "000001.png"):
            raise KeyboardInterrupt

    monkeypatch.setattr(hw, "write_bytes_atomic", interrupt_after_write)
    assert fake.run("") == 130
    session, metadata, attempts = read_session(fake)
    assert metadata["status"] == "interrupted"
    assert attempts[0]["status"] == "interrupted" and attempts[0]["image_count"] == 3
    assert len(list(session.rglob("*.png"))) == 3


def test_ctrl_c_during_journal_commit_preserves_attempt(fake, monkeypatch):
    write = hw.write_bytes_atomic
    interrupted = False

    def interrupt_journal_once(path, data, **kwargs):
        nonlocal interrupted
        if path.name == "steps.jsonl" and not interrupted:
            interrupted = True
            raise KeyboardInterrupt
        write(path, data, **kwargs)

    monkeypatch.setattr(hw, "write_bytes_atomic", interrupt_journal_once)
    assert fake.run("") == 130
    _, metadata, attempts = read_session(fake)
    assert metadata["status"] == "interrupted"
    assert attempts[0]["status"] == "complete" and attempts[0]["image_count"] == 15


def test_dark_identical_frames_are_valid_for_hw1(fake, monkeypatch):
    ticks = iter([10.0, 10.03])
    monkeypatch.setattr(hw.time, "monotonic", lambda: next(ticks))
    health = hw.AcquisitionHealth()
    black = np.zeros(hw.FRAME_SHAPE, dtype=np.uint8)
    first = health.observe_detailed(black)
    second = health.observe_detailed(black)
    assert first.status is second.status is hw.FrameStatus.FRISCH
    assert first.content_at < second.content_at


@pytest.mark.parametrize("problem", ["missing", "unclear"])
def test_camera_abort(fake, monkeypatch, capsys, problem):
    if problem == "missing":
        fake.rig.missing = 2
    else:
        monkeypatch.setattr(hw, "identify", lambda *_: IdentityResult(IdentityStatus.MEHRDEUTIG, {}, ()))
    assert fake.run() == 1
    assert fake.rig.stopped == 1
    assert not fake.data.exists()
    assert ("Gerät 2" if problem == "missing" else "MEHRDEUTIG") in capsys.readouterr().err


def test_plan_only_with_all_original_steps(monkeypatch, tmp_path, capsys):
    def forbidden(*args):
        pytest.fail("Planmodus darf keine Kamera und keine Kalibrierung öffnen")

    monkeypatch.setattr(hw, "make_rig", forbidden)
    monkeypatch.setattr(hw, "load_inputs", forbidden)
    assert hw.main(["--plan-only", "--data-dir", str(tmp_path / "missing")]) == 0
    out = capsys.readouterr().out
    assert all(f"Schritt {i}/14" in out for i in range(1, 15))
    assert "alle 5 s" in out and "Raumlicht aus" in out
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("marker", ["file", "directory"])
def test_git_repo_data_root_rejected(fake, capsys, marker):
    git = fake.data.parent / ".git"
    git.touch() if marker == "file" else git.mkdir()
    assert fake.run() == 1
    assert "Git-Repository" in capsys.readouterr().err
    assert fake.rig.started == 0
    assert not fake.data.exists()


def test_slow_encoder_keeps_capture_cadence(fake, monkeypatch):
    encode = hw.encode_png
    workers = set()

    def slow_encode(frame, compression):
        if threading.current_thread() is not threading.main_thread():
            workers.add(threading.current_thread().name)
            time.sleep(0.25)
        return encode(frame, compression)

    monkeypatch.setattr(hw, "encode_png", slow_encode)
    assert fake.run("", "", "s") == 0
    _, _, attempts = read_session(fake)
    row = attempts[0]
    assert len(workers) == 2
    assert row["status"] == "complete" and row["missed_slots"] == 0
    assert [sample["index"] for sample in row["samples"]] == list(range(5))
    times = [sample["cameras"]["S15"]["t_mono_ns"] for sample in row["samples"]]
    assert np.diff(times).tolist() == [200_000_000] * 4


def gate_writers(monkeypatch, check_pending=None):
    ready = threading.Event()
    write = hw.SampleWriter._write
    finish = hw.SampleWriter.finish

    def gated(self, index, frames):
        assert ready.wait(3), "Test hat Schreiber nicht freigegeben"
        return write(self, index, frames)

    def release_and_finish(self):
        try:
            if check_pending:
                with self.condition:
                    check_pending(len(self.pending))
        finally:
            ready.set()
        return finish(self)

    monkeypatch.setattr(hw.SampleWriter, "_write", gated)
    monkeypatch.setattr(hw.SampleWriter, "finish", release_and_finish)


def test_full_queue_fails_step_but_keeps_accepted_sets(fake, monkeypatch, capsys):
    monkeypatch.setattr(hw, "QUEUE_SIZE", 1)
    gate_writers(monkeypatch)
    assert fake.run("", "", "s") == 1
    _, metadata, attempts = read_session(fake)
    assert metadata["status"] == "incomplete"
    row = attempts[0]
    assert row["status"] == "failed" and "Schreibwarteschlange voll" in row["error"]
    assert 1 <= len(row["samples"]) <= 3
    assert row["missed_slots"] == 0
    assert "Schreibwarteschlange voll" in capsys.readouterr().err


def test_interrupt_drains_a_nonempty_queue(fake, monkeypatch):
    pending = []
    gate_writers(monkeypatch, pending.append)
    fake.rig.interrupt_at = 100.75
    assert fake.run("") == 130
    session, metadata, attempts = read_session(fake)
    assert pending[0] > 0
    assert metadata["status"] == "interrupted"
    assert attempts[0]["status"] == "interrupted"
    assert [sample["index"] for sample in attempts[0]["samples"]] == [0, 1, 2, 3]
    assert not list(session.parent.glob(".hw1-satz-*"))


def test_interrupt_signal_during_drain(fake, monkeypatch):
    pending = []

    def interrupt(count):
        pending.append(count)
        signal.raise_signal(signal.SIGINT)

    gate_writers(monkeypatch, interrupt)
    assert fake.run("") == 130
    _, metadata, attempts = read_session(fake)
    assert pending[0] > 0
    assert metadata["status"] == "interrupted" and attempts[0]["status"] == "interrupted"
    assert attempts[0]["image_count"] == 15


@pytest.mark.parametrize("interrupted", [False, True])
def test_drain_timeout_leaves_session_closed_to_late_writers(fake, monkeypatch, interrupted):
    entered = threading.Event()
    release = threading.Event()
    done = threading.Event()
    write = hw.SampleWriter._write

    def stuck(self, index, frames):
        if index != 1:
            return write(self, index, frames)
        entered.set()
        release.wait(3)
        try:
            return write(self, index, frames)
        finally:
            done.set()

    monkeypatch.setattr(hw.SampleWriter, "_write", stuck)
    monkeypatch.setattr(hw, "DRAIN_TIMEOUT_S", 0.2)
    try:
        if interrupted:
            fake.rig.interrupt_at = 100.6
        assert fake.run("") == (130 if interrupted else 1)
        assert entered.is_set()
        session, metadata, attempts = read_session(fake)
        if interrupted:
            assert metadata["status"] == attempts[0]["status"] == "interrupted"
        else:
            assert metadata["status"] == "incomplete"
            assert attempts[0]["status"] == "failed" and "nicht geleert" in attempts[0]["error"]
        assert 1 not in {sample["index"] for sample in attempts[0]["samples"]}
    finally:
        release.set()
    assert done.wait(3)
    assert read_session(fake)[0] == session


def test_writer_error_preserves_other_sets(fake, monkeypatch):
    write = hw.write_bytes_atomic

    def fail_second_set(path, data, **kwargs):
        write(path, data, **kwargs)
        if path.parts[-2:] == ("S16", "000001.png"):
            raise OSError("Test-Schreibfehler")

    monkeypatch.setattr(hw, "write_bytes_atomic", fail_second_set)
    assert fake.run("", "", "s") == 1
    session, _, attempts = read_session(fake)
    row = attempts[0]
    assert row["status"] == "failed" and "Test-Schreibfehler" in row["error"]
    indices = [sample["index"] for sample in row["samples"]]
    assert indices[0] == 0 and 1 not in indices
    assert not list(session.parent.glob(".hw1-satz-*"))


@pytest.mark.parametrize("duration, first_status", [(1, "failed"), (2, "complete")])
def test_missed_slot_threshold_and_retry(fake, monkeypatch, duration, first_status):
    monkeypatch.setattr(hw, "STEPS", (replace(hw.STEPS[0], duration_s=duration),))
    fake.rig.gap = lambda now: 100.28 <= now < 100.41
    assert fake.run("", "w", "", "") == 0
    _, metadata, attempts = read_session(fake)
    first, second = attempts
    assert first["status"] == first_status
    assert first["missed_slots"] == 1 and first["missed_slot_times_ns"] == [100_200_000_000]
    assert [sample["index"] for sample in first["samples"]] == [0, *range(2, duration * hw.FPS)]
    assert second["status"] == "complete" and second["missed_slots"] == 0
    assert metadata["status"] == "complete"


def test_exact_storage_budget_admits_initial_plan_but_charges_repeat(fake, monkeypatch):
    monkeypatch.setattr(hw, "STEPS", hw.STEPS[:1])
    estimate_per_set = sum(
        round(len(hw.encode_png(np.full(hw.FRAME_SHAPE, 31 + device, dtype=np.uint8), hw.PNG_COMPRESSION)) * 1.25)
        + hw.BLOCK_RESERVE for device in hw.DEFAULT_DEVICES
    )
    expected = hw.METADATA_RESERVE + estimate_per_set * hw.FPS
    monkeypatch.setattr(hw, "MAX_BYTES", expected)
    assert fake.run("", "w", "", "s") == 0
    _, metadata, attempts = read_session(fake)
    assert metadata["storage_estimate_bytes"] == expected
    assert [row["status"] for row in attempts] == ["complete", "failed", "skipped"]
    assert "geschätzter zusätzlicher Bedarf" in attempts[1]["error"]
    assert attempts[1]["image_count"] == 0


@pytest.mark.parametrize("target, status, result", [(1, 0, "JA"), (1e9, 1, "NEIN")])
def test_bench_uses_pool_and_no_camera(tmp_path, monkeypatch, capsys, target, status, result):
    def forbidden(*_):
        pytest.fail("Benchmark darf keine Kamera und keine Kalibrierung öffnen")

    monkeypatch.setattr(hw, "make_rig", forbidden)
    monkeypatch.setattr(hw, "load_inputs", forbidden)
    monkeypatch.setattr(hw, "BENCH_SETS", 5)
    monkeypatch.setattr(hw, "BENCH_TARGET", target)
    image = tmp_path / "probe.png"
    image.write_bytes(hw.encode_png(np.zeros(hw.FRAME_SHAPE, dtype=np.uint8)))
    assert hw.main(["--bench", "--bench-image", str(image), "--data-dir", str(tmp_path)]) == status
    out = capsys.readouterr().out
    assert "Sätze/s" in out and f"): {result}" in out
    assert list(tmp_path.iterdir()) == [image]
