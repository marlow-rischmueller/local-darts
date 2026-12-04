"""Dart-Bingo mit gemeinsamer Karte und persönlichen Markierungen."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from enum import Enum, auto
from hashlib import sha256
from typing import Self, TYPE_CHECKING

from ._arcade import match_statistics, statistics_rows
from .base import ConfigField, FinishExample, ModeSpec, RulesView, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig


_ROUNDS = 15
_LINES = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6))


class Variant(Enum):
    REIHE = auto()
    VOLLE_KARTE = auto()


def _card(config: MatchConfig) -> tuple[str, ...]:
    def rank(code: str) -> bytes:
        return sha256(f"{config.rules_version}:{config.match_id}:{code}".encode("utf-8")).digest()

    triples, doubles, singles = (sorted((f"{ring}{n}" for n in range(1, 21)), key=rank) for ring in "TDS")
    right_column = sorted([*singles[:2], "Bull"], key=rank)
    return tuple(code for row in zip(triples[:3], doubles[:3], right_column) for code in row)


class BingoRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.card = _card(config)
        self.lines = tuple(frozenset(self.card[i] for i in line) for line in _LINES)
        if config.variant is Variant.VOLLE_KARTE:
            self.lines = (frozenset(self.card),)
        bull = self.card.index("Bull")
        self.jokers = self.card[bull - 2:bull]
        self.marked = dict.fromkeys(config.players, frozenset())
        self.reached_at = dict.fromkeys(config.players, (0, 0))
        self.turn = 0
        self.completed_by: str | None = None
        self.confirmed = False

    def copy(self) -> Self:
        rules = copy(self)
        rules.marked = self.marked.copy()
        rules.reached_at = self.reached_at.copy()
        return rules

    @property
    def scores(self) -> dict[str, int]:
        return {name: len(fields) for name, fields in self.marked.items()}

    @property
    def finished(self) -> bool:
        # Auch ein nachträglich früherer Sieg braucht die Bestätigung der wieder geöffneten Schlussaufnahme.
        return self.confirmed and (self.completed_by is not None or self.turn == _ROUNDS * len(self.config.players))

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    @property
    def winner(self) -> str | None:
        if not self.finished:
            return None
        if self.completed_by is not None:
            return self.completed_by
        return min(self.config.players, key=lambda name: (-len(self.marked[name]), self.reached_at[name]))

    def play(self, visit: Visit) -> None:
        self.confirmed = False
        marked = set(self.marked[visit.player])
        visit.start_score = len(marked)
        slot = 0
        # Wie bei Gotcha bleiben spätere Aufnahmen erhalten, ihre Darts sind entwertet.
        completed = self.completed_by is not None
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            voided = completed and not dart.removed
            effect = None
            if not dart.removed and not voided:
                segment = dart.segment
                code = "Bull" if segment.base == 25 else segment.code
                hits = {code} - marked if code in self.card else set()
                if segment.base == 25 and segment.multiplier == 2:
                    joker = next((field for field in self.jokers if field not in marked), None)
                    if joker is not None:
                        hits.add(joker)
                if hits:
                    marked.update(hits)
                    self.reached_at[visit.player] = self.turn, slot
                    completed = any(line <= marked for line in self.lines)
                    effect = "Markiert · " + " + ".join(field for field in self.card if field in hits)
                else:
                    effect = "Kein neues Feld"
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=len(marked), effect=effect, voided=voided,
            )
        self.marked[visit.player] = frozenset(marked)
        visit.stopped = completed or self.completed_by is not None
        if completed and self.completed_by is None:
            self.completed_by = visit.player

    def close(self, visit: Visit) -> None:
        self.turn += 1
        self.confirmed = True

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        round_number = (self.turn - int(visit.closed)) // len(self.config.players) + 1
        scores = self.scores
        cards = {}
        for name, fields in self.marked.items():
            marked = [field for field in self.card if field in fields]
            cards[name] = {
                "value": scores[name],
                "detail": " · ".join(f"{field} ✓" if field in fields else field for field in self.card),
                "marked": marked,
            }
        return RulesView(scores=scores, presentation={
            "cards": cards, "bingo_card": list(self.card), "score_label": "Markierte Felder",
            "progress": f"Runde {round_number} von {_ROUNDS}",
            "goal": ("Volle Karte" if self.config.variant is Variant.VOLLE_KARTE else "Eine Reihe") if show_hint else None,
            "goal_label": "Ziel", "wrap_card_detail": True,
            "visit_points": scores[visit.player] - visit.start_score, "can_correct_finished": self.reopen_on_correction,
            "restart_label": "Neues Spiel", "stats_columns": [["Spieler", "name"], ["Markierte Felder", "points"]],
        })


SPEC = ModeSpec(
    rules_version="bingo-v1", name="Dart-Bingo", status="vorschau",
    fields=(ConfigField("variant", "Variante", Variant.REIHE, ((Variant.REIHE, "Reihe"), (Variant.VOLLE_KARTE, "Volle Karte"))),),
    teams=False, bots=False, rules=BingoRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="bingo", summary=("variant",), report_fields=lambda config: config.spec.encode(config.options),
    help_sections=(
        ("Ablauf", "Alle spielen dieselbe 3×3-Karte. Bis zu drei Darts pro Aufnahme markieren Treffer auf der eigenen Karte."),
        ("Bull", "Beide Bull-Felder markieren Bull. Doppelbull markiert zusätzlich von links das erste freie Feld in der Bull-Zeile."),
        ("Spielende", "Reihe: Drei Felder waagrecht, senkrecht oder diagonal. Volle Karte: Alle neun Felder. "
                     "Der Sieg gilt mit der Bestätigung. Nach 15 Runden gewinnt, wer die meisten Felder zuerst erreicht hat."),
    ),
    help_example=("Sind T17, D9 und S1 eine Zeile, gewinnt diese Kombination in der Variante Reihe.",),
    finish_example=FinishExample((("T10", "D5", "S25"),)),
)
