"""Elimination: Rücksprung zum Beginn der letzten bestätigten Aufnahme."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig


MODE = "elimination-v1"


@pytest.mark.parametrize("last_visit, expected", [(("D20",), 10), ((), 10), (("T20", "T20"), 10)])
def test_rolls_back_only_latest_visit_including_empty_and_bust(last_visit, expected):
    game = GameDriver(MatchConfig("elimination", ("A", "B"), rules_version=MODE, target_score=101))
    game.advance()
    game.play("S10")
    game.advance()
    game.advance()
    game.throws(*last_visit)
    opponent_total = 50 if last_visit == ("D20",) else 10
    assert game.view.scores == {"A": 0, "B": opponent_total}
    game.advance()
    game.play("D25" if opponent_total == 50 else "S10")
    assert game.view.scores == {"A": opponent_total, "B": expected}
    game.advance()
    assert game.view.current_player == "B"
    assert game.play("S1").score_after == 11


def test_earlier_correction_recalculates_rollback_without_erasing_other_effects():
    game = GameDriver(MatchConfig("elimination", ("A", "B", "C"), rules_version=MODE))
    game.play("S10")
    game.advance()
    early = game.play("S10")  # setzt A auf 0
    game.advance()
    game.play("S20")
    game.advance()
    game.advance()
    game.play("S10")  # B erreicht 20, setzt C auf 0
    game.advance()
    hit = game.play("S20")  # C setzt B auf 10 und behält die 20
    assert game.view.scores == {"A": 0, "B": 10, "C": 20}
    assert "B" in game.view.darts[-1].effect
    game.advance()

    assert game.correct(early.dart_id, "S11").status == "ACCEPTED"
    assert game.view.scores == {"A": 10, "B": 21, "C": 40}
    assert game.correct(early.dart_id, "S10").status == "ACCEPTED"
    assert game.view.scores == {"A": 0, "B": 10, "C": 20}
    assert game.view.darts[-1] == hit
    assert Match.replay(game.match.events).state() == game.view
