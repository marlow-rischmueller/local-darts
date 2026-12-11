"""Backup/Restore (PK-09): verifizierte Generationen, Rotation, Restore. Nur Standardbibliothek.

Das Modul nutzt nie die Verbindung oder den Lock des Stores: Der Snapshot läuft über eine eigene
Nur-Lese-Verbindung im WAL-Betrieb. Ein laufender Wurf wird so weder blockiert noch kann ein
Backup-Fehler den Store sperren. Aufrufer starten Backups außerhalb des Spielpfads.
"""

from __future__ import annotations

import hashlib
import json
import logging
import ntpath
import os
import shutil
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from importlib import metadata
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory
from typing import Any

from localdarts.game import Event, Match

from .store import (
    HIDDEN_TOURNAMENT_PREFIX, SCHEMA_VERSION, SUPPORTED_VERSIONS, TOURNAMENT_TEMPLATE_PREFIX, EventStore,
    RestoreInterruptedError, StorageError, check_version, parse_version,
)
from .profiles import check_profile_log
from .tournaments import TournamentResult, check_tournaments
from .backup_paths import is_link, plain_path, tree_files

FORMAT_VERSION = 1
TREE_FORMAT_VERSION = 2
DB_NAME = "localdarts.db"
BACKUP_DIR = "backups"
MANIFEST_NAME = "manifest.json"
FILES_DIR = "files"
FAILURE_NAME = "failure.txt"
SELF_HASH_KEY = "manifest_sha256"
JOURNAL_NAME = ".restore-journal.json"
_LIVE_NAMES = (DB_NAME, f"{DB_NAME}-wal", f"{DB_NAME}-shm", FILES_DIR)
PROTECTED_REASONS = frozenset({"manual", "pre-update", "pre-migration", "pre-restore"})

_GENERATION_PREFIX = "backup-"
_TEMP_PREFIX = "tmp-"
_FAILED_PREFIX = "failed-"
_CHUNK = 1024 * 1024
ExtraFiles = Iterable[Path] | Mapping[str, Path]
Cancellation = Callable[[], bool] | None
_LOG = logging.getLogger(__name__)


class BackupCancelled(Exception):
    """Der Server wird beendet und der Sicherungslauf verwirft sein Staging."""


def _check_cancelled(cancelled: Cancellation) -> None:
    if cancelled is not None and cancelled():
        raise BackupCancelled


class BackupError(StorageError):
    """Sicherung nicht erstellt oder Backup-Bestand nicht bearbeitbar."""


class RestoreRefused(BackupError):
    """Restore abgelehnt; das Ziel bleibt unverändert."""


class UnverifiedBackupError(RestoreRefused):
    """Generation hat die Prüfung nicht bestanden."""


class IncompatibleSchemaError(RestoreRefused):
    """Generation stammt aus einem neueren Schema, als diese App lesen kann."""


class TargetExistsError(RestoreRefused):
    """Ziel enthält Daten und `overwrite` wurde nicht gesetzt."""


@dataclass(frozen=True)
class BackupResult:
    path: Path
    manifest: dict
    created_at: datetime


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    problems: tuple[str, ...]
    schema_version: int | None


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    created_at: datetime | None
    reason: str | None
    problems: tuple[str, ...]


@dataclass(frozen=True)
class BackupListing:
    valid: tuple[BackupInfo, ...]
    defective: tuple[BackupInfo, ...]
    failed: tuple[BackupInfo, ...]


@dataclass(frozen=True)
class RotationPolicy:
    daily: int = 7
    weekly: int = 4
    monthly: int = 3

    def __post_init__(self) -> None:
        if min(self.daily, self.weekly, self.monthly) < 0:
            raise ValueError("Aufbewahrung darf nicht negativ sein")


@dataclass(frozen=True)
class RotationResult:
    kept: tuple[Path, ...]
    deleted: tuple[Path, ...]


@dataclass(frozen=True)
class RestoreResult:
    db_path: Path
    files_dir: Path
    previous_backup: Path | None


@dataclass(frozen=True)
class RecoveryResult:
    target: Path
    recovered: bool


# --- Datei-Hilfen ------------------------------------------------------------------------
def _sha256(path: Path, cancelled: Cancellation = None) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            _check_cancelled(cancelled)
            digest.update(chunk)
    return digest.hexdigest()


def _fsync_file(path: Path) -> None:
    with path.open("r+b") as handle:
        os.fsync(handle.fileno())


def _fsync_dir(path: Path) -> None:
    """Auf Windows lassen sich Ordner nicht öffnen; dort entfällt dieser Schritt."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _db_uri(path: Path, query: str) -> str:
    return f"{path.resolve(strict=False).as_uri()}?{query}"


def _safe_name(name: str) -> bool:
    """Reiner Dateiname ohne Pfadanteile, unter POSIX- wie Windows-Regeln."""
    if not name or name in {".", ".."} or ntpath.isreserved(name):
        return False
    return PurePosixPath(name).name == name and PureWindowsPath(name).name == name


def _safe_rel(rel: str, *, nested: bool = True) -> bool:
    if rel == DB_NAME:
        return True
    head, sep, tail = rel.partition("/")
    parts = tail.split("/")
    return head == FILES_DIR and bool(sep) and (nested or len(parts) == 1) and all(map(_safe_name, parts))


def _self_hash(manifest: dict) -> str:
    """Erkennt Beschädigung des Manifests selbst (kein Schutz gegen gezielte Fälschung)."""
    body = {key: value for key, value in manifest.items() if key != SELF_HASH_KEY}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _app_version() -> str:
    try:
        return metadata.version("localdarts-app")
    except metadata.PackageNotFoundError:
        return "unbekannt"


# --- Prüfung -----------------------------------------------------------------------------
def _read_manifest(gen: Path, problems: list[str]) -> dict | None:
    try:
        manifest = json.loads((gen / MANIFEST_NAME).read_bytes().decode("utf-8"))
    except FileNotFoundError:
        problems.append("Manifest fehlt")
        return None
    except (OSError, ValueError) as exc:
        problems.append(f"Manifest nicht lesbar: {exc}")
        return None
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        problems.append("Manifest unvollständig")
        return None
    return manifest


def _is_manual_backup(path: Path) -> bool:
    if not (path / MANIFEST_NAME).is_file(follow_symlinks=False):
        return False
    manifest = _read_manifest(path, [])
    return manifest is not None and manifest.get("reason") == "manual"


def _manual_backup_in_tree(path: Path) -> Path | None:
    if not path.is_dir(follow_symlinks=False) or path.is_junction():
        return None
    if _is_manual_backup(path):
        return path
    for child in path.iterdir():
        manual = _manual_backup_in_tree(child)
        if manual is not None:
            return manual
    return None


def _manual_backup_ancestor(path: Path) -> Path | None:
    return next((part for part in (path, *path.parents) if _is_manual_backup(part)), None)


def _parse_time(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _check_manifest_fields(manifest: dict, problems: list[str]) -> None:
    if manifest.get(SELF_HASH_KEY) != _self_hash(manifest):
        problems.append("Manifest-Prüfsumme stimmt nicht")
    if manifest.get("format_version") not in (FORMAT_VERSION, TREE_FORMAT_VERSION):
        problems.append(f"Unbekannte Formatversion: {manifest.get('format_version')!r}")
    if _parse_time(manifest.get("created_at")) is None:
        problems.append("Zeitpunkt im Manifest fehlt oder ist unlesbar")
    for key in ("app_version", "reason"):
        if not isinstance(manifest.get(key), str):
            problems.append(f"Manifestfeld {key} fehlt")


def _check_files(gen: Path, manifest: dict, problems: list[str], *,
                 full: bool, cancelled: Cancellation) -> None:
    declared = manifest["files"]
    if DB_NAME not in declared:
        problems.append("Datenbank nicht im Manifest")
    try:
        actual = {}
        for path in tree_files(gen):
            _check_cancelled(cancelled)
            actual[path.relative_to(gen).as_posix()] = path
    except OSError as exc:
        problems.append(f"Dateibaum nicht prüfbar: {exc}")
        return
    nested = manifest.get("format_version") == TREE_FORMAT_VERSION
    names: set[str] = set()
    for rel, meta in declared.items():
        _check_cancelled(cancelled)
        if not _safe_rel(rel, nested=nested) or rel.casefold() in names:
            problems.append(f"Unzulässiger Pfad im Manifest: {rel!r}")  # wird nie angefasst
            continue
        names.add(rel.casefold())
        path = actual.get(rel)
        if path is None:
            problems.append(f"Datei fehlt: {rel}")
            continue
        if not isinstance(meta, dict):
            problems.append(f"Manifesteintrag ungültig: {rel}")
            continue
        try:
            if path.stat().st_size != meta.get("size"):
                problems.append(f"Größe weicht ab: {rel}")
            elif full and _sha256(path, cancelled) != meta.get("sha256"):
                problems.append(f"Prüfsumme weicht ab: {rel}")
        except OSError as exc:
            problems.append(f"Datei nicht lesbar: {rel}: {exc}")
    for rel in sorted(actual.keys() - declared.keys() - {MANIFEST_NAME}):
        problems.append(f"Nicht deklarierte Datei: {rel}")


def _check_events(conn: sqlite3.Connection, problems: list[str], *, version: int = 1,
                  cancelled: Cancellation = None) -> dict[str, TournamentResult]:
    """Dieselbe Sicht wie `EventStore.load_match`: lückenlose seq, lesbare Daten, Replay gelingt."""
    if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
        problems.append("Events ohne zugehöriges Match")
    if conn.execute(
        "SELECT 1 FROM events e WHERE NOT EXISTS "
        "(SELECT 1 FROM matches m WHERE m.match_id=e.match_id) LIMIT 1"
    ).fetchone() is not None:
        problems.append("Verwaiste Events ohne zugehöriges Match")
    profile_ids = {row[0] for row in conn.execute("SELECT profile_id FROM profiles")} if version >= 3 else set()
    linked = set()
    if version >= 5:
        linked = {match_id for (match_id,) in conn.execute(
            "SELECT match_id FROM tournament_phase_log WHERE match_id IS NOT NULL"
        )}
    results = {}
    for (match_id,) in conn.execute("SELECT match_id FROM matches ORDER BY rowid").fetchall():
        _check_cancelled(cancelled)
        rows = conn.execute(
            "SELECT seq, type, at, command_id, data_json FROM events WHERE match_id=? ORDER BY seq",
            (match_id,),
        ).fetchall()
        if not rows:
            problems.append(f"Match {match_id} ohne Events")
            continue
        if [row[0] for row in rows] != list(range(1, len(rows) + 1)):
            problems.append(f"Lücke in seq von {match_id}")
            continue
        try:
            events = tuple(Event(seq=s, type=t, at=a, command_id=c, data=json.loads(d)) for s, t, a, c, d in rows)
            match = Match.replay(events)
            if match_id in linked:
                results[match_id] = TournamentResult.from_view(match.state())
            assignments = events[0].data.get("profiles")
            if assignments and any(pid is not None and pid not in profile_ids for pid in assignments.values()):
                problems.append(f"Match {match_id} verweist auf ein fehlendes Profil")
        except Exception as exc:  # noqa: BLE001 - jeder Replay-Fehler macht die Generation ungültig
            problems.append(f"Replay von {match_id} scheitert: {exc}")
    return results


def _check_annotations(conn: sqlite3.Connection, problems: list[str]) -> None:
    """Annotationen (PK-19a): lückenlose seq je Match und lesbares JSON."""
    last: dict[str, int] = {}
    for match_id, seq, data_json in conn.execute("SELECT match_id, seq, data_json FROM annotations ORDER BY match_id, seq"):
        if seq != last.get(match_id, 0) + 1:
            problems.append(f"Annotation: Lücke in seq von {match_id}")
            return
        last[match_id] = seq
        try:
            if not isinstance(json.loads(data_json), dict):
                raise ValueError("kein Objekt")
        except ValueError:
            problems.append(f"Annotation {match_id}/{seq} nicht lesbar")
            return


def _check_db(path: Path, problems: list[str], cancelled: Cancellation) -> int | None:
    """Liest nur (immutable): Die Prüfung legt keine -wal/-shm an und ändert die Generation nie."""
    try:
        with closing(sqlite3.connect(_db_uri(path, "mode=ro&immutable=1"), uri=True)) as conn:
            if cancelled is not None:
                conn.set_progress_handler(cancelled, 1000)
            result = [row[0] for row in conn.execute("PRAGMA integrity_check").fetchall()]
            if result != ["ok"]:
                problems.append(f"integrity_check: {result[:3]}")
                return None
            row = conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
            if row is None:
                problems.append("Schemaversion fehlt")
                return None
            version = parse_version(row[0])  # streng: nur kanonische Schreibweise (Review 2, Befund 4)
            if version is not None and version > SCHEMA_VERSION:
                problems.append(f"Schemaversion {version} ist neuer als unterstützt ({SCHEMA_VERSION})")
                return version
            check_version(row[0])
            EventStore._verify_schema(conn)
            expected_fk = [(0, 0, "matches", "match_id", "match_id", "NO ACTION", "NO ACTION", "NONE")]
            if conn.execute("PRAGMA foreign_key_list(events)").fetchall() != expected_fk:
                problems.append("Fremdschlüsseldefinition von events weicht vom Schema ab")
            results = _check_events(conn, problems, version=version, cancelled=cancelled)
            _check_cancelled(cancelled)
            if version >= 2:
                _check_annotations(conn, problems)
            if version >= 3:
                problems.extend(check_profile_log(conn))
            if version >= 4:
                problems.extend(check_tournaments(conn, version, results))
            return version
    except (sqlite3.Error, StorageError, ValueError) as exc:
        _check_cancelled(cancelled)
        problems.append(f"Datenbank nicht lesbar: {exc}")
        return None


def _manifest_check(gen: Path, *, full: bool = False, cancelled: Cancellation = None) -> tuple[dict | None, list[str]]:
    problems: list[str] = []
    _check_cancelled(cancelled)
    try:
        gen = plain_path(gen)
        for path in (gen / MANIFEST_NAME, gen / DB_NAME):
            plain_path(path)
    except OSError as exc:
        return None, [str(exc)]
    if not gen.is_dir():
        return None, ["Generation nicht gefunden"]
    manifest = _read_manifest(gen, problems)
    if manifest is not None:
        _check_manifest_fields(manifest, problems)
        if not full and (type(manifest.get("schema_version")) is not int
                         or manifest["schema_version"] not in SUPPORTED_VERSIONS):
            problems.append("Schemaversion im Manifest wird nicht unterstützt")
        _check_files(gen, manifest, problems, full=full, cancelled=cancelled)
    return manifest, problems


def _inspect(gen: Path, *, cancelled: Cancellation = None) -> tuple[VerifyResult, dict | None]:
    gen = Path(os.path.abspath(gen))
    manifest, problems = _manifest_check(gen, full=True, cancelled=cancelled)
    try:
        plain_path(gen / DB_NAME)
    except OSError:
        return VerifyResult(False, tuple(problems), None), manifest
    db_version = None
    if (gen / DB_NAME).is_file():
        db_version = _check_db(gen / DB_NAME, problems, cancelled)
    else:
        problems.append("Datenbank fehlt")
    stated = manifest.get("schema_version") if manifest else None
    if manifest is not None and db_version is not None and stated != db_version:
        problems.append(f"Schemaversion im Manifest ({stated!r}) passt nicht zur Datenbank ({db_version})")
    versions = [v for v in (db_version, stated) if isinstance(v, int) and not isinstance(v, bool)]
    return VerifyResult(not problems, tuple(problems), max(versions, default=None)), manifest


def verify_backup(path: Path) -> VerifyResult:
    """Prüft Manifest, Dateien, SQLite-Integrität, Schema, Replay und Profilprotokoll. Ändert nichts."""
    return _inspect(Path(path))[0]


# --- Erstellen ---------------------------------------------------------------------------
def _snapshot(source: Path, dest: Path) -> int:
    """Online-Backup als genau ein Schritt: Lesesnapshot, endet an einem Commit. Ergebnis ohne WAL.

    Die Quelle wird nur gelesen; eine nicht unterstützte Schemaversion bricht vor dem Kopieren ab."""
    source = plain_path(source)
    with closing(sqlite3.connect(_db_uri(source, "mode=ro"), uri=True, timeout=5.0)) as src:
        row = src.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
        if row is None:
            raise BackupError("Quelle enthält keine Schemaversion")
        try:
            check_version(row[0])
        except StorageError as exc:
            raise BackupError(f"Quelle nicht sicherbar: {exc}") from exc
        with closing(sqlite3.connect(str(dest), isolation_level=None)) as out:
            src.backup(out)
            if out.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower() != "delete":
                raise BackupError("Snapshot lässt sich nicht aus dem WAL-Modus lösen")
            row = out.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
    if row is None:
        raise BackupError("Quelle enthält keine Schemaversion")
    return check_version(row[0])


def _extra_paths(extra_files: ExtraFiles) -> dict[str, Path]:
    items = extra_files.items() if isinstance(extra_files, Mapping) else ((Path(p).name, p) for p in extra_files)
    paths = {}
    names: set[str] = set()
    for name, source in items:
        if not _safe_rel(f"{FILES_DIR}/{name}"):
            raise BackupError(f"Unzulässiger Dateiname: {name}")
        if name.casefold() in names:
            raise BackupError(f"Dateiname doppelt: {name}")
        names.add(name.casefold())
        paths[name] = Path(source)
    return paths


def _copy_extras(extra_files: Mapping[str, Path], files_dir: Path, cancelled: Cancellation) -> None:
    files_dir.mkdir()
    for name, source in extra_files.items():
        _check_cancelled(cancelled)
        destination = files_dir / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        _fsync_file(destination)
        _fsync_dir(destination.parent)
    _fsync_dir(files_dir)


def _extra_state(paths: Sequence[Path], cancelled: Cancellation) -> list[tuple[int, int, str]]:
    """Hash und Metadaten einklammern; Aufrufer ersetzt Nebendateien atomar."""
    result = []
    for path in paths:
        _check_cancelled(cancelled)
        path = plain_path(path)
        if not path.is_file():
            raise BackupError(f"Datei fehlt: {path}")
        before = path.stat()
        digest = _sha256(path, cancelled)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            return []  # wird bei nichtleeren Eingaben als instabil erkannt
        result.append((after.st_size, after.st_mtime_ns, digest))
    return result


def _build(source: Path, work: Path, now: datetime, extras: Callable[[], dict[str, Path]],
           reason: str, cancelled: Cancellation) -> dict:
    for attempt in range(3):
        _check_cancelled(cancelled)
        extra_files = extras()
        paths = tuple(extra_files.values())
        before = _extra_state(paths, cancelled)
        schema_version = _snapshot(source, work / DB_NAME)
        _check_cancelled(cancelled)
        _fsync_file(work / DB_NAME)
        _copy_extras(extra_files, work / FILES_DIR, cancelled)
        after = _extra_state(paths, cancelled)
        copied = [(p.stat().st_size, _sha256(p, cancelled)) for p in
                  (work / FILES_DIR / name for name in extra_files)]
        if (len(before) == len(extra_files) and before == after
                and extra_files == extras()
                and copied == [(size, digest) for size, _, digest in before]):
            break
        if attempt == 2:
            raise BackupError("Nebendateien während drei Snapshot-Versuchen verändert")
        shutil.rmtree(work / FILES_DIR)
        (work / DB_NAME).unlink()
    entries = [work / DB_NAME, *tree_files(work / FILES_DIR)]
    manifest = {
        "format_version": TREE_FORMAT_VERSION if any("/" in name for name in extra_files) else FORMAT_VERSION,
        "schema_version": schema_version,
        "created_at": now.isoformat(),
        "app_version": _app_version(),
        "reason": reason,
        "files": {
            p.relative_to(work).as_posix(): {"sha256": _sha256(p, cancelled), "size": p.stat().st_size} for p in entries
        },
    }
    manifest[SELF_HASH_KEY] = _self_hash(manifest)
    (work / MANIFEST_NAME).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    _fsync_file(work / MANIFEST_NAME)
    _fsync_dir(work)
    return manifest


def _publish(work: Path, backup_dir: Path, now: datetime) -> Path:
    """Atomares Umbenennen; eine vorhandene Generation wird nie ersetzt."""
    stem = f"{_GENERATION_PREFIX}{now:%Y%m%d-%H%M%S-%f}"
    for number in range(1000):
        candidate = backup_dir / (stem if number == 0 else f"{stem}-{number:03d}")
        if candidate.exists():
            continue
        try:
            os.rename(work, candidate)
        except OSError:
            if candidate.exists():
                continue  # gleichzeitiger Lauf war schneller
            raise
        _fsync_dir(backup_dir)
        return candidate
    raise BackupError(f"Kein freier Generationsname für {stem}")


def create_backup(
    store_or_db_path: EventStore | Path | str,
    backup_dir: Path,
    *,
    now: datetime,
    extra_files: ExtraFiles | Callable[[], Mapping[str, Path]] = (),
    reason: str = "scheduled",
    cancelled: Cancellation = None,
) -> BackupResult:
    source = store_or_db_path._path if isinstance(store_or_db_path, EventStore) else Path(store_or_db_path)
    fixed = None if callable(extra_files) else _extra_paths(extra_files)
    def extras() -> dict[str, Path]:
        return fixed if fixed is not None else _extra_paths(extra_files())

    return _create_backup(source, Path(backup_dir), now=now, extras=extras, reason=reason, cancelled=cancelled)


def _create_backup(
    source: Path,
    backup_dir: Path,
    *,
    now: datetime,
    extras: Callable[[], dict[str, Path]],
    reason: str,
    cancelled: Cancellation = None,
) -> BackupResult:
    """Erstellt eine Generation und räumt bei einem Fehler nur das eigene Staging auf."""
    _check_cancelled(cancelled)
    try:
        backup_dir = plain_path(backup_dir)
        source = plain_path(source)
        backup_dir.mkdir(parents=True, exist_ok=True)
        work = backup_dir / f"{_TEMP_PREFIX}{uuid.uuid4().hex}"
        work.mkdir()
    except OSError as exc:
        raise BackupError(f"Backup-Ordner nicht nutzbar: {exc}") from exc
    try:
        manifest = _build(source, work, now, extras, reason, cancelled)
        verdict, _ = _inspect(work, cancelled=cancelled)
        if not verdict.ok:
            raise BackupError(f"Prüfung gescheitert: {'; '.join(verdict.problems)}")
        _check_cancelled(cancelled)
        return BackupResult(_publish(work, backup_dir, now), manifest, now)
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise BackupError(f"Sicherung fehlgeschlagen: {exc}") from exc
    finally:
        try:
            shutil.rmtree(work)
        except FileNotFoundError:
            pass
        except OSError as exc:
            _LOG.warning("Sicherungsversuch %s konnte nicht aufgeräumt werden: %s", work.name, exc)


# --- Bestand -----------------------------------------------------------------------------
def _failure_info(path: Path) -> BackupInfo:
    try:
        text = plain_path(path / FAILURE_NAME).read_text(encoding="utf-8")
    except (OSError, ValueError):
        text = "Abgebrochen oder noch laufend"
    return BackupInfo(path, None, None, (text,))


def _local_time(at: datetime) -> datetime:
    return at.astimezone().replace(tzinfo=None) if at.tzinfo is not None else at


def _order(info: BackupInfo) -> tuple[datetime, str]:
    return _local_time(info.created_at or datetime.min), info.path.name


def list_backups(backup_dir: Path, *, full_check: bool = True, cancelled: Cancellation = None) -> BackupListing:
    """Liest den Bestand. Ohne Vollprüfung gilt das beim Veröffentlichen geprüfte Manifest."""
    backup_dir = plain_path(backup_dir)
    if not backup_dir.is_dir():
        return BackupListing((), (), ())
    valid: list[BackupInfo] = []
    defective: list[BackupInfo] = []
    failed: list[BackupInfo] = []
    for entry in sorted(backup_dir.iterdir()):
        _check_cancelled(cancelled)
        try:
            linked = is_link(entry.lstat())
        except FileNotFoundError:
            continue  # der Server rotiert parallel zu einer Bestandsabfrage
        if linked or not entry.is_dir():
            continue
        if entry.name.startswith((_TEMP_PREFIX, _FAILED_PREFIX)):
            failed.append(_failure_info(entry))
        elif entry.name.startswith(_GENERATION_PREFIX):
            if full_check:
                verdict, manifest = _inspect(entry, cancelled=cancelled)
                problems = verdict.problems
            else:
                manifest, issues = _manifest_check(entry, cancelled=cancelled)
                problems = tuple(issues)
            if problems and not entry.exists():
                continue
            data = manifest or {}
            reason = data.get("reason")
            info = BackupInfo(
                entry,
                _parse_time(data.get("created_at")),
                reason if isinstance(reason, str) else None,
                problems,
            )
            (defective if problems else valid).append(info)
    return BackupListing(
        tuple(sorted(valid, key=_order, reverse=True)),
        tuple(sorted(defective, key=_order, reverse=True)),
        tuple(failed),
    )


def due_daily_backup(backup_dir: Path, *, now: datetime, changed_since_last: bool | Callable[[], bool],
                     known_valid: Sequence[BackupInfo] | None = None) -> bool:
    """Fällig bei Änderung, wenn am Kalendertag von `now` noch keine gültige Generation entstand."""
    if not changed_since_last:
        return False
    valid = list_backups(backup_dir).valid if known_valid is None else known_valid
    if any(info.created_at.date() == now.date() for info in valid):
        return False
    return changed_since_last() if callable(changed_since_last) else changed_since_last


def _db_revision(path: Path, *, immutable: bool = False) -> tuple:
    path_query = "mode=ro&immutable=1" if immutable else "mode=ro"
    path = plain_path(path)
    with closing(sqlite3.connect(_db_uri(path, path_query), uri=True)) as conn:
        conn.execute("BEGIN")
        version, = conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
        schema = check_version(version)
        # Die Append-only-Tabellen wachsen bei jeder fachlichen Änderung.
        logs = ("events", "annotations", "profile_log")[:schema]
        if schema >= 4:
            logs += ("tournaments", "tournament_log")
        if schema >= 5:
            logs += ("tournament_phase_log",)
        if schema >= 6:
            logs += ("tournament_withdrawals",)
        tails = tuple(conn.execute(f"SELECT rowid, * FROM {log} ORDER BY rowid DESC LIMIT 1").fetchone()
                      for log in logs)
        settings = tuple(conn.execute("SELECT key, value FROM schema_meta WHERE key GLOB ? OR key GLOB ? ORDER BY key",
                                      (TOURNAMENT_TEMPLATE_PREFIX + "*", HIDDEN_TOURNAMENT_PREFIX + "*")))
    return (schema, *tails, settings)


def changed_since_backup(source: Path, generation: Path, extra_files: Mapping[str, Path],
                         cancelled: Cancellation = None) -> bool:
    """Vergleicht die letzten Journaleinträge, Turniereinstellungen und Nebendateien."""
    generation = plain_path(generation)
    plain_path(generation / MANIFEST_NAME)
    manifest = _read_manifest(generation, [])
    if manifest is None:
        return True
    previous = {name: meta for name, meta in manifest["files"].items() if name != DB_NAME}
    if previous.keys() != {f"{FILES_DIR}/{name}" for name in extra_files}:
        return True
    for name, path in extra_files.items():
        _check_cancelled(cancelled)
        if _sha256(plain_path(path), cancelled) != previous[f"{FILES_DIR}/{name}"]["sha256"]:
            return True
    return _db_revision(source) != _db_revision(generation / DB_NAME, immutable=True)


def _select(infos: Sequence[BackupInfo], key, count: int) -> list[BackupInfo]:
    """Je Zeitraum die neueste Generation, für die `count` neuesten Zeiträume mit Generation."""
    newest: dict[Any, BackupInfo] = {}
    for info in infos:  # neueste zuerst
        newest.setdefault(key(info.created_at), info)
    return list(newest.values())[:count]


def rotate_backups(backup_dir: Path, policy: RotationPolicy, *, now: datetime,
                   cancelled: Cancellation = None, known_valid: Sequence[BackupInfo] | None = None) -> RotationResult:
    """Löscht nur gültige, ungeschützte Generationen außerhalb der Fenster; nie die letzte intakte.

    Die Fenster zählen vorhandene gültige Generationen, keine Kalendertage ab `now`. Generationen
    aus der Zukunft von `now` (Uhr verstellt) belegen keinen Platz und bleiben erhalten.
    Der Server kann die Vollprüfergebnisse desselben Sicherungslaufs als `known_valid` übergeben.
    """
    if known_valid is None:
        valid = list_backups(backup_dir, cancelled=cancelled).valid
    else:
        backup_dir = plain_path(backup_dir)
        if any(info.path.parent != backup_dir for info in known_valid):
            raise BackupError("Prüfergebnisse gehören nicht zum Sicherungsordner")
        valid = sorted(known_valid, key=_order, reverse=True)
    if not valid:
        return RotationResult((), ())
    if _manual_backup_ancestor(valid[0].path.parent):
        return RotationResult(tuple(i.path for i in valid), ())
    regular = [i for i in valid if i.reason not in PROTECTED_REASONS
               and _local_time(i.created_at) <= _local_time(now)]
    keep = {i.path for i in valid} - {i.path for i in regular}
    keep.update(i.path for i in _select(regular, lambda t: t.date(), policy.daily))
    keep.update(i.path for i in _select(regular, lambda t: t.isocalendar()[:2], policy.weekly))
    keep.update(i.path for i in _select(regular, lambda t: (t.year, t.month), policy.monthly))
    keep = keep or {valid[0].path}
    deleted: list[Path] = []
    errors: list[str] = []
    for info in valid:
        _check_cancelled(cancelled)
        if info.path in keep:
            continue
        try:
            plain_path(info.path)
            if _manual_backup_in_tree(info.path):
                keep.add(info.path)
                continue
            retired = info.path.with_name(f".retired-{info.path.name}")
            if os.path.lexists(retired):
                raise OSError(f"Beiseitegelegte Generation existiert bereits: {retired.name}")
            info.path.rename(retired)
            _fsync_dir(backup_dir)
            shutil.rmtree(retired)
            deleted.append(info.path)
        except OSError as exc:
            errors.append(f"{info.path.name}: {exc}")
    if errors:
        raise BackupError(f"Rotation unvollständig: {'; '.join(errors)}")
    return RotationResult(tuple(i.path for i in valid if i.path in keep), tuple(deleted))


# --- Restore -----------------------------------------------------------------------------
def _refuse_manual_restore_destination(path: Path) -> None:
    manual = _manual_backup_ancestor(path)
    if manual is not None:
        raise RestoreRefused(f"Restore würde eine manuelle Sicherung verändern: {manual}")


def _refuse_manual_restore_cleanup(paths: Iterable[Path]) -> None:
    for path in paths:
        manual = _manual_backup_in_tree(path)
        if manual is not None:
            raise RestoreRefused(f"Restore würde eine manuelle Sicherung entfernen: {manual}")


def _live_paths(target: Path) -> list[Path]:
    return [target / name for name in _LIVE_NAMES if os.path.lexists(target / name)]


def _has_data(target: Path) -> bool:
    for path in _live_paths(target):
        if path.name != FILES_DIR or path.is_symlink() or not path.is_dir() or any(path.iterdir()):
            return True
    return False


def _safety_backup(target: Path, safety_dir: Path, now: datetime) -> Path:
    """Sichert den Bestand vollständig oder gar nicht: Scheitert das, bleibt das Ziel unberührt."""
    files = target / FILES_DIR
    plain_path(files)
    extras = {p.relative_to(files).as_posix(): p for p in tree_files(files)} if files.is_dir() else {}
    # Restore verlangt exklusiven Zugriff: DB und gegebenenfalls WAL können stabil kopiert
    # werden. SQLite darf vor dem Journal nur an dieser Kopie SHM/WAL anlegen oder ändern.
    with TemporaryDirectory(prefix="localdarts-pre-restore-") as temporary:
        directory = Path(temporary).resolve(strict=False)
        copied_db = directory / DB_NAME
        shutil.copyfile(target / DB_NAME, copied_db)
        wal = target / f"{DB_NAME}-wal"
        if wal.exists():
            shutil.copyfile(wal, directory / wal.name)
        return _create_backup(copied_db, safety_dir, now=now, extras=lambda: extras, reason="pre-restore").path


def _stage(gen: Path, staging: Path, manifest: dict) -> None:
    """Nur geprüfte Manifest-Einträge kopieren und die Kopie erneut gegen das Manifest prüfen."""
    (staging / FILES_DIR).mkdir()
    for rel, meta in manifest["files"].items():
        if not _safe_rel(rel):  # bereits von verify abgewiesen; zweite Sperre vor dem Schreiben
            raise UnverifiedBackupError(f"Unzulässiger Pfad im Manifest: {rel!r}")
        copy = staging / rel
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(gen / rel, copy)
        _fsync_file(copy)
        if _sha256(copy) != meta["sha256"]:
            raise BackupError(f"Kopie weicht vom Manifest ab: {rel}")
        _fsync_dir(copy.parent)
    _fsync_dir(staging / FILES_DIR)


def _remove_live(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif os.path.lexists(path):
        path.unlink()


def recover_interrupted_restore(target: Path) -> RecoveryResult:
    """Journalgesteuerter Rückbau; konsumierte Altpfade werden nie erneut gelöscht.

    Ein fehlender Altpfad bedeutet: noch nicht verschoben oder bereits zurückgesetzt.
    Das Journal bleibt bis zum Abschluss aller unabhängigen Schritte bestehen.
    """
    target = Path(os.path.abspath(target)).resolve(strict=False)
    journal = target / JOURNAL_NAME
    if not os.path.lexists(journal):
        return RecoveryResult(target, False)
    _refuse_manual_restore_destination(target)
    try:
        data = json.loads(journal.read_text(encoding="utf-8"))
        token = data["token"]
        originals = data["originals"]
        if (data["version"] != 1 or data["intent"] != "restore"
                or not isinstance(token, str) or len(token) != 32
                or any(c not in "0123456789abcdef" for c in token)
                or not isinstance(data["generation"], str)
                or not isinstance(originals, list)
                or any(name not in _LIVE_NAMES for name in originals)
                or len(set(originals)) != len(originals)):
            raise ValueError("Journalinhalt ungültig")
        old = target / f".restore-old-{token}"
        staging = target / f".restore-new-{token}"
        if journal.is_symlink() or old.is_symlink() or staging.is_symlink():
            raise ValueError("Journalpfade sind Verknüpfungen")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BackupError(f"Restore-Journal nicht lesbar: {exc}") from exc
    replaceable = [target / name for name in _LIVE_NAMES if name not in originals or os.path.lexists(old / name)]
    _refuse_manual_restore_cleanup([staging, *replaceable])
    errors: list[OSError] = []
    for name in _LIVE_NAMES:
        original, held = target / name, old / name
        if name in originals and os.path.lexists(held):
            try:
                _remove_live(original)
            except OSError as exc:
                errors.append(exc)
            # Auch nach gescheitertem Entfernen alle Rückverschiebungen versuchen.
            try:
                os.replace(held, original)
                _fsync_dir(old)
                _fsync_dir(target)
            except OSError as exc:
                errors.append(exc)
        elif name not in originals:
            try:
                _remove_live(original)
            except OSError as exc:
                errors.append(exc)
        elif not os.path.lexists(original):
            errors.append(OSError(f"Altbestand fehlt: {name}"))
    try:
        if staging.exists():
            shutil.rmtree(staging)
    except OSError as exc:
        errors.append(exc)
    try:
        if old.exists():
            old.rmdir()
    except OSError as exc:
        errors.append(exc)
    if errors:
        raise BackupError("Rückbau unvollständig: " + "; ".join(map(str, errors))) from errors[0]
    _fsync_dir(target)
    try:
        journal.unlink()
        _fsync_dir(target)
    except OSError as exc:
        raise BackupError(f"Journalabschluss fehlgeschlagen: {exc}") from exc
    return RecoveryResult(target, True)


def _swap(target: Path, staging: Path, old: Path, gen: Path) -> None:
    """Fsync-Journal vor dem ersten Tausch; Journalentfernung ist der Commitpunkt."""
    old.mkdir()
    originals = [p.name for p in _live_paths(target)]
    journal = target / JOURNAL_NAME
    with journal.open("x", encoding="utf-8") as handle:
        json.dump({"version": 1, "intent": "restore", "token": old.name.removeprefix(".restore-old-"),
                   "generation": str(gen.resolve()), "originals": originals}, handle)
        handle.flush()
    _fsync_file(journal)
    _fsync_dir(target)
    try:
        for name in originals:
            os.replace(target / name, old / name)
            _fsync_dir(old)
            _fsync_dir(target)
        for name in (DB_NAME, FILES_DIR):
            os.replace(staging / name, target / name)
            _fsync_dir(target)
        journal.unlink()
        _fsync_dir(target)
    except OSError as exc:
        detail = ""
        try:
            recover_interrupted_restore(target)
        except BackupError as rollback:
            detail = f"; {rollback}"
        raise BackupError(f"Ziel nicht ersetzbar, ist der Store noch geöffnet? {exc}{detail}") from exc


def restore_backup(
    path: Path,
    target: Path,
    *,
    overwrite: bool = False,
    now: datetime | None = None,
    safety_dir: Path | None = None,
    allow_local_backups: bool = False,
) -> RestoreResult:
    """Stellt eine geprüfte Generation nach `target` her. Der Store auf `target` muss geschlossen sein."""
    target = Path(os.path.abspath(target)).resolve(strict=False)
    _refuse_manual_restore_destination(target)
    try:
        path = plain_path(Path(path))
        if safety_dir is not None:
            safety_dir = plain_path(Path(safety_dir))
    except OSError as exc:
        raise RestoreRefused(str(exc)) from exc
    gen = path.resolve(strict=False)
    safety = safety_dir.resolve(strict=False) if safety_dir is not None else gen.parent
    managed = target / BACKUP_DIR if allow_local_backups else None
    if ((gen.is_relative_to(target) and not (gen.parent == managed and gen.name.startswith(_GENERATION_PREFIX)))
            or (safety.is_relative_to(target) and safety != managed)):
        raise RestoreRefused("Quellgeneration und Vorsicherung müssen außerhalb des Ziels liegen")
    if os.path.lexists(target / JOURNAL_NAME):
        raise RestoreInterruptedError(f"Restore zuerst zurückbauen: {target}")
    if (target / DB_NAME).is_symlink():
        raise RestoreRefused(f"Ziel-Datenbank ist eine symbolische Verknüpfung: {target / DB_NAME}")
    verdict, manifest = _inspect(gen)
    if verdict.schema_version is not None and verdict.schema_version > SCHEMA_VERSION:
        raise IncompatibleSchemaError(f"Schemaversion {verdict.schema_version} ist neuer als unterstützt")
    if not verdict.ok or manifest is None:
        raise UnverifiedBackupError(f"Generation ungeprüft: {'; '.join(verdict.problems)}")
    has_data = _has_data(target)
    if has_data and not overwrite:
        raise TargetExistsError(f"Ziel enthält bereits Daten: {target}")
    _refuse_manual_restore_cleanup(_live_paths(target))
    token = uuid.uuid4().hex
    staging, old = target / f".restore-new-{token}", target / f".restore-old-{token}"
    previous = None
    try:
        if has_data:
            _refuse_manual_restore_destination(safety)
            previous = _safety_backup(target, safety, now or datetime.now())
        staging.mkdir(parents=True)
        try:
            _stage(gen, staging, manifest)
            _swap(target, staging, old, gen)
        finally:
            if not os.path.lexists(target / JOURNAL_NAME):
                shutil.rmtree(staging, ignore_errors=True)
    except OSError as exc:
        raise BackupError(f"Restore fehlgeschlagen: {exc}") from exc
    shutil.rmtree(old, ignore_errors=True)
    return RestoreResult(target / DB_NAME, target / FILES_DIR, previous)
