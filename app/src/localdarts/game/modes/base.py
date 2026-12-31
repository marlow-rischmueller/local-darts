"""Gemeinsamer Vertrag für Wertung, Konfiguration und Darstellung."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import ClassVar, Literal, Protocol, Self, TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Source
    from ..config import MatchConfig
    from ..dart import Segment
    from ..state import BoardState, MatchStatus, OperatingMode, VisitPhase

MAX_PLAYERS = 16  # E-139: technische Obergrenze für alle Modi.
SLOTS_PER_VISIT = 3
STATS_VERSION = 3


@dataclass(frozen=True)
class DartView:
    dart_id: str
    slot: int
    visit_id: str
    player: str
    raw_segment: Segment
    segment: Segment
    source: Source
    position: tuple[float, ...] | None
    uncertain: bool
    corrected: bool = False
    score_after: int = 0
    voided: bool = False
    corrected_position: tuple[float, ...] | None = None
    removed: bool = False
    effect: int | str | bool | None = field(default=None, metadata={"omit_none": True})

    wire_fields: ClassVar[tuple[str, ...] | None] = None


@dataclass(frozen=True, kw_only=True)
class MatchView:
    match_id: str
    status: MatchStatus
    revision: int
    rules_version: str
    mode: OperatingMode
    board: BoardState
    armed: bool
    current_player: str
    current_visit_id: str
    phase: VisitPhase
    visit_start_score: int
    darts: tuple[DartView, ...]
    scores: dict[str, int]
    winner: str | None
    warnings: tuple[str, ...]
    conflict_visit_ids: tuple[str, ...] = ()
    visit_phases: dict[str, VisitPhase] = field(default_factory=dict)
    profiles: dict[str, str | None] | None = field(default=None, metadata={"omit_none": True})
    bot_levels: dict[str, int] | None = field(default=None, metadata={"omit_none": True})
    teams: list[dict] | None = field(default=None, metadata={"omit_none": True})
    presentation: dict | None = field(default=None, metadata={"omit_none": True})
    player_order: tuple[str, ...] | None = field(default=None, metadata={"omit_none": True})

    wire_fields: ClassVar[tuple[str, ...] | None] = None

    @property
    def current_team(self) -> str:
        if self.teams is None:
            return self.current_player
        return next(team["name"] for team in self.teams if self.current_player in team["players"])


@dataclass
class Visit:
    visit_id: str
    player: str
    darts: list = field(default_factory=list)
    closed: bool = False
    won: bool = False
    start_score: int = 0
    goal_reached: bool = False
    stopped: bool = False

@dataclass(frozen=True)
class RulesView:
    scores: dict[str, int]
    fields: dict = field(default_factory=dict)
    presentation: dict | None = None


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


def _wire(value):
    return value.name if isinstance(value, Enum) else value


@dataclass(frozen=True)
class ConfigField:
    name: str
    label: str
    default: int | Enum
    choices: tuple[tuple[int | Enum, str], ...] = ()
    minimum: int | None = None
    maximum: int | None = None
    form_maximum: int | None = None
    none_label: str | None = None

    def value(self, value, *, for_profile: bool = False):
        if value is None and self.none_label is not None:
            return None
        if self.choices:
            for candidate, _ in self.choices:
                wire = _wire(candidate)
                if (type(value) is type(candidate) and value == candidate
                        or type(value) is type(wire) and value == wire):
                    return candidate
        else:
            maximum = self.form_maximum if for_profile and self.form_maximum is not None else self.maximum
            if (type(value) is int and (self.minimum is None or value >= self.minimum)
                    and (maximum is None or value <= maximum)):
                return value
        raise ValueError(f"Ungültiger Wert für {self.label}")

    def describe(self) -> dict:
        data = {"name": self.name, "label": self.label, "default": _wire(self.default),
                "type": "integer" if type(self.default) is int else "string"}
        if self.choices:
            data["choices"] = [{"value": _wire(value), "label": label} for value, label in self.choices]
        else:
            data["minimum"] = self.minimum
            data["maximum"] = self.maximum
            if self.form_maximum is not None:
                data["form_maximum"] = self.form_maximum
        if self.none_label is not None:
            data["none_label"] = self.none_label
        return data


@dataclass(frozen=True)
class FinishExample:
    """Deterministische Aufnahmen im Standardspiel A gegen B für den Modusvertrag."""

    visits: tuple[tuple[str, ...], ...]
    winner: str | None = "A"
    correction: str = "MISS"


@dataclass(frozen=True)
class ModeSpec:
    rules_version: str
    name: str
    status: Literal["vorschau", "freigegeben"]
    fields: tuple[ConfigField, ...]
    teams: bool
    bots: bool
    rules: Callable[[MatchConfig], Rules]
    statistics: Callable
    form_id: str
    summary: tuple[str, ...]
    show_name_in_summary: bool = True
    view_type: type[MatchView] = MatchView
    dart_view_type: type[DartView] = DartView
    required_event_fields: tuple[str, ...] = ()
    accept_legacy_default_fields: bool = False
    bot_throw: Callable | None = None
    statistics_rows: Callable | None = None
    profile_statistics: Callable | None = None
    timed_sections: Callable | None = None
    report_fields: Callable | None = None
    help_sections: tuple[tuple[str, str], ...] = ()
    help_example: tuple[str, ...] = ()
    finish_example: FinishExample | None = None
    selectable: bool = True
    slots_per_visit: int = SLOTS_PER_VISIT
    # F3.11 C: Höchstzahl Spieler ohne Teams; Teams, Bots und Ghosts haben eigene Grenzen (MatchConfig).
    max_players: int = 4
    correction_ring: Callable[[MatchConfig, DartView], int] | None = None

    def defaults(self) -> dict:
        return {field.name: _wire(field.default) for field in self.fields}

    def validate(self, options: Mapping) -> dict:
        unknown = set(options) - self.defaults().keys()
        if unknown:
            raise ValueError(f"Unbekanntes Feld für {self.name}: {', '.join(sorted(unknown))}")
        return {field.name: field.value(options.get(field.name, field.default)) for field in self.fields}

    def encode(self, options: Mapping) -> dict:
        return {field.name: _wire(options[field.name]) for field in self.fields}

    def describe(self) -> dict:
        return {
            "rules_version": self.rules_version, "name": self.name, "status": self.status,
            "teams": self.teams, "bots": self.bots, "max_players": self.max_players, "fields": [field.describe() for field in self.fields],
            "form_id": self.form_id, "summary": self.summary, "show_name_in_summary": self.show_name_in_summary,
            "help_sections": [{"heading": heading, "text": text} for heading, text in self.help_sections],
            "help_example": self.help_example,
        }


def counted_darts(visit: Visit) -> list:
    return [dart for dart in visit.darts if not dart.removed and not dart.voided]


def add_heat_dart(entry: dict, dart, leg: int) -> None:
    position = dart.corrected_position if dart.corrected_position is not None else dart.position
    if position is None or len(position) < 2:
        entry["without_position"] += 1
    else:
        entry["points"].append({"x": float(position[0]), "y": float(position[1]), "leg": leg,
                                "segment": dart.segment.code})
