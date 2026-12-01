"""Regelbeispiele und Grenzen für Bermuda-Dreieck."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "bermuda-v1"


def game(players=("A",)):
    return GameDriver(MatchConfig("bermuda", players, rules_version=MODE))


def test_target_sequence_and_separate_bull_fields():
    match = game()
    assert match.view.scores == {"A": 40}
    for goal, segments, effects, total in (
        ("12", ("S12",), [12], 52),
        ("13", ("S13",), [13], 65),
        ("14", ("MISS",), [0], 32),
        ("Double", ("D20", "S14"), [40, 0], 72),
        ("15", ("S15",), [15], 87),
        ("16", ("D16",), [32], 119),
        ("17", ("S17",), [17], 136),
        ("Triple", ("T1", "D20"), [3, 0], 139),
        ("18", ("S18",), [18], 157),
        ("19", ("S19",), [19], 176),
        ("20", ("S20",), [20], 196),
        ("25", ("D25", "S25"), [0, 25], 221),
        ("50", ("S25", "D25"), [0, 50], 271),
    ):
        assert match.view.presentation["goal"] == goal
        assert [dart.effect for dart in match.throws(*segments)] == effects
        match.advance()
        assert match.view.scores == {"A": total}
    assert match.view.status is MatchStatus.BEENDET and match.view.winner == "A"


def test_last_bull_correction_after_end_can_turn_a_win_into_a_draw():
    match = game(("A", "B"))
    for _ in range(12):
        match.advance()
        match.advance()
    assert match.view.scores == {"A": 0, "B": 0}
    match.play("S25")
    match.advance()
    final = match.play("D25")
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner == "B"
    assert match.view.scores == {"A": 0, "B": 50}
    assert match.correct(final.dart_id, "S25").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert match.view.current_visit_id == final.visit_id and match.view.current_player == "B"
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner is None
    assert match.view.scores == {"A": 0, "B": 0}
    assert Match.replay(match.match.events).state() == match.view


@pytest.mark.parametrize("option", ["rounds", "start_score", "targets"])
def test_fixed_bermuda_rules_reject_options(client, option):
    with pytest.raises(ValueError):
        MatchConfig("bermuda", ("A",), rules_version=MODE, **{option: 1})
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, option: 1,
    }).status_code == 422
