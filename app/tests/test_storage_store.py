"""PK-02 EventStore: append-only, Atomarität, Beschädigung, Pfade (Vertrag 04 §3, DATA-BASE-001/002)."""

from __future__ import annotations

import random
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import replace

import pytest

from helpers import GameDriver, config
from localdarts.game import Event, Match, Source
from localdarts.storage import CorruptDatabaseError, EventStore, StorageError
from test_storage_support import count_rows, norm, sha256, types_of
import copy
import time
from localdarts.game import BoardState, OperatingMode
from localdarts.storage import GameSession
from localdarts.storage.store import _is_corruption
from test_storage_support import attach, start_session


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


def test_calibration_event_replays_without_changing_legacy_game_state(tmp_path):
    game = played()
    starting = game.match.events
    identity = {"dir": "selected", "sha256": "b" * 64}
    last = starting[-1]
    calibrated = Event(last.seq + 1, "CALIBRATION_BOUND", last.at + 1, "binding",
                       {"calibration": identity})
    path = tmp_path / "calibration.db"
    with closing(EventStore(path)) as store:
        store.create_match(game.cfg, starting)
        assert store.load_match("s-1").events == starting
        store.append("s-1", (calibrated,))
    with closing(EventStore(path)) as store:
        loaded = store.load_match("s-1")
        assert loaded.events == (*starting, calibrated)
        assert loaded.state() == game.view


def test_create_rejects_review_counterexample_without_writing(tmp_path):
    cfg = replace(config(("Anna",)), profiles={"Anna": None})
    started, = Match.start(cfg, 1.0).events
    wrong = replace(started, data={**cfg.to_data(), "players": ["Anna", "Ben"]})
    with closing(EventStore(tmp_path / "review.db")) as store:
        with pytest.raises(StorageError, match="Startereignis"):
            store.create_match(cfg, (wrong,))
        assert store.match_ids() == ()
        store.create_match(cfg, (started,))
        assert store.load_match(cfg.match_id).events == (started,)


def test_only_absent_profiles_means_legacy_guests(tmp_path):
    cfg = config(("Anna",))
    legacy, = Match.start(cfg, 1.0).events
    explicit_null = replace(legacy, data={**cfg.to_data(), "profiles": None})
    assert Match.replay((legacy,)).state().profiles is None
    with pytest.raises(ValueError, match="Profil"):
        Match.replay((explicit_null,))
    with closing(EventStore(tmp_path / "legacy.db")) as store:
        with pytest.raises(StorageError, match="Startereignis"):
            store.create_match(cfg, (explicit_null,))
        assert store.match_ids() == ()
        store.create_match(cfg, (legacy,))
        assert store.load_match(cfg.match_id).events == (legacy,)


def test_property_accepted_initial_logs_reload_with_the_same_config(tmp_path):
    """Variiert Teilnehmer, Zuordnungen, Konfiguration und mitgelieferte Folgeevents."""
    rng = random.Random(20261129)
    variants = ("original", "players_extra", "players_reordered", "players_text", "players_number",
                "profiles_short", "profiles_null", "wrong_id", "wrong_score", "wrong_rule",
                "wrong_legs", "wrong_type")
    with closing(EventStore(tmp_path / "property.db")) as store:
        profiles = {
            name: store.create_profile({"name": name, "avatar": "target", "prefs": {}}, 1.0)["profile_id"]
            for name in ("Anna", "Ben", "Cem", "Doro")
        }
        accepted = []
        for index in range(120):
            variant = variants[index % len(variants)]
            players = tuple(rng.sample(list(profiles), rng.randint(2, 4)))
            assigned = ({name: rng.choice([profiles[name], None]) for name in players}
                        if (index // len(variants)) % 2 else None)
            cfg = replace(config(players, match_id=f"match-{index}", start_score=rng.choice((301, 501, 701))),
                          profiles=assigned)
            game = GameDriver(cfg)
            game.throws("S1", "T20")
            started, *following = game.match.events
            data = cfg.to_data()
            match variant:
                case "players_extra":
                    data["players"].append("Gast")
                case "players_reordered":
                    data["players"].reverse()
                case "players_text":
                    data["players"] = "".join(players)
                case "players_number":
                    data["players"][0] = 3
                case "profiles_short":
                    data["profiles"] = {players[0]: None}
                case "profiles_null":
                    data["profiles"] = None
                case "wrong_id":
                    data["match_id"] = "anderes-match"
                case "wrong_score":
                    data["start_score"] = 301 if cfg.start_score != 301 else 501
                case "wrong_rule":
                    data["in_rule"] = "UNGÜLTIG"
                case "wrong_legs":
                    data["legs_to_win_set"] = 0
                case "wrong_type":
                    following[-1] = replace(following[-1], type="UNGÜLTIG")
            events = (replace(started, data=data), *following)
            try:
                store.create_match(cfg, events)
            except StorageError:
                assert variant != "original"
            else:
                loaded = store.load_match(cfg.match_id)
                assert loaded.events == events
                assert loaded.state() == game.view
                assert variant == "original"
                accepted.append(cfg.match_id)
        assert len(accepted) == 120 // len(variants)
        assert store.match_ids() == tuple(accepted)


def test_pk02_journal_mode_is_wal(tmp_path):
    """DATA-BASE-001: Datenbank läuft im WAL-Modus (Schnittstelle: WAL, synchronous=FULL)."""
    store, _, _ = filled_store(tmp_path)
    conn = sqlite3.connect(tmp_path / "s.db")
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    finally:
        conn.close()
        store.close()


def test_store_rejects_open_when_sqlite_cannot_enable_wal(tmp_path, monkeypatch):
    connect = sqlite3.connect

    class WithoutWal(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql == "PRAGMA journal_mode=WAL":
                sql = "PRAGMA journal_mode=DELETE"
            return super().execute(sql, *args)

    monkeypatch.setattr(sqlite3, "connect", lambda *args, **kwargs: connect(*args, factory=WithoutWal, **kwargs))
    with pytest.raises(StorageError, match=r"WAL.*delete"):
        EventStore(tmp_path / "without-wal.db").close()


def test_export_connection_enables_query_only_before_transaction(tmp_path, monkeypatch):
    store, _, _ = filled_store(tmp_path)
    connect = sqlite3.connect
    query_only_at_begin = []

    class ObserveSnapshot(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql == "BEGIN":
                query_only_at_begin.append(super().execute("PRAGMA query_only").fetchone()[0])
            return super().execute(sql, *args)

    monkeypatch.setattr(sqlite3, "connect", lambda *args, **kwargs: connect(*args, factory=ObserveSnapshot, **kwargs))
    try:
        with store.read_snapshot() as snapshot:
            assert snapshot.load_events("s-1")
        assert query_only_at_begin == [1]
    finally:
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


def test_unfinished_matches_skip_terminal_events_and_follow_a_corrected_checkout(tmp_path, monkeypatch):
    from localdarts.game import MatchStatus

    with closing(EventStore(tmp_path / "multi.db")) as store:
        _, done = start_session(store, config(match_id="normal"))
        _, aborted = start_session(store, config(match_id="aborted"))
        done.reach_rest(40)
        assert store.unfinished_matches() == ("normal", "aborted")
        checkout = done.play("D20")
        done.advance()
        assert done.view.status is MatchStatus.BEENDET
        assert done.record("MISS").reason == "match_finished"
        assert aborted.abort().status == "ACCEPTED"
        assert aborted.record("MISS").reason == "match_aborted"

        with closing(sqlite3.connect(tmp_path / "multi.db")) as conn:
            rows = conn.execute("SELECT key, value FROM schema_meta WHERE key LIKE 'match_finished:%'").fetchall()
        assert dict(rows) == {
            "match_finished:normal": str(done.match.events[-1].seq),
            "match_finished:aborted": str(aborted.match.events[-1].seq),
        }

        loaded = []
        load_match = store.load_match

        def track_replay(mid):
            loaded.append(mid)
            return load_match(mid)

        monkeypatch.setattr(store, "load_match", track_replay)
        assert store.unfinished_matches() == ()
        assert loaded == []

        assert done.correct(checkout.dart_id, "MISS").status == "ACCEPTED"
        assert done.view.status is MatchStatus.LAEUFT
        assert store.unfinished_matches() == ("normal",)
        assert "aborted" not in loaded


def test_terminal_marker_write_failure_rolls_back_abortion(tmp_path, monkeypatch):
    with closing(EventStore(tmp_path / "multi.db")) as store:
        session, game = start_session(store, config(match_id="running"))
        initial = game.view

        def fail_marker(kind, sql, _args):
            if kind == "execute" and sql.startswith("INSERT INTO schema_meta"):
                raise sqlite3.OperationalError("Testfehler beim Abschlussvermerk")

        with monkeypatch.context() as patch:
            patch.setattr(store, "_conn", ConnProxy(store._conn, fail_marker))
            assert game.abort().status == "NOT_SAVED"

        assert game.view == initial
        assert session.write_failed
        assert len(store.load_events("running")) == 1
        assert store.unfinished_matches() == ("running",)
        assert game.abort().status == "ACCEPTED"
        assert not store.unfinished_matches()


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


# ==== aus test_storage_review1.py (Review-Runde 1, PK-02) ====================
# PK-02 Nachbesserung Version 2: Regressionstests zu den zehn Befunden aus pk-02-review-1.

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

    def failing(self, match_id, evs, **_kwargs):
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
    assert again.schema_version() == 3  # F3.2a: Schema v3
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
        assert store.schema_version() == 3  # F3.2a: Schema v3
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

    def spy(self, match_id, evs, **kwargs):
        calls.append(evs)
        return original(self, match_id, evs, **kwargs)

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

    def failing(self, match_id, evs, **_kwargs):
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


# ==== aus test_storage_review2.py (Review-Runde 2, PK-02) ====================
# PK-02 Nachbesserung Review 2: Rollback-Fehler, Korruption im Schreibpfad, Spaltenprüfung.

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
