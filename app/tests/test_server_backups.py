"""F3.4 mit synthetischen Daten und kontrollierter Uhr."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta
import errno
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Event
from time import monotonic, sleep

import pytest

from localdarts.storage import EventStore, backup
from test_server_support import SAME, dart, make_client, new_match, ok


class Clock:
    now = datetime(2026, 11, 28, 12)

    def __call__(self):
        return self.now.timestamp()


@pytest.fixture
def settings(tmp_path):
    from localdarts.server import Settings

    calibration = tmp_path / "calibration" / "active"
    for camera in ("S15", "S16"):
        (calibration / camera).mkdir(parents=True)
        (calibration / camera / "board.json").write_text(camera)
    (tmp_path / "server.json").write_text('{"example": true}')
    return Settings(tmp_path / "live501" / "app", data_root=tmp_path, calibration_dir=calibration)


def start(settings, clock, *, interval=3600):
    from localdarts.server import create_app

    return make_client(create_app(settings, clock=clock, backup_clock=clock, backup_interval=interval))


def wait_for(predicate):
    deadline = monotonic() + 10
    while not (result := predicate()):
        assert monotonic() < deadline, "Zustand nicht erreicht"
        sleep(0.015)
    return result


def generations(settings):
    return sorted((settings.data_root.resolve() / "backups").glob("backup-*"))


def generation(settings, count=1):
    return wait_for(lambda: paths if len(paths := generations(settings)) == count else None)[-1]


def test_startup_single_verified_generation_and_read_only_api(settings):
    capture = settings.data_root / "live501" / "captures" / "raw.png"
    capture.parent.mkdir(parents=True)
    capture.write_bytes(b"capture")
    for _ in range(2):
        with start(settings, Clock()) as client:
            saved = generation(settings)
            assert backup.verify_backup(saved).ok
            assert (saved / "files/calibration/active/S15/board.json").read_text() == "S15"
            assert (saved / "files/calibration/active/S16/board.json").read_text() == "S16"
            assert (saved / "files/server.json").read_text() == '{"example": true}'
            assert not list((saved / "files").rglob("*.png"))
            result = client.get("/api/backups")
            assert result.status_code == 200
            entries = result.json()["generations"]
            assert [(e["name"], e["status"], e["reason"]) for e in entries] == [
                (saved.name, "verified", "startup"),
            ]
            assert str(settings.data_root) not in repr(entries)
            restore_command = result.json()["restore_command"]
            assert f"--data-dir '{settings.data_dir}'" in restore_command
            assert f"--data-root '{settings.data_root}'" in restore_command
            assert client.post("/api/backups", headers=SAME, json={}).status_code == 405
    assert generations(settings) == [saved]


def test_timer_skips_same_day_and_unchanged_and_copies_committed_state(settings, monkeypatch):
    started, release, checked = Event(), Event(), Event()
    clock = Clock()
    snapshot, due = backup._snapshot, backup.due_daily_backup

    def observe_due(*args, **kwargs):
        result = due(*args, **kwargs)
        checked.set()
        return result

    def overlap(source, destination):
        if clock.now.day == 29:
            started.set()
            assert release.wait(10)
        return snapshot(source, destination)

    monkeypatch.setattr(backup, "due_daily_backup", observe_due)
    monkeypatch.setattr(backup, "_snapshot", overlap)
    with start(settings, clock, interval=0.08) as client:
        initial = generation(settings)
        clock.now += timedelta(days=1)
        checked.clear()
        assert checked.wait(10)
        assert generations(settings) == [initial]
        assert not started.is_set()
        match_id = new_match(client, players=["Anna"])["match_id"]
        ok(dart(client, match_id, "T20"))
        assert started.wait(10)
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                in_flight = executor.submit(dart, client, match_id, "S20")
                assert ok(in_flight.result(timeout=5))["scores"] == {"Anna": 421}
        finally:
            release.set()
        saved = generation(settings, 2)
        assert backup.verify_backup(saved).ok
        assert json.loads((saved / "manifest.json").read_bytes())["reason"] == "scheduled"
        copied_db = settings.data_root / "test-copy.db"
        shutil.copyfile(saved / backup.DB_NAME, copied_db)
        copied = EventStore(copied_db)
        try:
            actual = copied.load_events(match_id)
        finally:
            copied.close()
        live = client.app.state.matches.store.load_events(match_id)
        assert actual == live[:len(actual)]
        assert len(actual) >= 2
        assert len(live) == 3
        checked.clear()
        ok(dart(client, match_id, "S1"))
        assert checked.wait(10)
        assert generations(settings) == [initial, saved]
        clock.now += timedelta(days=1)
        assert backup.verify_backup(generation(settings, 3)).ok


def test_timer_sees_calibration_only_change(settings):
    clock = Clock()
    with start(settings, clock, interval=0.08):
        generation(settings)
        clock.now += timedelta(days=1)
        board = settings.calibration_dir / "S15" / "board.json"
        board.write_text("changed")
        saved = generation(settings, count=2)
    assert backup.verify_backup(saved).ok
    assert (saved / "files/calibration/active/S15/board.json").read_text() == "changed"


def test_disk_full_is_visible_and_next_success_clears_health(settings, monkeypatch):
    snapshot = backup._snapshot
    existing = settings.data_root / "backups" / "tmp-other-run"
    existing.mkdir(parents=True)
    (existing / "keep").write_bytes(b"other run")

    def disk_full(source, destination):
        destination.write_bytes(b"partial SQLite" * 4096)
        raise OSError(errno.ENOSPC, "simuliert")

    monkeypatch.setattr(backup, "_snapshot", disk_full)
    with start(settings, Clock(), interval=0.08) as client:
        wait_for(lambda: client.get("/api/health").json().get("backup_failed"))
        assert generations(settings) == []
        assert list(existing.parent.iterdir()) == [existing]
        assert (existing / "keep").read_bytes() == b"other run"
        assert not client.get("/api/backups").json()["generations"]
        match_id = new_match(client, players=["Anna"])["match_id"]
        assert ok(dart(client, match_id, "T20"))["scores"] == {"Anna": 441}
        monkeypatch.setattr(backup, "_snapshot", snapshot)
        assert backup.verify_backup(generation(settings)).ok
        wait_for(lambda: client.get("/api/health").json()["backup_failed"] is False)


def test_maintenance_removes_only_diagnostics_older_than_30_days(settings, caplog):
    clock = Clock()
    paths = {
        "expired": settings.data_root / "diagnostics" / "sub" / "expired.log",
        "edge": settings.data_root / "diagnostics" / "edge.log",
        "capture": settings.data_root / "live501" / "captures" / "raw.png",
        "calibration": settings.calibration_dir / "S15" / "board.json",
        "raw": settings.data_root / "datasets" / "raw.png",
    }
    for name, path in paths.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"old bytes")
        age = timedelta(days=30, seconds=0 if name == "edge" else 1)
        when = (clock.now - age).timestamp()
        os.utime(path, (when, when))
    with caplog.at_level("INFO"), start(settings, clock):
        wait_for(lambda: not paths["expired"].exists())
    assert "expired.log" in caplog.text
    assert paths["expired"].parent.is_dir()
    assert all(path.read_bytes() == b"old bytes" for name, path in paths.items() if name != "expired")


@pytest.mark.skipif(os.name != "nt", reason="Windows-Verzeichnis-Junction")
def test_diagnostics_junction_does_not_delete_capture(settings):
    clock = Clock()
    captures = settings.data_root / "live501" / "captures"
    captures.mkdir(parents=True)
    old = captures / "raw.png"
    old.write_bytes(b"capture")
    past = (clock.now - timedelta(days=40)).timestamp()
    os.utime(old, (past, past))
    diagnostics = settings.data_root / "diagnostics"
    diagnostics.mkdir()
    marker = diagnostics / "expired.log"
    marker.write_text("expired")
    os.utime(marker, (past, past))
    junction = diagnostics / "redirect"
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                             "& { param($link, $target) New-Item -ItemType Junction -Path $link -Target $target } "
                             f"'{junction}' '{captures}'"], capture_output=True, timeout=20)
    assert result.returncode == 0 and junction.is_junction(), result.stderr
    with start(settings, clock):
        wait_for(lambda: not marker.exists())
    assert old.read_bytes() == b"capture"


@pytest.mark.parametrize("protected", ["server", "calibration"])
def test_diagnostics_resolves_dotdot_before_protecting_active_files(settings, protected):
    clock = Clock()
    diagnostics = settings.data_root / "diagnostics"
    inside = diagnostics / protected
    inside.mkdir(parents=True)
    less_direct = settings.data_root / "missing" / ".."
    if protected == "server":
        settings = replace(settings, data_root=less_direct, data_dir=inside)
    else:
        settings = replace(settings, data_root=less_direct, calibration_dir=inside)
    keep = inside / "old.txt"
    keep.write_bytes(b"protected")
    past = (clock.now - timedelta(days=40)).timestamp()
    os.utime(keep, (past, past))
    with start(settings, clock):
        generation(settings)
    assert keep.read_bytes() == b"protected"


def test_api_and_rotation_use_saved_checks_after_restart(settings, monkeypatch):
    clock = Clock()
    with start(settings, clock):
        original = generation(settings)

    checked = []
    inspect = backup._inspect

    def count(path, *args, **kwargs):
        checked.append(path)
        return inspect(path, *args, **kwargs)

    monkeypatch.setattr(backup, "_inspect", count)
    with start(settings, clock, interval=0.08) as client:
        assert client.get("/api/backups").json()["generations"][0]["name"] == original.name
        mid = new_match(client, players=["Anna"])["match_id"]
        ok(dart(client, mid, "T20"))
        clock.now += timedelta(days=1)
        saved = generation(settings, 2)
        for _ in range(2):
            assert client.get("/api/backups").json()["generations"][0]["name"] == saved.name
    assert len(checked) == 1
    assert checked[0].name.startswith("tmp-")


def test_shutdown_cancels_verification_without_releasing_active_worker_lock(settings, monkeypatch):
    from localdarts.server import create_app
    from localdarts.server.data_dir_lock import DataDirInUseError, lock_data_dir
    from localdarts.server.shutdown import Shutdown

    reached, release = Event(), Event()
    inspect = backup._inspect

    def slow(path, *args, **kwargs):
        reached.set()
        assert release.wait(10)
        return inspect(path, *args, **kwargs)

    monkeypatch.setattr(backup, "_inspect", slow)
    shutdown = Shutdown()
    app = create_app(settings, shutdown=shutdown)
    try:
        with make_client(app):
            assert reached.wait(8)
            shutdown.request()
            stopped = monotonic()
        assert monotonic() - stopped < 2
        with pytest.raises(DataDirInUseError):
            lock_data_dir(settings.data_dir).close()
    finally:
        release.set()

    def available():
        try:
            lock_data_dir(settings.data_dir).close()
        except DataDirInUseError:
            return False
        return True

    wait_for(available)
    assert not list((settings.data_root / "backups").iterdir())


def test_offline_restore_refuses_active_lock_and_keeps_previous_state(settings):
    clock = Clock()
    args = [sys.executable, "-m", "localdarts.storage.restore", "--data-dir", str(settings.data_dir),
            "--data-root", str(settings.data_root), "--overwrite"]
    with start(settings, clock, interval=0.08) as client:
        original = generation(settings)
        match_id = new_match(client, players=["Anna"])["match_id"]
        ok(dart(client, match_id, "T20"))
        clock.now += timedelta(days=1)
        saved = generation(settings, 2)
        ok(dart(client, match_id, "S20"))
        source = str(Path(backup.__file__).resolve().parents[2])
        child_env = {**os.environ, "PYTHONPATH": source}
        result = subprocess.run([*args, str(saved)], capture_output=True, timeout=25, env=child_env)
        assert result.returncode != 0
        assert b"bereits verwendet" in result.stderr
        assert len(generations(settings)) == 2
    result = subprocess.run([*args, str(saved)], capture_output=True, timeout=25, env=child_env)
    assert result.returncode == 0, result.stderr
    assert (settings.data_dir / "files/calibration/active/S15/board.json").read_text() == "S15"
    previous, = [p for p in generations(settings) if p not in (original, saved)]
    assert json.loads((previous / "manifest.json").read_bytes())["reason"] == "pre-restore"
    assert backup.verify_backup(previous).ok
    with start(settings, clock) as client:
        assert client.get(f"/api/matches/{match_id}").json()["scores"] == {"Anna": 441}
    previous_db = settings.data_root / "previous.db"
    shutil.copyfile(previous / backup.DB_NAME, previous_db)
    store = EventStore(previous_db)
    try:
        assert store.load_match(match_id).state().scores == {"Anna": 421}
    finally:
        store.close()


def test_pre_update_uses_same_exclusive_lock_and_produces_protected_backup(settings):
    from localdarts.server.backups import create_pre_update_backup
    from localdarts.server.data_dir_lock import DataDirInUseError

    with start(settings, Clock()) as client:
        generation(settings)
        with pytest.raises(DataDirInUseError):
            create_pre_update_backup(settings)
        match_id = new_match(client, players=["Anna"])["match_id"]
        ok(dart(client, match_id, "T20"))
    result = create_pre_update_backup(settings)
    assert result.manifest["reason"] == "pre-update"
    assert backup.verify_backup(result.path).ok
    assert (result.path / "files/server.json").exists()
