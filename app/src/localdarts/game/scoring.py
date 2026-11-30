"""Spielt die aufgezeichneten Visits nach den Regeln des gewählten Modus durch.

Leg-Grenzen stammen aus `Visit.won`, also aus dem, was tatsächlich finalisiert wurde.
Ob eine Korrektur dazu noch passt, entscheidet `GameState`.
"""

from copy import copy
from dataclasses import dataclass, field, replace
from itertools import zip_longest
from typing import Protocol, Self

from .checkout_hint import checkout_hint
from .config import COUNT_UP_VERSION, X01_VERSION, MatchConfig, OutRule

SLOTS_PER_VISIT = 3


@dataclass
class Visit:
    visit_id: str
    player: str
    darts: list = field(default_factory=list)  # DartView in Wurfreihenfolge
    closed: bool = False
    won: bool = False
    start_score: int = 0
    checkout: bool = False
    bust: bool = False


@dataclass(frozen=True)
class RulesView:
    scores: dict[str, int]
    in_open: bool = False
    legs: dict[str, int] = field(default_factory=dict)
    sets: dict[str, int] = field(default_factory=dict)
    leg_number: int | None = None
    set_number: int | None = None
    out_rule: OutRule | None = None
    checkout_hint: tuple[str, ...] | None = None
    round_number: int | None = None
    rounds: int | None = None


class Rules(Protocol):
    @property
    def finished(self) -> bool: ...

    @property
    def winner(self) -> str | None: ...

    @property
    def current_player(self) -> str: ...

    @property
    def reopen_on_correction(self) -> bool: ...

    def copy(self) -> Self: ...
    def play(self, visit: Visit) -> None: ...
    def close(self, visit: Visit) -> None: ...
    def view(self, visit: Visit, *, show_hint: bool) -> RulesView: ...


class X01Rules:
    """Spielstand beim Durchlaufen der Visits."""

    reopen_on_correction = False

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.scores = dict.fromkeys(config.team_names, config.start_score)
        self.in_open = dict.fromkeys(config.team_names, False)
        self.legs = dict.fromkeys(config.team_names, 0)
        self.sets = dict.fromkeys(config.team_names, 0)
        self.leg_number = 1
        self.set_number = 1
        self.legs_played = 0
        self.turn = 0
        self.winner: str | None = None

    def copy(self) -> Self:
        scoreboard = copy(self)
        scoreboard.scores = self.scores.copy()
        scoreboard.in_open = self.in_open.copy()
        scoreboard.legs = self.legs.copy()
        scoreboard.sets = self.sets.copy()
        return scoreboard

    @property
    def finished(self) -> bool:
        return self.winner is not None

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn, self.legs_played)

    def play(self, visit: Visit) -> None:
        """Wertet alle Darts des Visits; Rest und In-Status gelten danach vorläufig."""
        team = self.config.team_for(visit.player)
        start_rest, start_open = self.scores[team], self.in_open[team]
        rest, opened = start_rest, start_open
        visit.start_score = start_rest
        visit.checkout = visit.bust = False

        slot = 0
        for index, dart in enumerate(visit.darts):
            if dart.removed:
                visit.darts[index] = replace(dart, slot=0, score_after=rest,
                                            bust=False, checkout=False, voided=False)
                continue
            slot += 1
            dart = replace(dart, slot=slot)
            if visit.checkout or visit.bust:
                visit.darts[index] = replace(
                    dart, score_after=rest, bust=False, checkout=False, voided=True
                )
                continue
            opened = opened or self.config.in_rule.accepts(dart.segment)
            left = rest - dart.segment.points if opened else rest
            visit.checkout = left == 0 and self.config.out_rule.accepts(dart.segment)
            visit.bust = not visit.checkout and self._is_dead_rest(left)
            rest = start_rest if visit.bust else left
            if visit.bust:
                opened = start_open
            visit.darts[index] = replace(
                dart, score_after=rest, bust=visit.bust, checkout=visit.checkout, voided=False
            )

        self.scores[team], self.in_open[team] = rest, opened

    def close(self, visit: Visit) -> None:
        """Übernimmt einen finalisierten Visit: Leg-Sieg oder nächster Spieler."""
        if visit.won:
            self._win_leg(self.config.team_for(visit.player))
        else:
            self.turn += 1

    def _is_dead_rest(self, left: int) -> bool:
        needs_field = self.config.out_rule is not OutRule.STRAIGHT
        return left <= 0 or (left == 1 and needs_field)

    def _win_leg(self, team: str) -> None:
        self.legs[team] += 1
        self.legs_played += 1
        if self.legs[team] < self.config.legs_to_win_set:
            self.leg_number += 1
        else:
            self.sets[team] += 1
            if self.sets[team] >= self.config.sets_to_win_match:
                self.winner = team
                return
            self.legs = dict.fromkeys(self.config.team_names, 0)
            self.leg_number = 1
            self.set_number += 1
        self.scores = dict.fromkeys(self.config.team_names, self.config.start_score)
        self.in_open = dict.fromkeys(self.config.team_names, False)
        self.turn = self.legs_played  # feste Startfolge, unabhängig vom Sieger

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        team = self.config.team_for(visit.player)
        opened = self.in_open[team]
        hint = None
        if show_hint and opened and not (visit.closed or visit.bust or visit.checkout):
            left = SLOTS_PER_VISIT - sum(not dart.removed for dart in visit.darts)
            hint = checkout_hint(self.scores[team], left, self.config.out_rule)
        return RulesView(
            scores=dict(self.scores), in_open=opened, legs=dict(self.legs), sets=dict(self.sets),
            leg_number=self.leg_number, set_number=self.set_number, out_rule=self.config.out_rule,
            checkout_hint=hint,
        )


Scoreboard = X01Rules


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
        return RulesView(
            scores=dict(self.scores),
            round_number=min(self.turn // len(self.order) + 1, self.config.rounds),
            rounds=self.config.rounds,
        )


_RULES = {X01_VERSION: X01Rules, COUNT_UP_VERSION: CountUpRules}


def rules_for(config: MatchConfig) -> Rules:
    try:
        factory = _RULES[config.rules_version]
    except KeyError:
        raise ValueError(f"Unbekannte Spielregeln: {config.rules_version!r}") from None
    return factory(config)
