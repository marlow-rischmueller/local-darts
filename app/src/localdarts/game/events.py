"""Append-only-Events. `data` ist JSON-fähig und die einzige Quelle des Zustands."""

import json
from collections.abc import Mapping
from dataclasses import MISSING, dataclass, fields
from enum import Enum, StrEnum
from typing import Any

from .dart import Segment


class EventType(StrEnum):
    MATCH_STARTED = "MATCH_STARTED"
    CALIBRATION_BOUND = "CALIBRATION_BOUND"
    DART_RECORDED = "DART_RECORDED"
    DART_CORRECTED = "DART_CORRECTED"
    DART_REMOVED = "DART_REMOVED"
    DART_RESTORED = "DART_RESTORED"
    DART_CORRECTION_RESET = "DART_CORRECTION_RESET"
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
        EventType.DART_REMOVED,
        EventType.DART_RESTORED,
        EventType.DART_CORRECTION_RESET,
        EventType.VISIT_FINALIZED,
        EventType.MODE_CHANGED,
        EventType.MATCH_ABORTED,
    }
)


class FrozenMapping(Mapping):
    """Unveränderliches Mapping ohne `dict`-Vererbung; Inhalt nur über `__new__` (rekursiv eingefroren)."""

    __slots__ = ("_store",)

    def __new__(cls, source: Any = ()) -> "FrozenMapping":
        self = object.__new__(cls)
        object.__setattr__(self, "_store", {key: freeze(item) for key, item in dict(source).items()})
        return self

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Wirkungslos: ein erneuter Aufruf ändert den Inhalt nicht."""

    def __getitem__(self, key: Any) -> Any:
        return self._store[key]

    def __iter__(self):
        return iter(self._store)

    def __len__(self) -> int:
        return len(self._store)

    def __setattr__(self, name: str, value: Any) -> None:
        raise TypeError("Eventdaten sind unveränderlich")

    def __delattr__(self, name: str) -> None:
        raise TypeError("Eventdaten sind unveränderlich")

    def _blocked(self, *args: Any, **kwargs: Any) -> None:
        raise TypeError("Eventdaten sind unveränderlich")

    __setitem__ = __delitem__ = __ior__ = _blocked
    clear = pop = popitem = setdefault = update = _blocked

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Mapping):
            return self._store == dict(other.items())
        return NotImplemented

    def __hash__(self) -> int:
        return hash(frozenset(self._store.items()))

    def __repr__(self) -> str:
        return f"FrozenMapping({self._store!r})"

    def __reduce__(self) -> tuple:
        return (FrozenMapping, (self._store,))


def freeze(value: Any) -> Any:
    """Kopiert rekursiv: Mappings werden FrozenMapping, Listen/Tupel Tupel."""
    if isinstance(value, FrozenMapping):
        return value
    if isinstance(value, Mapping):
        return FrozenMapping(value)
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item) for item in value)
    return value


def thaw(value: Any) -> Any:
    """Rückrichtung: veränderliche Kopie aus dicts und Listen (JSON-Form)."""
    if isinstance(value, Mapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [thaw(item) for item in value]
    return value


class _EventData:
    """Datendeskriptor: speichert kanonischen JSON-Text, liefert bei jedem Zugriff eine NEUE Ansicht."""

    def __set_name__(self, owner: type, name: str) -> None:
        self._key = "_" + name + "_json"

    def __get__(self, obj: Any, owner: type | None = None) -> Any:
        if obj is None:
            return MISSING
        return FrozenMapping(json.loads(obj.__dict__[self._key]))

    def __set__(self, obj: Any, value: Any) -> None:
        text = json.dumps(thaw(value), sort_keys=True, ensure_ascii=False)
        obj.__dict__[self._key] = text


@dataclass(frozen=True)
class Event:
    """Unveränderliches Event.

    Die Daten liegen intern als kanonischer JSON-Text (unveränderlicher `str`). `data` erzeugt
    bei jedem Zugriff eine neue `FrozenMapping`-Ansicht; Mutation einer herausgegebenen Struktur
    (auch über `__reduce__`, `__getstate__`, `_store`) wirkt daher nie auf das Event zurück.
    Bedrohungsmodell: versehentliche Mutation im Prozess, nicht absichtliche Manipulation
    privater Attribute (`__dict__`).
    """

    seq: int
    type: str
    at: float
    command_id: str
    data: dict = _EventData()  # type: ignore[assignment]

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
