from types import SimpleNamespace

from localdarts.live import LiveBridge
from localdarts.server import Settings, create_app
from test_live_bridge import Spawner, wait_for
from test_server_support import OWN_ORIGIN, WS_BASE, make_client, new_match


def test_metrics_only_update_waits_for_next_live_broadcast():
    sent = []
    bridge = LiveBridge(None, lambda _: None, lambda: 0.0,
                        on_change=lambda kind, _: sent.append((kind, bridge.status()["metrics"])))
    sample = {"cpu_percent": 10.0, "rss_mb": None, "cameras": {}}
    bridge._publish_status(reason="Warten", metrics=sample)
    assert sent == [("live", sample)]

    updated = {**sample, "cpu_percent": 20.0}
    bridge._publish_status(reason="Warten", metrics=updated)
    assert bridge.status()["metrics"] == updated
    assert sent == [("live", sample)]

    bridge._publish_status(reason="Kamera ausgefallen")
    assert sent == [("live", sample), ("live", updated)]


def test_live_api_retains_worker_sample_between_status_lines(tmp_path):
    spawn = Spawner()
    app = create_app(Settings(data_dir=tmp_path, live_worker=["fake-worker"]), live_spawn=spawn)
    with make_client(app) as client:
        wait_for(lambda: spawn.procs, what="Fake-Worker gestartet")
        proc = spawn.procs[-1]
        proc.feed({"type": "hello", "protocol": 1, "worker": "test"})
        match_id = new_match(client, players=["A"])["match_id"]
        first = {"type": "status", "ready": False, "reason": "Test", "binding": proc.binding(),
                 "cameras": {"A": {"status": "FRISCH", "fps": 29.9}}}
        metrics = {"cpu_percent": None, "rss_mb": 45.0, "cameras": {"A": {"dropouts": 2}}}
        proc.feed({**first, "metrics": metrics})

        def status():
            response = client.get("/api/live")
            assert response.status_code == 200
            return response.json()

        wait_for(lambda: status().get("metrics") == metrics, what="Worker-Messwerte in /api/live")
        with client.websocket_connect(f"{WS_BASE}/ws/matches/{match_id}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["type"] == "state"
            message = ws.receive_json()
            assert message["type"] == "live"
            assert message["live"]["metrics"] == metrics
            assert set(message["live"]["server_metrics"]) == {"cpu_percent", "rss_mb"}
        next_cameras = {"A": {"status": "AUSGEFALLEN", "fps": 0.0}}
        proc.feed({**first, "cameras": next_cameras})
        wait_for(lambda: status()["cameras"] == next_cameras, what="Kamerastatus ohne neuen Messwert")
        assert status()["metrics"] == metrics
        server = status()["server_metrics"]
        assert set(server) == {"cpu_percent", "rss_mb"}
        assert all(value is None or value >= 0 for value in server.values())


def test_failed_windows_memory_query_yields_null_and_cpu_stays_independent(monkeypatch):
    from localdarts import process_metrics

    times = iter((0, 10))

    def unavailable_dll(*_args, **_kwargs):
        raise OSError("PSAPI nicht verfügbar")

    monkeypatch.setattr(process_metrics, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(process_metrics.ctypes, "WinDLL", unavailable_dll, raising=False)
    monkeypatch.setattr(process_metrics, "os", SimpleNamespace(
        times=lambda: SimpleNamespace(user=next(times), system=0), cpu_count=lambda: None))
    sampler = process_metrics.ProcessMetrics()
    assert sampler.sample(10) == {"cpu_percent": None, "rss_mb": None}
    assert sampler.sample(10.5) is None
    assert sampler.sample(11) == {"cpu_percent": 100, "rss_mb": None}
