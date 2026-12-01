"""F3.10c2: Cricket Tactics mit erweitertem Zielbereich."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase


MODE = "cricket-tactics-v1"


def test_tactics_closes_ten_through_twenty_and_bull():
    game = GameDriver(MatchConfig("tactics-example", ("A", "B"), rules_version=MODE))
    expected = " · ".join([*(f"{number}: 0" for number in range(10, 21)), "Bull: 0"])
    assert [card["detail"] for card in game.view.presentation["cards"].values()] == [expected, expected]
    assert game.play("T9").effect == "0 Marks · 0 Punkte"
    assert game.play("T10").effect == "3 Marks · 0 Punkte"
    assert game.play("D10").effect == "0 Marks · 20 Punkte"
    game.advance()
    game.play("T10")
    game.advance()
    assert game.play("T10").effect == "0 Marks · 0 Punkte"
    game.throws("T11", "T12")
    game.advance()
    game.advance()
    for visit in (("T13", "T14", "T15"), ("T16", "T17", "T18")):
        game.throws(*visit)
        game.advance()
        game.advance()
    game.throws("T19", "T20")
    assert game.view.phase is VisitPhase.OFFEN
    game.advance()
    game.advance()
    game.play("D25")
    finish = game.play("S25")
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.record("T11").reason == "visit_locked"
    game.advance()
    assert (game.view.status, game.view.winner, game.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 20, "B": 0},
    )
    assert game.correct(finish.dart_id, "T9").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    assert "Bull: 2" in game.view.presentation["cards"]["A"]["detail"]
    assert Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize(("a", "b", "winner"), [
    (("T10", "S10"), ("T11", "T12"), "A"),
    (("T10", "S11"), ("T12",), "A"),
    (("T10",), ("T11",), None),
])
def test_tactics_limit_ranks_by_points_then_marks(a, b, winner):
    game = GameDriver(MatchConfig("tactics-limit", ("A", "B"), rules_version=MODE, rounds=5))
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
    assert (game.view.status, game.view.winner) == (MatchStatus.BEENDET, winner)
