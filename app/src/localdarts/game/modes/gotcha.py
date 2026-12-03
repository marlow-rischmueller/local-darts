"""Punkterennen mit exaktem Ziel für Gotcha und Elimination."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from functools import partial
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, MAX_PLAYERS, ModeSpec, RulesView, STATS_VERSION, Visit, counted_darts

if TYPE_CHECKING:
    from ..config import MatchConfig


_MIN_PLAYERS = 2
_STATS_COLUMNS = [["Spieler", "name"], ["Punkte", "points"], ["Darts", "darts"]]


class GotchaRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig, *, reset_to_visit_start: bool = False) -> None:
        if len(config.players) < _MIN_PLAYERS:
            raise ValueError(f"{config.spec.name} benötigt mindestens {_MIN_PLAYERS} Spieler")
        self.config = config
        self.target = config.target_score
        self.reset_to_visit_start = reset_to_visit_start
        self.scores = dict.fromkeys(config.players, 0)
        self.last_start_scores = dict.fromkeys(config.players, 0)
        self.turn = 0
        self.bust = False
        self.pending_winner: str | None = None
        self.winner: str | None = None

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        rules.last_start_scores = self.last_start_scores.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.winner is not None

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    def _reset_opponents(self, scores: dict[str, int], player: str, points: int) -> int | str:
        changes = []
        for name, score in scores.items():
            if name != player and score == scores[player]:
                reset = self.last_start_scores[name] if self.reset_to_visit_start else 0
                if score != reset:
                    scores[name] = reset
                    changes.append(f"{name} auf {reset}")
        return f"+{points} Punkte · {', '.join(changes)}" if changes else points

    def play(self, visit: Visit) -> None:
        player = visit.player
        visit.start_score = self.scores[player]
        self.pending_winner = None
        self.bust = False
        # stopped hält auch bei einem rückwirkenden Sieg die Folgeaufnahmen fest.
        visit.stopped = self.finished
        scores = self.scores.copy()
        slot = 0
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            voided = visit.stopped and not dart.removed
            effect: int | str = 0
            if not (dart.removed or voided):
                points = dart.segment.points
                total = scores[player] + points
                if total > self.target:
                    self.bust = visit.stopped = True
                    effect = "Bust"
                elif points:
                    scores[player] = total
                    effect = self._reset_opponents(scores, player, points)
                    if total == self.target:
                        self.pending_winner = player
                        visit.stopped = True
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=scores[player],
                effect=effect, voided=voided,
            )
        if self.bust:
            # Die ganze Aufnahme verfällt. Der auslösende Dart zeigt den Bust an.
            for index, dart in enumerate(visit.darts):
                visit.darts[index] = replace(
                    dart, score_after=visit.start_score, effect="Bust" if dart.effect == "Bust" else 0,
                    voided=not dart.removed and dart.effect != "Bust",
                )
        else:
            self.scores = scores

    def close(self, visit: Visit) -> None:
        self.turn += 1
        if self.finished:
            return
        self.last_start_scores[visit.player] = visit.start_score
        if self.pending_winner is not None:
            self.winner = self.pending_winner

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        provisional = None
        if show_hint:
            if self.pending_winner is not None:
                provisional = {"kind": "GOTCHA_WIN", "text": f"{self.target} Punkte exakt erreicht"}
            elif self.bust:
                provisional = {"kind": "BUST", "text": "Überworfen – die Aufnahme zählt nicht"}
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {name: {"value": score, "detail": "Punkte"} for name, score in self.scores.items()},
                "score_label": "Punkte",
                "goal": str(self.target) if show_hint else None,
                "goal_label": "Ziel",
                "visit_points": self.scores[visit.player] - visit.start_score,
                "provisional": provisional,
                "can_correct_finished": self.reopen_on_correction,
                "restart_label": "Neues Spiel",
                "stats_columns": _STATS_COLUMNS,
            },
        )


def match_statistics(state, **_options) -> dict:
    players = {name: {"points": score, "darts": 0} for name, score in state.scoreboard.scores.items()}
    for visit in state.visits:
        # Der Bust-Slot zählt die gebuchten Darts bis einschließlich des Überwurfs.
        bust_slot = next((dart.slot for dart in visit.darts if dart.effect == "Bust"), None)
        players[visit.player]["darts"] += bust_slot if bust_slot is not None else len(counted_darts(visit))
    return {"stats_version": STATS_VERSION, "match_id": state.config.match_id,
            "players": list(state.config.players), "match": players, "legs": []}


def statistics_rows(stats: dict):
    yield ("player", "points", "darts")
    for name, row in stats["match"].items():
        yield (name, row["points"], row["darts"])


class _RaceSpec(ModeSpec):
    def describe(self) -> dict:
        return {**super().describe(), "minimum_players": _MIN_PLAYERS}


def _spec(form_id: str, name: str, *, rollback: bool, reset_rule: str, example: str) -> ModeSpec:
    return _RaceSpec(
        rules_version=f"{form_id}-v1", name=name, status="freigegeben",
        fields=(ConfigField("target_score", "Zielpunktzahl", 301, minimum=101, maximum=501),),
        teams=False, bots=False, max_players=MAX_PLAYERS, rules=partial(GotchaRules, reset_to_visit_start=rollback),
        statistics=match_statistics, statistics_rows=statistics_rows, form_id=form_id, summary=("target_score",),
        help_sections=(
            ("Ablauf", f"Zwei bis {MAX_PLAYERS} Einzelspieler starten bei 0 und addieren ihre Treffer Dart für Dart."),
            ("Gegner treffen", reset_rule),
            ("Bust", "Wer {target_score} Punkte überwirft, verliert alle Punkte und Wirkungen dieser Aufnahme."),
            ("Sieg", "Wer {target_score} Punkte exakt erreicht, gewinnt mit der Bestätigung der Aufnahme."),
        ),
        help_example=(example,),
        finish_example=FinishExample((("T20", "T20", "T20"), (), ("T20", "T20", "S1"))),
    )


GOTCHA = _spec(
    "gotcha", "Gotcha", rollback=False,
    reset_rule="Wer mit einem Treffer denselben Stand wie ein Gegner erreicht, setzt diesen auf 0.",
    example="A hat 30, B hat 50. A trifft D10 und erreicht 50. B fällt auf 0.",
)
ELIMINATION = _spec(
    "elimination", "Elimination", rollback=True,
    reset_rule="Wer mit einem Treffer denselben Stand wie ein Gegner erreicht, setzt diesen auf den Stand "
               "vor dessen letzter bestätigter Aufnahme zurück.",
    example="B hatte vor seiner letzten Aufnahme 10 und jetzt 50. A erreicht 50. B fällt auf 10.",
)
