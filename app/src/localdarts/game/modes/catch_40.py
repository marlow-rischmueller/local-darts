"""Catch 40 mit fortlaufenden Checkout-Zielen und Punkten nach Dartzahl."""

from __future__ import annotations

from typing import Self, TYPE_CHECKING

from .base import FinishExample, ModeSpec, RulesView, Visit, counted_darts
from .checkout_training import FINISH_170, CheckoutTrainingRules, match_statistics as checkout_statistics

if TYPE_CHECKING:
    from ..config import MatchConfig


FIRST_TARGET = 61
LAST_TARGET = 100
TARGET_COUNT = LAST_TARGET - FIRST_TARGET + 1


def _starting_score(_match_id: str, attempt: int, _previous: int, _success: bool) -> int:
    return min(FIRST_TARGET + attempt - 1, LAST_TARGET)


class Catch40Rules(CheckoutTrainingRules):
    def __init__(self, config: MatchConfig) -> None:
        from ..config import MatchConfig

        # Der gemeinsame Checkout-Werter benötigt intern die Anzahl der Versuche.
        checkout = MatchConfig(config.match_id, config.players, rules_version=FINISH_170.rules_version,
                               attempts=TARGET_COUNT)
        super().__init__(checkout, starting_score=_starting_score, max_visits=2)
        self.points = dict.fromkeys(config.players, 0)
        self.first_visit_darts = dict.fromkeys(config.players, 0)

    def copy(self) -> Self:
        rules = super().copy()
        rules.points = self.points.copy()
        rules.first_visit_darts = self.first_visit_darts.copy()
        return rules

    @property
    def scores(self) -> dict[str, int]:
        return self.points.copy()

    def _checkout_points(self, visit: Visit) -> int:
        if self.rest != 0 or self.active_attempt.completed == TARGET_COUNT:
            return 0
        darts = self.first_visit_darts[visit.player] + len(counted_darts(visit))
        return max(1, 5 - darts)

    def close(self, visit: Visit) -> None:
        player = visit.player
        self.points[player] += self._checkout_points(visit)
        super().close(visit)
        self.first_visit_darts[player] = len(counted_darts(visit)) if self.attempts[player].visits else 0

    def _card(self, name: str, visit: Visit) -> dict:
        attempt = self.attempts[name]
        rest = self.rest if name == visit.player and not visit.closed else attempt.rest
        detail = ("Alle Ziele gespielt" if attempt.completed == TARGET_COUNT else
                  f"Ziel {attempt.target} · Rest {rest}")
        return {"value": self.points[name], "detail": detail}

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        checkout = super().view(visit, show_hint=show_hint)
        presentation = checkout.presentation
        attempt = self.active_attempt
        progress = f"Ziel {attempt.target}"
        if attempt.completed < TARGET_COUNT:
            progress += f" · Aufnahme {attempt.visits + 1} von {self.max_visits}"
        presentation.update(
            progress=progress,
            score_label="Punkte",
            stats_columns=[["Spieler", "name"], ["Punkte", "points"], ["Ziele gespielt", "attempts"],
                           ["Checkouts", "successes"]],
        )
        if presentation["turn_instruction"]:
            presentation["turn_instruction"] = "Alle Ziele gespielt. Mit „Nächster Spieler“ weitergeben."
        provisional = presentation["provisional"]
        if provisional and provisional["kind"] == "TRAINING_CHECKOUT":
            provisional["text"] = f"Checkout gelungen · {self._checkout_points(visit)} Punkte"
        return checkout


def match_statistics(state, **options) -> dict:
    stats = checkout_statistics(state, **options)
    for name, points in state.scoreboard.scores.items():
        stats["match"][name]["points"] = points
    return stats


SPEC = ModeSpec(
    rules_version="catch-40-v1", name="Catch 40", status="freigegeben",
    fields=(), teams=False, bots=False, rules=Catch40Rules, statistics=match_statistics,
    statistics_rows=FINISH_170.statistics_rows, form_id="catch-40", summary=(),
    help_sections=(
        ("Ablauf", "Jeder spielt die Ziele 61 bis 100 der Reihe nach mit bis zu zwei Aufnahmen je Ziel."),
        ("Double Out", "Nur exakt null mit Double oder innerem Bull ist ein Checkout. "
                       "Rest 1, ein negativer Rest oder null ohne Double beendet das Ziel als Bust."),
        ("Punkte", "Ein Checkout mit 2, 3 oder 4–6 gewerteten Darts zählt 3, 2 oder 1 Punkt. "
                   "Nach Ziel 100 gewinnt die höchste Summe."),
    ),
    help_example=("T17 und D5 checken 61 mit zwei Darts und ergeben 3 Punkte. T20 lässt Rest 1 und ergibt 0 Punkte.",),
    finish_example=FinishExample((("T17", "D5"),) + ((),) * (4 * TARGET_COUNT - 2) + (("MISS",),), correction="S1"),
)
