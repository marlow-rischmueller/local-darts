"""Vorschauregeln für Monster Hunt am öffentlichen Spielvertrag."""

import math
from contextlib import closing

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.state import VisitPhase
from localdarts.server.serialize import state_json
from localdarts.storage import EventStore, GameSession
from test_server_support import SAME, client, clock, command, ok  # noqa: F401


VERSION = "monster-hunt-v1"


def hunt(match_id="arcade-hunt-107",  # Lineup aus SHA-256-Ziehung (PURE-02)
          players=("A",), **options):
    return GameDriver(MatchConfig(match_id, players, rules_version=VERSION, **options))


def monster(game):
    return game.view.presentation["arcade"]["monster"]


def center(target):
    return (target["x"], target["y"])


def test_round_is_shared_between_players_and_seed_is_match_specific():
    game = hunt(players=("A", "B"))
    start = monster(game)
    assert start["kind"] == "bat" and center(start) == pytest.approx((-30.415, -87.045), abs=0.001)
    assert monster(hunt()) == start
    assert monster(hunt("arcade-hunt-other")) != start
    assert game.play("S20", position=(-30.415, -87.045)).effect == "Kopftreffer · +180 Punkte"
    assert monster(game) != start
    game.advance()
    assert game.view.current_player == "B" and monster(game) == start
    game.advance()
    assert game.view.current_player == "A" and monster(game) != start


def test_graze_costs_one_life_and_final_hit_advances_target():
    game = hunt(difficulty="LEICHT")
    for _ in range(5):
        target = monster(game)
        if target["hp"] == 2:
            break
        game.advance()
    assert target["hp"] == 2
    x, y = center(target)
    edge = (x + 0.99 * target["radius"], y)
    assert game.play("S20", position=edge).effect == "Streiftreffer · noch 1 Leben"
    assert monster(game)["hp"] == 1
    assert game.view.scores == {"A": 0}
    assert game.play("S20", position=edge).effect == f"Monster besiegt · +{target['value']} Punkte"
    assert game.view.scores == {"A": target["value"]}
    assert monster(game)["index"] == 2


def test_miss_grows_and_devalues_target_then_explicit_position_counts():
    game = hunt()
    before = monster(game)
    assert game.play("MISS").effect == "Fehlwurf · Monster wächst"
    target = monster(game)
    assert target["radius"] == pytest.approx(before["radius"] * 1.2)
    assert target["value"] < before["value"]
    assert target["hp"] == before["hp"]
    dart = game.play("S1", position=center(target))
    assert dart.effect == f"Kopftreffer · +{round(target['value'] * 1.5 / 5) * 5} Punkte"


def test_walker_changes_angle_by_28_degrees_after_a_miss():
    for seed in range(20):
        game = hunt(f"walker-{seed}", difficulty="SCHWER")
        before = monster(game)
        if before["kind"] == "bat":
            break
    assert before["kind"] == "bat"
    game.play("MISS")
    x, y = center(before)
    step = math.radians(28)
    assert center(monster(game)) == pytest.approx(
        (x * math.cos(step) + y * math.sin(step), y * math.cos(step) - x * math.sin(step))
    )


@pytest.mark.parametrize("segment, field_center", [
    ("S20", (0.0, 134.7)), ("T20", (0.0, 103.4)), ("D20", (0.0, 166.0)),
    ("S25", (0.0, 11.125)), ("D25", (0.0, 0.0)),
])
def test_typed_field_and_its_position_produce_same_effect(segment, field_center):
    typed, located = hunt(), hunt()
    assert typed.play(segment).effect == located.play(segment, position=field_center).effect
    assert monster(typed) == monster(located)


def test_typed_triple_center_can_defeat_a_monster():
    game = hunt()
    assert game.play("T19").effect == "Monster besiegt · +120 Punkte"


def test_field_correction_rescores_following_darts_and_preserves_visits_on_restore(tmp_path):
    config = MatchConfig("arcade-hunt", ("A", "B"), rules_version=VERSION)
    game = GameDriver(config)
    path = tmp_path / "arcade.db"
    with closing(EventStore(path)) as store:
        session = GameSession.start(store, config, 1)

        def persist(command, outcome):
            assert session.handle(command) == outcome
            assert session.state() == game.view
            assert Match.replay(game.match.events).state() == game.view

        game.after_send = persist
        first_target = monster(game)
        first = game.play("S20", position=center(first_target))
        following = game.play("S20", position=center(monster(game)))
        game.advance()
        game.play("S20", position=center(monster(game)))
        game.advance()
        identity = [(d.dart_id, d.visit_id, d.player, d.slot) for d in game.view.darts]
        points = game.view.scores.copy()

        assert game.correct(first.dart_id, "MISS").status == "ACCEPTED"
        assert [(d.dart_id, d.visit_id, d.player, d.slot) for d in game.view.darts] == identity
        assert game.view.darts[0].effect == "Fehlwurf · Monster wächst"
        assert game.view.darts[1].dart_id == following.dart_id
        assert game.view.darts[1].effect != following.effect
        assert game.view.scores["B"] == points["B"]
        assert game.view.current_player == "A"
        snapshot = state_json(game.view)

    with closing(EventStore(path)) as store:
        assert store.load_match(config.match_id).events == game.match.events
        assert state_json(store.load_match(config.match_id).state()) == snapshot


def test_five_rounds_finale_and_finish_confirmation():
    game = hunt(players=("A", "B"), rounds=5)
    assert game.play("S19", position=(-30.415, -87.045)).score_after == 180
    for _ in range(8):
        game.advance()
    finale = 0
    for _ in range(3):
        target = monster(game)
        old_score = game.view.scores["A"]
        game.play("S20", position=center(target))
        assert game.view.scores["A"] - old_score == 2 * round(target["value"] * 1.5 / 5) * 5
        finale += game.view.scores["A"] - old_score
    assert monster(game) is None
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    game.advance()
    final = game.play("MISS")
    assert game.view.status is MatchStatus.LAEUFT
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.view.scores == {"A": 180 + finale, "B": 0}
    assert game.correct(final.dart_id, "S20").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT
    game.advance()
    assert game.view.winner == "A"


@pytest.mark.parametrize("rounds", [4, 6, 9, 11, 5.0, True, "5"])
def test_invalid_round_choices(rounds):
    with pytest.raises(ValueError):
        hunt(rounds=rounds)


def test_monster_api_options_and_player_limits(client):
    response = client.get("/api/modes")
    spec = next((mode for mode in response.json()["modes"] if mode["rules_version"] == VERSION), None)
    assert spec is not None
    assert (spec["name"], spec["status"], spec["teams"], spec["bots"]) == ("Monster Hunt", "freigegeben", False, False)
    options = {field["name"]: field for field in spec["fields"]}
    assert options["rounds"]["default"] == 8
    assert [choice["value"] for choice in options["rounds"]["choices"]] == [5, 8, 10]
    assert options["difficulty"]["default"] == "MITTEL"
    assert [choice["value"] for choice in options["difficulty"]["choices"]] == ["LEICHT", "MITTEL", "SCHWER"]
    for players in ([], list("ABCDE")):
        assert client.post("/api/matches", headers=SAME, json={
            "players": players, "rules_version": VERSION,
        }).status_code == 422
    for players, rounds, difficulty in [(["A"], 5, "LEICHT"), (list("ABCD"), 10, "SCHWER")]:
        state = client.post("/api/matches", headers=SAME, json={
            "players": players, "rules_version": VERSION, "rounds": rounds, "difficulty": difficulty,
        })
        assert state.status_code == 201
        assert state.json()["scores"] == dict.fromkeys(players, 0)
        ok(command(client, state.json()["match_id"], "abort"))
    for difficulty in ("EINFACH", 1, None):
        with pytest.raises(ValueError):
            hunt(difficulty=difficulty)
