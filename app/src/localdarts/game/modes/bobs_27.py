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
        self.eliminated: set[str] = set()
        self.round_index = 0
        self.player_index = 0
        self.finished = False
        self.winner: str | None = None

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        rules.eliminated = self.eliminated.copy()
        return rules

    @property
    def current_player(self) -> str:
        return self.order[self.player_index]

    @property
    def target(self) -> Segment:
        return self.targets[self.round_index]

    def _confirmed_score(self, start: int, total: int) -> int:
        return total if total != start else start - self.target.points

    def play(self, visit: Visit) -> None:
        visit.start_score = total = self.scores[visit.player]
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = self.target.points if not dart.removed and dart.segment == self.target else 0
            slot += int(not dart.removed)
            total += effect
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=total, effect=effect,
            )
        self.scores[visit.player] = total
        visit.turn_outcome = "eliminated" if self._confirmed_score(visit.start_score, total) <= 0 else None

    def close(self, visit: Visit) -> None:
        player = visit.player
        self.scores[player] = self._confirmed_score(visit.start_score, self.scores[player])
        # Bei einem historischen Konflikt bleibt die bestätigte Wurfreihenfolge erhalten.
        if visit.confirmed_turn_outcome == "eliminated":
            self.eliminated.add(player)

        for offset in range(1, len(self.order) + 1):
            round_step, candidate = divmod(self.player_index + offset, len(self.order))
            if self.round_index + round_step == len(self.targets):
                break
            if self.order[candidate] not in self.eliminated:
                self.round_index += round_step
                self.player_index = candidate
                return

        self.finished = True
        remaining = {name: self.scores[name] for name in self.order if name not in self.eliminated}
        if remaining:
            highest = max(remaining.values())
            leaders = [name for name, points in remaining.items() if points == highest]
            self.winner = leaders[0] if len(leaders) == 1 else None

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": "Ausgeschieden" if name in self.eliminated else "Punkte"}
                          for name, score in self.scores.items()},
                "score_label": "Punkte",
                "progress": f"Runde {self.round_index + 1} von {len(self.targets)}",
                "goal": ("Bull" if self.target.base == 25 else self.target.code) if show_hint else None,
                "goal_label": "Ziel",
                "visit_points": self.scores[visit.player] - visit.start_score,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Alle ausgeschieden" if len(self.eliminated) == len(self.order) else "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Punkte", "points"], ["Status", "status"]],
            },
        )


def match_statistics(state, **_options) -> dict:
    config = state.config
    rules = state.scoreboard
    return {
        "stats_version": STATS_VERSION, "match_id": config.match_id, "players": list(config.players), "legs": [],
        "match": {name: {"points": score, "status": "Ausgeschieden" if name in rules.eliminated else None}
                  for name, score in rules.scores.items()},
    }


def statistics_rows(stats: dict):
    yield ("player", "points", "status")
    for name, row in stats["match"].items():
        yield (name, row["points"], row["status"])


SPEC = ModeSpec(
    rules_version="bobs-27-v1", name="Bob’s 27", status="vorschau",
    fields=(ConfigField("include_bull", "Bull am Ende", 1, ((0, "Ohne Bull"), (1, "Mit Bull"))),),
    teams=False, bots=False, rules=Bobs27Rules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="bobs-27", summary=("include_bull",),
    help_sections=(
        ("Ziel", "Die höchste Punktzahl nach dem letzten Ziel gewinnt. Bei Gleichstand gibt es keinen Sieger."),
        ("Ablauf", "Alle starten mit 27 Punkten. Pro Runde zielen alle auf dasselbe Double, von D1 bis D20 "
                   "und optional auf das innere Bull."),
        ("Wertung", "Jeder Treffer addiert den Doublewert. Ohne Treffer wird er bei der Bestätigung einmal "
                    "abgezogen. Wer dann 0 Punkte oder weniger hat, scheidet aus."),
    ),
    help_example=("Eine Fehlrunde auf D1 ergibt 25 Punkte. Ein Treffer auf D2 bringt den Stand auf 29 Punkte.",),
    finish_example=FinishExample(tuple(
        visit for target in range(1, 6) for visit in ((f"D{target}",), ())
    ) + tuple((f"D{target}",) for target in range(6, 21)) + (("D25",),)),
)
