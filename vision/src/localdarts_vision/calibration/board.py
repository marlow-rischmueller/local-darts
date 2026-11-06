"""Reine Boardgeometrie (Millimeter, Ursprung Bull, +y zur 20, x nach rechts)."""
from __future__ import annotations

import math
from dataclasses import dataclass

SEGMENT_ORDER = (20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5)
SECTOR_WIDTH_DEG = 18.0
HALF_SECTOR_DEG = SECTOR_WIDTH_DEG / 2.0
ANGLE_EPS = 1e-9  # Toleranz (in Sektoreinheiten) gegen Rundungsfehler exakt auf Sektorgrenzen


# Konvention: Radien jeweils bis zur Außenkante der Drähte bzw. bis zum Drahtmittel konventioneller Drähte
# (UKDA-Regel 4.1j: Doppel 162/170 mm, Triple-Außendraht 107,4 mm, Innenabstand 8 mm => Triple innen 99,4 mm).
# Abgeglichen an echten Leerbildern, siehe Nachtrag Version 2 der Schnittstelle.
@dataclass(frozen=True)
class BoardGeometry:
    bull_r: float = 6.35
    outer_bull_r: float = 15.9
    triple_inner_r: float = 99.4
    triple_outer_r: float = 107.4
    double_inner_r: float = 162.0
    double_outer_r: float = 170.0


def _sector_index(x_mm: float, y_mm: float) -> int:
    theta = math.degrees(math.atan2(x_mm, y_mm)) % 360.0
    return int(math.floor((theta + HALF_SECTOR_DEG) / SECTOR_WIDTH_DEG + ANGLE_EPS)) % len(SEGMENT_ORDER)


def segment_at(x_mm: float, y_mm: float, geometry: BoardGeometry = BoardGeometry()) -> str:
    r = math.hypot(x_mm, y_mm)
    if r >= geometry.double_outer_r:
        return "MISS"
    if r < geometry.bull_r:
        return "D25"
    if r < geometry.outer_bull_r:
        return "S25"
    number = SEGMENT_ORDER[_sector_index(x_mm, y_mm)]
    if r >= geometry.double_inner_r:
        return f"D{number}"
    if geometry.triple_inner_r <= r < geometry.triple_outer_r:
        return f"T{number}"
    return f"S{number}"


def _segment_distance(px: float, py: float, ux: float, uy: float, t0: float, t1: float) -> float:
    """Abstand des Punktes zum Strahlstück t0..t1 entlang der Einheitsrichtung (ux, uy)."""
    t = min(max(px * ux + py * uy, t0), t1)
    return math.hypot(px - t * ux, py - t * uy)


def wire_distance_mm(x_mm: float, y_mm: float, geometry: BoardGeometry = BoardGeometry()) -> float:
    """Abstand zur nächsten Feldgrenze: Ringe und Sektordrähte (nur zwischen Außenbull und Doppelaußenring)."""
    r = math.hypot(x_mm, y_mm)
    radii = (
        geometry.bull_r,
        geometry.outer_bull_r,
        geometry.triple_inner_r,
        geometry.triple_outer_r,
        geometry.double_inner_r,
        geometry.double_outer_r,
    )
    best = min(abs(r - ring) for ring in radii)
    theta = math.degrees(math.atan2(x_mm, y_mm)) % 360.0
    k = math.floor((theta - HALF_SECTOR_DEG) / SECTOR_WIDTH_DEG)  # Draht k liegt bei 9 + 18k Grad
    for wire in (k, k + 1):
        a = math.radians(HALF_SECTOR_DEG + SECTOR_WIDTH_DEG * wire)
        best = min(
            best,
            _segment_distance(x_mm, y_mm, math.sin(a), math.cos(a), geometry.outer_bull_r, geometry.double_outer_r),
        )
    return best


def sector_point(sector: int, radius_mm: float) -> tuple[float, float]:
    """Punkt in der Mitte des Sektors `sector` (1..20) im Abstand `radius_mm`."""
    angle = math.radians(SECTOR_WIDTH_DEG * SEGMENT_ORDER.index(sector))
    return radius_mm * math.sin(angle), radius_mm * math.cos(angle)
