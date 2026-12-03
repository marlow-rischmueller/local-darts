"""F3.10d: Highscore verwendet die Punktewertung von Count Up."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "highscore-v1"


def test_normal_points_and_empty_visit_then_correction_changes_winner():
    game = GameDriver(MatchConfig("highscore", ("A", "B"), rules_version=MODE, rounds=2))
    assert [dart.effect for dart in game.throws("T20", "D25", "S25")] == [60, 50, 25]
    game.advance()
    game.throws("D20", "D20", "D20")
    game.advance()
    game.advance()
    final = game.play("S20")
    assert game.view.status is MatchStatus.LAEUFT
    game.advance()
    assert (game.view.scores, game.view.winner) == ({"A": 135, "B": 140}, "B")
    assert game.correct(final.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    game.advance()
    assert (game.view.status, game.view.scores, game.view.winner) == (
        MatchStatus.BEENDET, {"A": 135, "B": 120}, "A",
    )
    assert Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize(("options", "rounds"), [({}, 10), ({"rounds": 1}, 1), ({"rounds": 30}, 30)])
def test_round_count_and_draw(options, rounds):
    game = GameDriver(MatchConfig("highscore", ("A", "B"), rules_version=MODE, **options))
    for _ in range(rounds * 2):
        assert game.view.status is MatchStatus.LAEUFT
        game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner is None


@pytest.mark.parametrize("rounds", [0, 31, 2.5, True, "10"])
def test_invalid_rounds(client, rounds):
    with pytest.raises(ValueError):
        MatchConfig("invalid", ("A",), rules_version=MODE, rounds=rounds)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, "rounds": rounds,
    }).status_code == 422


def test_preview_describes_rounds(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["status"], spec["teams"], spec["bots"]) == ("freigegeben", False, False)
    rounds, = spec["fields"]
    assert (rounds["name"], rounds["default"], rounds["minimum"], rounds["maximum"]) == ("rounds", 10, 1, 30)
