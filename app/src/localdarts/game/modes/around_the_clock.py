"""Around the Clock mit einzelnem Fortschritt und sofortigem Zielabschluss."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from enum import Enum
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, ModeSpec, RulesView, STATS_VERSION, Visit, counted_darts

if TYPE_CHECKING:
    from ..config import MatchConfig


class Ring(Enum):
    ANY = 0
    DOUBLE = 2
    TRIPLE = 3


class AroundTheClockRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.targets = tuple(range(1, 21)) + ((25,) if config.include_bull else ())
        self.scores = dict.fromkeys(config.players, 0)
        self.turn = 0
        self.winner: str | None = None

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.winner is not None

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn)

    def play(self, visit: Visit) -> None:
        visit.start_score = progress = self.scores[visit.player]
        visit.goal_reached = False
        slot = 0
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            voided = not dart.removed and progress == len(self.targets)
            effect = 0
            if not (dart.removed or voided):
                target = self.targets[progress]
                ring = self.config.ring
                if dart.segment.base == target and (
                    target == 25 or ring is Ring.ANY or dart.segment.multiplier == ring.value
                ):
                    effect = 1
                    progress += 1
                    visit.goal_reached = progress == len(self.targets)
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, effect=effect, score_after=progress, voided=voided,
            )
        self.scores[visit.player] = progress

    def close(self, visit: Visit) -> None:
        if visit.won:
            self.winner = visit.player
        else:
            self.turn += 1

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        progress = self.scores[visit.player]
        count = len(self.targets)
        ring = self.config.ring
        goal = None
        if show_hint and progress < count:
            target = self.targets[progress]
            prefix = {Ring.ANY: "", Ring.DOUBLE: "D", Ring.TRIPLE: "T"}[ring]
            goal = "Bull" if target == 25 else f"{prefix}{target}"
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": value, "detail": f"von {count} Zielen"}
                          for name, value in self.scores.items()},
                "score_label": "Erreichte Ziele",
                "goal": goal,
                "goal_label": "Ziel",
                "visit_points": progress - visit.start_score,
                "dart_unit": "Ziel(e)",
                "provisional": {"kind": "ZIEL_ERREICHT", "text": "Letztes Ziel getroffen"}
                if show_hint and visit.goal_reached else None,
                "can_correct_finished": self.reopen_on_correction,
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Erreichte Ziele", "targets"], ["Darts", "darts"]],
            },
        )


def match_statistics(state, **_options) -> dict:
    config = state.config
    players = {name: {"targets": score, "darts": 0} for name, score in state.scoreboard.scores.items()}
    for visit in state.visits:
        players[visit.player]["darts"] += len(counted_darts(visit))
    return {"stats_version": STATS_VERSION, "match_id": config.match_id,
            "players": list(config.players), "match": players, "legs": []}


def statistics_rows(stats: dict):
    yield ("player", "targets", "darts")
    for name, row in stats["match"].items():
        yield (name, row["targets"], row["darts"])


SPEC = ModeSpec(
    rules_version="around-the-clock-v1", name="Around the Clock", status="freigegeben",
    fields=(
        ConfigField("include_bull", "Bull am Ende", 1, ((0, "Ohne Bull"), (1, "Mit Bull"))),
        ConfigField("ring", "Gültige Ringe", Ring.ANY,
                    ((Ring.ANY, "Alle Ringe"), (Ring.DOUBLE, "Nur Doubles"), (Ring.TRIPLE, "Nur Triples"))),
    ),
    teams=False, bots=False, rules=AroundTheClockRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="around-the-clock", summary=("include_bull", "ring"),
    help_sections=(
        ("Ziel", "Wer zuerst alle Ziele trifft, gewinnt mit Bestätigung der Aufnahme."),
        ("Ablauf", "Ziele 1 bis 20 der Reihe nach, je nach Einstellung gefolgt von Bull. "
                   "Nach jedem Treffer gilt sofort das nächste Ziel."),
        ("Ringe", "Die Ringwahl gilt für die Zahlen 1 bis 20. Beide Bull-Felder zählen am Ende."),
    ),
    help_example=("S1, MISS, D2 ergibt mit allen Ringen zwei erreichte Ziele. Das nächste Ziel ist 3.",),
    finish_example=FinishExample(tuple(
        visit for first in range(1, 19, 3)
        for visit in (tuple(f"S{number}" for number in range(first, first + 3)), ())
    ) + (("S19", "S20", "D25"),)),
)
