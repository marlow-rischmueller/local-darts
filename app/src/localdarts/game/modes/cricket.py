"""Cricket Standard, Cut-Throat und No Score mit gemeinsamem Markestand."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from enum import Enum
from functools import partial
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, ModeSpec, RulesView, STATS_VERSION, Visit, counted_darts

if TYPE_CHECKING:
    from ..config import MatchConfig


_TARGETS = (15, 16, 17, 18, 19, 20, 25)
_CLOSED = 3
_MIN_PLAYERS = 2
_ROUND_LIMIT = ConfigField("rounds", "Rundenlimit", 20, minimum=5, maximum=50)


class _Scoring(Enum):
    STANDARD = 1
    CUT_THROAT = -1
    NO_SCORE = 0


class CricketRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig, *, scoring: _Scoring) -> None:
        if len(config.players) < _MIN_PLAYERS:
            raise ValueError(f"{config.spec.name} benötigt mindestens {_MIN_PLAYERS} Spieler")
        self.config = config
        self.scoring = scoring
        self.round_limit = config.options.get("rounds")
        self.marks = {name: dict.fromkeys(_TARGETS, 0) for name in config.players}
        self.scores = dict.fromkeys(config.players, 0)
        self.turn = 0
        self.active_player = config.players[0]
        self.pending_winner: str | None = None
        self.winner: str | None = None
        self.finished = False

    def copy(self) -> Self:
        rules = copy(self)
        rules.marks = {name: targets.copy() for name, targets in self.marks.items()}
        rules.scores = self.scores.copy()
        return rules

    @property
    def current_player(self) -> str:
        return self.active_player if self.finished else self.config.player_at(self.turn)

    def _point_rank(self, player: str) -> int:
        return self.scoring.value * self.scores[player]

    def _winner_by_closing(self) -> str | None:
        best = max(map(self._point_rank, self.config.players))
        return next((name for name, targets in self.marks.items()
                     if self._point_rank(name) == best and all(value == _CLOSED for value in targets.values())),
                    None)

    def _apply_hit(self, player: str, target: int, hits: int) -> tuple[int, int]:
        targets = self.marks[player]
        added = min(hits, _CLOSED - targets[target])
        targets[target] += added
        if self.scoring is _Scoring.NO_SCORE or hits == added:
            return added, 0
        open_opponents = [name for name, marks in self.marks.items()
                          if name != player and marks[target] < _CLOSED]
        if not open_opponents:
            return added, 0
        points = target * (hits - added)
        recipients = (player,) if self.scoring is _Scoring.STANDARD else open_opponents
        for name in recipients:
            self.scores[name] += points
        return added, points

    def _effect(self, marks: int, points: int) -> str:
        mark_label = "Mark" if marks == 1 else "Marks"
        mark_text = f"{marks} {mark_label}"
        if self.scoring is _Scoring.NO_SCORE:
            return mark_text
        point_label = "Punkte je offenem Gegner" if self.scoring is _Scoring.CUT_THROAT else "Punkte"
        return f"{mark_text} · {points} {point_label}"

    def play(self, visit: Visit) -> None:
        player = self.active_player = visit.player
        visit.start_score = self.scores[player]
        self.pending_winner = None
        # stopped sperrt weitere Darts, ohne beim Replay einen Abgleich von Folgeaufnahmen auszulösen.
        visit.stopped = self.finished
        slot = 0
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            voided = visit.stopped and not dart.removed
            marks, points = 0, 0
            if not (dart.removed or voided) and dart.segment.base in _TARGETS:
                marks, points = self._apply_hit(player, dart.segment.base, dart.segment.multiplier)
                self.pending_winner = self._winner_by_closing()
                visit.stopped = self.pending_winner is not None
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=self.scores[player],
                effect=self._effect(marks, points), voided=voided,
            )

    def close(self, visit: Visit) -> None:
        self.turn += 1
        if self.finished:
            return
        if self.pending_winner is not None:
            self.winner = self.pending_winner
            self.finished = True
        elif self.round_limit is not None and self.turn == self.round_limit * len(self.config.players):
            rank = {name: (self._point_rank(name), sum(targets.values())) for name, targets in self.marks.items()}
            best = max(rank.values())
            leaders = [name for name, value in rank.items() if value == best]
            self.winner = leaders[0] if len(leaders) == 1 else None
            self.finished = True

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        round_number = (self.turn - int(visit.closed)) // len(self.config.players) + 1
        progress = f"Runde {round_number}"
        if self.round_limit is not None:
            progress += f" von {self.round_limit}"
        provisional = None
        if show_hint and self.pending_winner is not None:
            provisional = {"kind": "CRICKET_CHECKOUT", "text": f"{self.pending_winner} erfüllt die Siegbedingung"}
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {
                    name: {
                        "value": self.scores[name],
                        "detail": " · ".join(f"{'Bull' if target == 25 else target}: {marks}"
                                             for target, marks in targets.items()),
                    }
                    for name, targets in self.marks.items()
                },
                "wrap_card_detail": True,
                "show_visit_sum": False,
                "dart_unit": "Marks",
                "score_label": "Punkte",
                "progress": progress,
                "provisional": provisional,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [["Spieler", "name"], ["Marks", "marks"], ["Punkte", "points"], ["Darts", "darts"]],
            },
        )


def match_statistics(state, **_options) -> dict:
    rules = state.scoreboard
    config = state.config
    players = {name: {"marks": sum(rules.marks[name].values()), "points": rules.scores[name], "darts": 0}
               for name in config.players}
    for visit in state.visits:
        players[visit.player]["darts"] += len(counted_darts(visit))
    return {"stats_version": STATS_VERSION, "match_id": config.match_id,
            "players": list(config.players), "match": players, "legs": []}


def statistics_rows(stats: dict):
    yield ("player", "marks", "points", "darts")
    for name, row in stats["match"].items():
        yield (name, row["marks"], row["points"], row["darts"])


class _CricketSpec(ModeSpec):
    def describe(self) -> dict:
        return {**super().describe(), "minimum_players": _MIN_PLAYERS}


_HELP = (
    ("Ablauf", "Zwei bis vier Einzelspieler werfen reihum. Eine Aufnahme umfasst bis zu drei Darts."),
    ("Marks", "15 bis 20 und Bull sind die Ziele. Single, Double und Triple geben 1, 2 und 3 Marks. "
              "Single Bull gibt 1 Mark, Bull 2 Marks. Bei 3 Marks ist ein Ziel geschlossen."),
)
_FINISH = FinishExample((("T15", "T16", "T17"), (), ("T18", "T19", "T20"), (), ("D25", "S25")))


def _spec(scoring: _Scoring, form_id: str, name: str, help_sections: tuple[tuple[str, str], ...],
          help_example: str) -> ModeSpec:
    scored = scoring is not _Scoring.NO_SCORE
    return _CricketSpec(
        rules_version=f"{form_id}-v1", name=name, status="vorschau",
        fields=(_ROUND_LIMIT,) if scored else (), teams=False, bots=False,
        rules=partial(CricketRules, scoring=scoring), statistics=match_statistics, statistics_rows=statistics_rows,
        form_id=form_id, summary=("rounds",) if scored else (),
        help_sections=(*_HELP, *help_sections), help_example=(help_example,), finish_example=_FINISH,
    )


STANDARD = _spec(
    _Scoring.STANDARD, "cricket-standard", "Cricket Standard",
    (("Punkte", "Überzählige Marks auf einem eigenen geschlossenen Ziel zählen für den Werfer, "
                "solange das Ziel bei mindestens einem Gegner offen ist."),
     ("Sieg", "Alle Ziele schließen und mindestens so viele Punkte wie jeder Gegner haben. "
              "Der Sieg gilt mit der Bestätigung der Aufnahme."),
     ("Rundenlimit", "Nach {rounds} Runden gewinnt die höchste Punktzahl, dann die höhere Anzahl Marks. "
                     "Bei erneutem Gleichstand endet die Partie unentschieden.")),
    "D20 und T20 schließen die 20 und bringen 40 Punkte, solange die 20 bei einem Gegner offen ist.",
)
CUT_THROAT = _spec(
    _Scoring.CUT_THROAT, "cricket-cut-throat", "Cricket Cut-Throat",
    (("Punkte", "Überzählige Marks auf einem eigenen geschlossenen Ziel belasten jeden Gegner, "
                "der dieses Ziel noch offen hat."),
     ("Sieg", "Alle Ziele schließen und höchstens so viele Punkte wie jeder Gegner haben. "
              "Der Sieg gilt mit der Bestätigung der Aufnahme."),
     ("Rundenlimit", "Nach {rounds} Runden gewinnt die niedrigste Punktzahl, dann die höhere Anzahl Marks. "
                     "Bei erneutem Gleichstand endet die Partie unentschieden.")),
    "T19 und T19 geben jedem Gegner mit offener 19 jeweils 57 Punkte.",
)
NO_SCORE = _spec(
    _Scoring.NO_SCORE, "cricket-no-score", "Cricket No Score",
    (("Sieg", "Wer zuerst alle Ziele schließt, gewinnt mit Bestätigung der Aufnahme. "
              "Es gibt keine Punkte und kein Rundenlimit."),),
    "D20 und T20 schließen die 20 mit einem Mark des T20. Die übrigen zwei Marks verfallen.",
)
