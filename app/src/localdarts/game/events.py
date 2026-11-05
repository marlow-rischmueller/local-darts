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
# Eine nicht finalisierende Beobachtung ändert Board und `armed`, aber keine Revision.
REVISION_EVENTS = frozenset(
    {
        EventType.DART_RECORDED,
        EventType.DART_CORRECTED,
        EventType.VISIT_FINALIZED,
        EventType.MODE_CHANGED,
        EventType.MATCH_ABORTED,
    }
)


@dataclass(frozen=True)
class Event:
    seq: int
    type: str
    at: float
    command_id: str
    data: dict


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
