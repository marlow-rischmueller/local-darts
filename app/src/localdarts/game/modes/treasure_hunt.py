"""Schatzsuche mit verdeckten, für alle gemeinsamen Zielen."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from typing import Self, TYPE_CHECKING

from ._arcade import BOARD_SECTORS, match_statistics, ring_stage, round_seed, seeded_order, statistics_rows
from .base import FinishExample, ModeSpec, RulesView, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig


_ROUNDS = 10
_FIELDS = [(segment, stage) for segment in range(1, 21) for stage in range(1, 5)]


def _hint(segment: int, stage: int, target: tuple[int, int]) -> str:
    distance = len(BOARD_SECTORS)
    if stage:
        distance = abs(BOARD_SECTORS.index(segment) - BOARD_SECTORS.index(target[0]))
        distance = min(distance, len(BOARD_SECTORS) - distance)
    heat = "Heiß" if distance <= 1 else "Warm" if distance <= 3 else "Kalt"
    return heat + (" · richtiger Ring" if stage == target[1] else " · falscher Ring")


class TreasureHuntRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.targets = tuple(seeded_order(round_seed(config, number), _FIELDS) for number in range(1, _ROUNDS + 1))
        self.scores = dict.fromkeys(config.players, 0)
        self.finds = dict.fromkeys(config.players, 0)
        self.reached_at = dict.fromkeys(config.players, (0, 0))
        self.turn = 0
        self.target_index = 0

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        rules.finds = self.finds.copy()
        rules.reached_at = self.reached_at.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.turn == _ROUNDS * len(self.config.players)

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    @property
    def winner(self) -> str | None:
        if self.finished:
            return min(self.config.players, key=lambda name: (-self.scores[name], self.reached_at[name]))
        return None

    def play(self, visit: Visit) -> None:
        targets = self.targets[self.turn // len(self.config.players)]
        visit.start_score = score = self.scores[visit.player]
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = None
            if not dart.removed:
                slot += 1
                target = targets[self.target_index]
                segment, stage = dart.segment.base, ring_stage(dart)
                if (segment, stage) == target:
                    points = 10 * (4 - slot)
                    score += points
                    self.finds[visit.player] += 1
                    self.reached_at[visit.player] = self.turn, slot
                    self.target_index += 1
                    effect = f"Heiß · richtiger Ring · Schatz gehoben · {points} Punkte"
                else:
                    effect = _hint(segment, stage, target)
            visit.darts[index] = replace(dart, slot=0 if dart.removed else slot, score_after=score, effect=effect)
        self.scores[visit.player] = score

    def close(self, visit: Visit) -> None:
        self.turn += 1
        if self.turn % len(self.config.players) == 0:
            self.target_index = 0

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        number = (self.turn - int(visit.closed)) // len(self.config.players) + 1
        cards = {
            name: {"value": self.scores[name], "detail": f"{count} Schätze gehoben" if count != 1 else "1 Schatz gehoben"}
            for name, count in self.finds.items()
        }
        return RulesView(scores=self.scores.copy(), presentation={
            "cards": cards,
            "score_label": "Punkte",
            "progress": f"Runde {number} von {_ROUNDS}",
            "show_dart_feedback": True,
            "split_single_rings": True,
            "visit_points": self.scores[visit.player] - visit.start_score,
            "can_correct_finished": self.reopen_on_correction,
            "restart_label": "Neues Spiel",
            "stats_columns": [["Spieler", "name"], ["Punkte", "points"]],
        })


SPEC = ModeSpec(
    rules_version="treasure-hunt-v1", name="Schatzsuche", status="freigegeben",
    fields=(), teams=False, bots=False, rules=TreasureHuntRules, correction_ring=lambda _config, dart: ring_stage(dart),
    statistics=match_statistics, statistics_rows=statistics_rows, form_id="treasure-hunt", summary=(),
    help_sections=(
        ("Suche", "Alle suchen dasselbe verdeckte Feld. Der Hinweis nennt den Abstand auf dem Board "
                  "und ob der Ring stimmt. Beide Single-Ringe zählen getrennt."),
        ("Treffer", "Segment und Ring müssen stimmen. Dart 1 bringt 30, Dart 2 bringt 20, Dart 3 bringt 10 Punkte. "
                    "Nach einem Fund und zu Beginn jeder Runde wird ein neuer Schatz versteckt."),
        ("Spielende", "Nach 10 Runden gewinnt, wer die höchste Punktzahl zuerst erreicht hat."),
    ),
    help_example=("Neben der 20 liegen 5 und 1. Beide Nachbarn melden heiß, wenn der Schatz auf der 20 liegt.",),
    finish_example=FinishExample(((),) * 19 + (("D17",),), winner="B"),
)
