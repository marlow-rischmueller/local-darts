"""F3.11 B: Ausbullen über dieselben Kommandos und Events wie reguläre Partien."""

from contextlib import closing

import pytest

from helpers import GameDriver
from localdarts.game import BoardState, Match, MatchConfig, MatchStatus, RemoveDart
from localdarts.game.modes.registry import mode_for
from localdarts.storage import EventStore, GameSession
from test_bots_server import _start as start_bot_match
from test_live_bridge import Env, Spawner, _app, _server_line, _server_ready, changed_binding, wait_for
from test_mode_contract import finish_via_api
from test_server_support import (  # noqa: F401
    SAME, client, clock, command, dart, get_state, make_app, make_client, new_match, next_visit, ok,
)

BULL = "bull-off-v1"


def test_x01_checkout_can_reopen_after_aborted_bull_off(client, monkeypatch):
    new_match(client, match_id="x01", players=["A", "B"])
    last, ended = finish_via_api(client, "x01", mode_for("x01-v1").finish_example)
    new_match(client, match_id="ausbullen", rules_version=BULL)
    fields = {"dart_id": last["dart_id"], "segment": "MISS", "base_revision": ended["revision"]}
    store = client.app.state.matches.store
    events = store.load_events("x01")
    blocked = command(client, "x01", "correct_dart", **fields)
    assert blocked.status_code == 409 and blocked.json()["reason"] == "match_reopen_blocked"
    assert get_state(client, "x01") == ended and store.load_events("x01") == events

    assert ok(command(client, "ausbullen", "abort"))["status"] == "ABGEBROCHEN"
    attached = []
    monkeypatch.setattr(client.app.state.live, "attach", attached.append)
    reopened = ok(command(client, "x01", "correct_dart", **fields))
    assert reopened["status"] == "LAEUFT" and reopened["winner"] is None
    assert store.unfinished_matches() == ("x01",)
    assert attached == ["x01"]


def test_finished_x01_position_correction_during_calibration_leaves_worker_in_standby(tmp_path):
    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client:
        new_match(client, match_id="x01", players=["A", "B"])
        last, ended = finish_via_api(client, "x01", mode_for("x01-v1").finish_example)
        assert client.post("/api/matches/x01/end-test", headers=SAME, json={}).status_code == 200
        wait_for(lambda: bridge.status()["running"], what="Fake-Worker im Standby")
        _server_ready(bridge, spawner.procs[0])
        calibration = client.post("/api/calibration/capture", headers=SAME, json={"confirm_board_empty": True})
        assert calibration.status_code == 202

        corrected = ok(command(client, "x01", "correct_dart", dart_id=last["dart_id"], segment=last["segment"],
                               position=[0, 166], base_revision=ended["revision"]))
        assert corrected["status"] == "BEENDET" and corrected["winner"] == "A"
        assert corrected["darts"][-1]["corrected_position"] == [0, 166]
        assert get_state(client, "x01") == corrected

        reopened = command(client, "x01", "correct_dart", dart_id=last["dart_id"], segment="MISS",
                           base_revision=corrected["revision"])
        assert reopened.status_code == 409 and reopened.json()["detail"] == "calibration_in_progress"
        assert get_state(client, "x01") == corrected
        assert bridge.calibration_in_progress() and bridge.status()["attached_match"] is None


def test_bot_plays_after_x01_checkout_correction_and_aborted_bull_off(tmp_path, clock):
    with make_client(make_app(tmp_path, clock, bot_interval=60)) as client:
        mid = start_bot_match(client)["match_id"]
        matches = client.app.state.matches
        for _ in range(3):
            ok(dart(client, mid, "T20"))
        assert ok(next_visit(client, mid))["current_player"] == "Bot 80"
        for _ in range(4):
            assert matches.play_bot() == mid
        assert get_state(client, mid)["current_player"] == "Anna"
        for segment in ("T20", "T11", "D14"):
            last = ok(dart(client, mid, segment))["darts"][-1]
        ended = ok(next_visit(client, mid))
        assert ended["status"] == "BEENDET" and ended["winner"] == "Anna"

        new_match(client, match_id="ausbullen", rules_version=BULL)
        assert ok(command(client, "ausbullen", "abort"))["status"] == "ABGEBROCHEN"
        reopened = ok(command(client, mid, "correct_dart", dart_id=last["dart_id"], segment="MISS",
                              base_revision=ended["revision"]))
        assert reopened["status"] == "LAEUFT"
        bot_turn = ok(next_visit(client, mid))
        assert bot_turn["current_player"] == "Bot 80"
        assert matches.play_bot() == mid
        hit = get_state(client, mid)["darts"][-1]
        assert hit["source"] == "BOT" and hit["visit_id"] == bot_turn["current_visit_id"]


def game_for(*players, **options):
    return GameDriver(MatchConfig("ausbullen", players, rules_version=BULL, **options))


def bull_view(game):
    return game.view.presentation["bull_off"]


def throw(game, player, segment, radius, *, takeout=False, uncertain=False):
    assert game.view.current_player == player
    if takeout:
        game.arm()
        dart = game.play_auto(segment, position=(radius, 0), uncertain=uncertain)
    else:
        dart = game.play(segment, position=(radius, 0))
    assert bull_view(game)["distance_mm"] == radius
    assert game.record("D25", position=(0, 0)).status == "REJECTED"
    if takeout:
        assert game.observe(BoardState.LEER_VERIFIZIERT).status == "ACCEPTED"
    else:
        game.advance()
    assert Match.replay(game.match.events).state() == game.view
    return dart


def assert_order(game, *players):
    assert game.view.status is MatchStatus.BEENDET
    assert game.view.winner == players[0]
    assert tuple(bull_view(game)["order"]) == players


@pytest.mark.parametrize("throws, expected", [
    ((("MISS", 180), ("S20", 35), ("S25", 14), ("D25", 5)), ("D", "C", "B", "A")),
    ((("D25", 5), ("S20", 33), ("S20", 30), ("S25", 14)), ("A", "D", "C", "B")),
])
def test_ring_distance_miss_and_exact_threshold(throws, expected):
    game = game_for("A", "B", "C", "D")
    for player, (segment, radius) in zip("ABCD", throws, strict=True):
        throw(game, player, segment, radius, takeout=True, uncertain=True)
    assert_order(game, *expected)


@pytest.mark.parametrize("segment, distances", [("D25", (0, 6)), ("S25", (7, 15)), ("MISS", (180, 230))])
def test_same_ring_or_multiple_misses_always_tie(segment, distances):
    game = game_for("A", "B")
    for player, radius in zip("AB", distances, strict=True):
        throw(game, player, segment, radius)
    assert game.view.status is MatchStatus.LAEUFT
    assert tuple(bull_view(game)["throwers"]) == ("A", "B")
    throw(game, "A", "S20", 25)
    throw(game, "B", "S25", 14)
    assert_order(game, "B", "A")


def test_adjacent_distances_form_one_group_and_can_split_over_multiple_rounds():
    game = game_for("A", "B", "C", "D")
    for player, radius in zip("ABCD", (25, 29, 27, 38), strict=True):
        throw(game, player, "S20", radius)
    assert set(bull_view(game)["throwers"]) == {"A", "B", "C"}
    results = {"A": ("D25", 5), "B": ("S20", 35), "C": ("D25", 1)}
    for _ in range(3):
        player = game.view.current_player
        throw(game, player, *results.pop(player))
    assert set(bull_view(game)["throwers"]) == {"A", "C"}
    throw(game, "A", "MISS", 180)
    throw(game, "C", "S20", 120)
    assert_order(game, "C", "A", "B", "D")


def test_two_tied_groups_play_in_rank_order_and_cannot_overtake():
    game = game_for("A", "B", "C", "D")
    for player, segment, radius in (("A", "S25", 15), ("B", "D25", 5),
                                    ("C", "D25", 1), ("D", "S25", 13)):
        throw(game, player, segment, radius)
    throw(game, "B", "MISS", 180)
    throw(game, "C", "S20", 60)
    throw(game, "A", "D25", 0)
    throw(game, "D", "S25", 15)
    assert_order(game, "C", "B", "A", "D")


def test_one_throw_per_team_with_team_names_in_result():
    teams = [{"name": "Rot", "players": ["A", "C"]}, {"name": "Blau", "players": ["B", "D"]}]
    game = game_for("A", "B", "C", "D", teams=teams)
    assert game.view.current_team == "Rot"
    throw(game, "A", "S25", 14)
    assert game.view.current_team == "Blau"
    throw(game, "B", "D25", 4)
    assert_order(game, "Blau", "Rot")


@pytest.mark.parametrize("segment", ["S20", "MISS"])
@pytest.mark.parametrize("repeat", [False, True])
def test_missing_position_blocks_next_and_takeout_until_corrected_or_rethrown(segment, repeat):
    game = game_for("A", "B")
    assert game.next_player().status == "REJECTED"
    game.arm()
    dart = game.play_auto(segment, uncertain=True)
    assert bull_view(game)["distance_mm"] is None
    visit = game.view.current_visit_id
    assert game.next_player().status == "REJECTED"
    assert game.observe(BoardState.LEER_VERIFIZIERT).status == "ACCEPTED"
    assert game.view.board is BoardState.LEER_VERIFIZIERT
    assert game.view.current_visit_id == visit
    if repeat:
        assert game.send(RemoveDart("wiederholen", 10, dart.dart_id, game.view.revision)).status == "ACCEPTED"
        throw(game, "A", "S20", 30, takeout=True)
    else:
        assert game.correct(dart.dart_id, "S20", position=(18, 24)).status == "ACCEPTED"
        assert bull_view(game)["distance_mm"] == 30
        game.advance()
    assert game.view.current_player == "B"
    assert Match.replay(game.match.events).state() == game.view


def test_last_position_correction_changes_order_and_can_create_a_rethrow():
    game = game_for("A", "B")
    throw(game, "A", "S20", 30)
    last = throw(game, "B", "S20", 40)
    assert_order(game, "A", "B")
    assert game.correct(last.dart_id, "S20", position=(25, 0)).status == "ACCEPTED"
    assert_order(game, "B", "A")
    assert game.correct(last.dart_id, "S20", position=(29, 0)).status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT
    assert set(bull_view(game)["throwers"]) == {"A", "B"}
    assert Match.replay(game.match.events).state() == game.view


def test_database_restores_in_progress_tiebreak_and_final_order(tmp_path):
    path = tmp_path / "events.db"
    config = MatchConfig("ausbullen", ("A", "B"), rules_version=BULL)
    game = GameDriver(config)

    def persist(cmd, outcome):
        assert session.handle(cmd) == outcome
        assert session.state() == game.view

    with closing(EventStore(path)) as store:
        session = GameSession.start(store, config, 1)
        game.after_send = persist
        throw(game, "A", "D25", 4)
        throw(game, "B", "D25", 1)
        throw(game, "A", "S25", 12)
        game.play("S20", position=(90, 0))

    with closing(EventStore(path)) as store:
        assert store.load_match(config.match_id).state() == game.view
        session = GameSession.resume(store, config.match_id, 200)
        assert session.state().current_player == "B"
        assert session.state().presentation == game.view.presentation
        assert session.handle(game.next_command()).status == "ACCEPTED"

    with closing(EventStore(path)) as store:
        game.match = store.load_match(config.match_id)
        assert_order(game, "A", "B")


def test_api_creates_hidden_preview_persists_corrections_and_excludes_profile_and_ghost_stats(client):
    profile = client.post("/api/profiles", headers=SAME, json={"name": "Anna"}).json()["profile_id"]
    assert mode_for(BULL).name == "Ausbullen" and mode_for(BULL).status == "vorschau"
    modes = client.get("/api/modes").json()["modes"]
    assert BULL not in {mode["rules_version"] for mode in modes}
    assert client.post("/api/matches", headers=SAME, json={"rules_version": BULL, "players": ["A"]}).status_code == 422
    response = client.post("/api/matches", headers=SAME, json={"rules_version": BULL, "lineup": [
        {"slot": 1, "profile_id": profile}, {"slot": 2, "guest_name": "Ben"},
    ]})
    assert response.status_code == 201, response.text
    mid = response.json()["match_id"]
    state = ok(dart(client, mid, "S20"))
    assert next_visit(client, mid).status_code == 409
    state = ok(command(client, mid, "correct_dart", dart_id=state["darts"][-1]["dart_id"],
                       segment="S20", position=[25, 0], base_revision=state["revision"]))
    assert state["presentation"]["bull_off"]["distance_mm"] == 25
    ok(next_visit(client, mid))
    ok(dart(client, mid, "D25", position=[3, 0]))
    result = ok(next_visit(client, mid))
    assert result["status"] == "BEENDET"
    assert get_state(client, mid) == result
    assert result["presentation"]["bull_off"]["order"] == ["Ben", "Anna"]
    assert client.get("/api/match-setup/last").status_code == 404
    assert client.get(f"/api/matches/{mid}/stats").json()["match"] == {}
    csv = client.get(f"/api/matches/{mid}/stats.csv")
    assert csv.status_code == 200 and len(csv.text.splitlines()) == 1
    totals = client.get(f"/api/profiles/{profile}/stats?mode=all").json()
    assert totals["totals"]["matches"] == 0 and BULL not in totals["modes"]
    with client.app.state.matches.store.read_snapshot() as reader:
        assert reader.recent_terminal_profile_matches(profile, 1) == []
    ghost = client.post("/api/matches", headers=SAME, json={"lineup": [
        {"slot": 1, "guest_name": "Ben"}, {"slot": 2, "ghost_profile_id": profile},
    ]})
    assert ghost.status_code == 422 and ghost.json()["detail"] == "ghost_no_matching_leg"


def test_finished_correction_after_restart_invalidates_previous_result(tmp_path, clock):
    mid = "neustart"
    # Der zweite Server wird erst nach dem Schließen des ersten geöffnet.
    data = tmp_path / "restart"
    with make_client(make_app(data, clock)) as before_restart:
        new_match(before_restart, match_id=mid, rules_version=BULL)
        ok(dart(before_restart, mid, "S20", position=[25, 0]))
        ok(next_visit(before_restart, mid))
        last = ok(dart(before_restart, mid, "S20", position=[35, 0]))["darts"][-1]
        original = ok(next_visit(before_restart, mid))

    with make_client(make_app(data, clock)) as after_restart:
        assert get_state(after_restart, mid) == original
        corrected = ok(command(after_restart, mid, "correct_dart", dart_id=last["dart_id"],
                               segment="S25", position=[12, 0], base_revision=original["revision"]))
        assert corrected["presentation"]["bull_off"]["order"] == ["Ben", "Anna"]
        body = {"players": ["Ben", "Anna"], "bull_off_result": {"match_id": mid, "revision": original["revision"]}}
        stale = after_restart.post("/api/matches", headers=SAME, json=body)
        assert stale.status_code == 409 and stale.json()["detail"] == "bull_off_result_changed"
        body["bull_off_result"]["revision"] = corrected["revision"]
        target = after_restart.post("/api/matches", headers=SAME, json=body)
        assert target.status_code == 201 and target.json()["current_player"] == "Ben"


def test_reopened_bull_off_rebinds_after_restart_and_waits_for_calibration(tmp_path, clock):
    mid = "ausbullen"
    with make_client(make_app(tmp_path, clock)) as client:
        new_match(client, match_id=mid, rules_version=BULL)
        ok(dart(client, mid, "D25", position=[3, 0]))
        ok(next_visit(client, mid))
        last = ok(dart(client, mid, "S25", position=[12, 0]))["darts"][-1]
        ended = ok(next_visit(client, mid))
        assert ended["status"] == "BEENDET"
        fields = {"dart_id": last["dart_id"], "segment": "D25", "position": [5, 0],
                  "base_revision": ended["revision"]}

    spawner = Spawner()
    app = _app(tmp_path, spawner)
    bridge = app.state.live
    with make_client(app) as client:
        wait_for(lambda: bridge.status()["running"], what="Fake-Worker im Standby")
        proc = spawner.procs[0]
        _server_ready(bridge, proc)
        assert bridge.status()["attached_match"] is None
        calibration = client.post("/api/calibration/capture", headers=SAME, json={"confirm_board_empty": True})
        assert calibration.status_code == 202
        saved = app.state.matches.store.load_events(mid)
        blocked = command(client, mid, "correct_dart", **fields)
        assert blocked.status_code == 409 and blocked.json()["detail"] == "calibration_in_progress"
        assert get_state(client, mid) == ended and app.state.matches.store.load_events(mid) == saved
        assert bridge.status()["attached_match"] is None
        _server_line(bridge, proc, {"type": "calibration_result", "request_id": calibration.json()["request_id"],
                                    "ok": False, "cameras": {}, "reason": "Simulationsende"})
        assert not bridge.calibration_in_progress()

        reopened = ok(command(client, mid, "correct_dart", **fields))
        assert reopened["status"] == "LAEUFT" and reopened["presentation"]["bull_off"]["rethrow"]
        assert bridge.status()["attached_match"] == mid
        binding = changed_binding(proc, mid, 0)
        _server_line(bridge, proc, {"type": "status", "ready": True, "binding": binding})
        _server_line(bridge, proc, {"type": "board", "seq": 1, "board": "LEER", "binding": binding,
                                    "evidence": "simuliert"})
        _server_line(bridge, proc, {"type": "dart", "seq": 2, "segment": "D25", "quality": "SICHER",
                                    "x_mm": 3, "y_mm": 4, "binding": binding})
        active = get_state(client, mid)
        assert active["darts"][-1]["visit_id"] == reopened["current_visit_id"]
        assert active["darts"][-1]["source"] == "AUTOMATISCH"
        assert active["presentation"]["bull_off"]["distance_mm"] == 5


def test_bridge_books_uncertain_position_and_takeout_finalizes(tmp_path):
    config = MatchConfig("ausbullen", ("A", "B"), rules_version=BULL)
    env = Env(tmp_path, config)
    try:
        env.start()
        env.ready()
        env.board(1, "LEER")
        env.dart(2, "D25", quality="UNSICHER", x_mm=3, y_mm=4)
        assert env.view().darts[-1].uncertain
        assert env.view().presentation["bull_off"]["distance_mm"] == 5
        env.board(3, "LEER")
        assert env.view().current_player == "B"
        assert env.store.load_match(config.match_id).state() == env.view()
    finally:
        env.close()
