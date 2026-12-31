"""Konfiguration einer Partie, Teil der Historie jedes Matches."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .dart import parse_segment
from .events import FrozenMapping, freeze, thaw
from .modes.base import MAX_PLAYERS, ModeSpec, SLOTS_PER_VISIT
from .modes.registry import DEFAULT_MODE, mode_for
from .modes.x01 import IN_RULE_FIELD, OUT_RULE_FIELD, START_SCORE_FIELD, START_SCORES, InRule, OutRule

MAX_BOT_PLAYERS = 4  # Partien mit Bot oder Ghost behalten ihre bisherige Grenze.
MAX_TEAMS = 4
MAX_TEAM_SIZE = 2
MAX_TEAM_PLAYERS = MAX_TEAMS * MAX_TEAM_SIZE
BOT_LEVELS = tuple(range(20, 101, 10))
MAX_GHOST_LEGS = 5
MAX_GHOST_DARTS_PER_LEG = 60
MAX_GHOST_VISITS_PER_LEG = 60
PROFILE_ID_PATTERN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_PROFILE_UUID = re.compile(PROFILE_ID_PATTERN)
X01_RULE_OVERRIDES = {"in_rules": IN_RULE_FIELD, "out_rules": OUT_RULE_FIELD}


def lineup_limit(spec: ModeSpec, bots: bool = False) -> int:
    """Höchstzahl Spieler ohne Teams; Server und Spielkern prüfen identisch."""
    limit = min(spec.max_players, MAX_PLAYERS)
    return min(limit, MAX_BOT_PLAYERS) if bots else limit


def is_profile_id(value: object) -> bool:
    return isinstance(value, str) and _PROFILE_UUID.fullmatch(value) is not None


def validate_start_scores(version: str, values, count: int) -> tuple[int, ...]:
    if version != DEFAULT_MODE or not isinstance(values, (list, tuple)) or len(values) != count:
        raise ValueError("Handicap benötigt in X01 einen Startwert je Spieler oder Team")
    return tuple(START_SCORE_FIELD.value(value) for value in values)


def validate_rule_overrides(version: str, field, values, count: int) -> tuple[InRule | OutRule, ...]:
    if version != DEFAULT_MODE or not isinstance(values, (list, tuple)) or len(values) != count:
        raise ValueError(f"{field.label} benötigt in X01 eine Regel je Spieler oder Team")
    return tuple(field.value(value) for value in values)


def reject_unfinishable_start(options: Mapping, starts) -> None:
    """Startwert 3 ist mit Double/Master-In und Double/Master-Out nie beendbar (Paket X): jeder Eingangswurf (D1 bzw. D1/T1)
    lässt 1 oder 0 ohne gültigen Abschluss. Einzige Ausnahme Master/Master (T1 beendet). Durchgerechnet für 2–199: nur 3."""
    in_rule, out_rule = (getattr(options[key], "value", options[key]) for key in ("in_rule", "out_rule"))
    closed = {"DOUBLE", "MASTER"}
    if 3 in starts and in_rule in closed and out_rule in closed and not in_rule == out_rule == "MASTER":
        raise ValueError("Startwert 3 ist mit diesem Ein- und Ausgang nicht beendbar")


def _validate_ghost(bot: Mapping) -> None:
    limit, legs = bot["limit"], bot["legs"]
    if (not is_profile_id(bot["profile_id"]) or type(limit) is not int
            or not isinstance(legs, (list, tuple)) or not 1 <= len(legs) <= limit <= MAX_GHOST_LEGS):
        raise ValueError("Ungültige Ghost-Quelle")
    for leg in legs:
        if (not isinstance(leg, Mapping) or leg.keys() != {"match_id", "leg", "visits"}
                or not isinstance(leg["match_id"], str) or not leg["match_id"]
                or type(leg["leg"]) is not int or leg["leg"] < 1):
            raise ValueError("Ungültige Herkunft des Ghost-Legs")
        visits = leg["visits"]
        if not isinstance(visits, (list, tuple)) or not 1 <= len(visits) <= MAX_GHOST_VISITS_PER_LEG or not visits[-1]:
            raise ValueError("Ghost benötigt ein vollständiges Quell-Leg")
        for visit in visits:
            if (not isinstance(visit, (list, tuple)) or len(visit) > SLOTS_PER_VISIT
                    or any(not isinstance(code, str) for code in visit)):
                raise ValueError("Ungültige Aufnahme im Ghost-Leg")
            for code in visit:
                parse_segment(code)
        if sum(map(len, visits)) > MAX_GHOST_DARTS_PER_LEG:
            raise ValueError("Zu viele Darts im Ghost-Leg")


@dataclass(frozen=True, init=False)
class MatchConfig:
    match_id: str
    players: tuple[str, ...]
    rules_version: str
    profiles: Mapping[str, str | None] | None
    bots: Mapping[str, Mapping] | None
    teams: Sequence[Mapping] | None
    options: Mapping
    start_scores: tuple[int, ...] | None
    in_rules: tuple[InRule, ...] | None
    out_rules: tuple[OutRule, ...] | None

    def __init__(self, match_id, players, *, rules_version=DEFAULT_MODE,
                 profiles=None, bots=None, teams=None, options=None, start_scores=None,
                 in_rules=None, out_rules=None, **fields):
        spec = mode_for(rules_version)
        if bots and not spec.bots:
            raise ValueError(f"{spec.name} unterstützt keine Bots")
        if teams is not None and not spec.teams:
            raise ValueError(f"{spec.name} unterstützt keine Teams")
        object.__setattr__(self, "match_id", match_id)
        object.__setattr__(self, "players", players)
        object.__setattr__(self, "rules_version", rules_version)
        object.__setattr__(self, "options", FrozenMapping(spec.validate(dict(options or {}) | fields)))
        object.__setattr__(self, "profiles", profiles)
        object.__setattr__(self, "bots", bots)
        object.__setattr__(self, "teams", teams)
        self._validate_lineup()
        object.__setattr__(self, "start_scores", None if start_scores is None else
                           validate_start_scores(rules_version, start_scores, len(self.team_names)))
        count = len(self.team_names)
        object.__setattr__(self, "in_rules", None if in_rules is None else
                           validate_rule_overrides(rules_version, IN_RULE_FIELD, in_rules, count))
        object.__setattr__(self, "out_rules", None if out_rules is None else
                           validate_rule_overrides(rules_version, OUT_RULE_FIELD, out_rules, count))
        if rules_version == DEFAULT_MODE:
            self._validate_x01_starts()

    def _validate_x01_starts(self) -> None:
        if self.in_rules is None and self.out_rules is None:
            reject_unfinishable_start(self.options, self.start_scores or (self.start_score,))
            return
        ghost_teams = {self.team_for(name) for name, bot in (self.bots or {}).items() if "legs" in bot}
        for team, start in self.x01_start_by_team.items():
            in_rule, out_rule = self.x01_rules_for_team(team)
            if team in ghost_teams and (in_rule, out_rule) != (self.in_rule, self.out_rule):
                raise ValueError("Für Ghosts gelten die Ein- und Ausgangsregeln des Spiels")
            reject_unfinishable_start({"in_rule": in_rule, "out_rule": out_rule}, (start,))

    @property
    def spec(self) -> ModeSpec:
        return mode_for(self.rules_version)

    def __getattr__(self, name):
        # Bestehende Aufrufer lesen Regeloptionen als Attribute.
        options = object.__getattribute__(self, "options")
        try:
            return options[name]
        except KeyError:
            raise AttributeError(name) from None

    def _validate_lineup(self) -> None:
        limit = MAX_TEAM_PLAYERS if self.teams is not None else lineup_limit(self.spec, bool(self.bots))
        if not 1 <= len(self.players) <= limit:
            raise ValueError(f"1 bis {limit} Spieler erforderlich")
        if len(set(self.players)) != len(self.players):
            raise ValueError("Spielernamen müssen eindeutig sein")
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
                if isinstance(bot, Mapping) and bot.keys() == {"profile_id", "limit", "legs"}:
                    if self.rules_version != DEFAULT_MODE:
                        raise ValueError("Ghosts werden nur in X01 unterstützt")
                    _validate_ghost(bot)
                    continue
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

    @property
    def x01_start_by_team(self) -> dict[str, int]:
        if self.start_scores is None:
            return dict.fromkeys(self.team_names, self.start_score)
        return dict(zip(self.team_names, self.start_scores, strict=True))

    def x01_rules_for_team(self, team: str) -> tuple[InRule, OutRule]:
        if self.in_rules is None and self.out_rules is None:
            return self.in_rule, self.out_rule
        index = self.team_names.index(team)
        return (self.in_rule if self.in_rules is None else self.in_rules[index],
                self.out_rule if self.out_rules is None else self.out_rules[index])

    def x01_rule_overrides(self) -> dict[str, dict[str, str]]:
        overrides = {}
        for name, field in X01_RULE_OVERRIDES.items():
            if (rules := getattr(self, name)) is not None:
                common = self.options[field.name]
                by_team = {team: rule.name for team, rule in zip(self.team_names, rules, strict=True) if rule != common}
                if by_team:
                    overrides[name] = by_team
        return overrides

    def player_at(self, turn: int, order_start: int = 0) -> str:
        if self.teams is None:
            return self.players[turn % len(self.players)]
        round_index = (turn - order_start) // len(self.teams)
        members = self.teams[turn % len(self.teams)]["players"]
        return members[round_index % len(members)]

    def to_data(self) -> dict:
        data = {
            "match_id": self.match_id,
            "players": list(self.players),
            **self.spec.encode(self.options),
            "rules_version": self.rules_version,
        }
        if self.profiles is not None:
            data["profiles"] = dict(self.profiles)
        if self.bots is not None:
            data["bots"] = thaw(self.bots)
        if self.teams is not None:
            data["teams"] = thaw(self.teams)
        if self.start_scores is not None:
            data["start_scores"] = list(self.start_scores)
        for name in X01_RULE_OVERRIDES:
            if (rules := getattr(self, name)) is not None:
                data[name] = [rule.name for rule in rules]
        return data

    @classmethod
    def from_data(cls, data: Mapping, *, validate_players: bool = False) -> "MatchConfig":
        values = dict(data)
        spec = mode_for(values.get("rules_version", DEFAULT_MODE))
        if spec.rules_version == "streuung-vermessen-v1":
            # Vor Einführung des Zielwechsels wurden alle Aufnahmen je Ziel am Stück gespielt.
            values.setdefault("alternate_targets", 0)
        for key in spec.required_event_fields:
            if key not in values:
                raise ValueError(f"Regelfeld fehlt: {key}")
        if spec.accept_legacy_default_fields:
            for key in mode_for(DEFAULT_MODE).defaults().keys() - spec.defaults().keys():
                values.pop(key, None)
        players = values["players"]
        if "profiles" in values and values["profiles"] is None:
            raise ValueError("Profilzuordnung muss ein Objekt sein")
        if "bots" in values and values["bots"] is None:
            raise ValueError("Bot-Zuordnung muss ein Objekt sein")
        if "teams" in values and values["teams"] is None:
            raise ValueError("Teams müssen eine Liste sein")
        if "start_scores" in values and values["start_scores"] is None:
            raise ValueError("Handicap muss eine Liste sein")
        if any(name in values and values[name] is None for name in X01_RULE_OVERRIDES):
            raise ValueError("Ein- und Ausgangsregeln je Spieler oder Team müssen Listen sein")
        # Neue Startereignisse brauchen eine Spielerliste. Altdaten behalten ihre bisherige Dekodierung.
        if (validate_players or values.keys() & {"profiles", "bots", "teams", "start_scores", *X01_RULE_OVERRIDES}) and (
            not isinstance(players, (tuple, list)) or any(not isinstance(name, str) for name in players)
        ):
            raise ValueError("Spielerliste muss Spielernamen enthalten")
        values["players"] = tuple(players)
        if "options" in values:
            raise ValueError("Regelfelder müssen einzeln angegeben werden")
        return cls(**values)
