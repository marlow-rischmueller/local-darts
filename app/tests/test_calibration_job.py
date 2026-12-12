"""F3.6b2, SIMULIERT: Kalibrieraufträge mit Fake-Worker und temporärer Datenbank."""
import pytest

from test_live_bridge import Spawner, _app, _client, changed_binding, env, wait_for  # noqa: F401
from test_reference_recapture import reference_timers  # noqa: F401
from test_server_support import EVIL_ORIGIN, SAME, new_match, seed_legacy_match


CAPTURE = "/api/calibration/capture"
ACTIVATE = "/api/calibration/activate"
OVERLAY = "/api/calibration/overlay"
OLD = "2026-11-06_abend"
NEW = "2026-11-30_123456"
QUALITY = {"ok": True, "normal_rms_mm": 0.62, "cv_rms_mm": 0.85, "reason": None}


def sent(proc, type_, job):
    wait_for(lambda: any(m["type"] == type_ and m["request_id"] == job["request_id"] for m in proc.sent))
    return next(m for m in proc.sent if m["type"] == type_ and m["request_id"] == job["request_id"])


def complete_fit(client, proc, directory):
    response = client.post(CAPTURE, json={"confirm_board_empty": True}, headers=SAME)
    assert response.status_code == 202
    job = response.json()
    sent(proc, "calibrate", job)
    proc.feed({"type": "calibration_result", "request_id": job["request_id"], "ok": True,
               "dir": directory, "cameras": {"S20": QUALITY}, "reason": None})
    wait_for(lambda: client.get("/api/live").json()["calibration_job"]["state"] == "done")


def test_capture_success_and_activation_keep_worker_protocol(env):
    env.start(attach=False)
    env.ready(ok=False, calibration={"dir": OLD, "sha256": "a" * 64})
    job = env.bridge.calibrate()
    assert job["state"] == "running"
    assert sent(env.proc, "calibrate", job) == {
        "type": "calibrate", "request_id": job["request_id"], "confirm_board_empty": True,
    }
    env.line({"type": "calibration_result", "request_id": job["request_id"],
              "ok": True, "dir": NEW, "cameras": {"S20": QUALITY}, "reason": None})
    assert env.bridge.status()["calibration_job"] == {
        "request_id": job["request_id"], "state": "done", "ok": True, "dir": NEW,
        "cameras": {"S20": QUALITY}, "reason": None,
    }
    assert env.bridge.status()["calibration"]["dir"] == OLD

    activation = env.bridge.activate_calibration(NEW)
    assert sent(env.proc, "activate_calibration", activation)["dir"] == NEW
    env.line({"type": "calibration_activated", "request_id": activation["request_id"],
              "ok": True, "dir": NEW, "reason": None})
    status = env.bridge.status()
    assert status["calibration_job"] == {
        "request_id": activation["request_id"], "state": "done", "ok": True, "dir": NEW,
        "cameras": {}, "reason": None,
    }
    assert status["previous_calibration_dir"] == OLD


def test_progress_tracks_only_the_current_capture(env):
    env.start(attach=False)
    job = env.bridge.calibrate()
    assert job["progress"]["phase"] == "capture"
    message = {"type": "calibration_progress", "request_id": "unrelated", "phase": "fit", "cameras": ["S20"]}
    env.line(message)
    assert env.bridge.status()["calibration_job"]["progress"]["phase"] == "capture"
    env.line({**message, "request_id": job["request_id"]})
    assert env.bridge.status()["calibration_job"]["progress"] == {"phase": "fit", "cameras": ["S20"]}
    env.line({"type": "calibration_result", "request_id": job["request_id"], "ok": False,
              "dir": None, "cameras": {}, "reason": "abgebrochen"})
    env.line({**message, "request_id": job["request_id"]})
    assert "progress" not in env.bridge.status()["calibration_job"]


def test_failed_fit_keeps_camera_values_and_reason(env):
    env.start(attach=False)
    job = env.bridge.calibrate()
    cameras = {"S20": {**QUALITY, "ok": False, "cv_rms_mm": 1.8, "reason": "Grenzwert überschritten"}}
    env.line({"type": "calibration_result", "request_id": job["request_id"],
              "ok": False, "dir": NEW, "cameras": cameras, "reason": "Fit fehlgeschlagen"})
    result = env.bridge.status()["calibration_job"]
    assert (result["state"], result["ok"], result["dir"], result["cameras"], result["reason"]) == (
        "failed", False, NEW, cameras, "Fit fehlgeschlagen",
    )


def test_calibration_timeout_ignores_late_and_wrong_type_replies(env, reference_timers):
    env.start(attach=False)
    first = env.bridge.calibrate()
    env.line({"type": "calibration_activated", "request_id": first["request_id"],
              "ok": True, "dir": NEW, "reason": None})
    assert env.bridge.status()["calibration_job"] == first
    reference_timers.advance(600.0)
    expired = env.bridge.status()["calibration_job"]
    assert expired["state"] == "failed" and expired["ok"] is False
    assert "Zeitüberschreitung" in expired["reason"]
    second = env.bridge.calibrate()
    env.line({"type": "calibration_result", "request_id": first["request_id"],
              "ok": True, "dir": NEW, "cameras": {"S20": QUALITY}, "reason": None})
    assert env.bridge.status()["calibration_job"] == second


def test_worker_exit_fails_calibration_before_restart(env, reference_timers):
    env.start(attach=False)
    fit = env.bridge.calibrate()
    env.line({"type": "calibration_result", "request_id": fit["request_id"],
              "ok": True, "dir": NEW, "cameras": {"S20": QUALITY}, "reason": None})
    job = env.bridge.activate_calibration(NEW)
    env.proc.end(1)
    wait_for(lambda: env.bridge.status()["calibration_job"]["state"] == "failed")
    result = env.bridge.status()["calibration_job"]
    assert result["request_id"] == job["request_id"] and "Worker" in result["reason"]
    assert reference_timers.created[-1].cancelled
    env.gate.release()
    wait_for(lambda: env.bridge.status()["run"] == 2 and env.bridge.status()["running"])
    assert env.bridge.status()["calibration_job"] == result


def test_bridge_refuses_capture_and_activation_while_bound(env):
    env.start()
    with pytest.raises(ValueError, match="Spiel"):
        env.bridge.calibrate()
    with pytest.raises(ValueError, match="Spiel"):
        env.bridge.activate_calibration(NEW)
    assert env.bridge.status()["calibration_job"] is None


def test_bridge_refuses_binding_during_calibration(env):
    env.start(attach=False)
    job = env.bridge.calibrate()
    sent(env.proc, "calibrate", job)
    assert not env.bridge.attach(env.mid)
    assert env.bridge.status()["attached_match"] is None
    assert env.bridge.status()["calibration_job"] == job


def test_match_bound_after_activation_records_only_fresh_worker_calibration(live_client):
    client, proc = live_client
    old = {"dir": OLD, "sha256": "a" * 64}
    fresh = {"dir": NEW, "sha256": "b" * 64}
    proc.feed({"type": "status", "ready": False, "calibration": old})
    wait_for(lambda: client.get("/api/live").json()["calibration"] == old)
    complete_fit(client, proc, NEW)
    job = client.post(ACTIVATE, json={"dir": NEW}, headers=SAME).json()
    sent(proc, "activate_calibration", job)
    proc.feed({"type": "calibration_activated", "request_id": job["request_id"],
               "ok": True, "dir": NEW, "reason": None})
    wait_for(lambda: client.get("/api/live").json()["calibration_job"]["state"] == "done")
    mid = new_match(client)["match_id"]
    binding = changed_binding(proc, mid, 0)
    path = f"/api/matches/{mid}/report"
    assert client.get(path).json().get("calibration") is None
    proc.feed({"type": "status", "ready": True, "binding": binding, "calibration": fresh})
    wait_for(lambda: client.get("/api/live").json()["ready"])
    assert client.get(path).json()["calibration"] == fresh


@pytest.fixture
def live_client(tmp_path):
    spawner = Spawner()
    with _client(_app(tmp_path, spawner)) as client:
        wait_for(lambda: client.get("/api/live").json()["running"])
        yield client, spawner.procs[0]


def test_overlay_serves_only_advertised_camera_artifacts(tmp_path, live_client):
    client, proc = live_client
    active = {"dir": OLD, "sha256": "a" * 64, "cameras": {
        "S20": {"overlay_dir": "board-camera"}, "S15": {}, "S16": {"overlay_dir": ".."},
    }}
    proc.feed({"type": "status", "ready": False, "reason": "kein Spiel", "calibration": active})
    wait_for(lambda: client.get("/api/live").json()["calibration"] == active)
    root = tmp_path / "calibration"
    for directory, camera in [(OLD, "board-camera"), (OLD, "S15"), (NEW, "S20"), ("fremd", "S20")]:
        path = root / directory / camera / "overlay.png"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + directory.encode())

    def overlay(directory, camera):
        return client.get(OVERLAY, params={"directory": directory, "camera": camera})

    response = overlay(OLD, "S20")
    assert response.status_code == 200 and response.headers["Content-Type"] == "image/png"
    assert response.content == (root / OLD / "board-camera" / "overlay.png").read_bytes()
    assert response.headers["Cache-Control"] == "no-store"
    for directory, camera in [(OLD, "S15"), (OLD, "S16"), (NEW, "S20"), ("fremd", "S20"), ("../", "S20")]:
        assert overlay(directory, camera).status_code == 404

    job = client.post(CAPTURE, json={"confirm_board_empty": True}, headers=SAME).json()
    sent(proc, "calibrate", job)
    proc.feed({"type": "calibration_result", "request_id": job["request_id"], "ok": True, "dir": NEW,
               "cameras": {"S20": {**QUALITY, "overlay_dir": "S20"}}, "reason": None})
    wait_for(lambda: client.get("/api/live").json()["calibration_job"]["state"] == "done")
    response = overlay(NEW, "S20")
    assert response.status_code == 200
    assert response.content == (root / NEW / "S20" / "overlay.png").read_bytes()


@pytest.mark.parametrize("activate", [False, True], ids=["capture", "activate"])
def test_match_start_and_resume_are_blocked_until_calibration_timeout(live_client, reference_timers, activate):
    client, proc = live_client
    mid = seed_legacy_match(client, "legacy", ("Anna",))
    if activate:
        complete_fit(client, proc, NEW)
        pending = client.post(ACTIVATE, json={"dir": NEW}, headers=SAME)
    else:
        pending = client.post(CAPTURE, json={"confirm_board_empty": True}, headers=SAME)
    assert pending.status_code == 202
    start = {"match_id": "replacement", "players": ["Ben"], "replace_match_ids": [mid]}
    resume = f"/api/matches/{mid}/resume"
    for path, body in (("/api/matches", start), (resume, {})):
        response = client.post(path, json=body, headers=SAME)
        assert response.status_code == 409
        assert "Kalibrierauftrag läuft" in response.json()["message"]
    assert client.get("/api/matches/replacement").status_code == 404
    assert client.get(f"/api/matches/{mid}").json()["status"] == "LAEUFT"
    assert client.get("/api/live").json()["attached_match"] is None
    reference_timers.advance(599.9)
    assert client.post(resume, json={}, headers=SAME).status_code == 409
    reference_timers.advance(600)
    assert client.get("/api/live").json()["calibration_job"]["state"] == "failed"
    assert client.post(resume, json={}, headers=SAME).status_code == 200
    assert client.get("/api/live").json()["attached_match"] == mid


def test_activation_requires_latest_successful_fit_or_previous_directory(live_client, reference_timers):
    client, proc = live_client
    proc.feed({"type": "status", "ready": False, "calibration": {"dir": OLD, "sha256": "a" * 64}})
    wait_for(lambda: client.get("/api/live").json()["calibration"])
    assert client.post(ACTIVATE, json={"dir": NEW}, headers=SAME).status_code in (400, 409)
    superseded, late = "2026-11-30_100000", "2026-11-30_130000"
    complete_fit(client, proc, superseded)
    complete_fit(client, proc, NEW)
    pending = client.post(CAPTURE, json={"confirm_board_empty": True}, headers=SAME)
    assert pending.status_code == 202
    reference_timers.advance(600)
    live = client.get("/api/live").json()
    assert live["calibration_job"]["state"] == "failed"
    proc.feed({"type": "calibration_result", "request_id": pending.json()["request_id"],
               "ok": True, "dir": late, "cameras": {"S20": QUALITY}, "reason": None})
    wait_for(lambda: client.get("/api/live").json()["counters"]["lines"] > live["counters"]["lines"])
    for directory in (superseded, late, OLD):
        assert client.post(ACTIVATE, json={"dir": directory}, headers=SAME).status_code in (400, 409)
    assert not any(m["type"] == "activate_calibration" for m in proc.sent)

    activation = client.post(ACTIVATE, json={"dir": NEW}, headers=SAME)
    assert activation.status_code == 202
    sent(proc, "activate_calibration", activation.json())
    proc.feed({"type": "calibration_activated", "request_id": activation.json()["request_id"],
               "ok": True, "dir": NEW, "reason": None})
    wait_for(lambda: client.get("/api/live").json()["previous_calibration_dir"] == OLD)
    rollback = client.post(ACTIVATE, json={"dir": OLD}, headers=SAME)
    assert rollback.status_code == 202
    assert sent(proc, "activate_calibration", rollback.json())["dir"] == OLD


@pytest.mark.parametrize("body", [{}, {"confirm_board_empty": False}, {"confirm_board_empty": 1},
                                  {"confirm_board_empty": "true"}, None])
def test_api_capture_requires_explicit_boolean(live_client, body):
    client, proc = live_client
    response = client.post(CAPTURE, headers={**SAME, "Content-Type": "application/json"}, json=body)
    assert response.status_code == 400
    assert client.get("/api/live").json()["calibration_job"] is None
    assert not any(m["type"] == "calibrate" for m in proc.sent)


def test_api_shared_job_conflict_and_activation(live_client):
    client, proc = live_client
    confirm = {"confirm_board_empty": True}
    response = client.post(CAPTURE, json=confirm, headers=SAME)
    assert response.status_code == 202
    job = response.json()
    assert job == client.get("/api/live").json()["calibration_job"]
    assert sent(proc, "calibrate", job)["confirm_board_empty"] is True
    assert client.post(CAPTURE, json=confirm, headers=SAME).status_code == 409
    assert client.post(ACTIVATE, json={"dir": NEW}, headers=SAME).status_code == 409
    proc.feed({"type": "calibration_result", "request_id": job["request_id"],
               "ok": True, "dir": NEW, "cameras": {"S20": QUALITY}, "reason": None})
    wait_for(lambda: client.get("/api/live").json()["calibration_job"]["state"] == "done")
    response = client.post(ACTIVATE, json={"dir": NEW}, headers=SAME)
    assert response.status_code == 202
    assert sent(proc, "activate_calibration", response.json())["dir"] == NEW
    assert client.post(CAPTURE, json=confirm, headers=SAME).status_code == 409
    assert client.post(ACTIVATE, json={"dir": NEW}, headers=SAME).status_code == 409


def test_api_blocks_both_commands_while_match_is_bound(live_client):
    client, proc = live_client
    new_match(client)
    assert client.post(CAPTURE, json={"confirm_board_empty": True}, headers=SAME).status_code == 409
    assert client.post(ACTIVATE, json={"dir": NEW}, headers=SAME).status_code == 409
    assert client.get("/api/live").json()["calibration_job"] is None
    assert not any(m["type"] in ("calibrate", "activate_calibration") for m in proc.sent)


@pytest.mark.parametrize("dir_", ["", "..", "../backup", r"C:\backup", ".capture.tmp"])
def test_api_rejects_invalid_activation_folder(live_client, dir_):
    client, proc = live_client
    assert client.post(ACTIVATE, json={"dir": dir_}, headers=SAME).status_code == 422
    assert client.get("/api/live").json()["calibration_job"] is None
    assert not any(m["type"] == "activate_calibration" for m in proc.sent)


@pytest.mark.parametrize("path, body", [(CAPTURE, {"confirm_board_empty": True}), (ACTIVATE, {"dir": NEW})])
@pytest.mark.parametrize("headers", [
    {}, {**SAME, "Origin": EVIL_ORIGIN}, {**SAME, "Host": "evil.example"},
    {**SAME, "Content-Type": "text/plain"},
])
def test_api_security_refuses_request_without_worker_effect(live_client, path, body, headers):
    client, proc = live_client
    response = client.post(path, json=body, headers=headers)
    assert response.status_code == 403
    assert client.get("/api/live").json()["calibration_job"] is None
    assert not any(m["type"] in ("calibrate", "activate_calibration") for m in proc.sent)
