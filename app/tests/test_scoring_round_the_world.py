"""F3.10b2: Regelbeispiele und Korrekturen für Round the World."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "round-the-world-v1"


def game(**options):
    return GameDriver(MatchConfig("world", ("A", "B"), rules_version=MODE, **options))


def test_fixed_rounds_ring_points_and_bull():
    match = game()
    assert match.view.presentation["goal"] == "1"
    assert [dart.effect for dart in match.throws("S1", "D1", "T1")] == [1, 2, 3]
    match.advance()
    assert match.view.presentation["goal"] == "1"
    assert [dart.effect for dart in match.throws("T20", "T2", "MISS")] == [0, 0, 0]
    match.advance()
    for target in range(2, 21):
        for player in ("A", "B"):
            assert match.view.current_player == player
            assert match.view.presentation["goal"] == str(target)
            match.advance()
    assert match.view.status is MatchStatus.LAEUFT
    assert match.view.presentation["goal"] == "Bull"
    assert [dart.effect for dart in match.throws("S25", "D25", "T20")] == [1, 2, 0]
    match.advance()
    match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 9, "B": 0},
    )


def test_no_bull_correction_after_end_changes_winner_without_reinterpreting_other_players_darts():
    match = game(include_bull=0)
    original = match.play("T1")
    match.advance()
    for _ in range(38):
        match.advance()
    other = match.play("D20")
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner == "A"
    assert match.correct(original.dart_id, "MISS").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert match.view.darts[-1] == other
    assert match.view.presentation["goal"] == "20"
    match.advance()
    assert match.view.scores == {"A": 0, "B": 2} and match.view.winner == "B"
    assert Match.replay(match.match.events).state() == match.view


def test_equal_points_draw():
    match = game(include_bull=0)
    for _ in range(40):
        match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner is None


@pytest.mark.parametrize("value", [-1, 2, True, "1", None])
def test_invalid_bull_option_rejected(client, value):
    with pytest.raises(ValueError):
        game(include_bull=value)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, "include_bull": value,
    }).status_code == 422


def test_api_describes_preview_and_bull_option(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["status"], spec["teams"], spec["bots"]) == ("freigegeben", False, False)
    assert len(spec["fields"]) == 1
    field = spec["fields"][0]
    assert field["name"] == "include_bull" and field["default"] == 1
    assert [item["value"] for item in field["choices"]] == [0, 1]
