"""Backup/Restore (PK-09): verifizierte Generationen, Rotation, Restore. Nur Standardbibliothek.

Das Modul nutzt nie die Verbindung oder den Lock des Stores: Der Snapshot läuft über eine eigene
Nur-Lese-Verbindung im WAL-Betrieb. Ein laufender Wurf wird so weder blockiert noch kann ein
Backup-Fehler den Store sperren. Aufrufer starten Backups außerhalb des Spielpfads.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import time
import uuid
from collections.abc import Iterable, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from importlib import metadata
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from localdarts.game import Event, Match

from .store import SCHEMA_VERSION, EventStore, StorageError

FORMAT_VERSION = 1
DB_NAME = "localdarts.db"
MANIFEST_NAME = "manifest.json"
FILES_DIR = "files"
FAILURE_NAME = "failure.txt"
SELF_HASH_KEY = "manifest_sha256"
PROTECTED_REASONS = frozenset({"pre-update", "pre-migration", "pre-restore"})

_GENERATION_PREFIX = "backup-"
_TEMP_PREFIX = "tmp-"
_FAILED_PREFIX = "failed-"
_STALE_TEMP_SECONDS = 24 * 3600  # jüngere tmp-Ordner können zu einem laufenden Backup gehören
_CHUNK = 1024 * 1024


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


# --- Datei-Hilfen ------------------------------------------------------------------------
def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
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
    return f"{path.resolve().as_uri()}?{query}"


def _safe_name(name: str) -> bool:
    """Reiner Dateiname ohne Pfadanteile, unter POSIX- wie Windows-Regeln."""
    if not name or name in {".", ".."} or "\x00" in name or ":" in name:
        return False
    return PurePosixPath(name).name == name and PureWindowsPath(name).name == name


def _safe_rel(rel: str) -> bool:
    if rel == DB_NAME:
        return True
    head, sep, tail = rel.partition("/")
    return head == FILES_DIR and bool(sep) and _safe_name(tail)


def _self_hash(manifest: dict) -> str:
    """Erkennt Beschädigung des Manifests selbst (kein Schutz gegen gezielte Fälschung)."""
    body = {key: value for key, value in manifest.items() if key != SELF_HASH_KEY}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _app_version() -> str:
    try:
        return metadata.version("localdarts")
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


def _parse_time(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _check_manifest_fields(manifest: dict, problems: list[str]) -> None:
    if manifest.get(SELF_HASH_KEY) != _self_hash(manifest):
        problems.append("Manifest-Prüfsumme stimmt nicht")
    if manifest.get("format_version") != FORMAT_VERSION:
        problems.append(f"Unbekannte Formatversion: {manifest.get('format_version')!r}")
    if _parse_time(manifest.get("created_at")) is None:
        problems.append("Zeitpunkt im Manifest fehlt oder ist unlesbar")
    for key in ("app_version", "reason"):
        if not isinstance(manifest.get(key), str):
            problems.append(f"Manifestfeld {key} fehlt")


def _check_files(gen: Path, manifest: dict, problems: list[str]) -> None:
    declared = manifest["files"]
    if DB_NAME not in declared:
        problems.append("Datenbank nicht im Manifest")
    if (gen / FILES_DIR).is_symlink():
        problems.append("files ist eine Verknüpfung")
    for rel, meta in declared.items():
        if not _safe_rel(rel):
            problems.append(f"Unzulässiger Pfad im Manifest: {rel!r}")  # wird nie angefasst
            continue
        path = gen / rel
        if path.is_symlink() or not path.is_file():
            problems.append(f"Datei fehlt: {rel}")
            continue
        if not isinstance(meta, dict):
            problems.append(f"Manifesteintrag ungültig: {rel}")
            continue
        try:
            if path.stat().st_size != meta.get("size"):
                problems.append(f"Größe weicht ab: {rel}")
            elif _sha256(path) != meta.get("sha256"):
                problems.append(f"Prüfsumme weicht ab: {rel}")
        except OSError as exc:
            problems.append(f"Datei nicht lesbar: {rel}: {exc}")
    for folder, _, names in os.walk(gen):
        for name in names:
            rel = (Path(folder) / name).relative_to(gen).as_posix()
            if rel != MANIFEST_NAME and rel not in declared:
                problems.append(f"Nicht deklarierte Datei: {rel}")


def _check_events(conn: sqlite3.Connection, problems: list[str]) -> None:
    """Dieselbe Sicht wie `EventStore.load_match`: lückenlose seq, lesbare Daten, Replay gelingt."""
    if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
        problems.append("Events ohne zugehöriges Match")
    for (match_id,) in conn.execute("SELECT match_id FROM matches ORDER BY rowid").fetchall():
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
            Match.replay(
                tuple(Event(seq=s, type=t, at=a, command_id=c, data=json.loads(d)) for s, t, a, c, d in rows)
            )
        except Exception as exc:  # noqa: BLE001 - jeder Replay-Fehler macht die Generation ungültig
            problems.append(f"Replay von {match_id} scheitert: {exc}")


def _check_db(path: Path, problems: list[str]) -> int | None:
    """Liest nur (immutable): Die Prüfung legt keine -wal/-shm an und ändert die Generation nie."""
    try:
        with closing(sqlite3.connect(_db_uri(path, "mode=ro&immutable=1"), uri=True)) as conn:
            result = [row[0] for row in conn.execute("PRAGMA integrity_check").fetchall()]
            if result != ["ok"]:
                problems.append(f"integrity_check: {result[:3]}")
                return None
            row = conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
            if row is None:
                problems.append("Schemaversion fehlt")
                return None
            version = int(row[0])
            if version > SCHEMA_VERSION:
                problems.append(f"Schemaversion {version} ist neuer als unterstützt ({SCHEMA_VERSION})")
                return version
            EventStore._verify_schema(conn)
            _check_events(conn, problems)
            return version
    except (sqlite3.Error, StorageError, ValueError) as exc:
        problems.append(f"Datenbank nicht lesbar: {exc}")
        return None


def _inspect(gen: Path) -> tuple[VerifyResult, dict | None]:
    problems: list[str] = []
    if not gen.is_dir():
        return VerifyResult(False, ("Generation nicht gefunden",), None), None
    manifest = _read_manifest(gen, problems)
    if manifest is not None:
        _check_manifest_fields(manifest, problems)
        _check_files(gen, manifest, problems)
    db_version = None
    if (gen / DB_NAME).is_file():
        db_version = _check_db(gen / DB_NAME, problems)
    else:
        problems.append("Datenbank fehlt")
    stated = manifest.get("schema_version") if manifest else None
    if manifest is not None and db_version is not None and stated != db_version:
        problems.append(f"Schemaversion im Manifest ({stated!r}) passt nicht zur Datenbank ({db_version})")
    versions = [v for v in (db_version, stated) if isinstance(v, int) and not isinstance(v, bool)]
    return VerifyResult(not problems, tuple(problems), max(versions, default=None)), manifest


def verify_backup(path: Path) -> VerifyResult:
    """Prüft Manifest, Prüfsummen, Vollständigkeit, SQLite-Integrität, Schema und Replay. Ändert nichts."""
    return _inspect(Path(path))[0]


# --- Erstellen ---------------------------------------------------------------------------
def _snapshot(source: Path, dest: Path) -> int:
    """Online-Backup als genau ein Schritt: Lesesnapshot, endet an einem Commit. Ergebnis ohne WAL."""
    with closing(sqlite3.connect(_db_uri(source, "mode=ro"), uri=True, timeout=5.0)) as src:
        with closing(sqlite3.connect(str(dest), isolation_level=None)) as out:
            src.backup(out)
            if out.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower() != "delete":
                raise BackupError("Snapshot lässt sich nicht aus dem WAL-Modus lösen")
            row = out.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
    if row is None:
        raise BackupError("Quelle enthält keine Schemaversion")
    return int(row[0])


def _copy_extras(extra_files: Sequence[Path], files_dir: Path) -> None:
    names: set[str] = set()
    files_dir.mkdir()
    for raw in extra_files:
        source = Path(raw)
        if not _safe_name(source.name):
            raise BackupError(f"Unzulässiger Dateiname: {source}")
        if source.name.casefold() in names:
            raise BackupError(f"Dateiname doppelt: {source.name}")
        names.add(source.name.casefold())
        if not source.is_file():
            raise BackupError(f"Datei fehlt: {source}")
        shutil.copyfile(source, files_dir / source.name)
        _fsync_file(files_dir / source.name)
    _fsync_dir(files_dir)


def _build(source: Path, work: Path, now: datetime, extra_files: Sequence[Path], reason: str) -> dict:
    schema_version = _snapshot(source, work / DB_NAME)
    _fsync_file(work / DB_NAME)
    _copy_extras(extra_files, work / FILES_DIR)
    entries = [work / DB_NAME, *sorted((work / FILES_DIR).iterdir())]
    manifest = {
        "format_version": FORMAT_VERSION,
        "schema_version": schema_version,
        "created_at": now.isoformat(),
        "app_version": _app_version(),
        "reason": reason,
        "files": {
            p.relative_to(work).as_posix(): {"sha256": _sha256(p), "size": p.stat().st_size} for p in entries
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


def _mark_failed(work: Path, error: BaseException) -> None:
    """Best effort: Auch ein nicht umbenennbarer tmp-Ordner wird als Fehlversuch gelistet."""
    try:
        (work / FAILURE_NAME).write_text(f"{type(error).__name__}: {error}", encoding="utf-8")
        os.rename(work, work.with_name(_FAILED_PREFIX + work.name.removeprefix(_TEMP_PREFIX)))
    except OSError:
        pass


def _purge_attempts(backup_dir: Path) -> None:
    """Fehlversuche entfernen; junge tmp-Ordner bleiben, sie können zu einem laufenden Backup gehören."""
    limit = time.time() - _STALE_TEMP_SECONDS
    for entry in backup_dir.iterdir():
        try:
            if entry.is_symlink() or not entry.is_dir():
                continue
            stale = entry.name.startswith(_TEMP_PREFIX) and entry.stat().st_mtime < limit
            if stale or entry.name.startswith(_FAILED_PREFIX):
                shutil.rmtree(entry)
        except OSError:
            continue  # bleibt sichtbar, der nächste erfolgreiche Lauf versucht es erneut


def create_backup(
    store_or_db_path: EventStore | Path | str,
    backup_dir: Path,
    *,
    now: datetime,
    extra_files: Iterable[Path] = (),
    reason: str = "scheduled",
) -> BackupResult:
    source = store_or_db_path._path if isinstance(store_or_db_path, EventStore) else Path(store_or_db_path)
    backup_dir = Path(backup_dir)
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        work = backup_dir / f"{_TEMP_PREFIX}{uuid.uuid4().hex}"
        work.mkdir()
    except OSError as exc:
        raise BackupError(f"Backup-Ordner nicht nutzbar: {exc}") from exc
    try:
        manifest = _build(source, work, now, tuple(extra_files), reason)
        verdict, _ = _inspect(work)
        if not verdict.ok:
            raise BackupError(f"Prüfung gescheitert: {'; '.join(verdict.problems)}")
        path = _publish(work, backup_dir, now)
    except BackupError as exc:
        _mark_failed(work, exc)
        raise
    except (sqlite3.Error, OSError, ValueError) as exc:
        _mark_failed(work, exc)
        raise BackupError(f"Sicherung fehlgeschlagen: {exc}") from exc
    except BaseException as exc:
        _mark_failed(work, exc)
        raise
    _purge_attempts(backup_dir)
    return BackupResult(path, manifest, now)


# --- Bestand -----------------------------------------------------------------------------
def _failure_info(path: Path) -> BackupInfo:
    try:
        text = (path / FAILURE_NAME).read_text(encoding="utf-8")
    except (OSError, ValueError):
        text = "Abgebrochen oder noch laufend"
    return BackupInfo(path, None, None, (text,))


def _order(info: BackupInfo) -> tuple[datetime, str]:
    return info.created_at or datetime.min, info.path.name


def list_backups(backup_dir: Path) -> BackupListing:
    """Prüft jede Generation vollständig; neueste zuerst. Fremde Einträge werden ignoriert."""
    backup_dir = Path(backup_dir)
    if not backup_dir.is_dir():
        return BackupListing((), (), ())
    valid: list[BackupInfo] = []
    defective: list[BackupInfo] = []
    failed: list[BackupInfo] = []
    for entry in sorted(backup_dir.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        if entry.name.startswith((_TEMP_PREFIX, _FAILED_PREFIX)):
            failed.append(_failure_info(entry))
        elif entry.name.startswith(_GENERATION_PREFIX):
            verdict, manifest = _inspect(entry)
            data = manifest or {}
            reason = data.get("reason")
            info = BackupInfo(
                entry,
                _parse_time(data.get("created_at")),
                reason if isinstance(reason, str) else None,
                verdict.problems,
            )
            (valid if verdict.ok else defective).append(info)
    return BackupListing(
        tuple(sorted(valid, key=_order, reverse=True)),
        tuple(sorted(defective, key=_order, reverse=True)),
        tuple(failed),
    )


def due_daily_backup(backup_dir: Path, *, now: datetime, changed_since_last: bool) -> bool:
    """Fällig bei Änderung, wenn am Kalendertag von `now` noch keine gültige Generation entstand."""
    if not changed_since_last:
        return False
    return all(info.created_at.date() != now.date() for info in list_backups(backup_dir).valid)


def _select(infos: Sequence[BackupInfo], key, count: int) -> list[BackupInfo]:
    """Je Zeitraum die neueste Generation, für die `count` neuesten Zeiträume mit Generation."""
    newest: dict[Any, BackupInfo] = {}
    for info in infos:  # neueste zuerst
        newest.setdefault(key(info.created_at), info)
    return list(newest.values())[:count]


def rotate_backups(backup_dir: Path, policy: RotationPolicy, *, now: datetime) -> RotationResult:
    """Löscht nur gültige, ungeschützte Generationen außerhalb der Fenster; nie die letzte intakte.

    Die Fenster zählen vorhandene gültige Generationen, keine Kalendertage ab `now`. Generationen
    aus der Zukunft von `now` (Uhr verstellt) belegen keinen Platz und bleiben erhalten.
    """
    valid = list_backups(backup_dir).valid
    if not valid:
        return RotationResult((), ())
    regular = [i for i in valid if i.reason not in PROTECTED_REASONS and i.created_at <= now]
    keep = {i.path for i in valid} - {i.path for i in regular}
    keep.update(i.path for i in _select(regular, lambda t: t.date(), policy.daily))
    keep.update(i.path for i in _select(regular, lambda t: t.isocalendar()[:2], policy.weekly))
    keep.update(i.path for i in _select(regular, lambda t: (t.year, t.month), policy.monthly))
    keep = keep or {valid[0].path}
    deleted: list[Path] = []
    errors: list[str] = []
    for info in valid:
        if info.path in keep:
            continue
        try:
            shutil.rmtree(info.path)
            deleted.append(info.path)
        except OSError as exc:  # Reste erscheinen danach als defekt und bleiben sichtbar
            errors.append(f"{info.path.name}: {exc}")
    if errors:
        raise BackupError(f"Rotation unvollständig: {'; '.join(errors)}")
    return RotationResult(tuple(i.path for i in valid if i.path in keep), tuple(deleted))


# --- Restore -----------------------------------------------------------------------------
def _live_paths(target: Path) -> list[Path]:
    names = (DB_NAME, f"{DB_NAME}-wal", f"{DB_NAME}-shm", FILES_DIR)
    return [target / name for name in names if os.path.lexists(target / name)]


def _has_data(target: Path) -> bool:
    for path in _live_paths(target):
        if path.name != FILES_DIR or path.is_symlink() or not path.is_dir() or any(path.iterdir()):
            return True
    return False


def _safety_backup(target: Path, safety_dir: Path, now: datetime) -> Path:
    """Sichert den Bestand vollständig oder gar nicht: Scheitert das, bleibt das Ziel unberührt."""
    extras: list[Path] = []
    files = target / FILES_DIR
    if files.is_dir():
        extras = sorted(files.iterdir())
        if not all(p.is_file() and not p.is_symlink() for p in extras):
            raise BackupError(f"Nicht sicherbarer Inhalt in {files}")
    return create_backup(target / DB_NAME, safety_dir, now=now, extra_files=extras, reason="pre-restore").path


def _stage(gen: Path, staging: Path, manifest: dict) -> None:
    """Nur geprüfte Manifest-Einträge kopieren und die Kopie erneut gegen das Manifest prüfen."""
    (staging / FILES_DIR).mkdir(parents=True)
    for rel, meta in manifest["files"].items():
        if not _safe_rel(rel):  # bereits von verify abgewiesen; zweite Sperre vor dem Schreiben
            raise UnverifiedBackupError(f"Unzulässiger Pfad im Manifest: {rel!r}")
        copy = staging / rel
        shutil.copyfile(gen / rel, copy)
        _fsync_file(copy)
        if _sha256(copy) != meta["sha256"]:
            raise BackupError(f"Kopie weicht vom Manifest ab: {rel}")
    _fsync_dir(staging / FILES_DIR)


def _swap(target: Path, staging: Path, old: Path) -> None:
    """Altbestand beiseite (samt -wal/-shm), dann neue Dateien hinein; bei Fehler alles zurück."""
    moved: list[tuple[Path, Path]] = []
    placed: list[Path] = []
    try:
        old.mkdir()
        for path in _live_paths(target):
            os.replace(path, old / path.name)
            moved.append((old / path.name, path))
        for name in (DB_NAME, FILES_DIR):
            os.replace(staging / name, target / name)
            placed.append(target / name)
    except OSError as exc:
        for path in placed:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        for held, original in reversed(moved):
            os.replace(held, original)
        old.rmdir()
        raise BackupError(f"Ziel nicht ersetzbar, ist der Store noch geöffnet? {exc}") from exc
    _fsync_dir(target)


def restore_backup(
    path: Path,
    target: Path,
    *,
    overwrite: bool = False,
    now: datetime | None = None,
    safety_dir: Path | None = None,
) -> RestoreResult:
    """Stellt eine geprüfte Generation nach `target` her. Der Store auf `target` muss geschlossen sein."""
    gen, target = Path(path), Path(target)
    verdict, manifest = _inspect(gen)
    if verdict.schema_version is not None and verdict.schema_version > SCHEMA_VERSION:
        raise IncompatibleSchemaError(f"Schemaversion {verdict.schema_version} ist neuer als unterstützt")
    if not verdict.ok or manifest is None:
        raise UnverifiedBackupError(f"Generation ungeprüft: {'; '.join(verdict.problems)}")
    has_data = _has_data(target)
    if has_data and not overwrite:
        raise TargetExistsError(f"Ziel enthält bereits Daten: {target}")
    token = uuid.uuid4().hex
    staging, old = target / f".restore-new-{token}", target / f".restore-old-{token}"
    previous = None
    try:
        if has_data:
            safety = Path(safety_dir) if safety_dir else gen.parent
            previous = _safety_backup(target, safety, now or datetime.now())
        _stage(gen, staging, manifest)
        _swap(target, staging, old)
    except OSError as exc:
        raise BackupError(f"Restore fehlgeschlagen: {exc}") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)
    return RestoreResult(target / DB_NAME, target / FILES_DIR, previous)
