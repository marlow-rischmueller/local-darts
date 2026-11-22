"""PK-19a: reine Ableitung der Bestätigungswahrheit aus Events und Annotationen."""
from __future__ import annotations

import json

import pytest

from helpers import GameDriver, config
from localdarts.game import BoardState, ObserveBoard
from localdarts.storage import Annotation
from localdarts.server.confirmation import (
    REPLAY_CONFIRMED, REPLAY_FIELD, REPLAY_NC, REPLAY_POSITION, SCHEMA, build_confirmation, valid_capture_ref,
)
import hashlib
import random
import shutil
import sqlite3
from datetime import datetime, timezone
from localdarts.game import RemoveDart
from localdarts.server.confirmation import UNKNOWN
from localdarts.storage import EventStore, GameSession, StorageError, create_backup, verify_backup
from localdarts.storage.backup import restore_backup
from localdarts.storage.store import _SCHEMA_V1
from pathlib import Path
from test_backup import refresh_checksum, rewrite_manifest
import math

MID = "logic-match"


def driver():
    return GameDriver(config(("Anna", "Ben"), match_id=MID))


def last_seq(d):
    return d.match.events[-1].seq


def ann(d, kind, key, data, *, n=[0], at=500.0):
    n[0] += 1
    return Annotation(MID, n[0], f"a{n[0]}", kind, key, at, last_seq(d), data)


def doc(d, annotations):
    return build_confirmation(d.match.events, tuple(annotations), generated_at=9.0)


def dart_row(document, dart_id):
    return next(x for x in document["darts"] if x["dart_id"] == dart_id)


def meta(d, **data):
    return ann(d, "session_meta", "", {"confirmation_mode": True, "throw_mode": "wurf", "dart_model": "schwarz", **data})


def test_empty_game_document_shape():
    d = driver()
    document = doc(d, [])
    assert document["schema"] == SCHEMA == "localdarts.pk19a-confirmation/4"
    assert document["match_id"] == MID
    assert document["meta"] == {"confirmation_mode": False, "throw_mode": None, "dart_model": None}
    assert document["darts"] == [] and document["ambiguities"] == []
    assert document["counts"]["darts"] == 0 and document["counts"]["ambiguities_per_100_darts"] is None
    json.dumps(document, allow_nan=False)  # reines JSON


def test_unannotated_dart_is_open_and_has_no_truth():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    row = dart_row(doc(d, []), "v0001-d1")
    assert row["verdict"] == "offen" and row["confirmed_field"] is None and row["replay_truth_class"] is None
    assert row["detected_field"] == "T20" and row["detected_position_mm"] == [0.0, 103.0]


def test_explicit_richtig_confirms_the_field_as_bestaetigt():
    d = driver()
    d.record("T20")
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "richtig", "field": "T20", "source": "MANUELL"})
    row = dart_row(doc(d, [meta(d), a]), "v0001-d1")
    assert row["verdict"] == "richtig" and row["confirmed_field"] == "T20"
    assert row["replay_truth_class"] == REPLAY_CONFIRMED


def test_unklar_is_not_truth_and_not_comparable():
    d = driver()
    d.record("T20")
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "unklar", "field": "T20", "source": "MANUELL"})
    row = dart_row(doc(d, [a]), "v0001-d1")
    assert row["verdict"] == "unklar" and row["confirmed_field"] is None
    assert row["replay_truth_class"] == REPLAY_NC and row["replay_truth_reason"] == "nutzer_unklar"


def test_correction_makes_dart_korrigiert_with_corrected_field():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.correct("v0001-d1", "S5", position=(5.0, 5.0))
    row = dart_row(doc(d, []), "v0001-d1")
    assert row["verdict"] == "korrigiert" and row["confirmed_field"] == "S5"
    assert row["detected_field"] == "T20" and row["final_field"] == "S5"
    assert row["corrected_position_mm"] == [5.0, 5.0]
    assert row["replay_truth_class"] == REPLAY_FIELD


def test_position_only_correction_uses_position_class():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.correct("v0001-d1", "T20", position=(1.0, 102.0))
    row = dart_row(doc(d, []), "v0001-d1")
    assert row["verdict"] == "korrigiert" and row["replay_truth_class"] == REPLAY_POSITION


def test_richtig_is_void_after_a_later_correction():
    d = driver()
    d.record("T20")
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "richtig", "field": "T20", "source": "MANUELL"})
    d.correct("v0001-d1", "S1")
    row = dart_row(doc(d, [a]), "v0001-d1")
    assert row["verdict"] == "korrigiert" and row["confirmed_field"] == "S1"


def test_richtig_after_correction_confirms_corrected_field_and_keeps_correction_class():
    d = driver()
    d.record("T20")
    d.correct("v0001-d1", "S1", position=(3.0, 3.0))
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "richtig", "field": "S1", "source": "MANUELL"})
    row = dart_row(doc(d, [a]), "v0001-d1")
    assert row["verdict"] == "richtig" and row["confirmed_field"] == "S1"
    assert row["replay_truth_class"] == REPLAY_FIELD


def test_richtig_after_reset_of_correction_is_open_again():
    d = driver()
    d.record("T20")
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "richtig", "field": "T20", "source": "MANUELL"})
    d.correct("v0001-d1", "S1")
    from localdarts.game import ResetDartCorrection

    d.send(ResetDartCorrection(d.new_id("rst"), 99.0, "v0001-d1", d.view.revision))
    row = dart_row(doc(d, [a]), "v0001-d1")
    assert row["verdict"] == "offen" and row["confirmed_field"] is None


def test_unklar_after_correction_stands():
    d = driver()
    d.record("T20")
    d.correct("v0001-d1", "S1")
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "unklar", "field": "S1", "source": "MANUELL"})
    assert dart_row(doc(d, [a]), "v0001-d1")["verdict"] == "unklar"


def test_removed_dart_is_listed_but_not_counted():
    from localdarts.game import RemoveDart

    d = driver()
    d.record("T20")
    d.record("S1")
    d.send(RemoveDart(d.new_id("rm"), 99.0, "v0001-d2", d.view.revision))
    document = doc(d, [])
    assert dart_row(document, "v0001-d2")["verdict"] == "entfernt"
    assert document["counts"]["darts"] == 1 and document["counts"]["entfernt"] == 1


def test_tip_position_is_separate_from_field_confirmation():
    d = driver()
    d.record("T20")
    tip = ann(d, "tip_position", "v0001-d1", {"position_mm": [1.5, 99.0]})
    row = dart_row(doc(d, [tip]), "v0001-d1")
    assert row["tip_position_mm"] == [1.5, 99.0]
    assert row["verdict"] == "offen" and row["confirmed_field"] is None and row["replay_truth_class"] is None


def test_latest_annotation_wins_and_null_tip_clears():
    d = driver()
    d.record("T20")
    items = [ann(d, "dart_verdict", "v0001-d1", {"verdict": "unklar", "field": "T20", "source": "MANUELL"}),
             ann(d, "dart_verdict", "v0001-d1", {"verdict": "richtig", "field": "T20", "source": "MANUELL"}),
             ann(d, "tip_position", "v0001-d1", {"position_mm": [1.0, 1.0]}),
             ann(d, "tip_position", "v0001-d1", {"position_mm": None})]
    row = dart_row(doc(d, items), "v0001-d1")
    assert row["verdict"] == "richtig" and row["tip_position_mm"] is None


def test_meta_applies_from_the_next_dart_and_first_meta_applies_backwards():
    d = driver()
    d.record("T20")  # vor jeder Angabe
    first = ann(d, "session_meta", "", {"confirmation_mode": True, "throw_mode": "wurf", "dart_model": "schwarz"})
    d.record("S1")
    second = ann(d, "session_meta", "", {"confirmation_mode": True, "throw_mode": "handplatziert", "dart_model": "silber"})
    d.record("S2")
    document = doc(d, [first, second])
    models = [(x["dart_id"], x["throw_mode"], x["dart_model"]) for x in document["darts"]]
    assert models == [("v0001-d1", "wurf", "schwarz"), ("v0001-d2", "wurf", "schwarz"),
                      ("v0001-d3", "handplatziert", "silber")]
    assert document["meta"]["dart_model"] == "silber"


def test_capture_link_attaches_ids_for_joining_with_images():
    d = driver()
    d.record("T20", command_id="live:boot:1:5")
    link = ann(d, "capture_link", "live:boot:1:5",
               {"capture_ref": {"run_id": "2026-11-13T010023-211545Z-abc", "capture_id": "binding-11-seq-5",
                                "seq": 5, "binding": 11}})
    row = dart_row(doc(d, [link]), "v0001-d1")
    assert row["command_id"] == "live:boot:1:5"
    assert row["capture"] == {"run_id": "2026-11-13T010023-211545Z-abc", "capture_id": "binding-11-seq-5",
                              "row_id": "2026-11-13T010023-211545Z-abc/binding-11-seq-5", "seq": 5, "binding": 11}


@pytest.mark.parametrize("ref", [None, "x", {}, {"run_id": "a"}, {"run_id": "../x", "capture_id": "c"},
                                 {"run_id": "a b", "capture_id": "c"}, {"run_id": 1, "capture_id": "c"}])
def test_invalid_capture_refs_rejected(ref):
    assert valid_capture_ref(ref) is None


def test_capture_ref_drops_absolute_paths_and_unknown_fields():
    ref = valid_capture_ref({"run_id": "r", "capture_id": "c", "path": "C:\\x", "seq": 1, "binding": True})
    assert ref == {"run_id": "r", "capture_id": "c", "row_id": "r/c", "seq": 1}


# --- E-48: Mehrdeutigkeit ---------------------------------------------------------------
def lock(d, evidence="kamera_zuordnung_unklar", command_id=None):
    d.send(ObserveBoard(command_id or d.new_id("lk"), 50.0 + last_seq(d), BoardState.UNBEKANNT,
                        visit_id=d.view.current_visit_id, evidence=evidence))


def test_worker_lock_event_is_listed_with_visit_dart_number_and_time():
    d = driver()
    d.record("T20")
    d.record("S5")
    lock(d, command_id="live:boot:1:9")
    document = doc(d, [])
    [item] = document["ambiguities"]
    assert item["source"] == "worker" and item["evidence"] == "kamera_zuordnung_unklar"
    assert item["match_id"] == MID and item["visit_id"] == "v0001" and item["visit_no"] == 1
    assert item["player"] == "Anna" and item["darts_booked_before"] == 2 and item["dart_no"] == 3
    assert item["further_dart"] == "offen" and item["at_iso"].endswith("Z")
    assert document["counts"]["ambiguities"] == 1 and document["counts"]["further_dart"]["offen"] == 1
    # Runde 3 (I-Z): unbeantwortet kann ein dritter, ungebuchter Dart stecken: 1 Fall bei 2 oder 3 tatsächlichen Darts.
    assert document["counts"]["ambiguities_per_100_booked_darts"] == 50.0  # 1 Fall bei 2 gebuchten Darts
    assert document["counts"]["ambiguities_per_100_darts"] == "unbekannt"
    assert document["counts"]["ambiguities_per_100_darts_range"] == [33.33, 50.0]


def test_other_board_evidence_is_not_an_ambiguity():
    d = driver()
    d.record("T20")
    lock(d, evidence="referenz_veraltet")
    lock(d, evidence="Mehrdeutig: Spitze")  # Mehrdeutigkeit zählt (ohne Beachtung der Schreibweise)
    assert [a["evidence"] for a in doc(d, [])["ambiguities"]] == ["Mehrdeutig: Spitze"]


def test_user_answer_and_capture_link_attach_to_ambiguity():
    d = driver()
    d.record("T20")
    lock(d, command_id="live:boot:1:7")
    key = doc(d, [])["ambiguities"][0]["key"]
    answer = ann(d, "ambiguity_answer", key, {"further_dart": "ja", "note": "T20 und S20 steckten"})
    link = ann(d, "capture_link", "live:boot:1:7", {"capture_ref": {"run_id": "r1", "capture_id": "binding-2-seq-7"}})
    [item] = doc(d, [answer, link])["ambiguities"]
    assert item["further_dart"] == "ja" and item["note"] == "T20 und S20 steckten"
    assert item["capture"]["row_id"] == "r1/binding-2-seq-7"


def test_manual_ambiguity_report_is_counted_and_per_100_computed():
    d = driver()
    for seg in ("S1", "S2", "S3"):
        d.record(seg)
    d.next_player()
    report = ann(d, "ambiguity_report", "man:abc", {"visit_id": "v0001", "note": "Dart verdeckt"})
    answer = ann(d, "ambiguity_answer", "man:abc", {"further_dart": "nein", "note": None})
    document = doc(d, [report, answer])
    [item] = document["ambiguities"]
    assert item["source"] == "manuell" and item["further_dart"] == "nein" and item["note"] == "Dart verdeckt"
    assert item["visit_no"] == 1 and item["darts_booked_before"] == 3
    assert document["counts"]["further_dart"] == {"ja": 0, "nein": 1, "unklar": 0, "offen": 0}
    assert document["counts"]["ambiguities_per_100_darts"] == pytest.approx(33.33)


def test_document_does_not_change_the_game_state():
    d = driver()
    d.record("T20")
    before = d.view
    doc(d, [meta(d)])
    assert d.view == before and d.match.events == d.match.events


# ==== aus test_confirmation_review3.py (Review-Runde 3, PK-19a) ====================
# PK-19a Runde 3 (Review 2, Befunde 2 und 4; E-45-Nachbesserung).
#
# Die Gegenproben des Reviewers (additional_r2.py, repeat_r2.py) sind hier dauerhaft, dazu Tests der Invarianten:
#
# * I-Z (Zählung): Jede Zahl und jede Gruppierung im Export ist belegt oder ausdrücklich „unbekannt“; ein Nein/false
#   entsteht nie aus fehlender Information. Bezugsgröße der Quote je 100 Darts sind die tatsächlichen Darts
#   (gebuchte + bestätigte, nicht gebuchte weitere Darts).
# * I-S (Schema): Geöffnet, gesichert und geprüft werden nur die Schemaversionen „1“ und „2“, und zwar vor jeder
#   Änderung (auch vor dem WAL-Wechsel und einem Checkpoint). Abgelehnte Dateien bleiben byte-identisch.

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


def r3_lock(d, evidence="kamera_zuordnung_unklar"):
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
    r3_lock(d)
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
    r3_lock(d)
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
    r3_lock(d)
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
    r3_lock(d)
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
    r3_lock(d)
    document = doc(d, [answer(d, doc(d, []), "unklar")])
    assert document["ambiguities"][0]["dense_group"] == UNKNOWN
    assert document["counts"]["darts_actual"]["value"] == UNKNOWN


def test_known_dense_pair_stays_proven_even_with_an_unknown_further_dart():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20", position=(4.0, 103.0))
    r3_lock(d)
    document = doc(d, [answer(d, doc(d, []), "ja")])
    item = document["ambiguities"][0]
    assert item["dense_group"] is True and item["dense_group_reason"] is None
    assert document["counts"]["ambiguities_in_dense_groups"] == {"min": 1, "max": 1}
    assert document["counts"]["darts_actual"]["value"] == 3


def test_repeated_reports_of_one_unbooked_dart_are_not_counted_twice_as_proven():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    r3_lock(d)
    r3_lock(d)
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
    r3_lock(d)  # Durchgang voll: ein weiterer, ungebuchter Dart in diesem Durchgang ist ausgeschlossen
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
    assert document["schema"] == SCHEMA == "localdarts.pk19a-confirmation/4"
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
            r3_lock(d)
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


# ==== aus test_confirmation_review4.py (Review-Runde 4, PK-19a) ====================
# PK-19a Runde 4 (Review 3, Befund 2 und NIEDRIG 1; Invariante I-Z).
#
# Einheitliche Basis für alles rund um dichte Gruppen (Zähler und Nenner): gebuchte, im Endstand nicht entfernte Darts
# eines Durchgangs, Lage = korrigiert, sonst erkannt; Gruppe = Einfachverkettung mit Spitzenabstand < 15 mm. Bezugsgröße
# (Nenner) sind die dichten Gruppen des Endstands; eine Mehrdeutigkeit zählt im Zähler einer Gruppe, wenn zu ihrem
# Zeitpunkt mindestens zwei Darts dieser Gruppe steckten. Damit liegt jeder gezählte Fall in einer gezählten Gruppe.
# Die Gegenprobe des Reviewers (izprobe.py, Fälle A, A2, B) ist dauerhaft; dazu ein Property-Test, der Zähler und
# Nenner gegeneinander und gegen eine unabhängige Nachrechnung prüft.

# === Gegenprobe izprobe.py ===========================================================================================
def removed_after_ambiguity():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20", position=(4.0, 103.0))
    r3_lock(d)
    d.send(RemoveDart(d.new_id("rm"), 120.0, "v0001-d2", d.view.revision))
    a = answer(d, doc(d, []), "nein")
    return d, a


def test_reviewer_probe_a_removed_dart_never_makes_a_dense_group_case():
    """Fall A: dichtes Paar, Mehrdeutigkeit (Antwort nein), danach Dart 2 entfernt. Vorher: Zähler 1, Nenner 0."""
    d, a = removed_after_ambiguity()
    document = doc(d, [a])
    counts = document["counts"]
    assert counts["dense_groups"]["value"] == 0
    assert counts["ambiguities_in_dense_groups"] == {"min": 0, "max": 0}
    assert counts["ambiguities_per_dense_group"] is None  # keine Gruppe: keine Quote
    assert counts["per_dense_group"] == []
    item = document["ambiguities"][0]
    assert item["dense_group"] is False  # auf der Basis (nicht entfernte Darts) belegt: nur ein Dart steckte
    assert [s["removed"] for s in item["stuck_darts"]] == [False, True]  # das entfernte Paar bleibt sichtbar


def test_reviewer_probe_a2_unrelated_group_of_another_visit_gets_no_case():
    """Fall A2: zusätzlich ein unabhängiges dichtes Paar in Besuch 2. Vorher: Quote 1,0 ohne Beleg."""
    d, a = removed_after_ambiguity()
    d.next_player()
    d.record("S1", position=(0.0, -100.0))
    d.record("S1", position=(3.0, -100.0))
    counts = doc(d, [a])["counts"]
    assert counts["dense_groups"]["value"] == 1
    assert counts["ambiguities_in_dense_groups"] == {"min": 0, "max": 0}
    assert counts["ambiguities_per_dense_group"] == 0.0
    assert counts["per_dense_group"] == [{
        "group_id": "v0002:v0002-d1+v0002-d2", "visit_id": "v0002", "darts": ["v0002-d1", "v0002-d2"],
        "ambiguities": 0, "further_dart": {"ja": 0, "nein": 0, "unklar": 0, "offen": 0}}]


def test_reviewer_probe_b_further_dart_after_three_booked_darts_never_gives_four():
    """Fall B (NIEDRIG): Antwort „ja“ nach drei gebuchten Darts. Vorher darts_actual 4."""
    d = driver()
    for segment in ("S1", "S2", "S3"):
        d.record(segment, position=(0.0, 103.0 + 10 * int(segment[1])))
    r3_lock(d)
    a = answer(d, doc(d, []), "ja")
    counts = doc(d, [a])["counts"]
    actual = counts["darts_actual"]
    assert actual["value"] == actual["min"] == actual["max"] == 3
    assert actual["limit_conflicts"] == 1  # die Angabe widerspricht der Obergrenze und wird ausgewiesen
    assert counts["ambiguities_per_100_darts"] == 33.33


def test_case_in_a_group_that_still_exists_is_counted_in_that_final_group():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20", position=(4.0, 103.0))
    r3_lock(d)
    a = answer(d, doc(d, []), "nein")
    d.record("T20", position=(8.0, 103.0))  # dritter Dart erweitert die Gruppe
    counts = doc(d, [a])["counts"]
    assert counts["dense_groups"]["value"] == 1
    assert counts["ambiguities_in_dense_groups"] == {"min": 1, "max": 1}
    assert counts["ambiguities_per_dense_group"] == 1.0
    group = counts["per_dense_group"][0]
    assert group["darts"] == ["v0001-d1", "v0001-d2", "v0001-d3"] and group["ambiguities"] == 1
    assert group["further_dart"]["nein"] == 1


def test_case_with_unknown_position_is_a_range_but_only_where_a_group_can_exist():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20")  # ohne Lage
    r3_lock(d)
    a = answer(d, doc(d, []), "nein")
    counts = doc(d, [a])["counts"]
    assert counts["ambiguities_in_dense_groups"] == {"min": 0, "max": 1}
    assert counts["dense_groups"]["min"] == 0 and counts["dense_groups"]["max"] == 1


def test_format_version_four_documents_the_basis():
    d = driver()
    document = doc(d, [])
    assert document["schema"] == SCHEMA == "localdarts.pk19a-confirmation/4"
    text = document["counts"]["definitions"]["dense_basis"]
    assert "nicht entfernte" in text and "Endstand" in text


# === Property-Test: Zähler und Nenner gegeneinander und gegen unabhängige Nachrechnung ==============================
def _clusters(points):
    """Unabhängige Einfachverkettung (< 15 mm) für die Nachrechnung."""
    groups = [{i} for i in range(len(points))]
    merged = True
    while merged:
        merged = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if any(math.dist(points[a], points[b]) < 15.0 for a in groups[i] for b in groups[j]):
                    groups[i] |= groups.pop(j)
                    merged = True
                    break
            if merged:
                break
    return groups


def _known_case(seed: int):
    """Alle Lagen bekannt, alle Antworten „nein“: Zähler und Nenner sind exakt nachrechenbar. Darts liegen um wenige
    Zentren, damit dichte Gruppen, Fälle in Gruppen und Entfernungen oft vorkommen."""
    rng = random.Random(10_000 + seed)
    d = driver()
    annotations = []
    centers = [(0.0, 103.0), (12.0, 103.0), (0.0, -100.0), (60.0, 20.0)]
    for _ in range(rng.randint(2, 16)):
        step = rng.random()
        if step < 0.5 and len(d.visit_darts()) < 3:
            cx, cy = rng.choice(centers)
            d.record("T20", position=(cx + rng.uniform(-9, 9), cy + rng.uniform(-9, 9)))
        elif step < 0.75:
            r3_lock(d)
            key = doc(d, annotations)["ambiguities"][-1]["key"]
            annotations.append(ann(d, "ambiguity_answer", key, {"further_dart": "nein", "note": None}))
        elif step < 0.87 and d.visit_darts():
            target = rng.choice([x for x in d.view.darts if not x.removed and x.visit_id == d.view.current_visit_id]
                                or [None])
            if target is not None:
                d.send(RemoveDart(d.new_id("rm"), 200.0, target.dart_id, d.view.revision))
        elif d.visit_darts():
            d.next_player()
    return d, annotations


@pytest.mark.parametrize("seed", range(80))
def test_numerator_and_denominator_share_one_basis(seed):
    check_basis(*_random_case(seed))


@pytest.mark.parametrize("seed", range(80))
def test_numerator_and_denominator_share_one_basis_fully_known(seed):
    d, annotations = _known_case(seed)
    assert check_basis(d, annotations), "Fall muss vollständig bekannt sein"


def test_fully_known_generator_reaches_cases_in_groups_and_removals():
    """Der Property-Test prüft nur etwas, wenn die Erzeugung die interessanten Fälle auch trifft."""
    hits = {"cases": 0, "removed": 0, "groups": 0}
    for seed in range(80):
        counts = doc(*_known_case(seed))["counts"]
        document = doc(*_known_case(seed))
        hits["cases"] += counts["ambiguities_in_dense_groups"]["min"] > 0
        hits["groups"] += counts["dense_groups"]["value"] not in (0, UNKNOWN)
        hits["removed"] += any(x["removed"] for a in document["ambiguities"] for x in a["stuck_darts"])
    assert min(hits.values()) >= 10, hits


def check_basis(d, annotations) -> bool:
    document = doc(d, annotations)
    counts = document["counts"]
    final = {x.dart_id: x for x in d.view.darts if not x.removed}

    def pos(dart):
        p = dart.corrected_position if dart.corrected_position is not None else dart.position
        return None if p is None else (float(p[0]), float(p[1]))

    listed = counts["per_dense_group"]
    # 1. Jede gelistete Gruppe ist eine Gruppe des Endstands: nicht entfernte Darts eines Durchgangs, Lagen bekannt.
    for group in listed:
        darts = [final.get(i) for i in group["darts"]]
        assert all(x is not None and pos(x) is not None and x.visit_id == group["visit_id"] for x in darts), group
        assert len(darts) >= 2
    # 2. Zähler: jeder als dicht gezählte Fall liegt in genau einer gelisteten Gruppe; Summe = Zähler-Minimum.
    in_groups = sum(g["ambiguities"] for g in listed)
    dense_cases = [a for a in document["ambiguities"] if a["dense_group"] is True]
    assert in_groups == len(dense_cases) == counts["ambiguities_in_dense_groups"]["min"]
    for item in dense_cases:
        owners = [g for g in listed if set(item["dense_group_darts"]) <= set(g["darts"])]
        assert len(owners) == 1, item
        assert all(i in final for i in item["dense_group_darts"])
    # 3. Spannen geordnet; ohne mögliche Gruppe kein Fall in einer Gruppe.
    numerator, denominator = counts["ambiguities_in_dense_groups"], counts["dense_groups"]
    assert numerator["min"] <= numerator["max"] <= len(document["ambiguities"])
    assert denominator["min"] <= denominator["max"]
    if denominator["max"] == 0:
        assert numerator["max"] == 0
    # 4. Vollständig bekannt: exakte, unabhängig nachgerechnete Werte.
    known = (all(pos(x) is not None for x in final.values())
             and all(a["further_dart"] == "nein" and a["visit_id"] is not None for a in document["ambiguities"]))
    if known:
        by_visit = {}
        for x in final.values():
            by_visit.setdefault(x.visit_id, []).append(pos(x))
        expected_groups = sum(1 for pts in by_visit.values() for g in _clusters(pts) if len(g) >= 2)
        expected_cases = 0
        for item in document["ambiguities"]:
            pts = [tuple(s["position_mm"]) for s in item["stuck_darts"] if not s["removed"]]
            expected_cases += any(len(g) >= 2 for g in _clusters(pts))
        assert denominator["value"] == expected_groups
        assert numerator == {"min": expected_cases, "max": expected_cases}
        assert len(listed) == expected_groups
        expected_rate = None if expected_groups == 0 else round(expected_cases / expected_groups, 2)
        assert counts["ambiguities_per_dense_group"] == expected_rate
    # 5. Quote nur mit Beleg.
    if isinstance(counts["ambiguities_per_dense_group"], float):
        assert numerator["min"] == numerator["max"] and denominator["min"] == denominator["max"] > 0
    # 6. Höchstens drei Darts je Durchgang.
    visits = {x.visit_id for x in d.view.darts} | {a["visit_id"] for a in document["ambiguities"] if a["visit_id"]}
    unknown_visit = sum(1 for a in document["ambiguities"] if a["visit_id"] is None)
    assert counts["darts_actual"]["max"] <= 3 * len(visits) + unknown_visit
    return known


# === Befund 3: Dokumentversion vom Server (I-A: jede Änderung des Dokuments ist erkennbar) ===========================
from test_confirmation_api import enable, post  # noqa: E402
from test_server_support import client, clock, dart, new_match, ok  # noqa: E402,F401

VERSION = "x-localdarts-confirmation-version"


def version(client, mid):
    r = client.get(f"/api/matches/{mid}/confirmation/version")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    return r.json()["version"]


def test_document_version_changes_with_every_event_and_every_annotation(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20"))
    first = version(client, mid)
    got = client.get(f"/api/matches/{mid}/confirmation")
    assert got.headers[VERSION] == first and got.headers["cache-control"] == "no-store"
    enable(client, mid)
    second = version(client, mid)
    assert second != first  # Angabe ohne Spieländerung
    r = post(client, mid, {"type": "ambiguity_report", "note": None})
    assert r.status_code == 200 and r.headers[VERSION] == version(client, mid) != second
    third = version(client, mid)
    ok(dart(client, mid, "S5"))
    assert version(client, mid) != third
    assert client.get(f"/api/matches/{mid}/confirmation").headers[VERSION] == version(client, mid)


def test_board_observation_without_revision_change_changes_the_version(tmp_path):
    """Reviewer (test_second_ambiguity_without_board_change_is_listed): zweite Sperrmeldung ohne Revisionssprung."""
    from localdarts.game import BoardState, ObserveBoard
    from test_server_support import FakeClock, make_app, make_client
    app = make_app(tmp_path, FakeClock())
    c = make_client(app)
    mid = new_match(c)["match_id"]
    ok(dart(c, mid, "T20"))
    matches = app.state.matches
    vid = c.get(f"/api/matches/{mid}").json()["current_visit_id"]
    seen = []
    for n in (1, 2):
        out = matches.live_session(mid).handle(ObserveBoard(
            f"obs-{n}", 2000.0 + n, BoardState.UNBEKANNT, evidence="kamera_zuordnung_unklar", visit_id=vid))
        assert out.status == "ACCEPTED"
        seen.append((c.get(f"/api/matches/{mid}").json()["revision"], version(c, mid)))
    assert seen[0][0] == seen[1][0], "Voraussetzung: Spielrevision bleibt gleich"
    assert seen[0][1] != seen[1][1]


def test_version_of_unknown_match_is_404(client):
    assert client.get("/api/matches/unbekannt/confirmation/version").status_code == 404
