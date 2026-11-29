"""P1.1 mit echter Bridge, echten Spielzuständen und Fake-Worker ohne Hardware."""
from __future__ import annotations

import threading

import pytest

from localdarts.game import BoardState, ManualNext, RecordDart, Source, parse_segment
from test_live_bridge import Spawner, _app, _server_line, cfg, changed_binding, env, wait_for  # noqa: F401 - fixture
from test_server_support import OWN_ORIGIN, SAME, WS_BASE, command, get_state, make_client, new_match, ok, seed_legacy_match


def test_b1_switch_and_late_board_or_dart_keep_one_process(env):
    other = env.add_match(cfg("B"))
    env.start()
    proc = env.proc
    a = proc.binding()
    env.ready()
    env.board(1, "LEER")
    a_before, b_before = env.view(), other.state()

    assert env.bridge.attach("B")
    b = changed_binding(proc, "B", a)
    assert env.bridge.status()["ready"] is False
    env.line({"type": "status", "ready": True, "binding": a})
    assert env.bridge.status()["ready"] is False
    env.line({"type": "status", "ready": True, "binding": b})
    env.board(2, "LEER", binding=a)
    env.dart(3, binding=a)
    assert env.counters["stale"] == 2
    assert env.view() == a_before and other.state() == b_before
    env.board(4, "LEER", binding=b)
    env.dart(5, "S5", binding=b)
    assert [d.raw_segment.code for d in other.state().darts] == ["S5"]
    assert env.spawner.procs == [proc] and proc.stops() == 0 and proc.poll() is None
    assert env.counters["restarts"] == 0


def test_b2_switch_back_requires_a_new_empty_board(env):
    env.add_match(cfg("B"))
    env.start()
    proc = env.proc
    a = proc.binding()
    env.ready()
    env.board(1, "LEER")
    assert env.view().armed
    assert env.bridge.attach("B")
    b = changed_binding(proc, "B", a)
    assert env.bridge.attach(env.mid)
    a_new = changed_binding(proc, env.mid, b)
    assert not env.view().armed
    env.line({"type": "status", "ready": True, "binding": a_new})
    env.board(2, "LEER", binding=a)
    env.board(3, "LEER", binding=b)
    env.dart(4, binding=a_new)
    assert not env.view().armed and not env.view().darts
    env.board(5, "UNBEKANNT", evidence="leerbild_bestaetigen")
    capture = env.bridge.reference_recapture(
        env.mid, confirmed=True, base_revision=env.view().revision,
        reference_context_id=env.bridge.status()["reference_context_id"])
    wait_for(lambda: any(m["type"] == "reference_recapture" and m["request_id"] == capture["request_id"]
                         for m in proc.sent), what="Leerbildaufnahme beim Worker")

    # Der Worker hat die Referenz übernommen. Der manuelle Dart überholt
    # jedoch die Erfolgsantwort und ihr LEER auf dem Weg zur Bridge.
    visit = env.view().current_visit_id
    assert env.session.handle(RecordDart("manuell", env.clock(), visit, parse_segment("S20"),
                                        Source.MANUELL)).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: proc.binding() > capture["binding"], what="Bindung nach manuellem Dart")
    status = env.bridge.status()
    assert status["reference_recapture"]["outcome"] == "unknown" and status["visit_guard"] is None
    stale = env.counters["stale"]
    env.line({"type": "reference_recapture", "binding": capture["binding"], "request_id": capture["request_id"],
              "state": "succeeded", "message": "Leerbild übernommen"})
    env.board(6, "LEER", binding=capture["binding"], evidence="leerbild_neu")
    assert env.counters["stale"] == stale + 2

    # Bewegung kann eine LEER-Wiederholung unter der neuen Marke verhindern.
    # BELEGT darf trotz des bereits manuell ergänzten Darts nicht schärfen.
    env.board(7, "BELEGT")
    assert not env.view().armed
    env.board(8, "LEER")
    assert env.view().armed
    assert env.view().current_visit_id == visit
    assert env.spawner.procs == [proc] and not proc.stops()


def test_delayed_empty_reference_confirmation_is_rejected_after_returning_to_same_match(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client:
        mid = new_match(client, match_id="A")["match_id"]
        wait_for(lambda: spawner.procs, what="Worker")
        proc = spawner.procs[0]
        first_binding = proc.binding()
        _server_line(bridge, proc, {"type": "status", "ready": True, "binding": first_binding})
        _server_line(bridge, proc, {"type": "board", "seq": 1, "binding": first_binding,
                                   "board": "UNBEKANNT", "evidence": "leerbild_bestaetigen"})
        old_live = client.get("/api/live").json()
        assert old_live["board_evidence"] == "leerbild_bestaetigen"
        with client.websocket_connect(f"{WS_BASE}/ws/matches/{mid}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["type"] == "state"
            live_message = ws.receive_json()
            assert live_message["type"] == "live"
            old_context_id = live_message["live"].get("reference_context_id")
            assert old_context_id == old_live.get("reference_context_id")
        payload = {"confirmed": True, "base_revision": get_state(client, mid)["revision"], "request_id": "a" * 32}
        # Ein Client ohne das Feld nutzt auf der Basis das bisherige Schema.
        delayed = {**payload, "reference_context_id": old_context_id} if old_context_id is not None else payload

        other = seed_legacy_match(client, "B", ("Anna", "Ben"))
        assert client.post(f"/api/matches/{other}/resume", json={}, headers=SAME).status_code == 200
        other_binding = changed_binding(proc, other, first_binding)
        other_live = client.get("/api/live").json()
        assert client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME).status_code == 200
        current_binding = changed_binding(proc, mid, other_binding)
        _server_line(bridge, proc, {"type": "status", "ready": True, "binding": current_binding})
        _server_line(bridge, proc, {"type": "board", "seq": 2, "binding": current_binding,
                                   "board": "UNBEKANNT", "evidence": "leerbild_bestaetigen"})
        current = client.get("/api/live").json()
        view, sent = get_state(client, mid), list(proc.sent)
        assert view["revision"] == payload["base_revision"] and not view["armed"]
        assert current["board_evidence"] == "leerbild_bestaetigen" and current["reference_recapture"] is None

        # Auf dem Board könnte jetzt ein Dart stecken. Die alte Bestätigung
        # darf den Worker überhaupt nicht zur Übernahme auffordern.
        url = f"/api/matches/{mid}/reference-recapture"
        for rejected in (delayed, payload, {**payload, "reference_context_id": None}):
            result = client.post(url, json=rejected, headers=SAME)
            assert result.status_code == 409, result.text
            assert "Ansicht veraltet" in result.json()["detail"]
            assert get_state(client, mid) == view and proc.sent == sent
            assert client.get("/api/live").json() == current
        context_id = current["reference_context_id"]
        assert old_context_id and len({old_context_id, context_id, other_live["reference_context_id"]}) == 3
        accepted = client.post(url, json={**payload, "reference_context_id": context_id}, headers=SAME)
        assert accepted.status_code == 202, accepted.text
        wait_for(lambda: any(m.get("request_id") == payload["request_id"] for m in proc.sent), what="aktueller Auftrag")
        assert get_state(client, mid) == view
        assert client.get("/api/live").json()["reference_context_id"] == context_id


@pytest.mark.parametrize("with_dart", [False, True], ids=["leer", "dart-im-durchgang"])
def test_b3_end_test_new_match_and_resume_keep_worker_and_guard_existing_darts(tmp_path, with_dart):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    with make_client(app) as client:
        wait_for(lambda: spawner.procs, what="Worker")
        proc = spawner.procs[0]
        bridge = app.state.live
        a = new_match(client)["match_id"]
        original_a = proc.binding()
        proc.feed({"type": "status", "ready": True, "binding": original_a})
        proc.feed({"type": "board", "seq": 1, "binding": original_a, "board": "LEER"})
        wait_for(lambda: get_state(client, a)["armed"], what="geschärftes Board in A")
        if with_dart:
            proc.feed({"type": "dart", "seq": 2, "binding": original_a, "segment": "S20", "quality": "SICHER",
                       "x_mm": 0, "y_mm": 0})
            wait_for(lambda: get_state(client, a)["darts"], what="aktiver Dart für E-78")
        a_before = get_state(client, a)
        assert a_before["board"] == ("BELEGT_VERIFIZIERT" if with_dart else "LEER_VERIFIZIERT")
        b = seed_legacy_match(client, "B", ("Anna", "Ben"))
        assert client.post(f"/api/matches/{b}/resume", json={}, headers=SAME).status_code == 200
        b_binding = changed_binding(proc, b, original_a)
        ok(command(client, b, "abort"))
        response = client.post(f"/api/matches/{b}/end-test", json={}, headers=SAME)
        assert response.status_code == 200, response.text
        status = response.json()["live"]
        assert status["running"] and not status["ready"] and status["reason"] == "kein Spiel"
        wait_for(lambda: any(m["type"] == "standby" for m in proc.sent), what="Standby beim Worker")
        standby = [m["binding"] for m in proc.sent if m["type"] == "standby"][-1]
        assert standby > b_binding

        c = seed_legacy_match(client, "C", ("Anna", "Ben"))
        assert client.post(f"/api/matches/{c}/resume", json={}, headers=SAME).status_code == 200
        c_binding = changed_binding(proc, c, standby)
        assert not get_state(client, c)["armed"]
        assert client.post(f"/api/matches/{a}/resume", json={}, headers=SAME).status_code == 200
        a_binding = changed_binding(proc, a, c_binding)
        assert bool(bridge.status()["visit_guard"]) is with_dart
        before = bridge.status()["counters"]["lines"]
        proc.feed({"type": "status", "ready": True, "binding": a_binding})
        for seq, binding in enumerate((original_a, c_binding), start=3):
            proc.feed({"type": "board", "seq": seq, "binding": binding, "board": "LEER"})
        wait_for(lambda: bridge.status()["counters"]["lines"] == before + 3, what="alte Zeilen")
        if with_dart:
            proc.feed({"type": "board", "seq": 5, "binding": a_binding, "board": "LEER"})
            proc.feed({"type": "dart", "seq": 6, "binding": a_binding, "segment": "S5", "quality": "SICHER",
                       "x_mm": 0, "y_mm": 0})
            wait_for(lambda: bridge.status()["counters"]["lines"] == before + 5, what="geschützte Zeilen")
            assert get_state(client, a) == a_before
        else:
            state = get_state(client, a)
            assert not state["armed"] and not state["darts"]
            proc.feed({"type": "board", "seq": 5, "binding": a_binding, "board": "LEER"})
            wait_for(lambda: get_state(client, a)["armed"], what="neuer Leer-Nachweis nach Fortsetzen")
        assert spawner.procs == [proc] and not proc.stops()


def test_b4_crash_in_standby_and_immediately_after_rearm_restarts_without_leer(env):
    assert env.bridge.status()["reference_context_id"] is None
    env.start()
    env.ready()
    env.board(1, "LEER")
    first_id = env.bridge.status()["reference_context_id"]
    assert first_id
    a_before = env.view()
    first = env.proc
    env.bridge.detach()
    wait_for(lambda: any(m["type"] == "standby" for m in first.sent), timeout=2, what="Standby")
    standby_id = env.bridge.status()["reference_context_id"]
    assert standby_id and standby_id != first_id
    first.end(17)
    wait_for(lambda: env.waits == [1], what="Backoff im Standby")
    offline = env.bridge.status()
    assert offline["reference_context_id"] is None
    assert offline["notice"] == "worker_ausfall" and offline["reason"] == "Worker beendet"
    assert env.view() == a_before
    env.gate.release()
    wait_for(lambda: len(env.spawner.procs) == 2, what="Neustart im Standby")
    second = env.proc
    wait_for(lambda: any(m["type"] == "standby" for m in second.sent), timeout=2, what="Standby nach Neustart")
    standby = second.sent[-1]["binding"]
    restarted = env.bridge.status()
    restarted_id = restarted["reference_context_id"]
    assert restarted_id and restarted_id not in {first_id, standby_id}
    assert restarted["standby"] and not restarted["ready"] and restarted["reason"] == "kein Spiel"
    assert restarted["notice"] is None
    assert env.bridge.attach(env.mid)
    changed_binding(second, env.mid, standby)
    second.end(17)
    wait_for(lambda: env.waits == [1, 2], what="Backoff direkt nach rearm")
    assert env.view().board is BoardState.UNBEKANNT and not env.view().armed
    assert env.view().current_visit_id == a_before.current_visit_id and not env.view().darts
    env.gate.release()
    wait_for(lambda: len(env.spawner.procs) == 3, what="zweiter Ausfallneustart")
    env.proc.binding()
    final_id = env.bridge.status()["reference_context_id"]
    assert final_id and final_id not in {first_id, standby_id, restarted_id}
    assert not env.view().armed and env.counters["restarts"] == 2


def test_b5_end_test_does_not_stop_but_lifespan_does(tmp_path):
    spawner = Spawner()
    with make_client(_app(tmp_path, spawner)) as client:
        mid = new_match(client)["match_id"]
        wait_for(lambda: spawner.procs, what="Worker")
        proc = spawner.procs[0]
        proc.binding()
        ok(command(client, mid, "abort"))
        assert client.post(f"/api/matches/{mid}/end-test", json={}, headers=SAME).status_code == 200
        assert proc.poll() is None and proc.stops() == 0
    assert proc.poll() == 0 and proc.stops() == 1


def test_visit_guard_clears_on_manual_next_during_restart_backoff(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    env.proc.end(17)
    wait_for(lambda: env.waits == [1], what="erster Backoff")
    env.gate.release()
    wait_for(lambda: len(env.spawner.procs) == 2, what="Neustart")
    env.proc.binding()
    assert env.bridge.status()["visit_guard"]
    env.proc.end(17)
    wait_for(lambda: env.waits == [1, 2], what="zweiter Backoff")
    assert not env.bridge.status()["running"]
    visit = env.view().current_visit_id
    assert env.session.handle(ManualNext("weiter", env.clock(), visit)).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    assert env.view().current_visit_id != visit and env.bridge.status()["visit_guard"] is None


def test_pending_switch_survives_reset_visit_coalescing_with_blocked_pipe(env, monkeypatch):
    env.add_match(cfg("B"))
    env.start()
    proc = env.proc
    a = proc.binding()
    entered, release = threading.Event(), threading.Event()
    original = proc.stdin.write

    def blocked(text):
        entered.set()
        assert release.wait(5)
        return original(text)

    monkeypatch.setattr(proc.stdin, "write", blocked)
    try:
        env.bridge.detach()
        assert entered.wait(2), "standby muss am blockierten stdin warten"
        assert env.bridge.attach("B")
    finally:
        release.set()
    changed_binding(proc, "B", a)
    assert [m["type"] for m in proc.sent if m["binding"] > a] == ["standby", "rearm", "reset_visit"]
    assert env.spawner.procs == [proc]
