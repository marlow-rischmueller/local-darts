"""Streuung vermessen – das Ziel hängt ausschließlich von der Aufnahme ab."""

from __future__ import annotations

import re
from copy import copy
from dataclasses import dataclass, replace
from typing import Self, TYPE_CHECKING

from ._arcade import BOARD_RADIUS, _FIELD_RADII, _sector_point
from .base import ConfigField, FinishExample, ModeSpec, RulesView, SLOTS_PER_VISIT, STATS_VERSION, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig


@dataclass(frozen=True)
class Target:
    label: str
    x: float
    y: float
    field: bool


_MULTIPLIERS = {"S": 1, "D": 2, "T": 3}
_POINT = re.compile(r"P\(\s*([+-]?[0-9]+)\s*;\s*([+-]?[0-9]+)\s*\)")


def _parse_target(part: str) -> Target:
    label = part.strip().upper()
    if label == "BULL":
        return Target("Bull", 0.0, 0.0, True)
    if re.fullmatch(r"[SDT](?:[1-9]|1[0-9]|20)", label):
        radius = _FIELD_RADII[_MULTIPLIERS[label[0]]]
        x, y = _sector_point(int(label[1:]), radius)
        return Target(label, x, y, True)
    point = _POINT.fullmatch(label)
    if point:
        x, y = map(int, point.groups())
        if x * x + y * y <= BOARD_RADIUS ** 2:
            return Target(f"P({x};{y})", float(x), float(y), False)
    raise ValueError("Ziel muss S1–S20, D1–D20, T1–T20, Bull oder P(x;y) innerhalb von 170 mm sein")


def parse_targets(text: str) -> tuple[Target, ...]:
    if not isinstance(text, str) or len(text) > 1024:
        raise ValueError("Ungültige Zielliste")
    parts = text.split(",", maxsplit=10)
    if len(parts) > 10:
        raise ValueError("Höchstens zehn Ziele erlaubt")
    targets = tuple(_parse_target(part) for part in parts)
    if len(set(targets)) != len(targets):
        raise ValueError("Jedes Ziel darf nur einmal vorkommen")
    return targets


class TargetListField(ConfigField):
    def value(self, value, *, for_profile: bool = False) -> str:
        return ", ".join(target.label for target in parse_targets(value))


class DartsPerTargetField(ConfigField):
    def value(self, value, *, for_profile: bool = False) -> int:
        darts = super().value(value, for_profile=for_profile)
        if darts % SLOTS_PER_VISIT:
            raise ValueError("Darts je Ziel müssen durch drei teilbar sein")
        return darts


def _visits_per_target(config: MatchConfig) -> int:
    return config.darts_per_target // SLOTS_PER_VISIT * len(config.players)


def _progress(config: MatchConfig, visit_index: int, target_count: int) -> tuple[int, int]:
    round_index = visit_index // len(config.players)
    if config.alternate_targets:
        cycle, target = divmod(round_index, target_count)
        return target, cycle
    return divmod(round_index, config.darts_per_target // SLOTS_PER_VISIT)


def target_of(config: MatchConfig, visit_index: int) -> Target:
    """Nullbasierter Index über alle Spieler, einschließlich leerer Aufnahmen."""
    targets = parse_targets(config.targets)
    if type(visit_index) is not int or not 0 <= visit_index < len(targets) * _visits_per_target(config):
        raise ValueError("Aufnahme außerhalb der Vermessung")
    index, _ = _progress(config, visit_index, len(targets))
    return targets[index]


class StreuungRules:
    reopen_on_correction = True
    winner = None

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.targets = parse_targets(config.targets)
        self.visits_per_target = _visits_per_target(config)
        self.planned = len(self.targets) * config.darts_per_target
        self.scores = dict.fromkeys(config.players, 0)
        self.turn = 0

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.turn == len(self.targets) * self.visits_per_target

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    def play(self, visit: Visit) -> None:
        visit.start_score = self.scores[visit.player]
        slot = 0
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=visit.start_score + slot,
                effect=int(not dart.removed),
            )
        self.scores[visit.player] = visit.start_score + slot

    def close(self, visit: Visit) -> None:
        self.turn += 1

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        index, cycle = _progress(self.config, self.turn - int(self.finished), len(self.targets))
        target = self.targets[index]
        number = cycle + 1
        rounds = self.config.darts_per_target // SLOTS_PER_VISIT
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": f"von {self.planned} Darts"}
                          for name, score in self.scores.items()},
                "score_label": "Darts",
                "goal": target.label,
                "goal_label": "Ziel",
                "progress": f"Ziel {index + 1} von {len(self.targets)} · Aufnahme {number} von {rounds}",
                "visit_points": self.scores[visit.player] - visit.start_score,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Vermessung abgeschlossen",
                "restart_label": "Neue Vermessung",
                "stats_columns": [["Spieler", "name"], ["Geworfene Darts", "darts"], ["Geplante Darts", "planned"]],
                "arcade": {"type": "aim", "x": target.x, "y": target.y, "label": target.label, "field": target.field},
            },
        )


def match_statistics(state, **_options) -> dict:
    rules = state.scoreboard
    players = {name: {"darts": score, "planned": rules.planned} for name, score in rules.scores.items()}
    return {"stats_version": STATS_VERSION, "match_id": state.config.match_id,
            "players": list(state.config.players), "match": players, "legs": []}


def statistics_rows(stats: dict):
    yield ("player", "darts", "planned")
    for name, row in stats["match"].items():
        yield (name, row["darts"], row["planned"])


SPEC = ModeSpec(
    rules_version="streuung-vermessen-v1", name="Streuung vermessen", status="vorschau",
    fields=(
        TargetListField("targets", "Ziele (1–10 Felder oder Punkte, mit Kommas getrennt)", "T20, D16, Bull"),
        DartsPerTargetField("darts_per_target", "Darts je Ziel (in Dreierschritten)", 30, minimum=3, maximum=150),
        ConfigField("alternate_targets", "Ziele abwechseln", 1, choices=((1, "An"), (0, "Aus"))),
    ),
    teams=False, bots=False, rules=StreuungRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="streuung-vermessen", summary=("targets", "darts_per_target"),
    help_sections=(
        ("Ablauf", "Jeder Spieler wirft pro Ziel {darts_per_target} Darts. Nach jeder Aufnahme wechselt der Spieler. "
                   "Mit „Ziele abwechseln“ geht es nach einer Aufnahme pro Spieler zum nächsten Ziel. "
                   "Nach dem letzten Ziel beginnt die Liste von vorn. Ohne Wechsel spielt ihr jedes Ziel am Stück."),
        ("Ziele", "Wähle S1 bis S20, D1 bis D20, T1 bis T20, Bull oder P(x;y) in ganzen Millimetern ab der Mitte. "
                  "Positive Werte zeigen nach rechts und oben."),
        ("Abschluss", "Fehlende Darts werden nicht nachgeholt. Die Vermessung endet ohne Sieger."),
    ),
    help_example=("Bei 6 Darts je Ziel und aktivem Wechsel spielt ihr T20, Bull, T20, Bull – je eine Runde.",),
    finish_example=FinishExample(((),) * 59 + (("T20",),), winner=None),
)
