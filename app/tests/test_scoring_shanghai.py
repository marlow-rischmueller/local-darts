"""Regelbeispiele und Grenzen für Shanghai."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "shanghai-v1"


def game(players=("A", "B"), **options):
    return GameDriver(MatchConfig("shanghai", players, rules_version=MODE, **options))


def test_shanghai_wins_on_confirmation_and_correction_reopens():
    match = game()
    darts = match.throws("T20", "D1", "S1")
    assert [dart.effect for dart in darts] == [0, 2, 1]
    match.advance()
    match.throws("T1", "T1", "T1")
    assert match.view.presentation["provisional"] is None
    match.advance()

    assert match.view.presentation["goal"] == "2"
    first, _, last = match.throws("T2", "S2", "D2")
    assert match.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert match.view.presentation["provisional"]["text"].startswith("Shanghai")
    assert match.view.scores == {"A": 15, "B": 9}
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert match.record("D2").reason == "visit_locked"
    match.advance()
    assert (match.view.status, match.view.winner, match.view.current_player) == (MatchStatus.BEENDET, "A", "A")

    assert match.correct(last.dart_id, "S2").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert match.view.current_visit_id == first.visit_id
    assert match.view.presentation["provisional"] is None
    assert match.view.scores == {"A": 13, "B": 9}
    match.advance()
    assert match.view.current_player == "B" and match.view.presentation["goal"] == "2"
    assert Match.replay(match.match.events).state() == match.view


def test_round_limit_uses_scores_and_correction_can_create_a_draw():
    match = game(rounds=1)
    match.throws("T1", "D1", "T20")
    match.advance()
    _, final = match.throws("T1", "S1")
    assert match.view.status is MatchStatus.LAEUFT
    match.advance()
    assert match.view.status is MatchStatus.BEENDET
    assert match.view.winner == "A" and match.view.scores == {"A": 5, "B": 4}
    assert match.correct(final.dart_id, "D1").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner is None
    assert match.view.scores == {"A": 5, "B": 5}


@pytest.mark.parametrize("later_segments", [(), ("S2",)])
def test_historical_correction_recalculates_points_without_replacing_visits(later_segments):
    match = game()
    _, _, third = match.throws("S1", "D1", "MISS")
    match.advance()
    match.advance()
    match.throws(*later_segments)
    match.advance()
    match.throws(*later_segments)
    before = match.view
    visits = [(visit.visit_id, visit.player, visit.closed) for visit in match.match._game.visits]
    assert match.correct(third.dart_id, "T1").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert match.view.scores == {"A": 6 + 2 * bool(later_segments), "B": 2 * bool(later_segments)}
    assert [(visit.visit_id, visit.player, visit.closed) for visit in match.match._game.visits] == visits
    assert match.view.visit_phases == before.visit_phases
    assert [(d.dart_id, d.visit_id, d.player) for d in match.view.darts] == [
        (d.dart_id, d.visit_id, d.player) for d in before.darts
    ]
    assert Match.replay(match.match.events).state() == match.view


@pytest.mark.parametrize("rounds", [1, 7, 20])
def test_round_options_reach_the_last_target_in_order(rounds):
    match = game(("A",), rounds=rounds)
    for number in range(1, rounds + 1):
        assert match.view.presentation["progress"] == f"Runde {number} von {rounds}"
        assert match.view.presentation["goal"] == str(number)
        match.play(f"S{number}")
        match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner == "A"
    assert match.view.scores == {"A": rounds * (rounds + 1) // 2}


@pytest.mark.parametrize("rounds", [0, 21, True, "7", 1.5])
def test_invalid_round_options_are_rejected(client, rounds):
    with pytest.raises(ValueError):
        game(rounds=rounds)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, "rounds": rounds,
    }).status_code == 422


@pytest.mark.parametrize("mode, form_id, fields", [
    (MODE, "shanghai", [{"name": "rounds", "label": "Runden", "default": 7, "type": "integer",
                         "minimum": 1, "maximum": 20}]),
    ("halve-it-v1", "halve-it", []),
    ("bermuda-v1", "bermuda", []),
])
def test_party_contract_api_preview_and_supported_lineups(client, mode, form_id, fields):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == mode)
    assert (spec["status"], spec["form_id"], spec["teams"], spec["bots"], spec["fields"]) == (
        "freigegeben", form_id, False, False, fields,
    )
    for count in (0, 101, 108):  # F3.11 C (E-129): Höchstzahl 100
        players = tuple(f"P{number}" for number in range(1, count + 1))
        with pytest.raises(ValueError):
            MatchConfig("party", players, rules_version=mode)
        assert client.post("/api/matches", headers=SAME, json={
            "players": list(players), "rules_version": mode,
        }).status_code == 422

    players = ("A", "B", "C", "D")
    response = client.post("/api/matches", headers=SAME, json={"players": list(players), "rules_version": mode})
    assert response.status_code == 201
    match = GameDriver(MatchConfig("party", players, rules_version=mode))
    for player in players * 2:
        assert match.view.current_player == player
        match.advance()
