from __future__ import annotations

import hashlib
import json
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

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def read_consistent(self):
        if self.clock() >= self.interrupt_at:
            raise KeyboardInterrupt
        return {
            device: {
                "frame": None if device == self.missing else (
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
    assert metadata["status"] == "incomplete"
    assert fake.rig.stopped == 1
    assert [(a["status"], len(a["samples"])) for a in attempts] == [
        ("complete", 5), ("interrupted", 2)
    ]
    assert "Strg+C" in capsys.readouterr().err


def test_ctrl_c_during_png_write_keeps_only_complete_sets(fake, monkeypatch):
    write = hw.write_bytes_atomic

    def interrupt_after_write(path, data, **kwargs):
        write(path, data, **kwargs)
        if path.parts[-2:] == ("S16", "000001.png"):
            raise KeyboardInterrupt

    monkeypatch.setattr(hw, "write_bytes_atomic", interrupt_after_write)
    assert fake.run("") == 130
    session, metadata, attempts = read_session(fake)
    assert metadata["status"] == "incomplete"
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
    assert metadata["status"] == "incomplete"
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
