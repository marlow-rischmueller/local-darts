"""Killer: feste Zahlen, Leben, Ausscheiden und rückwirkender Sieg."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "killer-v1"


def killer(players=("A", "B", "C"), match_id="killer-example", **options):
    return GameDriver(MatchConfig(match_id, players, rules_version=MODE, **options))


def test_seeded_numbers_are_visible_fixed_and_tied_to_start_slots():
    players = ("A", "B", "C", "D")
    game = killer(players)
    cards = game.view.presentation["cards"]
    assert [cards[player]["detail"] for player in players] == [
        "D12 · Anwärter", "D3 · Anwärter", "D4 · Anwärter", "D11 · Anwärter",
    ]
    assert game.view.scores == dict.fromkeys(players, 3)
    for player in players * 2:
        assert game.view.current_player == player
        game.advance()
    assert game.view.presentation["cards"] == cards
    reversed_game = killer(players[::-1])
    assert list(reversed_game.view.presentation["cards"].values()) == list(cards.values())
    assert killer(players, match_id="killer-second").view.presentation["cards"] != cards
    assert Match.replay(game.match.events).state() == game.view


def test_activation_opponent_and_own_life_loss_and_last_survivor():
    game = killer(lives=2)
    game.throws("D3", "S12", "D12")
    assert game.view.scores == {"A": 2, "B": 2, "C": 2}
    assert game.view.presentation["cards"]["A"]["detail"] == "D12 · Killer"
    game.advance()
    game.throws("D3", "D3", "D25")
    assert game.view.scores == {"A": 2, "B": 1, "C": 2}
    game.advance()
    game.throws("D4", "D3")
    assert game.view.scores == {"A": 2, "B": 0, "C": 2}
    assert game.view.presentation["cards"]["B"]["detail"] == "D3 · Ausgeschieden"
    game.advance()
    game.throws("D3", "D12", "D4")
    assert game.view.scores == {"A": 1, "B": 0, "C": 1}
    game.advance()
    assert game.view.current_player == "B" and game.visit_darts() == []
    assert "weitergeben" in game.view.presentation["turn_instruction"]
    assert game.record("D12").reason == "visit_locked"
    game.advance()
    assert game.view.current_player == "C"
    winning_dart = game.play("D4")
    assert game.view.scores == {"A": 1, "B": 0, "C": 0}
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.record("S20").reason == "visit_locked"
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.correct(winning_dart.dart_id, "T4").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    assert game.view.scores == {"A": 1, "B": 0, "C": 1}
    assert game.view.phase is VisitPhase.OFFEN


def test_earlier_activation_can_create_and_undo_a_historical_win():
    game = killer(("A", "B"), lives=1)
    early, _, last_a = game.throws("MISS", "D3", "D12")
    game.advance()
    last_b = game.play("D3")
    game.advance()
    game.advance()  # bestätigte leere Aufnahme mit erhaltener Reihenfolge
    before = game.view
    events = game.match.events
    assert before.scores == {"A": 1, "B": 1}

    assert game.correct(early.dart_id, "D12").status == "ACCEPTED"
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.view.scores == {"A": 1, "B": 0}
    assert [d.dart_id for d in game.view.darts if d.voided] == [last_a.dart_id, last_b.dart_id]
    assert game.correct(early.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
    assert game.view.scores == before.scores
    assert not any(d.voided for d in game.view.darts)
    assert game.view.presentation["cards"] == before.presentation["cards"]
    assert game.view.visit_phases == before.visit_phases
    assert game.view.current_player == before.current_player == "B"
    assert [(d.dart_id, d.visit_id, d.player) for d in game.view.darts] == [
        (d.dart_id, d.visit_id, d.player) for d in before.darts
    ]
    assert game.match.events[:len(events)] == events
    assert Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize("lives", [1, 5])
def test_minimum_and_maximum_lives(client, lives):
    assert killer(lives=lives).view.scores == dict.fromkeys("ABC", lives)
    response = client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "rules_version": MODE, "lives": lives,
    })
    assert response.status_code == 201
    assert response.json()["scores"] == dict.fromkeys("AB", lives)


@pytest.mark.parametrize("lives", [0, 6, True, 2.0, "3", None])
def test_invalid_lives(client, lives):
    with pytest.raises(ValueError):
        killer(lives=lives)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "rules_version": MODE, "lives": lives,
    }).status_code == 422
