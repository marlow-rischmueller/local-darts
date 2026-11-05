"""GameSession: einzige Schreibstelle. Live-Zustand ändert sich erst nach erfolgreichem Commit."""

from __future__ import annotations

import copy
import sqlite3
import threading

from localdarts.game import MatchConfig, MatchStatus, Match, OperatingMode, Outcome, SetMode
from localdarts.game.commands import Command
from localdarts.game.match import DUPLICATE

from .store import EventStore, StorageError

NOT_SAVED = "NOT_SAVED"

_WRITE_ERRORS = (StorageError, sqlite3.Error, OSError)


class GameSession:
    def __init__(self, store: EventStore, match: Match) -> None:
        self._store = store
        self._match = match
        self._lock = threading.RLock()
        self._write_failed = False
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
            session.handle(SetMode(f"resume:{match_id}:{next_seq}", at, OperatingMode.RECOVERY_PRUEFUNG))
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

    def handle(self, command: Command) -> Outcome:
        with self._lock:
            try:
                if self._write_failed:
                    self._store.probe()
                    self._write_failed = False
                candidate = copy.deepcopy(self._match)
                outcome = candidate.handle(command)
                if outcome.status == DUPLICATE or not outcome.events:
                    return outcome
                self._store.append(self._match_id, outcome.events)
            except _WRITE_ERRORS as exc:
                self._write_failed = True
                return Outcome(NOT_SAVED, f"{type(exc).__name__}: {exc}")
            self._match = candidate
            return outcome
