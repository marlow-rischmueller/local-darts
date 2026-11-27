"""PK-16b SIMULIERT: recapture control cannot become a game command."""
import pytest

from test_live_bridge import env, wait_for


@pytest.fixture
def reference_timers(monkeypatch):
    import localdarts.live.bridge as bridge_module

    class Timers:
        now = 0.0

        def __init__(self):
            self.created = []

        def advance(self, now):
            self.now = now
            for timer in list(self.created):
                if timer.started and not timer.cancelled and not timer.fired and timer.due <= now:
                    timer.fire()

        def __call__(self, interval, callback, args=(), kwargs=None):
            owner = self

            class Timer:
                started = cancelled = fired = False
                cancel_count = 0
                due = owner.now + interval

                def start(self):
                    self.started = True

                def cancel(self):
                    self.cancelled = True
                    self.cancel_count += 1

                def fire(self):
                    # Also models a callback that already entered before cancel().
                    self.fired = True
                    callback(*args, **(kwargs or {}))

            timer = Timer()
            self.created.append(timer)
            return timer

    timers = Timers()
    monkeypatch.setattr(bridge_module.threading, "Timer", timers)
    return timers


def submit_reference(env, **request):
    return env.bridge.reference_recapture(
        env.mid, reference_context_id=env.bridge.status()["reference_context_id"], **request)


def request_reference(env, request_id):
    result = submit_reference(env, confirmed=True, base_revision=env.view().revision, request_id=request_id)
    wait_for(lambda: any(m.get("request_id") == request_id and m.get("binding") == result["binding"]
                         for m in env.proc.sent))
    return result


def finish_reference(env, request, state="succeeded"):
    env.line({"type": "reference_recapture", "request_id": request["request_id"],
              "binding": request["binding"], "state": state, "message": "Ergebnis"})


def test_review6_reused_a_after_b_and_worker_restart_is_rejected(env, reference_timers):
    env.start()
    env.ready()
    a = request_reference(env, "a" * 32)  # t=0; old deadline t=15
    finish_reference(env, a)
    reference_timers.advance(2)
    b = request_reference(env, "b" * 32)
    finish_reference(env, b)
    restart_worker(env)
    reference_timers.advance(14)
    before, sent, view = env.bridge.status(), list(env.proc.sent), env.view()
    with pytest.raises(ValueError, match="bereits verwendet"):
        request_reference(env, a["request_id"])
    reference_timers.advance(15)
    assert env.bridge.status() == before and env.proc.sent == sent and env.view() == view
    assert all(t.cancelled for t in reference_timers.created)


def test_reference_id_history_is_bounded_and_duplicate_does_not_refresh_order(env, reference_timers):
    env.start()
    env.ready()
    ids = [f"{i:032x}" for i in range(257)]
    for request_id in ids[:256]:
        finish_reference(env, request_reference(env, request_id))
    before, sent = env.bridge.status(), list(env.proc.sent)
    with pytest.raises(ValueError):
        request_reference(env, ids[0])
    assert env.bridge.status() == before and env.proc.sent == sent
    finish_reference(env, request_reference(env, ids[256]))
    assert list(env.bridge._reference_ids) == ids[1:]
    assert all(t.cancelled for t in reference_timers.created)


@pytest.mark.parametrize("ending", ["succeeded", "failed", "cancel", "timeout", "detach", "restart", "stop"])
def test_reference_timer_is_cancelled_at_every_terminal_path(env, reference_timers, ending):
    env.start()
    env.ready()
    request = request_reference(env, "a" * 32)
    timer = reference_timers.created[-1]
    assert timer.started and not timer.cancelled
    if ending in ("succeeded", "failed"):
        finish_reference(env, request, ending)
    elif ending == "cancel":
        env.bridge._cancel_reference("Testabbruch")
    elif ending == "timeout":
        reference_timers.advance(15)
    elif ending == "detach":
        env.bridge.detach()
    elif ending == "restart":
        restart_worker(env)
    else:
        env.bridge.stop()
    assert timer.cancelled and timer.cancel_count == 1
    before, sent = env.bridge.status(), list(env.proc.sent)
    timer.fire()
    assert env.bridge.status() == before and env.proc.sent == sent


def test_old_timer_after_id_eviction_cannot_cancel_new_request_or_protect_wrong_visit(env, reference_timers):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    a = request_reference(env, "a" * 32)
    old_timer = reference_timers.created[-1]
    finish_reference(env, a, "failed")
    for i in range(256):
        finish_reference(env, request_reference(env, f"{i:032x}"), "failed")
    c = request_reference(env, a["request_id"])
    before, sent = env.bridge.status(), list(env.proc.sent)
    old_timer.fire()
    assert env.bridge.status() == before and env.proc.sent == sent
    assert env.bridge._reference_visit_guards == {}
    failed = env.bridge._reference_dispatch_failed(a, OSError("late dispatch error A"))
    assert failed["request_number"] == a["request_number"] and failed["state"] == "failed"
    assert env.bridge.status() == before and env.proc.sent == sent
    assert not reference_timers.created[-1].cancelled
    assert c["binding"] != a["binding"]
    finish_reference(env, a)  # delayed worker reply with an evicted ID and old binding
    assert env.bridge.status()["reference_recapture"] == before["reference_recapture"]
    assert env.bridge._reference_visit_guards == {}
    finish_reference(env, c)
    assert env.bridge._reference_visit_guards == {env.mid: env.view().current_visit_id}


def test_checking_reply_preserves_timer_until_its_own_deadline(env, reference_timers):
    env.start()
    env.ready()
    a = request_reference(env, "a" * 32)
    timer = reference_timers.created[-1]
    finish_reference(env, a, "checking")
    reference_timers.advance(14)
    assert not timer.cancelled and env.bridge.status()["reference_recapture"]["state"] == "checking"
    reference_timers.advance(15)
    assert timer.cancelled and env.bridge.status()["reference_recapture"]["state"] == "failed"


@pytest.mark.parametrize("action", ["succeeded", "failed", "stop", "detach", "replace", "clear"])
def test_completion_before_timer_install_never_starts_obsolete_timer(env, reference_timers, monkeypatch, action):
    import localdarts.live.bridge as bridge_module
    env.start()
    env.ready()
    replaced = []

    def construct(interval, callback, args=(), kwargs=None):
        timer = reference_timers(interval, callback, args, kwargs)
        # One-shot hook: model a completion/stop while the timer constructor runs.
        monkeypatch.setattr(bridge_module.threading, "Timer", reference_timers)
        request = env.bridge.status()["reference_recapture"]
        if action in ("succeeded", "failed"):
            env.bridge._on_reference_recapture(env.bridge._run, {"type": "reference_recapture",
                "request_id": request["request_id"], "binding": request["binding"],
                "state": action, "message": "immediate reply"})
        elif action == "stop":
            env.bridge.stop()
        elif action == "detach":
            env.bridge.detach()
        elif action == "clear":
            env.bridge._publish_status(reference_recapture=None)
        else:
            env.bridge._cancel_reference("A endet vor Timerinstallation")
            replaced.append(request_reference(env, "b" * 32))
        return timer

    monkeypatch.setattr(bridge_module.threading, "Timer", construct)
    submit_reference(env, confirmed=True, base_revision=env.view().revision, request_id="a" * 32)
    obsolete = reference_timers.created[0]
    assert obsolete.cancelled and not obsolete.started
    before, sent = env.bridge.status(), list(env.proc.sent)
    obsolete.fire()
    assert env.bridge.status() == before and env.proc.sent == sent
    if replaced:
        assert env.bridge.status()["reference_recapture"] == replaced[0]
        assert reference_timers.created[-1].started and not reference_timers.created[-1].cancelled
    else:
        assert env.bridge._reference_timer is None


def test_timeout_session_lookup_cannot_cancel_a_replacement(env, reference_timers, monkeypatch):
    env.start()
    env.ready()
    a = request_reference(env, "a" * 32)
    lookup = env.bridge._session
    replacement = []

    def replace_while_looking_up(match_id):
        monkeypatch.setattr(env.bridge, "_session", lookup)
        env.bridge._cancel_reference("A beendet")
        replacement.append(request_reference(env, "b" * 32))
        return None

    monkeypatch.setattr(env.bridge, "_session", replace_while_looking_up)
    reference_timers.created[0].fire()
    assert env.bridge.status()["reference_recapture"] == replacement[0]
    assert not reference_timers.created[-1].cancelled


def test_timeout_notification_cannot_rebind_a_reentrant_replacement(env, reference_timers, monkeypatch):
    env.start()
    env.ready()
    request_reference(env, "a" * 32)
    replacement = []
    notify = env.bridge._on_change

    def start_b_when_a_ends(kind, match_id):
        if env.bridge.status()["reference_recapture"]["state"] == "failed":
            monkeypatch.setattr(env.bridge, "_on_change", notify)
            replacement.append(request_reference(env, "b" * 32))

    monkeypatch.setattr(env.bridge, "_on_change", start_b_when_a_ends)
    reference_timers.created[0].fire()
    assert env.bridge.status()["reference_recapture"] == replacement[0]
    assert env.bridge._run.binding == replacement[0]["binding"]
    assert not reference_timers.created[-1].cancelled


@pytest.mark.parametrize("ending", ["succeeded", "stop"])
def test_real_reference_timer_thread_ends_after_completion(env, ending):
    env.start()
    env.ready()
    a = request_reference(env, "a" * 32)
    timer = env.bridge._reference_timer
    assert timer.is_alive()
    if ending == "succeeded":
        finish_reference(env, a)
    else:
        env.bridge.stop()
    timer.join(timeout=1.0)
    assert not timer.is_alive() and env.bridge._reference_timer is None


def test_worker_reply_waiting_for_session_cannot_overwrite_replacement(env, reference_timers, monkeypatch):
    import threading
    env.start()
    env.ready()
    a = request_reference(env, "a" * 32)
    entered, release = threading.Event(), threading.Event()
    target = env.bridge._target

    def wait_before_session_lock(run):
        entered.set()
        assert release.wait(3), "reply was not released"
        return target(run)

    monkeypatch.setattr(env.bridge, "_target", wait_before_session_lock)
    before_lines = env.counters["lines"]
    env.proc.feed({"type": "reference_recapture", "request_id": a["request_id"],
                   "binding": a["binding"], "state": "succeeded", "message": "late A"})
    try:
        assert entered.wait(2)
        env.bridge._cancel_reference("A endet")
        b = request_reference(env, "b" * 32)
    finally:
        release.set()
    wait_for(lambda: env.counters["lines"] == before_lines + 1)
    assert env.bridge.status()["reference_recapture"] == b
    assert env.bridge._reference_visit_guards == {}
    assert not reference_timers.created[-1].cancelled


@pytest.mark.parametrize("request_id", ["", "a" * 31, "a" * 33, "A" * 32, "a" * 31 + "\n", 123, True])
def test_bridge_rejects_invalid_client_request_id_without_changes(env, request_id):
    env.start()
    env.ready()
    before, sent, view = env.bridge.status(), list(env.proc.sent), env.view()
    with pytest.raises(ValueError):
        submit_reference(env, confirmed=True, base_revision=view.revision, request_id=request_id)
    assert env.bridge.status() == before
    assert env.proc.sent == sent and env.view() == view


@pytest.mark.parametrize("terminal", [None, "succeeded", "failed"])
def test_client_request_id_is_preserved_and_duplicates_have_no_effect(env, terminal):
    env.start()
    env.ready()
    request_id = "a" * 32
    response = submit_reference(env, confirmed=True,
        base_revision=env.view().revision, request_id=request_id)
    assert response["request_id"] == request_id
    wait_for(lambda: any(m["type"] == "reference_recapture" for m in env.proc.sent))
    assert [m for m in env.proc.sent if m["type"] == "reference_recapture"][-1]["request_id"] == request_id
    if terminal:
        env.line({"type": "reference_recapture", "request_id": request_id, "binding": response["binding"],
                  "state": terminal, "message": "Ergebnis A"})
    before, sent, view, events = env.bridge.status(), list(env.proc.sent), env.view(), env.session.events
    with pytest.raises(ValueError):
        submit_reference(env, confirmed=True, base_revision=view.revision, request_id=request_id)
    assert env.bridge.status() == before
    assert env.proc.sent == sent and env.view() == view and env.session.events == events


def succeed(env):
    response = submit_reference(env, confirmed=True, base_revision=env.view().revision)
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


def test_removing_all_darts_keeps_visit_manual_until_weiter(env):
    """E-78 (vorher: Entfernen aller Darts hob den Schutz auf): Dartanzahl beendet den Schutz nicht."""
    from localdarts.game import RemoveDart
    from test_live_restart_guard import GUARD_TEXT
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
    events, discarded = env.session.events, env.counters["discarded"]
    env.board(4, "UNBEKANNT")
    env.board(5, "LEER")
    assert env.session.events == events and env.counters["discarded"] == discarded + 2
    assert env.view().current_visit_id == view.current_visit_id
    assert GUARD_TEXT in env.bridge.status()["visit_guard"]


@pytest.mark.parametrize("failure", ["exit", "error", "timeout"])
def test_lost_success_reply_cannot_allow_takeout_confirmation_after_restart(env, failure):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    visit = env.view().current_visit_id
    pending = submit_reference(env, confirmed=True, base_revision=env.view().revision)
    # The worker may have installed the reference, but its reply is unavailable.
    if failure == "error":
        env.line({"type": "error", "code": "testdaten", "message": "Abschlussausgabe fehlgeschlagen"})
    elif failure == "timeout":
        env.bridge._reference_timeout(pending["request_number"])
    restart_worker(env)
    env.board(1, "LEER")
    assert env.view().current_visit_id == visit and len(env.view().darts) == 1


def test_known_failure_before_exchange_does_not_leave_a_visit_guard(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    response = submit_reference(env, confirmed=True, base_revision=env.view().revision)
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


def test_second_recapture_without_active_darts_keeps_previous_visit_guard(env):
    """E-78 (vorher: zweite Neuaufnahme ohne aktive Darts hob den Schutz auf): nur Durchgangswechsel
    oder Spielende beenden ihn; danach ist die Automatik wieder normal."""
    from localdarts.game import ManualNext, RemoveDart
    from test_live_restart_guard import GUARD_TEXT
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
    succeed(env)
    events = env.session.events
    env.board(5, "LEER", evidence="leerbild_neu")
    assert env.session.events == events and env.view().current_visit_id == view.current_visit_id
    assert GUARD_TEXT in env.bridge.status()["visit_guard"]
    assert env.session.handle(ManualNext("weiter", 99.0, view.current_visit_id)).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1] == env.view().current_visit_id)
    assert env.bridge.status()["visit_guard"] is None
    env.board(6, "LEER", evidence="referenz_bestaetigt")
    assert env.view().armed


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
    response = submit_reference(env, confirmed=True, base_revision=before.revision)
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
        submit_reference(env, confirmed=True, base_revision=env.view().revision)
    env.ready()
    for confirmed, revision in ((False, env.view().revision), (True, -1)):
        with pytest.raises(ValueError):
            submit_reference(env, confirmed=confirmed, base_revision=revision)
    submit_reference(env, confirmed=True, base_revision=env.view().revision)
    with pytest.raises(ValueError):
        submit_reference(env, confirmed=True, base_revision=env.view().revision)


def test_unrelated_recapture_response_ignored(env):
    env.start()
    env.ready()
    response = submit_reference(env, confirmed=True, base_revision=env.view().revision)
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
    submit_reference(env, confirmed=True, base_revision=before.revision)
    env.dart(3)
    env.board(4, "LEER")
    assert env.view() == before and env.session.events == events


def test_timeout_or_worker_failure_is_visible(env):
    env.start()
    env.ready()
    response = submit_reference(env, confirmed=True, base_revision=env.view().revision)
    old_binding = env.binding()
    env.bridge._reference_timeout(response["request_number"])
    assert env.bridge.status()["reference_recapture"]["state"] == "failed"
    wait_for(lambda: env.binding() > old_binding)
    assert env.proc.bindings()[-1]["type"] == "bind"
    response = submit_reference(env, confirmed=True, base_revision=env.view().revision)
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
        payload = {"confirmed": True, "base_revision": view["revision"],
                   "reference_context_id": client.get("/api/live").json()["reference_context_id"]}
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
        body = {"confirmed": True, "base_revision": view["revision"],
                "reference_context_id": client.get("/api/live").json()["reference_context_id"]}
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
        b = legacy.json()
        wait_for(lambda: any(m.get("request_id") == b["request_id"] for m in proc.sent))
        proc.feed({"type": "reference_recapture", "request_id": b["request_id"],
                   "binding": b["binding"], "state": "failed", "message": "B abgelehnt"})
        wait_for(lambda: app.state.live.status()["reference_recapture"]["state"] == "failed")
        before, sent = app.state.live.status(), list(proc.sent)
        assert client.post(path, json={**body, "request_id": request_id}, headers=SAME).status_code == 409
        assert app.state.live.status() == before and proc.sent == sent
        assert get_state(client, mid) == view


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
        body = {"confirmed": True, "base_revision": view["revision"],
                "reference_context_id": client.get("/api/live").json()["reference_context_id"]}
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
            def cancel(self):
                pass
            def start(self):
                raise RuntimeError("injected timer start failure")
        monkeypatch.setattr(bridge_module.threading, "Timer", BrokenTimer)
    result = submit_reference(env, confirmed=True, base_revision=env.view().revision)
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
    response = submit_reference(env, confirmed=True, base_revision=env.view().revision)
    wait_for(lambda: env.bridge._run.stop_written.is_set())
    env.bridge._reference_timeout(response["request_number"])
    assert env.bridge.status()["reference_recapture"]["outcome"] == "unknown"
    assert not [m for m in env.proc.sent if m["type"] == "reference_recapture"]
    env.line({"type": "board", "seq": 3, "binding": env.bridge._run.binding, "board": "LEER", "evidence": "test"})
    assert env.view().current_visit_id == visit and len(env.view().darts) == 1


def test_old_timeout_and_late_reply_cannot_cancel_a_new_request(env):
    env.start()
    env.ready()
    a = submit_reference(env, confirmed=True, base_revision=env.view().revision)
    env.bridge._reference_timeout(a["request_number"])
    wait_for(lambda: env.binding() > a["binding"])
    b = submit_reference(env, confirmed=True, base_revision=env.view().revision)
    env.bridge._reference_timeout(a["request_number"])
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
    request = submit_reference(env, confirmed=True, base_revision=before.revision)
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
    a = submit_reference(env, confirmed=True, base_revision=before.revision)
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
            submit_reference(env, confirmed=True, base_revision=before.revision)
            return False
        return original()
    monkeypatch.setattr(env.bridge, "_reference_in_progress", start_between_precheck_and_session_lock)
    if kind == "board":
        env.board(3, "LEER")
    else:
        env.dart(3)
    assert env.view() == before and env.session.events == events


# ------------------------------------------------- E-78: geschützter Durchgang = nur manuell

def test_e78_recapture_with_hits_remove_all_keeps_visit_manual_until_weiter(env):
    """Review A/G: nach Leerbild mit Treffern und Entfernen aller Darts kein automatisches Schärfen,
    Buchen oder Schließen; Darts des nächsten Spielers landen nie im alten Durchgang."""
    from localdarts.game import RemoveDart
    from test_live_restart_guard import GUARD_TEXT, _codes, _finalized, _manual_then_weiter_then_normal
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    succeed(env)
    env.board(3, "LEER", evidence="leerbild_neu")
    view, binding = env.view(), env.binding()
    visit = view.current_visit_id
    assert env.session.handle(RemoveDart("remove", 99.0, view.darts[0].dart_id, view.revision)).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.binding() > binding)
    finalized, discarded = len(_finalized(env.session)), env.counters["discarded"]
    env.board(4, "UNBEKANNT")
    env.board(5, "LEER")
    env.dart(6, "S5")
    env.board(7, "BELEGT")
    env.board(8, "LEER")                       # vermeintliche Entnahme
    env.dart(9, "S19")                         # nächster Spieler
    env.dart(10, "S18")
    after = env.view()
    assert after.current_visit_id == visit and _codes(after, visit) == []
    assert len(_finalized(env.session)) == finalized
    assert env.counters["discarded"] == discarded + 7
    assert GUARD_TEXT in env.bridge.status()["visit_guard"]
    _manual_then_weiter_then_normal(env, visit, 11)


def test_e78_recapture_with_hits_on_armed_board_discards_automatic_darts(env):
    """Review I (Basis): Board war geschärft; nach Leerbild mit Treffern keine automatischen Darts mehr."""
    from test_live_restart_guard import GUARD_TEXT, _codes, _finalized, _manual_then_weiter_then_normal
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    assert env.view().armed
    succeed(env)
    assert GUARD_TEXT in env.bridge.status()["visit_guard"]
    env.board(3, "LEER", evidence="leerbild_neu")
    env.dart(4, "S19")
    env.dart(5, "S18")
    env.board(6, "BELEGT")
    env.board(7, "LEER")
    view = env.view()
    assert _codes(view, view.current_visit_id) == ["T20"] and view.current_visit_id == "v0001"
    assert len(_finalized(env.session)) == 0
    _manual_then_weiter_then_normal(env, "v0001", 8)
