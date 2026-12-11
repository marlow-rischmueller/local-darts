"""F3.10c1: Cricket Standard, Rundenlimit und gemeinsamer Modusvertrag."""

import hashlib
import json

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from localdarts.server.app import state_json
from test_server_support import SAME, client, clock, get_state, new_match  # noqa: F401


MODE = "cricket-standard-v1"
SCORED_MODES = (MODE, "cricket-cut-throat-v1")
CRICKET_MODES = (*SCORED_MODES, "cricket-no-score-v1")
LIMIT_MODES = (*SCORED_MODES, "cricket-tactics-v1", "cricket-random-v1", "cricket-hidden-v1")


def cricket(mode=MODE, players=("A", "B"), **options):
    return GameDriver(MatchConfig("cricket", players, rules_version=mode, **options))


def test_marks_overflow_bull_and_dead_target():
    game = cricket()
    darts = game.throws("D20", "T20", "T14")
    assert [dart.effect for dart in darts] == ["2 Marks · 0 Punkte", "1 Mark · 40 Punkte", "0 Marks · 0 Punkte"]
    assert game.view.presentation["cards"]["A"] == {
        "value": 40, "detail": "15: 0 · 16: 0 · 17: 0 · 18: 0 · 19: 0 · 20: 3 · Bull: 0",
    }
    game.advance()
    assert game.play("T20").effect == "3 Marks · 0 Punkte"
    game.advance()
    darts = game.throws("T20", "D25", "D25")
    assert [dart.effect for dart in darts] == ["0 Marks · 0 Punkte", "2 Marks · 0 Punkte", "1 Mark · 25 Punkte"]
    assert game.view.presentation["cards"]["A"]["detail"].endswith("20: 3 · Bull: 3")
    assert game.view.scores == {"A": 65, "B": 0}
    game.advance()
    assert game.play("S25").effect == "1 Mark · 0 Punkte"


def test_all_closed_while_behind_then_tied_points_win_on_confirmation():
    game = cricket()
    game.throws("T15", "T16", "T17")
    game.advance()
    game.throws("T20", "S20", "S20")
    game.advance()
    game.throws("T18", "T19", "T20")
    game.advance()
    game.advance()
    game.throws("D25", "S25")
    assert game.view.phase is VisitPhase.OFFEN
    game.advance()
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    game.advance()
    assert game.play("S15").effect == "0 Marks · 15 Punkte"
    winning_dart = game.play("S25")
    assert winning_dart.effect == "0 Marks · 25 Punkte"
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.view.winner is None and game.record("T18").reason == "visit_locked"
    game.advance()
    assert (game.view.status, game.view.winner, game.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 40, "B": 40},
    )
    saved = game.view.darts
    assert game.correct(winning_dart.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    assert game.view.darts[:-1] == saved[:-1]
    assert game.view.darts[-1].effect == "0 Marks · 0 Punkte"
    assert Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize(("a", "b", "winner", "scores"), [
    (("T20", "S20"), ("T19", "T18", "T17"), "A", {"A": 20, "B": 0}),
    (("T20", "S19"), ("T18",), "A", {"A": 0, "B": 0}),
    (("T20",), ("T19",), None, {"A": 0, "B": 0}),
])
def test_limit_ranks_by_highest_points_then_marks(a, b, winner, scores):
    game = cricket(rounds=5)
    game.throws(*a)
    game.advance()
    game.throws(*b)
    game.advance()
    for _ in range(7):
        game.advance()
    assert game.view.status is MatchStatus.LAEUFT
    assert game.view.current_player == "B"
    assert game.view.presentation["progress"] == "Runde 5 von 5"
    game.advance()
    assert (game.view.status, game.view.winner, game.view.scores) == (MatchStatus.BEENDET, winner, scores)


@pytest.mark.parametrize("rounds", [5, 50])
@pytest.mark.parametrize("mode", SCORED_MODES)
def test_round_option_boundaries_for_four_players(client, mode, rounds):
    params = {"players": ["A", "B", "C", "D"], "rules_version": mode, "rounds": rounds}
    assert client.post("/api/matches", headers=SAME, json=params).status_code == 201
    game = cricket(mode, tuple(params["players"]), rounds=rounds)
    for index in range(rounds * 4):
        assert game.view.status is MatchStatus.LAEUFT
        assert game.view.current_player == params["players"][index % 4]
        game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner is None


@pytest.mark.parametrize("rounds", [4, 51, True, "20", 5.0])
@pytest.mark.parametrize("mode", SCORED_MODES)
def test_invalid_round_options_rejected(client, mode, rounds):
    with pytest.raises(ValueError):
        cricket(mode, rounds=rounds)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "rules_version": mode, "rounds": rounds,
    }).status_code == 422


@pytest.mark.parametrize("mode", LIMIT_MODES)
def test_unlimited_cricket_continues_past_default_and_can_finish(client, mode):
    assert cricket(mode).view.presentation["progress"] == "Runde 1 von 20"
    response = client.post("/api/matches", headers=SAME, json={
        "lineup": [{"slot": 1, "guest_name": "A"}, {"slot": 2, "guest_name": "B"}],
        "rules_version": mode, "rounds": None,
    })
    assert response.status_code == 201
    config = client.get(f"/api/matches/{response.json()['match_id']}/config").json()
    assert config["rounds"] is None
    decoded = MatchConfig.from_data(config)
    game = GameDriver(decoded)
    for _ in range(42):
        game.advance()
    assert game.view.status is MatchStatus.LAEUFT
    assert game.view.presentation["progress"] == "Runde 22"

    targets = decoded.spec.rules(decoded).targets
    darts = [f"T{target}" for target in targets if target != 25]
    if 25 in targets:
        darts += ["D25", "S25"]
    for i in range(0, len(darts), 3):
        if i:
            game.advance()  # B
        game.throws(*darts[i:i + 3])
        game.advance()
    assert (game.view.status, game.view.winner) == (MatchStatus.BEENDET, "A")
    assert Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize(("mode", "expected"), tuple(zip(LIMIT_MODES, (
    "de748df04812540ad3ebddce0b3866871825e9ed680d16a46350d2d1011730af",
    "bcda754c3dd27ec89add6141e5ad00e98e5e175d63b1c09e231665702c04b604",
    "9a21e22026e176ef59592716190deb29c8a06d802ace0f16f8fa9ea700aba379",
    "343ee4d41aa832b86615b47911d4a0bb25c4ad3f41820ee234c1a4e10343dfad",
    "b59057f13a2c1d89bc84536a45fad04e9491a141279d1de91108356be35d830c",
), strict=True)))
def test_legacy_cricket_replay_at_each_revision(mode, expected):
    config = MatchConfig("cricket-legacy", ("A", "B"), rules_version=mode, rounds=5)
    game = GameDriver(config)
    target = config.spec.rules(config).targets[0]
    game.throws(f"T{target}", f"S{target}")
    for _ in range(10):
        game.advance()
    events = game.match.events
    assert events[0].data["rounds"] == 5
    views = [state_json(Match.replay(events[:i]).state()) for i in range(1, len(events) + 1)]
    # Referenz je Variante aus dem Replay vor Einführung von „Kein Limit“.
    assert hashlib.sha256(json.dumps(views, sort_keys=True).encode()).hexdigest() == expected


@pytest.mark.parametrize("mode", CRICKET_MODES)
def test_cricket_preview_description(client, mode):
    response = client.get("/api/modes")
    assert response.status_code == 200
    modes = {row["rules_version"]: row for row in response.json()["modes"]}
    spec = modes[mode]
    assert spec["status"] == "freigegeben" and spec["teams"] is False and spec["bots"] is False
    assert spec["minimum_players"] == 2
    assert len({modes[version]["form_id"] for version in CRICKET_MODES}) == len(CRICKET_MODES)
    assert spec["fields"] == ([{
        "name": "rounds", "label": "Rundenlimit", "default": 20, "minimum": 5, "maximum": 50, "type": "integer",
        "none_label": "Kein Limit",
    }] if mode in SCORED_MODES else [])


@pytest.mark.parametrize("mode", CRICKET_MODES)
def test_solo_is_rejected_before_it_can_replace_an_active_match(client, mode):
    existing = new_match(client, match_id="existing", players=["A"])
    with pytest.raises(ValueError, match="2"):
        cricket(mode, players=("A",))
    for lineup in ({"players": ["A"]}, {"lineup": [{"slot": 1, "guest_name": "A"}]}):
        response = client.post("/api/matches", headers=SAME, json={
            **lineup, "rules_version": mode, "replace_match_ids": [existing["match_id"]],
        })
        assert response.status_code == 422
        assert get_state(client, "existing") == existing
    assert client.post("/api/matches", headers=SAME, json={
        "players": [f"P{i}" for i in range(17)], "rules_version": mode,  # E-139: Höchstzahl 16
    }).status_code == 422
