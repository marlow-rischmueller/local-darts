"""F3.10b1: Regelbeispiele und Grenzen für Around the Clock."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "around-the-clock-v1"


def game(players=("A", "B"), **options):
    return GameDriver(MatchConfig("clock-training", players, rules_version=MODE, **options))


def test_sequence_progress_and_finish_without_finishing_the_round():
    match = game(include_bull=0)
    darts = match.throws("S1", "MISS", "D2")
    assert [dart.effect for dart in darts] == [1, 0, 1]
    assert match.view.presentation["cards"]["A"]["value"] == 2
    assert match.view.presentation["goal"] == "3"
    match.advance()
    match.play("T1")
    match.advance()
    for first in range(3, 21, 3):
        match.throws(*(f"T{number}" for number in range(first, first + 3)))
        if first < 18:
            match.advance()
            match.advance()
    assert match.view.scores == {"A": 20, "B": 1}
    assert match.view.status is MatchStatus.LAEUFT
    assert match.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert match.record("D25").reason == "visit_locked"
    last = match.view.darts[-1]
    match.advance()
    assert (match.view.status, match.view.winner, match.view.current_player) == (MatchStatus.BEENDET, "A", "A")
    assert match.correct(last.dart_id, "S19").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert match.view.presentation["goal"] == "20"
    assert Match.replay(match.match.events).state() == match.view
    match.advance()
    match.advance()
    match.play("S20")
    match.advance()
    assert match.view.winner == "A"


@pytest.mark.parametrize(("ring", "wrong", "right"), [
    ("DOUBLE", "T", "D"), ("TRIPLE", "D", "T"),
])
def test_ring_filter_applies_to_numbers_and_both_bull_fields_finish(ring, wrong, right):
    match = game(("A",), ring=ring)
    darts = match.throws(f"{wrong}1", f"{right}1", f"{right}3")
    assert [dart.effect for dart in darts] == [0, 1, 0]
    match.advance()
    for first in range(2, 20, 3):
        match.throws(*(f"{right}{number}" for number in range(first, first + 3)))
        match.advance()
    match.play(f"{right}20")
    assert match.view.presentation["goal"] == "Bull"
    outer = match.play("S25")
    match.advance()
    assert match.view.winner == "A"
    assert match.correct(outer.dart_id, "MISS").status == "ACCEPTED"
    match.play("D25")
    match.advance()
    assert match.view.scores == {"A": 21} and match.view.winner == "A"


def test_correction_that_finishes_earlier_voids_following_darts_in_the_visit():
    match = game(("A",), include_bull=0)
    for first in range(1, 19, 3):
        match.throws(*(f"S{number}" for number in range(first, first + 3)))
        match.advance()
    miss, _, last = match.throws("MISS", "S19", "S20")
    assert match.correct(miss.dart_id, "D19").status == "ACCEPTED"
    assert match.correct(match.visit_darts()[1].dart_id, "D20").status == "ACCEPTED"
    assert [(dart.effect, dart.voided) for dart in match.visit_darts()] == [(1, False), (1, False), (0, True)]
    assert match.view.warnings == ("darts_entwertet",)
    assert match.view.darts[-1].dart_id == last.dart_id
    match.advance()
    assert match.view.winner == "A"


def test_earlier_finish_conflicts_with_later_recorded_darts():
    match = game(include_bull=0)
    for first in range(1, 19, 3):
        match.throws(*(f"S{number}" for number in range(first, first + 3)))
        match.advance()
        match.advance()
    _, miss, _ = match.throws("S19", "MISS", "S19")
    match.advance()
    later = match.play("S1")
    assert match.correct(miss.dart_id, "S20").status == "ACCEPTED"
    assert match.view.status is MatchStatus.HISTORISCH_KONFLIKT and match.view.winner is None
    assert match.view.conflict_visit_ids == (miss.visit_id,)
    assert match.view.darts[-1] == later
    assert Match.replay(match.match.events).state() == match.view
    assert match.correct(miss.dart_id, "MISS").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.scores == {"A": 19, "B": 1}


@pytest.mark.parametrize("options", [{"include_bull": 2}, {"include_bull": True}, {"ring": "SINGLE"}, {"ring": 2}])
def test_invalid_options_are_rejected(client, options):
    with pytest.raises(ValueError):
        game(**options)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, **options,
    }).status_code == 422


def test_api_describes_preview_defaults_and_disables_teams_and_bots(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["name"], spec["status"], spec["teams"], spec["bots"]) == ("Around the Clock", "freigegeben", False, False)
    assert {field["name"]: field["default"] for field in spec["fields"]} == {"include_bull": 1, "ring": "ANY"}
