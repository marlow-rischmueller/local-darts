"""Konfiguration einer X01-Partie, Teil der Historie jedes Matches."""

from dataclasses import dataclass
from enum import Enum

from .dart import Segment

START_SCORES = (301, 501, 701)
MAX_PLAYERS = 4


class _FieldRule(Enum):
    """Gemeinsame Feldprüfung: Straight jedes punktende Feld, Double, Master Double oder Triple."""

    def accepts(self, segment: Segment) -> bool:
        if self.name == "DOUBLE":
            return segment.multiplier == 2
        if self.name == "MASTER":
            return segment.multiplier >= 2
        return segment.multiplier >= 1


class InRule(_FieldRule):
    STRAIGHT = "STRAIGHT"
    DOUBLE = "DOUBLE"
    MASTER = "MASTER"


class OutRule(_FieldRule):
    STRAIGHT = "STRAIGHT"
    DOUBLE = "DOUBLE"
    MASTER = "MASTER"


@dataclass(frozen=True)
class MatchConfig:
    match_id: str
    players: tuple[str, ...]
    start_score: int = 501
    in_rule: InRule = InRule.STRAIGHT
    out_rule: OutRule = OutRule.DOUBLE
    legs_to_win_set: int = 1
    sets_to_win_match: int = 1
    rules_version: str = "x01-v1"

    def __post_init__(self) -> None:
        if not 1 <= len(self.players) <= MAX_PLAYERS:
            raise ValueError(f"1 bis {MAX_PLAYERS} Spieler erforderlich")
        if len(set(self.players)) != len(self.players):
            raise ValueError("Spielernamen müssen eindeutig sein")
        if self.start_score not in START_SCORES:
            raise ValueError(f"Startwert muss in {START_SCORES} liegen")
        if self.legs_to_win_set < 1 or self.sets_to_win_match < 1:
            raise ValueError("Leg- und Set-Ziel müssen positiv sein")

    def to_data(self) -> dict:
        return {
            "match_id": self.match_id,
            "players": list(self.players),
            "start_score": self.start_score,
            "in_rule": self.in_rule.name,
            "out_rule": self.out_rule.name,
            "legs_to_win_set": self.legs_to_win_set,
            "sets_to_win_match": self.sets_to_win_match,
            "rules_version": self.rules_version,
        }

    @classmethod
    def from_data(cls, data: dict) -> "MatchConfig":
        values = dict(data)
        values["players"] = tuple(data["players"])
        values["in_rule"] = InRule[data["in_rule"]]
        values["out_rule"] = OutRule[data["out_rule"]]
        return cls(**values)
