"""F3.10c2 und RULE-005: Zufallsziele, Wertung und Moduskonfiguration."""

from contextlib import closing

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, OperatingMode, VisitPhase
from localdarts.server.serialize import state_json
from localdarts.storage import EventStore, GameSession
from test_server_support import SAME, client, clock, get_state, new_match  # noqa: F401


MODE = "cricket-random-v1"
RANDOM_MODES = (MODE, "cricket-hidden-v1")
NEW_MODES = ("cricket-tactics-v1", *RANDOM_MODES)
EXAMPLE_ID = "cricket-example"
EXAMPLE_TARGETS = "1: 0 · 3: 0 · 6: 0 · 8: 0 · 9: 0 · 19: 0 · Bull: 0"


def cricket(mode=MODE, match_id=EXAMPLE_ID, players=("A", "B"), **options):
    return GameDriver(MatchConfig(match_id, players, rules_version=mode, **options))


def details(view):
    return [card["detail"] for card in view.presentation["cards"].values()]


def test_default_targets_are_shared_visible_unique_and_vary_with_match_id(client):
    state = new_match(client, match_id=EXAMPLE_ID, players=["A", "B", "C", "D"], rules_version=MODE)
    assert [card["detail"] for card in state["presentation"]["cards"].values()] == [EXAMPLE_TARGETS] * 4
    another = cricket(match_id="another-seed")
    assert details(another.view) == ["1: 0 · 4: 0 · 7: 0 · 11: 0 · 15: 0 · 19: 0 · Bull: 0"] * 2
    same = cricket(players=("C", "B", "D", "A"))
    assert details(same.view) == [EXAMPLE_TARGETS] * 4


def test_random_uses_standard_scoring_and_confirms_win():
    game = cricket(target_count=3, include_bull=0)
    assert details(game.view) == ["3: 0 · 9: 0 · 19: 0"] * 2
    assert game.play("D25").effect == "0 Marks · 0 Punkte"
    assert game.play("T19").effect == "3 Marks · 0 Punkte"
    assert game.play("D19").effect == "0 Marks · 38 Punkte"
    game.advance()
    game.play("T19")
    game.advance()
    game.throws("T19", "T3")
    finish = game.play("T9")
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.view.winner is None
    game.advance()
    assert (game.view.status, game.view.winner, game.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 38, "B": 0},
    )
    assert game.correct(finish.dart_id, "T20").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    assert details(game.view) == ["3: 3 · 9: 0 · 19: 3", "3: 0 · 9: 0 · 19: 3"]


@pytest.mark.parametrize("mode", RANDOM_MODES)
def test_targets_survive_replay_and_restoration(mode, tmp_path):
    cfg = MatchConfig(EXAMPLE_ID, ("A", "B"), rules_version=mode)
    game = GameDriver(cfg)
    path = tmp_path / "cricket.db"
    with closing(EventStore(path)) as store:
        session = GameSession.start(store, cfg, 1)

        def persist(command, outcome):
            assert session.handle(command) == outcome
            assert session.state() == game.view
            assert Match.replay(game.match.events).state() == game.view

        game.after_send = persist
        game.play("D3")
        game.advance()
        other = game.play("S25")
        assert game.correct(other.dart_id, "T19").status == "ACCEPTED"
        snapshot = state_json(game.view)
        expected = ["1: 0 · 3: 2 · 6: 0 · 8: 0 · 9: 0 · 19: 0 · Bull: 0",
                    "1: 0 · 3: 0 · 6: 0 · 8: 0 · 9: 0 · 19: 3 · Bull: 0"]
        if mode == "cricket-hidden-v1":
            expected = ["3: 2 · 19: 0" + " · ?" * 5, "3: 0 · 19: 3" + " · ?" * 5]
        assert details(game.view) == expected

    with closing(EventStore(path)) as store:
        assert state_json(store.load_match(cfg.match_id).state()) == snapshot
        resumed = GameSession.resume(store, cfg.match_id, 10)
        assert resumed.state().mode is OperatingMode.RECOVERY_PRUEFUNG
        assert details(resumed.state()) == expected
        game.match = Match.replay(resumed.events)
        game.after_send = lambda cmd, outcome: resumed.handle(cmd)
        game.play("T6")
        assert resumed.events == game.match.events
        assert "6: 3" in details(resumed.state())[1]
        assert Match.replay(store.load_events(cfg.match_id)).state() == game.view


@pytest.mark.parametrize("mode", RANDOM_MODES)
def test_random_variants_reach_limit_with_open_targets(mode):
    game = cricket(mode, rounds=5)
    game.throws("T19", "S19")
    game.advance()
    game.throws("T3", "T9")
    game.advance()
    for _ in range(7):
        game.advance()
    assert game.view.status is MatchStatus.LAEUFT
    game.advance()
    assert (game.view.status, game.view.winner, game.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 19, "B": 0},
    )


@pytest.mark.parametrize("mode", RANDOM_MODES)
@pytest.mark.parametrize(("count", "bull", "rounds"), [(3, 0, 5), (10, 1, 50)])
def test_option_boundaries(client, mode, count, bull, rounds):
    state = new_match(client, match_id=EXAMPLE_ID, rules_version=mode,
                      target_count=count, include_bull=bull, rounds=rounds)
    parts = state["presentation"]["cards"]["Anna"]["detail"].split(" · ")
    if mode == MODE:
        expected = [3, 9, 19] if count == 3 else [1, 3, 5, 6, 8, 9, 12, 15, 16, 19]
        assert parts == [f"{number}: 0" for number in expected] + (["Bull: 0"] if bull else [])
    else:
        assert parts == ["?"] * (count + bull)
    assert state["presentation"]["progress"] == f"Runde 1 von {rounds}"


@pytest.mark.parametrize("mode", RANDOM_MODES)
@pytest.mark.parametrize(("option", "value"), [
    ("target_count", 2), ("target_count", 11), ("target_count", "6"), ("target_count", 6.0),
    ("target_count", True), ("target_count", None), ("include_bull", -1), ("include_bull", 2),
    ("include_bull", "1"), ("include_bull", True), ("include_bull", None),
])
def test_invalid_random_options(client, mode, option, value):
    with pytest.raises(ValueError):
        cricket(mode, **{option: value})
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "rules_version": mode, option: value,
    }).status_code == 422


@pytest.mark.parametrize("mode", NEW_MODES)
@pytest.mark.parametrize("rounds", [4, 51, True, "20", 5.0])
def test_invalid_round_limits(client, mode, rounds):
    with pytest.raises(ValueError):
        cricket(mode, rounds=rounds)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "rules_version": mode, "rounds": rounds,
    }).status_code == 422


@pytest.mark.parametrize("mode", NEW_MODES)
def test_preview_descriptions_and_minimum_lineup(client, mode):
    response = client.get("/api/modes")
    assert response.status_code == 200
    modes = {row["rules_version"]: row for row in response.json()["modes"]}
    spec = modes[mode]
    assert spec["status"] == "freigegeben" and spec["teams"] is False and spec["bots"] is False
    assert spec["minimum_players"] == 2
    assert spec["form_id"] == mode.removesuffix("-v1")
    assert len({item["form_id"] for item in modes.values()}) == len(modes)
    fields = [{
        "name": "rounds", "label": "Rundenlimit", "default": 20, "minimum": 5, "maximum": 50, "type": "integer",
        "none_label": "Kein Limit",
    }]
    if mode in RANDOM_MODES:
        fields.extend([
            {"name": "target_count", "label": "Anzahl Zahlen", "default": 6,
             "minimum": 3, "maximum": 10, "type": "integer"},
            {"name": "include_bull", "label": "Bull als Ziel", "default": 1, "type": "integer",
             "choices": [{"value": 0, "label": "Ohne Bull"}, {"value": 1, "label": "Mit Bull"}]},
        ])
    assert spec["fields"] == fields
    existing = new_match(client, match_id="existing", players=["A"])
    with pytest.raises(ValueError, match="2"):
        cricket(mode, players=("A",))
    for lineup in ({"players": ["A"]}, {"lineup": [{"slot": 1, "guest_name": "A"}]}):
        assert client.post("/api/matches", headers=SAME, json={
            **lineup, "rules_version": mode, "replace_match_ids": ["existing"],
        }).status_code == 422
        assert get_state(client, "existing") == existing
