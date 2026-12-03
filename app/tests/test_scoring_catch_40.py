"""F3.10d: Catch 40 über zwei Aufnahmen, Korrektur und Zielreihenfolge."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "catch-40-v1"


def game(players=("A",)):
    return GameDriver(MatchConfig("catch-40", players, rules_version=MODE))


@pytest.mark.parametrize(("visits", "points"), [
    ((("T17", "D5"),), 3),
    ((("S20", "S1", "D20"),), 2),
    ((("S20", "S1", "MISS"), ("D20",)), 1),
    ((("S20", "S1", "MISS"), ("MISS", "MISS", "D20")), 1),
    ((("S20",), ("S1", "D20")), 2),  # Nur gebuchte Darts, leere Slots zählen nicht.
    ((("T20",),), 0),  # Rest 1
    ((("T18", "S7"),), 0),  # Null ohne Double
    ((("T18", "D4"),), 0),  # Negativer Rest
    (((), ()), 0),
])
def test_target_scoring_and_immediate_bust(visits, points):
    match = game()
    assert match.view.presentation["progress"] == "Ziel 61 · Aufnahme 1 von 2"
    for number, segments in enumerate(visits, 1):
        assert match.view.presentation["progress"] == f"Ziel 61 · Aufnahme {number} von 2"
        darts = match.throws(*segments)
        if number == len(visits) and darts:
            assert match.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
            assert darts[-1].score_after == (0 if points else 61)
        assert match.view.scores == {"A": 0}
        match.advance()
    assert match.view.scores == {"A": points}
    assert match.view.visit_start_score == 62


def test_last_target_ends_match_and_correction_reopens_and_recalculates_points():
    match = game(("A", "B"))
    for target in range(61, 100):
        for player in ("A", "B", "A", "B"):
            assert match.view.current_player == player
            assert match.view.visit_start_score == target
            match.advance()
    match.throws("T20", "D20")
    match.advance()
    match.throws("T20", "S20")
    match.advance()
    assert match.view.current_player == "A" and match.view.status is MatchStatus.LAEUFT
    match.advance()  # A hat alle Ziele abgeschlossen, B hat noch eine Aufnahme.
    final = match.play("D10")
    match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 3, "B": 2},
    )
    assert match.correct(final.dart_id, "S20").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 3, "B": 0},
    )
    assert Match.replay(match.match.events).state() == match.view


def test_correction_rescores_later_visits_without_moving_them():
    match = game(("A", "B"))
    _, early_finish = match.throws("T17", "D5")
    match.advance()
    match.play("S20")
    match.advance()
    assert match.view.visit_start_score == 62
    later_finish = match.play("D6")
    match.advance()
    match.play("S1")
    visit = match.view.current_visit_id
    identities = [(dart.dart_id, dart.visit_id, dart.player) for dart in match.view.darts]
    assert match.correct(early_finish.dart_id, "S1").status == "ACCEPTED"
    assert [(dart.dart_id, dart.visit_id, dart.player) for dart in match.view.darts] == identities
    assert (match.view.current_visit_id, match.view.current_player) == (visit, "B")
    assert match.view.scores == {"A": 0, "B": 0}
    assert next(dart for dart in match.view.darts if dart.dart_id == later_finish.dart_id).score_after == 9
    assert next(dart for dart in match.view.darts if dart.dart_id == later_finish.dart_id).voided is False
    assert Match.replay(match.match.events).state() == match.view


def test_api_describes_preview_with_fixed_rules(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["status"], spec["teams"], spec["bots"], spec["fields"]) == ("freigegeben", False, False, [])
    for option in ("attempts", "rounds", "start_score"):
        assert client.post("/api/matches", headers=SAME, json={
            "players": ["A"], "rules_version": MODE, option: 1,
        }).status_code == 422
