"""F3.10c1: Cricket No Score und Erhalt der Wurfhistorie."""

import pytest

from localdarts.game import Match, MatchStatus, VisitPhase
from test_scoring_cricket_standard import SAME, client, clock, cricket  # noqa: F401


MODE = "cricket-no-score-v1"


def test_no_score_does_not_use_standard_points():
    """T-MODE-002-N: T20 nach zwei Marks brächte in Standard 40 Punkte."""
    game = cricket(MODE)
    darts = game.throws("D20", "T20", "T20")
    assert [dart.effect for dart in darts] == ["2 Marks", "1 Mark", "0 Marks"]
    assert game.view.scores == {"A": 0, "B": 0}
    assert game.view.presentation["cards"]["A"]["detail"].endswith("20: 3 · Bull: 0")
    game.advance()
    assert game.play("T19").effect == "3 Marks"


def test_first_to_close_all_targets_wins_with_confirmation():
    game = cricket(MODE)
    game.throws("T15", "T16", "T17")
    game.advance()
    game.throws("T18", "T19", "T20")
    game.advance()
    game.throws("T18", "T19", "T20")
    game.advance()
    game.throws("D25", "MISS")
    game.advance()
    game.play("D25")
    winning_dart = game.play("S25")
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    assert game.record("S20").reason == "visit_locked"
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.correct(winning_dart.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.phase is VisitPhase.OFFEN and game.view.winner is None
    assert Match.replay(game.match.events).state() == game.view


def test_historical_win_preserves_confirmed_empty_visits_and_later_darts():
    game = cricket(MODE)
    game.throws("T15", "T16", "T17")
    game.advance()
    game.advance()
    game.throws("T18", "T19", "T20")
    game.advance()
    game.advance()
    game.play("D25")
    miss, last = game.throws("MISS", "T20")
    game.advance()
    game.advance()
    game.advance()
    later = game.play("T17")
    before = game.view
    assert game.correct(miss.dart_id, "S25").status == "ACCEPTED"
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert list(game.view.visit_phases) == list(before.visit_phases)
    assert game.view.visit_phases[miss.visit_id] is VisitPhase.FINAL
    assert game.view.current_visit_id == later.visit_id and game.view.current_player == later.player == "B"
    assert [(dart.dart_id, dart.visit_id, dart.player) for dart in game.view.darts] == [
        (dart.dart_id, dart.visit_id, dart.player) for dart in before.darts
    ]
    assert [dart.dart_id for dart in game.view.darts if dart.voided] == [last.dart_id, later.dart_id]
    assert game.correct(miss.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT
    assert game.view.visit_phases == before.visit_phases
    assert game.view.darts[-1] == later
    assert Match.replay(game.match.events).state() == game.view


def test_no_round_limit(client):
    game = cricket(MODE)
    for _ in range(102):
        game.advance()
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    with pytest.raises(ValueError):
        cricket(MODE, rounds=20)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "rules_version": MODE, "rounds": 20,
    }).status_code == 422
