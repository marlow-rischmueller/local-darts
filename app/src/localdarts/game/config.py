"""Konfiguration einer Partie, Teil der Historie jedes Matches."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from .dart import Segment
from .events import FrozenMapping, freeze, thaw

START_SCORES = (301, 501, 701)
MAX_PLAYERS = 4
MAX_TEAMS = 4
MAX_TEAM_SIZE = 2
MAX_TEAM_PLAYERS = MAX_TEAMS * MAX_TEAM_SIZE
BOT_LEVELS = tuple(range(20, 101, 10))
X01_VERSION = "x01-v1"
COUNT_UP_VERSION = "count-up-v1"
DEFAULT_COUNT_UP_ROUNDS = 8
MAX_COUNT_UP_ROUNDS = 20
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
    rules_version: str = X01_VERSION
    profiles: Mapping[str, str | None] | None = None
    bots: Mapping[str, Mapping[str, int]] | None = None
    teams: Sequence[Mapping] | None = None
    rounds: int = DEFAULT_COUNT_UP_ROUNDS

    def __post_init__(self) -> None:
        if self.rules_version not in (X01_VERSION, COUNT_UP_VERSION):
            raise ValueError(f"Unbekannte Spielregeln: {self.rules_version!r}")
        if type(self.rounds) is not int or not 1 <= self.rounds <= MAX_COUNT_UP_ROUNDS:
            raise ValueError(f"Runden müssen zwischen 1 und {MAX_COUNT_UP_ROUNDS} liegen")
        if self.rules_version == COUNT_UP_VERSION and self.bots:
            raise ValueError("Count Up unterstützt keine Bots")
        limit = MAX_PLAYERS if self.teams is None else MAX_TEAM_PLAYERS
        if not 1 <= len(self.players) <= limit:
            raise ValueError(f"1 bis {limit} Spieler erforderlich")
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
        if self.teams is not None:
            self._validate_teams()
            object.__setattr__(self, "teams", freeze(self.teams))

    def _validate_teams(self) -> None:
        teams = self.teams
        if not isinstance(teams, (list, tuple)) or not 2 <= len(teams) <= MAX_TEAMS:
            raise ValueError(f"2 bis {MAX_TEAMS} Teams erforderlich")
        names = set()
        members = []
        for team in teams:
            if not isinstance(team, Mapping) or team.keys() != {"name", "players"}:
                raise ValueError("Team benötigt Name und Spielerliste")
            name, players = team["name"], team["players"]
            if not isinstance(name, str) or not name.strip() or name in names:
                raise ValueError("Teamnamen müssen eindeutig sein")
            if (not isinstance(players, (list, tuple)) or not 1 <= len(players) <= MAX_TEAM_SIZE
                    or any(not isinstance(player, str) for player in players)):
                raise ValueError(f"1 bis {MAX_TEAM_SIZE} Spieler je Team erforderlich")
            names.add(name)
            members.extend(players)
        if len(members) != len(self.players) or set(members) != set(self.players):
            raise ValueError("Jeder Spieler muss genau einem Team angehören")

    @property
    def team_names(self) -> tuple[str, ...]:
        return self.players if self.teams is None else tuple(team["name"] for team in self.teams)

    def team_for(self, player: str) -> str:
        if self.teams is None:
            return player
        return next(team["name"] for team in self.teams if player in team["players"])

    def player_at(self, turn: int, leg_start: int = 0) -> str:
        if self.teams is None:
            return self.players[turn % len(self.players)]
        # Startteam rotiert je Leg; innerhalb des Teams beginnt jedes Leg mit dem ersten Spieler.
        round_index = (turn - leg_start) // len(self.teams)
        members = self.teams[turn % len(self.teams)]["players"]
        return members[round_index % len(members)]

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
        if self.teams is not None:
            data["teams"] = thaw(self.teams)
        if self.rules_version == COUNT_UP_VERSION:
            data["rounds"] = self.rounds
        return data

    @classmethod
    def from_data(cls, data: Mapping, *, validate_players: bool = False) -> "MatchConfig":
        values = dict(data)
        players = values["players"]
        if "profiles" in values and values["profiles"] is None:
            raise ValueError("Profilzuordnung muss ein Objekt sein")
        if "bots" in values and values["bots"] is None:
            raise ValueError("Bot-Zuordnung muss ein Objekt sein")
        if "teams" in values and values["teams"] is None:
            raise ValueError("Teams müssen eine Liste sein")
        # Neue Startereignisse brauchen eine Spielerliste. Altdaten behalten ihre bisherige Dekodierung.
        if (validate_players or values.keys() & {"profiles", "bots", "teams"}) and (
            not isinstance(players, (tuple, list)) or any(not isinstance(name, str) for name in players)
        ):
            raise ValueError("Spielerliste muss Spielernamen enthalten")
        values["players"] = tuple(players)
        values["in_rule"] = InRule[data["in_rule"]]
        values["out_rule"] = OutRule[data["out_rule"]]
        return cls(**values)
