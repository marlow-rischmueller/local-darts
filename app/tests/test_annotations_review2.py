"""PK-19a Runde 2, Befunde 1 und 2 (Review 1): Migration prüft die Struktur vollständig, Annotationen sind
wirklich append-only. Die Reproduktionen des Reviewers (probes.py, schema_probe.py) sind hier dauerhaft."""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from helpers import config
from localdarts.storage import (
    CorruptDatabaseError, EventStore, GameSession, StorageError, create_backup, verify_backup,
)
from localdarts.storage.store import _SCHEMA_V1

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
COLUMNS = "match_id TEXT NOT NULL, seq INTEGER NOT NULL, annotation_id TEXT NOT NULL, kind TEXT NOT NULL, " \
          "key TEXT NOT NULL, at REAL NOT NULL, event_seq INTEGER NOT NULL, data_json TEXT NOT NULL"
INSERT = ("INSERT INTO annotations (match_id, seq, annotation_id, kind, key, at, event_seq, data_json)"
          " VALUES ('m', {seq}, '{ident}', 'dart_verdict', 'd1', 1.0, 1, '{{\"verdict\": \"{verdict}\"}}')")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def v1_file(path: Path, *, with_match: bool = False, extra=()) -> Path:
    """Reine v1-Datei wie vom alten Programm: Standard-Journalmodus, ohne WAL."""
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        for statement in _SCHEMA_V1:
            conn.execute(statement)
        conn.execute("INSERT INTO schema_meta VALUES ('schema_version', '1')")
        for statement in extra:
            conn.execute(statement)
    finally:
        conn.close()
    return path


def assert_rejected_unchanged(path: Path):
    before = sha(path)
    with pytest.raises(StorageError):
        EventStore(path)
    assert sha(path) == before, "abgelehnte Datei wurde verändert"
    assert not Path(str(path) + "-wal").exists() and not Path(str(path) + "-shm").exists()


# --- Befund 1: Migration -----------------------------------------------------------------
def test_v1_with_incompatible_annotations_table_is_rejected_byte_identical(tmp_path):
    path = v1_file(tmp_path / "a.db", extra=("CREATE TABLE annotations (foreign_column TEXT)",))
    assert_rejected_unchanged(path)
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0] == "1"
        assert conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'annotations%'"
                            ).fetchone()[0] == 0
    finally:
        conn.close()


def test_v1_with_compatible_columns_and_inert_triggers_is_rejected_byte_identical(tmp_path):
    """schema_probe.py des Reviewers: passende Spalten, gleichnamige wirkungslose Trigger."""
    extra = (f"CREATE TABLE annotations ({COLUMNS}, PRIMARY KEY (match_id, seq))",
             "CREATE TRIGGER annotations_no_update BEFORE UPDATE ON annotations BEGIN SELECT 1; END",
             "CREATE TRIGGER annotations_no_delete BEFORE DELETE ON annotations BEGIN SELECT 1; END",
             "CREATE TRIGGER annotations_no_replace BEFORE INSERT ON annotations BEGIN SELECT 1; END")
    assert_rejected_unchanged(v1_file(tmp_path / "b.db", extra=extra))


@pytest.mark.parametrize("extra", [
    ("CREATE TABLE fremd (x TEXT)",),
    ("CREATE INDEX fremd_idx ON events (type)",),
    ("CREATE VIEW fremd_view AS SELECT * FROM events",),
    ("CREATE TRIGGER fremd_trg AFTER INSERT ON events BEGIN SELECT 1; END",),
])
def test_v1_with_any_foreign_object_is_rejected_byte_identical(tmp_path, extra):
    assert_rejected_unchanged(v1_file(tmp_path / "c.db", extra=extra))


def test_v1_with_changed_trigger_body_is_rejected_byte_identical(tmp_path):
    path = v1_file(tmp_path / "d.db")
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("DROP TRIGGER events_no_delete")
    conn.execute("CREATE TRIGGER events_no_delete BEFORE DELETE ON events BEGIN SELECT 1; END")
    conn.close()
    assert_rejected_unchanged(path)


def test_exact_v1_file_still_migrates_and_the_result_has_the_exact_definitions(tmp_path):
    path = v1_file(tmp_path / "e.db")
    store = EventStore(path)
    try:
        assert store.schema_version() == 2
    finally:
        store.close()
    reference = EventStore(tmp_path / "fresh.db")
    reference.close()
    catalogs = []
    for db in (path, tmp_path / "fresh.db"):
        conn = sqlite3.connect(db)
        try:
            catalogs.append(sorted((t, n, tb, " ".join((s or "").split()))
                                   for t, n, tb, s in conn.execute("SELECT type, name, tbl_name, sql FROM sqlite_master")))
        finally:
            conn.close()
    assert catalogs[0] == catalogs[1]


def test_post_migration_check_failure_rolls_back_in_the_same_transaction(tmp_path, monkeypatch):
    """Weicht das Ergebnis der Migration von der Sollstruktur ab, wird vor dem Commit zurückgerollt."""
    path = v1_file(tmp_path / "f.db")
    from localdarts.storage import store as store_module

    original = store_module._SCHEMA_V2
    monkeypatch.setattr(store_module, "_SCHEMA_V2",
                        tuple(s.replace("annotations ist append-only", "wirkungslos") for s in original))
    with pytest.raises(StorageError):
        EventStore(path)
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0] == "1"
        assert "annotations" not in {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    finally:
        conn.close()


def test_v2_with_inert_triggers_is_corrupt(tmp_path):
    store = EventStore(tmp_path / "g.db")
    store.close()
    conn = sqlite3.connect(tmp_path / "g.db", isolation_level=None)
    conn.execute("DROP TRIGGER annotations_no_update")
    conn.execute("CREATE TRIGGER annotations_no_update BEFORE UPDATE ON annotations BEGIN SELECT 1; END")
    conn.close()
    with pytest.raises(CorruptDatabaseError):
        EventStore(tmp_path / "g.db")


def test_v2_with_extra_index_or_trigger_is_corrupt(tmp_path):
    store = EventStore(tmp_path / "h.db")
    store.close()
    conn = sqlite3.connect(tmp_path / "h.db", isolation_level=None)
    conn.execute("CREATE INDEX fremd ON annotations (kind)")
    conn.close()
    with pytest.raises(CorruptDatabaseError):
        EventStore(tmp_path / "h.db")


def test_backup_rejects_inert_annotation_triggers(tmp_path):
    """schema_probe.py: Backup und Verifikation dürfen eine Datei mit wirkungslosen Triggern nicht akzeptieren."""
    store = EventStore(tmp_path / "i.db")
    GameSession.start(store, config(("A", "B"), match_id="m"), 1.0)
    store.close()
    conn = sqlite3.connect(tmp_path / "i.db", isolation_level=None)
    conn.execute("PRAGMA journal_mode=DELETE")
    for name, operation in (("update", "UPDATE"), ("delete", "DELETE"), ("replace", "INSERT")):
        conn.execute(f"DROP TRIGGER annotations_no_{name}")
        conn.execute(f"CREATE TRIGGER annotations_no_{name} BEFORE {operation} ON annotations BEGIN SELECT 1; END")
    conn.close()
    try:
        result = create_backup(tmp_path / "i.db", tmp_path / "bk", now=NOW)
    except StorageError:
        return  # schon beim Erstellen abgelehnt
    assert not verify_backup(result.path).ok


# --- Befund 2: append-only ---------------------------------------------------------------
@pytest.fixture
def raw(tmp_path):
    store = EventStore(tmp_path / "raw.db")
    GameSession.start(store, config(("A", "B"), match_id="m"), 1.0)
    store.add_annotation("m", annotation_id="same", kind="dart_verdict", key="d1", at=2.0, data={"verdict": "unklar"})
    store.close()
    conn = sqlite3.connect(tmp_path / "raw.db", isolation_level=None)
    yield conn
    conn.close()


@pytest.mark.parametrize("sql", [
    # Review-Reproduktion: gleiche annotation_id mit anderer seq; die UNIQUE-Kollision umging den Trigger.
    "INSERT OR REPLACE INTO annotations VALUES ('m', 2, 'same', 'dart_verdict', 'd1', 3.0, 1, '{}')",
    "REPLACE INTO annotations VALUES ('m', 2, 'same', 'dart_verdict', 'd1', 3.0, 1, '{}')",
    "REPLACE INTO annotations VALUES ('m', 1, 'other', 'dart_verdict', 'd1', 3.0, 1, '{}')",
    "INSERT OR REPLACE INTO annotations VALUES ('m', 1, 'same', 'dart_verdict', 'd1', 3.0, 1, '{}')",
    "INSERT INTO annotations VALUES ('m', 2, 'same', 'dart_verdict', 'd1', 3.0, 1, '{}')"
    " ON CONFLICT (match_id, annotation_id) DO UPDATE SET data_json='{}'",
    "INSERT INTO annotations VALUES ('m', 1, 'x', 'dart_verdict', 'd1', 3.0, 1, '{}')"
    " ON CONFLICT (match_id, seq) DO UPDATE SET data_json='{}'",
    "INSERT OR IGNORE INTO annotations VALUES ('m', 2, 'same', 'dart_verdict', 'd1', 3.0, 1, '{}')",
    "UPDATE annotations SET data_json='{}'",
    "UPDATE OR REPLACE annotations SET annotation_id='same'",
    "DELETE FROM annotations",
])
def test_raw_connection_cannot_rewrite_or_remove_an_annotation(raw, sql):
    original = raw.execute("SELECT * FROM annotations").fetchall()
    for recursive in ("OFF", "ON"):  # unabhängig von PRAGMA recursive_triggers
        raw.execute(f"PRAGMA recursive_triggers={recursive}")
        try:
            raw.execute(sql)
        except sqlite3.DatabaseError:
            pass
        assert raw.execute("SELECT * FROM annotations").fetchall() == original, (sql, recursive)


def test_raw_insert_of_a_new_id_is_still_possible(raw):
    raw.execute("INSERT INTO annotations VALUES ('m', 2, 'new', 'dart_verdict', 'd1', 3.0, 1, '{}')")
    assert raw.execute("SELECT COUNT(*) FROM annotations").fetchone()[0] == 2


def test_add_annotation_duplicate_id_still_returns_none(tmp_path):
    store = EventStore(tmp_path / "n.db")
    try:
        GameSession.start(store, config(("A", "B"), match_id="m"), 1.0)
        assert store.add_annotation("m", annotation_id="x", kind="k", key="", at=1.0, data={}) is not None
        assert store.add_annotation("m", annotation_id="x", kind="k", key="", at=2.0, data={"a": 1}) is None
        assert len(store.load_annotations("m")) == 1
    finally:
        store.close()
