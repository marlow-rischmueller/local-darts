"""P1.2c: Snapshot-HTTP und Standby-Status mit einem Fake-Worker."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from time import monotonic

from test_live_bridge import Spawner, _app, _server_line, wait_for
from test_server_support import OWN_ORIGIN, SAME, WS_BASE, get_state, make_client, new_match, seed_legacy_match, wait_for_export


URL = "/api/live/snapshot"
CAMERAS = {"S15": {"status": "FRISCH", "at": 1_800_000_000.0, "jpeg": "/9j/2Q==", "reason": None},
           "S16": {"status": "FRISCH", "at": 1_800_000_000.0, "jpeg": "/9j/2Q==", "reason": None},
           "S20": {"status": "AUSGEFALLEN", "at": None, "jpeg": None, "reason": "Kamera ausgefallen"}}


def requests(proc):
    return [message for message in proc.sent if message["type"] == "snapshot"]


def reply(bridge, proc, request_id, cameras=CAMERAS):
    _server_line(bridge, proc, {"type": "snapshot", "request_id": request_id, "cameras": cameras})


def data_files(root):
    files = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path == root / "server.lock":
            # Windows verweigert den Lesezugriff auf das gesperrte Byte der leeren Datei.
            info = path.stat()
            assert info.st_size == 0
            files[path.relative_to(root)] = (info.st_ino, info.st_size, info.st_mtime_ns)
        else:
            files[path.relative_to(root)] = path.read_bytes()
    return files


def test_snapshot_is_shared_and_never_saved_or_broadcast(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client, ThreadPoolExecutor(max_workers=3) as pool:
        mid = new_match(client)["match_id"]
        wait_for(lambda: spawner.procs, what="Fake-Worker")
        proc = spawner.procs[0]
        proc.binding()
        wait_for_export(client, mid, "report")
        wait_for_export(client, mid, "confirmation", None)
        wait_for(lambda: any(entry["status"] == "verified"
                             for entry in client.get("/api/backups").json()["generations"]),
                 what="veröffentlichte Start-Sicherung")
        state, files = get_state(client, mid), data_files(tmp_path)
        assert files
        start = Barrier(4)

        def get_snapshot():
            start.wait(timeout=3)
            return client.get(URL)

        futures = [pool.submit(get_snapshot) for _ in range(3)]
        start.wait(timeout=3)
        wait_for(lambda: all(future.running() or future.done() for future in futures), what="gleichzeitige HTTP-Anfragen")
        wait_for(lambda: requests(proc) or all(future.done() for future in futures), what="Snapshot-Kommando")
        assert requests(proc), [future.result(timeout=3).status_code for future in futures]
        command, = requests(proc)
        assert command == {"type": "snapshot", "request_id": command["request_id"]}
        assert isinstance(command["request_id"], str) and command["request_id"]
        reply(bridge, proc, "fremde-id", {})
        assert all(not future.done() for future in futures)
        reply(bridge, proc, command["request_id"])
        for future in futures:
            result = future.result(timeout=3)
            assert result.status_code == 200 and result.headers["Cache-Control"] == "no-store"
            assert result.json() == {"available": True, "cameras": CAMERAS}
        assert requests(proc) == [command]
        assert "jpeg" not in client.get("/api/live").text
        assert get_state(client, mid) == state and data_files(tmp_path) == files


def test_snapshot_times_out_and_drops_an_old_reply(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        wait_for(lambda: spawner.procs, what="Fake-Worker")
        proc = spawner.procs[0]  # Anfrage auch ohne gebundenes Match
        started = monotonic()
        first = client.get(URL)
        elapsed = monotonic() - started
        assert first.status_code == 200 and first.json()["available"] is False and first.json()["reason"]
        assert 1.9 <= elapsed < 2.5, elapsed
        old, = requests(proc)
        next_call = pool.submit(client.get, URL)
        wait_for(lambda: len(requests(proc)) == 2, what="zweite Snapshot-Anfrage")
        new = requests(proc)[-1]
        assert new["request_id"] != old["request_id"]
        reply(app.state.live, proc, old["request_id"], {})
        assert not next_call.done()
        reply(app.state.live, proc, new["request_id"])
        assert next_call.result(timeout=3).json() == {"available": True, "cameras": CAMERAS}


def test_snapshot_without_worker_is_unavailable_and_uses_live_security(tmp_path):
    app = _app(tmp_path, Spawner(), worker=None)
    with make_client(app) as client:
        response = client.get(URL)
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        assert response.json()["available"] is False and response.json()["reason"]
        assert client.get(URL, headers={"Host": "fremder-host"}).status_code == 403
        assert client.get("/api/live").json()["standby"] is False


def test_snapshot_during_worker_cleanup_is_immediately_unavailable(tmp_path, monkeypatch):
    from localdarts.live import bridge as bridge_module

    draining, release = Event(), Event()
    fallback_calls = []
    monkeypatch.setattr(bridge_module, "_kill_without_job", lambda proc, *_: fallback_calls.append(proc))

    class DelayedStderr:
        def join(self, timeout):
            draining.set()
            release.wait(5)

    spawner = Spawner()
    app = _app(tmp_path, spawner)
    live = app.state.live
    with make_client(app) as client:
        wait_for(lambda: live.status()["running"], what="Fake-Worker")
        proc = spawner.procs[0]
        proc._localdarts_job_failed = True
        live._run.stderr_thread = DelayedStderr()
        proc.end()
        try:
            assert draining.wait(2)
            fallback_calls.clear()
            started = monotonic()
            response = client.get(URL)
            assert response.json() == {"available": False, "reason": "Kein Live-Worker verfügbar."}
            assert monotonic() - started < 1
            assert client.get("/api/live").json()["running"] is False
            live.kill_worker_without_job()
            assert fallback_calls == [proc]
            assert not requests(proc)
        finally:
            release.set()


def test_standby_is_a_boolean_in_initial_and_updated_http_and_websocket_status(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client:
        assert client.get("/api/live").json()["standby"] is True
        mid = new_match(client)["match_id"]
        assert client.get("/api/live").json()["standby"] is False
        with client.websocket_connect(f"{WS_BASE}/ws/matches/{mid}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["type"] == "state"
            initial = ws.receive_json()
            assert initial["type"] == "live" and initial["live"]["standby"] is False
            assert bridge.detach(mid)
            update = ws.receive_json()
            assert update["type"] == "live" and update["live"]["standby"] is True
            assert client.get("/api/live").json()["standby"] is True


def test_camera_outage_in_standby_reaches_an_open_match_view(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        mid = new_match(client)["match_id"]
        wait_for(lambda: spawner.procs, what="Fake-Worker")
        proc = spawner.procs[0]
        proc.binding()
        with client.websocket_connect(f"{WS_BASE}/ws/matches/{mid}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["type"] == "state"
            assert ws.receive_json()["type"] == "live"
            assert bridge.detach(mid)
            wait_for(lambda: any(message["type"] == "standby" for message in proc.sent), what="Standby")
            assert ws.receive_json()["live"]["standby"] is True
            standby = next(message for message in proc.sent if message["type"] == "standby")
            cameras = {"S20": {"status": "AUSGEFALLEN", "fps": 0.0}}
            _server_line(bridge, proc, {"type": "status", "binding": standby["binding"],
                                       "ready": False, "cameras": cameras})
            assert client.get("/api/live").json()["cameras"] == cameras
            update = pool.submit(ws.receive_json).result(timeout=1)
            assert update["type"] == "live" and update["live"]["standby"] is True
            assert update["live"]["cameras"] == cameras


def test_standby_broadcast_contains_only_camera_and_worker_status(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        mid = new_match(client)["match_id"]
        wait_for(lambda: spawner.procs, what="Fake-Worker")
        proc = spawner.procs[0]
        proc.binding()
        bridge._publish_status(last_detection={"match_id": mid, "visit_id": "v0001"},
                               reference_recapture={"state": "failed", "match_id": mid, "visit_id": "v0001"})
        with client.websocket_connect(f"{WS_BASE}/ws/matches/{mid}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["type"] == "state"
            initial = ws.receive_json()["live"]
            assert initial["last_detection"]["match_id"] == initial["reference_recapture"]["match_id"] == mid
            assert bridge.detach(mid)
            detached = ws.receive_json()["live"]
            standby_fields = {"enabled", "running", "ready", "standby", "reason", "cameras", "calibration",
                 "calibration_job", "previous_calibration_dir", "metrics", "server_metrics"}
            wait_for(lambda: any(message["type"] == "standby" for message in proc.sent), what="Standby")
            standby = next(message for message in proc.sent if message["type"] == "standby")
            cameras = {"S20": {"status": "AUSGEFALLEN", "fps": 0.0}}
            _server_line(bridge, proc, {"type": "status", "binding": standby["binding"],
                                       "ready": False, "cameras": cameras})
            update = pool.submit(ws.receive_json).result(timeout=1)["live"]
            assert set(update) == standby_fields and update["cameras"] == cameras
            assert update["standby"] is True and update["ready"] is False
            assert set(detached) == standby_fields and detached["standby"] is True


def test_direct_match_switch_notifies_previous_match_without_new_match_data(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        new = seed_legacy_match(client, "new", ("Anna", "Ben"))
        assert client.post(f"/api/matches/{new}/resume", json={}, headers=SAME).status_code == 200
        old = seed_legacy_match(client, "old", ("Anna", "Ben"))
        assert client.post(f"/api/matches/{old}/resume", json={}, headers=SAME).status_code == 200
        wait_for(lambda: spawner.procs, what="Fake-Worker")
        proc = spawner.procs[0]
        wait_for(lambda: proc.bindings() and proc.bindings()[-1]["context"]["match_id"] == old,
                 what="Bindung an das bisherige Spiel")
        old_binding = proc.binding()
        bridge._publish_status(last_detection={"match_id": old, "visit_id": "v0001"},
                               reference_recapture={"state": "failed", "match_id": old, "visit_id": "v0001"})
        with (client.websocket_connect(f"{WS_BASE}/ws/matches/{old}", headers=OWN_ORIGIN) as old_ws,
              client.websocket_connect(f"{WS_BASE}/ws/matches/{new}", headers=OWN_ORIGIN) as new_ws):
            assert old_ws.receive_json()["type"] == new_ws.receive_json()["type"] == "state"
            initial = old_ws.receive_json()["live"]
            assert initial["attached_match"] == old
            assert initial["last_detection"]["match_id"] == initial["reference_recapture"]["match_id"] == old
            assert "last_detection" not in new_ws.receive_json()["live"]
            assert bridge.attach(new)
            update = pool.submit(old_ws.receive_json).result(timeout=1)
            assert update["type"] == "live"
            assert set(update["live"]) == {"enabled", "running", "ready", "standby", "reason", "cameras", "calibration",
                 "calibration_job", "previous_calibration_dir", "metrics", "server_metrics"}
            assert update["live"]["standby"] is False
            update = pool.submit(new_ws.receive_json).result(timeout=1)
            assert update["type"] == "live" and update["live"]["attached_match"] == new
            assert update["live"]["last_detection"] is None and update["live"]["reference_recapture"] is None
            _server_line(bridge, proc, {"type": "dart", "binding": old_binding, "seq": 1, "quality": "KEIN_TREFFER"})
            assert client.get("/api/live").json()["last_detection"] is None


def test_leaving_standby_updates_another_open_match_view_without_match_data(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        new = seed_legacy_match(client, "new", ("Anna", "Ben"))
        assert client.post(f"/api/matches/{new}/resume", json={}, headers=SAME).status_code == 200
        old = seed_legacy_match(client, "old", ("Anna", "Ben"))
        assert client.post(f"/api/matches/{old}/resume", json={}, headers=SAME).status_code == 200
        wait_for(lambda: spawner.procs, what="Fake-Worker")
        proc = spawner.procs[0]
        proc.binding()
        with (client.websocket_connect(f"{WS_BASE}/ws/matches/{old}", headers=OWN_ORIGIN) as old_ws,
              client.websocket_connect(f"{WS_BASE}/ws/matches/{new}", headers=OWN_ORIGIN) as new_ws):
            assert old_ws.receive_json()["type"] == new_ws.receive_json()["type"] == "state"
            assert old_ws.receive_json()["live"]["attached_match"] == old
            assert new_ws.receive_json()["live"]["standby"] is False
            assert bridge.detach(old)
            assert old_ws.receive_json()["live"]["standby"] is True
            wait_for(lambda: any(m["type"] == "standby" for m in proc.sent), what="Standby")
            standby = next(m for m in proc.sent if m["type"] == "standby")
            cameras = {"S20": {"status": "AUSGEFALLEN", "fps": 0.0}}
            _server_line(bridge, proc, {"type": "status", "binding": standby["binding"],
                                       "ready": False, "reason": "Kamera ausgefallen", "cameras": cameras})
            old_standby = old_ws.receive_json()["live"]
            assert set(old_standby) == {"enabled", "running", "ready", "standby", "reason", "cameras", "calibration",
                 "calibration_job", "previous_calibration_dir", "metrics", "server_metrics"}
            assert old_standby["standby"] is True and old_standby["cameras"] == cameras
            assert old_standby["reason"] == "Kamera ausgefallen"
            assert new_ws.receive_json()["live"] == old_standby

            assert bridge.attach(new)
            new_update = pool.submit(new_ws.receive_json).result(timeout=1)
            assert new_update["type"] == "live" and new_update["live"]["attached_match"] == new
            assert new_update["live"]["standby"] is False and new_update["live"]["cameras"] == cameras
            assert new_update["live"]["last_detection"] is None and new_update["live"]["reference_recapture"] is None
            old_update = pool.submit(old_ws.receive_json).result(timeout=1)
            assert old_update == {"type": "live", "live": {**old_standby, "standby": False,
                                                             "reason": "", "cameras": {}}}


def test_source_start_error_in_standby_reaches_an_open_match_view(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        mid = new_match(client)["match_id"]
        wait_for(lambda: spawner.procs, what="Fake-Worker")
        proc = spawner.procs[0]
        proc.binding()
        with client.websocket_connect(f"{WS_BASE}/ws/matches/{mid}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["type"] == "state"
            assert ws.receive_json()["type"] == "live"
            assert bridge.detach(mid)
            assert ws.receive_json()["live"]["reason"] == "kein Spiel"
            wait_for(lambda: any(m["type"] == "standby" for m in proc.sent), what="Standby")
            binding = proc.sent[-1]["binding"]
            _server_line(bridge, proc, {"type": "error", "code": "quelle_start", "binding": binding - 1,
                                       "message": "Anschluss fehlt"})
            reason = "Bildquelle nicht startbar: Anschluss fehlt"
            assert client.get("/api/live").json()["reason"] == reason
            update = pool.submit(ws.receive_json).result(timeout=1)["live"]
            assert update["running"] and update["standby"] and update["reason"] == reason
            for status_reason in (reason, "kein Spiel"):
                _server_line(bridge, proc, {"type": "status", "binding": binding, "ready": False,
                                           "reason": status_reason, "cameras": {}})
                assert client.get("/api/live").json()["reason"] == reason


def test_snapshot_busy_reply_reaches_http_without_waiting_for_timeout(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        wait_for(lambda: spawner.procs, what="Fake-Worker")
        proc = spawner.procs[0]
        pending = pool.submit(client.get, URL)
        wait_for(lambda: requests(proc), what="Snapshot-Kommando")
        command, = requests(proc)
        _server_line(app.state.live, proc, {**command, "available": False, "reason": "Snapshot läuft bereits."})
        assert pending.result(timeout=1).json() == {"available": False, "reason": "Snapshot läuft bereits."}
