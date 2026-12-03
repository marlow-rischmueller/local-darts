"""Halve-It und Bermuda-Dreieck mit fester Zielfolge."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from enum import Enum
from functools import partial
from typing import Self, TYPE_CHECKING

from .base import FinishExample, MAX_PLAYERS, ModeSpec, RulesView, Visit
from .segment_training import match_statistics, statistics_rows

if TYPE_CHECKING:
    from ..config import MatchConfig
    from ..dart import Segment


class SpecialTarget(Enum):
    DOUBLE = (None, 2, "Double")
    TRIPLE = (None, 3, "Triple")
    BULL = (25, None, "Bull")
    OUTER_BULL = (25, 1, "25")
    INNER_BULL = (25, 2, "50")

    @property
    def label(self) -> str:
        return self.value[2]

    def matches(self, segment: Segment) -> bool:
        base, ring, _ = self.value
        return (base is None or segment.base == base) and (ring is None or segment.multiplier == ring)


HALVE_IT_TARGETS = (20, 16, SpecialTarget.DOUBLE, 17, SpecialTarget.TRIPLE, 18, SpecialTarget.BULL, 19)
BERMUDA_TARGETS = (12, 13, 14, SpecialTarget.DOUBLE, 15, 16, 17, SpecialTarget.TRIPLE, 18, 19, 20,
                   SpecialTarget.OUTER_BULL, SpecialTarget.INNER_BULL)
START_SCORE = 40


class HalveItRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig, *, targets: tuple[int | SpecialTarget, ...]) -> None:
        self.config = config
        self.targets = targets
        self.scores = dict.fromkeys(config.players, START_SCORE)
        self.turn = 0

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.turn == len(self.targets) * len(self.config.players)

    @property
    def winner(self) -> str | None:
        if not self.finished:
            return None
        highest = max(self.scores.values())
        leaders = [name for name, points in self.scores.items() if points == highest]
        return leaders[0] if len(leaders) == 1 else None

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    @property
    def round_index(self) -> int:
        return (self.turn - int(self.finished)) // len(self.config.players)

    def play(self, visit: Visit) -> None:
        visit.start_score = total = self.scores[visit.player]
        target = self.targets[self.round_index]
        slot = 0
        for index, dart in enumerate(visit.darts):
            segment = dart.segment
            hit = target.matches(segment) if isinstance(target, SpecialTarget) else segment.base == target
            effect = segment.points if hit and not dart.removed else 0
            slot += int(not dart.removed)
            total += effect
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=total, effect=effect,
            )
        self.scores[visit.player] = total

    def close(self, visit: Visit) -> None:
        if self.scores[visit.player] == visit.start_score:
            self.scores[visit.player] //= 2
        self.turn += 1

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        target = self.targets[self.round_index]
        label = target.label if isinstance(target, SpecialTarget) else str(target)
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": "Punkte"} for name, score in self.scores.items()},
                "score_label": "Punkte",
                "goal": label if show_hint else None,
                "goal_label": "Ziel",
                "progress": f"Runde {self.round_index + 1} von {len(self.targets)}",
                "visit_points": self.scores[visit.player] - visit.start_score,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Punkte", "points"], ["Treffer", "hits"],
                                  ["Darts", "darts"], ["Trefferquote (%)", "hit_rate"]],
            },
        )


HALVE_IT = ModeSpec(
    rules_version="halve-it-v1", name="Halve-It", status="freigegeben", fields=(),
    teams=False, bots=False, max_players=MAX_PLAYERS, rules=partial(HalveItRules, targets=HALVE_IT_TARGETS),
    statistics=match_statistics, statistics_rows=statistics_rows, form_id="halve-it", summary=(),
    help_sections=(
        ("Ablauf", "Alle starten mit 40 Punkten. Die Ziele sind 20, 16, Double, 17, Triple, 18, Bull und 19. "
                   "Jeder hat eine Aufnahme pro Ziel."),
        ("Wertung", "Treffer zählen mit ihrem Feldwert. Bei Double zählt auch das innere Bull, bei Bull "
                    "zählen beide Bull-Felder. Ohne Treffer halbiert sich der Stand bei Bestätigung, abgerundet."),
        ("Spielende", "Die höchste Summe nach dem letzten Ziel gewinnt. Bei gleicher Höchstsumme "
                      "endet das Spiel unentschieden."),
    ),
    help_example=("Wer mit 129 Punkten das Triple-Ziel verfehlt, hat nach Bestätigung 64 Punkte.",),
    finish_example=FinishExample(((),) * 14 + (("S19",), ("MISS",)), correction="S19"),
)

BERMUDA = replace(
    HALVE_IT,
    rules_version="bermuda-v1", name="Bermuda-Dreieck", form_id="bermuda",
    rules=partial(HalveItRules, targets=BERMUDA_TARGETS),
    help_sections=(
        ("Ablauf", "Alle starten mit 40 Punkten. Die Ziele sind 12, 13, 14, Double, 15, 16, 17, Triple, "
                   "18, 19, 20, äußeres Bull (25) und inneres Bull (50). Jeder hat eine Aufnahme pro Ziel."),
        ("Wertung", "Treffer zählen mit ihrem Feldwert. Bei Double zählt auch das innere Bull. "
                    "In den letzten zwei Runden zählt jeweils nur das angegebene Bull-Feld. "
                    "Ohne Treffer halbiert sich der Stand bei Bestätigung, abgerundet."),
        HALVE_IT.help_sections[2],
    ),
    help_example=("Am 25er-Ziel zählen D25, S25 und MISS zusammen 25 Punkte.",),
    finish_example=FinishExample(((),) * 24 + (("D25",), ("MISS",)), correction="D25"),
)
