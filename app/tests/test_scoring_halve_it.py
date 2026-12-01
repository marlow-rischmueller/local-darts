"""Regelbeispiele und Grenzen für Halve-It."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "halve-it-v1"


def game(players=("A",)):
    return GameDriver(MatchConfig("halve-it", players, rules_version=MODE))


def test_target_sequence_and_halving_only_on_confirmation():
    match = game()
    assert match.view.scores == {"A": 40}
    for goal, segments, effects, total in (
        ("20", ("S20", "T20", "D16"), [20, 60, 0], 120),
        ("16", (), [], 60),
        ("Double", ("D1", "T20", "D25"), [2, 0, 50], 112),
        ("17", ("S17",), [17], 129),
        ("Triple", ("D20", "S18", "MISS"), [0, 0, 0], 64),
        ("18", ("T18", "S19"), [54, 0], 118),
        ("Bull", ("S25", "D25", "S20"), [25, 50, 0], 193),
        ("19", ("S19",), [19], 212),
    ):
        start = match.view.scores["A"]
        assert match.view.presentation["goal"] == goal
        darts = match.throws(*segments)
        assert [dart.effect for dart in darts] == effects
        assert match.view.scores == {"A": start + sum(effects)}
        assert match.view.status is MatchStatus.LAEUFT
        match.advance()
        assert match.view.scores == {"A": total}
    assert match.view.status is MatchStatus.BEENDET and match.view.winner == "A"


def test_correction_after_end_recalculates_all_later_halvings_without_changing_players():
    match = game(("A", "B"))
    early = match.play("S20")
    match.advance()
    match.play("D20")
    match.advance()
    for _ in range(5):
        match.advance()
        match.advance()
    match.play("S25")
    match.advance()
    match.advance()
    final = match.play("S19")
    match.advance()
    match.play("MISS")
    match.advance()
    assert match.view.scores == {"A": 45, "B": 0} and match.view.winner == "A"
    identities = [(dart.dart_id, dart.visit_id, dart.player) for dart in match.view.darts]
    phases = match.view.visit_phases

    assert match.correct(early.dart_id, "MISS").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert next(dart for dart in match.view.darts if dart.dart_id == final.dart_id).score_after == 44
    assert match.view.current_player == "B"
    assert tuple(match.view.visit_phases) == tuple(phases)
    assert [(dart.dart_id, dart.visit_id, dart.player) for dart in match.view.darts] == identities
    match.advance()
    assert match.view.scores == {"A": 44, "B": 0} and match.view.winner == "A"
    assert [(dart.dart_id, dart.visit_id, dart.player) for dart in match.view.darts] == identities
    assert match.view.visit_phases == phases
    assert Match.replay(match.match.events).state() == match.view


def test_repeated_halving_reaches_zero_and_ties_at_the_top():
    match = game(("A", "B"))
    for expected in (20, 10, 5, 2, 1, 0, 0, 0):
        match.advance()
        match.advance()
        assert match.view.scores == {"A": expected, "B": expected}
    assert match.view.status is MatchStatus.BEENDET and match.view.winner is None


@pytest.mark.parametrize("option", ["rounds", "start_score", "targets"])
def test_fixed_halve_it_rules_reject_options(client, option):
    with pytest.raises(ValueError):
        MatchConfig("halve-it", ("A",), rules_version=MODE, **{option: 1})
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, option: 1,
    }).status_code == 422
