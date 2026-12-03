"""Round the World mit einer festen Aufnahme je Spieler und Ziel."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, ModeSpec, RulesView, STATS_VERSION, Visit, counted_darts

if TYPE_CHECKING:
    from ..config import MatchConfig


class RoundTheWorldRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.targets = tuple(range(1, 21)) + ((25,) if config.include_bull else ())
        self.scores = dict.fromkeys(config.players, 0)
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

    def play(self, visit: Visit) -> None:
        visit.start_score = total = self.scores[visit.player]
        target = self.targets[self.turn // len(self.config.players)]
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = dart.segment.multiplier if not dart.removed and dart.segment.base == target else 0
            slot += int(not dart.removed)
            total += effect
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=total, effect=effect,
            )
        self.scores[visit.player] = total

    def close(self, visit: Visit) -> None:
        self.turn += 1

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        round_index = (self.turn - int(visit.closed)) // len(self.config.players)
        target = self.targets[round_index]
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": "Punkte"} for name, score in self.scores.items()},
                "score_label": "Punkte",
                "goal": ("Bull" if target == 25 else str(target)) if show_hint else None,
                "goal_label": "Ziel",
                "progress": f"Runde {round_index + 1} von {len(self.targets)}",
                "visit_points": self.scores[visit.player] - visit.start_score,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Punkte", "points"], ["Darts", "darts"]],
            },
        )


def match_statistics(state, **_options) -> dict:
    config = state.config
    players = {name: {"points": score, "darts": 0} for name, score in state.scoreboard.scores.items()}
    for visit in state.visits:
        players[visit.player]["darts"] += len(counted_darts(visit))
    return {"stats_version": STATS_VERSION, "match_id": config.match_id,
            "players": list(config.players), "match": players, "legs": []}


def statistics_rows(stats: dict):
    yield ("player", "points", "darts")
    for name, row in stats["match"].items():
        yield (name, row["points"], row["darts"])


SPEC = ModeSpec(
    rules_version="round-the-world-v1", name="Round the World", status="freigegeben",
    fields=(ConfigField("include_bull", "Bull am Ende", 1, ((0, "Ohne Bull"), (1, "Mit Bull"))),),
    teams=False, bots=False, rules=RoundTheWorldRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="round-the-world", summary=("include_bull",),
    help_sections=(
        ("Ablauf", "Alle spielen eine Aufnahme je Ziel von 1 bis 20. Mit Bull folgt eine zusätzliche Runde."),
        ("Wertung", "Nur Treffer auf dem Rundenziel zählen. Single bringt 1, Double 2 und Triple 3 Punkte. "
                    "Am Bull zählen die beiden Felder 1 und 2 Punkte."),
        ("Spielende", "Nach der letzten Runde gewinnt die höchste Punktzahl. Gleiche Höchstpunkte ergeben ein Unentschieden."),
    ),
    help_example=("S1, D1, T1 ergeben in Runde 1 sechs Punkte. Das Ziel bleibt für alle drei Darts die 1.",),
    finish_example=FinishExample((("T1",),) + ((),) * 40 + (("D25",),)),
)
