"""Aufnahmeplan laden und streng prüfen (Schema `localdarts.dataset-plan/1`).

Ein Plan ist die vorab festgelegte Reihenfolge. `load_plan` lehnt alles ab, was später einen
nicht eindeutigen Boardzustand ergäbe: Die Prüfung läuft vor jedem Kamerazugriff.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..calibration.board import (
    HALF_SECTOR_DEG,
    SECTOR_WIDTH_DEG,
    SEGMENT_ORDER,
    BoardGeometry,
    segment_at,
)

PLAN_SCHEMA = "localdarts.dataset-plan/1"
SPLITS = ("probe", "dev", "holdout")
MAX_DARTS = 3
MISS_MAX_R_MM = 225.0
BOUNDARY_TOLERANCE_MM = 0.5
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_SECTOR_RE = re.compile(r"(\d+)\s*/\s*[A-Z]?(\d+)$")
_NUMBER_RE = re.compile(r"(\d+)$")

_GEO = BoardGeometry()
RING_RADII = {
    "double_aussen": _GEO.double_outer_r,
    "double_innen": _GEO.double_inner_r,
    "triple_aussen": _GEO.triple_outer_r,
    "triple_innen": _GEO.triple_inner_r,
    "bull_aussen": _GEO.outer_bull_r,
    "bull_innen": _GEO.bull_r,
}


class PlanError(ValueError):
    """Plan verletzt die Schnittstelle."""


@dataclass(frozen=True, eq=False)
class Plan:
    plan_id: str
    title: str
    scenes: tuple[dict, ...]
    sha256: str
    raw: dict
    data: bytes  # unveränderte Dateibytes, Grundlage von `sha256`

    @property
    def place_count(self) -> int:
        return sum(1 for s in self.scenes for step in s["steps"] if step["action"] == "place")


def load_plan(path: str | Path) -> Plan:
    data = Path(path).read_bytes()
    try:
        raw = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise PlanError(f"{path}: kein gültiges JSON: {exc}") from exc
    return parse_plan(raw, data)


def parse_plan(raw: Any, data: bytes) -> Plan:
    if not isinstance(raw, dict) or raw.get("schema") != PLAN_SCHEMA:
        raise PlanError(f"Unbekanntes Plan-Schema, erwartet {PLAN_SCHEMA}")
    plan_id = raw.get("plan_id")
    if not isinstance(plan_id, str) or not _ID_RE.match(plan_id):
        raise PlanError(f"Ungültige plan_id: {plan_id!r}")
    scenes = raw.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise PlanError("Plan enthält keine Szenen")
    seen_scenes: set[str] = set()
    seen_steps: set[str] = set()
    families: dict[str, str] = {}
    for scene in scenes:
        _check_scene(scene, seen_scenes, seen_steps, families)
    return Plan(plan_id, str(raw.get("title", "")), tuple(scenes), hashlib.sha256(data).hexdigest(),
                raw, data)


def _check_scene(scene: Any, seen_scenes: set[str], seen_steps: set[str],
                 families: dict[str, str]) -> None:
    if not isinstance(scene, dict):
        raise PlanError("Szene muss ein Objekt sein")
    sid = scene.get("scene_id")
    if not isinstance(sid, str) or not _ID_RE.match(sid):
        raise PlanError(f"Ungültige scene_id: {sid!r}")
    if sid in seen_scenes:
        raise PlanError(f"scene_id doppelt: {sid}")
    seen_scenes.add(sid)
    if "dart_set" in scene and (type(scene["dart_set"]) is not int
                                or scene["dart_set"] not in (1, 2)):
        raise PlanError(f"{sid}: unbekanntes dart_set {scene['dart_set']!r}")
    split, family = scene.get("split"), scene.get("family")
    if split not in SPLITS:
        raise PlanError(f"{sid}: unbekannter split {split!r}")
    if not isinstance(family, str) or not family:
        raise PlanError(f"{sid}: family fehlt")
    if families.setdefault(family, split) != split:
        raise PlanError(f"Familie {family} liegt in zwei Splits")
    steps = scene.get("steps")
    if not isinstance(steps, list) or not steps:
        raise PlanError(f"{sid}: keine Schritte")
    board: set[int] = set()
    for step in steps:
        _check_step(sid, step, seen_steps, board)
    if board:
        raise PlanError(f"{sid}: Szene endet nicht leer, es stecken noch {sorted(board)}")


def _check_step(sid: str, step: Any, seen: set[str], board: set[int]) -> None:
    if not isinstance(step, dict):
        raise PlanError(f"{sid}: Schritt muss ein Objekt sein")
    step_id = step.get("step_id")
    if not isinstance(step_id, str) or not _ID_RE.match(step_id):
        raise PlanError(f"{sid}: ungültige step_id {step_id!r}")
    if step_id in seen:
        raise PlanError(f"step_id doppelt: {step_id}")
    seen.add(step_id)
    action = step.get("action")
    if action == "place":
        dart = step.get("dart")
        if dart not in (1, 2, 3) or isinstance(dart, bool):
            raise PlanError(f"{step_id}: Dart-Nummer muss 1, 2 oder 3 sein")
        if dart in board:
            raise PlanError(f"{step_id}: Dart {dart} steckt bereits")
        board.add(dart)
        _check_target(step_id, step.get("target"))
    elif action == "remove":
        darts = step.get("darts")
        if not isinstance(darts, list) or not darts:
            raise PlanError(f"{step_id}: remove ohne Darts")
        if len(set(darts)) != len(darts) or not set(darts) <= board:
            raise PlanError(f"{step_id}: remove nennt Darts, die nicht stecken: {darts}")
        board.difference_update(darts)
    else:
        raise PlanError(f"{step_id}: unbekannte Aktion {action!r}")


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_target(step_id: str, target: Any) -> None:
    if not isinstance(target, dict):
        raise PlanError(f"{step_id}: target fehlt")
    x, y, field = target.get("x_mm"), target.get("y_mm"), target.get("field")
    if not _number(x) or not _number(y):
        raise PlanError(f"{step_id}: Koordinaten fehlen")
    actual = segment_at(x, y)
    if actual != field:
        raise PlanError(f"{step_id}: ({x}, {y}) liegt in {actual}, nicht in {field}")
    if field == "MISS" and math.hypot(x, y) > MISS_MAX_R_MM:
        raise PlanError(f"{step_id}: MISS außerhalb von r <= {MISS_MAX_R_MM:g} mm")
    boundary = target.get("boundary")
    if boundary is not None:
        _check_boundary(step_id, x, y, field, boundary)


def _check_boundary(step_id: str, x: float, y: float, field: str, boundary: Any) -> None:
    if not isinstance(boundary, dict):
        raise PlanError(f"{step_id}: boundary muss ein Objekt sein")
    kind, name, side = boundary.get("kind"), boundary.get("name"), boundary.get("side")
    distance = boundary.get("distance_mm")
    if not _number(distance):
        raise PlanError(f"{step_id}: boundary.distance_mm fehlt")
    if kind == "ring":
        if name not in RING_RADII:
            raise PlanError(f"{step_id}: unbekannte Ringgrenze {name!r}")
        actual = abs(math.hypot(x, y) - RING_RADII[name])
        if side != field:
            raise PlanError(f"{step_id}: boundary.side {side!r} ist nicht das Feld {field}")
    elif kind == "sector":
        actual = _sector_distance(step_id, x, y, str(name))
        if _sector_number(side) != _sector_number(field):
            raise PlanError(f"{step_id}: boundary.side {side!r} passt nicht zu {field}")
    else:
        raise PlanError(f"{step_id}: unbekannte Grenzart {kind!r}")
    if abs(actual - distance) > BOUNDARY_TOLERANCE_MM:
        raise PlanError(f"{step_id}: Grenzabstand {distance} mm, berechnet {actual:.2f} mm")


def _sector_number(field: Any) -> int | None:
    match = _NUMBER_RE.search(str(field))
    return int(match.group(1)) if match else None


def _sector_distance(step_id: str, x: float, y: float, name: str) -> float:
    match = _SECTOR_RE.search(name)
    if not match:
        raise PlanError(f"{step_id}: Sektorgrenze {name!r} nicht lesbar, erwartet z. B. S20/S5")
    a, b = int(match.group(1)), int(match.group(2))
    if a not in SEGMENT_ORDER or b not in SEGMENT_ORDER:
        raise PlanError(f"{step_id}: Sektorgrenze {name!r} nennt unbekannte Sektoren")
    ia, ib = SEGMENT_ORDER.index(a), SEGMENT_ORDER.index(b)
    count = len(SEGMENT_ORDER)
    if (ib - ia) % count == 1:
        wire = ia  # Draht zwischen Sektor ia und seinem Nachbarn im Uhrzeigersinn
    elif (ia - ib) % count == 1:
        wire = ib
    else:
        raise PlanError(f"{step_id}: Sektoren in {name!r} sind keine Nachbarn")
    angle = math.radians(HALF_SECTOR_DEG + SECTOR_WIDTH_DEG * wire)
    ux, uy = math.sin(angle), math.cos(angle)
    return abs(x * uy - y * ux)
