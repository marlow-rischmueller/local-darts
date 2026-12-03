"""F1: „Sicherung jetzt anlegen“ – POST /api/backups/now löst die bestehende Sicherungslogik aus (gleiche Platz-,
Nebendatei- und Prüfschritte wie der Timer, gleiche Rotation), nie parallel zu einem laufenden Sicherungslauf."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import shutil
from threading import Event
from types import SimpleNamespace

from localdarts.server.backups import Backups
from localdarts.storage import EventStore, backup
from test_server_backups import Clock, generation, generations, settings, start, wait_for  # noqa: F401
from test_server_support import SAME, dart, new_match, ok

NOW = "/api/backups/now"


def tmp_dirs(settings):
    return sorted((settings.data_dir.resolve() / "backups").glob("tmp-*"))


def test_manual_backup_creates_verified_generation_and_is_listed(settings):
    clock = Clock()
    with start(settings, clock) as client:
        initial = generation(settings)
        clock.now += timedelta(minutes=5)
        r = client.post(NOW, headers=SAME, json={})
        assert r.status_code == 201, r.text
        body = r.json()
        saved = settings.data_dir.resolve() / "backups" / body["name"]
        assert saved.is_dir() and saved != initial
        assert backup.verify_backup(saved).ok
        assert json.loads((saved / "manifest.json").read_bytes())["reason"] == "manual"
        assert body["reason"] == "manual" and body["status"] == "verified"
        assert (saved / "files/calibration/active/S15/board.json").read_text() == "S15"
        listing = client.get("/api/backups").json()["generations"]
        assert body["name"] in [g["name"] for g in listing]
        # Die Start-Sicherung belegt den Tagesplatz, die manuelle bleibt zusätzlich erhalten.
        assert generations(settings) == [initial, saved]
        assert client.get("/api/health").json()["backup_failed"] is False
        assert tmp_dirs(settings) == []
        # Ohne Sicherheitskopf (CSRF-Schutz wie alle schreibenden Endpunkte) keine Sicherung.
        assert client.post(NOW, json={}).status_code in (403, 400)
        # Die bestehende Liste bleibt nur lesend.
        assert client.post("/api/backups", headers=SAME, json={}).status_code == 405


def test_run_now_keeps_all_manual_backups_across_days(settings):
    clock = Clock()
    runner = Backups(settings, clock)
    EventStore(runner.database).close()
    saved = []

    for day in range(10):
        if day:
            clock.now += timedelta(days=1)
        saved.append(runner.run_now().path)
    saved.append(runner.run_now().path)  # auch bei exakter Zeitkollision

    assert generations(settings) == saved
    assert all(backup.verify_backup(path).ok for path in saved)
    assert [entry.reason for entry in backup.list_backups(runner.directory).valid] == ["manual"] * len(saved)


def test_manual_backup_refused_while_a_run_is_in_progress(settings, monkeypatch):
    started, release = Event(), Event()
    snapshot = backup._snapshot

    def slow(source, destination):
        started.set()
        assert release.wait(10)
        return snapshot(source, destination)

    monkeypatch.setattr(backup, "_snapshot", slow)
    with start(settings, Clock()) as client:
        assert started.wait(10)  # Start-Sicherung des Timers läuft
        try:
            r = client.post(NOW, headers=SAME, json={})
            assert r.status_code == 409, r.text
            assert r.json()["detail"] == "backup_running"
            assert "läuft" in r.json()["message"]
        finally:
            release.set()
        first = generation(settings)
        assert backup.verify_backup(first).ok
        assert generations(settings) == [first]  # die abgewiesene Anfrage hat nichts angelegt


def test_manual_backup_without_space_creates_nothing_and_game_keeps_running(settings, monkeypatch):
    clock = Clock()
    with start(settings, clock) as client:
        initial = generation(settings)
        mid = new_match(client, players=["Anna"])["match_id"]
        assert ok(dart(client, mid, "T20"))["scores"] == {"Anna": 441}
        monkeypatch.setattr(shutil, "disk_usage", lambda path: SimpleNamespace(free=1000))
        clock.now += timedelta(minutes=5)
        r = client.post(NOW, headers=SAME, json={})
        assert r.status_code == 507, r.text
        assert r.json()["detail"] == "backup_no_space"
        assert str(settings.data_root) not in r.text  # keine Pfade in der Antwort
        assert generations(settings) == [initial]
        assert tmp_dirs(settings) == []
        assert client.get("/api/health").json()["backup_failed"] is True
        assert ok(dart(client, mid, "S20"))["scores"] == {"Anna": 421}
        monkeypatch.undo()
        clock.now += timedelta(minutes=1)
        r = client.post(NOW, headers=SAME, json={})
        assert r.status_code == 201, r.text
        assert client.get("/api/health").json()["backup_failed"] is False


def test_manual_backup_during_running_game_does_not_interrupt_it(settings, monkeypatch):
    clock = Clock()
    started, release = Event(), Event()
    snapshot = backup._snapshot

    def slow(source, destination):
        if clock.now.minute == 5:
            started.set()
            assert release.wait(10)
        return snapshot(source, destination)

    monkeypatch.setattr(backup, "_snapshot", slow)
    with start(settings, clock) as client:
        generation(settings)
        mid = new_match(client, players=["Anna", "Ben"])["match_id"]
        assert ok(dart(client, mid, "T20"))["scores"]["Anna"] == 441
        clock.now += timedelta(minutes=5)
        with ThreadPoolExecutor(max_workers=1) as executor:
            running = executor.submit(client.post, NOW, headers=SAME, json={})
            assert started.wait(10)
            try:
                # Während die Sicherung läuft, wird weiter gebucht.
                assert ok(dart(client, mid, "S20"))["scores"]["Anna"] == 421
            finally:
                release.set()
            r = running.result(timeout=20)
        assert r.status_code == 201, r.text
        state = client.get(f"/api/matches/{mid}").json()
        assert state["status"] == "LAEUFT"
        assert state["scores"]["Anna"] == 421
        saved = settings.data_dir.resolve() / "backups" / r.json()["name"]
        assert backup.verify_backup(saved).ok
        assert ok(dart(client, mid, "S1"))["scores"]["Anna"] == 420
