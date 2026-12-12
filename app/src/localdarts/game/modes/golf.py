"""Dart-Golf mit letzter-Dart-Wertung und Bull-Stechen."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from math import hypot
from typing import Self, TYPE_CHECKING

from ._arcade import dart_point, match_statistics, statistics_rows
from .base import ConfigField, DartView, FinishExample, ModeSpec, RulesView, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig


_TRIPLE_INNER_MM = 99.4
_MAX_PLAYOFF_ROUNDS = 3


def _strokes(dart: DartView, hole: int | None) -> int:
    segment = dart.segment
    if hole is None:
        return 3 - segment.multiplier if segment.base == 25 else 3
    if segment.base != hole:
        return 5
    if segment.multiplier == 2:
        return 1
    if segment.multiplier == 3:
        return 2
    return 3 if hypot(*dart_point(dart)) < _TRIPLE_INNER_MM else 4


class GolfRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.scorecards: dict[str, tuple[int, ...]] = dict.fromkeys(config.players, ())
        self.contenders = config.players
        self.playoff: dict[str, int] = {}
        self.turn = 0
        self.winning_player: str | None = None
        self.confirmed = False

    def copy(self) -> Self:
        rules = copy(self)
        rules.scorecards = self.scorecards.copy()
        rules.playoff = self.playoff.copy()
        return rules

    @property
    def scores(self) -> dict[str, int]:
        return {name: sum(card) for name, card in self.scorecards.items()}

    @property
    def finished(self) -> bool:
        return self.confirmed and self.winning_player is not None

    @property
    def winner(self) -> str | None:
        return self.winning_player if self.finished else None

    @property
    def current_player(self) -> str:
        # Feste Wurfreihenfolge auch im Stechen, damit Korrekturen die gespeicherten Aufnahmen nicht verschieben.
        return self.config.player_at(self.turn - int(self.finished))

    def play(self, visit: Visit) -> None:
        self.confirmed = False
        number = self.turn // len(self.config.players) + 1
        hole = number if number <= self.config.holes else None
        visit.start_score = sum(self.scorecards[visit.player])
        strokes = None
        slot = 0
        for index, dart in enumerate(visit.darts):
            effect = None
            if not dart.removed:
                slot += 1
                strokes = _strokes(dart, hole)
                effect = "1 Schlag" if strokes == 1 else f"{strokes} Schläge"
            score = visit.start_score + (strokes or 0) if hole is not None else visit.start_score
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=score, effect=effect,
            )
        if visit.closed and strokes is None:
            strokes = 5 if hole is not None else 3
        if strokes is not None:
            if hole is not None:
                self.scorecards[visit.player] += (strokes,)
            else:
                self.playoff[visit.player] = strokes

    def close(self, visit: Visit) -> None:
        self.turn += 1
        self.confirmed = True
        round_number, remaining = divmod(self.turn, len(self.config.players))
        if remaining or round_number < self.config.holes or self.winning_player is not None:
            return
        results = self.scores if round_number == self.config.holes else self.playoff
        best = min(results[name] for name in self.contenders)
        self.contenders = tuple(name for name in self.contenders if results[name] == best)
        self.playoff.clear()
        if len(self.contenders) == 1 or round_number >= self.config.holes + _MAX_PLAYOFF_ROUNDS:
            self.winning_player = self.contenders[0]

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        number = (self.turn - int(visit.closed)) // len(self.config.players) + 1
        playoff = number > self.config.holes
        scores = self.scores
        cards = {}
        for name, card in self.scorecards.items():
            standing = None
            if playoff and not self.finished:
                standing = "Im Stechen" if name in self.contenders else "Ausgeschieden"
            strokes = self.playoff.get(name)
            if standing and strokes is not None and name in self.contenders:
                standing += " · " + ("1 Schlag" if strokes == 1 else f"{strokes} Schläge")
            holes = " · ".join(f"{i}: {strokes}" for i, strokes in enumerate(card, 1))
            cards[name] = {
                "value": scores[name],
                "detail": " · ".join(filter(None, (standing, holes))) or "Schläge",
                "playoff": standing,
                "holes": list(card) + [None] * (self.config.holes - len(card)),
            }
        return RulesView(scores=scores, presentation={
            "cards": cards, "score_label": "Schläge", "goal": ("Bull" if playoff else str(number)) if show_hint else None,
            "goal_label": "Ziel", "next_label": "Einlochen", "wrap_card_detail": True,
            "progress": f"Stechen {number - self.config.holes}" if playoff else f"Bahn {number} von {self.config.holes}",
            "visit_points": self.playoff.get(visit.player, 0) if playoff else scores[visit.player] - visit.start_score,
            "can_correct_finished": self.reopen_on_correction,
            "restart_label": "Neues Spiel", "stats_columns": [["Spieler", "name"], ["Schläge", "points"]],
        })


SPEC = ModeSpec(
    rules_version="golf-v1", name="Dart-Golf", status="freigegeben",
    fields=(ConfigField("holes", "Bahnen", 9, ((9, "9"), (18, "18"))),),
    teams=False, bots=False, rules=GolfRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="golf", summary=("holes",), report_fields=lambda config: config.spec.encode(config.options),
    help_sections=(
        ("Ablauf", "Auf Bahn 1 zählt Segment 1 und so weiter. Je Bahn bis zu drei Darts, nach jedem Dart kannst du einlochen. "
                   "Nur der letzte Dart zählt."),
        ("Schläge", "Double 1, Triple 2, inneres Single 3, äußeres Single 4, sonst 5. "
                    "Ein Single ohne Position zählt als äußeres Single."),
        ("Spielende", "Die kleinste Summe gewinnt. Bei Gleichstand folgt ein Bull-Stechen: Doppelbull 1, Outer Bull 2, sonst 3. "
                     "Höchstens drei Stechrunden. Besteht danach noch Gleichstand, gewinnt der Erste "
                     "der verbliebenen Gleichplatzierten in Wurfreihenfolge."),
    ),
    help_example=("Auf Bahn 1 bringen D1, dann S1 außen zusammen 4 Schläge, da der letzte Dart zählt.",),
    finish_example=FinishExample((("D1",),) + ((),) * 16 + (("MISS",),), correction="D9"),
)
