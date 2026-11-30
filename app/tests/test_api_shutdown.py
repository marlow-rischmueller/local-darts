"""Shutdown over HTTP with a simulated worker and a real server process."""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

from test_server_shutdown import FAKE_WORKER
from test_ui_flows import SRC, call, free_port


def test_shutdown_is_protected_drains_worker_and_preserves_play(tmp_path):
    worker = tmp_path / "fake_worker.py"
    worker.write_text(FAKE_WORKER, encoding="utf-8")
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    args = [sys.executable, "-m", "localdarts.server",
            "--data-dir", str(tmp_path / "data"), "--port", str(port)]
    worker_args = [f"--live-worker-arg={part}" for part in
                   (sys._base_executable, worker, tmp_path, "slow-worker")]

    def launch(extra):
        return subprocess.Popen(args + extra, env={**os.environ, "PYTHONPATH": str(SRC)},
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def wait_ready(proc):
        for _ in range(100):
            assert proc.poll() is None
            try:
                call(base, "GET", "/api/health")
                return
            except OSError:
                time.sleep(0.1)
        pytest.fail("Server startet nicht")

    proc = launch(worker_args)
    try:
        wait_ready(proc)
        for headers in (
            {"Content-Type": "application/json"},
            {"Content-Type": "application/json", "Origin": "http://example.test", "X-LocalDarts": "1"},
            {"Content-Type": "text/plain", "X-LocalDarts": "1"},
            {"Content-Type": "application/json", "Host": "example.test", "X-LocalDarts": "1"},
        ):
            request = urllib.request.Request(base + "/api/shutdown", b"{}", headers, method="POST")
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request, timeout=5)
            assert error.value.code == 403
            assert proc.poll() is None

        match = call(base, "POST", "/api/matches", {"players": ["Anna"], "start_score": 501})
        path = f"/api/matches/{match['match_id']}"
        call(base, "POST", path + "/commands", {
            "type": "record_dart", "command_id": "dart-1", "visit_id": match["current_visit_id"],
            "segment": "T20", "source": "MANUELL",
        })
        assert not (tmp_path / "released").exists()
        assert call(base, "POST", "/api/shutdown", {}) == {"status": "shutting_down"}
        assert not (tmp_path / "released").exists()
        assert proc.wait(5) == 130
        assert (tmp_path / "stop").exists() and (tmp_path / "released").exists()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(5)

    proc = launch([])
    try:
        wait_ready(proc)
        assert any(m["match_id"] == match["match_id"]
                   for m in call(base, "GET", "/api/matches?unfinished=true")["matches"])
        call(base, "POST", path + "/resume", {})
        restored = call(base, "GET", path)
        assert restored["scores"] == {"Anna": 441}
        assert restored["current_visit_id"] == match["current_visit_id"]
        assert restored["status"] == "LAEUFT"
        request = urllib.request.Request(base + "/api/shutdown", b"{}", {
            "Content-Type": "application/json", "Origin": base,
        }, method="POST")
        with urllib.request.urlopen(request, timeout=5) as response:
            assert json.load(response)["status"] == "shutting_down"
        assert proc.wait(5) == 130
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(5)
