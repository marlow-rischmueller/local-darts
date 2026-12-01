"""Gotcha: exaktes Ziel, Rücksetzen, Bust und persistierte Korrektur."""

from contextlib import closing

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from localdarts.storage import EventStore, GameSession
from test_server_support import SAME, client, clock, command, dart, new_match, next_visit, ok  # noqa: F401


MODE = "gotcha-v1"


def test_gotcha_resets_opponent_to_zero_on_an_intermediate_dart():
    game = GameDriver(MatchConfig("gotcha", ("A", "B", "C"), rules_version=MODE))
    for segment in ("S7", "D25", "S25"):
        game.play(segment)
        game.advance()
    game.throws("S18", "S20", "S5")
    assert game.view.scores == {"A": 50, "B": 0, "C": 0}
    assert "C" in game.visit_darts()[0].effect
    assert "B" in game.visit_darts()[2].effect
    game.advance()
    assert game.view.current_player == "B" and game.play("S1").score_after == 1


@pytest.mark.parametrize("mode, reset_to", [(MODE, 0), ("elimination-v1", 6)])
def test_bust_reverts_whole_visit_including_opponent_effects(mode, reset_to):
    game = GameDriver(MatchConfig("bust", ("A", "B"), rules_version=mode, target_score=101))
    for segment in ("S11", "S6", "MISS", "S14"):
        game.play(segment)
        game.advance()
    game.play("S9")
    assert game.view.scores == {"A": 20, "B": reset_to}
    game.play("T20")
    bust_dart = game.play("T20")
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.view.presentation["visit_points"] == 0
    assert game.view.scores == {"A": 11, "B": 20}
    assert [d.score_after for d in game.visit_darts()] == [11, 11, 11]
    assert game.record("S1").reason == "visit_locked"
    assert game.correct(bust_dart.dart_id, "S7").status == "ACCEPTED"
    assert game.view.scores == {"A": 87, "B": reset_to}
    assert not any(d.voided for d in game.visit_darts())
    assert game.view.presentation["visit_points"] == 76


@pytest.mark.parametrize("mode", [MODE, "elimination-v1"])
def test_statistics_count_through_bust_without_adding_points(client, mode):
    match_id = new_match(client, players=["A", "B"], rules_version=mode, target_score=101)["match_id"]
    first = ok(dart(client, match_id, "S20"))["darts"][0]
    ok(dart(client, match_id, "T20"))
    ok(dart(client, match_id, "T20"))
    confirmed = ok(next_visit(client, match_id))
    stats_url = f"/api/matches/{match_id}/stats"
    assert client.get(stats_url).json()["match"]["A"] == {"points": 0, "darts": 3}

    corrected = ok(command(client, match_id, "correct_dart", dart_id=first["dart_id"],
                           base_revision=confirmed["revision"], segment="T20"))
    assert corrected["darts"][-1]["voided"]
    assert client.get(stats_url).json()["match"]["A"] == {"points": 0, "darts": 2}


def test_exact_goal_locks_until_confirmed_and_correction_reopens():
    game = GameDriver(MatchConfig("finish", ("A", "B"), rules_version=MODE, target_score=101))
    game.play("D25")
    winning_dart = game.play("T17")
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.view.winner is None and game.view.status is MatchStatus.LAEUFT
    assert game.record("S1").reason == "visit_locked"
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.correct(winning_dart.dart_id, "D17").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    assert game.view.phase is VisitPhase.OFFEN and game.view.scores == {"A": 84, "B": 0}


@pytest.mark.parametrize("mode", [MODE, "elimination-v1"])
def test_retroactive_win_voids_later_darts_and_undo_restores_them(mode, tmp_path):
    cfg = MatchConfig("retro", ("A", "B"), rules_version=mode, target_score=101)
    game = GameDriver(cfg)
    path = tmp_path / "retro.db"
    with closing(EventStore(path)) as store:
        session = GameSession.start(store, cfg, 1)

        def persist(command, outcome):
            assert session.handle(command) == outcome
            assert session.state() == game.view

        game.after_send = persist
        _, early, last_a = game.throws("D25", "S20", "S7")
        game.advance()
        later = game.throws("T19", "S20")
        game.advance()
        game.advance()
        before = game.view
        events = game.match.events
        assert before.scores == {"A": 0, "B": 77}

        assert game.correct(early.dart_id, "T17").status == "ACCEPTED"
        assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
        assert game.view.scores == {"A": 101, "B": 0}
        assert [d.dart_id for d in game.view.darts if d.voided] == [d.dart_id for d in (last_a, *later)]
        assert game.view.visit_phases.keys() == before.visit_phases.keys()
        assert game.record("S1").reason == "match_finished"

        assert game.correct(early.dart_id, "S20").status == "ACCEPTED"
        assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
        assert game.view.scores == before.scores and not any(d.voided for d in game.view.darts)
        assert game.view.visit_phases == before.visit_phases
        assert game.view.current_player == before.current_player == "B"
        assert [(d.dart_id, d.visit_id, d.player) for d in game.view.darts] == [
            (d.dart_id, d.visit_id, d.player) for d in before.darts
        ]
        assert game.match.events[:len(events)] == events

    with closing(EventStore(path)) as store:
        restored = store.load_match(cfg.match_id)
        assert restored.events == game.match.events
        assert restored.state() == Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize("mode", [MODE, "elimination-v1"])
@pytest.mark.parametrize("target_score", [101, 501])
def test_target_score_boundaries(client, mode, target_score):
    response = client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B", "C", "D"], "rules_version": mode, "target_score": target_score,
    })
    assert response.status_code == 201
    assert response.json()["presentation"]["goal"] == str(target_score)


@pytest.mark.parametrize("mode", [MODE, "elimination-v1"])
@pytest.mark.parametrize("target_score", [100, 502, True, "301", 301.0, None])
def test_invalid_target_score(client, mode, target_score):
    with pytest.raises(ValueError):
        MatchConfig("target", ("A", "B"), rules_version=mode, target_score=target_score)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "rules_version": mode, "target_score": target_score,
    }).status_code == 422
