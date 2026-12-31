"""SQLite-Eventstore: append-only, atomare Transaktionen, WAL, synchronous=FULL."""

from __future__ import annotations

import json
import logging
import os
import sys
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, closing, contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from localdarts.game import Event, EventType, Match, MatchConfig, MatchStatus
from localdarts.game.config import X01_RULE_OVERRIDES, validate_start_scores
from localdarts.game.modes.bull_off import VERSION as BULL_OFF
from localdarts.game.modes.registry import DEFAULT_MODE, mode_for
from localdarts.profile_fields import profile_rule_data

from . import ghosts, profiles, tournaments

SCHEMA_VERSION = 6  # D1+: Aufgaben im Turnier
# Invariante I-S: Nur diese Versionen werden geöffnet, gesichert und geprüft, und zwar vor jeder Änderung.
SUPPORTED_VERSIONS = (1, 2, 3, 4, 5, 6)

_SCHEMA_V1 = (
    "CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS matches (match_id TEXT PRIMARY KEY, config_json TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS events (
        match_id TEXT NOT NULL REFERENCES matches(match_id),
        seq INTEGER NOT NULL,
        type TEXT NOT NULL,
        at REAL NOT NULL,
        command_id TEXT NOT NULL,
        data_json TEXT NOT NULL,
        PRIMARY KEY (match_id, seq))""",
    """CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
        BEGIN SELECT RAISE(ABORT, 'events ist append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
        BEGIN SELECT RAISE(ABORT, 'events ist append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS events_no_replace BEFORE INSERT ON events
        WHEN EXISTS (SELECT 1 FROM events WHERE match_id = NEW.match_id AND seq = NEW.seq)
        BEGIN SELECT RAISE(ABORT, 'events ist append-only'); END""",
)

# PK-19a: Bestätigungsmodus. Append-only wie `events`; fachlich unabhängig vom Spielkern.
_SCHEMA_V2 = (
    """CREATE TABLE IF NOT EXISTS annotations (
        match_id TEXT NOT NULL REFERENCES matches(match_id),
        seq INTEGER NOT NULL,
        annotation_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        key TEXT NOT NULL,
        at REAL NOT NULL,
        event_seq INTEGER NOT NULL,
        data_json TEXT NOT NULL,
        PRIMARY KEY (match_id, seq),
        UNIQUE (match_id, annotation_id))""",
    """CREATE TRIGGER IF NOT EXISTS annotations_no_update BEFORE UPDATE ON annotations
        BEGIN SELECT RAISE(ABORT, 'annotations ist append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS annotations_no_delete BEFORE DELETE ON annotations
        BEGIN SELECT RAISE(ABORT, 'annotations ist append-only'); END""",
    # Lehnt jede vorhandene seq UND jede vorhandene annotation_id ab: auch INSERT OR REPLACE / REPLACE / UPSERT
    # über die UNIQUE-Kollision (Review 1, Befund 2). BEFORE INSERT läuft vor der Konfliktauflösung.
    """CREATE TRIGGER IF NOT EXISTS annotations_no_replace BEFORE INSERT ON annotations
        WHEN EXISTS (SELECT 1 FROM annotations WHERE match_id = NEW.match_id
                     AND (seq = NEW.seq OR annotation_id = NEW.annotation_id))
        BEGIN SELECT RAISE(ABORT, 'annotations ist append-only'); END""",
)
_SCHEMA_V3 = profiles.SCHEMA
_SCHEMA_V4 = tournaments.SCHEMA
_SCHEMA_V5 = tournaments.SCHEMA_V5
_SCHEMA_V6 = tournaments.SCHEMA_V6


def _schemas():
    return (_SCHEMA_V1, _SCHEMA_V2, _SCHEMA_V3, _SCHEMA_V4, _SCHEMA_V5, _SCHEMA_V6)


def _catalog(conn: sqlite3.Connection) -> dict:
    """Alle Schemaobjekte (Typ, Tabelle, normalisierter SQL-Text); `sqlite_stat*`/`sqlite_sequence` zählen nicht."""
    return {
        name: (kind, table, " ".join(sql.split()) if sql else None)
        for kind, name, table, sql in conn.execute("SELECT type, name, tbl_name, sql FROM sqlite_master")
        if not name.startswith(("sqlite_stat", "sqlite_sequence"))
    }


def _reference_catalog(statements: Sequence[str]) -> dict:
    conn = sqlite3.connect(":memory:")
    try:
        for statement in statements:
            conn.execute(statement)
        return _catalog(conn)
    finally:
        conn.close()


_CATALOGS = {
    version: _reference_catalog([statement for schema in _schemas()[:version] for statement in schema])
    for version in SUPPORTED_VERSIONS
}

_COLUMNS_V2 = {
    "annotations": (
        ("match_id", "TEXT", 1),
        ("seq", "INTEGER", 2),
        ("annotation_id", "TEXT", 0),
        ("kind", "TEXT", 0),
        ("key", "TEXT", 0),
        ("at", "REAL", 0),
        ("event_seq", "INTEGER", 0),
        ("data_json", "TEXT", 0),
    ),
}

_COLUMNS = {
    "schema_meta": (("key", "TEXT", 1), ("value", "TEXT", 0)),
    "matches": (("match_id", "TEXT", 1), ("config_json", "TEXT", 0)),
    "events": (
        ("match_id", "TEXT", 1),
        ("seq", "INTEGER", 2),
        ("type", "TEXT", 0),
        ("at", "REAL", 0),
        ("command_id", "TEXT", 0),
        ("data_json", "TEXT", 0),
    ),
}

_INSERT_ANNOTATION = (
    "INSERT INTO annotations (match_id, seq, annotation_id, kind, key, at, event_seq, data_json) VALUES (?,?,?,?,?,?,?,?)"
)
_MAX_ANNOTATION_JSON = 65_536
_INSERT ="INSERT INTO events (match_id, seq, type, at, command_id, data_json) VALUES (?,?,?,?,?,?)"
_FINISHED_MATCH_PREFIX = "match_finished:"
_DIAGNOSTIC_CAPTURES = "setting:diagnostic_captures"
TOURNAMENT_TEMPLATE_PREFIX = "setting:tournament_template:"
HIDDEN_TOURNAMENT_PREFIX = "setting:hidden_tournament:"
DIAGNOSTIC_CAPTURE_BINDING = "diagnostic_capture_binding"
_SAVE_META = (
    "INSERT INTO schema_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value"
)
_logger = logging.getLogger(__name__)


def _terminal_marker(match_id: str, seq: int, status: MatchStatus | None) -> tuple[str, str] | None:
    if status in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN):
        return _FINISHED_MATCH_PREFIX + match_id, str(seq)
    return None


class StorageError(Exception):
    """Schreiben oder Lesen nicht bestätigt."""


class CorruptDatabaseError(StorageError):
    """Datei beschädigt oder inkonsistent; es wird nichts repariert."""


class RestoreInterruptedError(StorageError):
    """Offenes Restore-Journal; vor dem Öffnen explizit zurückbauen."""


@dataclass(frozen=True)
class Annotation:
    """Zusatzinformation zu einem Match (PK-19a). `event_seq` = letzte Spielevent-Sequenz beim Schreiben."""

    match_id: str
    seq: int
    annotation_id: str
    kind: str
    key: str
    at: float
    event_seq: int
    data: dict


@dataclass(frozen=True)
class MatchSummary:
    match_id: str
    players: tuple[str, ...]
    status: MatchStatus
    event_count: int
    rules_version: str = ""


def _is_git_dir(directory: Path) -> bool:
    if (directory / ".git").exists():
        return True
    # Bare-Repository: HEAD, objects und refs im selben Verzeichnis.
    return (directory / "HEAD").is_file() and (directory / "objects").is_dir() and (directory / "refs").is_dir()


def _inside_git_repo(path: Path) -> bool:
    return any(_is_git_dir(parent) for parent in (path.parent, *path.parent.parents))


def parse_version(value) -> int | None:
    """Schemaversion streng lesen: nur die kanonische Dezimalschreibweise einer positiven Zahl ("1", "2", "99").

    Alles andere ("0", "-1", "01", " 1", "+1", "1.0", leer, Zahl statt Text) ist None. `int()` allein war
    zu nachsichtig (Review 2, Befund 4)."""
    if type(value) is not str or not value.isascii() or not value.isdigit() or value.startswith("0"):
        return None
    return int(value)


def check_version(value) -> int:
    """Liefert eine unterstützte Version oder lehnt die Datei ab."""
    version = parse_version(value)
    if version is None:
        raise CorruptDatabaseError(f"Schemaversion nicht unterstuetzt: {value!r}")
    if version > SCHEMA_VERSION:
        raise StorageError(f"Schemaversion {value} ist neuer als unterstuetzt")
    if version not in SUPPORTED_VERSIONS:
        raise CorruptDatabaseError(f"Schemaversion nicht unterstuetzt: {value!r}")
    return version


def _is_corruption(exc: sqlite3.Error, *, schema_error: bool = False) -> bool:
    """Nur Format-, Integritaets- (und beim Oeffnen Schema-)Fehler gelten als Beschaedigung."""
    name = getattr(exc, "sqlite_errorname", None) or ""
    if name == "SQLITE_NOTADB" or name.startswith("SQLITE_CORRUPT"):
        return True
    return schema_error and name == "SQLITE_ERROR"


def _read_rows(conn: sqlite3.Connection, sql: str, args: tuple = ()) -> list:
    try:
        return conn.execute(sql, args).fetchall()
    except sqlite3.Error as exc:
        if _is_corruption(exc):
            raise CorruptDatabaseError(f"Datenbank beschädigt: {exc}") from exc
        raise StorageError(f"Lesen fehlgeschlagen: {exc}") from exc


def _event_from_row(row: tuple) -> Event:
    seq, event_type, at, command_id, data_json = row
    return Event(seq=seq, type=event_type, at=at, command_id=command_id, data=json.loads(data_json))


class _MatchReader:
    """Gemeinsame Abfragen und Dekodierung für Store und Lesetransaktion."""

    def __init__(self, read: Callable[[str, tuple], list], lock: AbstractContextManager) -> None:
        self._read = read
        self._lock = lock

    def _match_rows(self, match_id: str, query: str) -> list:
        with self._lock:
            if not self._read("SELECT 1 FROM matches WHERE match_id=?", (match_id,)):
                raise StorageError(f"Unbekanntes Match: {match_id}")
            return self._read(query, (match_id,))

    def load_events(self, match_id: str) -> tuple[Event, ...]:
        rows = self._match_rows(
            match_id, "SELECT seq, type, at, command_id, data_json FROM events WHERE match_id=? ORDER BY seq",
        )
        events = []
        for index, row in enumerate(rows):
            seq = row[0]
            if seq != index + 1:
                raise CorruptDatabaseError(f"Lücke in seq von {match_id}: erwartet {index + 1}, gefunden {seq}")
            try:
                events.append(_event_from_row(row))
            except ValueError as exc:
                raise CorruptDatabaseError(f"Event {match_id}/{seq} nicht lesbar") from exc
        if not events:
            raise CorruptDatabaseError(f"Match {match_id} ohne Events")
        return tuple(events)

    def load_annotations(self, match_id: str) -> tuple[Annotation, ...]:
        rows = self._match_rows(
            match_id, "SELECT seq, annotation_id, kind, key, at, event_seq, data_json FROM annotations "
            "WHERE match_id=? ORDER BY seq",
        )
        result = []
        for index, (seq, annotation_id, kind, key, at, event_seq, data_json) in enumerate(rows):
            if seq != index + 1:
                raise CorruptDatabaseError(f"Lücke in Annotationen von {match_id}: erwartet {index + 1}, gefunden {seq}")
            try:
                data = json.loads(data_json)
            except ValueError as exc:
                raise CorruptDatabaseError(f"Annotation {match_id}/{seq} nicht lesbar") from exc
            result.append(Annotation(match_id, seq, annotation_id, kind, key, at, event_seq, data))
        return tuple(result)

    def dartsets(self, match_id: str) -> dict[str, str]:
        rows = self._read("SELECT key, data_json FROM annotations WHERE match_id=? AND kind='dartset' ORDER BY seq",
                          (match_id,))
        latest = {player: json.loads(data)["name"] for player, data in rows}
        return {player: name for player, name in latest.items() if name}

    def diagnostic_capture_history(self, match_id: str, visit_id: str | None = None) -> list[dict]:
        query = "SELECT key, event_seq, data_json FROM annotations WHERE match_id=? AND kind=?"
        args = (match_id, DIAGNOSTIC_CAPTURE_BINDING)
        if visit_id is not None:
            query += " AND key=?"
            args += (visit_id,)
        rows = self._read(query + " ORDER BY seq", args)
        return [{"visit_id": visit, "event_seq": seq, "mode": json.loads(data)["mode"]}
                for visit, seq, data in rows]

    def profile_prefs(self, profile_id: str) -> dict:
        rows = self._read("SELECT prefs FROM profiles WHERE profile_id=?", (profile_id,))
        if not rows:
            raise profiles.ProfileError("profile_not_found")
        return json.loads(rows[0][0])

    def profile_matches(self, profile_id: str) -> list[tuple[str, str]]:
        return self._read(profiles.MATCH_LINKS +
                          " AND json_extract(e.data_json, '$.rules_version') IS NOT ? ORDER BY m.rowid",
                          (profile_id, BULL_OFF))

    def competitive_x01_versions(self) -> list[tuple[str, int]]:
        """Kandidaten mit vollständiger Profilbesetzung und ohne Testmodus."""
        return self._read("""
            SELECT m.match_id, (SELECT MAX(seq) FROM events WHERE match_id=m.match_id)
            FROM matches AS m
            CROSS JOIN events AS e ON e.match_id=m.match_id AND e.seq=1
            WHERE COALESCE(json_extract(e.data_json, '$.rules_version'), ?) = ?
              AND json_array_length(e.data_json, '$.players') >= 2
              AND json_type(e.data_json, '$.profiles') = 'object'
              AND NOT EXISTS (SELECT 1 FROM json_each(e.data_json, '$.profiles') WHERE value IS NULL)
              AND NOT EXISTS (
                  SELECT 1 FROM annotations AS a
                  WHERE a.match_id=m.match_id AND a.kind='session_meta'
                    AND json_extract(a.data_json, '$.confirmation_mode') = 1
              )
            ORDER BY m.rowid
            """, (DEFAULT_MODE, DEFAULT_MODE))

    def recent_terminal_profile_matches(self, profile_id: str, limit: int) -> list[tuple[str, str]]:
        return self._read(profiles.MATCH_LINKS + """
            AND json_extract(e.data_json, '$.rules_version') IS NOT ?
            AND EXISTS (
                SELECT 1 FROM schema_meta AS finished
                WHERE finished.key = ? || m.match_id AND finished.value = CAST(
                    (SELECT MAX(seq) FROM events WHERE match_id = m.match_id) AS TEXT
                )
            )
            ORDER BY m.rowid DESC LIMIT ?
            """, (profile_id, BULL_OFF, _FINISHED_MATCH_PREFIX, limit))


class EventStore:
    """Eine Verbindung, ein Lock: sicher für gemeinsamen Zugriff mehrerer Threads."""

    def __init__(self, path: Path, allow_in_repo: bool = False) -> None:
        supplied = Path(path)
        path = supplied.resolve()
        for parent in (supplied.parent, path.parent):
            if os.path.lexists(parent / ".restore-journal.json"):
                raise RestoreInterruptedError(f"Restore unterbrochen: {parent}")
        if not allow_in_repo and _inside_git_repo(path):
            raise StorageError(f"Datenstamm liegt in einem Git-Repository: {path}")
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._poisoned: StorageError | None = None
        self._stale: sqlite3.Connection | None = None
        self._tournament_results: dict[str, tuple[int, tournaments.TournamentResult]] = {}
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        EventStore._precheck(path)  # nur lesend: abgelehnte Dateien bleiben byte-identisch (auch -wal)
        try:
            conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        except sqlite3.Error as exc:
            raise StorageError(f"Datenbank nicht zu öffnen: {exc}") from exc
        try:
            self._initialize(conn, path)
        except StorageError:
            conn.close()
            raise
        except sqlite3.Error as exc:
            conn.close()
            if _is_corruption(exc, schema_error=True):
                raise CorruptDatabaseError(f"Datenbank beschädigt: {exc}") from exc
            raise StorageError(f"Datenbank nicht nutzbar: {exc}") from exc
        except BaseException:
            conn.close()
            raise
        self._conn = conn

    @contextmanager
    def read_snapshot(self) -> Iterator[_MatchReader]:
        """Eigene Nur-Lese-Verbindung. Eine WAL-Lesetransaktion hält den Stand über alle Abfragen fest."""
        with closing(sqlite3.connect(f"{self._path.as_uri()}?mode=ro", uri=True, isolation_level=None)) as conn, conn:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            yield _MatchReader(lambda sql, args: _read_rows(conn, sql, args), nullcontext())

    @staticmethod
    def _precheck(path: Path) -> None:
        """Prüfung einer vorhandenen Datei über eine Nur-Lese-Verbindung, vor jeder Schreibverbindung.

        Eine Schreibverbindung überträgt beim Schließen ein vorhandenes -wal in die Datei (Checkpoint) und ändert so
        auch eine abgelehnte Datei. Die Nur-Lese-Verbindung liest das -wal mit, schreibt aber nie; ein dabei neu
        angelegtes -shm wird bei Ablehnung wieder entfernt."""
        if not path.is_file() or path.stat().st_size == 0:
            return
        shm = Path(f"{path}-shm")
        had_shm = os.path.lexists(shm)
        rejected = True
        try:
            try:
                conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, check_same_thread=False)
            except sqlite3.Error as exc:
                raise StorageError(f"Datenbank nicht zu öffnen: {exc}") from exc
            try:
                conn.execute("BEGIN")
                result = [row[0] for row in conn.execute("PRAGMA integrity_check").fetchall()]
                if result != ["ok"]:
                    raise CorruptDatabaseError(f"integrity_check: {result[:3]}")
                if conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone()[0]:
                    EventStore._verify_schema(conn)
            except sqlite3.Error as exc:
                if _is_corruption(exc, schema_error=True):
                    raise CorruptDatabaseError(f"Datenbank beschädigt: {exc}") from exc
                raise StorageError(f"Datenbank nicht nutzbar: {exc}") from exc
            finally:
                conn.close()
            rejected = False
        finally:
            if rejected and not had_shm:
                try:
                    shm.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def _initialize(conn: sqlite3.Connection, path: Path) -> None:
        conn.execute("BEGIN")
        try:
            result = [row[0] for row in conn.execute("PRAGMA integrity_check").fetchall()]
            if result != ["ok"]:
                raise CorruptDatabaseError(f"integrity_check: {result[:3]}")
            existing = conn.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' LIMIT 1").fetchone()
            # Schemaversion und Katalog aus demselben Stand lesen, bevor die Datei geändert wird.
            version = EventStore._verify_schema(conn) if existing else None
        finally:
            conn.execute("ROLLBACK")
        row = conn.execute("PRAGMA journal_mode=WAL").fetchone()
        journal_mode = row[0] if row else None
        if journal_mode != "wal":
            raise StorageError(f"SQLite-WAL ist erforderlich. Tatsächlicher Journalmodus: {journal_mode!r}")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")
        if version is None:
            EventStore._create_schema(conn)
        elif version < SCHEMA_VERSION:
            EventStore._migrate(conn, path)
        EventStore._verify_schema(conn)

    @staticmethod
    def _create_schema(conn: sqlite3.Connection) -> None:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for schema in _schemas():
                for statement in schema:
                    conn.execute(statement)
            conn.execute(
                "INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            EventStore._verify_schema(conn)
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")

    @staticmethod
    def _migrate(conn: sqlite3.Connection, path: Path) -> None:
        """Nur exakt bestätigte Altformate, additiv, in genau einer Transaktion.

        Das Ergebnis wird vor dem COMMIT gegen die Sollstruktur geprüft; weicht es ab, wird zurückgerollt."""
        conn.execute("BEGIN IMMEDIATE")
        try:
            version = EventStore._verify_schema(conn)
            if version in (4, 5):
                # Der Schreiblock hält den Altstand bis zur Sicherung und Migration stabil.
                from datetime import datetime, timezone

                from .backup import BACKUP_DIR, BackupError, create_backup

                try:
                    create_backup(path, path.parent / BACKUP_DIR, now=datetime.now(timezone.utc),
                                  reason="pre-migration")
                except BackupError as exc:
                    raise StorageError(f"Sicherung vor Umstellung auf Schema {SCHEMA_VERSION} fehlgeschlagen: {exc}") from exc
            if version < SCHEMA_VERSION:
                for statements in _schemas()[version:]:
                    for statement in statements:
                        conn.execute(statement)
                conn.execute("UPDATE schema_meta SET value=? WHERE key='schema_version'", (str(SCHEMA_VERSION),))
                EventStore._verify_schema(conn)
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")

    @staticmethod
    def _verify_schema(conn: sqlite3.Connection) -> int:
        """Keine stille Reparatur: fehlende oder abweichende Schemaobjekte gelten als Beschädigung."""
        names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
        missing = {"schema_meta", "matches", "events", "events_no_update", "events_no_delete", "events_no_replace"} - names
        if missing:
            raise CorruptDatabaseError(f"Schema unvollstaendig, es fehlt: {sorted(missing)}")
        row = conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
        if row is None:
            raise CorruptDatabaseError("Schemaversion fehlt")
        version = check_version(row[0])
        expected_columns = dict(_COLUMNS)
        if version >= 2:
            lacking = {"annotations", "annotations_no_update", "annotations_no_delete", "annotations_no_replace"} - names
            if lacking:
                raise CorruptDatabaseError(f"Schema unvollstaendig, es fehlt: {sorted(lacking)}")
            expected_columns.update(_COLUMNS_V2)
        for table, expected in expected_columns.items():
            found = tuple((r[1], (r[2] or "").upper(), r[5]) for r in conn.execute(f"PRAGMA table_info({table})"))
            if found != expected:
                raise CorruptDatabaseError(f"Tabelle {table} weicht vom Schema ab: {found}")
        # Tatsaechliche Definitionen (Tabellen, Trigger, Indizes, fremde Objekte), nicht nur Namen und Spalten.
        reference = _CATALOGS[version]
        actual = _catalog(conn)
        if actual != reference:
            differing = sorted(name for name in {*actual, *reference} if actual.get(name) != reference.get(name))
            raise CorruptDatabaseError(f"Schemadefinition weicht vom Soll ab: {differing}")
        return version

    # --- Verwaltung -----------------------------------------------------------------
    def close(self) -> None:
        with self._lock:
            pending, self._conn = [c for c in (self._conn, self._stale) if c is not None], None
            self._stale = None
            for conn in pending:
                try:
                    conn.close()
                except sqlite3.Error:
                    self._stale = conn  # nur vermerken

    @property
    def lock(self) -> threading.RLock:
        """Gemeinsamer Lock: Sitzungen halten ihn über Sperrprüfung, Entscheidung und Schreiben."""
        return self._lock

    @property
    def poisoned(self) -> StorageError | None:
        """Ursache der dauerhaften Sperre, sonst None."""
        return self._poisoned

    def _db(self) -> sqlite3.Connection:
        if self._poisoned is not None:
            raise type(self._poisoned)(f"Store dauerhaft gesperrt: {self._poisoned}")
        if self._conn is None:
            raise StorageError("Store ist geschlossen")
        return self._conn

    def _transaction(self, work):
        """Führt `work(conn)` in genau einer Transaktion aus; jeder Fehler rollt alles zurück."""
        with self._lock:
            conn = self._db()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    result = work(conn)
                    conn.execute("COMMIT")
                    return result
                except BaseException:
                    self._rollback(conn, sys.exc_info()[1])
                    raise
            except StorageError:
                raise
            except sqlite3.Error as exc:
                raise self._wrap(exc, "Schreiben nicht bestätigt") from exc

    @staticmethod
    def _wrap(exc: sqlite3.Error, text: str) -> StorageError:
        if _is_corruption(exc):
            return CorruptDatabaseError(f"Datenbank beschädigt: {exc}")
        return StorageError(f"{text}: {exc}")

    def _rollback(self, conn, cause: BaseException | None = None) -> None:
        """Scheitert ROLLBACK, wird der Store dauerhaft gesperrt (kein Neuverbinden) und StorageError ausgelöst."""
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            return
        except sqlite3.Error as exc:
            corrupt = _is_corruption(exc) or (isinstance(cause, sqlite3.Error) and _is_corruption(cause))
            poison = (CorruptDatabaseError if corrupt else StorageError)(f"ROLLBACK fehlgeschlagen: {exc}")
            self._poisoned = poison
            self._conn = None
            try:
                conn.close()
            except sqlite3.Error:
                self._stale = conn  # Bereinigung bei close() erneut versuchen
            raise poison from exc

    def schema_version(self) -> int:
        rows = self._read("SELECT value FROM schema_meta WHERE key='schema_version'")
        if not rows:
            raise CorruptDatabaseError("Schemaversion fehlt")
        return check_version(rows[0][0])

    def diagnostic_captures(self) -> bool:
        rows = self._read("SELECT value FROM schema_meta WHERE key=?", (_DIAGNOSTIC_CAPTURES,))
        return bool(rows and rows[0][0] == "true")

    def set_diagnostic_captures(self, enabled: bool) -> None:
        self._transaction(lambda conn: conn.execute(_SAVE_META, (_DIAGNOSTIC_CAPTURES, json.dumps(enabled))))

    def tournament_template_rows(self) -> list:
        rows = self._read("SELECT key, value FROM schema_meta WHERE key GLOB ?", (TOURNAMENT_TEMPLATE_PREFIX + "*",))
        return [(key.removeprefix(TOURNAMENT_TEMPLATE_PREFIX), value) for key, value in rows]

    def tournament_template_json(self, template_id: str) -> str | None:
        rows = self._read("SELECT value FROM schema_meta WHERE key=?", (TOURNAMENT_TEMPLATE_PREFIX + template_id,))
        return rows[0][0] if rows else None

    def save_tournament_template(self, template_id: str, data: dict) -> None:
        key = TOURNAMENT_TEMPLATE_PREFIX + template_id
        value = json.dumps(data, ensure_ascii=False, allow_nan=False)
        self._transaction(lambda conn: conn.execute(_SAVE_META, (key, value)))

    def delete_tournament_template(self, template_id: str) -> bool:
        key = TOURNAMENT_TEMPLATE_PREFIX + template_id
        return self._transaction(lambda conn: conn.execute("DELETE FROM schema_meta WHERE key=?", (key,)).rowcount) == 1

    def probe(self) -> None:
        """Probeschreiben in einer zurückgerollten Transaktion; StorageError bei Misserfolg."""
        with self._lock:
            conn = self._db()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    conn.execute("UPDATE schema_meta SET value=value WHERE key='schema_version'")
                finally:
                    self._rollback(conn, sys.exc_info()[1])
            except sqlite3.Error as exc:
                raise self._wrap(exc, "Probeschreiben fehlgeschlagen") from exc

    # --- Schreiben ------------------------------------------------------------------
    @staticmethod
    def _rows(match_id: str, events: Sequence[Event]) -> list[tuple]:
        return [
            (
                match_id,
                e.seq,
                str(e.type),
                float(e.at),
                e.command_id,
                json.dumps(e.to_dict()["data"], ensure_ascii=False, allow_nan=False),
            )
            for e in events
        ]

    def _prepare_match(self, config: MatchConfig, events: Sequence[Event]) -> tuple[str, list[tuple], tuple[str, str] | None]:
        events = tuple(events)
        if not events or events[0].type != EventType.MATCH_STARTED:
            raise StorageError("Erstes Event muss MATCH_STARTED sein")
        for index, event in enumerate(events):
            if type(event.seq) is not int or event.seq != index + 1:
                raise StorageError("seq muss bei 1 beginnen und lückenlos aufsteigen")
            if not isinstance(event.command_id, str):
                raise StorageError("Event-Kommando-ID muss Text sein")
        try:
            rows = self._rows(config.match_id, events)
            stored_events = tuple(_event_from_row(row[1:]) for row in rows)
            started = MatchConfig.from_data(stored_events[0].data, validate_players=True)
            config_json = json.dumps(config.to_data(), ensure_ascii=False, allow_nan=False, sort_keys=True)
            started_json = json.dumps(started.to_data(), ensure_ascii=False, allow_nan=False, sort_keys=True)
            if config_json != started_json:
                raise ValueError("Konfiguration weicht ab")
            status = Match.replay(stored_events).status()
            marker = _terminal_marker(config.match_id, stored_events[-1].seq, status)
        except (AttributeError, IndexError, KeyError, OverflowError, TypeError, ValueError) as exc:
            raise StorageError(f"Startereignis oder initiales Eventlog ungültig: {exc}") from exc
        return config_json, rows, marker

    @staticmethod
    def _insert_match(conn, match_id: str, config_json: str, rows: list[tuple]) -> None:
        conn.execute("INSERT INTO matches (match_id, config_json) VALUES (?,?)", (match_id, config_json))
        conn.executemany(_INSERT, rows)

    def create_match(self, config: MatchConfig, events: Sequence[Event], *,
                     tournament_match: tournaments.TournamentMatch | None = None, test_mode: bool = False) -> None:
        config_json, rows, marker = self._prepare_match(config, events)

        def work(conn):
            if config.profiles is not None and tournament_match is None:
                profiles.validate_assignments(conn, config.players, config.profiles)
            self._insert_match(conn, config.match_id, config_json, rows)
            if tournament_match is not None:
                tournaments.link_match(conn, tournament_match, config.match_id)
            if marker:
                conn.execute(_SAVE_META, marker)
            if test_mode:
                conn.execute(_INSERT_ANNOTATION, (
                    config.match_id, 1, "sys:initial-test-mode", "session_meta", "", events[0].at, 1,
                    '{"confirmation_mode":true}',
                ))

        self._transaction(work)

    def validate_match_profiles(self, config: MatchConfig) -> None:
        with self._lock:
            if config.profiles is not None:
                profiles.validate_assignments(self._db(), config.players, config.profiles)
            if config.bots:
                for slot, player in enumerate(config.players, start=1):
                    if profile_id := config.bots.get(player, {}).get("profile_id"):
                        profiles.active_profile(self._db(), profile_id, slot)

    def lineup_config(self, match_id: str, slots: Sequence[tuple[int, str | None, str | None]],
                      rules: dict, *, use_profile_prefs: bool, bots_by_slot: dict[int, dict[str, int]],
                      ghosts_by_slot: dict[int, tuple[str, int]] | None = None,
                      teams: list[dict] | None = None) -> MatchConfig:
        with self._lock:
            ghost_slots = ghosts_by_slot or {}
            assignments, preferred = profiles.resolve_lineup(
                self._db(), [place for place in slots if place[0] not in bots_by_slot and place[0] not in ghost_slots],
            )
            if use_profile_prefs and preferred is None:
                raise ValueError("Für Profilregeln ist ein Profil erforderlich")
            handicap = {key: rules[key] for key in ("start_scores", *X01_RULE_OVERRIDES) if key in rules}
            start_scores = handicap.get("start_scores")
            common_rules = profile_rule_data(preferred) if use_profile_prefs else {
                key: value for key, value in rules.items() if key not in handicap
            }
            version = common_rules.get("rules_version", DEFAULT_MODE)
            if start_scores is not None:
                start_scores = validate_start_scores(version, start_scores, len(slots if teams is None else teams))
            bot_places = {slot: (f"Bot {bot['level']}", bot) for slot, bot in bots_by_slot.items()}
            if ghost_slots:
                if version != DEFAULT_MODE:
                    raise ValueError("Ghosts werden nur in X01 unterstützt")
                options = mode_for(version).validate({
                    key: value for key, value in common_rules.items() if key != "rules_version"
                })
                by_slot = {}
                if start_scores is not None:
                    if teams is None:
                        by_slot = {slot: score for (slot, _, _), score in zip(sorted(slots), start_scores, strict=True)}
                    else:
                        by_slot = {slot: score for team, score in zip(teams, start_scores, strict=True)
                                   for slot in team["players"]}
                reader = _MatchReader(self._read, self._lock)
                for slot, (profile_id, limit) in sorted(ghost_slots.items()):
                    name, _ = profiles.active_profile(self._db(), profile_id, slot)
                    ghost_rules = {**options, "start_score": by_slot.get(slot, options["start_score"])}
                    legs = ghosts.select_legs(reader, profile_id, ghost_rules, limit)
                    if not legs:
                        raise ghosts.NoMatchingGhostLeg(
                            f"Für Ghost von {name} gibt es kein passendes gewonnenes Leg mit diesem Startwert und diesen Ein-/Ausgangsregeln."
                        )
                    bot_places[slot] = (f"Ghost von {name}", {"profile_id": profile_id, "limit": limit, "legs": legs})
            bots = {}
            if bot_places:
                reserved = set(assignments)
                humans = iter(assignments.items())
                assignments = {}
                for slot, _, _ in sorted(slots):
                    if slot not in bot_places:
                        name, profile_id = next(humans)
                        assignments[name] = profile_id
                        continue
                    label, bot = bot_places[slot]
                    name = label
                    suffix = 2
                    while name in reserved:
                        name = f"{label} ({suffix})"
                        suffix += 1
                    reserved.add(name)
                    assignments[name] = None
                    bots[name] = bot
            data = {
                **common_rules,
                **handicap,
                "match_id": match_id, "players": tuple(assignments), "profiles": assignments,
                "bots": bots or None,
                "start_scores": start_scores,
            }
            if teams is not None:
                names = dict(zip((slot for slot, _, _ in sorted(slots)), assignments, strict=True))
                data["teams"] = [
                    {"name": team["name"], "players": [names[slot] for slot in team["players"]]}
                    for team in teams
                ]
            return MatchConfig(**data)

    def create_profile(self, fields: dict, at: float) -> dict:
        return self._transaction(lambda conn: profiles.create_profile(conn, fields, at))

    def update_profile(self, profile_id: str, changes: dict, at: float) -> dict:
        return self._transaction(lambda conn: profiles.update_profile(conn, profile_id, changes, at))

    def delete_profile(self, profile_id: str, at: float) -> None:
        self._transaction(lambda conn: profiles.delete_profile(conn, profile_id, at))

    def create_tournament(self, slots, rules: dict, seed: int | None, at: float, **options) -> str:
        return self._transaction(lambda conn: tournaments.create(conn, slots, rules, seed, at, **options))

    def tournament_ids(self, *, include_hidden: bool = True) -> tuple[str, ...]:
        if include_hidden:
            rows = self._read("SELECT tournament_id FROM tournaments ORDER BY rowid DESC")
        else:
            rows = self._read(
                "SELECT tournament_id FROM tournaments WHERE NOT EXISTS ("
                "SELECT 1 FROM schema_meta WHERE key=? || tournament_id AND value='true') ORDER BY rowid DESC",
                (HIDDEN_TOURNAMENT_PREFIX,),
            )
        return tuple(row[0] for row in rows)

    def hide_tournament(self, tournament_id: str) -> None:
        key = HIDDEN_TOURNAMENT_PREFIX + tournament_id
        self._transaction(lambda conn: conn.execute(_SAVE_META, (key, "true")))

    def unhide_tournament(self, tournament_id: str) -> None:
        key = HIDDEN_TOURNAMENT_PREFIX + tournament_id
        self._transaction(lambda conn: conn.execute("DELETE FROM schema_meta WHERE key=?", (key,)))

    def tournament_setup(self, tournament_id: str) -> dict | None:
        return tournaments.get(self._read, tournament_id)

    def tournament_journal(self, tournament_id: str) -> list:
        return tournaments.journal(self._read, tournament_id)

    def tournament_phase_journal(self, tournament_id: str) -> list:
        return tournaments.phase_journal(self._read, tournament_id)

    def tournament_withdrawals(self, tournament_id: str) -> list:
        return tournaments.withdrawals(self._read, tournament_id)

    def withdraw_tournament_participant(self, tournament_id: str, seed: int) -> None:
        self._transaction(lambda conn: tournaments.withdraw(conn, tournament_id, seed))

    def tournament_match_result(self, match_id: str) -> tournaments.TournamentResult:
        with self._lock:
            seq, = self._read("SELECT MAX(seq) FROM events WHERE match_id=?", (match_id,))[0]
            cached = self._tournament_results.get(match_id)
            if cached is not None and cached[0] == seq:
                return cached[1]
            match = self.load_match(match_id)
            result = tournaments.TournamentResult.from_view(match.state(), match.statistics)
            if result.status in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN):
                self._tournament_results[match_id] = (seq, result)
            else:
                self._tournament_results.pop(match_id, None)
            return result

    def tournament_for_match(self, match_id: str) -> str | None:
        rows = self._read(
            "SELECT tournament_id FROM tournament_log WHERE match_id=? UNION ALL "
            "SELECT tournament_id FROM tournament_phase_log WHERE match_id=?", (match_id, match_id),
        )
        return rows[0][0] if rows else None

    def abort_tournament(self, tournament_id: str) -> None:
        self._transaction(lambda conn: tournaments.abort(conn, tournament_id))

    def append(self, match_id: str, events: Sequence[Event], *, match_status: MatchStatus | None = None) -> None:
        if not events:
            # Store-Zustand und Match-Existenz gelten auch fuer den leeren Stapel.
            self._db()
            if not self._read("SELECT 1 FROM matches WHERE match_id=?", (match_id,)):
                raise StorageError(f"Unbekanntes Match: {match_id}")
            return
        rows = self._rows(match_id, events)

        def work(conn):
            if conn.execute("SELECT 1 FROM matches WHERE match_id=?", (match_id,)).fetchone() is None:
                raise StorageError(f"Unbekanntes Match: {match_id}")
            last = conn.execute("SELECT MAX(seq) FROM events WHERE match_id=?", (match_id,)).fetchone()[0] or 0
            for index, event in enumerate(events):
                if event.seq != last + 1 + index:
                    raise StorageError(f"seq {event.seq} passt nicht (erwartet {last + 1 + index})")
            conn.executemany(_INSERT, rows)
            if marker := _terminal_marker(match_id, last + len(rows), match_status):
                conn.execute(_SAVE_META, marker)

        self._transaction(work)

    def add_annotation(self, match_id: str, *, annotation_id: str, kind: str, key: str, at: float,
                       data: dict) -> Annotation | None:
        """Hängt eine Annotation an. `None`: `annotation_id` gibt es bereits (Wiederholung, keine Wirkung).

        `event_seq` wird in derselben Transaktion gelesen: Wer vorher unter `store.lock` das Match geladen hat,
        sieht genau diesen Stand."""
        if not isinstance(annotation_id, str) or not 1 <= len(annotation_id) <= 200:
            raise StorageError("annotation_id ungültig")
        if not isinstance(kind, str) or not 1 <= len(kind) <= 40 or not isinstance(key, str) or len(key) > 200:
            raise StorageError("kind oder key ungültig")
        try:
            data_json = json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True)
            float(at)
        except (TypeError, ValueError) as exc:
            raise StorageError(f"Annotation nicht speicherbar: {exc}") from exc
        if len(data_json.encode("utf-8")) > _MAX_ANNOTATION_JSON:
            raise StorageError("Annotation zu groß")
        result: list[Annotation | None] = []

        def work(conn):
            if conn.execute("SELECT 1 FROM matches WHERE match_id=?", (match_id,)).fetchone() is None:
                raise StorageError(f"Unbekanntes Match: {match_id}")
            if conn.execute("SELECT 1 FROM annotations WHERE match_id=? AND annotation_id=?",
                            (match_id, annotation_id)).fetchone() is not None:
                result.append(None)
                return
            seq = (conn.execute("SELECT MAX(seq) FROM annotations WHERE match_id=?", (match_id,)).fetchone()[0] or 0) + 1
            event_seq = conn.execute("SELECT MAX(seq) FROM events WHERE match_id=?", (match_id,)).fetchone()[0] or 0
            conn.execute(_INSERT_ANNOTATION, (match_id, seq, annotation_id, kind, key, float(at), event_seq, data_json))
            result.append(Annotation(match_id, seq, annotation_id, kind, key, float(at), event_seq, json.loads(data_json)))

        self._transaction(work)
        return result[0]

    # --- Lesen ----------------------------------------------------------------------
    def _read(self, sql: str, args: tuple = ()) -> list:
        with self._lock:
            return _read_rows(self._db(), sql, args)

    def load_events(self, match_id: str) -> tuple[Event, ...]:
        return _MatchReader(self._read, self._lock).load_events(match_id)

    def load_annotations(self, match_id: str) -> tuple[Annotation, ...]:
        return _MatchReader(self._read, self._lock).load_annotations(match_id)

    def diagnostic_capture_history(self, match_id: str, visit_id: str | None = None) -> list[dict]:
        return _MatchReader(self._read, self._lock).diagnostic_capture_history(match_id, visit_id)

    def last_diagnostic_capture_visit(self, match_id: str) -> str | None:
        rows = self._read("SELECT key FROM annotations WHERE match_id=? AND kind=? ORDER BY seq DESC LIMIT 1",
                          (match_id, DIAGNOSTIC_CAPTURE_BINDING))
        return rows[0][0] if rows else None

    def record_diagnostic_capture_binding(self, match_id: str, visit_id: str, mode: str, at: float) -> None:
        self.add_annotation(match_id, annotation_id=f"sys:diagnostic_capture:{uuid4().hex}",
                            kind=DIAGNOSTIC_CAPTURE_BINDING, key=visit_id, at=at, data={"mode": mode})

    def match_versions(self, match_id: str) -> tuple[int, int]:
        """(letzte Event-Seq, letzte Annotations-Seq) eines Spiels, ohne die Daten zu laden (PK-19a: Dokumentversion)."""
        with self._lock:
            if not self._read("SELECT 1 FROM matches WHERE match_id=?", (match_id,)):
                raise StorageError(f"Unbekanntes Match: {match_id}")
            events = self._read("SELECT COALESCE(MAX(seq), 0) FROM events WHERE match_id=?", (match_id,))
            annotations = self._read("SELECT COALESCE(MAX(seq), 0) FROM annotations WHERE match_id=?", (match_id,))
        return int(events[0][0]), int(annotations[0][0])

    def annotated_matches(self) -> tuple[str, ...]:
        return tuple(r[0] for r in self._read("SELECT DISTINCT match_id FROM annotations ORDER BY match_id"))

    def load_match(self, match_id: str) -> Match:
        try:
            return Match.replay(self.load_events(match_id))
        except (AttributeError, IndexError, KeyError, OverflowError, TypeError, ValueError) as exc:
            raise CorruptDatabaseError(f"Replay von {match_id} scheitert: {exc}") from exc

    def match_ids(self) -> tuple[str, ...]:
        return tuple(row[0] for row in self._read("SELECT match_id FROM matches ORDER BY rowid"))

    def latest_match_id(self, *, include_bull_off: bool = True) -> str | None:
        if not include_bull_off:
            regular = self._latest_regular_match()
            return regular[0] if regular is not None else None
        rows = self._read("SELECT match_id FROM matches ORDER BY rowid DESC LIMIT 1")
        return rows[0][0] if rows else None

    def _latest_regular_match(self) -> tuple[str, str | None] | None:
        rows = self._read(
            "SELECT m.match_id, e.data_json FROM matches AS m "
            "LEFT JOIN events AS e ON e.match_id=m.match_id AND e.seq=1 AND e.type='MATCH_STARTED' "
            "WHERE (CASE WHEN json_valid(e.data_json) THEN json_extract(e.data_json, '$.rules_version') END) IS NOT ? "
            "ORDER BY m.rowid DESC LIMIT 1",
            (BULL_OFF,),
        )
        return rows[0] if rows else None

    def latest_match_config(self) -> dict | None:
        regular = self._latest_regular_match()
        if regular is None:
            return None
        try:
            return json.loads(regular[1])
        except (TypeError, ValueError) as exc:
            raise CorruptDatabaseError("Startereignis des jüngsten Spiels nicht lesbar") from exc

    def list_profiles(self, *, include_archived: bool = False) -> list[dict]:
        return profiles.list_profiles(self._read, include_archived)

    def match_id_ignoring_case(self, match_id: str) -> str | None:
        # HTTP-IDs sind ASCII. Bei Altdaten mit Kollision hat die exakte ID Vorrang.
        rows = self._read("SELECT match_id FROM matches WHERE match_id = ? COLLATE NOCASE "
                          "ORDER BY (match_id = ?) DESC LIMIT 1", (match_id, match_id))
        return rows[0][0] if rows else None

    def list_matches(self) -> tuple[MatchSummary, ...]:
        result = []
        for match_id in self.match_ids():
            match = self.load_match(match_id)
            config = MatchConfig.from_data(match.events[0].data)
            result.append(MatchSummary(match_id, config.players, match.state().status, len(match.events), config.rules_version))
        return tuple(result)

    def unfinished_matches(self) -> tuple[str, ...]:
        return tuple(self.load_unfinished_matches())

    def load_unfinished_matches(self) -> dict[str, Match | None]:
        """Lädt offene Partien und trägt fehlende Abschlussvermerke nach. None bedeutet Status unklar."""
        with self._lock:
            candidates = self._read(
                """
                SELECT m.match_id
                FROM matches m
                LEFT JOIN schema_meta finished ON finished.key = ? || m.match_id
                WHERE finished.value IS NULL OR finished.value IS NOT CAST(
                    (SELECT MAX(seq) FROM events WHERE match_id = m.match_id) AS TEXT
                )
                ORDER BY m.rowid
                """,
                (_FINISHED_MATCH_PREFIX,),
            )
            unfinished, finished = {}, []
            for (match_id,) in candidates:
                try:
                    match = self.load_match(match_id)
                except CorruptDatabaseError as exc:
                    _logger.warning("Spiel %s: Status unklar (%s)", match_id, exc)
                    unfinished[match_id] = None
                    continue
                if marker := _terminal_marker(match_id, match.events[-1].seq, match.status()):
                    finished.append(marker)
                else:
                    unfinished[match_id] = match
            if finished:
                self._transaction(lambda conn: conn.executemany(_SAVE_META, finished))
            return unfinished
