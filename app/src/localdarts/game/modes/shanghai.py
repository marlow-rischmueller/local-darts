"""Shanghai mit einer Zielzahl pro Runde und bestätigtem Sofortsieg."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, MAX_PLAYERS, ModeSpec, RulesView, Visit
from .segment_training import match_statistics, statistics_rows

if TYPE_CHECKING:
    from ..config import MatchConfig


class ShanghaiRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.scores = dict.fromkeys(config.players, 0)
        self.turn = 0
        self.shanghai_winner: str | None = None

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.shanghai_winner is not None or self.turn == self.config.rounds * len(self.config.players)

    @property
    def winner(self) -> str | None:
        if self.shanghai_winner is not None:
            return self.shanghai_winner
        if not self.finished:
            return None
        highest = max(self.scores.values())
        leaders = [name for name, points in self.scores.items() if points == highest]
        return leaders[0] if len(leaders) == 1 else None

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    @property
    def target(self) -> int:
        return (self.turn - int(self.finished)) // len(self.config.players) + 1

    def play(self, visit: Visit) -> None:
        visit.start_score = total = self.scores[visit.player]
        target = self.target
        rings = set()
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = 0
            if not dart.removed and dart.segment.base == target:
                rings.add(dart.segment.multiplier)
                effect = dart.segment.points
            slot += int(not dart.removed)
            total += effect
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=total, effect=effect,
            )
        self.scores[visit.player] = total
        # Ein nachträglicher Sofortsieg in einer abgeschlossenen Aufnahme würde
        # den Kern dazu veranlassen, spätere leere Aufnahmen zu verwerfen.
        visit.goal_reached = rings == {1, 2, 3} and (not visit.closed or visit.won)

    def close(self, visit: Visit) -> None:
        if visit.won:
            self.shanghai_winner = visit.player
        self.turn += 1

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        target = self.target
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": "Punkte"} for name, score in self.scores.items()},
                "score_label": "Punkte",
                "goal": str(target) if show_hint else None,
                "goal_label": "Ziel",
                "progress": f"Runde {target} von {self.config.rounds}",
                "visit_points": self.scores[visit.player] - visit.start_score,
                "provisional": {"kind": "SHANGHAI", "text": "Shanghai getroffen"}
                if show_hint and visit.goal_reached else None,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Punkte", "points"], ["Treffer", "hits"],
                                  ["Darts", "darts"], ["Trefferquote (%)", "hit_rate"]],
            },
        )


SPEC = ModeSpec(
    rules_version="shanghai-v1", name="Shanghai", status="freigegeben",
    fields=(ConfigField("rounds", "Runden", 7, minimum=1, maximum=20),),
    teams=False, bots=False, max_players=MAX_PLAYERS, rules=ShanghaiRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="shanghai", summary=("rounds",),
    help_sections=(
        ("Ablauf", "In Runde 1 zählt die 1, in Runde 2 die 2 und so weiter. Es gibt {rounds} Runden "
                   "mit je einer Aufnahme pro Spieler."),
        ("Wertung", "Jeder Treffer auf die Zielzahl zählt mit seinem Feldwert. Single, Double und Triple "
                    "der Zielzahl in derselben Aufnahme ergeben einen Shanghai. Die Aufnahme sperrt und "
                    "der Sieg gilt mit ihrer Bestätigung."),
        ("Spielende", "Ohne Shanghai gewinnt nach der letzten Runde die höchste Summe. "
                      "Bei gleicher Höchstsumme endet das Spiel unentschieden."),
        ("Korrektur", "Korrekturen abgeschlossener Aufnahmen ändern die Punkte. Ein Shanghai kann in der "
                      "laufenden oder zur Bestätigung wieder geöffneten Aufnahme entstehen."),
    ),
    help_example=("In Runde 2 ergeben T2, S2 und D2 zusammen 12 Punkte und einen Shanghai.",),
    finish_example=FinishExample((("T20", "D1", "S1"), ("T1", "T1", "T1"), ("T2", "S2", "D2")), correction="S2"),
)
