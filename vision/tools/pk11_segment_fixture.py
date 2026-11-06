"""Generate the deterministic PK-11 browser geometry oracle (no hardware).

Run with vision/src on PYTHONPATH. Coordinates are serialized BEFORE they are
classified, so JavaScript tests exercise precisely the same input as Python.
"""
from __future__ import annotations

from dataclasses import asdict
import json
import math
from pathlib import Path

from localdarts_vision.calibration.board import BoardGeometry, SEGMENT_ORDER, segment_at


def build_fixture() -> dict:
    geometry = BoardGeometry()
    points: dict[tuple[float, float], str] = {}
    groups: dict[str, int] = {}

    def add(group: str, x: float, y: float) -> None:
        # Nine decimals retain the requested 0.01 mm / 0.01 degree offsets.
        point = (round(x, 9) or 0.0, round(y, 9) or 0.0)
        points[point] = segment_at(*point)
        groups[group] = groups.get(group, 0) + 1

    def polar(group: str, radius: float, degrees: float) -> None:
        angle = math.radians(degrees)
        add(group, radius * math.sin(angle), radius * math.cos(angle))

    for x in range(-220, 221, 10):
        for y in range(-220, 221, 10):
            add("grid", x, y)
    # Every ring, from both sides and on the boundary, along all sector centres
    # and sector boundaries. Axis points also retain exact decimal radii.
    for radius in asdict(geometry).values():
        for angle in range(0, 360, 9):
            for delta in (-0.01, 0.0, 0.01):
                polar("rings", radius + delta, angle)
    # Every sector boundary, both sides and exact, in every scoring ring.
    for angle in range(9, 360, 18):
        for radius in (20, 60, 99.4, 103, 107.4, 130, 162, 166, 169.99, 180):
            for delta in (-0.01, 0.0, 0.01):
                polar("sectors", radius, angle + delta)
    for radius in (0, 3, 6.34, 6.35, 6.36, 15.89, 15.9, 15.91, 170, 170.01, 225):
        for angle in range(0, 360, 18):
            polar("bull_miss", radius, angle)
    return {
        "schema": "localdarts.pk11-segments/1",
        "source": "localdarts_vision.calibration.board.segment_at",
        "geometry": asdict(geometry),
        "segment_order": list(SEGMENT_ORDER),
        "groups": groups,
        "points": [[x, y, field] for (x, y), field in points.items()],
    }


def main() -> None:
    destination = Path(__file__).resolve().parents[1] / "tests/web/fixtures/segments.json"
    fixture = build_fixture()
    content = (json.dumps(fixture, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8")
    if len(fixture["points"]) < 3000 or len(content) >= 300_000:
        raise RuntimeError("Fixture must contain >= 3000 points and occupy < 300 KB")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    print(f"{destination}: {len(fixture['points'])} points, {len(content)} bytes")


if __name__ == "__main__":
    main()
