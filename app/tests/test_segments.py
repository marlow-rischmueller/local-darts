"""Segmente: gültige und ungültige Eingaben (RULE-001, GAME-002, Gegenfälle SEG-*)."""

import dataclasses

import pytest

from localdarts.game.dart import Segment, parse_segment

NUMBERS = range(1, 21)
VALID = (
    [(f"S{n}", n, 1) for n in NUMBERS]
    + [(f"D{n}", n, 2) for n in NUMBERS]
    + [(f"T{n}", n, 3) for n in NUMBERS]
    + [("S25", 25, 1), ("D25", 25, 2)]
)


@pytest.mark.parametrize(("text", "number", "multiplier"), VALID, ids=[v[0] for v in VALID])
def test_seg_01_valid_segment_is_parsed(text, number, multiplier):
    """SEG-01: Alle 62 Felder werden akzeptiert; Multiplikator stimmt.

    `points` ist je nach Lesart Grundwert oder Gesamtwert, siehe Unklarheit im Bericht.
    """
    segment = parse_segment(text)
    assert isinstance(segment, Segment)
    assert segment.multiplier == multiplier
    assert segment.points in (number, number * multiplier)


@pytest.mark.parametrize(("text", "number"), [("S1", 1), ("S20", 20), ("S25", 25)])
def test_seg_02_single_points_equal_field_value(text, number):
    """SEG-02: Single zählt den Feldwert."""
    assert parse_segment(text).points == number


def test_seg_03_miss_is_zero_zero():
    """SEG-03: MISS hat 0 Punkte und Multiplikator 0."""
    miss = parse_segment("MISS")
    assert (miss.points, miss.multiplier) == (0, 0)


@pytest.mark.parametrize(
    "text",
    ["T25", "S21", "D21", "T21", "D0", "T0", "S26", "D26", "S-1", "", "20", "S", "X20", "MISSS"],
)
def test_seg_04_invalid_segment_raises(text):
    """SEG-04 (Gegenfall): Ungültige Segmente führen zu ValueError."""
    with pytest.raises(ValueError):
        parse_segment(text)


def test_seg_05_outer_bull_is_not_a_double():
    """SEG-05 / X01-10: S25 ist kein Double, D25 ist ein Double."""
    assert parse_segment("S25").multiplier == 1
    assert parse_segment("D25").multiplier == 2


def test_seg_06_segments_compare_by_value():
    """SEG-06: Gleiche Texte ergeben gleiche Werte; D10 ist nicht S20."""
    assert parse_segment("T20") == parse_segment("T20")
    assert parse_segment("D10") != parse_segment("S20")


def test_seg_07_segment_is_immutable():
    """SEG-07: Segment ist eine frozen dataclass."""
    segment = parse_segment("S20")
    with pytest.raises(dataclasses.FrozenInstanceError):
        segment.points = 19
