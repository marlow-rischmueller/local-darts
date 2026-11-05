"""PK-02 Nachbesserung Review 2: Rollback-Fehler, Korruption im Schreibpfad, Spaltenprüfung."""

from __future__ import annotations

import sqlite3

import pytest

from helpers import config
from localdarts.game import BoardState, Source
from localdarts.storage import CorruptDatabaseError, EventStore, StorageError
from test_storage_review1 import ConnProxy
from test_storage_store import filled_store
from test_storage_support import norm, start_session


def _corrupt():
    exc = sqlite3.DatabaseError("database disk image is malformed")
    exc.sqlite_errorname = "SQLITE_CORRUPT"
    return exc


def test_r2_failed_insert_and_failed_rollback_lock_store_until_restart(tmp_path):
    store = EventStore(tmp_path / "rb.db")
    session, driver = start_session(store, config(("A", "B"), match_id="rb-1"))
    driver.arm()
    driver.throws("T20", "S20", "S1", source=Source.AUTOMATISCH)
    driver.observe(BoardState.BELEGT_VERIFIZIERT)
    view, events = session.state(), session.events
    stored = [norm(e) for e in store.load_events("rb-1")]
    inner = store._conn
    state = {"armed": True}

    def hook(kind, sql, batch):
        if not state["armed"]:
            return
        if kind == "executemany" and batch and len(batch) > 1:
            inner.execute(sql, batch[0])  # INSERT 1 gelingt
            raise sqlite3.OperationalError("disk I/O error")  # INSERT 2 scheitert
        if kind == "execute" and sql.strip().upper() == "ROLLBACK":
            raise sqlite3.OperationalError("rollback failed")

    store._conn = ConnProxy(inner, hook)
    command = driver.observe_command(BoardState.LEER_VERIFIZIERT)
    assert session.handle(command).status == "NOT_SAVED"
    state["armed"] = False
    assert session.state() == view
    assert session.events == events
    # Review 3: keine Neuverbindung; Store dauerhaft gesperrt, Sitzung nie ACCEPTED oder DUPLICATE.
    for _ in range(2):
        assert session.handle(command).status == "NOT_SAVED"
        assert session.write_failed
    assert session.state() == view
    with pytest.raises(StorageError):
        store.probe()
    store.close()
    restarted = EventStore(tmp_path / "rb.db")
    assert [norm(e) for e in restarted.load_events("rb-1")] == stored
    restarted.close()


def test_r2_store_unusable_when_rollback_and_reconnect_fail(tmp_path, monkeypatch):
    store, game, events = filled_store(tmp_path, upto=4)

    def hook(kind, sql, batch):
        if kind == "execute" and sql.strip().upper() == "ROLLBACK":
            raise sqlite3.OperationalError("rollback failed")
        if kind == "executemany":
            raise sqlite3.OperationalError("disk I/O error")

    store._conn = ConnProxy(store._conn, hook)

    def no_connect(*a, **k):
        raise sqlite3.OperationalError("cannot open")

    monkeypatch.setattr(sqlite3, "connect", no_connect)
    with pytest.raises(StorageError):
        store.append("s-1", events[4:])
    with pytest.raises(StorageError):
        store.load_events("s-1")


def test_r2_injected_corrupt_in_write_path_and_probe(tmp_path):
    store, game, events = filled_store(tmp_path, upto=4)
    inner = store._conn

    def hook(kind, sql, batch):
        if kind == "executemany" or (kind == "execute" and sql.startswith("UPDATE schema_meta")):
            raise _corrupt()

    store._conn = ConnProxy(inner, hook)
    with pytest.raises(CorruptDatabaseError):
        store.append("s-1", events[4:])
    with pytest.raises(CorruptDatabaseError):
        store.probe()
    store._conn = inner
    store.close()


def test_r2_session_locked_after_corruption_until_restart(tmp_path):
    store = EventStore(tmp_path / "c.db")
    session, driver = start_session(store, config(("A", "B"), match_id="c-1"))
    driver.arm()
    view = session.state()
    inner = store._conn

    def hook(kind, sql, batch):
        if kind == "executemany":
            raise _corrupt()

    store._conn = ConnProxy(inner, hook)
    assert driver.record("S20", source=Source.AUTOMATISCH).status == "NOT_SAVED"
    store._conn = inner  # Speicher wieder gesund, Sitzung bleibt gesperrt
    assert session.write_failed
    assert driver.record("S5").status == "NOT_SAVED"
    assert session.state() == view
    store.close()


def test_r2_renamed_column_is_corrupt_on_open(tmp_path):
    store, game, events = filled_store(tmp_path)
    store.close()
    db = tmp_path / "s.db"
    conn = sqlite3.connect(db)
    conn.execute("ALTER TABLE events RENAME COLUMN data_json TO payload")
    conn.commit()
    conn.close()
    with pytest.raises(CorruptDatabaseError):
        EventStore(db)


def test_r3_insert_rollback_and_close_fail_no_second_connection(tmp_path):
    store, game, events = filled_store(tmp_path, upto=4)
    stored = [norm(e) for e in store.load_events("s-1")]
    inner = store._conn
    closing = {"fail": True}

    class Proxy(ConnProxy):
        def close(self):
            if closing["fail"]:
                raise sqlite3.OperationalError("close failed")
            return self._inner.close()

    def hook(kind, sql, batch):
        if kind == "executemany" and batch and len(batch) > 1:
            inner.execute(sql, batch[0])
            raise sqlite3.OperationalError("disk I/O error")
        if kind == "execute" and sql.strip().upper() == "ROLLBACK":
            raise sqlite3.OperationalError("rollback failed")

    store._conn = Proxy(inner, hook)
    with pytest.raises(StorageError):
        store.append("s-1", events[4:])
    assert store._conn is None  # keine neue Verbindung installiert
    with pytest.raises(StorageError):
        store.probe()
    closing["fail"] = False
    store.close()  # Bereinigung der alten Verbindung gelingt jetzt
    other = EventStore(tmp_path / "s.db")
    assert [norm(e) for e in other.load_events("s-1")] == stored
    other.append("s-1", events[4:])  # kein Sperrrest der alten Transaktion
    other.close()


def test_r3_corrupt_rollback_during_probe_locks_session(tmp_path):
    store = EventStore(tmp_path / "p.db")
    session, driver = start_session(store, config(("A", "B"), match_id="p-1"))
    driver.arm()
    view = session.state()
    inner = store._conn
    state = {"phase": "write"}

    def hook(kind, sql, batch):
        if state["phase"] == "write" and kind == "executemany":
            raise sqlite3.OperationalError("disk full")
        if state["phase"] == "probe" and kind == "execute" and sql.strip().upper() == "ROLLBACK":
            raise _corrupt()

    store._conn = ConnProxy(inner, hook)
    command = driver.record_command("S20", source=Source.AUTOMATISCH)
    assert session.handle(command).status == "NOT_SAVED"
    state["phase"] = "probe"
    for _ in range(3):
        assert session.handle(command).status == "NOT_SAVED"
        assert session.write_failed
    state["phase"] = "none"
    assert session.handle(command).status == "NOT_SAVED"
    assert session.state() == view
    with pytest.raises(CorruptDatabaseError):
        store.probe()
    store.close()


def test_r3_failed_recovery_never_counts_as_successful_probe(tmp_path):
    store, game, events = filled_store(tmp_path, upto=4)
    inner = store._conn

    def hook(kind, sql, batch):
        if kind == "execute" and sql.strip().upper() == "ROLLBACK":
            raise sqlite3.OperationalError("rollback failed")

    store._conn = ConnProxy(inner, hook)
    with pytest.raises(StorageError):
        store.probe()
    store._conn = inner
    for _ in range(2):
        with pytest.raises(StorageError):
            store.probe()
    with pytest.raises(StorageError):
        store.append("s-1", events[4:])
    store.close()


def test_r4_poisoned_store_blocks_duplicate_in_other_session(tmp_path):
    store = EventStore(tmp_path / "two.db")
    sess_a, drv_a = start_session(store, config(("A", "B"), match_id="a-1"))
    sess_b, drv_b = start_session(store, config(("A", "B"), match_id="b-1"), serial=5000)
    drv_a.arm()
    drv_b.arm()
    confirmed = drv_b.record_command("S20")
    assert sess_b.handle(confirmed).status == "ACCEPTED"
    inner = store._conn

    def hook(kind, sql, batch):
        if kind == "executemany" and batch and len(batch) > 1:
            inner.execute(sql, batch[0])
            raise sqlite3.OperationalError("disk I/O error")
        if kind == "execute" and sql.strip().upper() == "ROLLBACK":
            raise sqlite3.OperationalError("rollback failed")

    store._conn = ConnProxy(inner, hook)
    drv_a.throws("T20", "S20", "S1", source=Source.AUTOMATISCH)
    drv_a.observe(BoardState.BELEGT_VERIFIZIERT)
    assert drv_a.observe(BoardState.LEER_VERIFIZIERT).status == "NOT_SAVED"
    assert store.poisoned is not None
    outcome = sess_b.handle(confirmed)
    assert outcome.status == "NOT_SAVED"
    assert sess_b.write_failed is True
    store.close()


def test_r5_check_and_decision_happen_under_store_lock(tmp_path):
    import threading

    store = EventStore(tmp_path / "thr.db")
    sess_a, drv_a = start_session(store, config(("A", "B"), match_id="a-1"))
    sess_b, drv_b = start_session(store, config(("A", "B"), match_id="b-1"), serial=5000)
    drv_a.arm()
    drv_b.arm()
    confirmed = drv_b.record_command("S20")
    assert sess_b.handle(confirmed).status == "ACCEPTED"
    inner = store._conn
    in_write, release = threading.Event(), threading.Event()

    def hook(kind, sql, batch):
        if kind == "executemany":
            in_write.set()
            assert release.wait(10)
            raise sqlite3.OperationalError("disk I/O error")
        if kind == "execute" and sql.strip().upper() == "ROLLBACK":
            raise sqlite3.OperationalError("rollback failed")

    store._conn = ConnProxy(inner, hook)
    results = {}
    cmd_a = drv_a.record_command("S20", source=Source.AUTOMATISCH)
    ta = threading.Thread(target=lambda: results.setdefault("a", sess_a.handle(cmd_a)))
    ta.start()
    assert in_write.wait(10)  # A haelt den Store-Lock im fehlgeschlagenen Schreiben
    tb = threading.Thread(target=lambda: results.setdefault("b", sess_b.handle(confirmed)))
    tb.start()
    tb.join(0.3)
    assert tb.is_alive(), "B darf nicht an der Sperrpruefung vorbeilaufen"
    release.set()
    ta.join(10)
    tb.join(10)
    assert results["a"].status == "NOT_SAVED"
    assert results["b"].status == "NOT_SAVED"
    assert sess_b.write_failed is True
    store.close()
