"""PK-09 Backup/Restore (BKP-001/002/003, BKP-BASE-001, SYS-04/05/06).

Schnittstelle (Testagent-Festlegung, siehe Bericht; Modul `localdarts.storage.backup`):

    create_backup(store_or_db_path, backup_dir, *, now, extra_files=(), reason="scheduled") -> BackupResult
        BackupResult: path (Generationsordner), manifest (dict), created_at (datetime)
    verify_backup(path) -> VerifyResult        # ok: bool, problems: tuple[str, ...], schema_version: int | None
    list_backups(backup_dir) -> BackupListing  # valid / defective (BackupInfo: path, created_at, reason, problems), failed (Fehlversuche)
    rotate_backups(backup_dir, policy, *, now) -> RotationResult   # kept / deleted: tuple[Path]
    restore_backup(path, target, *, overwrite=False, now=None, safety_dir=None) -> RestoreResult
        RestoreResult: db_path, files_dir, previous_backup (Path | None)
    due_daily_backup(backup_dir, *, now, changed_since_last) -> bool
    RotationPolicy(daily=7, weekly=4, monthly=3)
    Fehler: BackupError(StorageError) <- RestoreRefused <- {UnverifiedBackupError, IncompatibleSchemaError, TargetExistsError}

Generationsordner: `manifest.json`, `localdarts.db` (eigenständig, ohne -wal/-shm), `files/<Dateiname>`.
Manifest: format_version, schema_version, created_at (ISO-8601 von `now`), app_version, reason,
files: {relativer Pfad (posix): {sha256, size}}. `now` ist ein naives lokales `datetime`.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from localdarts.storage import backup as backup_module
from localdarts.storage import store as store_module
from helpers import config
from localdarts.game import Match
from localdarts.storage import EventStore, GameSession, StorageError
from localdarts.storage.backup import (
    BackupError,
    IncompatibleSchemaError,
    RestoreRefused,
    RotationPolicy,
    TargetExistsError,
    UnverifiedBackupError,
    create_backup,
    due_daily_backup,
    list_backups,
    restore_backup,
    rotate_backups,
    verify_backup,
)
from test_storage_support import norm, sha256, start_session
from localdarts.storage.store import RestoreInterruptedError

NOW = datetime(2026, 11, 6, 12, 0, 0)
MATCH_ID = "m-bkp"


# --- Hilfen ---------------------------------------------------------------------------
def live_db(tmp_path: Path, name: str = "live") -> Path:
    return tmp_path / name / "localdarts.db"


def open_visit_store(tmp_path, *, name="live"):
    """Match A/B mit offenem Visit: zwei automatische Darts, eine Korrektur (vorläufig, Korrekturversion)."""
    store = EventStore(live_db(tmp_path, name))
    session, drv = start_session(store, config(("A", "B"), match_id=MATCH_ID))
    drv.arm()
    first = drv.play_auto("T20")
    drv.play_auto("S5")
    assert drv.correct(first.dart_id, "S20").status == "ACCEPTED"
    return store, session, drv


def extras(tmp_path: Path) -> list[Path]:
    src = tmp_path / "extra"
    src.mkdir(exist_ok=True)
    (src / "config.json").write_text('{"modus": "x01", "lautstaerke": 3}', encoding="utf-8")
    (src / "calibration.json").write_text('{"version": 7, "kamera": [1, 2, 3]}', encoding="utf-8")
    return [src / "config.json", src / "calibration.json"]


def small_db(tmp_path: Path) -> Path:
    """Kleine Datenbank mit offenem Visit, Store bereits wieder geschlossen."""
    store, _, _ = open_visit_store(tmp_path, name="small")
    store.close()
    return live_db(tmp_path, "small")


def make_backup(tmp_path, bdir=None, *, now=NOW, db=None, **kwargs):
    db = db or small_db(tmp_path)
    return create_backup(db, bdir or tmp_path / "backups", now=now, **kwargs)


def restored_events(result) -> list:
    store = EventStore(result.db_path)
    try:
        return [norm(e) for e in store.load_events(MATCH_ID)]
    finally:
        store.close()


def rewrite_manifest(gen: Path, mutate) -> None:
    path = gen / "manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    if "manifest_sha256" in data:  # Selbst-Hash nachziehen, damit die tiefere Schicht allein geprüft wird
        body = {k: v for k, v in data.items() if k != "manifest_sha256"}
        data["manifest_sha256"] = hashlib.sha256(
            json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
    path.write_text(json.dumps(data), encoding="utf-8")


def refresh_checksum(gen: Path, rel: str) -> None:
    """Macht eine absichtliche Manipulation für die Prüfsumme unsichtbar (prüft die tieferen Schichten)."""
    digest = hashlib.sha256((gen / rel).read_bytes()).hexdigest()
    size = (gen / rel).stat().st_size

    def mutate(data):
        data["files"][rel] = {"sha256": digest, "size": size}

    rewrite_manifest(gen, mutate)


def forge_newer_schema(gen: Path) -> None:
    conn = sqlite3.connect(gen / "localdarts.db")
    try:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("UPDATE schema_meta SET value='99' WHERE key='schema_version'")
        conn.commit()
    finally:
        conn.close()
    refresh_checksum(gen, "localdarts.db")
    rewrite_manifest(gen, lambda d: d.update(schema_version=99))


# --- BKP-001: Erstellung, Manifest, BKP-BASE-001 Umfang ----------------------------------
def test_bkp_001_p_backup_has_manifest_with_checksums_and_schema(tmp_path):
    """T-BKP-001-P: Generation mit Manifest (Schemaversion, Zeitpunkt, Prüfsummen, App-Version), verifizierbar."""
    db = small_db(tmp_path)
    result = create_backup(db, tmp_path / "b", now=NOW, extra_files=extras(tmp_path))
    gen = result.path
    manifest = json.loads((gen / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == store_module.SCHEMA_VERSION
    assert datetime.fromisoformat(manifest["created_at"]) == NOW
    assert isinstance(manifest["app_version"], str) and manifest["app_version"]
    assert set(manifest["files"]) == {"localdarts.db", "files/config.json", "files/calibration.json"}
    for rel, meta in manifest["files"].items():
        assert meta["sha256"] == sha256(gen / rel)
        assert meta["size"] == (gen / rel).stat().st_size
    assert result.manifest == manifest
    verdict = verify_backup(gen)
    assert verdict.ok, verdict.problems
    assert verdict.schema_version == store_module.SCHEMA_VERSION


def test_bkp_001_p_snapshot_is_self_contained_while_store_open(tmp_path):
    """BKP-BASE-001: Snapshot aus offenem Store (mit WAL) enthält alles ohne -wal/-shm."""
    store, _, _ = open_visit_store(tmp_path)
    try:
        result = create_backup(store, tmp_path / "b", now=NOW)
        names = {p.name for p in result.path.iterdir()}
        assert not any(n.endswith(("-wal", "-shm")) for n in names)
        conn = sqlite3.connect(f"file:{(result.path / 'localdarts.db').as_posix()}?mode=ro", uri=True)
        try:
            assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == len(store.load_events(MATCH_ID))
        finally:
            conn.close()
        store.probe()  # Live-Store bleibt nutzbar
    finally:
        store.close()


def test_bkp_base_001_p_provisional_darts_corrections_config_calibration_restored(tmp_path):
    """T-BKP-BASE-001-P: vorläufige Darts, Korrekturversion, Konfiguration und Kalibrierung kommen kohärent zurück."""
    store, session, _ = open_visit_store(tmp_path)
    before_view = session.state()
    before_events = [norm(e) for e in store.load_events(MATCH_ID)]
    extra_src = extras(tmp_path)
    result = create_backup(store, tmp_path / "b", now=NOW, extra_files=extra_src)
    store.close()
    out = restore_backup(result.path, tmp_path / "restored")
    assert restored_events(out) == before_events
    reopened = EventStore(out.db_path)
    try:
        assert reopened.load_match(MATCH_ID).state() == before_view
        assert reopened.schema_version() == store_module.SCHEMA_VERSION
        assert reopened.list_matches()[0].match_id == MATCH_ID
    finally:
        reopened.close()
    for src in extra_src:
        assert (out.files_dir / src.name).read_bytes() == src.read_bytes()


def test_bkp_base_001_n_missing_extra_file_fails_without_generation(tmp_path):
    """T-BKP-BASE-001-N: fehlende Kalibrierdatei lässt die Sicherung scheitern, keine gültige Generation entsteht."""
    db = small_db(tmp_path)
    with pytest.raises(BackupError):
        create_backup(db, tmp_path / "b", now=NOW, extra_files=[tmp_path / "gibt-es-nicht.json"])
    assert list_backups(tmp_path / "b").valid == ()


def test_bkp_base_001_n_duplicate_extra_names_rejected(tmp_path):
    """Gleiche Dateinamen aus verschiedenen Ordnern würden sich überschreiben: ablehnen."""
    a, b = tmp_path / "a", tmp_path / "b2"
    a.mkdir()
    b.mkdir()
    (a / "config.json").write_text("1")
    (b / "config.json").write_text("2")
    with pytest.raises(BackupError):
        create_backup(small_db(tmp_path), tmp_path / "b", now=NOW, extra_files=[a / "config.json", b / "config.json"])
    assert list_backups(tmp_path / "b").valid == ()


def test_bkp_001_n_unreadable_source_db_gives_no_generation(tmp_path):
    with pytest.raises(BackupError):
        create_backup(tmp_path / "fehlt" / "localdarts.db", tmp_path / "b", now=NOW)
    assert list_backups(tmp_path / "b").valid == ()


def test_bkp_001_p_same_timestamp_never_overwrites_a_generation(tmp_path):
    db = small_db(tmp_path)
    first = create_backup(db, tmp_path / "b", now=NOW)
    second = create_backup(db, tmp_path / "b", now=NOW)
    assert first.path != second.path
    assert len(list_backups(tmp_path / "b").valid) == 2
    assert verify_backup(first.path).ok and verify_backup(second.path).ok


def test_bkp_001_p_reason_is_recorded_in_manifest(tmp_path):
    result = make_backup(tmp_path, reason="pre-update")
    assert result.manifest["reason"] == "pre-update"
    assert list_backups(tmp_path / "backups").valid[0].reason == "pre-update"


# --- BKP-001: Fälligkeit ---------------------------------------------------------------
def test_bkp_001_p_due_only_with_change_and_new_day(tmp_path):
    bdir = tmp_path / "b"
    assert due_daily_backup(bdir, now=NOW, changed_since_last=True) is True  # noch nie gesichert
    assert due_daily_backup(bdir, now=NOW, changed_since_last=False) is False
    make_backup(tmp_path, bdir, now=NOW.replace(hour=3))
    assert due_daily_backup(bdir, now=NOW, changed_since_last=True) is False  # heute schon gesichert
    assert due_daily_backup(bdir, now=NOW + timedelta(days=1), changed_since_last=False) is False
    assert due_daily_backup(bdir, now=NOW + timedelta(days=1), changed_since_last=True) is True


def test_bkp_001_p_due_across_midnight(tmp_path):
    bdir = tmp_path / "b"
    make_backup(tmp_path, bdir, now=datetime(2026, 11, 5, 23, 59, 0))
    assert due_daily_backup(bdir, now=datetime(2026, 11, 6, 0, 1, 0), changed_since_last=True) is True
    assert due_daily_backup(bdir, now=datetime(2026, 11, 5, 23, 59, 30), changed_since_last=True) is False


def test_bkp_001_n_defective_generation_of_today_does_not_count_as_backup(tmp_path):
    bdir = tmp_path / "b"
    result = make_backup(tmp_path, bdir, now=NOW.replace(hour=3))
    (result.path / "localdarts.db").write_bytes(b"kaputt")
    assert due_daily_backup(bdir, now=NOW, changed_since_last=True) is True


# --- BKP-003: Verifikation und Korruption ---------------------------------------------------
def _fresh(tmp_path):
    return make_backup(tmp_path, extra_files=extras(tmp_path)).path


def test_bkp_003_p_intact_backup_verifies(tmp_path):
    verdict = verify_backup(_fresh(tmp_path))
    assert verdict.ok and verdict.problems == ()


def test_bkp_003_n_flipped_byte_in_db_detected(tmp_path):
    gen = _fresh(tmp_path)
    data = bytearray((gen / "localdarts.db").read_bytes())
    data[len(data) // 2] ^= 0xFF
    (gen / "localdarts.db").write_bytes(bytes(data))
    verdict = verify_backup(gen)
    assert not verdict.ok and verdict.problems


def test_bkp_003_n_garbage_db_with_matching_checksum_detected_by_integrity(tmp_path):
    """Prüfsumme allein genügt nicht: eine konsistent beschriebene Nicht-Datenbank fällt durch."""
    gen = _fresh(tmp_path)
    (gen / "localdarts.db").write_bytes(b"das ist keine datenbank" * 200)
    refresh_checksum(gen, "localdarts.db")
    result = verify_backup(gen)
    assert not result.ok
    assert not any("Prüfsumme" in problem for problem in result.problems), result.problems


def test_bkp_003_n_events_gap_with_matching_checksum_detected(tmp_path):
    """Fehlende seq bei unverändertem Schema und passenden Prüfsummen wird erkannt."""
    gen = _fresh(tmp_path)
    conn = sqlite3.connect(gen / "localdarts.db")
    try:
        conn.execute("PRAGMA journal_mode=DELETE")
        schema = conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
        trigger = conn.execute("SELECT sql FROM sqlite_master WHERE name='events_no_delete'").fetchone()[0]
        conn.execute("DROP TRIGGER events_no_delete")
        conn.execute("DELETE FROM events WHERE seq = 2")
        conn.execute(trigger)
        conn.commit()
        assert conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall() == schema
        EventStore._verify_schema(conn)
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        conn.close()
    refresh_checksum(gen, "localdarts.db")
    result = verify_backup(gen)
    assert not result.ok
    assert any("Lücke in seq" in problem for problem in result.problems), result.problems
    assert not any("Prüfsumme" in problem for problem in result.problems), result.problems


@pytest.mark.parametrize("damage", ["flip", "garbage", "truncate", "delete"])
def test_bkp_003_n_manifest_damage_detected(tmp_path, damage):
    gen = _fresh(tmp_path)
    manifest = gen / "manifest.json"
    raw = bytearray(manifest.read_bytes())
    if damage == "flip":
        raw[len(raw) // 2] ^= 0x20
        manifest.write_bytes(bytes(raw))
    elif damage == "garbage":
        manifest.write_bytes(b"\x00\xff nicht json")
    elif damage == "truncate":
        manifest.write_bytes(bytes(raw[: len(raw) // 2]))
    else:
        manifest.unlink()
    assert not verify_backup(gen).ok


def test_bkp_003_n_manifest_checksum_tampered_detected(tmp_path):
    gen = _fresh(tmp_path)
    rewrite_manifest(gen, lambda d: d["files"]["localdarts.db"].update(sha256="0" * 64))
    assert not verify_backup(gen).ok


@pytest.mark.parametrize("rel", ["localdarts.db", "files/config.json", "files/calibration.json"])
def test_bkp_003_n_missing_file_detected(tmp_path, rel):
    gen = _fresh(tmp_path)
    (gen / rel).unlink()
    assert not verify_backup(gen).ok


@pytest.mark.parametrize("rel", ["localdarts.db", "files/calibration.json"])
def test_bkp_003_n_truncated_file_detected(tmp_path, rel):
    gen = _fresh(tmp_path)
    data = (gen / rel).read_bytes()
    (gen / rel).write_bytes(data[: len(data) // 2])
    assert not verify_backup(gen).ok


def test_bkp_003_n_extra_file_modified_detected(tmp_path):
    gen = _fresh(tmp_path)
    (gen / "files" / "config.json").write_text('{"modus": "x02"}', encoding="utf-8")
    assert not verify_backup(gen).ok


def test_bkp_003_n_nonexistent_path_is_not_ok(tmp_path):
    assert not verify_backup(tmp_path / "nichts").ok


def test_bkp_003_p_list_separates_valid_and_defective(tmp_path):
    bdir = tmp_path / "b"
    db = small_db(tmp_path)
    gens = [create_backup(db, bdir, now=NOW + timedelta(days=i)) for i in range(3)]
    data = (gens[1].path / "localdarts.db").read_bytes()
    (gens[1].path / "localdarts.db").write_bytes(data[:100])
    (bdir / "fremde-datei.txt").write_text("gehört nicht dazu")
    listing = list_backups(bdir)
    assert [i.path for i in listing.valid] == [gens[2].path, gens[0].path]  # neueste zuerst
    assert [i.path for i in listing.defective] == [gens[1].path]
    assert listing.defective[0].problems
    assert listing.valid[0].created_at == NOW + timedelta(days=2)


def test_bkp_003_p_list_of_missing_dir_is_empty(tmp_path):
    listing = list_backups(tmp_path / "gibt-es-nicht")
    assert listing.valid == () and listing.defective == () and listing.failed == ()


# --- BKP-003: Restore ------------------------------------------------------------------
def test_bkp_003_p_restore_into_isolated_target_and_reopen(tmp_path):
    """Restore auf isoliertem Bestand: Store öffnet, Match identisch, Backup unverändert."""
    store, session, _ = open_visit_store(tmp_path)
    view = session.state()
    events = [norm(e) for e in store.load_events(MATCH_ID)]
    result = create_backup(store, tmp_path / "b", now=NOW)
    store.close()
    gen_hashes = {p.name: sha256(p) for p in result.path.iterdir() if p.is_file()}
    out = restore_backup(result.path, tmp_path / "isolated")
    assert out.previous_backup is None
    assert out.db_path.parent == tmp_path / "isolated"
    assert restored_events(out) == events
    reopened = EventStore(out.db_path)
    try:
        assert reopened.load_match(MATCH_ID).state() == view
        assert Match.replay(reopened.load_events(MATCH_ID)).state() == view
    finally:
        reopened.close()
    assert gen_hashes == {p.name: sha256(p) for p in result.path.iterdir() if p.is_file()}


def test_bkp_003_n_restore_refuses_corrupt_backup_and_creates_nothing(tmp_path):
    gen = _fresh(tmp_path)
    data = bytearray((gen / "localdarts.db").read_bytes())
    data[len(data) // 2] ^= 0xFF
    (gen / "localdarts.db").write_bytes(bytes(data))
    with pytest.raises(UnverifiedBackupError):
        restore_backup(gen, tmp_path / "ziel")
    assert not (tmp_path / "ziel" / "localdarts.db").exists()


def test_bkp_003_n_restore_refuses_missing_manifest(tmp_path):
    gen = _fresh(tmp_path)
    (gen / "manifest.json").unlink()
    with pytest.raises(UnverifiedBackupError):
        restore_backup(gen, tmp_path / "ziel")


def test_bkp_003_p_exceptions_hierarchy():
    assert issubclass(BackupError, StorageError)
    assert issubclass(RestoreRefused, BackupError)
    for cls in (UnverifiedBackupError, IncompatibleSchemaError, TargetExistsError):
        assert issubclass(cls, RestoreRefused)


# --- BKP-002: Rotation -----------------------------------------------------------------
def daily_generations(tmp_path, days: int, start: datetime, *, bdir=None):
    bdir = bdir or tmp_path / "b"
    db = small_db(tmp_path)
    return bdir, [create_backup(db, bdir, now=start + timedelta(days=i)) for i in range(days)]


def kept_dates(bdir) -> set:
    return {i.created_at.date().isoformat() for i in list_backups(bdir).valid}


def test_bkp_002_p_default_policy_values():
    policy = RotationPolicy()
    assert (policy.daily, policy.weekly, policy.monthly) == (7, 4, 3)


def test_bkp_002_p_synthetic_calendar_keeps_7_daily_4_weekly_3_monthly(tmp_path):
    """84 Tage lückenlos (2026-08-15 bis 2026-11-06, Freitag, ISO-KW 45), Sollmenge von Hand gerechnet.

    täglich: 31.10.-06.11. | wöchentlich (jeweils neueste der KW 42-45): 18.10., 25.10., 01.11., 06.11.
    monatlich (neueste von Sep/Okt/Nov): 30.09., 31.10., 06.11.
    """
    start = datetime(2026, 8, 15, 3, 0, 0)
    bdir, gens = daily_generations(tmp_path, 84, start)
    assert gens[-1].created_at.date().isoformat() == "2026-11-06"
    result = rotate_backups(bdir, RotationPolicy(), now=datetime(2026, 11, 6, 12, 0, 0))
    expected = {
        "2026-11-06", "2026-11-05", "2026-11-04", "2026-11-03", "2026-11-02", "2026-11-01", "2026-10-31",
        "2026-10-25", "2026-10-18", "2026-09-30",
    }
    assert kept_dates(bdir) == expected
    assert len(result.kept) == 10 and len(result.deleted) == 74
    for path in result.deleted:
        assert not path.exists()
    for info in list_backups(bdir).valid:
        assert verify_backup(info.path).ok


def test_bkp_002_p_policy_is_configurable(tmp_path):
    bdir, _ = daily_generations(tmp_path, 20, datetime(2026, 10, 10, 3, 0, 0))
    rotate_backups(bdir, RotationPolicy(daily=2, weekly=0, monthly=0), now=datetime(2026, 10, 29, 12, 0, 0))
    assert kept_dates(bdir) == {"2026-10-29", "2026-10-28"}


def test_bkp_002_p_rotation_is_idempotent(tmp_path):
    bdir, _ = daily_generations(tmp_path, 40, datetime(2026, 9, 28, 3, 0, 0))
    now = datetime(2026, 11, 6, 12, 0, 0)
    rotate_backups(bdir, RotationPolicy(), now=now)
    first = kept_dates(bdir)
    again = rotate_backups(bdir, RotationPolicy(), now=now)
    assert kept_dates(bdir) == first and again.deleted == ()


def test_bkp_002_n_rotation_never_deletes_last_intact_generation(tmp_path):
    bdir, gens = daily_generations(tmp_path, 5, datetime(2026, 1, 1, 3, 0, 0))
    for gen in gens[1:]:  # alle außer der ältesten defekt
        (gen.path / "localdarts.db").write_bytes(b"kaputt")
    rotate_backups(bdir, RotationPolicy(), now=datetime(2027, 1, 1, 12, 0, 0))  # weit außerhalb jedes Fensters
    assert [i.path for i in list_backups(bdir).valid] == [gens[0].path]
    assert verify_backup(gens[0].path).ok
    # Auch bei Aufbewahrung null bleibt die letzte intakte Generation.
    rotate_backups(bdir, RotationPolicy(daily=0, weekly=0, monthly=0), now=datetime(2027, 1, 1, 12, 0, 0))
    assert [i.path for i in list_backups(bdir).valid] == [gens[0].path]


def test_bkp_002_n_defective_generations_do_not_displace_valid_ones(tmp_path):
    """Die 4 neuesten Tage sind defekt; daily=3 behält die 3 neuesten GÜLTIGEN, nicht defekte."""
    bdir, gens = daily_generations(tmp_path, 10, datetime(2026, 10, 20, 3, 0, 0))
    for gen in gens[-4:]:
        (gen.path / "localdarts.db").write_bytes(b"kaputt")
    rotate_backups(bdir, RotationPolicy(daily=3, weekly=0, monthly=0), now=datetime(2026, 10, 29, 12, 0, 0))
    assert kept_dates(bdir) == {"2026-10-25", "2026-10-24", "2026-10-23"}
    for gen in gens[-4:]:  # defekte werden nie still gelöscht und bleiben sichtbar
        assert gen.path.exists()
    assert len(list_backups(bdir).defective) == 4


def test_bkp_002_n_all_defective_except_one_over_months(tmp_path):
    """Kalender über mehrere Monate, alle Generationen defekt außer einer mitten im Bestand."""
    bdir, gens = daily_generations(tmp_path, 100, datetime(2026, 7, 29, 3, 0, 0))
    keep_idx = 40
    for i, gen in enumerate(gens):
        if i != keep_idx:
            (gen.path / "localdarts.db").write_bytes(b"kaputt")
    rotate_backups(bdir, RotationPolicy(), now=datetime(2026, 11, 6, 12, 0, 0))
    valid = list_backups(bdir).valid
    assert [i.path for i in valid] == [gens[keep_idx].path]
    assert restore_backup(valid[0].path, tmp_path / "r").db_path.exists()


def test_bkp_002_p_pre_update_generation_is_protected(tmp_path):
    """Vor-Update-Backups werden nicht still rotiert."""
    db = small_db(tmp_path)
    bdir = tmp_path / "b"
    protected = create_backup(db, bdir, now=datetime(2026, 1, 5, 3, 0, 0), reason="pre-update")
    for i in range(20):
        create_backup(db, bdir, now=datetime(2026, 10, 10, 3, 0, 0) + timedelta(days=i))
    rotate_backups(bdir, RotationPolicy(), now=datetime(2026, 10, 29, 12, 0, 0))
    assert protected.path.exists() and verify_backup(protected.path).ok


def test_rotation_keeps_old_manual_backup_outside_all_windows(tmp_path):
    bdir, scheduled = daily_generations(tmp_path, 20, datetime(2026, 10, 10, 3))
    db = live_db(tmp_path, "small")
    for month in (8, 9):
        create_backup(db, bdir, now=datetime(2026, month, 20, 3))
    manual = create_backup(db, bdir, now=datetime(2026, 1, 5, 3), reason="manual")
    before = tree_bytes(manual.path)

    result = rotate_backups(bdir, RotationPolicy(), now=NOW)

    assert scheduled[0].path in result.deleted
    assert manual.path in result.kept
    assert tree_bytes(manual.path) == before
    assert verify_backup(manual.path).ok


def test_rotation_keeps_scheduled_backup_containing_a_manual_backup(tmp_path):
    db = small_db(tmp_path)
    manual = make_backup(tmp_path, tmp_path / "source", db=db, reason="manual")
    extras = {f"{manual.path.name}/{file.relative_to(manual.path).as_posix()}": file
              for file in manual.path.rglob("*") if file.is_file()}
    scheduled = make_backup(tmp_path, db=db, extra_files=extras)
    nested = scheduled.path / "files" / manual.path.name
    assert verify_backup(nested).ok
    latest = make_backup(tmp_path, db=db, now=NOW + timedelta(days=1))

    result = rotate_backups(scheduled.path.parent, RotationPolicy(daily=1, weekly=0, monthly=0),
                            now=latest.created_at)

    assert scheduled.path in result.kept
    assert verify_backup(nested).ok


# --- SYS-04: Backup bei laufendem Spiel -----------------------------------------------------
def test_sys_04_open_visit_backup_restores_exact_snapshot_and_game_continues(tmp_path):
    """Backup bei offenem Visit (2 Darts); danach kommt Dart 3 live. Restore = Stand mit 2 Darts, spielbar."""
    store, session, drv = open_visit_store(tmp_path)
    snap_view = session.state()
    snap_events = [norm(e) for e in store.load_events(MATCH_ID)]
    result = create_backup(store, tmp_path / "b", now=NOW)
    drv.play_auto("S1")  # Dart 3 nach dem Backup
    assert len(store.load_events(MATCH_ID)) > len(snap_events)
    store.close()
    out = restore_backup(result.path, tmp_path / "r")
    assert restored_events(out) == snap_events
    reopened = EventStore(out.db_path)
    try:
        assert reopened.load_match(MATCH_ID).state() == snap_view
        resumed = GameSession.resume(reopened, MATCH_ID, 99.0)
        assert resumed.state().revision >= snap_view.revision
        assert len(resumed.state().darts) == len(snap_view.darts)
    finally:
        reopened.close()


def test_sys_04_concurrent_writes_give_consistent_prefix_snapshots(tmp_path, monkeypatch):
    """Während der Schreiber Darts, Korrekturen und Entnahmen schreibt, entstehen mehrere Backups.

    Jede Generation muss ein Präfix der finalen Eventfolge sein, genau an einer Kommandogrenze enden
    (kein halbes Visit/Leg/Korrektur) und per Replay einen konsistenten Zustand ergeben.
    """
    store, session, drv = open_visit_store(tmp_path)
    boundaries: list[int] = [len(session.events)]
    errors: list[BaseException] = []
    permits = queue.Queue()
    committed = queue.Queue()
    overlaps = []
    drv.after_send = lambda command, outcome: boundaries.append(len(session.events))

    def writer():
        try:
            for round_no in range(25):
                if permits.get(timeout=20) == "stop":
                    return
                drv.play_auto("S1")
                target = drv.view.darts[-1].dart_id
                drv.correct(target, "S2" if round_no % 2 else "S3")
                drv.takeout()
                drv.rearm()
                drv.play_auto("S1")
                drv.play_auto("S1")
                committed.put(len(session.events))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    # Native SQLite-Backup schrittweise: der erste Progress-Callback wartet auf
    # einen bestätigten Schreibdurchlauf. Damit überlappt jeder Snapshot wirklich.
    connect = sqlite3.connect

    class InterleavedConnection(sqlite3.Connection):
        def backup(self, destination, **kwargs):
            signalled = False

            def progress(status, remaining, total):
                nonlocal signalled
                if not signalled:
                    signalled = True
                    permits.put("write")
                    overlaps.append(committed.get(timeout=20))

            return super().backup(destination, pages=1, progress=progress)

    def interleaved_connect(database, *args, **kwargs):
        if kwargs.get("uri") and "mode=ro" in str(database) and "immutable" not in str(database):
            kwargs["factory"] = InterleavedConnection
        return connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", interleaved_connect)
    thread = threading.Thread(target=writer, daemon=True)
    thread.start()
    gens = []
    try:
        for i in range(6):
            gens.append(create_backup(live_db(tmp_path), tmp_path / "b", now=NOW + timedelta(minutes=i)))
        for _ in range(19):
            permits.put("write")
        for _ in range(19):
            committed.get(timeout=20)
    finally:
        permits.put("stop")
        thread.join(25)
    assert len(overlaps) == 6 and overlaps == sorted(set(overlaps))
    assert not thread.is_alive() and not errors, errors
    final = [norm(e) for e in store.load_events(MATCH_ID)]
    store.close()
    allowed = set(boundaries)
    for n, gen in enumerate(gens):
        assert verify_backup(gen.path).ok
        out = restore_backup(gen.path, tmp_path / f"r{n}")
        events = restored_events(out)
        assert events == final[: len(events)]
        assert [e[0] for e in events] == list(range(1, len(events) + 1))
        assert len(events) in allowed, "Backup endet mitten in einem Kommando"
        assert len(events) < len(final), "Snapshot darf nicht erst den Endstand sehen"
        reopened = EventStore(out.db_path)
        try:
            state = reopened.load_match(MATCH_ID).state()
            assert state == Match.replay(reopened.load_events(MATCH_ID)).state()
        finally:
            reopened.close()


# --- SYS-05: abgebrochene Sicherung ---------------------------------------------------------------
def test_sys_05_aborted_b1_keeps_b0_restorable_and_retry_works(tmp_path):
    """B0 gilt weiter, B1 hinterlässt keine Dateien, Wiederholung klappt."""
    db = small_db(tmp_path)
    bdir = tmp_path / "b"
    b0 = create_backup(db, bdir, now=NOW, extra_files=extras(tmp_path), reason="pre-update")
    with pytest.raises(BackupError):
        create_backup(db, bdir, now=NOW + timedelta(hours=1), extra_files=[extras(tmp_path)[0], tmp_path / "weg.json"])
    listing = list_backups(bdir)
    assert [i.path for i in listing.valid] == [b0.path]
    assert listing.failed == ()
    assert list(bdir.iterdir()) == [b0.path]
    assert verify_backup(b0.path).ok
    out = restore_backup(b0.path, tmp_path / "r")
    assert restored_events(out)
    assert (out.files_dir / "calibration.json").exists()
    retry = create_backup(db, bdir, now=NOW + timedelta(hours=2), extra_files=extras(tmp_path))
    assert {i.path for i in list_backups(bdir).valid} == {b0.path, retry.path}


def test_sys_05_aborted_generation_is_never_valid_and_not_rotated_in(tmp_path):
    """Ein Fehlversuch verdrängt bei der Rotation keine gültige Generation."""
    db = small_db(tmp_path)
    bdir = tmp_path / "b"
    b0 = create_backup(db, bdir, now=NOW)
    with pytest.raises(BackupError):
        create_backup(db, bdir, now=NOW + timedelta(days=1), extra_files=[tmp_path / "weg.json"])
    rotate_backups(bdir, RotationPolicy(daily=1, weekly=0, monthly=0), now=NOW + timedelta(days=1))
    assert [i.path for i in list_backups(bdir).valid] == [b0.path]


# --- SYS-06: Restore über neuere Daten ----------------------------------------------------------
def _live_with_newer_data(tmp_path):
    """B0 bei 2 Darts, danach neue Darts im Live-Bestand (Store geschlossen). Rückgabe: (B0, live_dir, neue Events)."""
    store, session, drv = open_visit_store(tmp_path)
    b0 = create_backup(store, tmp_path / "b", now=NOW)
    drv.play_auto("S1")
    drv.takeout()
    newer = [norm(e) for e in store.load_events(MATCH_ID)]
    store.close()
    return b0, live_db(tmp_path).parent, newer


def test_sys_06_restore_over_existing_data_without_overwrite_aborts(tmp_path):
    b0, live_dir, _ = _live_with_newer_data(tmp_path)
    before = sha256(live_dir / "localdarts.db")
    with pytest.raises(TargetExistsError):
        restore_backup(b0.path, live_dir)
    assert sha256(live_dir / "localdarts.db") == before


def test_sys_06_overwrite_saves_newer_data_first(tmp_path):
    b0, live_dir, newer = _live_with_newer_data(tmp_path)
    safety = tmp_path / "safety"
    out = restore_backup(b0.path, live_dir, overwrite=True, now=NOW + timedelta(hours=5), safety_dir=safety)
    assert out.previous_backup is not None and out.previous_backup.parent == safety
    assert verify_backup(out.previous_backup).ok
    # Sicherung enthält die neueren Daten, die der Restore ersetzt.
    prev = restore_backup(out.previous_backup, tmp_path / "prev")
    assert restored_events(prev) == newer
    # Ziel hat jetzt den B0-Stand (weniger Events) und ist öffenbar.
    now_events = restored_events(out)
    assert len(now_events) < len(newer) and now_events == newer[: len(now_events)]
    assert out.db_path == live_dir / "localdarts.db"


def test_sys_06_overwrite_default_safety_dir_is_backup_dir(tmp_path):
    b0, live_dir, _ = _live_with_newer_data(tmp_path)
    out = restore_backup(b0.path, live_dir, overwrite=True, now=NOW + timedelta(hours=5))
    assert out.previous_backup is not None and out.previous_backup.parent == b0.path.parent
    assert out.previous_backup != b0.path


@pytest.mark.parametrize("location", [".", "files/backups"])
def test_restore_refuses_to_replace_manual_backup(tmp_path, location):
    source = make_backup(tmp_path, extra_files=extras(tmp_path))
    target = tmp_path / "target"
    manual = make_backup(tmp_path, target / location, db=live_db(tmp_path, "small"), reason="manual")
    if location == ".":
        target = manual.path
    else:
        (target / "localdarts.db").write_bytes((source.path / "localdarts.db").read_bytes())
    before = tree_bytes(target)

    with pytest.raises(RestoreRefused, match="manuelle Sicherung"):
        restore_backup(source.path, target, overwrite=True, now=NOW)

    assert tree_bytes(target) == before
    assert verify_backup(manual.path).ok
    assert len(list_backups(source.path.parent).valid) == 1


def test_restore_cli_refuses_manual_target_before_creating_lock_file(tmp_path):
    source = make_backup(tmp_path)
    target = make_backup(tmp_path, db=live_db(tmp_path, "small"), reason="manual").path
    before = tree_bytes(target)

    result = subprocess.run(
        [sys.executable, "-m", "localdarts.storage.restore", "--data-dir", str(target),
         str(source.path), "--overwrite"], capture_output=True, timeout=30,
        env={**os.environ, "PYTHONPATH": str(Path(backup_module.__file__).parents[2])},
    )

    assert result.returncode == 1, result.stdout
    assert "manuelle Sicherung" in result.stderr.decode(errors="replace")
    assert tree_bytes(target) == before


def test_restore_leaves_existing_staging_directory_with_manual_backup(tmp_path, monkeypatch):
    source = make_backup(tmp_path)
    target = tmp_path / "target"
    token = backup_module.uuid.uuid4()
    staging = target / f".restore-new-{token.hex}"
    manual = make_backup(tmp_path, staging, db=live_db(tmp_path, "small"), reason="manual")
    before = tree_bytes(target)
    monkeypatch.setattr(backup_module.uuid, "uuid4", lambda: token)

    with pytest.raises(BackupError):
        restore_backup(source.path, target)

    assert tree_bytes(target) == before
    assert verify_backup(manual.path).ok


def test_sys_06_restore_into_empty_or_new_target_needs_no_overwrite(tmp_path):
    b0, _, _ = _live_with_newer_data(tmp_path)
    (tmp_path / "leer").mkdir()
    assert restore_backup(b0.path, tmp_path / "leer").db_path.exists()
    assert restore_backup(b0.path, tmp_path / "neu" / "tief").db_path.exists()


def test_sys_06_newer_schema_backup_is_refused_even_with_overwrite(tmp_path):
    """Keine inkompatible alte App auf neuen Daten: Backup mit Schemaversion 99 wird abgelehnt, Ziel bleibt."""
    b0, live_dir, _ = _live_with_newer_data(tmp_path)
    forge_newer_schema(b0.path)
    before = sha256(live_dir / "localdarts.db")
    with pytest.raises(IncompatibleSchemaError):
        restore_backup(b0.path, tmp_path / "isoliert")
    assert not (tmp_path / "isoliert" / "localdarts.db").exists()
    with pytest.raises(IncompatibleSchemaError):
        restore_backup(b0.path, live_dir, overwrite=True, now=NOW, safety_dir=tmp_path / "s")
    assert sha256(live_dir / "localdarts.db") == before


def test_sys_06_corrupt_backup_with_overwrite_leaves_target_untouched(tmp_path):
    b0, live_dir, _ = _live_with_newer_data(tmp_path)
    (b0.path / "localdarts.db").write_bytes(b"kaputt")
    before = sha256(live_dir / "localdarts.db")
    with pytest.raises(UnverifiedBackupError):
        restore_backup(b0.path, live_dir, overwrite=True, now=NOW, safety_dir=tmp_path / "s")
    assert sha256(live_dir / "localdarts.db") == before


# --- Nachbesserung 1: verbindlicher Wiederanlaufvertrag ---------------------------------
# Neue API (lokale Imports/Lookups verhindern einen Abbruch der gesamten Collection):
# store.RestoreInterruptedError(StorageError), auch aus backup importierbar.
# backup.recover_interrupted_restore(target: Path) -> RecoveryResult
# RecoveryResult: target: Path (aufgelöst), recovered: bool (Journal bearbeitet).
# Ohne Journal: recovered=False, keine Änderung. Vollständiger Rückbau: True.
# Unvollständiger Rückbau: BackupError, Journal bleibt; alle Schritte versuchen.
# Journalformat bleibt Implementierungsdetail; Name und Persistenz sind verbindlich.
JOURNAL = ".restore-journal.json"


def recovery_api():
    recover = getattr(backup_module, "recover_interrupted_restore", None)
    result_type = getattr(backup_module, "RecoveryResult", None)
    interrupted = getattr(store_module, "RestoreInterruptedError", None)
    assert callable(recover), "recover_interrupted_restore(target) fehlt"
    assert isinstance(result_type, type), "RecoveryResult fehlt"
    assert isinstance(interrupted, type) and issubclass(interrupted, StorageError)
    assert getattr(backup_module, "RestoreInterruptedError", None) is interrupted
    return recover, result_type, interrupted


def tree_bytes(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def restore_case(tmp_path):
    b0, target, newer = _live_with_newer_data(tmp_path)
    (target / "files").mkdir()
    (target / "files" / "config.json").write_bytes(b'{"live": true}')
    return b0, target, newer


@pytest.mark.parametrize("location", ["target", "files", "files/safety", "resolved"])
@pytest.mark.parametrize("overwritten", [False, True])
def test_revision_1_safety_inside_target_refused_before_writes(tmp_path, location, overwritten):
    b0, target, _ = _live_with_newer_data(tmp_path)
    if not overwritten:
        target = tmp_path / "empty"
    choices = {"target": target, "files": target / "files", "files/safety": target / "files" / "safety",
               "resolved": target / ".." / target.name / "files" / "safety"}
    before = tree_bytes(tmp_path)
    with pytest.raises(RestoreRefused):
        restore_backup(b0.path, target, overwrite=overwritten, safety_dir=choices[location], now=NOW)
    assert tree_bytes(tmp_path) == before
    assert not (target / JOURNAL).exists()
    assert not (target / "files").exists()


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("explicit_safety", [False, True])
def test_revision_1_source_in_target_refused_before_writes(tmp_path, nested, explicit_safety):
    db = small_db(tmp_path)
    target = tmp_path / "target"
    # Quellgeneration ist entweder das Ziel selbst oder liegt darunter.
    gen = create_backup(db, target / "files" / "backups", now=NOW).path
    if not nested:
        target = gen
    before = tree_bytes(tmp_path)
    with pytest.raises(RestoreRefused):
        restore_backup(gen, target, overwrite=True, now=NOW,
                       safety_dir=tmp_path / "safe" if explicit_safety else None)
    assert tree_bytes(tmp_path) == before


# os._exit umgeht auch finally-Blöcke: tatsächlicher Prozessabbruch an Dateisystemgrenzen.
CRASH_SCRIPT = r"""
import json, os, sys
from pathlib import Path
from localdarts.storage import backup as b

gen, target, safety = map(Path, sys.argv[1:4])
phase = sys.argv[4]
mode = sys.argv[5]
journal = target / ".restore-journal.json"
replace, unlink, sync_file, sync_dir, rmtree = os.replace, os.unlink, b._fsync_file, b._fsync_dir, b.shutil.rmtree
synced = False
parent_synced = False

def die(point):
    if phase == point:
        os._exit(73)

def fsync_file(path):
    global synced
    sync_file(path)
    if Path(path) == journal:
        synced = True
        die("journal_synced")

def fsync_dir(path):
    global parent_synced
    sync_dir(path)
    if Path(path) == target and synced:
        parent_synced = True

def move(source, dest, *args, **kwargs):
    source, dest = Path(source), Path(dest)
    if mode == "restore" and source.parent == target and dest.parent.name.startswith(".restore-old-"):
        assert journal.exists(), "Kein Journal vor erstem Verschieben"
        assert synced and parent_synced, "Journal/Verzeichnis nicht vor Tausch fsync-gesichert"
        payload = journal.read_text(encoding="utf-8")
        json.loads(payload)
        assert gen.name in payload and "localdarts.db" in payload and "files" in payload
        replace(source, dest, *args, **kwargs)
        die("hold_" + source.name)
        return
    replace(source, dest, *args, **kwargs)
    if mode == "restore" and source.parent.name.startswith(".restore-new-") and dest.parent == target:
        die("install_" + dest.name)
    if mode == "recover" and source.parent.name.startswith(".restore-old-") and dest.parent == target:
        die("recover_" + dest.name)

def remove(path, *args, **kwargs):
    if Path(path) == journal:
        die("journal_before_remove")
        unlink(path, *args, **kwargs)
        die("journal_removed")
    else:
        unlink(path, *args, **kwargs)

def cleanup(path, *args, **kwargs):
    if Path(path).name.startswith(".restore-old-"):
        if mode == "restore":
            assert not journal.exists(), "Altbestand vor Journalabschluss gelöscht"
            die("old_cleanup")
    return rmtree(path, *args, **kwargs)

b._fsync_file, b._fsync_dir = fsync_file, fsync_dir
os.replace, os.unlink, b.shutil.rmtree = move, remove, cleanup
if mode == "restore":
    # Sidecars erst nach abgeschlossener Vorsicherung materialisieren; kein SQLite-Handle offen.
    safety_backup = b._safety_backup
    def with_sidecars(*args, **kwargs):
        result = safety_backup(*args, **kwargs)
        for suffix in ("-wal", "-shm"):
            (target / ("localdarts.db" + suffix)).write_bytes(b"")
        return result
    b._safety_backup = with_sidecars
    b.restore_backup(gen, target, overwrite=True, safety_dir=safety)
else:
    b.recover_interrupted_restore(target)
"""


def crash_process(b0, target, phase, *, mode="restore"):
    run = subprocess.run([sys.executable, "-c", CRASH_SCRIPT, str(b0.path), str(target),
                          str(target.parent / "safety"), phase, mode],
                         capture_output=True, text=True, timeout=30,
                         env={**os.environ, "PYTHONPATH": str(Path(backup_module.__file__).parents[2])})
    assert run.returncode == 73, (phase, run.returncode, run.stdout, run.stderr)


RESTORE_CRASHES = ["journal_synced", "hold_localdarts.db", "hold_localdarts.db-wal",
                   "hold_localdarts.db-shm", "hold_files", "install_localdarts.db", "install_files",
                   "journal_before_remove", "journal_removed", "old_cleanup"]


@pytest.mark.parametrize("location", ["staging", "files"])
def test_restore_recovery_preserves_manual_backup_in_cleanup_path(tmp_path, location):
    source, target, _ = restore_case(tmp_path)
    crash_process(source, target, "install_files")
    directory = next(target.glob(".restore-new-*")) if location == "staging" else target / "files"
    manual = make_backup(tmp_path, directory / "backups", reason="manual")
    before = tree_bytes(target)

    with pytest.raises(RestoreRefused, match="manuelle Sicherung"):
        backup_module.recover_interrupted_restore(target)

    assert tree_bytes(target) == before
    assert verify_backup(manual.path).ok


@pytest.mark.parametrize("phase", RESTORE_CRASHES)
def test_revision_2_crash_each_restore_stage_blocks_or_commits_and_recovers(tmp_path, phase):
    b0, target, newer = restore_case(tmp_path)
    before = tree_bytes(target)
    crash_process(b0, target, phase)
    recover, result_type, interrupted = recovery_api()
    journal = target / JOURNAL
    if phase in {"journal_removed", "old_cleanup"}:
        assert not journal.exists()
        result = recover(target)
        assert isinstance(result, result_type) and result.target == target.resolve() and result.recovered is False
        installed = restored_events(type("Restored", (), {"db_path": target / "localdarts.db"}))
        assert installed == newer[:len(installed)] and len(installed) < len(newer)
    else:
        assert journal.is_file()
        after_crash = tree_bytes(target)
        with pytest.raises(interrupted):
            EventStore(target / "localdarts.db")
        assert tree_bytes(target) == after_crash  # auch keine neue leere DB/WAL/SHM
        result = recover(target)
        assert isinstance(result, result_type) and result.target == target.resolve() and result.recovered is True
        assert not journal.exists()
        for rel, content in before.items():
            assert (target / rel).read_bytes() == content
        reopened = EventStore(target / "localdarts.db")
        try:
            assert [norm(e) for e in reopened.load_events(MATCH_ID)] == newer
        finally:
            reopened.close()
    after = tree_bytes(target)
    assert recover(target).recovered is False
    assert tree_bytes(target) == after
    assert verify_backup(b0.path).ok
    assert any(i.reason == "pre-restore" for i in list_backups(target.parent / "safety").valid)


@pytest.mark.parametrize("phase", ["recover_localdarts.db", "recover_localdarts.db-wal",
                                   "recover_localdarts.db-shm", "recover_files",
                                   "journal_before_remove", "journal_removed"])
def test_revision_2_recovery_itself_can_crash_and_repeat(tmp_path, phase):
    b0, target, newer = restore_case(tmp_path)
    before = tree_bytes(target)
    crash_process(b0, target, "journal_before_remove")
    recover, _, interrupted = recovery_api()
    crash_process(b0, target, phase, mode="recover")
    if phase != "journal_removed":
        assert (target / JOURNAL).exists()
        with pytest.raises(interrupted):
            EventStore(target / "localdarts.db")
    recover(target)
    assert not (target / JOURNAL).exists()
    for rel, content in before.items():
        assert (target / rel).read_bytes() == content
    reopened = EventStore(target / "localdarts.db")
    try:
        assert [norm(e) for e in reopened.load_events(MATCH_ID)] == newer
    finally:
        reopened.close()
    assert recover(target).recovered is False


@pytest.mark.parametrize("existing", [False, True])
def test_revision_2_store_refuses_even_unreadable_journal_without_touching_db(tmp_path, existing):
    _, _, interrupted = recovery_api()
    target = tmp_path / "guarded"
    target.mkdir()
    if existing:
        db = small_db(tmp_path)
        (target / "localdarts.db").write_bytes(db.read_bytes())
    (target / JOURNAL).write_bytes(b"incomplete json")
    before = tree_bytes(target)
    with pytest.raises(interrupted):
        EventStore(target / "localdarts.db")
    assert tree_bytes(target) == before


def test_revision_2_recovery_without_journal_is_noop_including_missing_target(tmp_path):
    recover, result_type, _ = recovery_api()
    target = tmp_path / "missing"
    result = recover(target)
    assert isinstance(result, result_type) and result.target == target.resolve() and result.recovered is False
    assert not target.exists()
    target.mkdir()
    (target / ".restore-old-unrelated").mkdir()
    (target / ".restore-old-unrelated" / "keep").write_bytes(b"unrelated")
    before = tree_bytes(target)
    assert recover(target).recovered is False
    assert tree_bytes(target) == before


@pytest.mark.parametrize("fault", ["unlink_new_db", "return_old_files", "old_rmdir"])
def test_revision_3_rollback_attempts_every_step_and_preserves_original_cause(tmp_path, monkeypatch, fault):
    b0, target, newer = restore_case(tmp_path)
    before = tree_bytes(target)
    first = PermissionError("injected install files failure")
    secondary = PermissionError("injected rollback " + fault)
    replace, unlink, rmdir = os.replace, Path.unlink, Path.rmdir
    attempted = []

    def move(source, dest, *args, **kwargs):
        source, dest = Path(source), Path(dest)
        if source.parent.name.startswith(".restore-new-") and source.name == "files":
            raise first
        if source.parent.name.startswith(".restore-old-") and dest.parent == target:
            attempted.append(source.name)
            if fault == "return_old_files" and source.name == "files":
                raise secondary
        return replace(source, dest, *args, **kwargs)

    def remove(path, *args, **kwargs):
        if path == target / "localdarts.db" and fault == "unlink_new_db":
            attempted.append("unlink")
            raise secondary
        return unlink(path, *args, **kwargs)

    def remove_dir(path, *args, **kwargs):
        if path.name.startswith(".restore-old-") and fault == "old_rmdir":
            attempted.append("rmdir")
            raise secondary
        return rmdir(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", move)
        patch.setattr(Path, "unlink", remove)
        patch.setattr(Path, "rmdir", remove_dir)
        with pytest.raises(BackupError) as raised:
            restore_backup(b0.path, target, overwrite=True, safety_dir=tmp_path / "safe", now=NOW)
    assert raised.value.__cause__ is first
    assert str(first) in str(raised.value) and str(secondary) in str(raised.value)
    assert {"localdarts.db", "files"} <= set(attempted)
    if fault == "old_rmdir":
        assert "rmdir" in attempted
    recover, _, interrupted = recovery_api()
    # Bei Cleanup-Fehler darf entweder bereits vollständig zurückgebaut sein,
    # oder das Journal sichert den noch unvollständigen Rückbau ab.
    complete = all((target / rel).is_file() and (target / rel).read_bytes() == content
                   for rel, content in before.items())
    if not complete:
        assert (target / JOURNAL).is_file()
        with pytest.raises(interrupted):
            EventStore(target / "localdarts.db")
    recover(target)
    for rel, content in before.items():
        assert (target / rel).read_bytes() == content
    assert not (target / JOURNAL).exists()


@pytest.mark.skipif(sys.platform != "win32", reason="echte Windows-Delete-Share-Sperre")
def test_revision_3_windows_open_handle_refuses_swap_and_preserves_live_data(tmp_path):
    import ctypes
    from ctypes import wintypes

    b0, target, newer = restore_case(tmp_path)
    before = tree_bytes(target)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    # GENERIC_READ, FILE_SHARE_READ|WRITE (bewusst ohne DELETE), OPEN_EXISTING.
    handle = kernel.CreateFileW(str(target / "localdarts.db"), 0x80000000, 3, None, 3, 0x80, None)
    assert handle != wintypes.HANDLE(-1).value, ctypes.get_last_error()
    try:
        with pytest.raises(BackupError) as raised:
            restore_backup(b0.path, target, overwrite=True, safety_dir=tmp_path / "safe", now=NOW)
        assert isinstance(raised.value.__cause__, OSError)
    finally:
        assert kernel.CloseHandle(handle)
    for rel, content in before.items():
        assert (target / rel).read_bytes() == content
    assert not (target / JOURNAL).exists()
    assert verify_backup(b0.path).ok


@pytest.mark.parametrize("change", ["content_same_stat", "size", "mtime"])
@pytest.mark.parametrize("persistent", [False, True])
@pytest.mark.parametrize("moment", ["snapshot", "copy"])
def test_revision_4_extra_changes_retry_whole_snapshot_at_most_three_times(
    tmp_path, monkeypatch, change, persistent, moment,
):
    db = small_db(tmp_path)
    extra = extras(tmp_path)[1]
    snapshot = backup_module._snapshot
    calls = []

    def mutate_extra():
        if persistent or len(calls) == 1:
            stat = extra.stat()
            if change == "content_same_stat":
                raw = extra.read_bytes()
                extra.write_bytes(raw.replace(b'7', b'8') if b'7' in raw else raw.replace(b'8', b'7'))
                os.utime(extra, ns=(stat.st_atime_ns, stat.st_mtime_ns))
                assert extra.stat().st_size == stat.st_size and extra.stat().st_mtime_ns == stat.st_mtime_ns
            elif change == "size":
                extra.write_bytes(extra.read_bytes() + b" ")
                os.utime(extra, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            else:
                os.utime(extra, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000))

    def unstable(source, dest):
        version = snapshot(source, dest)
        calls.append(dest)
        if moment == "snapshot":
            mutate_extra()
        return version

    copyfile = backup_module.shutil.copyfile

    def unstable_copy(source, dest, *args, **kwargs):
        if Path(source) == extra and moment == "copy":
            mutate_extra()
        return copyfile(source, dest, *args, **kwargs)

    monkeypatch.setattr(backup_module, "_snapshot", unstable)
    monkeypatch.setattr(backup_module.shutil, "copyfile", unstable_copy)
    bdir = tmp_path / "unstable"
    if persistent:
        with pytest.raises(BackupError):
            create_backup(db, bdir, now=NOW, extra_files=[extra])
        assert len(calls) == 3
        listing = list_backups(bdir)
        assert listing.valid == () and listing.failed == ()
        assert not list(bdir.iterdir())
    else:
        result = create_backup(db, bdir, now=NOW, extra_files=[extra])
        assert len(calls) == 2
        assert (result.path / "files" / extra.name).read_bytes() == extra.read_bytes()
        assert verify_backup(result.path).ok
        assert len(list_backups(bdir).valid) == 1 and list_backups(bdir).failed == ()


def forge_event_fk(gen, *, orphan, missing_fk):
    with sqlite3.connect(gen / "localdarts.db") as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("PRAGMA foreign_keys=OFF")
        if missing_fk:
            schema = conn.execute("SELECT sql FROM sqlite_master WHERE name='events'").fetchone()[0]
            triggers = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='events'").fetchall()
            conn.execute("ALTER TABLE events RENAME TO saved_events")
            for name in ("events_no_update", "events_no_delete", "events_no_replace"):
                conn.execute("DROP TRIGGER " + name)
            conn.execute(schema.replace("REFERENCES matches(match_id)", ""))
            conn.execute("INSERT INTO events SELECT * FROM saved_events")
            conn.execute("DROP TABLE saved_events")
            for (sql,) in triggers:
                conn.execute(sql)
        if orphan:
            conn.execute("DELETE FROM matches")
        conn.commit()
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")} == {
            "events_no_update", "events_no_delete", "events_no_replace",
            "annotations_no_update", "annotations_no_delete", "annotations_no_replace",  # PK-19a
            "profile_log_no_update", "profile_log_no_delete", "profile_log_no_replace",  # F3.2a
            "tournaments_no_update", "tournaments_no_delete", "tournaments_no_replace",  # F3.10g
            "tournament_log_no_update", "tournament_log_no_delete", "tournament_log_no_replace",
            "tournament_phase_log_no_update", "tournament_phase_log_no_delete", "tournament_phase_log_no_replace",
            "tournament_withdrawals_no_update", "tournament_withdrawals_no_delete", "tournament_withdrawals_no_replace",
        }
        if missing_fk:
            assert conn.execute("PRAGMA foreign_key_list(events)").fetchall() == []
            assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] > 0
    refresh_checksum(gen, "localdarts.db")


@pytest.mark.parametrize("orphan,missing_fk", [(True, False), (False, True), (True, True)])
def test_revision_5_fk_definition_and_orphans_independently_rejected(tmp_path, orphan, missing_fk):
    gen = _fresh(tmp_path)
    forge_event_fk(gen, orphan=orphan, missing_fk=missing_fk)
    verdict = verify_backup(gen)
    assert not verdict.ok, "Verwaiste Events oder fehlende FK-Definition akzeptiert"
    assert not any("Prüfsumme" in p or "integrity_check" in p for p in verdict.problems), verdict.problems
    with pytest.raises(UnverifiedBackupError):
        restore_backup(gen, tmp_path / "restore")
    assert not (tmp_path / "restore").exists()


def test_revision_5_orphan_generation_cannot_displace_last_intact_backup(tmp_path):
    bdir, gens = daily_generations(tmp_path, 2, NOW)
    forge_event_fk(gens[1].path, orphan=True, missing_fk=True)
    result = rotate_backups(bdir, RotationPolicy(daily=1, weekly=0, monthly=0), now=NOW + timedelta(days=1))
    assert gens[0].path in result.kept and gens[0].path not in result.deleted
    assert gens[0].path.exists() and verify_backup(gens[0].path).ok
    assert [i.path for i in list_backups(bdir).valid] == [gens[0].path]
    assert [i.path for i in list_backups(bdir).defective] == [gens[1].path]


def test_revision_7_manifest_uses_installed_localdarts_app_distribution(tmp_path, monkeypatch):
    queried = []

    def version(name):
        queried.append(name)
        if name != "localdarts-app":
            raise backup_module.metadata.PackageNotFoundError(name)
        return "9.8.7"

    monkeypatch.setattr(backup_module.metadata, "version", version)
    result = make_backup(tmp_path)
    assert queried == ["localdarts-app"]
    assert result.manifest["app_version"] == "9.8.7"


@pytest.mark.parametrize("phase", ["journal_synced", "install_localdarts.db", "install_files"])
def test_revision_2_crash_restoring_empty_target_recovers_to_empty(tmp_path, phase):
    b0 = make_backup(tmp_path)
    target = tmp_path / "empty"
    crash_process(b0, target, phase)
    recover, _, interrupted = recovery_api()
    assert (target / JOURNAL).is_file()
    before = tree_bytes(target)
    with pytest.raises(interrupted):
        EventStore(target / "localdarts.db")
    assert tree_bytes(target) == before
    assert recover(target).recovered is True
    assert not (target / "localdarts.db").exists()
    assert not (target / "files").exists()
    assert not (target / JOURNAL).exists()
    assert recover(target).recovered is False


def test_revision_2_invalid_journal_recovery_refuses_without_changes(tmp_path):
    recover, _, interrupted = recovery_api()
    target = tmp_path / "invalid"
    target.mkdir()
    (target / JOURNAL).write_bytes(b"truncated json")
    (target / "keep").write_bytes(b"unrelated")
    before = tree_bytes(target)
    with pytest.raises(BackupError):
        recover(target)
    assert tree_bytes(target) == before
    with pytest.raises(interrupted):
        EventStore(target / "localdarts.db")


def test_revision_3_recovery_collects_errors_and_retries_remaining_paths(tmp_path, monkeypatch):
    b0, target, _ = restore_case(tmp_path)
    before = tree_bytes(target)
    crash_process(b0, target, "journal_before_remove")
    recover, _, interrupted = recovery_api()
    replace = os.replace
    attempted = []

    def fail_independently(source, dest, *args, **kwargs):
        source, dest = Path(source), Path(dest)
        if source.parent.name.startswith(".restore-old-") and dest.parent == target:
            attempted.append(source.name)
            if source.name in {"localdarts.db", "files"}:
                raise PermissionError("recovery blocked " + source.name)
        return replace(source, dest, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", fail_independently)
        with pytest.raises(BackupError) as raised:
            recover(target)
    assert set(attempted) == {"localdarts.db", "localdarts.db-wal", "localdarts.db-shm", "files"}
    assert "recovery blocked localdarts.db" in str(raised.value)
    assert "recovery blocked files" in str(raised.value)
    assert (target / JOURNAL).is_file()
    with pytest.raises(interrupted):
        EventStore(target / "localdarts.db")
    assert recover(target).recovered is True
    for rel, content in before.items():
        assert (target / rel).read_bytes() == content
    assert not (target / JOURNAL).exists()


def test_revision_5_orphan_query_independent_of_foreign_key_pragma(tmp_path):
    """Isoliert die direkte Eventprüfung, damit die FK-Schemaprüfung sie nicht verdeckt."""
    gen = _fresh(tmp_path)
    forge_event_fk(gen, orphan=True, missing_fk=True)
    conn = sqlite3.connect(gen / "localdarts.db")
    try:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        problems = []
        backup_module._check_events(conn, problems)
        assert problems, "Direkte Suche nach verwaisten Events fehlt"
    finally:
        conn.close()


# ==== aus test_backup_review_2.py (Review 2, PK-09) ====================
# PK-09 Runde 3: Regressionen aus pk-09-review-2 und Managerfestlegungen.

def stale_directory(path):
    # Feste Uhr und explizite mtime, ohne Sleeps oder Abhängigkeit von der Systemzeit.
    os.utime(path, (1_000_000_000, 1_000_000_000))


def legacy_failed_attempt(root):
    failed = root / "failed-legacy"
    failed.mkdir(parents=True)
    (failed / ".localdarts-backup-attempt").write_text("localdarts-backup-attempt-v1\n", encoding="utf-8")
    (failed / "failure.txt").write_text("legacy failure", encoding="utf-8")
    return failed


@pytest.mark.parametrize("name", ["failed-private", "tmp-private"])
def test_review_2_purge_preserves_unmarked_directories(tmp_path, name):
    db = small_db(tmp_path)
    root = tmp_path / "backups"
    unrelated = root / name
    unrelated.mkdir(parents=True)
    (unrelated / "keep.txt").write_bytes(b"not a backup attempt")
    stale_directory(unrelated)
    before = tree_bytes(unrelated)

    result = create_backup(db, root, now=NOW)

    assert unrelated.is_dir(), "Ordner allein aufgrund seines Namens geloescht"
    assert tree_bytes(unrelated) == before
    assert verify_backup(result.path).ok


@pytest.mark.parametrize("name", ["failed-live", "tmp-live"])
@pytest.mark.parametrize("owned", [False, True], ids=["unmarked", "own-marker"])
def test_review_2_stage_failure_preserves_live_target_before_journal(
    tmp_path, monkeypatch, name, owned,
):
    generation, live, newer = restore_case(tmp_path)
    root = tmp_path / "root"
    root.mkdir()
    target = root / name
    if owned:
        # Auch ein eigener Marker darf niemals die Loeschung des Ziels erlauben.
        attempt = legacy_failed_attempt(root)
        attempt.rename(target)
        for entry in live.iterdir():
            entry.rename(target / entry.name)
        live.rmdir()
    else:
        live.rename(target)
    (target / "outside-backup-scope.txt").write_bytes(b"must survive without safety copy")
    stale_directory(target)
    before = tree_bytes(target)
    failure = OSError("injected staging failure")
    stages = []

    def fail_stage(*args):
        stages.append(True)
        assert not (target / JOURNAL).exists()
        raise failure

    monkeypatch.setattr(backup_module, "_stage", fail_stage)
    with pytest.raises(BackupError) as raised:
        restore_backup(generation.path, target, overwrite=True, safety_dir=root, now=NOW)

    assert raised.value.__cause__ is failure
    assert stages == [True]
    assert target.is_dir(), "Vorsicherung hat Liveziel vor dem Journal geloescht"
    assert tree_bytes(target) == before
    assert not (target / JOURNAL).exists()
    assert any(item.reason == "pre-restore" for item in list_backups(root).valid)
    store = EventStore(target / "localdarts.db")
    try:
        assert len(store.load_events("m-bkp")) == len(newer)
    finally:
        store.close()


def test_review_2_purge_preserves_marked_ancestor_of_source(tmp_path, monkeypatch):
    db = small_db(tmp_path)
    root = tmp_path / "root"
    ancestor = legacy_failed_attempt(root)
    generation = create_backup(db, ancestor / "generations", now=NOW)
    _, target, _ = restore_case(tmp_path)
    before = tree_bytes(ancestor)
    reached_stage = []

    def fail_stage(*args):
        reached_stage.append(True)
        raise OSError("injected staging failure")

    monkeypatch.setattr(backup_module, "_stage", fail_stage)
    with pytest.raises(BackupError):
        restore_backup(generation.path, target, overwrite=True, safety_dir=root, now=NOW)

    assert reached_stage == [True]
    assert ancestor.is_dir(), "Eigener Marker erlaubt keine Loeschung eines Quellvorfahren"
    assert tree_bytes(ancestor) == before
    assert verify_backup(generation.path).ok


def symlink_or_skip(link, destination):
    try:
        link.symlink_to(destination)
    except OSError as exc:
        if sys.platform == "win32":
            pytest.skip(f"Windows erlaubt keinen DB-Symlink: {exc}")
        raise


@pytest.mark.parametrize("journal_location", ["supplied", "resolved"])
@pytest.mark.parametrize("real_symlink", [False, True], ids=["resolve-monkeypatch", "symlink"])
def test_review_2_store_checks_both_db_parents_before_open(
    tmp_path, monkeypatch, journal_location, real_symlink,
):
    external = small_db(tmp_path)
    target = tmp_path / "target"
    target.mkdir()
    supplied = target / "localdarts.db"
    if real_symlink:
        symlink_or_skip(supplied, external)
    else:
        resolve = Path.resolve

        def redirect(path, *args, **kwargs):
            if path == supplied:
                return external
            return resolve(path, *args, **kwargs)

        monkeypatch.setattr(Path, "resolve", redirect)
    parent = target if journal_location == "supplied" else external.parent
    (parent / JOURNAL).write_bytes(b"interrupted journal")
    before = tree_bytes(tmp_path)
    opened = []
    connect = backup_module.sqlite3.connect

    def track_connect(*args, **kwargs):
        opened.append(True)
        return connect(*args, **kwargs)

    monkeypatch.setattr(backup_module.sqlite3, "connect", track_connect)
    with pytest.raises(RestoreInterruptedError):
        store = EventStore(supplied)
        store.close()
    assert opened == [], "Journal muss vor sqlite3.connect geprueft werden"
    assert tree_bytes(tmp_path) == before


def test_review_2_restore_refuses_db_symlink_before_work(tmp_path, monkeypatch):
    generation, target, _ = restore_case(tmp_path)
    external = tmp_path / "external.db"
    (target / "localdarts.db").rename(external)
    symlink_or_skip(target / "localdarts.db", external)
    before = tree_bytes(tmp_path)

    def unexpected_work(*args, **kwargs):
        pytest.fail("Restore beginnt trotz symbolisch verlinkter Ziel-DB")

    monkeypatch.setattr(backup_module, "_safety_backup", unexpected_work)
    monkeypatch.setattr(backup_module, "_stage", unexpected_work)
    monkeypatch.setattr(backup_module, "_swap", unexpected_work)
    with pytest.raises(RestoreRefused):
        restore_backup(generation.path, target, overwrite=True, safety_dir=tmp_path / "safe", now=NOW)
    assert (target / "localdarts.db").is_symlink()
    assert tree_bytes(tmp_path) == before


def test_review_2_recovery_crash_after_returning_old_db_symlink_blocks_store(tmp_path):
    # Historischen Abbruchzustand vor Journalentfernung nachbilden. Neue Restores
    # muessen Symlinks ablehnen; Recovery muss bestehende Altjournale noch sperren.
    generation, target, _ = restore_case(tmp_path)
    external = tmp_path / "external.db"
    (target / "localdarts.db").rename(external)
    token = "a" * 32
    old = target / f".restore-old-{token}"
    old.mkdir()
    symlink_or_skip(old / "localdarts.db", external)
    (target / "files").rename(old / "files")
    (target / "localdarts.db").write_bytes((generation.path / "localdarts.db").read_bytes())
    (target / "files").mkdir()
    (target / "files" / "config.json").write_bytes(b'{"restored": true}')
    (target / JOURNAL).write_text(json.dumps({
        "version": 1, "intent": "restore", "token": token,
        "generation": str(generation.path), "originals": ["localdarts.db", "files"],
    }), encoding="utf-8")

    crash_process(generation, target, "recover_localdarts.db", mode="recover")

    assert (target / JOURNAL).is_file()
    assert (target / "localdarts.db").is_symlink()
    assert (target / "localdarts.db").resolve() == external
    assert (target / "files" / "config.json").read_bytes() == b'{"restored": true}'
    assert (old / "files" / "config.json").read_bytes() == b'{"live": true}'
    before = tree_bytes(tmp_path)
    with pytest.raises(RestoreInterruptedError):
        store = EventStore(target / "localdarts.db")
        store.close()
    assert tree_bytes(tmp_path) == before
