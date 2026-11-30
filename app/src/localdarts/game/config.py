"""Konfiguration einer X01-Partie, Teil der Historie jedes Matches."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from .dart import Segment
from .events import FrozenMapping

START_SCORES = (301, 501, 701)
MAX_PLAYERS = 4
BOT_LEVELS = tuple(range(20, 101, 10))
PROFILE_ID_PATTERN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_PROFILE_UUID = re.compile(PROFILE_ID_PATTERN)


def is_profile_id(value: object) -> bool:
    return isinstance(value, str) and _PROFILE_UUID.fullmatch(value) is not None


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
    profiles: Mapping[str, str | None] | None = None
    bots: Mapping[str, Mapping[str, int]] | None = None

    def __post_init__(self) -> None:
        if not 1 <= len(self.players) <= MAX_PLAYERS:
            raise ValueError(f"1 bis {MAX_PLAYERS} Spieler erforderlich")
        if len(set(self.players)) != len(self.players):
            raise ValueError("Spielernamen müssen eindeutig sein")
        if self.start_score not in START_SCORES:
            raise ValueError(f"Startwert muss in {START_SCORES} liegen")
        if self.legs_to_win_set < 1 or self.sets_to_win_match < 1:
            raise ValueError("Leg- und Set-Ziel müssen positiv sein")
        if self.profiles is not None:
            if not isinstance(self.profiles, Mapping) or self.profiles.keys() != set(self.players):
                raise ValueError("Profilzuordnung muss alle Spieler enthalten")
            ids = [pid for pid in self.profiles.values() if pid is not None]
            if any(not is_profile_id(pid) for pid in ids):
                raise ValueError("Ungültige Profil-ID")
            if len(ids) != len(set(ids)):
                raise ValueError("Ein Profil darf nur einmal pro Match vorkommen")
            object.__setattr__(self, "profiles", FrozenMapping(self.profiles))
        if self.bots is not None:
            if not isinstance(self.bots, Mapping) or not self.bots.keys() <= set(self.players):
                raise ValueError("Bot-Zuordnung enthält unbekannte Spieler")
            for name, bot in self.bots.items():
                if self.profiles and self.profiles[name] is not None:
                    raise ValueError("Bot kann kein Spielerprofil verwenden")
                if not isinstance(bot, Mapping) or bot.keys() != {"level", "seed"}:
                    raise ValueError("Bot benötigt Stufe und Seed")
                if type(bot["level"]) is not int or bot["level"] not in BOT_LEVELS:
                    raise ValueError("Ungültige Bot-Stufe")
                if type(bot["seed"]) is not int or not 0 <= bot["seed"] < 2**64:
                    raise ValueError("Ungültiger Bot-Seed")
            object.__setattr__(self, "bots", FrozenMapping(self.bots))

    def to_data(self) -> dict:
        data = {
            "match_id": self.match_id,
            "players": list(self.players),
            "start_score": self.start_score,
            "in_rule": self.in_rule.name,
            "out_rule": self.out_rule.name,
            "legs_to_win_set": self.legs_to_win_set,
            "sets_to_win_match": self.sets_to_win_match,
            "rules_version": self.rules_version,
        }
        if self.profiles is not None:
            data["profiles"] = dict(self.profiles)
        if self.bots is not None:
            data["bots"] = {name: dict(bot) for name, bot in self.bots.items()}
        return data

    @classmethod
    def from_data(cls, data: Mapping, *, validate_players: bool = False) -> "MatchConfig":
        values = dict(data)
        players = values["players"]
        if "profiles" in values and values["profiles"] is None:
            raise ValueError("Profilzuordnung muss ein Objekt sein")
        if "bots" in values and values["bots"] is None:
            raise ValueError("Bot-Zuordnung muss ein Objekt sein")
        # Neue Startereignisse brauchen eine Spielerliste. Altdaten behalten ihre bisherige Dekodierung.
        if (validate_players or "profiles" in values or "bots" in values) and (
            not isinstance(players, (tuple, list)) or any(not isinstance(name, str) for name in players)
        ):
            raise ValueError("Spielerliste muss Spielernamen enthalten")
        values["players"] = tuple(players)
        values["in_rule"] = InRule[data["in_rule"]]
        values["out_rule"] = OutRule[data["out_rule"]]
        return cls(**values)
