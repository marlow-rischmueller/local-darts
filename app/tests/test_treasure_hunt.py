"""Schatzsuche am öffentlichen Spielvertrag."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus


def treasure(players=("A", "B"), match_id="schatz-beispiel"):
    return GameDriver(MatchConfig(match_id, players, rules_version="treasure-hunt-v1"))


def test_hidden_shared_treasure_and_temperature_on_board_order():
    game = treasure()
    assert "T13" not in repr(game.view.presentation)
    assert game.play("T18").effect == "Warm · richtiger Ring"
    assert game.play("D4").effect == "Heiß · falscher Ring"
    assert game.play("T3").effect == "Kalt · richtiger Ring"
    game.advance()
    assert game.play("T13").effect == "Heiß · richtiger Ring · Schatz gehoben · 30 Punkte"
    assert game.play("D3").effect == "Heiß · richtiger Ring · Schatz gehoben · 20 Punkte"
    assert game.play("T6").effect == "Heiß · richtiger Ring · Schatz gehoben · 10 Punkte"
    assert game.view.scores == {"A": 0, "B": 60}
    assert game.view.presentation["cards"]["B"]["detail"] == "3 Schätze gehoben"
    game.advance()
    assert game.play("MISS").effect == "Kalt · falscher Ring"
    assert game.play("S25").effect == "Kalt · falscher Ring"
    assert game.play("T13").effect == "Heiß · richtiger Ring · Schatz gehoben · 10 Punkte"
    assert Match.replay(game.match.events).state() == game.view
    assert "Schatz gehoben" not in treasure(match_id="mode-contract").play("T13").effect


def test_temperature_wraps_between_5_and_20():
    game = treasure(("A",))
    for _ in range(9):
        game.advance()
    assert game.play("D5").effect == "Heiß · richtiger Ring"
    assert game.play("D12").effect == "Warm · richtiger Ring"
    assert game.play("D20").effect == "Heiß · richtiger Ring · Schatz gehoben · 10 Punkte"
    game.advance()
    assert game.view.winner == "A"


@pytest.mark.parametrize("caught, winner", [(True, "B"), (False, "A")])
def test_round_limit_and_first_to_reach_tied_score(caught, winner):
    game = treasure()
    game.advance()
    if caught:
        game.play("T13")
    game.advance()
    if caught:
        game.play("T13")
    game.advance()
    for _ in range(16):
        game.advance()
    assert game.view.status is MatchStatus.LAEUFT
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == winner


def test_correction_replays_new_targets_and_reopens_last_visit():
    game = treasure()
    early, later = game.throws("T13", "D3")
    game.advance()
    for _ in range(18):
        game.advance()
    last_visit = game.view.current_visit_id
    last = game.play("D20")
    game.advance()
    assert game.view.winner == "A"
    assert game.correct(early.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.current_visit_id == last_visit and game.view.status is MatchStatus.LAEUFT
    assert next(d for d in game.view.darts if d.dart_id == later.dart_id).effect == "Kalt · falscher Ring"
    assert game.view.scores == {"A": 0, "B": 30}
    game.advance()
    assert game.view.winner == "B"
    assert game.correct(last.dart_id, "MISS").status == "ACCEPTED"
    game.advance()
    assert game.view.winner == "A"
    assert Match.replay(game.match.events).state() == game.view
