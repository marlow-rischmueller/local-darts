"""Deterministisches Wurfmodell für lokale X01-Bots."""

import math
import random

from .game.checkout_hint import checkout_hint
from .game.config import InRule, OutRule
from .game.dart import Segment, parse_segment
from .game.modes.x01 import opening_checkout
from .game.scoring import SLOTS_PER_VISIT

# Millimeter und Sektorfolge wie in vision/.../calibration/board.py.
_SECTORS = (20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5)
_BULL, _OUTER_BULL = 6.35, 15.9
_TRIPLE_INNER, _TRIPLE_OUTER = 99.4, 107.4
_DOUBLE_INNER, _DOUBLE_OUTER = 162.0, 170.0
_FIELD_WIDTH, _ANGLE_EPS = 18.0, 1e-9
_SINGLES, _DOUBLES, _TRIPLES = (
    tuple(parse_segment(f"{ring}{sector}") for sector in _SECTORS) for ring in "SDT"
)
_MISS, _S25, _D25 = (parse_segment(code) for code in ("MISS", "S25", "D25"))
_AIM_RADII = (
    (_SINGLES, (_TRIPLE_OUTER + _DOUBLE_INNER) / 2),
    (_DOUBLES, (_DOUBLE_INNER + _DOUBLE_OUTER) / 2),
    (_TRIPLES, (_TRIPLE_INNER + _TRIPLE_OUTER) / 2),
)
_ANGLES = tuple(math.radians(_FIELD_WIDTH * index) for index in range(len(_SECTORS)))
_TARGETS = {
    segment.code: (radius * math.sin(angle), radius * math.cos(angle))
    for fields, radius in _AIM_RADII
    for segment, angle in zip(fields, _ANGLES)
}
_TARGETS.update(D25=(0.0, 0.0), S25=(0.0, (_BULL + _OUTER_BULL) / 2))

# Offline-Kalibrierung auf 501 Straight-In/Double-Out mit 350 Legs je Sigma,
# Matchseeds aus Random(39800). Die Abnahme verwendet eigene Seeds.
SIGMAS = {20: 44.0, 30: 28.0, 40: 20.4, 50: 15.7, 60: 12.8,
          70: 10.6, 80: 8.9, 90: 7.4, 100: 6.1}


def segment_at(x: float, y: float) -> Segment:
    radius = math.hypot(x, y)
    if radius >= _DOUBLE_OUTER:
        return _MISS
    if radius < _BULL:
        return _D25
    if radius < _OUTER_BULL:
        return _S25
    angle = math.degrees(math.atan2(x, y)) % 360.0
    sector = int((angle + _FIELD_WIDTH / 2) / _FIELD_WIDTH + _ANGLE_EPS) % len(_SECTORS)
    if radius >= _DOUBLE_INNER:
        return _DOUBLES[sector]
    if _TRIPLE_INNER <= radius < _TRIPLE_OUTER:
        return _TRIPLES[sector]
    return _SINGLES[sector]


def _opening_target(rest: int, in_rule: InRule, out_rule: OutRule, fallback: str) -> str:
    finish = opening_checkout(rest, in_rule, out_rule)
    if finish is not None:
        return finish.code

    max_points = rest - (1 if out_rule is OutRule.STRAIGHT else 2)
    usual = parse_segment(fallback)
    if usual.points <= max_points and in_rule.accepts(usual):
        return fallback

    return max(
        (segment for segment in _TRIPLES + _DOUBLES + (_D25,)
         if segment.points <= max_points and in_rule.accepts(segment)),
        key=lambda segment: segment.points,
        default=usual,
    ).code


def throw(seed: int, level: int, visit: int, slot: int, rest: int, in_rule: InRule,
          in_open: bool, out_rule: OutRule, *, draw_slot: int | None = None) -> tuple[Segment, tuple[float, float]]:
    if in_rule is InRule.DOUBLE and not in_open:
        target = "D20"
    else:
        hint = checkout_hint(rest, SLOTS_PER_VISIT + 1 - slot, out_rule) if rest <= 170 else None
        target = hint[0] if hint else "T20"
    if not in_open and in_rule is not InRule.STRAIGHT:
        target = _opening_target(rest, in_rule, out_rule, target)
    x, y = _TARGETS[target]
    draw_slot = slot if draw_slot is None else draw_slot
    # Die ersten drei Zufallsslots behalten ihre Seed-Kodierung. Ab dem
    # vierten Wurf stehen Visit und Zufallsslot getrennt im Seed.
    throw_seed: int | str
    if draw_slot <= SLOTS_PER_VISIT:
        throw_seed = ((visit * 4 + draw_slot) << 64) | seed
    else:
        throw_seed = f"{seed}:{visit}:{draw_slot}"
    rng = random.Random(throw_seed)
    sigma = SIGMAS[level]
    position = (rng.gauss(x, sigma), rng.gauss(y, sigma))
    return segment_at(*position), position
