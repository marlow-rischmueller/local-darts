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
    assert document["schema"] == SCHEMA == "localdarts.pk19a-confirmation/3"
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
