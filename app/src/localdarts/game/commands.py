"""Kommandos an den Spielkern. `at` liefert immer der Aufrufer, der Kern hat keine Uhr."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from .dart import Segment

if TYPE_CHECKING:
    from .state import BoardState, OperatingMode


class Source(Enum):
    AUTOMATISCH = "AUTOMATISCH"
    MANUELL = "MANUELL"
    BOT = "BOT"


@dataclass(frozen=True)
class RecordDart:
    command_id: str
    at: float
    visit_id: str
    segment: Segment
    source: Source
    base_revision: int | None = None
    position: tuple[float, float] | None = None
    uncertain: bool = False
    detector: str | None = None


@dataclass(frozen=True)
class CorrectDart:
    command_id: str
    at: float
    dart_id: str
    segment: Segment
    base_revision: int | None
    position: tuple[float, float] | None = None


@dataclass(frozen=True)
class RemoveDart:
    command_id: str
    at: float
    dart_id: str
    base_revision: int | None


@dataclass(frozen=True)
class RestoreDart:
    command_id: str
    at: float
    dart_id: str
    base_revision: int | None


@dataclass(frozen=True)
class ResetDartCorrection:
    command_id: str
    at: float
    dart_id: str
    base_revision: int | None


@dataclass(frozen=True)
class ObserveBoard:
    """`visit_id=None` meint den aktuellen Visit."""

    command_id: str
    at: float
    board: BoardState
    visit_id: str | None = None
    evidence: str = ""


@dataclass(frozen=True)
class ManualNext:
    command_id: str
    at: float
    visit_id: str


@dataclass(frozen=True)
class SetMode:
    command_id: str
    at: float
    mode: OperatingMode


@dataclass(frozen=True)
class AbortMatch:
    command_id: str
    at: float


@dataclass(frozen=True)
class BindCalibration:
    """Internes Live-Kommando für die Herkunft der erkannten Würfe."""

    command_id: str
    at: float
    dir: str
    sha256: str


Command = (RecordDart | CorrectDart | RemoveDart | RestoreDart | ResetDartCorrection
           | ObserveBoard | ManualNext | SetMode | AbortMatch | BindCalibration)
