"""Gemeinsame Aufnahme- und Versuchswertung für die drei Checkout-Trainings."""

from __future__ import annotations

from collections.abc import Callable
from copy import copy
from dataclasses import dataclass, replace
from functools import partial
from hashlib import sha256
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, ModeSpec, RulesView, SLOTS_PER_VISIT, STATS_VERSION, Visit
from .x01 import OutRule, checkout_hint

if TYPE_CHECKING:
    from ..config import MatchConfig


_BOGEYS = {159, 162, 163, 165, 166, 168, 169}
_RANDOM_TARGETS = tuple(value for value in range(2, 171) if value not in _BOGEYS)


def _random_target(match_seed: str, attempt: int, _previous: int, _success: bool) -> int:
    digest = sha256(f"{attempt}:{match_seed}".encode("utf-8")).digest()
    return _RANDOM_TARGETS[int.from_bytes(digest[:8], "big") % len(_RANDOM_TARGETS)]


def _target_121(_seed: str, _attempt: int, previous: int, success: bool) -> int:
    return previous + 1 if success else 121


def _target_170(_seed: str, _attempt: int, _previous: int, _success: bool) -> int:
    return 170


@dataclass(frozen=True)
class _Attempt:
    target: int
    rest: int
    completed: int = 0
    visits: int = 0
    successes: int = 0
    best: int = 0

    @property
    def rate(self) -> float | None:
        return 100 * self.successes / self.completed if self.completed else None


class CheckoutTrainingRules:
    reopen_on_correction = True

    def __init__(
        self, config: MatchConfig, *,
        starting_score: Callable[[str, int, int, bool], int], max_visits: int, rank_by_best: bool = False,
    ) -> None:
        self.config = config
        self.starting_score = starting_score
        self.max_visits = max_visits
        self.rank_by_best = rank_by_best
        # Die Match-ID ist bereits im Startereignis gespeichert; die API erzeugt sie standardmäßig zufällig.
        first = starting_score(config.match_id, 1, 0, False)
        self.attempts = dict.fromkeys(config.players, _Attempt(first, first))
        self.active_attempt = self.attempts[config.players[0]]
        self.rest = first
        self.bust = False
        self.turn = 0
        self.finished = False

    def copy(self) -> Self:
        rules = copy(self)
        rules.attempts = self.attempts.copy()
        return rules

    @property
    def scores(self) -> dict[str, int]:
        return {name: attempt.best if self.rank_by_best else attempt.successes
                for name, attempt in self.attempts.items()}

    @property
    def winner(self) -> str | None:
        if not self.finished:
            return None
        scores = self.scores
        highest = max(scores.values())
        leaders = [name for name, points in scores.items() if points == highest]
        return leaders[0] if len(leaders) == 1 else None

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    def play(self, visit: Visit) -> None:
        attempt = self.active_attempt = self.attempts[visit.player]
        inactive = attempt.completed == self.config.attempts
        visit.start_score = rest = 0 if inactive else attempt.rest
        # Auch eine nach Korrektur überzählige offene Aufnahme bleibt bis zur Bestätigung erhalten.
        self.finished = False
        self.bust = False
        # Ein Checkout beendet den Versuch. goal_reached ist für spielstandsändernde
        # Abschlüsse reserviert, die der Kern bei Korrekturen mit Folgevisits abgleicht.
        visit.stopped = inactive
        slot = 0
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            voided = visit.stopped and not dart.removed
            effect = 0
            if not (dart.removed or voided):
                left = rest - dart.segment.points
                success = left == 0 and OutRule.DOUBLE.accepts(dart.segment)
                self.bust = not success and left <= 1
                visit.stopped = success or self.bust
                rest = visit.start_score if self.bust else left
                effect = 0 if self.bust else dart.segment.points
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=rest, effect=effect, voided=voided,
            )
        self.rest = rest

    def close(self, visit: Visit) -> None:
        attempt = self.active_attempt
        if attempt.completed < self.config.attempts:
            visits = attempt.visits + 1
            success = self.rest == 0
            if success or self.bust or visits == self.max_visits:
                completed = attempt.completed + 1
                target = self.starting_score(self.config.match_id, completed + 1, attempt.target, success)
                updated = _Attempt(target, target, completed=completed, successes=attempt.successes + int(success),
                                   best=max(attempt.best, attempt.target) if success else attempt.best)
            else:
                updated = replace(attempt, rest=self.rest, visits=visits)
            self.attempts[visit.player] = updated
        # Die feste Reihenfolge hält alle vorhandenen Aufnahmen beim ursprünglichen Spieler.
        self.turn += 1
        self.finished = all(attempt.completed == self.config.attempts for attempt in self.attempts.values())

    def _card(self, name: str, visit: Visit) -> dict:
        attempt = self.attempts[name]
        inactive = attempt.completed == self.config.attempts
        score = attempt.best if self.rank_by_best else attempt.successes
        if self.rank_by_best:
            detail = f"Bestes Finish {attempt.best or '–'} · {attempt.completed} von {self.config.attempts} Versuchen"
        else:
            detail = f"{attempt.successes} von {attempt.completed} Versuchen"
            if attempt.rate is not None:
                detail += f" · {attempt.rate:.1f} %".replace(".", ",")
        rest = self.rest if name == visit.player and not visit.closed else attempt.rest
        return {"value": score if self.finished or inactive else rest, "detail": detail}

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        attempt = self.active_attempt
        inactive = attempt.completed == self.config.attempts
        left = SLOTS_PER_VISIT - sum(not dart.removed for dart in visit.darts)
        hint, provisional = None, None
        if show_hint and not inactive and not visit.closed:
            if self.bust:
                provisional = {"kind": "BUST", "text": "Überworfen – Versuch gescheitert"}
            elif self.rest == 0:
                provisional = {"kind": "TRAINING_CHECKOUT", "text": "Checkout gelungen"}
            elif left == 0 and attempt.visits + 1 == self.max_visits:
                provisional = {"kind": "VERSUCH_GESCHEITERT", "text": "Versuch gescheitert"}
            else:
                hint = checkout_hint(self.rest, left, OutRule.DOUBLE)

        progress = f"Versuch {min(attempt.completed + 1, self.config.attempts)} von {self.config.attempts}"
        if self.max_visits > 1 and not inactive:
            progress += f" · Aufnahme {attempt.visits + 1} von {self.max_visits}"
        return RulesView(
            scores=self.scores,
            presentation={
                "cards": {name: self._card(name, visit) for name in self.attempts},
                "goal": list(hint) if hint else None,
                "goal_label": "Checkout",
                "progress": progress,
                "provisional": provisional,
                "turn_instruction": "Alle Versuche gespielt. Mit „Nächster Spieler“ weitergeben."
                if show_hint and inactive else None,
                "visit_points": visit.start_score - self.rest,
                "can_correct_finished": self.reopen_on_correction,
                "draw_label": "Unentschieden",
                "restart_label": "Neues Spiel",
                "stats_columns": [
                    ["Spieler", "name"], ["Versuche", "attempts"], ["Erfolge", "successes"], ["Quote (%)", "success_rate"],
                    *([["Bestes Finish", "best"]] if self.rank_by_best else []),
                ],
            },
        )


def match_statistics(state, **_options) -> dict:
    rules = state.scoreboard
    players = {}
    for name, attempt in rules.attempts.items():
        row = {"attempts": attempt.completed, "successes": attempt.successes,
               "success_rate": round(attempt.rate, 2) if attempt.rate is not None else None}
        if rules.rank_by_best:
            row["best"] = attempt.best
        players[name] = row
    return {"stats_version": STATS_VERSION, "match_id": state.config.match_id,
            "players": list(state.config.players), "match": players, "legs": []}


def statistics_rows(stats: dict):
    columns = tuple(next(iter(stats["match"].values())))
    yield ("player", *columns)
    for name, row in stats["match"].items():
        yield (name, *(row[column] for column in columns))


_FIELDS = (ConfigField("attempts", "Versuche je Spieler", 10, minimum=1, maximum=50),)
_DOUBLE_OUT = (
    "Exakt null mit einem Double oder dem inneren Bull beendet den Versuch erfolgreich. "
    "Rest 1, ein negativer Rest oder null ohne Double beendet ihn als Fehlversuch."
)

CHECKOUT_121 = ModeSpec(
    rules_version="checkout-121-v1", name="121 Checkout", status="freigegeben",
    fields=_FIELDS, teams=False, bots=False,
    rules=partial(CheckoutTrainingRules, starting_score=_target_121, max_visits=3, rank_by_best=True),
    statistics=match_statistics, statistics_rows=statistics_rows, form_id="checkout-121", summary=("attempts",),
    help_sections=(
        ("Ablauf", "Alle beginnen bei 121. Je Versuch sind bis zu drei eigene Aufnahmen erlaubt. "
                   "Nach Erfolg steigt das Startziel um eins, nach Misserfolg beginnt der nächste Versuch bei 121."),
        ("Double Out", _DOUBLE_OUT),
        ("Spielende", "Nach {attempts} Versuchen je Spieler gewinnt das höchste erfolgreich abgeschlossene Ziel."),
    ),
    help_example=("T20, T11, D14 schließt 121 ab. Der nächste Versuch startet bei 122.",),
    finish_example=FinishExample((("T20", "T11", "D14"),) + ((),) * 58 + (("MISS",),), correction="S1"),
)

RANDOM_CHECKOUT = ModeSpec(
    rules_version="random-checkout-v1", name="Random Checkout", status="freigegeben",
    fields=_FIELDS, teams=False, bots=False,
    rules=partial(CheckoutTrainingRules, starting_score=_random_target, max_visits=1),
    statistics=match_statistics, statistics_rows=statistics_rows, form_id="random-checkout", summary=("attempts",),
    help_sections=(
        ("Ablauf", "Je Versuch bekommen alle denselben zufälligen, mit drei Darts lösbaren Rest von 2 bis 170. "
                   "Jeder hat eine Aufnahme."),
        ("Double Out", _DOUBLE_OUT),
        ("Spielende", "Nach {attempts} Versuchen je Spieler gewinnt die höchste Erfolgsquote."),
    ),
    help_example=("Bei Rest 120 schließt T20, S20, D20 den Versuch erfolgreich ab.",),
    finish_example=FinishExample(((),) * 19 + (("MISS",),), winner=None, correction="S1"),
)

FINISH_170 = ModeSpec(
    rules_version="finish-170-v1", name="170er-Finish", status="freigegeben",
    fields=_FIELDS, teams=False, bots=False,
    rules=partial(CheckoutTrainingRules, starting_score=_target_170, max_visits=1),
    statistics=match_statistics, statistics_rows=statistics_rows, form_id="finish-170", summary=("attempts",),
    help_sections=(
        ("Ablauf", "Jeder Versuch beginnt bei 170 und dauert eine Aufnahme."),
        ("Double Out", _DOUBLE_OUT),
        ("Spielende", "Nach {attempts} Versuchen je Spieler gewinnt die höchste Erfolgsquote."),
    ),
    help_example=("T20, T20, Bull ergibt einen Erfolg. Mit äußerem Bull bleiben 25 Rest und der Versuch scheitert.",),
    finish_example=FinishExample((("T20", "T20", "D25"),) + ((),) * 18 + (("MISS",),), correction="S1"),
)
