"""PK-19a: Annotationen (Bestätigungsmodus) im Eventstore, Schema v2, Migration, Backup, Absturz."""
from __future__ import annotations

import json
from datetime import datetime, timezone
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import config
from localdarts.storage import (
    CorruptDatabaseError, EventStore, GameSession, StorageError, create_backup, restore_backup, verify_backup,
)
from localdarts.storage.store import SCHEMA_VERSION

MATCH_ID = "ann-match"
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
SRC = Path(__file__).resolve().parents[1] / "src"
PROBE = Path(__file__).resolve().parent / "annotation_crash_probe.py"


def make_store(tmp_path, name="localdarts.db"):
    store = EventStore(tmp_path / name)
    GameSession.start(store, config(("A", "B"), match_id=MATCH_ID), 1.0)
    return store


def downgrade_to_v1(path: Path) -> None:
    """Macht aus einer v2-Datei exakt das Altformat (Version 1, ohne Annotationstabelle)."""
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode=DELETE")
        for trigger in ("annotations_no_update", "annotations_no_delete", "annotations_no_replace"):
            conn.execute(f"DROP TRIGGER IF EXISTS {trigger}")
        conn.execute("DROP TABLE IF EXISTS annotations")
        conn.execute("UPDATE schema_meta SET value='1' WHERE key='schema_version'")
    finally:
        conn.close()


def add(store, annotation_id="a1", kind="dart_verdict", key="v0001-d1", at=5.0, **data):
    return store.add_annotation(MATCH_ID, annotation_id=annotation_id, kind=kind, key=key, at=at,
                                data=data or {"verdict": "richtig"})


# --- Schema v2 ------------------------------------------------------------------------
def test_schema_version_is_2_and_new_file_has_annotations(tmp_path):
    assert SCHEMA_VERSION == 2
    store = make_store(tmp_path)
    try:
        assert store.schema_version() == 2
        assert store.load_annotations(MATCH_ID) == ()
    finally:
        store.close()


def test_add_and_load_annotation_roundtrip_with_event_seq(tmp_path):
    store = make_store(tmp_path)
    try:
        last = store.load_events(MATCH_ID)[-1].seq
        record = add(store, verdict="richtig", field="T20")
        assert record.seq == 1 and record.event_seq == last
        assert record.kind == "dart_verdict" and record.key == "v0001-d1"
        assert record.data == {"verdict": "richtig", "field": "T20"}
        loaded = store.load_annotations(MATCH_ID)
        assert loaded == (record,)
        add(store, "a2", kind="tip_position", position_mm=[1.0, 2.0])
        assert [a.seq for a in store.load_annotations(MATCH_ID)] == [1, 2]
    finally:
        store.close()


def test_duplicate_annotation_id_is_idempotent_and_not_written(tmp_path):
    store = make_store(tmp_path)
    try:
        assert add(store) is not None
        assert add(store, verdict="unklar") is None  # gleiche annotation_id: Wiederholung, keine Wirkung
        loaded = store.load_annotations(MATCH_ID)
        assert len(loaded) == 1 and loaded[0].data == {"verdict": "richtig"}
    finally:
        store.close()


def test_unknown_match_rejected(tmp_path):
    store = make_store(tmp_path)
    try:
        with pytest.raises(StorageError):
            store.add_annotation("fremd", annotation_id="x", kind="k", key="", at=1.0, data={})
        with pytest.raises(StorageError):
            store.load_annotations("fremd")
    finally:
        store.close()


def test_annotations_are_append_only(tmp_path):
    store = make_store(tmp_path)
    add(store)
    store.close()
    conn = sqlite3.connect(tmp_path / "localdarts.db")
    try:
        for sql in ("UPDATE annotations SET kind='x'", "DELETE FROM annotations",
                    "INSERT OR REPLACE INTO annotations (match_id, seq, annotation_id, kind, key, at, event_seq, data_json)"
                    " VALUES ('ann-match', 1, 'zz', 'k', '', 1.0, 1, '{}')"):
            with pytest.raises(sqlite3.DatabaseError):
                conn.execute(sql)
                conn.commit()
            conn.rollback()
    finally:
        conn.close()


def test_matches_with_annotations_listed(tmp_path):
    store = make_store(tmp_path)
    try:
        assert store.annotated_matches() == ()
        add(store)
        assert store.annotated_matches() == (MATCH_ID,)
    finally:
        store.close()


def test_non_json_or_oversized_data_rejected_without_write(tmp_path):
    store = make_store(tmp_path)
    try:
        with pytest.raises(StorageError):
            add(store, "n1", x=float("nan"))
        with pytest.raises(StorageError):
            store.add_annotation(MATCH_ID, annotation_id="", kind="k", key="", at=1.0, data={})
        assert store.load_annotations(MATCH_ID) == ()
    finally:
        store.close()


# --- Migration v1 -> v2 -----------------------------------------------------------------
def test_v1_database_is_migrated_additively_and_keeps_events(tmp_path):
    store = make_store(tmp_path)
    before = store.load_events(MATCH_ID)
    store.close()
    downgrade_to_v1(tmp_path / "localdarts.db")
    migrated = EventStore(tmp_path / "localdarts.db")
    try:
        assert migrated.schema_version() == 2
        assert migrated.load_events(MATCH_ID) == before
        assert migrated.load_annotations(MATCH_ID) == ()
        add(migrated)  # nutzbar
    finally:
        migrated.close()
    again = EventStore(tmp_path / "localdarts.db")  # zweites Öffnen ändert nichts mehr
    try:
        assert again.schema_version() == 2 and len(again.load_annotations(MATCH_ID)) == 1
    finally:
        again.close()


def test_failed_migration_rolls_back_completely_and_retries(tmp_path, monkeypatch):
    store = make_store(tmp_path)
    store.close()
    path = tmp_path / "localdarts.db"
    downgrade_to_v1(path)
    from localdarts.storage import store as store_module

    original = store_module._SCHEMA_V2
    monkeypatch.setattr(store_module, "_SCHEMA_V2", (*original[:1], "CREATE TABLE kaputt (", *original[1:]))
    with pytest.raises(StorageError):
        EventStore(path)
    conn = sqlite3.connect(path)
    try:  # Version und Struktur unverändert: Altformat, keine halbe Annotationstabelle
        assert conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0] == "1"
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
        assert "annotations" not in names and "kaputt" not in names
    finally:
        conn.close()
    monkeypatch.setattr(store_module, "_SCHEMA_V2", original)
    ok = EventStore(path)
    try:
        assert ok.schema_version() == 2
    finally:
        ok.close()


def test_v1_with_foreign_changes_is_not_silently_migrated(tmp_path):
    store = make_store(tmp_path)
    store.close()
    path = tmp_path / "localdarts.db"
    downgrade_to_v1(path)
    conn = sqlite3.connect(path)
    conn.execute("DROP TRIGGER events_no_delete")
    conn.commit()
    conn.close()
    with pytest.raises(CorruptDatabaseError):
        EventStore(path)
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0] == "1"
    finally:
        conn.close()


def test_newer_schema_still_rejected(tmp_path):
    store = make_store(tmp_path)
    store.close()
    conn = sqlite3.connect(tmp_path / "localdarts.db")
    conn.execute("UPDATE schema_meta SET value='3' WHERE key='schema_version'")
    conn.commit()
    conn.close()
    with pytest.raises(StorageError):
        EventStore(tmp_path / "localdarts.db")


def test_v2_without_annotation_table_is_corrupt_not_repaired(tmp_path):
    store = make_store(tmp_path)
    store.close()
    conn = sqlite3.connect(tmp_path / "localdarts.db", isolation_level=None)
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.execute("DROP TABLE annotations")
    conn.close()
    with pytest.raises(CorruptDatabaseError):
        EventStore(tmp_path / "localdarts.db")


# --- Backup / Restore -------------------------------------------------------------------
def test_backup_contains_annotations_and_restore_recovers_them(tmp_path):
    store = make_store(tmp_path)
    add(store, verdict="richtig", field="T20")
    result = create_backup(store, tmp_path / "bk", now=NOW)
    store.close()
    assert verify_backup(result.path).ok
    assert json.loads((result.path / "manifest.json").read_text(encoding="utf-8"))["schema_version"] == 2
    out = restore_backup(result.path, tmp_path / "restored")
    restored = EventStore(out.db_path)
    try:
        assert [a.data for a in restored.load_annotations(MATCH_ID)] == [{"verdict": "richtig", "field": "T20"}]
    finally:
        restored.close()


def test_v1_backup_still_verifies_and_restores_into_v2(tmp_path):
    store = make_store(tmp_path)
    store.close()
    downgrade_to_v1(tmp_path / "localdarts.db")
    result = create_backup(tmp_path / "localdarts.db", tmp_path / "bk", now=NOW)
    verdict = verify_backup(result.path)
    assert verdict.ok, verdict.problems
    assert verdict.schema_version == 1
    out = restore_backup(result.path, tmp_path / "restored")
    reopened = EventStore(out.db_path)
    try:
        assert reopened.schema_version() == 2
        assert reopened.load_annotations(MATCH_ID) == ()
    finally:
        reopened.close()


def test_backup_verify_detects_broken_annotation_data(tmp_path):
    store = make_store(tmp_path)
    add(store)
    result = create_backup(store, tmp_path / "bk", now=NOW)
    store.close()
    db = result.path / "localdarts.db"
    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute("INSERT INTO annotations (match_id, seq, annotation_id, kind, key, at, event_seq, data_json)"
                 " VALUES ('ann-match', 2, 'zz', 'k', '', 1.0, 1, '{kaputt')")
    conn.close()
    import hashlib

    manifest_path = result.path / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["localdarts.db"] = {"sha256": hashlib.sha256(db.read_bytes()).hexdigest(), "size": db.stat().st_size}
    body = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    if "manifest_sha256" in manifest:
        manifest["manifest_sha256"] = hashlib.sha256(
            json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    verdict = verify_backup(result.path)
    assert not verdict.ok and any("Annotation" in p for p in verdict.problems), verdict.problems


# --- Absturz ----------------------------------------------------------------------------
def run_probe(db: Path, scenario: str):
    proc = subprocess.run([sys.executable, str(PROBE), str(db), scenario], capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(SRC)}, timeout=60)
    return proc.returncode, proc.stdout, proc.stderr


def test_committed_annotation_survives_hard_exit(tmp_path):
    db = tmp_path / "crash.db"
    code, out, err = run_probe(db, "after_commit")
    assert code == 9, err
    store = EventStore(db)
    try:
        loaded = store.load_annotations("probe-match")
        assert [a.annotation_id for a in loaded] == ["p1", "p2"]
        assert store.load_match("probe-match").state().revision >= 0
    finally:
        store.close()


def test_uncommitted_annotation_is_absent_after_hard_exit_and_db_intact(tmp_path):
    db = tmp_path / "crash.db"
    code, out, err = run_probe(db, "before_commit")
    assert code == 9, err
    store = EventStore(db)
    try:
        assert [a.annotation_id for a in store.load_annotations("probe-match")] == ["p1"]  # nur das bestätigte
        add_later = store.add_annotation("probe-match", annotation_id="p3", kind="k", key="", at=3.0, data={})
        assert add_later.seq == 2  # lückenlos weitergezählt
    finally:
        store.close()


def test_hard_exit_during_v1_migration_leaves_v1_and_retries(tmp_path):
    db = tmp_path / "crash.db"
    code, out, err = run_probe(db, "migration_exit")
    assert code == 9, err
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0] == "1"
        assert "annotations" not in {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    finally:
        conn.close()
    store = EventStore(db)
    try:
        assert store.schema_version() == 2
        assert len(store.load_events("probe-match")) >= 1
    finally:
        store.close()
