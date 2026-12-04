"""Dart-Golf am öffentlichen Spielvertrag."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus


VERSION = "golf-v1"


def golf(players=("A", "B"), **options):
    return GameDriver(MatchConfig("golf-beispiel", players, rules_version=VERSION, **options))


def scorecard(game, player="A"):
    return game.view.presentation["cards"][player]["holes"]


@pytest.mark.parametrize("segment,position,strokes", [
    ("D1", None, 1), ("T1", None, 2), ("S1", (6, 50), 3),
    ("S1", (14, 130), 4), ("S1", None, 4), ("D2", None, 5),
    ("D25", None, 5), ("MISS", (6, 50), 5),
])
def test_ring_and_target_scoring(segment, position, strokes):
    game = golf()
    assert game.view.presentation["goal"] == "1"
    assert game.play(segment, position=position).score_after == strokes
    assert scorecard(game) == [strokes] + [None] * 8
    game.advance()
    assert game.view.presentation["goal"] == "1"
    assert game.view.current_player == "B"


def test_last_dart_replaces_score_and_empty_visit_costs_five():
    game = golf()
    game.play("D1")
    game.play("MISS")
    assert game.play("S1").score_after == 4
    assert game.record("D1").status == "REJECTED"
    game.advance()
    game.advance()
    assert scorecard(game) == [4] + [None] * 8
    assert scorecard(game, "B") == [5] + [None] * 8
    assert game.view.scores == {"A": 4, "B": 5}
    assert game.view.presentation["goal"] == "2"


@pytest.mark.parametrize("holes", [9, 18])
def test_solo_finishes_on_last_hole(holes):
    game = golf(("A",), holes=holes)
    for hole in range(1, holes + 1):
        assert game.view.presentation["goal"] == str(hole)
        game.play(f"D{hole}")
        assert game.view.status is MatchStatus.LAEUFT
        game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert scorecard(game) == [1] * holes and game.view.scores == {"A": holes}


def test_documented_example_finish_correction_and_repeated_playoff():
    game = golf()
    game.play("D1")
    game.advance()
    for _ in range(16):
        game.advance()
    last = game.play("MISS")
    final_visit = game.view.current_visit_id
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.view.scores == {"A": 41, "B": 45}
    assert game.correct(last.dart_id, "D9").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.current_visit_id == final_visit
    game.advance()
    assert game.view.presentation["goal"] == "Bull"
    for _ in range(2):
        game.play("S25")
        game.advance()
    assert game.view.status is MatchStatus.LAEUFT
    game.play("D25")
    game.advance()
    game.play("MISS")
    game.play("S25")
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.view.scores == {"A": 41, "B": 41}
    assert scorecard(game) == [1] + [5] * 8
    assert Match.replay(game.match.events).state() == game.view
    assert game.correct(last.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT
    game.advance()
    assert game.view.winner == "A"
    assert Match.replay(game.match.events).state() == game.view


def test_playoff_keeps_only_the_lowest_eligible_players():
    game = golf(tuple("ABCD"))
    for _ in range(9):
        for segment in ("D1", "D1", "D1", "MISS"):
            hole = game.view.presentation["goal"]
            game.play(f"D{hole}" if segment == "D1" else segment)
            game.advance()
    for segment in ("S25", "S25", "MISS", "D25"):
        game.play(segment)
        game.advance()
    assert game.view.status is MatchStatus.LAEUFT
    for segment in ("MISS", "S25", "D25", "D25"):
        game.play(segment)
        game.advance()
    assert game.view.winner == "B"


@pytest.mark.parametrize("options", [{"holes": 10}, {"holes": "9"}, {"holes": True}])
def test_invalid_hole_count(options):
    with pytest.raises(ValueError):
        golf(**options)
