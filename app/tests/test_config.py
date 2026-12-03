"""Konfiguration: Standardwerte und Konfigurationsfehler (GAME-001/002/003, X01-18, CFG-*)."""

import dataclasses

import pytest

from helpers import ACCEPTED, GameDriver, REJECTED
from localdarts.game.config import InRule, MatchConfig, OutRule
from localdarts.game.match import Match
from localdarts.game.state import MatchStatus


def test_x01_18_defaults():
    """X01-18: 501, Straight In, Double Out, Best of 1, Regelversion x01-v1."""
    cfg = MatchConfig(match_id="m", players=("A",))
    assert cfg.start_score == 501
    assert cfg.in_rule is InRule.STRAIGHT
    assert cfg.out_rule is OutRule.DOUBLE
    assert cfg.legs_to_win_set == 1
    assert cfg.sets_to_win_match == 1
    assert cfg.rules_version == "x01-v1"


def test_x01_18_default_match_has_exactly_one_leg():
    """X01-18: Keine zweite Leg nach dem ersten finalen Checkout; Standard ist nicht Best of 3."""
    game = GameDriver(MatchConfig(match_id="m", players=("A", "B")))
    assert game.view.scores == {"A": 501, "B": 501}
    game.win_leg("A")
    view = game.view
    assert view.status is MatchStatus.BEENDET
    assert view.winner == "A"
    assert view.legs == {"A": 1, "B": 0}
    assert view.leg_number == 1
    assert game.record("S20").status == REJECTED


def test_cfg_01_rules_version_reaches_view():
    """CFG-01 / §2: Regelversion ist Teil der Historie und sichtbar."""
    view = Match.start(MatchConfig(match_id="m-9", players=("A",)), 1.0).state()
    assert view.rules_version == "x01-v1"
    assert view.match_id == "m-9"


@pytest.mark.parametrize("start_score", [301, 501, 701])
def test_cfg_02_allowed_start_scores(start_score):
    """CFG-02 / GAME-002: 301/501/701 sind erlaubt."""
    view = Match.start(
        MatchConfig(match_id="m", players=("A",), start_score=start_score), 1.0
    ).state()
    assert view.scores == {"A": start_score}
    assert view.visit_start_score == start_score


@pytest.mark.parametrize("start_score", [0, -501, 1, 100002, 100003, 10**9, "301", 301.0, True])
def test_cfg_03_invalid_start_score_raises(start_score):
    """CFG-03 (Gegenfall): Andere Startwerte führen zu ValueError."""
    with pytest.raises(ValueError):
        Match.start(MatchConfig(match_id="m", players=("A",), start_score=start_score), 1.0)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_cfg_04_one_to_four_players(count):
    """CFG-04 / GAME-001: 1 bis 4 Spieler einschließlich Solo."""
    players = tuple("ABCD"[:count])
    view = Match.start(MatchConfig(match_id="m", players=players), 1.0).state()
    assert set(view.scores) == set(players)
    assert view.current_player == players[0]


@pytest.mark.parametrize("count", [0, 101, 108])
def test_cfg_05_invalid_player_count_raises(count):
    """CFG-05 (Gegenfall): 0 oder mehr als 100 Spieler führen zu ValueError."""
    players = tuple(f"P{index}" for index in range(count))
    with pytest.raises(ValueError):
        Match.start(MatchConfig(match_id="m", players=players), 1.0)


@pytest.mark.parametrize("value", [0, -1])
@pytest.mark.parametrize("field", ["legs_to_win_set", "sets_to_win_match"])
def test_cfg_06_non_positive_format_raises(field, value):
    """CFG-06 (Gegenfall, GAME-003): Nicht positive Leg-/Set-Ziele sind nie gewinnbar."""
    with pytest.raises(ValueError):
        Match.start(MatchConfig(match_id="m", players=("A",), **{field: value}), 1.0)


@pytest.mark.parametrize("in_rule", [InRule.STRAIGHT, InRule.DOUBLE, InRule.MASTER])
@pytest.mark.parametrize("out_rule", [OutRule.STRAIGHT, OutRule.DOUBLE, OutRule.MASTER])
def test_cfg_07_in_and_out_are_independent(in_rule, out_rule):
    """CFG-07 / GAME-002: In- und Out-Regel sind getrennt konfigurierbar."""
    game = GameDriver(
        MatchConfig(match_id="m", players=("A",), in_rule=in_rule, out_rule=out_rule)
    )
    assert game.record("MISS").status == ACCEPTED


def test_cfg_08_config_is_immutable():
    """CFG-08: MatchConfig ist eine frozen dataclass."""
    cfg = MatchConfig(match_id="m", players=("A",))
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.start_score = 301
