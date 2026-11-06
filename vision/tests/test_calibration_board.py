"""PK-04: reine Boardgeometrie. Sollwerte werden hier unabhängig (Winkel/Radius) berechnet."""
from __future__ import annotations

import math

import pytest

from calib_helpers import ORDER
from localdarts_vision.calibration.board import (
    SEGMENT_ORDER,
    BoardGeometry,
    sector_point,
    segment_at,
    wire_distance_mm,
)

RING_CASES = [(50.0, "S"), (103.0, "T"), (135.0, "S"), (166.0, "D")]


def _pt(angle_deg: float, r: float) -> tuple[float, float]:
    a = math.radians(angle_deg)
    return r * math.sin(a), r * math.cos(a)


def test_segment_order_is_clockwise_from_top() -> None:
    assert tuple(SEGMENT_ORDER) == ORDER


def test_default_geometry_values() -> None:
    g = BoardGeometry()
    assert (g.bull_r, g.outer_bull_r) == (6.35, 15.9)
    assert (g.triple_inner_r, g.triple_outer_r) == (99.4, 107.4)
    assert (g.double_inner_r, g.double_outer_r) == (162.0, 170.0)


@pytest.mark.parametrize("idx", range(20))
@pytest.mark.parametrize("r,prefix", RING_CASES)
def test_every_sector_and_ring(idx: int, r: float, prefix: str) -> None:
    n = ORDER[idx]
    assert segment_at(*_pt(18.0 * idx, r)) == f"{prefix}{n}"
    assert segment_at(*_pt(18.0 * idx + 8.0, r)) == f"{prefix}{n}"
    assert segment_at(*_pt(18.0 * idx - 8.0, r)) == f"{prefix}{n}"
    assert segment_at(*_pt(18.0 * idx + 9.5, r)) == f"{prefix}{ORDER[(idx + 1) % 20]}"
    assert segment_at(*_pt(18.0 * idx - 9.5, r)) == f"{prefix}{ORDER[(idx - 1) % 20]}"


def test_bull_outer_bull_and_miss() -> None:
    assert segment_at(0.0, 0.0) == "D25"
    assert segment_at(3.0, 4.0) == "D25"
    assert segment_at(-5.0, 0.0) == "D25"
    assert segment_at(0.0, 10.0) == "S25"
    assert segment_at(-12.0, -3.0) == "S25"
    assert segment_at(0.0, 200.0) == "MISS"
    assert segment_at(-300.0, 250.0) == "MISS"


@pytest.mark.parametrize(
    "r,expected",
    [
        (6.349, "D25"),
        (6.35, "S25"),  # genau auf dem Radius: äußeres Feld
        (15.89, "S25"),
        (15.9, "S20"),
        (99.39, "S20"),
        (99.4, "T20"),
        (107.39, "T20"),
        (107.4, "S20"),
        (161.99, "S20"),
        (162.0, "D20"),
        (169.99, "D20"),
        (170.0, "MISS"),
        (171.0, "MISS"),
    ],
)
def test_radius_boundaries_on_the_20_axis(r: float, expected: str) -> None:
    assert segment_at(0.0, r) == expected


@pytest.mark.parametrize(
    "x,y,expected",
    [
        (75.0, 75.0, "T4"),  # 45 Grad genau: Grenze 18|4 -> im Uhrzeigersinn folgender Sektor
        (75.0, -75.0, "T2"),  # 135 Grad: Grenze 15|2
        (-75.0, -75.0, "T16"),  # 225 Grad: Grenze 7|16
        (-75.0, 75.0, "T12"),  # 315 Grad: Grenze 9|12
        (60.0, 60.0, "S4"),
    ],
)
def test_exact_sector_boundary_belongs_to_following_clockwise_sector(x: float, y: float, expected: str) -> None:
    assert segment_at(x, y) == expected


def test_sector_boundaries_near_top() -> None:
    assert segment_at(*_pt(-8.99, 120.0)) == "S20"
    assert segment_at(*_pt(-9.01, 120.0)) == "S5"
    assert segment_at(*_pt(8.99, 120.0)) == "S20"
    assert segment_at(*_pt(9.01, 120.0)) == "S1"


def test_sector_point_known_values() -> None:
    assert sector_point(20, 100.0) == pytest.approx((0.0, 100.0), abs=1e-9)
    assert sector_point(6, 100.0) == pytest.approx((100.0, 0.0), abs=1e-9)
    assert sector_point(3, 50.0) == pytest.approx((0.0, -50.0), abs=1e-9)
    assert sector_point(11, 100.0) == pytest.approx((-100.0, 0.0), abs=1e-9)
    assert sector_point(1, 100.0) == pytest.approx(_pt(18.0, 100.0), abs=1e-9)
    assert sector_point(5, 80.0) == pytest.approx(_pt(-18.0, 80.0), abs=1e-9)


@pytest.mark.parametrize("idx", range(20))
def test_sector_point_roundtrips_through_segment_at(idx: int) -> None:
    n = ORDER[idx]
    assert sector_point(n, 135.0) == pytest.approx(_pt(18.0 * idx, 135.0), abs=1e-9)
    assert segment_at(*sector_point(n, 135.0)) == f"S{n}"
    assert segment_at(*sector_point(n, 103.0)) == f"T{n}"
    assert segment_at(*sector_point(n, 166.0)) == f"D{n}"


def test_wire_distance_radial_rings() -> None:
    assert wire_distance_mm(0.0, 103.4) == pytest.approx(4.0, abs=1e-6)
    assert wire_distance_mm(0.0, 100.4) == pytest.approx(1.0, abs=1e-6)
    assert wire_distance_mm(0.0, 166.0) == pytest.approx(4.0, abs=1e-6)
    assert wire_distance_mm(0.0, 175.0) == pytest.approx(5.0, abs=1e-6)
    assert wire_distance_mm(0.0, 99.4) == pytest.approx(0.0, abs=1e-6)
    assert wire_distance_mm(0.0, 3.0) == pytest.approx(3.35, abs=1e-6)


def test_wire_distance_to_sector_wire() -> None:
    expected = 130.0 * math.sin(math.radians(9.0))
    assert wire_distance_mm(0.0, 130.0) == pytest.approx(expected, abs=1e-6)
    assert wire_distance_mm(*_pt(9.0, 130.0)) == pytest.approx(0.0, abs=1e-6)
    assert wire_distance_mm(*_pt(-5.0, 130.0)) == pytest.approx(130.0 * math.sin(math.radians(4.0)), abs=1e-6)


def test_wire_distance_is_never_negative() -> None:
    for x, y in [(0, 0), (10, 10), (-120, 40), (300, 300), (0, 170)]:
        assert wire_distance_mm(float(x), float(y)) >= 0.0


# --- Nachbesserung Review 1 (Befunde 6 und 7) ---
@pytest.mark.parametrize("radius", [20.0, 60.0, 103.4, 120.0, 135.0, 166.0])
@pytest.mark.parametrize("k", range(20))
def test_all_sector_boundaries_belong_to_following_sector_despite_rounding(k: int, radius: float) -> None:
    # Grenze zwischen Position k und k+1 bei 18k+9 Grad, über sin/cos erzeugt (Rundungsfehler).
    x, y = _pt(18.0 * k + 9.0, radius)
    assert segment_at(x, y)[1:] == str(ORDER[(k + 1) % 20])


def test_review_rounding_cases() -> None:
    assert segment_at(*_pt(189.0, 120.0)) == "S19"
    assert segment_at(*_pt(225.0, 120.0)) == "S16"


def test_wire_distance_ignores_sector_wires_outside_the_board() -> None:
    assert wire_distance_mm(*_pt(9.0, 250.0)) == pytest.approx(80.0, abs=1e-6)
    assert wire_distance_mm(*_pt(0.0, 250.0)) == pytest.approx(80.0, abs=1e-6)


def test_wire_distance_inside_outer_bull_ignores_sector_wires() -> None:
    # Draht beginnt erst am Außenbull: bei r=10 ist der Ring (15.9 bzw. 6.35) näher als jeder Draht.
    assert wire_distance_mm(*_pt(9.0, 10.0)) == pytest.approx(3.65, abs=1e-6)


def test_wire_distance_at_wire_end_points() -> None:
    assert wire_distance_mm(*_pt(9.0, 170.0)) == pytest.approx(0.0, abs=1e-6)
    assert wire_distance_mm(*_pt(9.0, 15.9)) == pytest.approx(0.0, abs=1e-6)
