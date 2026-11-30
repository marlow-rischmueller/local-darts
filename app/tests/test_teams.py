"""F3.2b: gemeinsamer Spielstand, einzelne Visits und Teamstatistik."""

import pytest

from helpers import GameDriver
from localdarts.game import InRule, MatchConfig, MatchStatus
from localdarts.game.state import GameState
from localdarts.game.stats import match_statistics, match_timing


def team_game(*, blue=("B1", "B2"), red=("A1", "A2"), **rules):
    return GameDriver(MatchConfig(
        "teams", (*red, *blue), start_score=301,
        teams=[{"name": "Rot", "players": red}, {"name": "Blau", "players": blue}],
        **rules,
    ))


def play_visit(game, player, *segments):
    assert game.view.current_player == player
    assert all(dart.player == player for dart in game.throws(*segments))
    game.advance()


def test_two_pairs_share_rest_and_restore_it_after_bust():
    game = team_game(legs_to_win_set=2)
    play_visit(game, "A1", *(["T20"] * 3))
    play_visit(game, "B1", "S20")
    assert game.view.current_player == "A2"
    assert game.view.visit_start_score == 121
    game.play("T20")
    assert game.view.scores == {"Rot": 61, "Blau": 281}
    assert game.play("T20").bust
    assert game.view.scores == {"Rot": 121, "Blau": 281}
    game.advance()
    play_visit(game, "B2", "MISS")
    play_visit(game, "A1", "MISS")
    play_visit(game, "B1", "MISS")
    assert game.view.checkout_hint is not None
    play_visit(game, "A2", "T20", "T19", "D2")
    assert game.view.legs == {"Rot": 1, "Blau": 0}
    assert game.view.leg_number == 2
    assert game.view.scores == {"Rot": 301, "Blau": 301}
    assert game.view.current_player == "B1"


@pytest.mark.parametrize(("red", "blue", "leg2"), [
    (("A1", "A2"), ("B1", "B2"), ("B1", "A1", "B2", "A2")),
    (("A1", "A2"), ("B1",), ("B1", "A1", "B1", "A2")),
    (("A1",), ("B1", "B2"), ("B1", "A1", "B2", "A1")),
])
def test_next_leg_starts_with_other_team_and_first_players(red, blue, leg2):
    game = team_game(red=red, blue=blue, legs_to_win_set=2)
    first = (red[0], blue[0], red[1 % len(red)])
    play_visit(game, first[0], "T20", "T20", "T20")
    play_visit(game, first[1], "MISS")
    play_visit(game, first[2], "T20", "T19", "D2")
    assert game.view.leg_number == 2
    for player in leg2:
        play_visit(game, player, "S1")


@pytest.mark.parametrize(("red", "blue", "order"), [
    (("A1",), ("B1", "B2"), ("A1", "B1", "A1", "B2")),
    (("A1", "A2"), ("B1",), ("A1", "B1", "A2", "B1")),
])
def test_unequal_teams_give_each_team_one_visit_per_round(red, blue, order):
    game = team_game(red=red, blue=blue)
    for player in order * 2:
        play_visit(game, player, "S1")
    assert game.view.scores == {"Rot": 297, "Blau": 297}


def test_double_in_is_shared_and_historical_correction_rescores_teammate():
    game = team_game(in_rule=InRule.DOUBLE)
    opener = game.play("D20")
    game.advance()
    play_visit(game, "B1", "T20")
    play_visit(game, "A2", "T20")
    assert game.view.scores == {"Rot": 201, "Blau": 301}
    assert game.correct(opener.dart_id, "S20").status == "ACCEPTED"
    assert game.view.scores == {"Rot": 301, "Blau": 301}


def test_statistics_credit_finishing_players_and_pool_team_visits_across_sets():
    game = team_game(legs_to_win_set=2, sets_to_win_match=2)
    play_visit(game, "A1", "T20", "T20", "T20")
    play_visit(game, "B1", "S20")
    play_visit(game, "A2", "T20", "T19", "D2")
    # Leg 2: Blau beginnt, jedes Team wieder mit seinem ersten Spieler (Review F3.2b B1).
    play_visit(game, "B1", "MISS")
    play_visit(game, "A1", "T20", "T20", "T20")
    play_visit(game, "B2", "MISS")
    play_visit(game, "A2", "T20", "T19", "D2")
    assert game.view.sets == {"Rot": 1, "Blau": 0}
    assert game.view.legs == {"Rot": 0, "Blau": 0}
    assert game.view.set_number == 2
    play_visit(game, "A1", "T20", "T20", "T20")
    play_visit(game, "B1", "MISS")
    play_visit(game, "A2", "T20", "T19", "D2")
    play_visit(game, "B1", "MISS")
    play_visit(game, "A1", "T20", "T20", "T20")
    play_visit(game, "B2", "MISS")
    play_visit(game, "A2", "T20", "T19", "D2")
    assert game.view.status is MatchStatus.BEENDET
    assert game.view.winner == "Rot"
    assert game.view.sets == {"Rot": 2, "Blau": 0}

    events = game.match.events
    state = GameState(MatchConfig.from_data(events[0].data))
    for event in events:
        state.apply(event)
    stats = match_statistics(state)
    assert [(leg["set"], leg["winner"]) for leg in stats["legs"]] == [(1, "A2"), (1, "A2"), (2, "A2"), (2, "A2")]
    assert [leg["set"] for leg in match_timing(events)["legs"]] == [1, 1, 2, 2]
    for player, expected in (("A1", (12, 720, 0)), ("A2", (12, 484, 4))):
        row = stats["match"][player]
        assert (row["darts"], row["points"], row["legs_won"]) == expected
    red = stats["teams"]["Rot"]
    assert (red["darts"], red["points"], red["legs_won"], red["best_leg_darts"]) == (24, 1204, 4, 6)
    assert red["segment_counts"] == {"D2": 4, "T19": 4, "T20": 16}
    assert stats["teams"]["Blau"]["points"] == 20
    assert stats["legs"][0]["teams"]["Rot"]["points"] == 301
