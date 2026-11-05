"""In-/Out-Regeln jenseits der Vertragstabelle (RULE-001, GAME-002, Gegenfälle RULE-*)."""

import pytest

from helpers import driver, solo_at_rest
from localdarts.game.config import InRule, OutRule
from localdarts.game.state import VisitPhase

OPEN = VisitPhase.OFFEN
LOCKED = VisitPhase.VORLAEUFIG_GESPERRT

IN_CASES = [
    # (Regel, Dart, Rest danach, geöffnet?)
    (InRule.STRAIGHT, "S1", 500, True),
    (InRule.STRAIGHT, "S25", 476, True),
    (InRule.DOUBLE, "S20", 501, False),
    (InRule.DOUBLE, "T20", 501, False),
    (InRule.DOUBLE, "S25", 501, False),
    (InRule.DOUBLE, "D1", 499, True),
    (InRule.DOUBLE, "D25", 451, True),
    (InRule.MASTER, "S20", 501, False),
    (InRule.MASTER, "S25", 501, False),
    (InRule.MASTER, "D20", 461, True),
    (InRule.MASTER, "D25", 451, True),
    (InRule.MASTER, "T1", 498, True),
]


@pytest.mark.parametrize(
    ("in_rule", "segment", "rest", "opened"),
    IN_CASES,
    ids=[f"{case[0].name}-{case[1]}" for case in IN_CASES],
)
def test_rule_01_in_table(in_rule, segment, rest, opened):
    """RULE-01 / §3: Double verlangt Double; Master Double oder Triple; D25 zählt als Double."""
    game = driver(in_rule=in_rule)
    assert game.play(segment).score_after == rest
    assert game.view.in_open is opened


@pytest.mark.parametrize("in_rule", [InRule.STRAIGHT, InRule.DOUBLE, InRule.MASTER])
def test_rule_02_miss_scores_nothing_under_every_in_rule(in_rule):
    """RULE-02 / §3: Miss ist Dartversuch ohne Punkte."""
    game = driver(in_rule=in_rule)
    dart = game.play("MISS")
    assert dart.score_after == 501
    assert dart.slot == 1


def test_rule_03_unopened_darts_consume_slots():
    """RULE-03 / §3: Punkte vor erfülltem In zählen nicht, verbrauchen aber Dartplätze."""
    game = driver(in_rule=InRule.DOUBLE)
    game.throws("S20", "S20", "S20")
    assert game.view.phase is LOCKED
    assert game.view.scores == {"A": 501}
    assert game.view.in_open is False


def test_rule_04_in_status_survives_into_next_visit():
    """RULE-04: Einmal geöffnet bleibt geöffnet; ungeöffnet bleibt ungeöffnet."""
    game = driver(in_rule=InRule.DOUBLE)
    game.throws("S20", "S20", "S20")
    game.advance()
    assert game.view.in_open is False
    assert game.play("S20").score_after == 501
    game.play("D20")
    game.advance()
    assert game.view.in_open is True
    assert game.play("S20").score_after == 441


def test_rule_05_in_status_is_per_player():
    """RULE-05: Das Öffnen von A öffnet B nicht."""
    game = driver(("A", "B"), in_rule=InRule.DOUBLE)
    game.play("D20")
    game.advance()
    assert game.view.current_player == "B"
    assert game.view.in_open is False
    assert game.play("S20").score_after == 501
    game.advance()
    assert game.view.current_player == "A"
    assert game.view.in_open is True


OUT_CASES = [
    # (Regel, Rest, Darts, Soll je Dart, Ergebnis)
    (OutRule.DOUBLE, 3, ("T1",), (3,), "BUST"),
    (OutRule.DOUBLE, 60, ("T20",), (60,), "BUST"),
    (OutRule.DOUBLE, 25, ("S25",), (25,), "BUST"),
    (OutRule.DOUBLE, 41, ("D20",), (41,), "BUST"),
    (OutRule.DOUBLE, 41, ("S1", "D20"), (40, 0), "CHECKOUT"),
    (OutRule.DOUBLE, 100, ("T20", "S20", "T20"), (40, 20, 100), "BUST"),
    (OutRule.MASTER, 40, ("D20",), (0,), "CHECKOUT"),
    (OutRule.MASTER, 40, ("S20", "S20"), (20, 40), "BUST"),
    (OutRule.MASTER, 60, ("T20",), (0,), "CHECKOUT"),
    (OutRule.MASTER, 50, ("D25",), (0,), "CHECKOUT"),
    (OutRule.MASTER, 25, ("S25",), (25,), "BUST"),
    (OutRule.MASTER, 40, ("T20",), (40,), "BUST"),
    (OutRule.STRAIGHT, 25, ("S25",), (0,), "CHECKOUT"),
    (OutRule.STRAIGHT, 60, ("T20",), (0,), "CHECKOUT"),
    (OutRule.STRAIGHT, 40, ("T20",), (40,), "BUST"),
]


@pytest.mark.parametrize(
    ("out_rule", "rest", "darts", "expected", "result"),
    OUT_CASES,
    ids=[f"{c[0].name}-{c[1]}-{'-'.join(c[2])}" for c in OUT_CASES],
)
def test_rule_06_out_table(out_rule, rest, darts, expected, result):
    """RULE-06 / §3: Checkout nur mit Regelfeld; Überwerfen und Rest 0 ohne Regelfeld sind Bust."""
    game = solo_at_rest(rest, out_rule=out_rule)
    thrown = game.throws(*darts)
    assert [dart.score_after for dart in thrown] == list(expected)
    assert game.view.provisional_checkout is (result == "CHECKOUT")
    assert game.view.provisional_bust is (result == "BUST")
    assert game.view.phase is LOCKED


def test_rule_07_rest_one_is_legal_under_straight_out():
    """RULE-07: Rest 1 ist nur bei Double/Master unerreichbar, bei Straight Out spielbar."""
    game = solo_at_rest(2, out_rule=OutRule.STRAIGHT)
    assert game.play("S1").score_after == 1
    assert game.view.phase is OPEN
    assert game.view.provisional_bust is False
    assert game.play("S1").checkout is True


def test_rule_08_bust_discards_whole_visit_progress():
    """RULE-08 / §3: Bust setzt den gesamten Fortschritt des Visits zurück, nicht nur den Dart."""
    game = solo_at_rest(100)
    game.throws("T20", "S20", "T20")
    assert game.view.scores == {"A": 100}
    game.advance()
    assert game.view.visit_start_score == 100
