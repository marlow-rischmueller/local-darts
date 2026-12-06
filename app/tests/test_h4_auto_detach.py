"""HW3/H4, SIMULIERT: Beendetes oder abgebrochenes Spiel löst die Kamerabindung automatisch (Standby).

Nachbearbeitung bleibt möglich: Korrektur nach Spielende öffnet und bindet neu, Ausbullen geht in ein neues
Spiel über, „Test beenden“ (end-test) bleibt idempotent.
"""
from __future__ import annotations

import pytest

from localdarts.game import AbortMatch
from test_live_bridge import Env, Spawner, _app, _server_ready, cfg, changed_binding, play_visit, wait_for
from test_mode_contract import finish_via_api
from localdarts.game.modes.registry import mode_for
from test_server_support import SAME, command, dart, get_state, make_client, new_match, next_visit, ok

BULL = "bull-off-v1"
CAPTURE = "/api/calibration/capture"


@pytest.fixture
def live_app(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    with make_client(app) as client:
        bridge = app.state.live
        wait_for(lambda: bridge.status()["running"], what="Fake-Worker")
        proc = spawner.procs[0]
        _server_ready(bridge, proc)
        yield client, bridge, proc


def _standby_sent_after(proc, binding: int) -> bool:
    return any(m["type"] == "standby" and m["binding"] > binding for m in proc.sent)


def test_abort_releases_binding_and_calibration_is_possible(live_app):
    client, bridge, proc = live_app
    mid = new_match(client)["match_id"]
    binding = proc.binding()
    assert bridge.status()["attached_match"] == mid
    assert ok(command(client, mid, "abort"))["status"] == "ABGEBROCHEN"
    status = bridge.status()
    assert status["attached_match"] is None and status["standby"] is True and status["reason"] == "kein Spiel"
    wait_for(lambda: _standby_sent_after(proc, binding), what="Standby beim Worker")
    # „Test beenden“ bleibt erlaubt und ändert nichts mehr.
    ended = client.post(f"/api/matches/{mid}/end-test", json={}, headers=SAME)
    assert ended.status_code == 200 and ended.json()["live"]["attached_match"] is None
    assert client.post(CAPTURE, json={"confirm_board_empty": True}, headers=SAME).status_code == 202


def test_x01_win_releases_binding_and_correction_after_end_rebinds(live_app):
    client, bridge, proc = live_app
    new_match(client, match_id="x01", players=["A", "B"])
    last, ended = finish_via_api(client, "x01", mode_for("x01-v1").finish_example)
    assert ended["status"] == "BEENDET"
    assert bridge.status()["attached_match"] is None and bridge.status()["standby"] is True

    reopened = ok(command(client, "x01", "correct_dart", dart_id=last["dart_id"], segment="MISS",
                          base_revision=ended["revision"]))
    assert reopened["status"] == "LAEUFT"
    assert bridge.status()["attached_match"] == "x01"


def test_correction_that_keeps_match_finished_does_not_rebind(live_app):
    client, bridge, proc = live_app
    new_match(client, match_id="x01", players=["A", "B"])
    last, ended = finish_via_api(client, "x01", mode_for("x01-v1").finish_example)
    corrected = ok(command(client, "x01", "correct_dart", dart_id=last["dart_id"], segment=last["segment"],
                           position=[0, 166], base_revision=ended["revision"]))
    assert corrected["status"] == "BEENDET"
    assert bridge.status()["attached_match"] is None


def test_bull_off_end_releases_binding_and_follow_up_match_binds(live_app):
    client, bridge, proc = live_app
    mid = "ausbullen"
    new_match(client, match_id=mid, rules_version=BULL)
    assert bridge.status()["attached_match"] == mid
    ok(dart(client, mid, "D25", position=[3, 0]))
    ok(next_visit(client, mid))
    ok(dart(client, mid, "S25", position=[12, 0]))
    ended = ok(next_visit(client, mid))
    assert ended["status"] == "BEENDET"
    assert bridge.status()["attached_match"] is None
    before = proc.binding()

    body = {"players": ["Anna", "Ben"], "bull_off_result": {"match_id": mid, "revision": ended["revision"]}}
    target = client.post("/api/matches", headers=SAME, json=body)
    assert target.status_code == 201, target.text
    follow = target.json()["match_id"]
    assert follow != mid and bridge.status()["attached_match"] == follow
    changed_binding(proc, follow, before)
    assert get_state(client, follow)["status"] == "LAEUFT"


def test_rematch_after_win_binds_new_match(live_app):
    client, bridge, proc = live_app
    new_match(client, match_id="x01", players=["A", "B"])
    finish_via_api(client, "x01", mode_for("x01-v1").finish_example)
    assert bridge.status()["attached_match"] is None
    fresh = new_match(client, players=["A", "B"])["match_id"]
    assert bridge.status()["attached_match"] == fresh


def test_live_checkout_and_takeout_releases_binding(tmp_path):
    """Spielende durch die Bridge selbst (Checkout-Dart, Entnahme)."""
    env = Env(tmp_path, cfg(players=("Anna",), start_score=40))
    try:
        env.start()
        env.ready()
        env.board(1, "LEER")
        binding = env.proc.binding()
        play_visit(env, 2, ["D20"])
        assert env.view().status.name == "BEENDET"
        assert env.bridge.status()["attached_match"] is None
        wait_for(lambda: _standby_sent_after(env.proc, binding), what="Standby beim Worker")
    finally:
        env.close()


def test_notify_changed_for_ended_match_releases_binding(env_bridge):
    """Weg von Bots und HTTP: notify_changed nach Abbruch."""
    env = env_bridge
    env.start()
    env.ready()
    assert env.session.handle(AbortMatch("abbruch", env.clock())).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    assert env.bridge.status()["attached_match"] is None and env.bridge.status()["standby"] is True


def test_running_match_stays_bound(env_bridge):
    env = env_bridge
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    env.bridge.notify_changed(env.mid)
    assert env.bridge.status()["attached_match"] == env.mid


@pytest.fixture
def env_bridge(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()
