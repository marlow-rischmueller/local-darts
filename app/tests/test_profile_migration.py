"""F3.2a: additive Migration, transaktionales Audit und Backup/Restore."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pytest

from helpers import GameDriver, config
from localdarts.game import Event, Match
from localdarts.storage import CorruptDatabaseError, EventStore, create_backup, restore_backup, verify_backup
from localdarts.storage import store as storage
from localdarts.storage.backup import UnverifiedBackupError
from test_backup import refresh_checksum
from test_profiles import audit, patch, profile, setup_info
from test_server_support import SAME, clock, make_app, make_client, new_match, ok  # noqa: F401


def read_history(conn):
    return tuple(conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                 for table in ("matches", "events", "annotations"))


def legacy_v2(path):
    fixtures = []
    for i, players in enumerate((("Anna", "Ben"), ("Gast",))):
        match = GameDriver(config(players, match_id=f"legacy-{i}"))
        match.throws("T20", "MISS", "S1")
        match.advance()
        fixtures.append(match.match)
    with closing(sqlite3.connect(path)) as conn, conn:
        for statement in (*storage._SCHEMA_V1, *storage._SCHEMA_V2):
            conn.execute(statement)
        conn.execute("INSERT INTO schema_meta VALUES ('schema_version', '2')")
        for match in fixtures:
            events = match.events
            mid = match.state().match_id
            conn.execute("INSERT INTO matches VALUES (?,?)", (mid, json.dumps(events[0].to_dict()["data"])))
            conn.executemany("INSERT INTO events VALUES (?,?,?,?,?,?)", [
                (mid, e.seq, str(e.type), e.at, e.command_id, json.dumps(e.to_dict()["data"])) for e in events
            ])
            conn.execute("INSERT INTO annotations VALUES (?,1,'a1','meta','meta',3.0,1,'{}')", (mid,))
    return fixtures


def test_v2_copy_migrates_without_rewriting_history_and_all_players_are_guests(tmp_path, clock):
    old = tmp_path / "legacy.db"
    fixtures = legacy_v2(old)
    path = tmp_path / "localdarts.db"
    shutil.copyfile(old, path)
    with closing(sqlite3.connect(old)) as original:
        before = read_history(original)

    with closing(EventStore(path)) as store:
        assert store.schema_version() == 6
        assert store.match_ids() == tuple(match.state().match_id for match in fixtures)
        for match in fixtures:
            mid = match.state().match_id
            assert store.load_events(mid) == match.events
            assert store.load_match(mid).state() == match.state()
            assert len(store.load_annotations(mid)) == 1
    with closing(sqlite3.connect(path)) as current:
        assert read_history(current) == before
        assert current.execute("SELECT COUNT(*) FROM profiles").fetchone() == (0,)

    with make_client(make_app(tmp_path, clock)) as client:
        assert setup_info(client)["profiles"] == []
        pid = profile(client, "Gast")["profile_id"]
        assert client.get("/api/match-setup/last").status_code == 404
        legacy = client.get(f"/api/matches/{fixtures[-1].state().match_id}/config").json()
        assert legacy["players"] == ["Gast"] and "profiles" not in legacy
        assert client.get(f"/api/profiles/{pid}/stats").json()["matches"] == 0
        assert ok(client.post("/api/matches/legacy-0/resume", json={}, headers=SAME))["scores"] == fixtures[0].state().scores
    with closing(sqlite3.connect(old)) as original:
        assert read_history(original) == before
        assert original.execute("SELECT value FROM schema_meta").fetchone() == ("2",)


def test_failed_v3_schema_check_rolls_back_then_can_retry(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    legacy_v2(path)
    with closing(sqlite3.connect(path)) as conn:
        before = read_history(conn)
    original = storage._SCHEMA_V3
    with monkeypatch.context() as changes:
        changes.setattr(storage, "_SCHEMA_V3", (*original, "CREATE TABLE unexpected (id INTEGER)"))
        with pytest.raises(CorruptDatabaseError):
            EventStore(path)
    with closing(sqlite3.connect(path)) as conn:
        assert read_history(conn) == before
        assert conn.execute("SELECT value FROM schema_meta").fetchone() == ("2",)
        assert conn.execute("SELECT name FROM sqlite_master WHERE name IN ('profiles','profile_log','unexpected')").fetchall() == []
    with closing(EventStore(path)) as store:
        assert store.schema_version() == 6


def test_profile_and_audit_roll_back_together(tmp_path, clock):
    from test_storage_store import ConnProxy

    app = make_app(tmp_path, clock)
    with make_client(app) as client:
        row = profile(client, "Anna")
        store = app.state.matches.store
        original = store._conn

        def fail_audit(kind, sql, _):
            if kind == "execute" and sql.startswith("INSERT INTO profile_log"):
                raise sqlite3.OperationalError("disk full")

        store._conn = ConnProxy(original, fail_audit)
        try:
            assert patch(client, row["profile_id"], name="Neu").status_code == 503
            assert setup_info(client)["profiles"] == [row]
        finally:
            store._conn = original
        assert len(audit(tmp_path / "localdarts.db")) == 1
        assert patch(client, row["profile_id"], name="Neu").status_code == 200
        assert len(audit(tmp_path / "localdarts.db")) == 2


def test_backup_restore_preserves_profiles_audit_and_match_links(tmp_path, clock):
    source = tmp_path / "source"
    with make_client(make_app(source, clock)) as client:
        row = profile(client, "Anna", prefs={"start_score": 701})
        pid = row["profile_id"]
        new_match(client, players=["Anna", "Gast"], profiles={"Anna": pid, "Gast": None}, match_id="m")
        assert patch(client, pid, name="Annika", archived=True).status_code == 200
        before = setup_info(client, "?include_archived=true")
    db = source / "localdarts.db"
    original_audit = audit(db)
    result = create_backup(db, tmp_path / "backups", now=datetime(2026, 11, 28, tzinfo=timezone.utc))
    assert verify_backup(result.path).ok
    target = tmp_path / "restored"
    restored = restore_backup(result.path, target)
    assert audit(restored.db_path) == original_audit
    with make_client(make_app(target, clock)) as client:
        assert setup_info(client, "?include_archived=true") == before
        assert client.get("/api/matches/m/config").json()["profiles"] == {"Anna": pid, "Gast": None}
        assert client.request("DELETE", f"/api/profiles/{pid}", json={}, headers=SAME).status_code == 409

    with closing(sqlite3.connect(result.path / "localdarts.db", isolation_level=None)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("DELETE FROM profiles WHERE profile_id=?", (pid,))
    refresh_checksum(result.path, "localdarts.db")
    verdict = verify_backup(result.path)
    assert not verdict.ok and any("fehlendes Profil" in item for item in verdict.problems)


@pytest.mark.parametrize(("field", "sql"), [
    ("name", "UPDATE profiles SET name='Ben', name_key='ben'"),
    ("archived", "UPDATE profiles SET archived=0"),
    ("avatar", "UPDATE profiles SET avatar='fire'"),
    ("prefs", """UPDATE profiles SET prefs=json_set(prefs, '$.start_score', 301)"""),
    ("fehlendes Profil", "DELETE FROM profiles"),
    ("name_key", "UPDATE profiles SET name_key='falsch'"),
    ("created_at", "UPDATE profiles SET created_at=created_at+10"),
    ("old_json", """INSERT INTO profile_log (profile_id, at, kind, old_json, new_json)
        SELECT profile_id, at+1, 'update', json_set(new_json, '$.name', 'Falsch'), new_json
        FROM profile_log WHERE kind='archive' ORDER BY log_id DESC LIMIT 1"""),
    ("Anlage", """INSERT INTO profile_log (profile_id, at, kind, old_json, new_json)
        SELECT 'neue-id', at+1, 'update', new_json, json_set(new_json, '$.profile_id', 'neue-id')
        FROM profile_log WHERE kind='archive' ORDER BY log_id DESC LIMIT 1"""),
])
def test_backup_rejects_profile_diverging_from_last_log_entry(tmp_path, clock, field, sql):
    source = tmp_path / "source"
    with make_client(make_app(source, clock)) as client:
        row = profile(client, "Anna")
        pid = row["profile_id"]
        # Eine gültige Kette mit mehreren Änderungen und ein regulär gelöschtes Profil bleiben wiederherstellbar.
        assert patch(client, pid, name="Annika", avatar="star").status_code == 200
        assert patch(client, pid, archived=True).status_code == 200
        assert patch(client, pid, archived=False, prefs={"start_score": 701}).status_code == 200
        assert patch(client, pid, archived=True).status_code == 200
        removed = profile(client, "Cem")["profile_id"]
        assert client.request("DELETE", f"/api/profiles/{removed}", json={}, headers=SAME).status_code == 204
    result = create_backup(source / "localdarts.db", tmp_path / "backups", now=datetime(2026, 11, 28, tzinfo=timezone.utc))
    assert verify_backup(result.path).ok
    target = tmp_path / "restored"
    restored = restore_backup(result.path, target)
    before = restored.db_path.read_bytes()

    db = result.path / "localdarts.db"
    with closing(sqlite3.connect(db, isolation_level=None)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute(sql)
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    refresh_checksum(result.path, db.name)

    verdict = verify_backup(result.path)
    assert not verdict.ok
    assert any("profile_log" in problem and field in problem for problem in verdict.problems)
    with pytest.raises(UnverifiedBackupError, match="profile_log"):
        restore_backup(result.path, target, overwrite=True)
    assert restored.db_path.read_bytes() == before


def test_backup_rejects_duplicate_derived_keys_even_for_archived_profiles(tmp_path, clock):
    source = tmp_path / "source"
    with make_client(make_app(source, clock)) as client:
        row = profile(client, "Straße")
        assert patch(client, row["profile_id"], archived=True).status_code == 200
        other = profile(client, "Anderer Name")
    result = create_backup(source / "localdarts.db", tmp_path / "backups", now=datetime(2026, 11, 28, tzinfo=timezone.utc))
    db = result.path / "localdarts.db"
    with closing(sqlite3.connect(db, isolation_level=None)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        # Ein falscher gespeicherter Schlüssel lässt eine zweite Schreibweise zu. Deren Historie ist für sich schlüssig.
        conn.execute("UPDATE profiles SET name_key='falsch' WHERE profile_id=?", (row["profile_id"],))
        conn.execute("UPDATE profiles SET name='STRASSE', name_key='strasse' WHERE profile_id=?", (other["profile_id"],))
        conn.execute("""INSERT INTO profile_log (profile_id, at, kind, old_json, new_json)
            SELECT profile_id, at+1, 'update', new_json, json_set(new_json, '$.name', 'STRASSE')
            FROM profile_log WHERE profile_id=?""", (other["profile_id"],))
    refresh_checksum(result.path, db.name)
    verdict = verify_backup(result.path)
    assert not verdict.ok
    assert any("profile_log" in item and "nicht eindeutig" in item for item in verdict.problems)
    with pytest.raises(UnverifiedBackupError, match="nicht eindeutig"):
        restore_backup(result.path, tmp_path / "target")


@pytest.mark.parametrize(("change", "reason", "repair_in_log"), [
    ({"prefs": {"start_score": 100002}}, "prefs", False),
    ({"prefs": {"start_score": 100002}}, "prefs", True),
    ({"prefs": {"out_rule": "UNGÜLTIG"}}, "prefs", False),
    ({"prefs": {"legs_to_win_set": 21}}, "prefs", False),
    ({"name": "   "}, "Name", False),
    ({"avatar": "fremd"}, "Avatar", False),
])
def test_backup_rejects_illegal_profile_transition_even_when_table_matches(tmp_path, clock, change, reason, repair_in_log):
    source = tmp_path / "source"
    with make_client(make_app(source, clock)) as client:
        row = profile(client, "Anna", avatar="star", prefs={
            "start_score": 701, "in_rule": "DOUBLE", "out_rule": "MASTER", "legs_to_win_set": 20,
            "sets_to_win_match": 2,
        })
        pid = row["profile_id"]
        archived = patch(client, pid, archived=True).json()
        assert archived["archived"] is True

    result = create_backup(source / "localdarts.db", tmp_path / "backups", now=datetime(2026, 11, 28, tzinfo=timezone.utc))
    assert verify_backup(result.path).ok
    restored = restore_backup(result.path, tmp_path / "valid")
    with make_client(make_app(restored.db_path.parent, clock)) as client:
        assert patch(client, pid, archived=False).json()["prefs"] == row["prefs"]
        reply = client.post("/api/matches", json={
            "lineup": [{"slot": 1, "profile_id": pid}], "use_profile_prefs": True,
        }, headers=SAME)
        assert reply.status_code == 201, reply.text
        config = client.get(f"/api/matches/{reply.json()['match_id']}/config").json()
        assert {key: config[key] for key in row["prefs"]} == row["prefs"]

    invalid = {**row, **change, "prefs": {**row["prefs"], **change.get("prefs", {})}}
    db = result.path / "localdarts.db"
    with closing(sqlite3.connect(db, isolation_level=None)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        insert = "INSERT INTO profile_log (profile_id, at, kind, old_json, new_json) VALUES (?,?,?,?,?)"
        conn.execute(insert, (pid, 2000.0, "unarchive", json.dumps(archived), json.dumps(invalid)))
        if repair_in_log:
            conn.execute(insert, (pid, 2001.0, "update", json.dumps(invalid), json.dumps(row)))
        end = row if repair_in_log else invalid
        conn.execute("UPDATE profiles SET name=?, name_key=?, avatar=?, prefs=?, archived=0 WHERE profile_id=?",
                     (end["name"], end["name"].casefold(), end["avatar"], json.dumps(end["prefs"]), pid))
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    refresh_checksum(result.path, db.name)
    verdict = verify_backup(result.path)
    assert not verdict.ok
    assert any("profile_log" in problem and reason in problem for problem in verdict.problems)
    with pytest.raises(UnverifiedBackupError, match="profile_log"):
        restore_backup(result.path, tmp_path / "rejected")


@pytest.mark.parametrize(("field", "value"), [
    ("profile_id", "anna"),
    ("at", "gestern"),
    ("at", float("inf")),
    ("log_id", 0),
])
def test_backup_rejects_invalid_profile_or_ledger_metadata(tmp_path, clock, field, value):
    source = tmp_path / "source"
    with make_client(make_app(source, clock)) as client:
        row = profile(client, "Anna")
    result = create_backup(source / "localdarts.db", tmp_path / "backups", now=datetime(2026, 11, 28, tzinfo=timezone.utc))
    assert verify_backup(result.path).ok
    db = result.path / "localdarts.db"
    with closing(sqlite3.connect(db, isolation_level=None)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        if field in ("profile_id", "log_id"):
            pid = value if field == "profile_id" else "2d6707ad-485d-467f-b26e-8bc783647ea5"
            created = {**row, "profile_id": pid, "name": "Ben", "created_at": 2000.0}
            conn.execute("INSERT INTO profiles VALUES (?,?,?,?,?,?,?)",
                         (pid, "Ben", "ben", row["avatar"], json.dumps(row["prefs"]), 2000.0, 0))
            conn.execute("INSERT INTO profile_log VALUES (?,?,?,?,?,?)",
                         (value if field == "log_id" else None, pid, 2000.0, "create", "null", json.dumps(created)))
        else:
            updated = {**row, "avatar": "star"}
            conn.execute("UPDATE profiles SET avatar='star' WHERE profile_id=?", (row["profile_id"],))
            conn.execute("INSERT INTO profile_log (profile_id, at, kind, old_json, new_json) VALUES (?,?,?,?,?)",
                         (row["profile_id"], value, "update", json.dumps(row), json.dumps(updated)))
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    refresh_checksum(result.path, db.name)
    verdict = verify_backup(result.path)
    assert not verdict.ok
    assert any("profile_log" in item and field in item for item in verdict.problems)
    with pytest.raises(UnverifiedBackupError, match="profile_log"):
        restore_backup(result.path, tmp_path / "rejected")


def test_real_old_database_copy_keeps_every_match_and_row(tmp_path):
    root = os.environ.get("LOCALDARTS_LIVE501_DATA")
    if not root:
        pytest.skip("LOCALDARTS_LIVE501_DATA fehlt")
    source = Path(root) / "app" / "localdarts.db"
    assert source.is_file()
    wal = source.with_name(source.name + "-wal")

    def fingerprints():
        return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (source, wal) if p.is_file()}

    hashes = fingerprints()
    for item in hashes:
        shutil.copyfile(item, tmp_path / item.name)
    assert fingerprints() == hashes, "Live-Datenstamm während der Kopie verändert"
    copy = tmp_path / source.name
    with closing(sqlite3.connect(f"{copy.as_uri()}?mode=ro", uri=True)) as conn:
        version = conn.execute("SELECT value FROM schema_meta").fetchone()
        if version == (str(storage.SCHEMA_VERSION),):
            pytest.skip("Echte Datenbank bereits migriert; v2-Migration ist durch das lokale Fixture abgedeckt")
        assert version in (("2",), ("3",))  # Live-Datenstamm seit F3.2a auf v3, Migration nach v4 (F3.10g) ebenfalls prüfen
        old_rows = read_history(conn)
        old_profiles = conn.execute("SELECT * FROM profiles ORDER BY rowid").fetchall() if version == ("3",) else []
    events_by_match = {row[0]: [] for row in old_rows[0]}
    for mid, seq, kind, at, command, data_json in old_rows[1]:
        events_by_match[mid].append(Event(seq, kind, at, command, json.loads(data_json)))
    assert events_by_match
    with closing(EventStore(copy, allow_in_repo=True)) as store:
        assert store.schema_version() == 6
        assert store.match_ids() == tuple(events_by_match)
        for mid, events in events_by_match.items():
            assert store.load_events(mid) == tuple(events)
            assert store.load_match(mid).state() == Match.replay(events).state()
    with closing(sqlite3.connect(copy)) as conn:
        assert read_history(conn) == old_rows
        assert conn.execute("SELECT * FROM profiles ORDER BY rowid").fetchall() == old_profiles
    assert fingerprints() == hashes
