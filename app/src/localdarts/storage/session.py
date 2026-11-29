"""GameSession: einzige Schreibstelle. Live-Zustand ändert sich erst nach erfolgreichem Commit."""

from __future__ import annotations

import sqlite3
import threading

from localdarts.game import EventType, MatchConfig, MatchStatus, Match, OperatingMode, Outcome, SetMode
from localdarts.game.commands import Command
from localdarts.game.match import DUPLICATE

from .store import CorruptDatabaseError, EventStore, StorageError

NOT_SAVED = "NOT_SAVED"

_WRITE_ERRORS = (StorageError, sqlite3.Error, OSError)


class GameSession:
    def __init__(self, store: EventStore, match: Match) -> None:
        self._store = store
        # Unabhaengige Instanz: Aenderungen an der Referenz des Aufrufers wirken nicht auf die Sitzung.
        self._match = Match.replay(match.events)
        self._lock = store.lock  # derselbe Lock wie der Store: keine Luecke zwischen Pruefung und Schreiben
        self._write_failed = False
        self._corrupt = False
        self._match_id = MatchConfig.from_data(match.events[0].data).match_id

    @classmethod
    def start(cls, store: EventStore, config: MatchConfig, at: float) -> GameSession:
        match = Match.start(config, at)
        store.create_match(config, match.events)
        return cls(store, match)

    @classmethod
    def resume(cls, store: EventStore, match_id: str, at: float) -> GameSession:
        session = cls(store, store.load_match(match_id))
        view = session.state()
        if view.status in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN):
            return session
        if view.mode is not OperatingMode.RECOVERY_PRUEFUNG:
            next_seq = len(session._match.events) + 1
            outcome = session.handle(SetMode(f"resume:{match_id}:{next_seq}", at, OperatingMode.RECOVERY_PRUEFUNG))
            if outcome.status == NOT_SAVED:
                raise StorageError(f"Wechsel nach RECOVERY_PRUEFUNG nicht gespeichert: {outcome.reason}")
        return session

    @property
    def write_failed(self) -> bool:
        return self._write_failed

    def state(self):
        with self._lock:
            return self._match.state()

    @property
    def events(self):
        with self._lock:
            return self._match.events

    def _rebuild(self, saved: tuple) -> None:
        """Live-Zustand nur aus den vor dem Kommando bestätigten Events; nie aus einer offenen Transaktion."""
        self._match = Match.replay(saved)

    def handle(self, command: Command) -> Outcome:
        with self._lock:
            if self._corrupt:
                return Outcome(NOT_SAVED, "Datenbank beschädigt; Sitzung bis zum Neustart gesperrt")
            poisoned = self._store.poisoned
            if poisoned is not None:
                self._write_failed = True
                self._corrupt = self._corrupt or isinstance(poisoned, CorruptDatabaseError)
                return Outcome(NOT_SAVED, f"Store gesperrt: {poisoned}")
            try:
                if self._write_failed:
                    self._store.probe()
                    self._write_failed = False
                saved = self._match.events
                try:
                    outcome = self._match.handle(command)
                except BaseException:
                    self._rebuild(saved)
                    raise
                if outcome.status == DUPLICATE or not outcome.events:
                    return outcome
                try:
                    if (outcome.events[-1].type in (EventType.VISIT_FINALIZED, EventType.DART_CORRECTED)
                            and self._match.state().status is MatchStatus.BEENDET):
                        self._store.append(self._match_id, outcome.events, match_finished=True)
                    else:
                        self._store.append(self._match_id, outcome.events)
                except BaseException:
                    self._rebuild(saved)
                    raise
            except _WRITE_ERRORS as exc:
                self._write_failed = True
                if isinstance(exc, CorruptDatabaseError):
                    self._corrupt = True
                return Outcome(NOT_SAVED, f"{type(exc).__name__}: {exc}")
            return outcome
