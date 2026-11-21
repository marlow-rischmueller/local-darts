"""PK-19a Runde 2 (Review 1, Befunde 3 bis 8): Ableitung, HTTP, Serialisierung der Exporte, Moduscache.
Die Reproduktionen des Reviewers (probes.py) stehen hier dauerhaft."""
from __future__ import annotations

import json
import threading
from uuid import uuid4

import pytest

from helpers import GameDriver, config
from localdarts.game import BoardState, ObserveBoard, ResetDartCorrection
from localdarts.server.confirmation import REPLAY_NC, build_confirmation
from localdarts.server.schemas import ANNOTATION
from test_confirmation_logic import MID, ann, dart_row, doc, driver, last_seq, meta
from test_server_support import (  # noqa: F401
    SAME, FakeClock, client, clock, command, dart, get_state, make_app, make_client, new_match, ok,
)


# --- Befund 3: "unklar" bleibt nach einer späteren Korrektur bestehen (E-50) -------------------------
def test_unklar_before_a_later_correction_stays_unklar_and_shows_the_current_field():
    d = driver()
    d.record("T20")
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "unklar", "field": "T20", "source": "MANUELL"})
    d.correct("v0001-d1", "S1")
    document = doc(d, [a])
    row = dart_row(document, "v0001-d1")
    assert row["verdict"] == "unklar"
    assert row["current_field"] == "S1" and row["final_field"] == "S1"
    assert row["verdict_field"] == "T20"
    assert row["confirmed_field"] is None
    assert row["replay_truth_class"] == REPLAY_NC and row["replay_truth_reason"] == "nutzer_unklar"
    assert not str(row["replay_truth_class"]).startswith("bestaetigt")
    assert document["counts"]["unklar"] == 1 and document["counts"]["korrigiert"] == 0


def test_unklar_survives_reset_of_the_correction_and_removal_restore():
    from localdarts.game import RemoveDart, RestoreDart

    d = driver()
    d.record("T20")
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "unklar", "field": "T20", "source": "MANUELL"})
    d.correct("v0001-d1", "S1")
    d.send(ResetDartCorrection(d.new_id("rst"), 99.0, "v0001-d1", d.view.revision))
    row = dart_row(doc(d, [a]), "v0001-d1")
    assert row["verdict"] == "unklar" and row["current_field"] == "T20"
    d.send(RemoveDart(d.new_id("rm"), 120.0, "v0001-d1", d.view.revision))
    d.send(RestoreDart(d.new_id("rs"), 121.0, "v0001-d1", d.view.revision))
    assert dart_row(doc(d, [a]), "v0001-d1")["verdict"] == "unklar"


def test_richtig_is_still_void_after_a_later_correction():
    d = driver()
    d.record("T20")
    a = ann(d, "dart_verdict", "v0001-d1", {"verdict": "richtig", "field": "T20", "source": "MANUELL"})
    d.correct("v0001-d1", "S1")
    row = dart_row(doc(d, [a]), "v0001-d1")
    assert row["verdict"] == "korrigiert" and row["confirmed_field"] == "S1"


# --- Befund 4: veraltete Anzeige ---------------------------------------------------------------------
def test_rows_carry_a_dart_revision_that_changes_with_every_edit():
    d = driver()
    d.record("T20")
    first = dart_row(doc(d, []), "v0001-d1")["dart_rev"]
    assert first == last_seq(d)
    d.correct("v0001-d1", "S1")
    second = dart_row(doc(d, []), "v0001-d1")["dart_rev"]
    assert second == last_seq(d) and second > first
    d.record("S5")  # ein anderer Dart ändert die Revision dieses Darts nicht
    assert dart_row(doc(d, []), "v0001-d1")["dart_rev"] == second


def post(client, mid, body, **fields):
    body = {"annotation_id": uuid4().hex, **body, **fields}
    return client.post(f"/api/matches/{mid}/confirmation", json=body, headers=SAME)


def enable(client, mid):
    r = post(client, mid, {"type": "meta", "confirmation_mode": True})
    assert r.status_code == 200, r.text


def shown(client, mid, dart_id="v0001-d1"):
    row = next(x for x in client.get(f"/api/matches/{mid}/confirmation").json()["darts"] if x["dart_id"] == dart_id)
    return {"shown_field": row["final_field"], "dart_rev": row["dart_rev"]}


def verdicts(client, mid):
    return [a for a in client.app.state.matches.store.load_annotations(mid) if a.kind == "dart_verdict"]


def test_stale_display_cannot_confirm_a_different_field(client):
    """Review-Reproduktion: Anzeige T20 laden, parallel auf S1 korrigieren, 'Richtig' aus der alten Anzeige senden."""
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    old = shown(client, mid)
    assert old["shown_field"] == "T20"
    ok(command(client, mid, "correct_dart", dart_id="v0001-d1", segment="S1", base_revision=get_state(client, mid)["revision"]))
    r = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig", **old})
    assert r.status_code == 409
    assert r.json() == {"status": "REJECTED", "reason": "anzeige_veraltet"}
    assert verdicts(client, mid) == []  # nichts gespeichert


def test_stale_revision_is_rejected_even_when_the_field_is_the_same_again(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    old = shown(client, mid)
    ok(command(client, mid, "correct_dart", dart_id="v0001-d1", segment="S1", base_revision=get_state(client, mid)["revision"]))
    ok(command(client, mid, "correct_dart", dart_id="v0001-d1", segment="T20", base_revision=get_state(client, mid)["revision"]))
    assert shown(client, mid)["shown_field"] == old["shown_field"]
    r = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "unklar", **old})
    assert r.status_code == 409 and r.json()["reason"] == "anzeige_veraltet"
    assert verdicts(client, mid) == []


def test_current_display_is_accepted_and_a_wrong_shown_field_alone_is_rejected(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    now = shown(client, mid)
    wrong = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig",
                               "shown_field": "S1", "dart_rev": now["dart_rev"]})
    assert wrong.status_code == 409 and wrong.json()["reason"] == "anzeige_veraltet"
    good = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig", **now})
    assert good.status_code == 200 and good.json()["status"] == "ACCEPTED"
    assert good.json()["confirmation"]["darts"][0]["confirmed_field"] == "T20"


def test_verdict_without_display_basis_is_invalid(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    for partial in ({}, {"shown_field": "T20"}, {"dart_rev": 2}):
        r = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig", **partial})
        assert r.status_code == 422, partial


# --- Befund 5 und 6: Exportreihenfolge, Capture-Verknüpfung -----------------------------------------------
def export_json(client, mid):
    return json.loads((client.app.state.matches.report_dir.parent / "confirmations" / f"{mid}.json")
                      .read_text(encoding="utf-8"))


def test_older_export_cannot_overwrite_a_newer_database_state(client):
    """Review-Reproduktion: A wird nach der Datenbankänderung vor dem Schreiben angehalten, B läuft vollständig."""
    mid = new_match(client)["match_id"]
    cf = client.app.state.confirmations
    original_save = cf._save
    entered, release = threading.Event(), threading.Event()

    def gated(document):
        if document["meta"]["dart_model"] == "old" and not entered.is_set():
            entered.set()
            assert release.wait(5), "probe timeout"
        return original_save(document)

    cf._save = gated
    errors: list = []

    def run(ident, model):
        try:
            cf.apply(mid, ANNOTATION.validate_python({"type": "meta", "annotation_id": ident, "dart_model": model}))
        except Exception as exc:  # noqa: BLE001
            errors.append(repr(exc))

    old = threading.Thread(target=run, args=("old", "old"))
    old.start()
    assert entered.wait(5)
    new = threading.Thread(target=run, args=("new", "new"))
    new.start()
    for _ in range(100):  # B hat die Datenbank geändert (und ist ohne Sperre sogar schon fertig)
        if cf.document(mid)["meta"]["dart_model"] == "new":
            break
        threading.Event().wait(0.05)
    threading.Event().wait(0.3)
    release.set()
    old.join(10)
    new.join(10)
    assert not old.is_alive() and not new.is_alive() and errors == []
    assert cf.document(mid)["meta"]["dart_model"] == "new"
    assert export_json(client, mid)["meta"]["dart_model"] == "new"


def test_many_concurrent_writers_end_with_the_file_equal_to_the_database(client):
    mid = new_match(client)["match_id"]
    cf = client.app.state.confirmations
    barrier = threading.Barrier(8)

    def run(n):
        barrier.wait(5)
        for step in range(5):
            cf.apply(mid, ANNOTATION.validate_python(
                {"type": "meta", "annotation_id": f"w{n}-{step}", "dart_model": f"m{n}-{step}"}))

    threads = [threading.Thread(target=run, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not any(t.is_alive() for t in threads)
    assert export_json(client, mid)["meta"] == cf.document(mid)["meta"]


def test_capture_link_rewrites_the_export_file(client):
    """Review-Reproduktion: Die Bridge verknüpft nach der Veröffentlichung; die Datei muss die Referenz enthalten."""
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    cf = client.app.state.confirmations
    cid = next(e.command_id for e in client.app.state.matches.store.load_events(mid) if e.type == "DART_RECORDED")
    assert export_json(client, mid)["darts"][0]["capture"] is None
    assert cf.link_capture(mid, cid, {"run_id": "run1", "capture_id": "cap1"}) is True
    on_disk = export_json(client, mid)["darts"][0]["capture"]
    assert on_disk == {"run_id": "run1", "capture_id": "cap1", "row_id": "run1/cap1"}
    assert on_disk == cf.document(mid)["darts"][0]["capture"]


# --- Befund 8: Moduscache -------------------------------------------------------------------------------
def test_duplicate_meta_request_never_changes_the_mode_cache(client):
    """Review-Reproduktion: mit ID A einschalten, mit ID B ausschalten, A identisch wiederholen."""
    mid = new_match(client)["match_id"]
    cf = client.app.state.confirmations
    assert post(client, mid, {"type": "meta", "annotation_id": "A", "confirmation_mode": True}).json()["status"] == "ACCEPTED"
    assert post(client, mid, {"type": "meta", "annotation_id": "B", "confirmation_mode": False}).json()["status"] == "ACCEPTED"
    again = post(client, mid, {"type": "meta", "annotation_id": "A", "confirmation_mode": True})
    assert again.json()["status"] == "DUPLICATE"
    assert again.json()["confirmation"]["meta"]["confirmation_mode"] is False
    assert cf.mode_on(mid) is False
    assert cf.link_capture(mid, "another", {"run_id": "run1", "capture_id": "cap2"}) is False
    assert [a for a in client.app.state.matches.store.load_annotations(mid) if a.kind == "capture_link"] == []


def test_rejected_requests_never_change_the_mode_cache(client):
    mid = new_match(client)["match_id"]
    cf = client.app.state.confirmations
    enable(client, mid)
    assert cf.mode_on(mid) is True
    r = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d9", "verdict": "richtig",
                           "shown_field": "T20", "dart_rev": 1})
    assert r.status_code == 409
    assert cf.mode_on(mid) is True
    cf._mode[mid] = False  # veralteter Cache
    post(client, mid, {"type": "meta", "annotation_id": "again", "dart_model": "x"})
    assert cf.mode_on(mid) is True  # aus dem persistierten Zustand abgeleitet


def test_capture_link_decides_on_the_persisted_mode_not_the_cache(client):
    mid = new_match(client)["match_id"]
    cf = client.app.state.confirmations
    enable(client, mid)
    assert cf.mode_on(mid) is True
    cf._mode[mid] = True
    post(client, mid, {"type": "meta", "confirmation_mode": False})
    cf._mode[mid] = True  # fälschlich gesetzter Cache
    assert cf.link_capture(mid, "c1", {"run_id": "run1", "capture_id": "cap1"}) is False


# --- Befund 7a: Mehrdeutigkeiten haben derzeit keine Capture-Referenz des Workers ----------------------------
def lock(d, evidence="kamera_zuordnung_unklar"):
    d.send(ObserveBoard(d.new_id("lk"), 50.0 + last_seq(d), BoardState.UNBEKANNT, evidence=evidence,
                        visit_id=d.view.current_visit_id))


def test_worker_ambiguity_states_honestly_that_it_has_no_capture():
    d = driver()
    d.record("T20")
    lock(d)
    [item] = doc(d, [])["ambiguities"]
    assert item["capture"] is None
    assert item["capture_reason"] == "worker_ohne_capture_referenz"


def test_linked_ambiguity_has_no_missing_capture_reason():
    d = driver()
    d.record("T20")
    lock(d)
    command_id = d.match.events[-1].command_id
    link = ann(d, "capture_link", command_id, {"capture_ref": {"run_id": "r1", "capture_id": "c1"}})
    [item] = doc(d, [link])["ambiguities"]
    assert item["capture"]["row_id"] == "r1/c1" and item["capture_reason"] is None


def test_manual_report_has_its_own_capture_reason():
    d = driver()
    d.record("T20")
    report = ann(d, "ambiguity_report", "man:x", {"visit_id": "v0001", "note": None})
    [item] = doc(d, [report])["ambiguities"]
    assert item["capture"] is None and item["capture_reason"] == "manuell_ohne_aufnahme"


# --- Befund 7b: dichte Gruppen (< 15 mm) ----------------------------------------------------------------
def dense_case(*positions, corrected=None, further=None):
    """`further`: Antwort auf „Steckte ein weiterer Dart?“. Seit Runde 3 (I-Z) ist „kein dichtes Paar“ nur mit der
    Antwort „nein“ belegt; ohne Antwort ist die Lage eines möglichen weiteren Darts unbekannt."""
    d = driver()
    for n, position in enumerate(positions):
        d.record("T20", **({"position": position} if position is not None else {}))
    for dart_id, segment, position in (corrected or ()):
        d.correct(dart_id, segment, position=position)
    lock(d)
    if further is None:
        return doc(d, [])
    return doc(d, [ann(d, "ambiguity_answer", doc(d, [])["ambiguities"][0]["key"], {"further_dart": further})])


def test_two_darts_closer_than_15_mm_form_a_dense_group():
    document = dense_case((0.0, 100.0), (6.0, 108.0))  # 10 mm
    [item] = document["ambiguities"]
    assert item["dense_group"] is True
    assert item["dense_group_darts"] == ["v0001-d1", "v0001-d2"]
    assert [s["position_mm"] for s in item["stuck_darts"]] == [[0.0, 100.0], [6.0, 108.0]]
    assert all(s["position_source"] == "erkannt" for s in item["stuck_darts"])
    assert document["counts"]["dense_group"] == {"ja": 1, "nein": 0, "unbekannt": 0}
    [group] = document["counts"]["per_dense_group"]
    assert group["darts"] == ["v0001-d1", "v0001-d2"] and group["ambiguities"] == 1 and group["visit_id"] == "v0001"


def test_exactly_15_mm_is_not_dense():
    item = dense_case((0.0, 100.0), (15.0, 100.0), further="nein")["ambiguities"][0]
    assert item["dense_group"] is False and item["dense_group_darts"] == []


def test_far_apart_darts_are_not_dense():
    document = dense_case((0.0, 100.0), (60.0, 80.0), further="nein")
    assert document["ambiguities"][0]["dense_group"] is False
    assert document["counts"]["dense_group"] == {"ja": 0, "nein": 1, "unbekannt": 0}
    assert document["counts"]["per_dense_group"] == []


def test_missing_position_is_unknown_never_guessed():
    document = dense_case((0.0, 100.0), None)
    item = document["ambiguities"][0]
    assert item["dense_group"] == "unbekannt"
    assert [s["position_mm"] for s in item["stuck_darts"]] == [[0.0, 100.0], None]
    assert document["counts"]["dense_group"] == {"ja": 0, "nein": 0, "unbekannt": 1}


def test_a_known_close_pair_is_dense_even_when_a_third_position_is_missing():
    item = dense_case((0.0, 100.0), (4.0, 100.0), None)["ambiguities"][0]
    assert item["dense_group"] is True and item["dense_group_darts"] == ["v0001-d1", "v0001-d2"]


def test_single_or_no_stuck_dart_is_not_a_dense_group():
    assert dense_case(further="nein")["ambiguities"][0]["dense_group"] is False
    assert dense_case((0.0, 100.0), further="nein")["ambiguities"][0]["dense_group"] is False
    # Runde 3 (I-Z): ohne Antwort kann ein weiterer Dart unbekannter Lage stecken, also nie „nein“.
    assert dense_case((0.0, 100.0))["ambiguities"][0]["dense_group"] == "unbekannt"


def test_corrected_position_replaces_the_detected_one():
    document = dense_case((0.0, 100.0), (80.0, 40.0), corrected=[("v0001-d2", "T20", (5.0, 100.0))])
    item = document["ambiguities"][0]
    assert item["dense_group"] is True
    assert item["stuck_darts"][1]["position_mm"] == [5.0, 100.0] and item["stuck_darts"][1]["position_source"] == "korrigiert"


def test_only_darts_booked_before_the_event_count():
    d = driver()
    d.record("T20", position=(0.0, 100.0))
    lock(d)
    d.record("T20", position=(3.0, 100.0))  # erst nach der Mehrdeutigkeit
    no = ann(d, "ambiguity_answer", doc(d, [])["ambiguities"][0]["key"], {"further_dart": "nein"})
    [item] = doc(d, [no])["ambiguities"]
    assert item["dense_group"] is False and [s["dart_id"] for s in item["stuck_darts"]] == ["v0001-d1"]


def test_removed_dart_is_not_stuck_any_more():
    from localdarts.game import RemoveDart

    d = driver()
    d.record("T20", position=(0.0, 100.0))
    d.record("T20", position=(3.0, 100.0))
    d.send(RemoveDart(d.new_id("rm"), 120.0, "v0001-d2", d.view.revision))
    lock(d)
    no = ann(d, "ambiguity_answer", doc(d, [])["ambiguities"][0]["key"], {"further_dart": "nein"})
    [item] = doc(d, [no])["ambiguities"]
    assert [s["dart_id"] for s in item["stuck_darts"]] == ["v0001-d1"] and item["dense_group"] is False


def test_manual_report_is_evaluated_too():
    d = driver()
    d.record("T20", position=(0.0, 100.0))
    d.record("T20", position=(2.0, 100.0))
    report = ann(d, "ambiguity_report", "man:x", {"visit_id": "v0001", "note": None})
    assert doc(d, [report])["ambiguities"][0]["dense_group"] is True


def test_document_is_still_plain_json_with_the_new_fields():
    d = driver()
    d.record("T20", position=(0.0, 100.0))
    lock(d)
    json.dumps(doc(d, []), allow_nan=False)
