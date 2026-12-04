"""Lokale Sicherungen neben dem Spielbetrieb."""

from collections.abc import Callable
from concurrent.futures import Future
from datetime import datetime
import logging
from pathlib import Path
import shutil
import threading
import time

from localdarts.storage import backup, network_backup
from localdarts.storage.backup_paths import plain_path, tree_files

from .data_dir_lock import lock_data_dir
from .settings import Settings

CHECK_INTERVAL_S = 3600
NETWORK_STALL_S = 600
_FREE_SPACE_RESERVE = 200_000_000
_NETWORK_PROBE_TIMEOUT_S = 3
_LOG = logging.getLogger(__name__)


class BackupBusy(Exception):
    """Ein Sicherungslauf (Timer oder manuell) ist bereits aktiv."""


class NetworkUnavailable(Exception):
    """Das konfigurierte Verzeichnis ist nicht rechtzeitig erreichbar."""


def _backup_extras(settings: Settings, backup_dir: Path, *, require_calibration: bool = False) -> dict[str, Path]:
    calibration = plain_path(settings.active_calibration)
    config = plain_path(settings.config_file or settings.backup_root / "server.json")
    directory = plain_path(backup_dir).resolve(strict=False)
    for path in (calibration, config):
        resolved = path.resolve(strict=False)
        if resolved.is_relative_to(directory) or directory.is_relative_to(resolved):
            raise backup.BackupError(f"Nebendatei liegt im Sicherungsbestand: {path}")

    files = {}
    if calibration.is_dir():
        files.update({f"calibration/{calibration.name}/{p.relative_to(calibration).as_posix()}": p
                      for p in tree_files(calibration)})
    elif settings.calibration_dir is not None or calibration.exists():
        raise backup.BackupError(f"Aktive Kalibrierung fehlt unter {calibration}. --calibration-dir prüfen.")
    if require_calibration and not files:
        raise backup.BackupError(f"Keine aktive Kalibrierung unter {calibration}. --calibration-dir angeben.")
    if config.is_file():
        files["server.json"] = config
    elif settings.config_file is not None or config.exists():
        raise backup.BackupError(f"Serverkonfiguration fehlt oder ist keine Datei: {config}")
    return files


def create_pre_update_backup(settings: Settings, *, now: datetime | None = None) -> backup.BackupResult:
    """F3.7b: nur bei gestopptem Server. Fehler müssen den Update-Aufrufer erreichen."""
    with lock_data_dir(settings.data_dir):
        runner = Backups(settings, time.time)
        valid = backup.list_backups(runner.directory).valid
        result = runner.create(now or datetime.now(), "pre-update")
        runner._rotate(result.created_at, valid, result)
        return result


class Backups:
    def __init__(self, settings: Settings, clock: Callable[[], float]) -> None:
        self.settings = settings
        self.clock = clock
        data_dir = settings.data_dir.resolve(strict=False)
        self.directory = data_dir / backup.BACKUP_DIR
        self.database = data_dir / backup.DB_NAME
        self.failed = False
        self.last_verified_at: datetime | None = None
        self._known_defective: frozenset[Path] = frozenset()
        self._rotation_pending = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        # Höchstens ein Sicherungslauf gleichzeitig (Timer-Tick oder „Sicherung jetzt anlegen“).
        self._run_lock = threading.Lock()
        self._network_lock = threading.Lock()
        self._network_probe: Future[Path] | None = None
        self.last_network_backup: dict[str, str | int] | None = None
        self._network_thread: threading.Thread | None = None
        self._network_state: dict = {"status": "idle", "created_at": None, "size_bytes": None, "message": ""}
        self._network_id = 0
        self._network_progress_at = 0.0
        # Nur Auswahl/Registrierung der Quelle und Rotation schließen sich kurzzeitig aus.
        self._rotation_lock = threading.Lock()
        self._network_sources: dict[int, Path] = {}

    def create(self, now: datetime, reason: str) -> backup.BackupResult:
        require_calibration = reason == "pre-update"
        sources = _backup_extras(self.settings, self.directory, require_calibration=require_calibration)
        sizes = [path.stat().st_size for path in sources.values()]
        db_size = plain_path(self.database).stat().st_size
        wal = self.database.with_name(f"{self.database.name}-wal")
        try:
            db_size += wal.stat().st_size
        except FileNotFoundError:
            pass
        required = 3 * (db_size + sum(sizes)) + _FREE_SPACE_RESERVE
        volume = self.directory if self.directory.exists() else self.database.parent
        available = shutil.disk_usage(volume).free
        if available < required:
            raise backup.BackupError(f"Zu wenig freier Platz auf {volume}: {available} Byte frei, {required} benötigt")

        def checked_extras() -> dict[str, Path]:
            files = _backup_extras(self.settings, self.directory, require_calibration=require_calibration)
            if files != sources or [path.stat().st_size for path in sources.values()] != sizes:
                raise backup.BackupError("Nebendateien seit der Platzprüfung verändert")
            return files

        result = backup.create_backup(self.database, self.directory, now=now, reason=reason,
                                      extra_files=checked_extras, cancelled=self._stop.is_set)
        _LOG.info("Sicherung geprüft: %s (%s)", result.path.name, reason)
        return result

    def _rotate(self, now: datetime, valid: tuple[backup.BackupInfo, ...], created: backup.BackupResult | None) -> bool:
        with self._rotation_lock:
            if created is not None:
                valid = (*valid, backup.BackupInfo(created.path, created.created_at, created.manifest["reason"], ()))
            sources = set(self._network_sources.values())
            rotatable = tuple(entry for entry in valid if entry.path not in sources)
            backup.rotate_backups(self.directory, backup.RotationPolicy(), now=now,
                                  cancelled=self._stop.is_set, known_valid=rotatable)
            return len(rotatable) == len(valid)  # Nach Schließen der Quellhandles auch diese erneut prüfen.

    def tick(self, reason: str) -> None:
        with self._run_lock:
            self._tick(reason)

    def _remember_verified(self, valid: tuple[backup.BackupInfo, ...]) -> None:
        self.last_verified_at = valid[0].created_at if valid else None

    def run_now(self) -> backup.BackupResult:
        """F1: manuelle Sicherung. Gleiche Schritte wie ein fälliger Timer-Lauf (Bestand prüfen, create mit Platz- und
        Nebendateiprüfung und Verifikation, Rotation), nur ohne Fälligkeitsprüfung. Läuft schon ein Lauf: BackupBusy."""
        if not self._run_lock.acquire(blocking=False):
            raise BackupBusy
        try:
            now = datetime.fromtimestamp(self.clock())
            try:
                listing = backup.list_backups(self.directory, cancelled=self._stop.is_set)
                self._known_defective = frozenset(entry.path for entry in listing.defective)
                self._remember_verified(listing.valid)
                created = self.create(now, "manual")
                self.last_verified_at = created.created_at
                self._rotation_pending = True
                self._rotation_pending = not self._rotate(now, listing.valid, created)
            except backup.BackupCancelled:
                raise
            except Exception as exc:
                self.failed = True
                _LOG.error("Sicherung fehlgeschlagen (manual): %s", exc)
                raise
            self.failed = False
            return created
        finally:
            self._run_lock.release()

    def _network_target(self) -> Path:
        network_backup.check_target(self.directory, self.settings.network_backup_dir)
        # Ein hängender Dateisystemaufruf lässt sich nicht abbrechen. Höchstens eine Leseprobe pro Server.
        if self._network_probe is not None and not self._network_probe.done():
            raise NetworkUnavailable
        probe: Future[Path] = Future()
        self._network_probe = probe

        def check() -> None:
            try:
                target = plain_path(self.settings.network_backup_dir)
                if not target.is_dir():
                    if not target.parent.is_dir():
                        raise NetworkUnavailable
                    backup._check_cancelled(self._stop.is_set)
                    try:
                        # Restrisiko: Die Ordneranlage kann nach Ablauf des Probe-Zeitlimits zurückkehren.
                        target.mkdir()
                    except FileExistsError:
                        # Ein anderer Ersteller war schneller. Erneut auf normalen Ordner prüfen.
                        if not plain_path(target).is_dir():
                            raise NetworkUnavailable
            except Exception as exc:
                probe.set_exception(exc)
            else:
                probe.set_result(target)

        threading.Thread(target=check, name="localdarts-network-probe", daemon=True).start()
        try:
            return probe.result(_NETWORK_PROBE_TIMEOUT_S)
        except (OSError, ValueError) as exc:  # einschließlich TimeoutError
            raise NetworkUnavailable from exc

    def network_status(self) -> dict:
        with self._network_lock:
            return {**self._network_state, "last_network_backup": self.last_network_backup}

    def start_network(self) -> None:
        with self._network_lock:
            if self._network_state["status"] == "running":
                raise BackupBusy
            self._network_id += 1
            run_id = self._network_id
            self._network_progress_at = time.monotonic()
            self._network_state = {"status": "running", "created_at": None, "size_bytes": None,
                                   "message": "Netzsicherung läuft …"}
            finished = threading.Event()
            self._network_thread = threading.Thread(target=self._run_network, args=(run_id, finished),
                                                    name="localdarts-network-backup", daemon=True)
            watcher = threading.Thread(target=self._watch_network, args=(run_id, finished),
                                       name="localdarts-network-watch", daemon=True)
            try:
                watcher.start()
                self._network_thread.start()
            except Exception:
                finished.set()
                self._network_state = {"status": "failed", "created_at": None, "size_bytes": None,
                                       "message": "Netzsicherung konnte nicht gestartet werden."}
                raise

    def _network_active(self, run_id: int) -> bool:
        """Aufrufer hält _network_lock. Ein abgelaufener Auftrag bleibt endgültig ungültig."""
        if run_id != self._network_id or self._network_state["status"] != "running":
            return False
        if time.monotonic() - self._network_progress_at > NETWORK_STALL_S:
            self._network_state = {**self._network_state, "status": "failed", "detail": "network_stalled",
                                   "message": "Netzlaufwerk antwortet nicht"}
            return False
        return True

    def _network_checkpoint(self, run_id: int) -> bool:
        # Die Kopie ruft diesen Abbruchcheck zwischen ihren Lese-/Schreibschritten auf.
        with self._network_lock:
            if not self._network_active(run_id) or self._stop.is_set():
                return True
            self._network_progress_at = time.monotonic()
            return False

    def _watch_network(self, run_id: int, finished: threading.Event) -> None:
        while not finished.wait(min(1.0, NETWORK_STALL_S)):
            with self._network_lock:
                if not self._network_active(run_id):
                    return

    def _run_network(self, run_id: int, finished: threading.Event) -> None:
        def cancelled() -> bool:
            return self._network_checkpoint(run_id)

        try:
            backup._check_cancelled(cancelled)
            now = datetime.fromtimestamp(self.clock())
            with self._network_lock:
                if not self._network_active(run_id):
                    return
                self._network_state = {**self._network_state, "created_at": now.isoformat()}
            target = self._network_target()
            with self._rotation_lock:
                backup._check_cancelled(cancelled)
                verified = network_backup.latest_verified(self.directory, cancelled)
                self._network_sources[run_id] = verified[0]
            size = network_backup.copy_latest(self.directory, target, now, cancelled, verified=verified, run_id=run_id)
            result = {"created_at": now.isoformat(), "size_bytes": size}
            with self._network_lock:
                if self._network_active(run_id):
                    self.last_network_backup = result
                    self._network_state = {"status": "ok", **result, "message": "Netzsicherung angelegt und geprüft."}
        except Exception as exc:
            _LOG.warning("Netzsicherung fehlgeschlagen: %s", exc)
            errors = (
                (NetworkUnavailable, "network_unavailable", "Netzlaufwerk nicht erreichbar"),
                (network_backup.DestinationExists, "network_backup_exists",
                 "Der Zielordner für diese Netzsicherung ist bereits vorhanden."),
                (network_backup.NoVerifiedGeneration, "no_verified_backup",
                 "Es ist keine geprüfte lokale Sicherung vorhanden."),
                (network_backup.CopyMismatch, "network_backup_hash_failed",
                 "Die Prüfsummen der Netzsicherung stimmen nicht überein."),
                (backup.BackupCancelled, "backup_cancelled", "LocalDarts wird beendet."),
                (PermissionError, "network_backup_failed", "Auf das Netzlaufwerk konnte nicht geschrieben werden."),
            )
            detail, message = next(((detail, message) for kind, detail, message in errors if isinstance(exc, kind)),
                                   ("network_backup_failed", "Netzsicherung fehlgeschlagen. Details im Serverprotokoll."))
            with self._network_lock:
                if self._network_active(run_id):
                    self._network_state = {**self._network_state, "status": "failed", "detail": detail, "message": message}
        finally:
            with self._rotation_lock:
                self._network_sources.pop(run_id, None)
            finished.set()

    def _tick(self, reason: str) -> None:
        try:
            now = datetime.fromtimestamp(self.clock())
        except (ValueError, OSError, OverflowError):
            self.failed = True
            _LOG.exception("Zeit für die Sicherung nicht verfügbar")
            return
        try:
            listing = backup.list_backups(self.directory, cancelled=self._stop.is_set)
            self._known_defective = frozenset(entry.path for entry in listing.defective)
            valid = listing.valid
            self._remember_verified(valid)

            def changed() -> bool:
                return not valid or backup.changed_since_backup(
                    self.database, valid[0].path, _backup_extras(self.settings, self.directory), self._stop.is_set)

            created = None
            if backup.due_daily_backup(self.directory, now=now, changed_since_last=changed,
                                       known_valid=valid):
                created = self.create(now, reason)
                self.last_verified_at = created.created_at
                self._rotation_pending = True
            if self._rotation_pending:
                self._rotation_pending = not self._rotate(now, valid, created)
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
        known_defective = self._known_defective
        return [
            {"name": entry.path.name, "status": "defective" if entry.path in known_defective else status,
             "reason": entry.reason,
             "created_at": entry.created_at.isoformat() if entry.created_at else None}
            for status, entries in (("verified", listing.valid), ("defective", listing.defective),
                                    ("failed", listing.failed))
            for entry in entries if not entry.path.name.startswith("tmp-")
        ]

    def restore_command(self) -> str:
        data = str(self.settings.data_dir.resolve(strict=False)).replace("'", "''")
        root = str(self.settings.backup_root.resolve(strict=False)).replace("'", "''")
        return f"python -m localdarts.storage.restore --data-dir '{data}' --data-root '{root}' '<Generation>'"
