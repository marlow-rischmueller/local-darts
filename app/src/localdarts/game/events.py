"""Append-only-Events. `data` ist JSON-fähig und die einzige Quelle des Zustands."""

from dataclasses import dataclass, fields
from enum import Enum, StrEnum
from typing import Any

from .dart import Segment


class EventType(StrEnum):
    MATCH_STARTED = "MATCH_STARTED"
    DART_RECORDED = "DART_RECORDED"
    DART_CORRECTED = "DART_CORRECTED"
    VISIT_FINALIZED = "VISIT_FINALIZED"
    BOARD_OBSERVED = "BOARD_OBSERVED"
    MODE_CHANGED = "MODE_CHANGED"
    MATCH_ABORTED = "MATCH_ABORTED"
    COMMAND_REJECTED = "COMMAND_REJECTED"


# Jedes fachlich wirksame Kommando schreibt genau eines dieser Events.
# BOARD_OBSERVED zählt nur, wenn Board oder `armed` sich ändern (siehe GameState.apply);
# Beobachtung plus Finalisierung zählt zusammen genau einmal.
REVISION_EVENTS = frozenset(
    {
        EventType.DART_RECORDED,
        EventType.DART_CORRECTED,
        EventType.VISIT_FINALIZED,
        EventType.MODE_CHANGED,
        EventType.MATCH_ABORTED,
    }
)


class FrozenDict(dict):
    """Schreibgeschütztes dict (bleibt für `json.dumps` ein dict)."""

    def _blocked(self, *args: Any, **kwargs: Any) -> None:
        raise TypeError("Eventdaten sind unveränderlich")

    __setitem__ = __delitem__ = __ior__ = _blocked
    clear = pop = popitem = setdefault = update = _blocked

    def __hash__(self) -> int:  # type: ignore[override]
        return hash(frozenset(self.items()))

    def __reduce__(self) -> tuple:
        return (FrozenDict, (dict(self),))


def freeze(value: Any) -> Any:
    """Kopiert rekursiv: Mappings werden FrozenDict, Listen/Tupel Tupel."""
    if isinstance(value, dict):
        return FrozenDict((key, freeze(item)) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item) for item in value)
    return value


def thaw(value: Any) -> Any:
    """Rückrichtung: veränderliche Kopie aus dicts und Listen (JSON-Form)."""
    if isinstance(value, dict):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [thaw(item) for item in value]
    return value


@dataclass(frozen=True)
class Event:
    seq: int
    type: str
    at: float
    command_id: str
    data: dict

    def __post_init__(self) -> None:
        object.__setattr__(self, "data", freeze(self.data))

    def to_dict(self) -> dict:
        """JSON-fähige, veränderliche Kopie des Events."""
        return {
            "seq": self.seq,
            "type": str(self.type),
            "at": self.at,
            "command_id": self.command_id,
            "data": thaw(self.data),
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "Event":
        return cls(
            seq=raw["seq"],
            type=raw["type"],
            at=raw["at"],
            command_id=raw["command_id"],
            data=raw["data"],
        )


def _json_ready(value: Any) -> Any:
    if isinstance(value, Segment):
        return value.code
    if isinstance(value, Enum):
        return value.name
    if isinstance(value, tuple):
        return list(value)
    return value


def command_payload(command: Any) -> dict:
    """Fachlicher Inhalt eines Kommandos in JSON-Form, ohne `command_id` und `at`."""
    return {
        field.name: _json_ready(getattr(command, field.name))
        for field in fields(command)
        if field.name not in ("command_id", "at")
    }
