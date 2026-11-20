"""PK-19a Runde 3 (Review 2, Befunde 2 und 4; E-45-Nachbesserung).

Die Gegenproben des Reviewers (additional_r2.py, repeat_r2.py) sind hier dauerhaft, dazu Tests der Invarianten:

* I-Z (Zählung): Jede Zahl und jede Gruppierung im Export ist belegt oder ausdrücklich „unbekannt“; ein Nein/false
  entsteht nie aus fehlender Information. Bezugsgröße der Quote je 100 Darts sind die tatsächlichen Darts
  (gebuchte + bestätigte, nicht gebuchte weitere Darts).
* I-S (Schema): Geöffnet, gesichert und geprüft werden nur die Schemaversionen „1“ und „2“, und zwar vor jeder
  Änderung (auch vor dem WAL-Wechsel und einem Checkpoint). Abgelehnte Dateien bleiben byte-identisch.
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from helpers import config
from localdarts.game import BoardState, ObserveBoard, RemoveDart
from localdarts.server.confirmation import SCHEMA, UNKNOWN
from localdarts.storage import EventStore, GameSession, StorageError, create_backup, verify_backup
from localdarts.storage.backup import restore_backup
from localdarts.storage.store import _SCHEMA_V1
from test_backup import refresh_checksum, rewrite_manifest
from test_confirmation_logic import ann, doc, driver, last_seq

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


def lock(d, evidence="kamera_zuordnung_unklar"):
    out = d.send(ObserveBoard(d.new_id("lk"), 50.0 + last_seq(d), BoardState.UNBEKANNT, evidence=evidence,
                              visit_id=d.view.current_visit_id))
    assert out.status == "ACCEPTED"


def answer(d, document, further, index=0):
    return ann(d, "ambiguity_answer", document["ambiguities"][index]["key"], {"further_dart": further, "note": None})


# === Befund 2: Bezugsgröße und Gruppierung (additional_r2.py) ===================================================
def test_reviewer_probe_ambiguity_on_the_unbooked_second_dart_counts_two_actual_darts():
    """additional_r2.py: ein Dart gebucht, Mehrdeutigkeit beim zweiten, „Ja, weiterer Dart steckte“.
    Vorher: counts.darts=1 und 100 Fälle je 100 Darts, dense_group=false. Tatsächlich 2 Darts, 50 je 100."""
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    lock(d)
    a = answer(d, doc(d, []), "ja")
    after = doc(d, [a])
    counts = after["counts"]
    assert counts["darts"] == 1  # gebuchte Darts bleiben ausgewiesen
    assert counts["darts_actual"]["value"] == 2
    assert counts["darts_actual"]["min"] == counts["darts_actual"]["max"] == 2
    assert counts["darts_actual"]["unbooked_confirmed"] == 1
    assert counts["ambiguities_per_100_darts"] == 50.0
    assert counts["ambiguities_per_100_booked_darts"] == 100.0
    item = after["ambiguities"][0]
    assert item["further_dart_booked"] is False  # belegt: im Durchgang wurde danach kein Dart mehr gebucht
    assert item["dense_group"] == UNKNOWN, "Lage des weiteren Darts unbekannt: nie „nein“"
    assert item["dense_group_reason"] == "weiterer_dart_ohne_lage"
    assert counts["dense_group"] == {"ja": 0, "nein": 0, UNKNOWN: 1}


def test_reviewer_probe_dense_group_without_ambiguity_is_part_of_the_denominator():
    """additional_r2.py: dichte Gruppe ohne Mehrdeutigkeit muss in der Bezugsgröße „je dichter Gruppe“ stehen."""
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20", position=(5.0, 103.0))
    counts = doc(d, [])["counts"]
    assert counts["dense_groups"] == {"value": 1, "min": 1, "max": 1, "visits_unknown": 0}
    assert counts["ambiguities_in_dense_groups"] == {"min": 0, "max": 0}
    assert counts["ambiguities_per_dense_group"] == 0.0


def test_further_dart_booked_later_in_the_visit_leaves_the_actual_count_explicitly_open():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    lock(d)
    a = answer(d, doc(d, []), "ja")
    d.record("S5", position=(60.0, -60.0))  # danach gebucht: vielleicht der weitere Dart, vielleicht ein neuer
    document = doc(d, [a])
    counts = document["counts"]
    assert document["ambiguities"][0]["further_dart_booked"] == UNKNOWN
    assert counts["darts_actual"]["value"] == UNKNOWN
    assert (counts["darts_actual"]["min"], counts["darts_actual"]["max"]) == (2, 3)
    assert counts["ambiguities_per_100_darts"] == UNKNOWN
    assert counts["ambiguities_per_100_darts_range"] == [33.33, 50.0]


def test_unanswered_ambiguity_never_counts_as_no_further_dart():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("S5", position=(60.0, -60.0))
    lock(d)
    document = doc(d, [])
    counts = document["counts"]
    item = document["ambiguities"][0]
    assert item["further_dart"] == "offen" and item["further_dart_booked"] == UNKNOWN
    assert item["dense_group"] == UNKNOWN and item["dense_group_reason"] == "weiterer_dart_offen"
    assert counts["darts_actual"]["value"] == UNKNOWN and counts["ambiguities_per_100_darts"] == UNKNOWN
    assert counts["ambiguities_per_100_booked_darts"] == 50.0


def test_answer_no_gives_a_determined_count_and_a_proven_no_dense_group():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("S5", position=(60.0, -60.0))
    lock(d)
    document = doc(d, [answer(d, doc(d, []), "nein")])
    counts = document["counts"]
    item = document["ambiguities"][0]
    assert item["further_dart_booked"] is None  # kein weiterer Dart: nichts zu buchen
    assert item["dense_group"] is False and item["dense_group_reason"] is None
    assert counts["darts_actual"]["value"] == 2 and counts["ambiguities_per_100_darts"] == 50.0
    assert counts["ambiguities_per_100_darts_range"] == [50.0, 50.0]


def test_answer_unklar_is_unknown_like_an_open_answer():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    lock(d)
    document = doc(d, [answer(d, doc(d, []), "unklar")])
    assert document["ambiguities"][0]["dense_group"] == UNKNOWN
    assert document["counts"]["darts_actual"]["value"] == UNKNOWN


def test_known_dense_pair_stays_proven_even_with_an_unknown_further_dart():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20", position=(4.0, 103.0))
    lock(d)
    document = doc(d, [answer(d, doc(d, []), "ja")])
    item = document["ambiguities"][0]
    assert item["dense_group"] is True and item["dense_group_reason"] is None
    assert document["counts"]["ambiguities_in_dense_groups"] == {"min": 1, "max": 1}
    assert document["counts"]["darts_actual"]["value"] == 3


def test_repeated_reports_of_one_unbooked_dart_are_not_counted_twice_as_proven():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    lock(d)
    lock(d)
    first = doc(d, [])
    answers = [answer(d, first, "ja", 0), answer(d, first, "ja", 1)]
    counts = doc(d, answers)["counts"]
    assert counts["darts_actual"]["min"] == 2  # belegt ist nur ein weiterer Dart
    assert counts["darts_actual"]["max"] == 3  # es können zwei verschiedene gewesen sein
    assert counts["darts_actual"]["value"] == UNKNOWN


def test_visit_cannot_hold_more_than_three_darts():
    d = driver()
    for segment in ("S1", "S2", "S3"):
        d.record(segment, position=(0.0, 103.0))
    lock(d)  # Durchgang voll: ein weiterer, ungebuchter Dart in diesem Durchgang ist ausgeschlossen
    counts = doc(d, [])["counts"]
    assert counts["darts_actual"]["value"] == 3


def test_unknown_visit_never_claims_zero_darts_before():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    report = ann(d, "ambiguity_report", "man:x", {"visit_id": "v9999", "note": None})
    document = doc(d, [report])
    item = document["ambiguities"][0]
    assert item["darts_booked_before"] is None and item["dart_no"] is None
    assert item["dense_group"] == UNKNOWN and item["dense_group_reason"] == "durchgang_unbekannt"
    assert document["counts"]["darts_actual"]["value"] == UNKNOWN


def test_dense_groups_with_a_missing_position_are_a_range():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20")  # ohne Lage
    groups = doc(d, [])["counts"]["dense_groups"]
    assert groups == {"value": UNKNOWN, "min": 0, "max": 1, "visits_unknown": 1}


def test_removed_dart_is_neither_an_actual_dart_nor_part_of_a_dense_group():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20", position=(3.0, 103.0))
    d.send(RemoveDart(d.new_id("rm"), 120.0, "v0001-d2", d.view.revision))
    counts = doc(d, [])["counts"]
    assert counts["darts_actual"]["value"] == 1 and counts["dense_groups"]["value"] == 0


def test_backfilled_session_meta_is_marked_as_such():
    d = driver()
    d.record("T20")
    m = ann(d, "session_meta", "", {"confirmation_mode": True, "throw_mode": "wurf", "dart_model": "schwarz"})
    d.record("S5")
    rows = doc(d, [m])["darts"]
    assert [r["meta_source"] for r in rows] == ["rueckwirkend", "angegeben"]
    assert rows[0]["throw_mode"] == "wurf"  # Verhalten unverändert, aber ausgewiesen


def test_schema_version_three_documents_the_new_fields():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    document = doc(d, [])
    assert document["schema"] == SCHEMA == "localdarts.pk19a-confirmation/3"
    assert "darts_actual" in document["counts"]["definitions"]
    json.dumps(document, allow_nan=False)


# --- Invariante I-Z über zufällige Verläufe ----------------------------------------------------------------
def _random_case(seed: int):
    rng = random.Random(seed)
    d = driver()
    annotations = []
    for _ in range(rng.randint(1, 14)):
        step = rng.random()
        if step < 0.45 and len(d.visit_darts()) < 3:
            position = None if rng.random() < 0.15 else (rng.uniform(-30, 30), rng.uniform(80, 120))
            d.record("T20", **({"position": position} if position else {}))
        elif step < 0.7:
            lock(d)
            key = doc(d, annotations)["ambiguities"][-1]["key"]
            choice = rng.choice(["ja", "nein", "unklar", None])
            if choice:
                annotations.append(ann(d, "ambiguity_answer", key, {"further_dart": choice, "note": None}))
        elif step < 0.8 and d.visit_darts():
            target = rng.choice([x for x in d.view.darts if not x.removed] or [None])
            if target is not None and target.visit_id == d.view.current_visit_id:
                d.send(RemoveDart(d.new_id("rm"), 200.0, target.dart_id, d.view.revision))
        elif d.visit_darts():
            d.next_player()
    return d, annotations


@pytest.mark.parametrize("seed", range(60))
def test_every_count_is_proven_or_explicitly_unknown(seed):
    d, annotations = _random_case(seed)
    document = doc(d, annotations)
    counts = document["counts"]
    actual = counts["darts_actual"]
    assert counts["darts"] <= actual["min"] <= actual["max"]
    assert actual["value"] == (actual["min"] if actual["min"] == actual["max"] else UNKNOWN)
    if counts["ambiguities_per_100_darts"] not in (None, UNKNOWN):
        assert actual["value"] != UNKNOWN
    for item in document["ambiguities"]:
        if item["dense_group"] is False:  # „nein“ nur mit Beleg: Antwort nein, Durchgang und alle Lagen bekannt
            assert item["further_dart"] == "nein" and item["visit_id"] is not None
            assert all(s["position_mm"] is not None for s in item["stuck_darts"])
        if item["further_dart_booked"] is False:
            assert item["further_dart"] == "ja"
        assert (item["dense_group"] == UNKNOWN) == (item["dense_group_reason"] is not None)
    groups = counts["dense_groups"]
    assert groups["min"] <= groups["max"]
    assert groups["value"] == (groups["min"] if groups["min"] == groups["max"] else UNKNOWN)
    json.dumps(document, allow_nan=False)


# === Befund 4: nur Schemaversion 1 und 2 (repeat_r2.py, additional_r2.py) =======================================
def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def v1_with_version(path: Path, value) -> Path:
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        for statement in _SCHEMA_V1:
            conn.execute(statement)
        conn.execute("INSERT INTO schema_meta VALUES ('schema_version', ?)", (value,))
    finally:
        conn.close()
    return path


UNSUPPORTED = ["0", "-1", "3", "01", " 1", "1 ", "+1", "1.0", "", "eins", "2.0", "002"]


@pytest.mark.parametrize("value", UNSUPPORTED)
def test_unsupported_schema_version_is_rejected_before_any_change(tmp_path, value):
    """repeat_r2.py/additional_r2.py: „0“ und „-1“ wurden angenommen und durch den WAL-Wechsel verändert."""
    path = v1_with_version(tmp_path / "db.db", value)
    before = sha(path)
    with pytest.raises(StorageError):
        EventStore(path)
    assert sha(path) == before
    assert not Path(f"{path}-wal").exists() and not Path(f"{path}-shm").exists()


@pytest.mark.parametrize("value", ["0", "-1", "01", "3"])
def test_unsupported_version_cannot_be_backed_up_and_the_source_stays(tmp_path, value):
    path = v1_with_version(tmp_path / "db.db", value)
    before = sha(path)
    with pytest.raises(StorageError):
        create_backup(path, tmp_path / "bk", now=NOW)
    assert sha(path) == before
    assert not any(p.name.startswith("backup-") for p in (tmp_path / "bk").iterdir())


@pytest.mark.parametrize("value", ["0", "-1", "01"])
def test_forged_backup_with_unsupported_version_fails_verification_and_restore(tmp_path, value):
    source = v1_with_version(tmp_path / "db.db", "1")
    gen = create_backup(source, tmp_path / "bk", now=NOW).path
    assert verify_backup(gen).ok
    conn = sqlite3.connect(gen / "localdarts.db")
    try:
        conn.execute("UPDATE schema_meta SET value=? WHERE key='schema_version'", (value,))
        conn.commit()
    finally:
        conn.close()
    refresh_checksum(gen, "localdarts.db")
    rewrite_manifest(gen, lambda data: data.update(schema_version=int(value)))
    assert not verify_backup(gen).ok
    with pytest.raises(StorageError):
        restore_backup(gen, tmp_path / "ziel")
    assert not (tmp_path / "ziel" / "localdarts.db").exists()


def test_supported_versions_still_open(tmp_path):
    v1 = v1_with_version(tmp_path / "v1.db", "1")
    store = EventStore(v1)
    assert store.schema_version() == 2  # migriert
    GameSession.start(store, config(("A", "B"), match_id="m"), 1.0)
    store.close()
    again = EventStore(v1)
    assert again.schema_version() == 2 and again.load_annotations("m") == ()
    again.close()


def _wal_file_with_pending_frames(directory: Path, value: str) -> Path:
    """Wie nach einem Absturz: Die letzte Änderung (Schemaversion) steht nur im -wal."""
    directory.mkdir()
    origin = directory / "origin.db"
    conn = sqlite3.connect(origin, isolation_level=None)
    for statement in _SCHEMA_V1:
        conn.execute(statement)
    conn.execute("INSERT INTO schema_meta VALUES ('schema_version', '1')")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute("UPDATE schema_meta SET value=? WHERE key='schema_version'", (value,))
    target = directory / "crash.db"
    shutil.copyfile(origin, target)
    shutil.copyfile(f"{origin}-wal", f"{target}-wal")
    conn.close()
    return target


@pytest.mark.parametrize("value", ["0", "x", "3"])
def test_rejected_wal_file_is_not_checkpointed(tmp_path, value):
    """Vorher: Die Ablehnung schloss eine Schreibverbindung; SQLite übertrug dabei das -wal in die Datei."""
    path = _wal_file_with_pending_frames(tmp_path / "w", value)
    wal = Path(f"{path}-wal")
    before = (sha(path), sha(wal))
    with pytest.raises(StorageError):
        EventStore(path)
    assert (sha(path), sha(wal)) == before
    assert not Path(f"{path}-shm").exists()


def test_accepted_wal_file_with_pending_frames_still_opens(tmp_path):
    path = _wal_file_with_pending_frames(tmp_path / "w", "1")
    store = EventStore(path)
    assert store.schema_version() == 2
    store.close()
