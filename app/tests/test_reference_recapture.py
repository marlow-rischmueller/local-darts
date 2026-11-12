"""PK-16b SIMULIERT: recapture control cannot become a game command."""
import pytest

from test_live_bridge import env, wait_for


@pytest.mark.parametrize("request_id", ["", "a" * 31, "a" * 33, "A" * 32, "a" * 31 + "\n", 123, True])
def test_bridge_rejects_invalid_client_request_id_without_changes(env, request_id):
    env.start()
    env.ready()
    before, sent, view = env.bridge.status(), list(env.proc.sent), env.view()
    with pytest.raises(ValueError):
        env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=view.revision, request_id=request_id)
    assert env.bridge.status() == before
    assert env.proc.sent == sent and env.view() == view


@pytest.mark.parametrize("terminal", [None, "succeeded", "failed"])
def test_client_request_id_is_preserved_and_duplicates_have_no_effect(env, terminal):
    env.start()
    env.ready()
    request_id = "a" * 32
    response = env.bridge.reference_recapture(env.mid, confirmed=True,
        base_revision=env.view().revision, request_id=request_id)
    assert response["request_id"] == request_id
    wait_for(lambda: any(m["type"] == "reference_recapture" for m in env.proc.sent))
    assert [m for m in env.proc.sent if m["type"] == "reference_recapture"][-1]["request_id"] == request_id
    if terminal:
        env.line({"type": "reference_recapture", "request_id": request_id, "binding": response["binding"],
                  "state": terminal, "message": "Ergebnis A"})
    before, sent, view, events = env.bridge.status(), list(env.proc.sent), env.view(), env.session.events
    with pytest.raises(ValueError):
        env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=view.revision, request_id=request_id)
    assert env.bridge.status() == before
    assert env.proc.sent == sent and env.view() == view and env.session.events == events


def succeed(env):
    response = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    env.line({"type": "reference_recapture", "request_id": response["request_id"],
              "binding": response["binding"], "state": "succeeded", "message": "Leerbild übernommen"})


def restart_worker(env):
    count = len(env.spawner.procs)
    env.proc.end(1)
    wait_for(lambda: env.bridge.status()["running"] is False)
    env.gate.release()
    wait_for(lambda: len(env.spawner.procs) == count + 1)
    env.ready()
    env.binding()


@pytest.mark.parametrize("reconnect", [False, True])
def test_visit_protection_survives_worker_restart_and_reconnect(env, reconnect):
    from localdarts.game import ManualNext
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    before = env.view()
    succeed(env)
    env.board(3, "LEER", evidence="leerbild_neu")
    if reconnect:
        env.bridge.detach()
        assert env.bridge.attach(env.mid)
    restart_worker(env)
    env.board(1, "LEER", evidence="referenz_bestaetigt")
    view = env.view()
    assert view.current_visit_id == before.current_visit_id
    assert [(d.dart_id, d.segment) for d in view.darts] == [(d.dart_id, d.segment) for d in before.darts]
    assert not any(e.type == "VISIT_FINALIZED" for e in env.session.events)
    assert env.session.handle(ManualNext("weiter", 99.0, view.current_visit_id)).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1] == env.view().current_visit_id)
    env.board(2, "LEER")
    assert env.view().armed


def test_removing_all_darts_releases_protection_without_another_recapture(env):
    from localdarts.game import RemoveDart
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    succeed(env)
    env.board(3, "LEER", evidence="leerbild_neu")
    view, binding = env.view(), env.binding()
    assert env.session.handle(RemoveDart("remove", 99.0, view.darts[0].dart_id, view.revision)).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.binding() > binding)
    env.board(4, "UNBEKANNT")
    env.board(5, "LEER")
    assert env.view().armed and env.view().current_visit_id == view.current_visit_id


@pytest.mark.parametrize("failure", ["exit", "error", "timeout"])
def test_lost_success_reply_cannot_allow_takeout_confirmation_after_restart(env, failure):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    visit = env.view().current_visit_id
    pending = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    # The worker may have installed the reference, but its reply is unavailable.
    if failure == "error":
        env.line({"type": "error", "code": "testdaten", "message": "Abschlussausgabe fehlgeschlagen"})
    elif failure == "timeout":
        env.bridge._reference_timeout(pending["request_id"])
    restart_worker(env)
    env.board(1, "LEER")
    assert env.view().current_visit_id == visit and len(env.view().darts) == 1


def test_known_failure_before_exchange_does_not_leave_a_visit_guard(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    response = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    env.line({"type": "reference_recapture", "request_id": response["request_id"],
              "binding": response["binding"], "state": "failed", "message": "Journal vor Austausch fehlgeschlagen"})
    visit = env.view().current_visit_id
    env.board(3, "LEER")
    assert env.view().current_visit_id != visit  # normal verified takeout is still allowed


@pytest.mark.parametrize("status,guarded", [
    ("LAEUFT", True), ("HISTORISCH_KONFLIKT", True), ("BEENDET", False), ("ABGEBROCHEN", False),
])
def test_guard_ends_at_game_end_but_survives_a_historical_conflict(env, status, guarded):
    import dataclasses
    from localdarts.game.state import MatchStatus
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    succeed(env)
    view = dataclasses.replace(env.view(), status=MatchStatus[status])
    assert env.bridge._reference_guarded(env.mid, view) is guarded


def test_recapture_leer_arms_empty_visit_and_accepts_next_dart(env):
    env.start()
    env.ready()
    env.board(1, "UNBEKANNT")
    before = env.view()
    assert not before.armed and not before.darts
    succeed(env)
    env.board(2, "LEER", evidence="leerbild_neu")
    assert env.view().armed and env.view().current_visit_id == before.current_visit_id
    env.dart(3)
    assert len(env.view().darts) == 1


def test_validated_board_evidence_reaches_live_status_and_is_cleared(env):
    env.start()
    env.ready()
    env.board(1, "UNBEKANNT", evidence="referenz_veraltet")
    assert env.bridge.status()["board_evidence"] == "referenz_veraltet"
    env.board(2, "LEER", evidence="old", binding=env.binding() - 1)
    assert env.bridge.status()["board_evidence"] == "referenz_veraltet"
    env.board(3, "LEER", evidence="referenz_bestaetigt")
    assert env.bridge.status()["board_evidence"] == "referenz_bestaetigt"
    env.ready(ok=False)
    assert env.bridge.status()["board_evidence"] is None


def test_second_recapture_without_active_darts_releases_previous_visit_guard(env):
    from localdarts.game import RemoveDart
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    succeed(env)
    env.board(3, "LEER", evidence="leerbild_neu")
    view = env.view()
    old_binding = env.binding()
    assert env.session.handle(RemoveDart("remove", 99.0, view.darts[0].dart_id, view.revision)).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.binding() > old_binding)
    env.board(4, "UNBEKANNT", evidence="referenz_veraltet")
    assert not env.view().armed
    succeed(env)
    env.board(5, "LEER", evidence="leerbild_neu")
    assert env.view().armed and env.view().current_visit_id == view.current_visit_id


@pytest.mark.parametrize("hits", [1, 3])
def test_recapture_keeps_active_hits_until_weiter_then_repeated_leer_arms(env, hits):
    from localdarts.game import ManualNext
    env.start()
    env.ready()
    env.board(1, "LEER")
    for seq in range(2, 2 + hits):
        env.dart(seq)
    before, events = env.view(), env.session.events
    succeed(env)
    env.board(5, "LEER", evidence="leerbild_neu")
    env.board(6, "LEER", evidence="referenz_bestaetigt")
    assert env.view() == before and env.session.events == events
    assert env.session.handle(ManualNext("weiter", 99.0, before.current_visit_id)).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1] == env.view().current_visit_id)
    after = env.view()
    assert after.current_visit_id != before.current_visit_id and not after.armed
    assert [(d.dart_id, d.segment) for d in after.darts] == [(d.dart_id, d.segment) for d in before.darts]
    env.board(7, "LEER", evidence="referenz_bestaetigt")
    assert env.view().armed and env.view().current_visit_id == after.current_visit_id
    env.dart(8)
    assert len(env.view().darts) == hits + 1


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


def test_server_client_request_id_validation_duplicates_and_legacy_fallback(tmp_path):
    import re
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
        body = {"confirmed": True, "base_revision": view["revision"]}
        for bad in ("", "a" * 31, "a" * 33, "A" * 32, "a" * 31 + "\n", "a" * 32 + "\n",
                    "12345678-1234-1234-1234-123456789012", None, 123, True, []):
            before = app.state.live.status()
            assert client.post(path, json={**body, "request_id": bad}, headers=SAME).status_code == 422
            assert app.state.live.status() == before
            assert not [m for m in proc.sent if m["type"] == "reference_recapture"]
        request_id = "0123456789abcdef" * 2
        response = client.post(path, json={**body, "request_id": request_id}, headers=SAME)
        assert response.status_code == 202 and response.json()["request_id"] == request_id
        wait_for(lambda: any(m["type"] == "reference_recapture" for m in proc.sent))
        assert [m for m in proc.sent if m["type"] == "reference_recapture"][0]["request_id"] == request_id
        for phase in ("checking", "succeeded"):
            if phase == "succeeded":
                proc.feed({"type": "reference_recapture", "request_id": request_id,
                           "binding": response.json()["binding"], "state": phase, "message": "A fertig"})
                wait_for(lambda: app.state.live.status()["reference_recapture"]["state"] == phase)
            before, sent = app.state.live.status(), list(proc.sent)
            assert client.post(path, json={**body, "request_id": request_id}, headers=SAME).status_code == 409
            assert app.state.live.status() == before and proc.sent == sent
            assert get_state(client, mid) == view
        legacy = client.post(path, json=body, headers=SAME)
        assert legacy.status_code == 202 and re.fullmatch(r"[0-9a-f]{32}", legacy.json()["request_id"])
        assert legacy.json()["request_id"] != request_id


def test_server_rejects_retry_while_worker_has_not_finished_first_request(tmp_path):
    from localdarts.server import Settings, create_app
    from test_live_bridge import Spawner
    from test_server_support import FakeClock, make_client, new_match, SAME
    spawn = Spawner()
    app = create_app(Settings(data_dir=tmp_path, live_worker=["fake"]), clock=FakeClock(), live_spawn=spawn)
    with make_client(app) as client:
        view = new_match(client)
        wait_for(lambda: spawn.procs)
        proc = spawn.procs[-1]
        proc.feed({"type": "status", "ready": True})
        wait_for(lambda: app.state.live.status()["ready"])
        path = f"/api/matches/{view['match_id']}/reference-recapture"
        body = {"confirmed": True, "base_revision": view["revision"]}
        a = client.post(path, json=body, headers=SAME)
        assert a.status_code == 202
        wait_for(lambda: any(m["type"] == "reference_recapture" for m in proc.sent))
        for _ in range(3):  # a browser timeout does not cancel the server operation
            assert client.post(path, json=body, headers=SAME).status_code == 409
        sent = [m for m in proc.sent if m["type"] == "reference_recapture"]
        assert len(sent) == 1 and sent[0]["request_id"] == a.json()["request_id"]
        proc.feed({"type": "reference_recapture", "request_id": sent[0]["request_id"],
                   "binding": sent[0]["binding"], "state": "succeeded", "message": "A fertig"})
        wait_for(lambda: app.state.live.status()["reference_recapture"]["state"] == "succeeded")
        assert client.post(path, json=body, headers=SAME).status_code == 202


@pytest.mark.parametrize("phase", ["post", "timer_create", "timer_start"])
def test_bridge_dispatch_or_deadline_failure_does_not_leave_checking(env, monkeypatch, phase):
    import localdarts.live.bridge as bridge_module
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    visit, old_binding = env.view().current_visit_id, env.binding()
    if phase == "post":
        post = env.bridge._run.post
        def fail_post(message):
            if message["type"] == "reference_recapture":
                raise OSError("injected dispatch failure")
            return post(message)
        monkeypatch.setattr(env.bridge._run, "post", fail_post)
    else:
        class BrokenTimer:
            def __init__(self, *args, **kwargs):
                if phase == "timer_create":
                    raise RuntimeError("injected timer constructor failure")
            def start(self):
                raise RuntimeError("injected timer start failure")
        monkeypatch.setattr(bridge_module.threading, "Timer", BrokenTimer)
    result = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    assert result["state"] == "failed" and result["outcome"] == "unknown"
    wait_for(lambda: env.binding() > old_binding)
    env.board(3, "LEER")
    assert env.view().current_visit_id == visit and len(env.view().darts) == 1


def test_lost_worker_command_is_bounded_by_timeout_and_protects_darts(env, monkeypatch):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    visit = env.view().current_visit_id
    write = env.proc.stdin.write
    def fail_write(text):
        if '"reference_recapture"' in text:
            raise BrokenPipeError("injected command pipe failure")
        return write(text)
    monkeypatch.setattr(env.proc.stdin, "write", fail_write)
    response = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    wait_for(lambda: env.bridge._run.stop_written.is_set())
    env.bridge._reference_timeout(response["request_id"])
    assert env.bridge.status()["reference_recapture"]["outcome"] == "unknown"
    assert not [m for m in env.proc.sent if m["type"] == "reference_recapture"]
    env.line({"type": "board", "seq": 3, "binding": env.bridge._run.binding, "board": "LEER", "evidence": "test"})
    assert env.view().current_visit_id == visit and len(env.view().darts) == 1


def test_old_timeout_and_late_reply_cannot_cancel_a_new_request(env):
    env.start()
    env.ready()
    a = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    env.bridge._reference_timeout(a["request_id"])
    wait_for(lambda: env.binding() > a["binding"])
    b = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=env.view().revision)
    env.bridge._reference_timeout(a["request_id"])
    env.line({"type": "reference_recapture", "request_id": a["request_id"], "binding": a["binding"],
              "state": "succeeded", "message": "late A"})
    assert env.bridge.status()["reference_recapture"]["request_id"] == b["request_id"]
    assert env.bridge.status()["reference_recapture"]["state"] == "checking"


@pytest.mark.parametrize("invalid", ["request", "binding", "run", "state"])
def test_invalid_reference_replies_cannot_change_game_or_request(env, invalid):
    import copy
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    before = env.view()
    request = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=before.revision)
    message = {"type": "reference_recapture", "request_id": request["request_id"], "binding": request["binding"],
               "state": "succeeded", "message": "invalid"}
    if invalid == "run":
        env.bridge._on_reference_recapture(copy.copy(env.bridge._run), message)
    else:
        if invalid == "request":
            message["request_id"] = "foreign"
        elif invalid == "binding":
            message["binding"] -= 1
        else:
            message["state"] = "invalid"
        env.line(message)
    assert env.view() == before
    assert env.bridge.status()["reference_recapture"]["state"] == "checking"


@pytest.mark.parametrize("change", ["correct", "next"])
def test_game_change_during_request_invalidates_old_success(env, change):
    from localdarts.game import CorrectDart, ManualNext, parse_segment
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    before = env.view()
    a = env.bridge.reference_recapture(env.mid, confirmed=True, base_revision=before.revision)
    command = (CorrectDart("correct", 99.0, before.darts[0].dart_id, parse_segment("S1"), before.revision)
               if change == "correct" else ManualNext("next", 99.0, before.current_visit_id))
    assert env.session.handle(command).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.binding() > a["binding"])
    current = env.view()
    env.line({"type": "reference_recapture", "request_id": a["request_id"], "binding": a["binding"],
              "state": "succeeded", "message": "stale success"})
    assert env.view() == current
    env.board(3, "LEER")
    if change == "correct":
        assert env.view() == current
    else:
        assert env.view().armed and env.view().current_visit_id == current.current_visit_id


def test_failed_hub_notification_does_not_lose_reference_protection(env, monkeypatch):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    before = env.view()
    def fail_notify(*args):
        raise RuntimeError("injected hub notification failure")
    monkeypatch.setattr(env.bridge, "_on_change", fail_notify)
    succeed(env)
    env.board(3, "LEER")
    assert env.view() == before


def test_board_evidence_http_and_initial_websocket_are_identical(tmp_path):
    from localdarts.server import Settings, create_app
    from test_live_bridge import Spawner
    from test_server_support import FakeClock, make_client, new_match, WS_BASE, OWN_ORIGIN
    spawn = Spawner()
    app = create_app(Settings(data_dir=tmp_path, live_worker=["fake"]), clock=FakeClock(), live_spawn=spawn)
    with make_client(app) as client:
        mid = new_match(client)["match_id"]
        wait_for(lambda: spawn.procs)
        proc = spawn.procs[-1]
        proc.feed({"type": "status", "ready": True})
        wait_for(lambda: app.state.live.status()["ready"])
        proc.feed({"type": "board", "seq": 1, "binding": proc.binding(),
                   "board": "UNBEKANNT", "evidence": "referenz_veraltet"})
        wait_for(lambda: app.state.live.status().get("board_evidence") == "referenz_veraltet")
        assert client.get("/api/live").json()["board_evidence"] == "referenz_veraltet"
        with client.websocket_connect(f"{WS_BASE}/ws/matches/{mid}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["type"] == "state"
            message = ws.receive_json()
            assert message["type"] == "live" and message["live"]["board_evidence"] == "referenz_veraltet"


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
