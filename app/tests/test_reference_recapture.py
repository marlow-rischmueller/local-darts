"""PK-16b SIMULIERT: recapture control cannot become a game command."""
import pytest

from test_live_bridge import env, wait_for


def test_recapture_control_and_answers_do_not_modify_game(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    before, events = env.view(), env.session.events
    assert before.darts
    response = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=before.revision)
    wait_for(lambda: any(m["type"] == "reference_recapture" for m in env.proc.sent))
    sent = [m for m in env.proc.sent if m["type"] == "reference_recapture"][-1]
    assert sent["binding"] == env.binding() and sent["confirmed"] is True
    assert sent["request_id"] == response["request_id"]
    for state in ("checking", "succeeded"):
        env.line({"type": "reference_recapture", "request_id": sent["request_id"],
                  "binding": sent["binding"], "state": state, "message": "Leerbild geprüft",
                  "measurements": {"frames": 12}, "at": 10})
    assert env.bridge.status()["reference_recapture"]["state"] == "succeeded"
    assert env.view() == before and env.session.events == events


def test_recapture_requires_confirmation_readiness_revision_and_single_request(env):
    env.start()
    with pytest.raises(ValueError):
        env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    env.ready()
    for confirmed, revision in ((False, env.view().revision), (True, -1)):
        with pytest.raises(ValueError):
            env.bridge.reference_recapture(env.mid, confirmed=confirmed, base_revision=revision)
    env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    with pytest.raises(ValueError):
        env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)


def test_unrelated_recapture_response_ignored(env):
    env.start()
    env.ready()
    response = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    env.line({"type": "reference_recapture", "request_id": "other", "binding": env.binding(),
              "state": "succeeded", "message": "wrong"})
    assert env.bridge.status()["reference_recapture"]["request_id"] == response["request_id"]
    assert env.bridge.status()["reference_recapture"]["state"] == "checking"


def test_queued_game_events_suppressed_during_recapture(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    before, events = env.view(), env.session.events
    env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=before.revision)
    env.dart(3)
    env.board(4, "LEER")
    assert env.view() == before and env.session.events == events


def test_timeout_or_worker_failure_is_visible(env):
    env.start()
    env.ready()
    response = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    old_binding = env.binding()
    env.bridge._reference_timeout(response["request_id"])
    assert env.bridge.status()["reference_recapture"]["state"] == "failed"
    wait_for(lambda: env.binding() > old_binding)
    assert env.proc.bindings()[-1]["type"] == "bind"
    response = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    env.ready(ok=False)
    assert env.bridge.status()["reference_recapture"]["state"] == "failed"


def test_server_recapture_route_strict_body_and_no_game_changes(tmp_path):
    from localdarts.server import Settings, create_app
    from test_live_bridge import Spawner
    from test_server_support import FakeClock, make_client, new_match, get_state, SAME
    spawn = Spawner()
    app = create_app(Settings(data_dir=tmp_path, live_worker=["fake"]), clock=FakeClock(), live_spawn=spawn)
    with make_client(app) as client:
        view = new_match(client)
        mid = view["match_id"]
        wait_for(lambda: spawn.procs)
        proc = spawn.procs[-1]
        proc.feed({"type": "status", "ready": True})
        wait_for(lambda: app.state.live.status()["ready"])
        path = f"/api/matches/{mid}/reference-recapture"
        payload = {"confirmed": True, "base_revision": view["revision"]}
        for bad in ({}, {**payload, "confirmed": "true"}, {**payload, "base_revision": True}, {**payload, "force": True}):
            assert client.post(path, json=bad, headers=SAME).status_code == 422
        assert client.post(path, json={**payload, "confirmed": False}, headers=SAME).status_code == 409
        assert client.post(path, json={**payload, "base_revision": 99}, headers=SAME).status_code == 409
        assert client.post(path, json=payload, headers={"Origin": "http://evil.example"}).status_code == 403
        response = client.post(path, json=payload, headers=SAME)
        assert response.status_code == 202, response.text
        assert response.json()["state"] == "checking"
        assert client.post(path, json=payload, headers=SAME).status_code == 409
        assert get_state(client, mid) == view
        assert client.get("/api/live").json()["reference_recapture"]["request_id"] == response.json()["request_id"]


@pytest.mark.parametrize("kind", ["board", "dart"])
def test_request_start_racing_with_game_line_is_atomic(env, monkeypatch, kind):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    before, events = env.view(), env.session.events
    original = env.bridge._reference_in_progress
    first = True
    def start_between_precheck_and_session_lock():
        nonlocal first
        if first:
            first = False
            env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=before.revision)
            return False
        return original()
    monkeypatch.setattr(env.bridge, "_reference_in_progress", start_between_precheck_and_session_lock)
    if kind == "board":
        env.board(3, "LEER")
    else:
        env.dart(3)
    assert env.view() == before and env.session.events == events
