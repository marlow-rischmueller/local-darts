"""Segmenttraining mit gewichtetem Ergebnis und Trefferquote."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, ModeSpec, RulesView, STATS_VERSION, Visit, counted_darts

if TYPE_CHECKING:
    from ..config import MatchConfig


_TARGETS = {**{number: str(number) for number in range(1, 21)}, 25: "Bull"}


class SegmentTrainingRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.scores = dict.fromkeys(config.players, 0)
        self.turn = 0
        self.winner: str | None = None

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

    def play(self, visit: Visit) -> None:
        visit.start_score = total = self.scores[visit.player]
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = dart.segment.multiplier if not dart.removed and dart.segment.base == self.config.target else 0
            slot += int(not dart.removed)
            total += effect
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=total, effect=effect,
            )
        self.scores[visit.player] = total

    def close(self, visit: Visit) -> None:
        self.turn += 1
        if self.finished:
            highest = max(self.scores.values())
            leaders = [name for name, points in self.scores.items() if points == highest]
            self.winner = leaders[0] if len(leaders) == 1 else None

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        round_number = min(self.turn // len(self.config.players) + 1, self.config.rounds)
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": "Punkte"} for name, score in self.scores.items()},
                "score_label": "Punkte",
                "goal": _TARGETS[self.config.target] if show_hint else None,
                "goal_label": "Ziel",
                "progress": f"Runde {round_number} von {self.config.rounds}",
                "visit_points": self.scores[visit.player] - visit.start_score,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Punkte", "points"], ["Treffer", "hits"],
                                  ["Darts", "darts"], ["Trefferquote (%)", "hit_rate"]],
            },
        )


def match_statistics(state, **_options) -> dict:
    config = state.config
    players = {name: {"points": score, "hits": 0, "darts": 0} for name, score in state.scoreboard.scores.items()}
    for visit in state.visits:
        row = players[visit.player]
        darts = counted_darts(visit)
        row["darts"] += len(darts)
        row["hits"] += sum(bool(dart.effect) for dart in darts)
    for row in players.values():
        row["hit_rate"] = round(100 * row["hits"] / row["darts"], 2) if row["darts"] else None
    return {"stats_version": STATS_VERSION, "match_id": config.match_id,
            "players": list(config.players), "match": players, "legs": []}


def statistics_rows(stats: dict):
    yield ("player", "points", "hits", "darts", "hit_rate")
    for name, row in stats["match"].items():
        yield (name, row["points"], row["hits"], row["darts"], row["hit_rate"])


SPEC = ModeSpec(
    rules_version="segment-training-v1", name="Segmenttraining", status="freigegeben",
    fields=(
        ConfigField("target", "Zielsegment", 20, tuple(_TARGETS.items())),
        ConfigField("rounds", "Runden", 10, minimum=1, maximum=33),
    ),
    teams=False, bots=False, rules=SegmentTrainingRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="segment-training", summary=("target", "rounds"),
    help_sections=(
        ("Ziel", "Alle werfen auf dasselbe Segment. Nach {rounds} Runden gewinnt die höchste Punktzahl."),
        ("Wertung", "Single zählt 1, Double 2, Triple 3 Punkte. Am Bull zählen die beiden Felder 1 und 2 Punkte."),
        ("Trefferquote", "Die Quote bezieht sich auf alle gewerteten Darts. Ein MISS zählt als Versuch."),
    ),
    help_example=("Auf Ziel 7 ergeben S7, D7 und T7 zusammen 6 Punkte und 100 % Trefferquote.",),
    finish_example=FinishExample((("T20",),) + ((),) * 18 + (("S20",),), correction="T20"),
)
