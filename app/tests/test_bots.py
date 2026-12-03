"""F3.9: Boardgeometrie, Zielwahl und T-BOT-001-P (simulierte 501-Legs)."""
import importlib.util
import math
import random
import sys
from pathlib import Path

import pytest

from helpers import driver
from localdarts.game import InRule, OutRule, parse_segment

LEVELS = tuple(range(20, 101, 10))


def test_bot_board_geometry_matches_vision(monkeypatch):
    path = Path(__file__).resolve().parents[2] / "vision/src/localdarts_vision/calibration/board.py"
    spec = importlib.util.spec_from_file_location("vision_board_for_bots", path)
    board = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, board)
    spec.loader.exec_module(board)
    from localdarts.bots import segment_at

    geometry = board.BoardGeometry()
    radii = (geometry.bull_r, geometry.outer_bull_r, geometry.triple_inner_r,
             geometry.triple_outer_r, geometry.double_inner_r, geometry.double_outer_r)
    # Axialpunkte vermeiden Rundung beim Vergleich genau auf Ringgrenzen.
    for radius in (0, *radii):
        assert segment_at(0, radius).code == board.segment_at(0, radius)
    for sector in range(20):
        for offset in (-9.01, -9, -8.99, 0, 8.99, 9, 9.01):
            angle = math.radians(18 * sector + offset)
            for radius in radii:
                for distance in (radius - 0.01, radius + 0.01):
                    x, y = distance * math.sin(angle), distance * math.cos(angle)
                    assert segment_at(x, y).code == board.segment_at(x, y)


@pytest.mark.parametrize("rest, slot, in_rule, in_open, out_rule, target", [
    (171, 1, InRule.STRAIGHT, True, OutRule.DOUBLE, "T20"),
    (169, 1, InRule.STRAIGHT, True, OutRule.DOUBLE, "T20"),
    (170, 2, InRule.STRAIGHT, True, OutRule.DOUBLE, "T20"),
    (40, 3, InRule.STRAIGHT, True, OutRule.DOUBLE, "D20"),
    (170, 3, InRule.DOUBLE, False, OutRule.DOUBLE, "D20"),
    (60, 3, InRule.DOUBLE, True, OutRule.MASTER, "T20"),
    (25, 3, InRule.STRAIGHT, True, OutRule.STRAIGHT, "S25"),
    (170, 1, InRule.STRAIGHT, True, OutRule.DOUBLE, "T20"),
    (110, 2, InRule.STRAIGHT, True, OutRule.DOUBLE, "T20"),
    (100, 2, InRule.STRAIGHT, True, OutRule.DOUBLE, "T20"),
    (80, 2, InRule.STRAIGHT, True, OutRule.DOUBLE, "T16"),
])
def test_bot_aims_at_first_checkout_dart_or_fallback(monkeypatch, rest, slot, in_rule, in_open, out_rule, target):
    from localdarts.bots import throw

    monkeypatch.setattr(random.Random, "gauss", lambda self, mu, sigma: mu)
    segment, _ = throw(7, 100, 1, slot, rest, in_rule, in_open, out_rule)
    assert segment == parse_segment(target)


@pytest.mark.parametrize("start, targets", [
    (2, ("D1", "D1", "D1", "D1")),
    (3, ("D20", "T1", "S1", "S1")),
    (4, ("D2", "D2", "D2", "D2")),
    (40, ("D20", "D20", "D20", "D20")),
    (41, ("D19", "D20", "T13", "S1")),
])
def test_bot_aim_at_small_start(monkeypatch, start, targets):
    from localdarts.bots import throw

    monkeypatch.setattr(random.Random, "gauss", lambda self, mu, sigma: mu)
    for (in_rule, out_rule), target in zip(SMALL_START_RULES, targets, strict=True):
        segment, _ = throw(33, 100, 1, 1, start, in_rule, False, out_rule)
        assert segment.code == target, (start, in_rule, out_rule)


SMALL_START_RULES = (
    (InRule.DOUBLE, OutRule.DOUBLE),
    (InRule.MASTER, OutRule.STRAIGHT),
    (InRule.MASTER, OutRule.DOUBLE),
    (InRule.STRAIGHT, OutRule.DOUBLE),
)


@pytest.mark.parametrize("in_rule, out_rule", SMALL_START_RULES)
@pytest.mark.parametrize("start", [2, 3, 4, 40, 41])
def test_level_100_bot_plays_small_start_within_300_darts(start, in_rule, out_rule):
    from localdarts.bots import throw

    if start == 3 and in_rule is not InRule.STRAIGHT and out_rule is OutRule.DOUBLE:
        with pytest.raises(ValueError):  # nie beendbar, wird beim Anlegen abgelehnt
            driver(start_score=start, in_rule=in_rule, out_rule=out_rule)
        return
    game = driver(start_score=start, in_rule=in_rule, out_rule=out_rule)
    darts = 0
    for visit in range(1, 301):
        for slot in (1, 2, 3):
            view = game.view
            segment, _ = throw(33, 100, visit, slot, view.scores["A"], in_rule, view.in_open, out_rule)
            dart = game.play(segment.code)
            darts += 1
            if dart.checkout or dart.bust or darts == 300:
                break
        game.advance()
        if game.view.winner or darts == 300:
            break

    if start == 3 and out_rule is OutRule.DOUBLE and in_rule is not InRule.STRAIGHT:
        # D1 lässt den Bust-Rest 1. T1 kann bei Double-Out nicht abschließen.
        assert game.view.scores == {"A": 3}
        assert not game.view.in_open
        assert game.view.winner is None
    else:
        assert game.view.winner == "A", f"Kein Checkout nach {darts} Darts"


def test_bot_throw_is_deterministic_per_seed_visit_and_slot():
    from localdarts.bots import throw

    def sequence(seed):
        return [
            throw(seed, 40, visit, slot, 501, InRule.STRAIGHT, True, OutRule.DOUBLE)
            for visit in range(1, 8) for slot in range(1, 4)
        ]

    first = sequence(39)
    assert first == sequence(39)
    assert first != sequence(40)
    assert len({position for _, position in first}) == 21


def _leg_darts(throw, seed, level):
    """Schnelle Simulation der Straight-In-/Double-Out-Wertung ohne Server und I/O."""
    darts, rest = 0, 501
    for visit in range(1, 1001):
        start_rest = rest
        for slot in (1, 2, 3):
            segment, _ = throw(seed, level, visit, slot, rest, InRule.STRAIGHT, True, OutRule.DOUBLE)
            assert parse_segment(segment.code) == segment
            darts += 1
            rest -= segment.points
            if rest == 0 and OutRule.DOUBLE.accepts(segment):
                assert segment.multiplier == 2
                return darts
            if rest <= 1:
                rest = start_rest
                break
    pytest.fail(f"Kein Checkout für Stufe {level}, Seed {seed}")


def test_bot_levels_2000_legs_each():
    from localdarts.bots import SIGMAS, throw

    # Fester, von der Tabellenkalibrierung unabhängiger Seed für T-BOT-001-P.
    rng = random.Random(39001)
    seeds = [rng.getrandbits(64) for _ in range(2000)]
    averages = [
        3 * 501 * len(seeds) / sum(_leg_darts(throw, seed, level) for seed in seeds)
        for level in LEVELS
    ]
    print("501 Double-Out, 2000 Legs je Stufe:", dict(zip(LEVELS, map(lambda avg: round(avg, 2), averages))))
    assert all(low > high for low, high in zip((SIGMAS[level] for level in LEVELS),
                                               (SIGMAS[level] for level in LEVELS[1:])))
    assert all(low < high for low, high in zip(averages, averages[1:]))
    for level, average in zip(LEVELS, averages):
        assert average == pytest.approx(level, rel=0.10)
