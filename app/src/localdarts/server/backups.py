"""Sicherung und Diagnosewartung neben dem Spielbetrieb."""

import asyncio
from collections.abc import Callable
from datetime import date, datetime
import logging
import os
from pathlib import Path
import stat
import time

from fastapi.concurrency import run_in_threadpool

from localdarts.storage import backup
from localdarts.storage.backup_paths import is_link, plain_path, tree_files

from .data_dir_lock import lock_data_dir
from .settings import Settings

CHECK_INTERVAL_S = 3600
DIAGNOSTICS_MAX_AGE_S = 30 * 24 * 3600
_LOG = logging.getLogger(__name__)


def _extra_files(settings: Settings) -> dict[str, Path]:
    calibration = settings.active_calibration
    config = settings.config_file or settings.backup_root / "server.json"
    for path in (calibration, config):
        plain_path(path)
        if path.absolute().is_relative_to(settings.backup_root / backup.BACKUP_DIR):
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


def _clean_diagnostics(settings: Settings, now: float) -> None:
    directory = settings.backup_root / "diagnostics"
    protected = (settings.data_dir, settings.active_calibration)
    if any(path.absolute().is_relative_to(directory) for path in protected):
        _LOG.warning("Diagnosebereinigung ausgelassen: Schutzpfad unter %s", directory)
        return

    def log_error(error: OSError):
        _LOG.warning("Diagnosebereinigung: %s", error)

    try:
        plain_path(directory)
        if not directory.is_dir():
            return
        cutoff = now - DIAGNOSTICS_MAX_AGE_S
        for root, dirs, names in os.walk(directory, onerror=log_error):
            folder = Path(root)
            plain_path(folder)
            dirs[:] = [name for name in dirs if not is_link((folder / name).lstat())]
            for name in names:
                path = folder / name
                info = path.lstat()
                if not is_link(info) and stat.S_ISREG(info.st_mode) and info.st_mtime < cutoff:
                    path.unlink()
                    _LOG.info("Abgelaufene Diagnosedatei gelöscht: %s", path)
    except OSError as exc:
        log_error(exc)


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
        self._valid: tuple[backup.BackupInfo, ...] = ()
        self._verified_day: date | None = None
        self._rotation_pending = False

    def create(self, now: datetime, reason: str) -> backup.BackupResult:
        result = backup.create_backup(self.database, self.directory, now=now, reason=reason,
                                      extra_files=lambda: _extra_files(self.settings))
        _LOG.info("Sicherung geprüft: %s (%s)", result.path.name, reason)
        return result

    def tick(self, reason: str) -> None:
        try:
            timestamp = self.clock()
            now = datetime.fromtimestamp(timestamp)
        except (ValueError, OSError, OverflowError):
            self.failed = True
            _LOG.exception("Zeit für die Sicherung nicht verfügbar")
            return
        try:
            if self._verified_day != now.date() or not self._valid:
                self._valid = backup.list_backups(self.directory).valid
                self._verified_day = now.date()

            def changed() -> bool:
                return not self._valid or backup.changed_since_backup(
                    self.database, self._valid[0].path, _extra_files(self.settings))

            if backup.due_daily_backup(self.directory, now=now, changed_since_last=changed,
                                       known_valid=self._valid):
                result = self.create(now, reason)
                self._valid = (*self._valid, backup.BackupInfo(result.path, now, reason, ()))
                self._rotation_pending = True
            if self._rotation_pending:
                rotation = backup.rotate_backups(self.directory, backup.RotationPolicy(), now=now)
                entries = {entry.path: entry for entry in self._valid}
                self._valid = tuple(entries[path] for path in rotation.kept if path in entries)
                self._rotation_pending = False
            self.failed = False
        except Exception:
            self.failed = True
            _LOG.exception("Sicherung fehlgeschlagen (%s)", reason)
        _clean_diagnostics(self.settings, timestamp)

    async def run(self, stop: asyncio.Event, interval: float) -> None:
        reason = "startup"
        while not stop.is_set():
            await run_in_threadpool(self.tick, reason)
            reason = "scheduled"
            try:
                await asyncio.wait_for(stop.wait(), interval)
            except TimeoutError:
                continue

    def listing(self) -> list[dict]:
        listing = backup.list_backups(self.directory)
        return [
            {"name": entry.path.name, "status": status, "reason": entry.reason,
             "created_at": entry.created_at.isoformat() if entry.created_at else None}
            for status, entries in (("verified", listing.valid), ("defective", listing.defective),
                                    ("failed", listing.failed))
            for entry in entries if not entry.path.name.startswith("tmp-")
        ]
