"""Entscheidung über Kommandos: prüft, schreibt Events und faltet sie in den Zustand."""

from __future__ import annotations

from dataclasses import dataclass

from .commands import (
    AbortMatch,
    BindCalibration,
    Command,
    CorrectDart,
    RemoveDart,
    RestoreDart,
    ResetDartCorrection,
    ManualNext,
    ObserveBoard,
    RecordDart,
    SetMode,
    Source,
)
from .config import MatchConfig
from .events import Event, EventType, command_payload
from .modes.base import counted_darts
from .modes.bull_off import VERSION as BULL_OFF, dart_distance, distance_mm
from .state import (
    VIA_MANUAL_NEXT,
    VIA_TAKEOUT,
    BoardState,
    GameState,
    MatchStatus,
    MatchView,
    OperatingMode,
    VisitPhase,
)
from .stats import match_statistics

ACCEPTED = "ACCEPTED"
DUPLICATE = "DUPLICATE"
REJECTED = "REJECTED"
CONFLICT = "CONFLICT"


@dataclass(frozen=True)
class Outcome:
    status: str
    reason: str = ""
    events: tuple[Event, ...] = ()


class Match:
    """Ein Match ist sein Eventlog; der Zustand folgt vollständig daraus."""

    def __init__(self, events: tuple[Event, ...]) -> None:
        if not events or events[0].type != EventType.MATCH_STARTED:
            raise ValueError("Eventlog muss mit MATCH_STARTED beginnen")
        self._events = list(events)
        self._game = GameState(MatchConfig.from_data(events[0].data))
        for event in events:
            self._game.apply(event)

    @classmethod
    def start(cls, config: MatchConfig, at: float) -> Match:
        started = Event(
            seq=1,
            type=EventType.MATCH_STARTED,
            at=at,
            command_id=f"start:{config.match_id}",
            data=config.to_data(),
        )
        return cls((started,))

    @classmethod
    def replay(cls, events) -> Match:
        return cls(tuple(events))

    @property
    def events(self) -> tuple[Event, ...]:
        return tuple(self._events)

    def state(self) -> MatchView:
        return self._game.view()

    def status(self) -> MatchStatus:
        return self._game.status()

    def statistics(self) -> dict:
        return match_statistics(self._game)

    def handle(self, command: Command) -> Outcome:
        if command.command_id in self._game.seen:
            return Outcome(DUPLICATE, "duplicate_command")
        if isinstance(command, BindCalibration) and self._game.calibration == command_payload(command):
            return Outcome(DUPLICATE, "calibration_unchanged")
        refusal = self._refusal(command)
        if refusal is not None:
            return self._refuse(command, *refusal)
        return Outcome(ACCEPTED, events=self._execute(command))

    def _refusal(self, command: Command) -> tuple[str, str] | None:
        game = self._game
        if game.aborted:
            return REJECTED, "match_aborted"
        if game.finished and not game.conflicts and not isinstance(command, CorrectDart):
            return REJECTED, "match_finished"
        if game.finished and game.conflicts and self._evaluates(command):
            return REJECTED, "historischer_konflikt"
        if game.mode is OperatingMode.PAUSE and isinstance(
            command, (RecordDart, CorrectDart, RemoveDart, RestoreDart, ResetDartCorrection, ManualNext)
        ):
            return REJECTED, "paused"
        if getattr(command, "base_revision", None) not in (None, game.revision):
            return CONFLICT, "stale_revision"
        if self._visit_is_stale(command):
            return REJECTED, "stale_visit"
        if game.conflicts and self._evaluates(command):
            return REJECTED, "historischer_konflikt"
        if isinstance(command, RecordDart):
            if command.source is Source.AUTOMATISCH and game.bot_turn:
                return CONFLICT, "bot_visit"
            if game.phase is not VisitPhase.OFFEN:
                return REJECTED, "visit_locked"
            if command.source is Source.AUTOMATISCH and not game.armed:
                return REJECTED, "not_armed"
        if isinstance(command, CorrectDart):
            dart = game.find_dart(command.dart_id)
            if dart is None:
                return REJECTED, "unknown_dart"
            if game.config.rules_version == BULL_OFF:
                if dart.visit_id != game.current.visit_id or dart.removed:
                    return REJECTED, "visit_finalized"
                if game.current.closed and distance_mm(command.position) is None:
                    return REJECTED, "bull_off_position_required"
        if isinstance(command, ManualNext) and (reason := self._bull_off_close_blocker()):
            return REJECTED, reason
        if isinstance(command, (RemoveDart, RestoreDart, ResetDartCorrection)):
            dart = game.find_dart(command.dart_id)
            if dart is None:
                return REJECTED, "unknown_dart"
            if dart.visit_id != game.current.visit_id or game.current.closed:
                return REJECTED, "visit_finalized"
            if isinstance(command, RemoveDart) and dart.removed:
                return REJECTED, "dart_removed"
            if isinstance(command, RestoreDart):
                if not dart.removed:
                    return REJECTED, "dart_not_removed"
                if sum(not d.removed for d in game.current.darts) >= game.slots_per_visit:
                    return REJECTED, "visit_full"
        if isinstance(command, SetMode) and command.mode is game.mode:
            return REJECTED, "mode_unchanged"
        return None

    def _evaluates(self, command: Command) -> bool:
        """Wertende Kommandos, die im historischen Konflikt gesperrt sind."""
        if isinstance(command, (RecordDart, ManualNext)):
            return True
        return isinstance(command, ObserveBoard) and self._closes(command)

    def _closes(self, command: ObserveBoard) -> bool:
        game = self._game
        return (
            command.board is BoardState.LEER_VERIFIZIERT
            and game.mode is not OperatingMode.PAUSE
            and not game.bot_turn
            and game.occupied
            and any(not d.removed for d in game.current.darts)
            and self._bull_off_close_blocker() is None
        )

    def _bull_off_close_blocker(self) -> str | None:
        game = self._game
        if game.config.rules_version != BULL_OFF:
            return None
        darts = counted_darts(game.current)
        if not darts:
            return "bull_off_dart_required"
        if dart_distance(darts[0]) is None:
            return "bull_off_position_required"
        return None

    def _visit_is_stale(self, command: Command) -> bool:
        if isinstance(command, ObserveBoard) and command.visit_id is None:
            return False
        return (
            isinstance(command, (RecordDart, ManualNext, ObserveBoard))
            and command.visit_id != self._game.current.visit_id
        )

    def _execute(self, command: Command) -> tuple[Event, ...]:
        match command:
            case RecordDart():
                return (self._record_dart(command),)
            case CorrectDart():
                return (self._append(EventType.DART_CORRECTED, command, command_payload(command)),)
            case RemoveDart():
                return (self._append(EventType.DART_REMOVED, command, command_payload(command)),)
            case RestoreDart():
                return (self._append(EventType.DART_RESTORED, command, command_payload(command)),)
            case ResetDartCorrection():
                return (self._append(EventType.DART_CORRECTION_RESET, command, command_payload(command)),)
            case ManualNext():
                occupied = self._game.board in (
                    BoardState.BELEGT_VERIFIZIERT,
                    BoardState.TEILENTNAHME,
                )
                return (self._finalize(command, VIA_MANUAL_NEXT, board_occupied=occupied),)
            case ObserveBoard():
                return self._observe(command)
            case SetMode():
                return (self._append(EventType.MODE_CHANGED, command, command_payload(command)),)
            case AbortMatch():
                return (self._append(EventType.MATCH_ABORTED, command, {}),)
            case BindCalibration():
                return (self._append(EventType.CALIBRATION_BOUND, command,
                                     {"calibration": command_payload(command)}),)
        raise TypeError(f"Unbekanntes Kommando: {command!r}")

    def _record_dart(self, command: RecordDart) -> Event:
        visit = self._game.current
        ordinal = len(visit.darts) + 1
        slot = sum(not d.removed for d in visit.darts) + 1
        data = {
            **command_payload(command),
            "dart_id": f"{visit.visit_id}-d{ordinal}",
            "slot": slot,
            "player": visit.player,
        }
        return self._append(EventType.DART_RECORDED, command, data)

    def _observe(self, command: ObserveBoard) -> tuple[Event, ...]:
        game = self._game
        closes = self._closes(command)
        data = {**command_payload(command), "visit_id": game.current.visit_id}
        observed = self._append(EventType.BOARD_OBSERVED, command, data)
        if not closes:
            return (observed,)
        return (observed, self._finalize(command, VIA_TAKEOUT))

    def _finalize(self, command: Command, via: str, board_occupied: bool = False) -> Event:
        data = {
            "visit_id": self._game.current.visit_id,
            "via": via,
            "board_occupied": board_occupied,
        }
        return self._append(EventType.VISIT_FINALIZED, command, data)

    def _refuse(self, command: Command, status: str, reason: str) -> Outcome:
        data = {
            "status": status,
            "reason": reason,
            "command": type(command).__name__,
            "payload": command_payload(command),
        }
        return Outcome(status, reason, (self._append(EventType.COMMAND_REJECTED, command, data),))

    def _append(self, event_type: EventType, command: Command, data: dict) -> Event:
        event = Event(
            seq=self._events[-1].seq + 1,
            type=event_type,
            at=command.at,
            command_id=command.command_id,
            data=data,
        )
        self._game.apply(event)
        self._events.append(event)
        return event
