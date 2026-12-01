"""F3.10c1: Cricket Cut-Throat."""

from contextlib import closing

import pytest

from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from localdarts.storage import EventStore, GameSession
from test_scoring_cricket_standard import cricket


MODE = "cricket-cut-throat-v1"


def test_every_open_opponent_gets_points_including_on_the_closing_dart():
    game = cricket(MODE, ("A", "B", "C", "D"))
    game.throws("T19", "T19")
    assert game.view.scores == {"A": 0, "B": 57, "C": 57, "D": 57}
    game.advance()
    game.play("T19")
    game.advance()
    game.play("D19")
    game.advance()
    game.play("D19")
    assert game.play("T19").effect == "1 Mark · 38 Punkte je offenem Gegner"
    assert game.view.scores == {"A": 0, "B": 57, "C": 95, "D": 57}
    game.advance()
    game.advance()
    game.advance()
    assert game.play("T19").effect == "1 Mark · 0 Punkte je offenem Gegner"
    assert game.view.scores == {"A": 0, "B": 57, "C": 95, "D": 57}


def test_all_closed_with_higher_score_then_tie_wins():
    game = cricket(MODE)
    game.throws("T15", "T16", "T17")
    game.advance()
    game.throws("T20", "S20", "S20")
    game.advance()
    game.throws("T18", "T19", "T20")
    game.advance()
    game.advance()
    game.throws("D25", "S25")
    assert game.view.phase is VisitPhase.OFFEN
    game.advance()
    assert game.view.status is MatchStatus.LAEUFT and game.view.scores == {"A": 40, "B": 0}
    game.advance()
    assert game.play("S15").effect == "0 Marks · 15 Punkte je offenem Gegner"
    assert game.view.phase is VisitPhase.OFFEN
    game.play("S25")
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT and game.view.winner is None
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.view.scores == {"A": 40, "B": 40}


def test_penalty_can_make_an_already_closed_opponent_win_on_confirmation():
    game = cricket(MODE, ("A", "B", "C"))
    game.throws("T15", "T16", "T17")
    game.advance()
    game.throws("T19", "S19")
    game.advance()
    game.throws("T20", "S20")
    game.advance()
    game.throws("T18", "T19", "T20")
    game.advance()
    game.play("D19")
    game.advance()
    game.advance()
    game.throws("D25", "S25")
    game.advance()
    assert game.view.scores == {"A": 39, "B": 20, "C": 57}
    game.advance()
    game.play("S20")
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.view.scores == {"A": 39, "B": 40, "C": 57}


@pytest.mark.parametrize(("a", "b", "winner", "scores"), [
    (("T20", "S20"), ("T19", "T18", "T17"), "A", {"A": 0, "B": 20}),
    (("T20", "S19"), ("T18",), "A", {"A": 0, "B": 0}),
    (("T20",), ("T19",), None, {"A": 0, "B": 0}),
])
def test_limit_ranks_by_lowest_points_then_marks(a, b, winner, scores):
    game = cricket(MODE, rounds=5)
    game.throws(*a)
    game.advance()
    game.throws(*b)
    game.advance()
    for _ in range(8):
        game.advance()
    assert (game.view.status, game.view.winner, game.view.scores) == (MatchStatus.BEENDET, winner, scores)


def test_earlier_correction_recalculates_later_penalties_across_store_reopen(tmp_path):
    game = cricket(MODE, ("A", "B", "C"), rounds=5)
    path = tmp_path / "cricket.db"
    with closing(EventStore(path)) as store:
        session = GameSession.start(store, MatchConfig("cricket", ("A", "B", "C"), rules_version=MODE, rounds=5), 1)

        def persist(command, outcome):
            assert session.handle(command) == outcome
            assert session.state() == game.view

        game.after_send = persist
        early = game.play("T20")
        for _ in range(4):
            game.advance()
        later = game.throws("T20", "S20")
        for _ in range(11):
            game.advance()
        assert game.view.status is MatchStatus.BEENDET and game.view.scores == {"A": 0, "B": 0, "C": 20}
        before = game.view
        original_events = game.match.events
        assert game.correct(early.dart_id, "D20").status == "ACCEPTED"
        assert game.view.status is MatchStatus.LAEUFT
        assert game.view.scores == {"A": 20, "B": 0, "C": 20}
        assert list(game.view.visit_phases) == list(before.visit_phases)
        assert game.view.current_player == before.current_player == "C"
        assert [(d.dart_id, d.visit_id, d.player) for d in game.view.darts] == [
            (d.dart_id, d.visit_id, d.player) for d in (early, *later)
        ]
        assert game.match.events[:-1] == original_events
        game.advance()

    with closing(EventStore(path)) as store:
        restored = store.load_match("cricket")
        assert restored.events == game.match.events
        assert restored.state() == Match.replay(game.match.events).state() == game.view
        assert restored.state().winner == "B"
