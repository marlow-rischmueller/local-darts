"""Weltraum-Abwehr mit einem gemeinsamen Verteidigungsfeld."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from typing import Self, TYPE_CHECKING

from ._arcade import ring_point, ring_stage, round_seed, seeded_order
from .base import FinishExample, ModeSpec, RulesView, STATS_VERSION, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig


_ROUNDS = 15
_MAX_ATTACKERS = 6
_RINGS = ("Double", "Äußeres Single", "Triple", "Inneres Single")


class SpaceDefenseRules:
    reopen_on_correction = True
    winner = None

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.turn = 0
        self.round_number = 1
        self.lives = 3
        self.points = 0
        self.attackers: dict[int, int] = {}
        self.confirmed = False
        self._spawn()

    def _spawn(self) -> None:
        available = [segment for segment in range(1, 21) if segment not in self.attackers]
        order = seeded_order(round_seed(self.config, self.round_number), available)
        count = min(self.round_number + 1, _MAX_ATTACKERS - len(self.attackers))
        self.attackers.update(dict.fromkeys(order[:count], 1))

    def copy(self) -> Self:
        rules = copy(self)
        rules.attackers = self.attackers.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.confirmed and (self.lives == 0 or self.turn == _ROUNDS * len(self.config.players))

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    @property
    def scores(self) -> dict[str, int]:
        return dict.fromkeys(self.config.players, self.points)

    def play(self, visit: Visit) -> None:
        self.confirmed = False
        visit.start_score = self.points
        # Bei einem rückwirkenden Ende bleibt die alte Schlussaufnahme zur Bestätigung erhalten.
        visit.stopped = self.lives == 0
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = None
            if not dart.removed:
                slot += 1
                if not visit.stopped:
                    segment = dart.segment.base
                    stage = ring_stage(dart)
                    target = self.attackers.get(segment)
                    if target is not None and (stage == target or stage == 3):
                        del self.attackers[segment]
                        points = 10 * target
                        self.points += points
                        effect = f"Angreifer zerstört · {points} Punkte"
                    else:
                        effect = "Daneben"
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=self.points, effect=effect,
                voided=visit.stopped and not dart.removed,
            )

    def close(self, visit: Visit) -> None:
        self.turn += 1
        self.confirmed = True
        if self.finished or self.turn % len(self.config.players):
            return
        self.round_number += 1
        breached = sum(stage == 4 for stage in self.attackers.values())
        self.lives = max(0, self.lives - breached)
        self.attackers = {segment: stage + 1 for segment, stage in self.attackers.items() if stage < 4}
        if self.lives:
            self._spawn()

    def result(self) -> dict:
        outcome = None
        if self.finished:
            outcome = "Basis verteidigt" if self.lives else "Basis verloren"
        return {"points": self.points, "lives": self.lives, "round": self.round_number, "outcome": outcome}

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        attackers = []
        if show_hint and self.lives:
            for segment, stage in self.attackers.items():
                x, y = ring_point(segment, stage)
                attackers.append({"segment": segment, "stage": stage, "ring": _RINGS[stage - 1], "x": x, "y": y})
        lives = f"{self.lives} Leben"
        result = self.result()
        return RulesView(scores=self.scores, presentation={
            "cards": {name: {"value": self.points, "detail": f"Gemeinsame Punkte · {lives}"} for name in self.config.players},
            "score_label": "Gemeinsame Punkte",
            "progress": f"Runde {self.round_number} von {_ROUNDS}",
            "visit_points": self.points - visit.start_score,
            "split_single_rings": True,
            "can_correct_finished": self.reopen_on_correction,
            "restart_label": "Neues Spiel",
            "arcade": {"type": "space-defense", "attackers": attackers},
            "cooperative": result,
            "draw_label": result["outcome"],
        })


def _statistics(state, **_options) -> dict:
    return {
        "stats_version": STATS_VERSION, "match_id": state.config.match_id, "players": list(state.config.players),
        "match": {}, "legs": [], "cooperative": state.scoreboard.result(),
    }


def _statistics_rows(stats: dict):
    yield ("points", "lives", "round", "outcome")
    result = stats["cooperative"]
    yield (result["points"], result["lives"], result["round"], result["outcome"])


SPEC = ModeSpec(
    rules_version="space-defense-v1", name="Weltraum-Abwehr", status="freigegeben",
    fields=(), teams=False, bots=False, rules=SpaceDefenseRules, correction_ring=lambda _config, dart: ring_stage(dart),
    statistics=_statistics, statistics_rows=_statistics_rows, form_id="space-defense", summary=(),
    help_sections=(
        ("Verteidigung", "Alle teilen sich Punkte und drei Leben. Pro Person und Runde gibt es bis zu drei Darts. "
                         "Triff das Feld eines Angreifers oder das Triple seines Segments."),
        ("Angreifer", "Zum Rundenwechsel rücken Angreifer nach innen und neue starten im Double. "
                      "Die Stufe am Angreifer zeigt, wie weit er vorgerückt ist. Jede Stufe ist 10 Punkte wert."),
        ("Spielende", "Jeder Angreifer im Bull kostet ein Leben. Bei null Leben fällt die Basis. "
                     "Mit mindestens einem Leben nach Runde 15 ist sie verteidigt."),
    ),
    help_example=("Ein Angreifer im inneren Single ist 40 Punkte wert, auch wenn ihn das Triple zerstört.",),
    finish_example=FinishExample(((),) * 9 + (("MISS",),), winner=None, correction="T15"),
)
