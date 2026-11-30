"""Lokale Sicherungen neben dem Spielbetrieb."""

from collections.abc import Callable
from datetime import datetime
import logging
from pathlib import Path
import threading
import time

from localdarts.storage import backup
from localdarts.storage.backup_paths import plain_path, tree_files

from .data_dir_lock import lock_data_dir
from .settings import Settings

CHECK_INTERVAL_S = 3600
_LOG = logging.getLogger(__name__)


def _backup_extras(settings: Settings) -> dict[str, Path]:
    calibration = plain_path(settings.active_calibration)
    config = plain_path(settings.config_file or settings.backup_root / "server.json")
    directory = plain_path(settings.backup_root / backup.BACKUP_DIR).resolve(strict=False)
    for path in (calibration, config):
        resolved = path.resolve(strict=False)
        if resolved.is_relative_to(directory) or directory.is_relative_to(resolved):
            raise backup.BackupError(f"Nebendatei liegt im Sicherungsbestand: {path}")

    files = {}
    if calibration.is_dir():
        files.update({f"calibration/{calibration.name}/{p.relative_to(calibration).as_posix()}": p
                      for p in tree_files(calibration)})
    elif settings.calibration_dir is not None or calibration.exists():
        raise backup.BackupError(f"Kalibrierordner fehlt: {calibration}")
    if config.is_file():
        files["server.json"] = config
    elif settings.config_file is not None or config.exists():
        raise backup.BackupError(f"Serverkonfiguration fehlt oder ist keine Datei: {config}")
    return files


def create_pre_update_backup(settings: Settings, *, now: datetime | None = None) -> backup.BackupResult:
    """F3.7b: nur bei gestopptem Server. Fehler müssen den Update-Aufrufer erreichen."""
    with lock_data_dir(settings.data_dir):
        runner = Backups(settings, time.time)
        result = runner.create(now or datetime.now(), "pre-update")
        backup.rotate_backups(runner.directory, backup.RotationPolicy(), now=result.created_at)
        return result


class Backups:
    def __init__(self, settings: Settings, clock: Callable[[], float]) -> None:
        self.settings = settings
        self.clock = clock
        self.directory = settings.backup_root / backup.BACKUP_DIR
        self.database = settings.data_dir / backup.DB_NAME
        self.failed = False
        self._rotation_pending = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def create(self, now: datetime, reason: str) -> backup.BackupResult:
        result = backup.create_backup(self.database, self.directory, now=now, reason=reason,
                                      extra_files=lambda: _backup_extras(self.settings), cancelled=self._stop.is_set)
        _LOG.info("Sicherung geprüft: %s (%s)", result.path.name, reason)
        return result

    def tick(self, reason: str) -> None:
        try:
            now = datetime.fromtimestamp(self.clock())
        except (ValueError, OSError, OverflowError):
            self.failed = True
            _LOG.exception("Zeit für die Sicherung nicht verfügbar")
            return
        try:
            valid = backup.list_backups(self.directory, cancelled=self._stop.is_set).valid

            def changed() -> bool:
                return not valid or backup.changed_since_backup(
                    self.database, valid[0].path, _backup_extras(self.settings), self._stop.is_set)

            if backup.due_daily_backup(self.directory, now=now, changed_since_last=changed,
                                       known_valid=valid):
                self.create(now, reason)
                self._rotation_pending = True
            if self._rotation_pending:
                backup.rotate_backups(self.directory, backup.RotationPolicy(), now=now,
                                      cancelled=self._stop.is_set)
                self._rotation_pending = False
            self.failed = False
        except backup.BackupCancelled:
            return
        except Exception as exc:
            self.failed = True
            _LOG.error("Sicherung fehlgeschlagen (%s): %s", reason, exc)

    def _run(self, interval: float) -> None:
        reason = "startup"
        while not self._stop.is_set():
            self.tick(reason)
            reason = "scheduled"
            self._stop.wait(interval)

    def start(self, interval: float) -> None:
        self._thread = threading.Thread(target=self._run, args=(interval,), name="localdarts-backup", daemon=True)
        self._thread.start()

    def request_stop(self) -> None:
        self._stop.set()

    def join(self, timeout: float) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    def after_exit(self, release: Callable[[], None]) -> None:
        worker = self._thread
        if worker is None or not worker.is_alive():
            release()
            return

        def release_after_join() -> None:
            worker.join()
            release()

        threading.Thread(target=release_after_join, name="localdarts-backup-cleanup", daemon=True).start()

    def listing(self) -> list[dict]:
        listing = backup.list_backups(self.directory, full_check=False)
        return [
            {"name": entry.path.name, "status": status, "reason": entry.reason,
             "created_at": entry.created_at.isoformat() if entry.created_at else None}
            for status, entries in (("verified", listing.valid), ("defective", listing.defective),
                                    ("failed", listing.failed))
            for entry in entries if not entry.path.name.startswith("tmp-")
        ]

    def restore_command(self) -> str:
        data = str(self.settings.data_dir.resolve(strict=False)).replace("'", "''")
        root = str(self.settings.backup_root.resolve(strict=False)).replace("'", "''")
        return f"python -m localdarts.storage.restore --data-dir '{data}' --data-root '{root}' '<Generation>'"
