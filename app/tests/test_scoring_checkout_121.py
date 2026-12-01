"""F3.10b2: Regelbeispiele für 121 Checkout und der Schutz fremder Aufnahmen."""

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase


MODE = "checkout-121-v1"


def game(players=("A",), attempts=3):
    return GameDriver(MatchConfig("checkout-121", players, rules_version=MODE, attempts=attempts))


def test_ninth_dart_succeeds_next_target_increases_bust_resets_then_third_visit_expires():
    match = game()
    match.throws("MISS", "MISS", "MISS")
    match.advance()
    match.throws("T20", "MISS", "MISS")
    match.advance()
    assert match.view.visit_start_score == 61
    assert match.view.presentation["progress"] == "Versuch 1 von 3 · Aufnahme 3 von 3"
    match.throws("MISS", "T11", "D14")
    assert match.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert match.view.scores == {"A": 0}
    match.advance()
    assert match.view.visit_start_score == 122 and match.view.scores == {"A": 121}
    darts = match.throws("T20", "T20", "S1")
    assert darts[-1].score_after == 122
    assert match.view.presentation["provisional"]["kind"] == "BUST"
    match.advance()
    assert match.view.visit_start_score == 121
    for _ in range(2):
        match.advance()
        assert match.view.status is MatchStatus.LAEUFT
    match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 121},
    )


def test_highest_completed_target_wins_and_early_finisher_keeps_their_slot():
    match = game(("A", "B"), attempts=2)
    match.throws("T20", "T11", "D14")
    match.advance()
    match.throws("T20", "T11", "D14")
    match.advance()
    match.throws("T20", "T14", "D10")
    match.advance()
    match.advance()
    for _ in range(2):
        assert match.view.current_player == "A"
        assert match.record("D20").reason == "visit_locked"
        assert "Nächster Spieler" in match.view.presentation["turn_instruction"]
        match.advance()
        assert match.view.current_player == "B"
        match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 122, "B": 121},
    )


def test_correction_of_early_success_preserves_final_and_open_visits_of_other_player():
    match = game(("A", "B"))
    finish = match.throws("T20", "T11", "D14")[-1]
    match.advance()
    b_final = match.throws("T20", "T11", "D14")[-1]
    match.advance()
    assert match.view.visit_start_score == 122
    match.throws("T20", "T14", "D10")
    match.advance()
    b_open = match.play("T20")
    before = match.view

    assert match.correct(finish.dart_id, "MISS").status == "ACCEPTED"
    assert match.view.scores == {"A": 0, "B": 121}
    assert tuple(dart for dart in match.view.darts if dart.player == "B") == tuple(
        dart for dart in before.darts if dart.player == "B"
    )
    assert match.view.visit_phases[b_final.visit_id] is VisitPhase.FINAL
    assert match.view.current_visit_id == b_open.visit_id
    assert match.view.visit_start_score == before.visit_start_score == 122
    assert match.view.status is MatchStatus.LAEUFT
    assert Match.replay(match.match.events).state() == match.view


def test_correction_after_end_can_require_two_more_visits():
    match = game(attempts=1)
    finish = match.throws("T20", "T11", "D14")[-1]
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.scores == {"A": 121}
    assert match.correct(finish.dart_id, "MISS").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    match.advance()
    assert match.view.visit_start_score == 28 and match.view.scores == {"A": 0}
    match.play("D14")
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.scores == {"A": 121}
    assert Match.replay(match.match.events).state() == match.view


def test_correction_before_finish_can_reach_limit_before_existing_finalized_visits():
    match = game(("A", "B"), attempts=1)
    setup = match.throws("T20", "T11", "MISS")[-1]
    match.advance()
    match.throws("T20", "T11", "D14")
    match.advance()
    match.advance()
    b_empty = match.view.current_visit_id
    match.advance()
    closing_visit = match.view.current_visit_id
    assert match.correct(setup.dart_id, "D14").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT
    assert match.view.visit_phases[b_empty] is VisitPhase.FINAL
    assert match.view.current_visit_id == closing_visit
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner is None
    assert Match.replay(match.match.events).state() == match.view
