"""Gemeinsamer Aufnahmeablauf und Boardkoordinaten der Arcade-Modi."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass, replace
from math import cos, isfinite, radians, sin
from typing import Self, TYPE_CHECKING

from .base import ConfigField, DartView, RulesView, STATS_VERSION, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig

type Point = tuple[float, float]

BOARD_RADIUS = 170.0
BULL_RADIUS = 6.35
# Millimeter und Sektorfolge wie im UI-Board und in der Vision-Kalibrierung.
_SECTORS = (20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5)
_FIELD_RADII = {1: (107.4 + 162) / 2, 2: (162 + BOARD_RADIUS) / 2, 3: (99.4 + 107.4) / 2}


def dart_point(dart: DartView) -> Point | None:
    position = dart.corrected_position if dart.corrected else dart.position
    if position is not None and len(position) >= 2 and all(isfinite(v) for v in position[:2]):
        return position[0], position[1]
    segment = dart.segment
    if segment.base == 0:
        return None
    if segment.base == 25:
        return (0.0, 0.0 if segment.multiplier == 2 else (BULL_RADIUS + 15.9) / 2)
    angle = radians(18 * _SECTORS.index(segment.base))
    radius = _FIELD_RADII[segment.multiplier]
    return radius * sin(angle), radius * cos(angle)


def rounds_field(default: int) -> ConfigField:
    return ConfigField("rounds", "Runden", default, tuple((count, str(count)) for count in (5, 8, 10)))


@dataclass(frozen=True)
class ArcadeThrow[Board]:
    board: Board
    effect: str
    points: int = 0
    stop_effect: str | None = None


class ArcadeRules[Board]:
    reopen_on_correction = True
    board: Board

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.scores = dict.fromkeys(config.players, 0)
        self.turn = 0

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.turn == self.config.rounds * len(self.config.players)

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    @property
    def winner(self) -> str | None:
        # max löst einen Gleichstand in Wurfreihenfolge auf.
        return max(self.config.players, key=self.scores.__getitem__) if self.finished else None

    def start_board(self, round_number: int) -> Board:
        raise NotImplementedError

    def score_throw(self, board: Board, point: Point | None, multiplier: int) -> ArcadeThrow[Board]:
        raise NotImplementedError

    def board_view(self) -> tuple[dict, str | None]:
        raise NotImplementedError

    def play(self, visit: Visit) -> None:
        round_number = self.turn // len(self.config.players) + 1
        board = self.start_board(round_number)
        multiplier = 2 if round_number == self.config.rounds else 1
        visit.start_score = total = self.scores[visit.player]
        stop_effect = None
        slot = 0
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            voided = stop_effect is not None and not dart.removed
            effect = None
            if voided:
                effect = stop_effect
            elif not dart.removed:
                result = self.score_throw(board, dart_point(dart), multiplier)
                board, stop_effect, effect = result.board, result.stop_effect, result.effect
                total += result.points
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=total, effect=effect, voided=voided,
            )
        self.board = board
        visit.stopped = stop_effect is not None
        self.scores[visit.player] = total

    def close(self, visit: Visit) -> None:
        self.turn += 1

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        round_number = (self.turn - int(visit.closed)) // len(self.config.players) + 1
        progress = f"Runde {round_number} von {self.config.rounds}"
        if round_number == self.config.rounds:
            progress += " · Doppelte Punkte"
        arcade, goal = self.board_view()
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": "Punkte"} for name, score in self.scores.items()},
                "score_label": "Punkte",
                "progress": progress,
                "goal": goal if show_hint else None,
                "visit_points": self.scores[visit.player] - visit.start_score,
                "can_correct_finished": self.reopen_on_correction,
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Punkte", "points"]],
                "arcade": arcade,
            },
        )


def match_statistics(state, **_options) -> dict:
    config = state.config
    return {
        "stats_version": STATS_VERSION, "match_id": config.match_id, "players": list(config.players),
        "match": {name: {"points": points} for name, points in state.scoreboard.scores.items()},
        "legs": [],
    }


def statistics_rows(stats: dict):
    yield ("player", "points")
    for name in stats["players"]:
        yield (name, stats["match"][name]["points"])
