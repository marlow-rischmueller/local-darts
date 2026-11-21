"""Persistenz (PK-02, PK-09): SQLite-Eventstore, GameSession, Backup. Nur Standardbibliothek."""

from .backup import BackupError, RecoveryResult, create_backup, recover_interrupted_restore, restore_backup, verify_backup
from .session import GameSession
from .store import Annotation, CorruptDatabaseError, EventStore, MatchSummary, RestoreInterruptedError, StorageError

__all__ = [
    "Annotation",
    "BackupError",
    "CorruptDatabaseError",
    "EventStore",
    "GameSession",
    "MatchSummary",
    "RecoveryResult",
    "RestoreInterruptedError",
    "StorageError",
    "create_backup",
    "recover_interrupted_restore",
    "restore_backup",
    "verify_backup",
]
