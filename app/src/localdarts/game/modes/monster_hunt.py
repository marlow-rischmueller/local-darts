"""Monster Hunt mit positionsabhängigen Treffern und einer Gegnerfolge je Runde."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum, auto
from hashlib import sha256
from math import cos, hypot, radians, sin

from ._arcade import (
    BOARD_RADIUS, ArcadeRules, ArcadeThrow, Point, match_statistics, rounds_field, statistics_rows,
)
from .base import ConfigField, FinishExample, ModeSpec


class Difficulty(Enum):
    LEICHT = auto()
    MITTEL = auto()
    SCHWER = auto()


@dataclass(frozen=True)
class Species:
    name: str
    radius: float
    value: int
    lives: int


_SPECIES = {
    "blob": Species("Blob", 26, 50, 2),
    "imp": Species("Kobold", 22, 75, 2),
    "bat": Species("Fledermaus", 19, 120, 1),
    "king": Species("König", 21, 150, 3),
}
_LEVELS = {
    Difficulty.LEICHT: (1.3, 0.45, ("blob", "blob", "imp", "bat")),
    Difficulty.MITTEL: (1.0, 0.35, ("blob", "imp", "imp", "bat", "king")),
    Difficulty.SCHWER: (0.8, 0.30, ("imp", "bat", "bat", "king")),
}
_STEP = radians(28)
_STEP_COS, _STEP_SIN = cos(_STEP), sin(_STEP)


@dataclass(frozen=True)
class Monster:
    index: int
    kind: str
    x: float
    y: float
    radius: float
    value: int
    hp: int

    def move(self) -> Monster:
        if self.kind != "bat":
            return self
        return replace(self, x=self.x * _STEP_COS + self.y * _STEP_SIN,
                       y=self.y * _STEP_COS - self.x * _STEP_SIN)


class _Draws:
    """Deterministische Zufallswerte aus SHA-256 (PURE-02: kein ``random``)."""

    def __init__(self, key: str) -> None:
        self._key, self._count = key, 0

    def random(self) -> float:
        digest = sha256(f"{self._key}:{self._count}".encode("utf-8")).digest()
        self._count += 1
        return int.from_bytes(digest[:8], "big") / 2**64

    def uniform(self, low: float, high: float) -> float:
        return low + (high - low) * self.random()


type Lineup = tuple[Monster, ...]


class MonsterHuntRules(ArcadeRules[Lineup]):
    def start_board(self, round_number: int) -> Lineup:
        key = f"{self.config.rules_version}:{round_number}:{self.config.match_id}"
        rng = _Draws(key)
        size, _, kinds = _LEVELS[self.config.difficulty]
        angle = rng.uniform(0, 360)
        monsters = []
        for index in range(1, 4):
            kind = kinds[int(rng.random() * len(kinds))]
            species = _SPECIES[kind]
            radius = size * species.radius
            distance = rng.uniform(52, BOARD_RADIUS - radius - 4)
            direction = radians(angle)
            monsters.append(Monster(index, kind, distance * cos(direction), distance * sin(direction),
                                    radius, species.value, species.lives))
            angle = (angle + rng.uniform(110, 250)) % 360
        return tuple(monsters)

    def score_throw(self, board: Lineup, point: Point | None, multiplier: int) -> ArcadeThrow[Lineup]:
        target, *waiting = board
        remaining = tuple(waiting)
        distance = hypot(point[0] - target.x, point[1] - target.y) if point is not None else float("inf")
        if distance > target.radius:
            grown = replace(target, radius=target.radius * 1.2, value=max(10, round(target.value * 0.8 / 5) * 5))
            return ArcadeThrow((grown.move(),) + remaining, "Fehlwurf · Monster wächst")
        headshot = distance <= target.radius * _LEVELS[self.config.difficulty][1]
        if not headshot and target.hp > 1:
            wounded = replace(target, hp=target.hp - 1).move()
            return ArcadeThrow((wounded,) + remaining, f"Streiftreffer · noch {wounded.hp} Leben")
        points = (round(target.value * 1.5 / 5) * 5 if headshot else target.value) * multiplier
        effect = "Kopftreffer" if headshot else "Monster besiegt"
        return ArcadeThrow(remaining, f"{effect} · +{points} Punkte", points)

    def board_view(self) -> tuple[dict, str | None]:
        if not self.board:
            return {"type": "monster-hunt", "monster": None}, None
        target = self.board[0]
        name = _SPECIES[target.kind].name
        _, headshot, _ = _LEVELS[self.config.difficulty]
        monster = {
            "index": target.index, "kind": target.kind, "name": name, "x": target.x, "y": target.y,
            "radius": target.radius, "head_radius": target.radius * headshot, "hp": target.hp, "value": target.value,
        }
        goal = f"{name} · {target.hp} Leben · {target.value} Punkte"
        return {"type": "monster-hunt", "monster": monster}, goal


SPEC = ModeSpec(
    rules_version="monster-hunt-v1", name="Monster Hunt", status="freigegeben",
    fields=(rounds_field(8), ConfigField(
        "difficulty", "Schwierigkeit", Difficulty.MITTEL,
        ((Difficulty.LEICHT, "Leicht"), (Difficulty.MITTEL, "Mittel"), (Difficulty.SCHWER, "Schwer")),
    )),
    teams=False, bots=False, rules=MonsterHuntRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="monster-hunt", summary=("rounds", "difficulty"),
    report_fields=lambda config: config.spec.encode(config.options),
    help_sections=(
        ("Ablauf", "{rounds} Runden mit je bis zu drei Darts. In derselben Runde sehen alle Spieler "
                   "dieselben drei Monster nacheinander. Ohne Position zählt die Feldmitte."),
        ("Treffer", "Ein Kopftreffer im inneren Kreis besiegt das Monster mit Bonus. Ein Streiftreffer "
                    "kostet ein Leben. Fehlwürfe machen das Monster größer und weniger wert."),
        ("Spielende", "Die letzte Runde zählt doppelt. Bei gleicher Höchstsumme gewinnt, wer zuerst wirft."),
    ),
    help_example=("Ein Blob mit 50 Punkten bringt als Kopftreffer 75 Punkte.",),
    finish_example=FinishExample(((),) * 15 + (("MISS",),), correction="S20"),
)
