"""Bob’s 27 mit einem Double je Runde und Ausscheiden nach der Bestätigung."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from typing import Self, TYPE_CHECKING

from ..dart import Segment
from .base import ConfigField, FinishExample, ModeSpec, RulesView, STATS_VERSION, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig


class Bobs27Rules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.order = config.players
        self.targets = tuple(Segment(base, 2) for base in range(1, 21)) + (
            (Segment(25, 2),) if config.include_bull else ()
        )
        self.scores = dict.fromkeys(self.order, 27)
        self.completed = dict.fromkeys(self.order, 0)

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        rules.completed = self.completed.copy()
        return rules

    @property
    def finished(self) -> bool:
        return all(score <= 0 for score in self.scores.values()) or all(
            count == len(self.targets) for count in self.completed.values()
        )

    @property
    def winner(self) -> str | None:
        if not self.finished:
            return None
        highest = max(self.scores.values())
        leaders = [name for name, points in self.scores.items() if points == highest and points > 0]
        return leaders[0] if len(leaders) == 1 else None

    @property
    def current_player(self) -> str:
        turn = sum(self.completed.values()) - int(self.finished)
        return self.order[turn % len(self.order)]

    def play(self, visit: Visit) -> None:
        visit.start_score = total = self.scores[visit.player]
        target = self.targets[self.completed[visit.player]]
        eliminated = total <= 0
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = target.points if not (dart.removed or eliminated) and dart.segment == target else 0
            slot += int(not dart.removed)
            total += effect
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=total, effect=effect,
                voided=eliminated and not dart.removed,
            )
        self.scores[visit.player] = total

    def close(self, visit: Visit) -> None:
        player = visit.player
        if 0 < visit.start_score == self.scores[player]:
            self.scores[player] -= self.targets[self.completed[player]].points
        self.completed[player] += 1

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        round_index = self.completed[visit.player] - int(visit.closed)
        target = self.targets[round_index]
        eliminated = self.scores[visit.player] <= 0
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": "Ausgeschieden" if score <= 0 else "Punkte"}
                          for name, score in self.scores.items()},
                "score_label": "Punkte",
                "progress": f"Runde {round_index + 1} von {len(self.targets)}",
                "goal": ("Bull" if target.base == 25 else target.code) if show_hint and not eliminated else None,
                "goal_label": "Ziel",
                "turn_instruction": "Ausgeschieden. Mit „Nächster Spieler“ weitergeben."
                if show_hint and eliminated else None,
                "visit_points": self.scores[visit.player] - visit.start_score,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Alle ausgeschieden" if max(self.scores.values()) <= 0 else "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Punkte", "points"], ["Status", "status"]],
            },
        )


def match_statistics(state, **_options) -> dict:
    config = state.config
    rules = state.scoreboard
    return {
        "stats_version": STATS_VERSION, "match_id": config.match_id, "players": list(config.players), "legs": [],
        "match": {name: {"points": score, "status": "Ausgeschieden" if score <= 0 else None}
                  for name, score in rules.scores.items()},
    }


def statistics_rows(stats: dict):
    yield ("player", "points", "status")
    for name, row in stats["match"].items():
        yield (name, row["points"], row["status"])


SPEC = ModeSpec(
    rules_version="bobs-27-v1", name="Bob’s 27", status="freigegeben",
    fields=(ConfigField("include_bull", "Bull am Ende", 1, ((0, "Ohne Bull"), (1, "Mit Bull"))),),
    teams=False, bots=False, rules=Bobs27Rules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="bobs-27", summary=("include_bull",),
    help_sections=(
        ("Ziel", "Die höchste Punktzahl nach dem letzten Ziel gewinnt. Bei Gleichstand gibt es keinen Sieger."),
        ("Ablauf", "Alle starten mit 27 Punkten. Pro Runde zielen alle auf dasselbe Double, von D1 bis D20 "
                   "und optional auf das innere Bull."),
        ("Wertung", "Jeder Treffer addiert den Doublewert. Ohne Treffer wird er bei der Bestätigung einmal "
                    "abgezogen. Wer dann 0 Punkte oder weniger hat, scheidet aus und gibt künftige Aufnahmen weiter."),
    ),
    help_example=("Eine Fehlrunde auf D1 ergibt 25 Punkte. Ein Treffer auf D2 bringt den Stand auf 29 Punkte.",),
    finish_example=FinishExample(tuple(
        visit for target in (*range(1, 21), 25) for visit in ((f"D{target}",), ())
    )),
)
