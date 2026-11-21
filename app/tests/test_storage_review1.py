"""PK-02 Nachbesserung Version 2: Regressionstests zu den zehn Befunden aus pk-02-review-1."""

from __future__ import annotations

import copy
import sqlite3
import subprocess
import time

import pytest

from helpers import GameDriver, config
from localdarts.game import BoardState, OperatingMode, Source
from localdarts.storage import CorruptDatabaseError, EventStore, GameSession, StorageError
from localdarts.storage.store import _is_corruption
from test_storage_store import filled_store
from test_storage_support import attach, count_rows, norm, start_session


class ConnProxy:
    """Ersetzt die Verbindung des Stores; `hook(kind, sql, rows)` kann Fehler an echten Stellen werfen."""

    def __init__(self, inner, hook):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_hook", hook)

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def execute(self, sql, *args):
        self._hook("execute", sql, None)
        return self._inner.execute(sql, *args)

    def executemany(self, sql, rows):
        rows = list(rows)
        self._hook("executemany", sql, rows)
        return self._inner.executemany(sql, rows)


# --- Befund 1 ---------------------------------------------------------------------------
def test_f1_resume_raises_when_recovery_mode_not_saved(tmp_path, monkeypatch):
    store = EventStore(tmp_path / "r.db")
    session, driver = start_session(store, config(("A", "B"), match_id="r-1"))
    driver.arm()
    driver.play_auto("S20")
    events = [norm(e) for e in store.load_events("r-1")]

    def failing(self, match_id, evs):
        raise StorageError("disk full")

    monkeypatch.setattr(EventStore, "append", failing)
    with pytest.raises(StorageError):
        GameSession.resume(store, "r-1", 99.0)
    monkeypatch.undo()
    assert [norm(e) for e in store.load_events("r-1")] == events
    assert store.load_match("r-1").state().mode is OperatingMode.AUTOMATIK_FREI
    store.close()


# --- Befund 2 ---------------------------------------------------------------------------
def test_f2_insert_or_replace_from_foreign_connection_is_rejected(tmp_path):
    store, game, events = filled_store(tmp_path, upto=4)
    store.close()
    db = tmp_path / "s.db"
    conn = sqlite3.connect(db)
    try:
        original = conn.execute("SELECT command_id FROM events WHERE seq=1").fetchone()[0]
        for verb in ("INSERT OR REPLACE", "INSERT"):
            with pytest.raises(sqlite3.DatabaseError):
                conn.execute(
                    f"{verb} INTO events (match_id, seq, type, at, command_id, data_json)"
                    " VALUES ('s-1', 1, 'X', 0, 'REPLACED', '{}')"
                )
        assert conn.execute("SELECT command_id FROM events WHERE seq=1").fetchone()[0] == original
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 4
    finally:
        conn.close()
    again = EventStore(db)
    assert again.schema_version() == 2  # PK-19a: Schema v2
    again.close()


# --- Befund 3 ---------------------------------------------------------------------------
def test_f3_error_after_first_real_insert_rolls_back(tmp_path):
    store, game, events = filled_store(tmp_path, upto=4)
    rows = count_rows(tmp_path / "s.db")
    inner = store._conn

    def hook(kind, sql, batch):
        if kind == "executemany" and batch and len(batch) > 1:
            inner.execute(sql, batch[0])  # erster echter INSERT
            raise sqlite3.OperationalError("disk I/O error")

    store._conn = ConnProxy(inner, hook)
    with pytest.raises(StorageError):
        store.append("s-1", events[4:])
    store._conn = inner
    assert not inner.in_transaction
    assert count_rows(tmp_path / "s.db") == rows
    assert [norm(e) for e in store.load_events("s-1")] == [norm(e) for e in events[:4]]
    store.append("s-1", events[4:])  # danach weiterhin nutzbar
    assert len(store.load_events("s-1")) == len(events)
    store.close()


def test_f3_commit_failure_rolls_back(tmp_path):
    store, game, events = filled_store(tmp_path, upto=4)
    rows = count_rows(tmp_path / "s.db")
    inner = store._conn

    def hook(kind, sql, batch):
        if kind == "execute" and sql.strip().upper() == "COMMIT":
            raise sqlite3.OperationalError("disk I/O error")

    store._conn = ConnProxy(inner, hook)
    with pytest.raises(StorageError):
        store.append("s-1", events[4:])
    store._conn = inner
    assert not inner.in_transaction
    assert count_rows(tmp_path / "s.db") == rows
    assert [norm(e) for e in store.load_events("s-1")] == [norm(e) for e in events[:4]]
    store.close()


# --- Befund 5 ---------------------------------------------------------------------------
def test_f5_missing_schema_meta_is_corrupt_not_repaired(tmp_path):
    store, game, events = filled_store(tmp_path)
    store.close()
    db = tmp_path / "s.db"
    conn = sqlite3.connect(db)
    conn.execute("DROP TABLE schema_meta")
    conn.commit()
    conn.close()
    with pytest.raises(CorruptDatabaseError):
        EventStore(db)
    conn = sqlite3.connect(db)
    try:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    finally:
        conn.close()
    assert "schema_meta" not in names


def test_f5_foreign_tables_without_schema_are_corrupt(tmp_path):
    db = tmp_path / "foreign.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE something (x)")
    conn.commit()
    conn.close()
    with pytest.raises(CorruptDatabaseError):
        EventStore(db)


def test_f5_empty_file_is_initialized(tmp_path):
    db = tmp_path / "empty.db"
    db.write_bytes(b"")
    store = EventStore(db)
    try:
        assert store.schema_version() == 2  # PK-19a: Schema v2
    finally:
        store.close()


# --- Befund 6 ---------------------------------------------------------------------------
def test_f6_session_is_independent_of_callers_match_reference(tmp_path):
    store = EventStore(tmp_path / "i.db")
    game = GameDriver(config(("A", "B"), match_id="i-1"))
    game.cfg = config(("A", "B"), match_id="i-1")
    store.create_match(game.cfg, game.match.events)
    session = GameSession(store, game.match)
    before = session.state()
    game.arm()  # verändert nur die ursprüngliche Referenz
    game.play("S20")
    assert session.state() == before
    assert len(session.events) == 1
    assert store.load_match("i-1").state() == session.state()
    store.close()


# --- Befund 7 ---------------------------------------------------------------------------
def _err(name):
    exc = sqlite3.OperationalError(name)
    exc.sqlite_errorname = name
    return exc


@pytest.mark.parametrize(
    "name",
    ["SQLITE_BUSY", "SQLITE_LOCKED", "SQLITE_FULL", "SQLITE_READONLY", "SQLITE_IOERR", "SQLITE_IOERR_WRITE",
     "SQLITE_CANTOPEN", "SQLITE_PERM", "SQLITE_NOMEM"],
)
def test_f7_operational_errors_are_not_corruption(name):
    assert not _is_corruption(_err(name))
    assert not _is_corruption(_err(name), schema_error=True)


@pytest.mark.parametrize("name", ["SQLITE_NOTADB", "SQLITE_CORRUPT", "SQLITE_CORRUPT_VTAB"])
def test_f7_format_errors_are_corruption(name):
    assert _is_corruption(_err(name))


def test_f7_locked_database_gives_storage_error_not_corrupt(tmp_path, monkeypatch):
    db = tmp_path / "locked.db"
    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute("CREATE TABLE t (x)")
    conn.execute("INSERT INTO t VALUES (1)")
    conn.execute("BEGIN EXCLUSIVE")
    real = sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: real(*a, **{**k, "timeout": 0.05}))
    try:
        with pytest.raises(StorageError) as info:
            EventStore(db)
    finally:
        conn.execute("ROLLBACK")
        conn.close()
    assert not isinstance(info.value, CorruptDatabaseError)


def test_f7_not_a_database_is_corrupt(tmp_path):
    db = tmp_path / "junk.db"
    db.write_bytes(b"this is definitely not an sqlite database file" * 50)
    with pytest.raises(CorruptDatabaseError):
        EventStore(db)


# --- Befund 8 ---------------------------------------------------------------------------
def test_f8_no_deepcopy_and_duplicate_writes_nothing(tmp_path, monkeypatch):
    store = EventStore(tmp_path / "d.db")
    session, driver = start_session(store, config(("A", "B"), match_id="d-1"))
    driver.arm()
    command = driver.record_command("S20", source=Source.AUTOMATISCH)

    def boom(*a, **k):
        raise AssertionError("deepcopy darf nicht verwendet werden")

    monkeypatch.setattr(copy, "deepcopy", boom)
    assert session.handle(command).status == "ACCEPTED"
    calls = []
    original = EventStore.append

    def spy(self, match_id, evs):
        calls.append(evs)
        return original(self, match_id, evs)

    monkeypatch.setattr(EventStore, "append", spy)
    assert session.handle(command).status == "DUPLICATE"
    assert calls == []
    store.close()


def test_f8_failed_append_restores_observable_state_and_allows_retry(tmp_path, monkeypatch):
    store = EventStore(tmp_path / "d.db")
    session, driver = start_session(store, config(("A", "B"), match_id="d-1"))
    driver.arm()
    driver.play_auto("S20")
    view, events = session.state(), session.events

    def failing(self, match_id, evs):
        raise StorageError("disk full")

    monkeypatch.setattr(EventStore, "append", failing)
    command = driver.record_command("T20", source=Source.AUTOMATISCH)
    assert session.handle(command).status == "NOT_SAVED"
    assert session.state() == view
    assert session.events == events
    monkeypatch.undo()
    assert session.handle(command).status == "ACCEPTED"
    store.close()


def test_f8_failed_append_with_closed_store_uses_saved_events(tmp_path):
    store = EventStore(tmp_path / "d.db")
    session, driver = start_session(store, config(("A", "B"), match_id="d-1"))
    driver.arm()
    driver.play_auto("S20")
    view, events = session.state(), session.events
    store.close()
    assert driver.record("T20", source=Source.AUTOMATISCH).status == "NOT_SAVED"
    assert session.state() == view
    assert session.events == events


def test_f8_command_time_with_5000_events(tmp_path):
    cfg = config(("A", "B"), match_id="big-1")
    game = GameDriver(cfg)
    game.cfg = cfg
    game.arm()
    while len(game.match.events) < 5000:
        game.observe(BoardState.LEER_VERIFIZIERT)
    store = EventStore(tmp_path / "big.db")
    store.create_match(cfg, game.match.events[:1])
    store.append("big-1", game.match.events[1:])
    session = GameSession(store, game.match)
    driver = attach(session, serial=100000)
    count = 20
    start = time.perf_counter()
    for _ in range(count):
        driver.observe(BoardState.LEER_VERIFIZIERT)
    per_command_ms = (time.perf_counter() - start) / count * 1000
    print(f"PERF_MS_PER_COMMAND {per_command_ms:.3f}")
    assert len(session.events) >= 5000 + count
    assert per_command_ms < 50
    store.close()


# --- Befund 9 ---------------------------------------------------------------------------
def test_f9_bare_repository_is_rejected(tmp_path):
    repo = tmp_path / "bare.git"
    subprocess.run(["git", "init", "-q", "--bare", str(repo)], check=True)
    with pytest.raises(StorageError):
        EventStore(repo / "data.db")
    assert not (repo / "data.db").exists()
    EventStore(repo / "data.db", allow_in_repo=True).close()


# --- Befund 10 --------------------------------------------------------------------------
def test_f10_empty_append_checks_store_state_and_match(tmp_path):
    store, game, events = filled_store(tmp_path)
    store.append("s-1", [])  # bekanntes Match, offener Store: erlaubt
    with pytest.raises(StorageError):
        store.append("unknown", [])
    store.close()
    with pytest.raises(StorageError):
        store.append("s-1", [])
