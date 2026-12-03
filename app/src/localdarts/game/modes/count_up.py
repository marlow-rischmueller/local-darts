"""Count Up: Aufnahmen pro Spieler, Punkteaddition und gemeinsame Teamsumme."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass, replace
from itertools import accumulate, zip_longest
from typing import Self

from .base import ConfigField, FinishExample, MAX_PLAYERS, MatchView, ModeSpec, RulesView, STATS_VERSION, Visit
from .base import counted_darts as _counted


@dataclass(frozen=True, kw_only=True)
class CountUpMatchView(MatchView):
    round_number: int
    rounds: int


class CountUpRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.scores = dict.fromkeys(config.team_names, 0)
        self.order = config.players if config.teams is None else tuple(
            player for group in zip_longest(*(team["players"] for team in config.teams))
            for player in group if player is not None
        )
        self.turn = 0
        self.winner: str | None = None

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.turn >= self.config.rounds * len(self.order)

    @property
    def current_player(self) -> str:
        turn = self.turn - int(self.finished)
        return self.order[turn % len(self.order)]

    def play(self, visit: Visit) -> None:
        team = self.config.team_for(visit.player)
        visit.start_score = total = self.scores[team]
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = 0 if dart.removed else dart.segment.points
            slot += int(not dart.removed)
            total += effect
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=total, effect=effect,
            )
        self.scores[team] = total

    def close(self, visit: Visit) -> None:
        self.turn += 1
        if self.finished:
            highest = max(self.scores.values())
            leaders = [team for team, points in self.scores.items() if points == highest]
            self.winner = leaders[0] if len(leaders) == 1 else None

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        round_number = min(self.turn // len(self.order) + 1, self.config.rounds)
        team = self.config.team_for(visit.player)
        return RulesView(
            scores=dict(self.scores),
            fields={"round_number": round_number, "rounds": self.config.rounds},
            presentation={
                "cards": {name: {"value": score, "detail": "Summe"} for name, score in self.scores.items()},
                "score_label": "Summe",
                "progress": f"Runde {round_number} von {self.config.rounds}",
                "visit_points": self.scores[team] - visit.start_score,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Average", "average"], ["Verlauf", "progress"]],
            },
        )


def match_statistics(state, **_options) -> dict:
    config = state.config
    visits_by_player = {name: [] for name in config.players}
    visits_by_team = {name: [] for name in config.team_names}
    for visit in state.visits:
        counted = _counted(visit)
        if visit.closed or counted:
            points = counted[-1].score_after - visit.start_score if counted else 0
            visits_by_player[visit.player].append(points)
            visits_by_team[config.team_for(visit.player)].append(points)

    def scope(visits):
        return {
            name: {"average": round(sum(points) / len(points), 2) if points else None,
                   "progress": list(accumulate(points))}
            for name, points in visits.items()
        }

    result = {
        "stats_version": STATS_VERSION,
        "match_id": config.match_id,
        "players": list(config.players),
        "match": scope(visits_by_player),
        "legs": [],
    }
    if config.teams is not None:
        result["teams"] = scope(visits_by_team)
    return result


SPEC = ModeSpec(
    rules_version="count-up-v1", name="Count Up", status="freigegeben",
    fields=(ConfigField("rounds", "Runden", 8, minimum=1, maximum=20),),
    teams=True, bots=False, max_players=MAX_PLAYERS, rules=CountUpRules, statistics=match_statistics,
    form_id="count-up", summary=("rounds",), view_type=CountUpMatchView, accept_legacy_default_fields=True,
    timed_sections=lambda *_: {"legs": []}, report_fields=lambda config: {"rounds": config.rounds},
    help_sections=(
        ("Ziel", "Die höchste Summe gewinnt. Bei gleicher Höchstsumme endet das Spiel unentschieden."),
        ("Ablauf", "{rounds} Runden mit je einer Aufnahme pro Spieler. Die Punkte eines Teams werden addiert."),
        ("Korrektur", "Eine Feldkorrektur nach Spielende öffnet die letzte Aufnahme zur erneuten Bestätigung."),
    ),
    help_example=("T20, D25 und S25 ergeben zusammen 135 Punkte.",),
    finish_example=FinishExample((("T20",),) + ((),) * 15),
)
