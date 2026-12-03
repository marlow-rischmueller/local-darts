"""Ausbullen mit je einem Dart und Nachwürfen innerhalb der Ranggruppen."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass
from math import hypot, isfinite
from typing import Self

from .base import MAX_PLAYERS, ModeSpec, RulesView, STATS_VERSION, counted_darts

VERSION = "bull-off-v1"
_RINGS = {"D25": 0, "S25": 1, "MISS": 3}


def distance_mm(position) -> float | None:
    if position is None:
        return None
    distance = hypot(*position)
    return distance if isfinite(distance) else None


def dart_distance(dart) -> float | None:
    return distance_mm(dart.corrected_position if dart.corrected else dart.position)


@dataclass(frozen=True)
class Throw:
    name: str
    segment: str
    distance_mm: float

    @property
    def rank(self) -> tuple[int, float]:
        ring = _RINGS.get(self.segment, 2)
        return ring, self.distance_mm if ring == 2 else 0.0


def _rank(throws: tuple[Throw, ...]) -> tuple[tuple[Throw, ...], ...]:
    groups: list[list[Throw]] = []
    previous = None
    for throw in sorted(throws, key=lambda item: item.rank):
        ring, distance = throw.rank
        if previous is None or previous[0] != ring or distance - previous[1] >= 3.0:
            groups.append([])
        groups[-1].append(throw)
        previous = ring, distance
    return tuple(tuple(group) for group in groups)


class BullOffRules:
    reopen_on_correction = False

    def __init__(self, config) -> None:
        if len(config.team_names) < 2:
            raise ValueError("Ausbullen benötigt mindestens zwei Teilnehmer")
        self.representatives = (dict(zip(config.players, config.players, strict=True)) if config.teams is None
                                else {team["name"]: team["players"][0] for team in config.teams})
        self.throwers = config.team_names
        self.groups: tuple[tuple[Throw, ...], ...] = ()
        self.throws: tuple[Throw, ...] = ()
        self.group_index = 0

    def copy(self) -> Self:
        return copy(self)

    @property
    def finished(self) -> bool:
        return not self.throwers

    @property
    def winner(self) -> str | None:
        return self.groups[0][0].name if self.finished else None

    @property
    def current_player(self) -> str:
        return self.representatives[self.throwers[len(self.throws)]]

    def play(self, visit) -> None:
        pass

    def close(self, visit) -> None:
        dart, = counted_darts(visit)
        distance = dart_distance(dart)
        if distance is None:
            raise ValueError("Bestätigter Ausbullen-Dart ohne Position")
        self.throws += (Throw(self.throwers[len(self.throws)], dart.segment.code, distance),)
        if len(self.throws) < len(self.throwers):
            return
        index = self.group_index
        self.groups = self.groups[:index] + _rank(self.throws) + self.groups[index + 1:]
        self.throws = ()
        self.throwers = ()
        for index, group in enumerate(self.groups):
            if len(group) > 1:
                self.group_index = index
                self.throwers = tuple(throw.name for throw in group)
                break

    def view(self, visit, *, show_hint: bool) -> RulesView:
        darts = counted_darts(visit)
        distance = dart_distance(darts[0]) if darts else None
        ranking = self.groups or _rank(self.throws)
        return RulesView(
            scores=dict.fromkeys(self.representatives, 0),
            presentation={
                "can_correct_finished": True,
                "show_visit_sum": False,
                "slots_per_visit": 1,
                "bull_off": {
                    "distance_mm": distance,
                    "position_missing": bool(darts) and distance is None,
                    "throwers": self.throwers,
                    "rethrow": bool(self.groups) and not self.finished,
                    "ranking": [[{"name": throw.name, "segment": throw.segment, "distance_mm": throw.distance_mm}
                                 for throw in group] for group in ranking],
                    "order": tuple(group[0].name for group in self.groups) if self.finished else (),
                },
            },
        )


def _statistics(state, **_options) -> dict:
    return {"stats_version": STATS_VERSION, "match_id": state.config.match_id,
            "players": [], "match": {}, "legs": []}


SPEC = ModeSpec(
    rules_version=VERSION, name="Ausbullen", status="vorschau", fields=(),
    teams=True, bots=False, rules=BullOffRules, statistics=_statistics,
    form_id="bull-off", summary=(), selectable=False, slots_per_visit=1, max_players=MAX_PLAYERS,
)
