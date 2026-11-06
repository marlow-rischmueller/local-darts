"""Persistenz (PK-02, PK-09): SQLite-Eventstore, GameSession, Backup. Nur Standardbibliothek."""

from .backup import BackupError, create_backup, restore_backup, verify_backup
from .session import GameSession
from .store import CorruptDatabaseError, EventStore, MatchSummary, StorageError

__all__ = [
    "BackupError",
    "CorruptDatabaseError",
    "EventStore",
    "GameSession",
    "MatchSummary",
    "StorageError",
    "create_backup",
    "restore_backup",
    "verify_backup",
]
