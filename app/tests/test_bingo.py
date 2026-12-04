"""Dart-Bingo am öffentlichen Spielvertrag."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.state import VisitPhase


VERSION = "bingo-v1"
CARD = ["T17", "D9", "S1", "T6", "D1", "S4", "T5", "D8", "Bull"]


def bingo(players=("A", "B"), match_id="bingo-beispiel", **options):
    return GameDriver(MatchConfig(match_id, players, rules_version=VERSION, **options))


def test_seeded_card_and_independent_marks():
    game = bingo()
    assert game.view.presentation["bingo_card"] == CARD
    assert bingo(("C",)).view.presentation["bingo_card"] == CARD
    assert bingo(match_id="anderes-spiel").view.presentation["bingo_card"] != CARD
    assert len(set(CARD)) == 9
    game.throws("T17", "T17", "MISS")
    assert game.view.presentation["cards"]["A"]["marked"] == ["T17"]
    assert game.view.presentation["cards"]["B"]["marked"] == []


@pytest.mark.parametrize("line", [("T17", "D9", "S1"), ("T17", "T6", "T5"), ("T17", "D1", "S25")])
def test_row_column_and_diagonal_win_only_on_confirmation(line):
    game = bingo()
    last = game.throws(*line)[-1]
    visit = game.view.current_visit_id
    assert game.view.status is MatchStatus.LAEUFT
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    game.advance()
    assert game.view.winner == "A" and game.view.status is MatchStatus.BEENDET
    assert game.correct(last.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.current_visit_id == visit and game.view.status is MatchStatus.LAEUFT
    assert Match.replay(game.match.events).state() == game.view
    game.advance()
    assert game.view.current_player == "B" and game.view.winner is None


def test_full_card_double_bull_joker_and_replay():
    game = bingo(variant="VOLLE_KARTE")
    game.throws("T17", "D9", "S1")
    game.advance()
    assert game.view.status is MatchStatus.LAEUFT
    game.advance()
    game.throws("T6", "D1", "S4")
    game.advance()
    game.advance()
    first, second = game.throws("D25", "D25")
    assert game.view.presentation["cards"]["A"]["marked"] == CARD
    assert game.view.scores == {"A": 9, "B": 0}
    assert game.record("T5").status == "REJECTED"
    game.advance()
    assert game.view.winner == "A"
    assert game.correct(first.dart_id, "S25").status == "ACCEPTED"
    assert game.view.presentation["cards"]["A"]["marked"] == CARD[:-2] + ["Bull"]
    assert game.view.darts[-1].dart_id == second.dart_id
    game.play("D8")
    game.advance()
    assert game.view.winner == "A"
    assert Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize("earlier_hit,winner", [("D9", "B"), ("MISS", "A")])
def test_round_limit_prefers_first_to_reach_tied_score(earlier_hit, winner):
    game = bingo()
    game.advance()
    game.play(earlier_hit)
    game.advance()
    game.play("T17")
    game.advance()
    for _ in range(26):
        game.advance()
    assert game.view.status is MatchStatus.LAEUFT and game.view.current_player == "B"
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == winner


def test_historical_correction_reopens_the_final_visit_even_with_an_earlier_winner():
    game = bingo()
    early = game.throws("T17", "D9", "MISS")[-1]
    game.advance()
    game.throws("T6", "D1", "S4")
    last_visit = game.view.current_visit_id
    game.advance()
    assert game.view.winner == "B"
    assert game.correct(early.dart_id, "S1").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.current_visit_id == last_visit
    assert game.view.scores == {"A": 3, "B": 0}
    assert game.view.presentation["cards"]["B"]["marked"] == []
    assert all(dart.voided and dart.effect is None for dart in game.view.darts[3:])
    assert game.match.statistics()["match"] == {"A": {"points": 3}, "B": {"points": 0}}
    game.advance()
    assert game.view.winner == "A"
    assert [dart.player for dart in game.view.darts] == ["A"] * 3 + ["B"] * 3
    assert Match.replay(game.match.events).state() == game.view
    assert game.correct(early.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.scores == {"A": 2, "B": 3}
    assert not any(dart.voided for dart in game.view.darts)
    assert game.match.statistics()["match"] == {"A": {"points": 2}, "B": {"points": 3}}
    game.advance()
    assert game.view.winner == "B"
    assert Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize("players", [(), tuple("ABCDE")])
def test_player_limits(players):
    with pytest.raises(ValueError):
        bingo(players)
