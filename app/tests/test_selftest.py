"""Start-Systemcheck mit dem vorhandenen Worker-Stummel und simuliertem Speicherplatz."""

from datetime import datetime, timedelta
import shutil
import time
from types import SimpleNamespace

import pytest

from localdarts.server import Settings, create_app
from localdarts.server.backups import Backups
from localdarts.storage import backup
from test_live_bridge import Spawner, wait_for
from test_server_support import SAME, make_client

GB = 1_000_000_000
NOW = datetime(2026, 12, 4, 12)
CAMS = {cid: {"status": "FRISCH", "fps": 15} for cid in ("S15", "S16", "S20")}
CAL = {"dir": "aktiv", "sha256": "a" * 64, "cameras": dict.fromkeys(CAMS, {})}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / "stamm"
    root.mkdir()
    monkeypatch.setenv("LOCALDARTS_DATA_DIR", str(root))
    volume = SimpleNamespace(free=5 * GB, path=None)

    def usage(path):
        volume.path = path
        if volume.free is None:
            raise OSError("Datenträger nicht verfügbar")
        return volume

    monkeypatch.setattr(shutil, "disk_usage", usage)
    monkeypatch.setattr(Backups, "start", lambda *_: None)
    return root, volume


def checks(client):
    response = client.get("/api/selftest")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return response.json()["checks"]


@pytest.mark.parametrize(("free", "tone"), [
    (5 * GB, "ok"), (5 * GB - 1, "warn"), (GB, "warn"), (GB - 1, "bad"), (None, "warn"),
])
def test_disk_thresholds_and_manual_mode(tmp_path, setup, free, tone):
    root, volume = setup
    volume.free = free
    with make_client(create_app(Settings(tmp_path / "server"))) as client:
        result = checks(client)
    assert volume.path == root
    assert result["storage"]["tone"] == tone
    assert result["cameras"] == {"tone": "neutral", "text": "Erkennung nicht gestartet."}
    assert result["calibration"]["tone"] == "neutral"
    assert result["backup"]["tone"] == "warn"
    assert result["database"]["tone"] == "ok"


@pytest.mark.parametrize(("cameras", "calibration", "camera_tone", "calibration_tone", "text"), [
    (CAMS, CAL, "ok", "ok", "3 von 3"),
    (CAMS, {**CAL, "drift_reason": "S20 · Drift 15.0 px überschreitet Grenze 12.0 px"}, "ok", "warn", "3 von 3"),
    ({**CAMS, "S15": {"status": "IDENTITAET_UNBESTAETIGT"}}, CAL, "warn", "ok", "nicht bestätigt"),
    ({**CAMS, "S15": {"status": "NICHT_FRISCH"}}, CAL, "warn", "ok", "kein aktuelles Bild"),
    ({**CAMS, "S15": {"status": "AUSGEFALLEN"}}, CAL, "bad", "ok", "ausgefallen"),
    ({cid: CAMS[cid] for cid in ("S16", "S20")}, CAL, "bad", "ok", "2 von 3"),
    ({"device_0": CAMS["S15"], "S16": CAMS["S16"], "S20": CAMS["S20"]}, CAL, "warn", "ok", "nicht bestätigt"),
    ({}, {"error": "Kalibrierdatei fehlt"}, "neutral", "bad", "nicht gestartet"),
])
def test_camera_and_calibration_from_existing_worker_status(
    tmp_path, setup, cameras, calibration, camera_tone, calibration_tone, text,
):
    spawner = Spawner()
    app = create_app(Settings(tmp_path, live_worker=["fake"]), live_spawn=spawner)
    with make_client(app) as client:
        wait_for(lambda: spawner.procs)
        proc = spawner.procs[0]
        proc.feed({"type": "hello", "protocol": 1, "worker": "test"})
        proc.feed({"type": "status", "ready": False, "reason": "kein Spiel",
                   "cameras": cameras, "calibration": calibration})
        wait_for(lambda: client.get("/api/live").json()["calibration"] == calibration)
        wait_for(lambda: client.get("/api/live").json()["cameras"] == cameras)
        result = checks(client)
        assert len(spawner.procs) == 1
    assert result["cameras"]["tone"] == camera_tone
    assert text in result["cameras"]["text"]
    assert result["calibration"]["tone"] == calibration_tone
    if "drift_reason" in calibration:
        assert result["calibration"]["text"] == f"Kalibrierung prüfen empfohlen · {calibration['drift_reason']}"


def test_backup_age_threshold_and_explicit_disk_root(tmp_path, setup, monkeypatch):
    _, volume = setup
    now = NOW
    app = create_app(Settings(tmp_path / "server", data_root=tmp_path), backup_clock=lambda: now.timestamp())
    with make_client(app) as client:
        created = client.post("/api/backups/now", headers=SAME, json={})
        assert created.status_code == 201
        monkeypatch.setattr(backup, "list_backups", lambda *a, **k: pytest.fail("erneute Bestandsprüfung"))
        start = time.perf_counter()
        result = checks(client)
        assert time.perf_counter() - start < 0.2
        assert result["backup"]["tone"] == "ok"
        assert "04.12.2026" in result["backup"]["text"]
        assert volume.path == tmp_path
        now += timedelta(days=7)
        assert checks(client)["backup"]["tone"] == "ok"
        now += timedelta(seconds=1)
        assert checks(client)["backup"]["tone"] == "warn"
        assert "älter als 7 Tage" in checks(client)["backup"]["text"]


def test_existing_backup_and_database_failure_flags(tmp_path, setup, monkeypatch):
    _, volume = setup
    now = NOW
    app = create_app(Settings(tmp_path), backup_clock=lambda: now.timestamp())
    with make_client(app) as client:
        assert client.post("/api/backups/now", headers=SAME, json={}).status_code == 201
        now += timedelta(minutes=5)
        volume.free = 0
        assert client.post("/api/backups/now", headers=SAME, json={}).status_code == 507
        monkeypatch.setattr(app.state.matches, "write_failed", lambda: True)
        assert client.get("/api/health").json()["backup_failed"] is True
        result = checks(client)
        assert result["backup"]["tone"] == result["database"]["tone"] == "bad"
        assert "fehlgeschlagen" in result["backup"]["text"]
        assert "04.12.2026" in result["backup"]["text"]


def test_startup_uses_last_verified_backup_on_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=5 * GB))
    settings = Settings(tmp_path)
    with make_client(create_app(settings, backup_clock=NOW.timestamp)) as client:
        wait_for(lambda: client.get("/api/backups").json()["generations"])
    with make_client(create_app(settings, backup_clock=(NOW + timedelta(days=8)).timestamp)) as client:
        wait_for(lambda: (result := checks(client)["backup"])["tone"] == "warn"
                 and "älter als 7 Tage" in result["text"])
