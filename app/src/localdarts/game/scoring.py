"""X01-Wertung: rechnet aufgezeichnete Visits in Wurfreihenfolge neu durch.

Leg-Grenzen stammen aus `Visit.won`, also aus dem, was tatsächlich finalisiert wurde.
Ob eine Korrektur dazu noch passt, entscheidet `GameState`.
"""

from copy import copy
from dataclasses import dataclass, field, replace

from .config import MatchConfig, OutRule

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


class Scoreboard:
    """Spielstand beim Durchlaufen der Visits."""

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.scores = dict.fromkeys(config.players, config.start_score)
        self.in_open = dict.fromkeys(config.players, False)
        self.legs = dict.fromkeys(config.players, 0)
        self.sets = dict.fromkeys(config.players, 0)
        self.leg_number = 1
        self.set_number = 1
        self.legs_played = 0
        self.turn = 0
        self.winner: str | None = None

    def copy(self) -> "Scoreboard":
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
        players = self.config.players
        return players[self.turn % len(players)]

    def play(self, visit: Visit) -> None:
        """Wertet alle Darts des Visits; Rest und In-Status gelten danach vorläufig."""
        player = visit.player
        start_rest, start_open = self.scores[player], self.in_open[player]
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

        self.scores[player], self.in_open[player] = rest, opened

    def close(self, visit: Visit) -> None:
        """Übernimmt einen finalisierten Visit: Leg-Sieg oder nächster Spieler."""
        if visit.won:
            self._win_leg(visit.player)
        else:
            self.turn += 1

    def _is_dead_rest(self, left: int) -> bool:
        needs_field = self.config.out_rule is not OutRule.STRAIGHT
        return left <= 0 or (left == 1 and needs_field)

    def _win_leg(self, player: str) -> None:
        self.legs[player] += 1
        self.legs_played += 1
        if self.legs[player] < self.config.legs_to_win_set:
            self.leg_number += 1
        else:
            self.sets[player] += 1
            if self.sets[player] >= self.config.sets_to_win_match:
                self.winner = player
                return
            self.legs = dict.fromkeys(self.config.players, 0)
            self.leg_number = 1
            self.set_number += 1
        self.scores = dict.fromkeys(self.config.players, self.config.start_score)
        self.in_open = dict.fromkeys(self.config.players, False)
        self.turn = self.legs_played  # feste Startfolge, unabhängig vom Sieger
