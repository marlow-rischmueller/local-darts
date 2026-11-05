"""PK-02 EventStore: append-only, Atomarität, Beschädigung, Pfade (Vertrag 04 §3, DATA-BASE-001/002)."""

from __future__ import annotations

import sqlite3
import subprocess

import pytest

from helpers import GameDriver, config
from localdarts.game import Source
from localdarts.storage import CorruptDatabaseError, EventStore, StorageError
from test_storage_support import count_rows, norm, sha256, types_of


def played(match_id="s-1", players=("A", "B")) -> GameDriver:
    """Reines Match mit einigen Events (kein Store beteiligt)."""
    game = GameDriver(config(players, match_id=match_id))
    game.cfg = config(players, match_id=match_id)
    game.arm()
    game.throws("T20", "S20", "S1", source=Source.AUTOMATISCH)
    game.takeout()
    return game


def filled_store(tmp_path, upto=None, match_id="s-1", name="s.db"):
    game = played(match_id)
    events = game.match.events
    store = EventStore(tmp_path / name)
    store.create_match(game.cfg, events[:1])
    store.append(match_id, events[1:upto])
    return store, game, events


def test_pk02_roundtrip_events_and_state(tmp_path):
    """DATA-BASE-001: gespeicherte Events kommen unverändert zurück, Zustand entspricht dem Live-Match."""
    store, game, events = filled_store(tmp_path)
    store.close()
    reopened = EventStore(tmp_path / "s.db")
    try:
        loaded = reopened.load_events("s-1")
        assert [norm(e) for e in loaded] == [norm(e) for e in events]
        assert reopened.load_match("s-1").state() == game.view
    finally:
        reopened.close()


def test_pk02_journal_mode_is_wal(tmp_path):
    """DATA-BASE-001: Datenbank läuft im WAL-Modus (Schnittstelle: WAL, synchronous=FULL)."""
    store, _, _ = filled_store(tmp_path)
    conn = sqlite3.connect(tmp_path / "s.db")
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    finally:
        conn.close()
        store.close()


def test_pk02_schema_version_stable_across_reopen(tmp_path):
    """DATA-BASE-002: Schemaversion ist eine ganze Zahl >= 1 und bleibt über Neuöffnen gleich."""
    store, _, _ = filled_store(tmp_path)
    version = store.schema_version()
    store.close()
    again = EventStore(tmp_path / "s.db")
    try:
        assert isinstance(version, int) and version >= 1
        assert again.schema_version() == version
    finally:
        again.close()


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE events SET seq = seq + 0",
        "UPDATE events SET match_id = match_id",
        "DELETE FROM events",
    ],
)
def test_pk02_events_are_append_only(tmp_path, statement):
    """Append-only: UPDATE und DELETE per direktem sqlite3 scheitern, Bestand bleibt."""
    store, _, events = filled_store(tmp_path)
    store.close()
    db = tmp_path / "s.db"
    rows = count_rows(db)
    conn = sqlite3.connect(db)
    try:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute(statement)
            conn.commit()
    finally:
        conn.close()
    assert count_rows(db) == rows == len(events)
    again = EventStore(db)
    try:
        assert [norm(e) for e in again.load_events("s-1")] == [norm(e) for e in events]
    finally:
        again.close()


def test_pk02_duplicate_seq_writes_nothing(tmp_path):
    """Doppelte seq: append schlägt fehl, ohne etwas zu schreiben."""
    store, game, events = filled_store(tmp_path, upto=4)
    rows = count_rows(tmp_path / "s.db")
    with pytest.raises(StorageError):
        store.append("s-1", [events[2]])
    assert count_rows(tmp_path / "s.db") == rows
    assert [norm(e) for e in store.load_events("s-1")] == [norm(e) for e in events[:4]]
    store.close()


def test_pk02_multi_event_append_is_atomic(tmp_path):
    """Atomarität: schlägt das letzte Event eines Stapels fehl, bleibt auch das erste ungeschrieben."""
    store, game, events = filled_store(tmp_path, upto=4)
    rows = count_rows(tmp_path / "s.db")
    batch = [events[4], events[5], events[1]]  # zwei neue, dann eine bereits vorhandene seq
    with pytest.raises(StorageError):
        store.append("s-1", batch)
    assert count_rows(tmp_path / "s.db") == rows
    assert [norm(e) for e in store.load_events("s-1")] == [norm(e) for e in events[:4]]
    store.close()


def test_pk02_multi_event_append_commits_all(tmp_path):
    """Atomarität: ein erfolgreicher Stapel erscheint vollständig und in Reihenfolge."""
    store, game, events = filled_store(tmp_path, upto=4)
    store.append("s-1", events[4:])
    assert [norm(e) for e in store.load_events("s-1")] == [norm(e) for e in events]
    store.close()


def test_pk02_append_to_unknown_match_writes_nothing(tmp_path):
    """Fremdschlüssel: append an unbekanntes Match schlägt fehl, nichts wird geschrieben."""
    store, game, events = filled_store(tmp_path)
    rows = count_rows(tmp_path / "s.db")
    with pytest.raises(StorageError):
        store.append("does-not-exist", [events[1]])
    assert count_rows(tmp_path / "s.db") == rows
    store.close()


def test_pk02_unfinished_matches_lists_only_running(tmp_path):
    """DATA-BASE-001: unfinished_matches nennt laufende Matches, nicht beendete oder abgebrochene."""
    db = tmp_path / "multi.db"
    store = EventStore(db)
    games = {}
    for match_id, players in (("m-run", ("A", "B")), ("m-done", ("A",)), ("m-abort", ("A",))):
        games[match_id] = GameDriver(config(players, match_id=match_id))
        games[match_id].cfg = config(players, match_id=match_id)
    games["m-run"].arm()
    games["m-done"].reach_rest(40)
    games["m-done"].play("D20")
    games["m-done"].advance()
    games["m-abort"].abort()
    for match_id, game in games.items():
        events = game.match.events
        store.create_match(game.cfg, events[:1])
        store.append(match_id, events[1:])
    assert set(store.unfinished_matches()) == {"m-run"}
    assert len(store.list_matches()) == 3
    store.close()


def test_pk02_corrupt_file_raises_and_is_untouched(tmp_path):
    """Beschädigte Datei: CorruptDatabaseError, Datei bleibt unverändert."""
    db = tmp_path / "bad.db"
    db.write_bytes(b"this is not a sqlite database\n" * 200)
    digest = sha256(db)
    with pytest.raises(CorruptDatabaseError):
        EventStore(db)
    assert sha256(db) == digest


def test_pk02_truncated_header_raises_and_is_untouched(tmp_path):
    """Beschädigte Datei: abgeschnittene Datenbank wird nicht stillschweigend neu angelegt."""
    store, _, _ = filled_store(tmp_path)
    store.close()
    db = tmp_path / "s.db"
    db.write_bytes(db.read_bytes()[:50])
    digest = sha256(db)
    with pytest.raises(CorruptDatabaseError):
        EventStore(db)
    assert sha256(db) == digest


def test_pk02_seq_gap_raises_and_is_untouched(tmp_path):
    """Lücke in seq: CorruptDatabaseError beim Öffnen oder Laden, keine stille Reparatur, Datei unverändert."""
    store, _, events = filled_store(tmp_path)
    store.close()
    db = tmp_path / "s.db"
    conn = sqlite3.connect(db)
    try:
        triggers = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")]
        assert triggers, "append-only muss durch Trigger erzwungen sein"
        for name in triggers:
            conn.execute(f'DROP TRIGGER "{name}"')
        conn.execute(
            "DELETE FROM events WHERE seq = (SELECT seq FROM events ORDER BY seq LIMIT 1 OFFSET 2)"
        )
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    digest = sha256(db)
    rows = count_rows(db)
    assert rows == len(events) - 1

    opened = None
    try:
        with pytest.raises(CorruptDatabaseError):
            opened = EventStore(db)
            opened.load_events("s-1")
    finally:
        if opened is not None:
            opened.close()
    assert sha256(db) == digest
    assert count_rows(db) == rows


def test_pk02_data_dir_inside_git_repo_is_rejected(tmp_path):
    """Leitplanke: Datenstamm innerhalb eines Git-Repositorys wird abgelehnt, außer allow_in_repo=True."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    data = repo / "data"
    data.mkdir()
    db = data / "x.db"
    with pytest.raises(StorageError):
        EventStore(db)
    assert not db.exists()

    store = EventStore(db, allow_in_repo=True)
    try:
        assert store.unfinished_matches() == ()
    finally:
        store.close()


def test_pk02_umlaut_and_space_path(tmp_path):
    """Pfade: Umlaute und Leerzeichen im Pfad funktionieren."""
    folder = tmp_path / "Därts Spiel & Daten"
    folder.mkdir()
    db = folder / "spielstand ünd mehr.db"
    game = played("ü-1")
    store = EventStore(db)
    store.create_match(game.cfg, game.match.events[:1])
    store.append("ü-1", game.match.events[1:])
    store.close()
    again = EventStore(db)
    try:
        assert again.load_match("ü-1").state() == game.view
    finally:
        again.close()
