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
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest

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
    assert manifest["schema_version"] == 1
    assert datetime.fromisoformat(manifest["created_at"]) == NOW
    assert isinstance(manifest["app_version"], str) and manifest["app_version"]
    assert set(manifest["files"]) == {"localdarts.db", "files/config.json", "files/calibration.json"}
    for rel, meta in manifest["files"].items():
        assert meta["sha256"] == sha256(gen / rel)
        assert meta["size"] == (gen / rel).stat().st_size
    assert result.manifest == manifest
    verdict = verify_backup(gen)
    assert verdict.ok, verdict.problems
    assert verdict.schema_version == 1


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
        assert reopened.schema_version() == 1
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
    """Lesbare Events: fehlende seq (Trigger entfernt, Prüfsumme nachgezogen) wird erkannt."""
    gen = _fresh(tmp_path)
    conn = sqlite3.connect(gen / "localdarts.db")
    try:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("DROP TRIGGER events_no_delete")
        conn.execute("DELETE FROM events WHERE seq = 2")
        conn.commit()
    finally:
        conn.close()
    refresh_checksum(gen, "localdarts.db")
    result = verify_backup(gen)
    assert not result.ok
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


def test_sys_04_concurrent_writes_give_consistent_prefix_snapshots(tmp_path):
    """Während der Schreiber Darts, Korrekturen und Entnahmen schreibt, entstehen mehrere Backups.

    Jede Generation muss ein Präfix der finalen Eventfolge sein, genau an einer Kommandogrenze enden
    (kein halbes Visit/Leg/Korrektur) und per Replay einen konsistenten Zustand ergeben.
    """
    store, session, drv = open_visit_store(tmp_path)
    boundaries: list[int] = [len(session.events)]
    errors: list[BaseException] = []
    started = threading.Event()
    drv.after_send = lambda command, outcome: boundaries.append(len(session.events))

    def writer():
        try:
            started.set()
            for round_no in range(25):
                drv.play_auto("S1")
                target = drv.view.darts[-1].dart_id
                drv.correct(target, "S2" if round_no % 2 else "S3")
                drv.takeout()
                drv.rearm()
                drv.play_auto("S1")
                drv.play_auto("S1")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    thread = threading.Thread(target=writer)
    thread.start()
    started.wait(10)
    gens = []
    try:
        for i in range(6):
            gens.append(create_backup(live_db(tmp_path), tmp_path / "b", now=NOW + timedelta(minutes=i)))
    finally:
        thread.join(120)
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
        reopened = EventStore(out.db_path)
        try:
            state = reopened.load_match(MATCH_ID).state()
            assert state == Match.replay(reopened.load_events(MATCH_ID)).state()
        finally:
            reopened.close()


# --- SYS-05: abgebrochene Sicherung ---------------------------------------------------------------
def test_sys_05_aborted_b1_keeps_b0_restorable_and_retry_works(tmp_path):
    """B0 gültig, B1 bricht beim Kopieren der Nebendateien ab: B0 bleibt, B1 als Fehlversuch, Wiederholung klappt."""
    db = small_db(tmp_path)
    bdir = tmp_path / "b"
    b0 = create_backup(db, bdir, now=NOW, extra_files=extras(tmp_path), reason="pre-update")
    with pytest.raises(BackupError):
        create_backup(db, bdir, now=NOW + timedelta(hours=1), extra_files=[extras(tmp_path)[0], tmp_path / "weg.json"])
    listing = list_backups(bdir)
    assert [i.path for i in listing.valid] == [b0.path]
    assert len(listing.failed) == 1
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
