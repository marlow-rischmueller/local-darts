"""PK-19a: HTTP-Schnittstelle des Bestätigungsmodus, Exportdatei, Absturz-Wiederherstellung."""
from __future__ import annotations

import json
import sqlite3
from uuid import uuid4

from test_server_support import (  # noqa: F401
    SAME, FakeClock, client, clock, command, dart, get_state, make_app, make_client, new_match, ok,
)
import pytest
import threading
from helpers import GameDriver, config
from localdarts.game import BoardState, ObserveBoard, ResetDartCorrection
from localdarts.server.confirmation import REPLAY_NC, build_confirmation
from localdarts.server.schemas import ANNOTATION
from test_confirmation_logic import MID, ann, dart_row, doc, driver, last_seq, meta


def post(client, mid, body, **fields):
    body = {"annotation_id": uuid4().hex, **body, **fields}
    if body.get("type") == "dart_verdict" and "shown_field" not in body and "dart_rev" not in body:
        # Anzeigebasis wie die Oberfläche: aktuelles Feld und Revision des Darts aus dem Dokument (Runde 2, Befund 4).
        rows = client.get(f"/api/matches/{mid}/confirmation").json().get("darts", [])
        row = next((x for x in rows if x["dart_id"] == body.get("dart_id")), None)
        body.update(shown_field=row["final_field"] if row else "T20", dart_rev=row["dart_rev"] if row else 0)
    return client.post(f"/api/matches/{mid}/confirmation", json=body, headers=SAME)


def enable(client, mid, **extra):
    r = post(client, mid, {"type": "meta", "confirmation_mode": True, "throw_mode": "wurf", "dart_model": "schwarz", **extra})
    assert r.status_code == 200, r.text
    return r.json()


def row(document, dart_id):
    return next(x for x in document["darts"] if x["dart_id"] == dart_id)


def export_file(tmp_path, mid):
    return tmp_path / "confirmations" / f"{mid}.json"


def make(tmp_path):
    return make_client(make_app(tmp_path, FakeClock()))


def test_default_off_get_confirmation_is_empty_and_no_file(client, tmp_path):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20"))
    r = client.get(f"/api/matches/{mid}/confirmation")
    assert r.status_code == 200
    assert r.json()["meta"]["confirmation_mode"] is False
    assert row(r.json(), "v0001-d1")["verdict"] == "offen"
    assert not export_file(tmp_path, mid).exists()
    assert "attachment" in r.headers["content-disposition"]


def test_verdict_is_rejected_while_mode_is_off(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20"))
    r = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig"})
    assert r.status_code == 409 and r.json()["reason"] == "bestaetigung_aus"


def test_meta_enables_mode_and_verdicts_are_recorded(client, tmp_path):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20", position=[0.0, 103.0]))
    enable(client, mid)
    r = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig"})
    assert r.status_code == 200 and r.json()["status"] == "ACCEPTED"
    document = r.json()["confirmation"]
    assert row(document, "v0001-d1")["verdict"] == "richtig"
    assert row(document, "v0001-d1")["dart_model"] == "schwarz" and row(document, "v0001-d1")["throw_mode"] == "wurf"
    saved = json.loads(export_file(tmp_path, mid).read_text(encoding="utf-8"))
    assert saved["schema"] == "localdarts.pk19a-confirmation/4"
    assert row(saved, "v0001-d1")["replay_truth_class"] == "bestaetigt"
    assert r.json()["export_saved"] is True


def test_meta_partial_update_keeps_other_fields_and_null_clears(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    r = post(client, mid, {"type": "meta", "dart_model": "  silber  "})
    assert r.json()["confirmation"]["meta"] == {"confirmation_mode": True, "throw_mode": "wurf", "dart_model": "silber"}
    r = post(client, mid, {"type": "meta", "throw_mode": None, "dart_model": ""})
    assert r.json()["confirmation"]["meta"] == {"confirmation_mode": True, "throw_mode": None, "dart_model": None}


def test_duplicate_annotation_id_is_idempotent(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    body = {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "unklar", "annotation_id": "same-1"}
    assert post(client, mid, body).json()["status"] == "ACCEPTED"
    again = post(client, mid, {**body, "verdict": "richtig"})
    assert again.status_code == 200 and again.json()["status"] == "DUPLICATE"
    assert row(again.json()["confirmation"], "v0001-d1")["verdict"] == "unklar"


def test_validation_errors(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    assert post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d9", "verdict": "richtig"}).json()["reason"] == "dart_unbekannt"
    assert post(client, mid, {"type": "tip_position", "dart_id": "v0001-d1", "position": [300.0, 0.0]}).json()["reason"] == "position_ausserhalb"
    assert post(client, mid, {"type": "ambiguity_answer", "key": "obs:99", "further_dart": "ja"}).json()["reason"] == "mehrdeutigkeit_unbekannt"
    assert post(client, mid, {"type": "ambiguity_report", "visit_id": "v0099"}).json()["reason"] == "durchgang_unbekannt"
    for bad in ({"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "korrigiert"},
                {"type": "meta", "throw_mode": "wurfe"}, {"type": "meta", "confirmation_mode": None},
                {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig", "extra": 1},
                {"type": "tip_position", "dart_id": "v0001-d1", "position": [1.0]}, {"type": "nope"},
                {"type": "meta", "dart_model": "x" * 65}):
        assert post(client, mid, bad).status_code == 422, bad
    assert client.post(f"/api/matches/{mid}/confirmation", content=b"not json",
                       headers={**SAME, "Content-Type": "application/json"}).status_code == 422


def test_unknown_match_is_404_and_csrf_rules_apply(client):
    assert client.get("/api/matches/gibtsnicht/confirmation").status_code == 404
    assert post(client, "gibtsnicht", {"type": "meta", "confirmation_mode": True}).status_code == 404
    r = client.post("/api/matches/x/confirmation", json={"type": "meta"}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_removed_dart_cannot_be_annotated(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    rev = get_state(client, mid)["revision"]
    assert command(client, mid, "remove_dart", dart_id="v0001-d1", base_revision=rev).status_code == 200
    r = post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig"})
    assert r.status_code == 409 and r.json()["reason"] == "dart_entfernt"


def test_correction_in_game_updates_export_file_and_keeps_game_rules(client, tmp_path):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20", position=[0.0, 103.0]))
    enable(client, mid)
    post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig"})
    rev = get_state(client, mid)["revision"]
    state = ok(command(client, mid, "correct_dart", dart_id="v0001-d1", segment="S5", base_revision=rev,
                       position=[5.0, 5.0]))
    assert state["scores"]["Anna"] == 496  # Spielstand wie ohne Bestätigungsmodus
    saved = json.loads(export_file(tmp_path, mid).read_text(encoding="utf-8"))
    assert row(saved, "v0001-d1")["verdict"] == "korrigiert" and row(saved, "v0001-d1")["confirmed_field"] == "S5"


def test_game_state_json_and_report_are_unchanged_by_confirmation(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20"))
    before_state, before_report = get_state(client, mid), client.get(f"/api/matches/{mid}/report").json()
    enable(client, mid)
    post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig"})
    assert get_state(client, mid) == before_state
    after = client.get(f"/api/matches/{mid}/report").json()
    assert after["events"] == before_report["events"] and after["result"] == before_state


def test_ambiguity_from_worker_lock_event_can_be_answered(client):
    from localdarts.game import BoardState, ObserveBoard

    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    # Worker-Sperre als gespeicherte Boardbeobachtung (so entsteht sie über die Bridge)
    session = client.app.state.matches._sessions[mid]
    out = session.handle(ObserveBoard("live:b:1:7", 2000.0, BoardState.UNBEKANNT, evidence="kamera_zuordnung_unklar"))
    assert out.status == "ACCEPTED"
    document = client.get(f"/api/matches/{mid}/confirmation").json()
    [item] = document["ambiguities"]
    assert item["dart_no"] == 2 and item["further_dart"] == "offen"
    r = post(client, mid, {"type": "ambiguity_answer", "key": item["key"], "further_dart": "ja", "note": "T20 steckte"})
    assert r.json()["confirmation"]["ambiguities"][0]["further_dart"] == "ja"
    assert r.json()["confirmation"]["counts"]["further_dart"]["ja"] == 1


def test_manual_ambiguity_report_roundtrip(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    r = post(client, mid, {"type": "ambiguity_report", "note": "Dart verdeckt", "annotation_id": "man1"})
    [item] = r.json()["confirmation"]["ambiguities"]
    assert item["source"] == "manuell" and item["key"] == "man:man1" and item["visit_id"] == "v0001"


def test_capture_link_by_bridge_hook_is_in_export(client):
    mid = new_match(client)["match_id"]
    enable(client, mid)
    ok(dart(client, mid, "T20"))
    command_id = client.app.state.matches._sessions[mid].events[-1].command_id
    assert client.app.state.confirmations.link_capture(
        mid, command_id, {"run_id": "r1", "capture_id": "binding-1-seq-2", "seq": 2})
    assert row(client.get(f"/api/matches/{mid}/confirmation").json(), "v0001-d1")["capture"]["row_id"] == "r1/binding-1-seq-2"


def test_capture_link_ignored_while_mode_off(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20"))
    assert client.app.state.confirmations.link_capture(mid, "c1", {"run_id": "r1", "capture_id": "c"}) is False


# --- Absturz / Neustart ----------------------------------------------------------------------
def test_annotations_survive_restart_and_export_is_rebuilt(tmp_path):
    with make(tmp_path) as c:
        mid = new_match(c)["match_id"]
        ok(dart(c, mid, "T20"))
        enable(c, mid)
        post(c, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig"})
    export_file(tmp_path, mid).unlink()  # Datei verloren (z. B. Absturz zwischen Datenbank und Datei)
    with make(tmp_path) as c2:
        assert export_file(tmp_path, mid).exists()  # beim Start aus der Datenbank neu geschrieben
        assert row(c2.get(f"/api/matches/{mid}/confirmation").json(), "v0001-d1")["verdict"] == "richtig"
        assert c2.post(f"/api/matches/{mid}/resume", json={}, headers=SAME).status_code == 200
        r = post(c2, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "unklar"})
        assert r.status_code == 200 and row(r.json()["confirmation"], "v0001-d1")["verdict"] == "unklar"


def test_export_write_failure_does_not_fail_the_annotation(tmp_path):
    with make(tmp_path) as c:
        mid = new_match(c)["match_id"]
        (tmp_path / "confirmations").write_text("blockiert")  # Verzeichnis nicht anlegbar
        r = post(c, mid, {"type": "meta", "confirmation_mode": True})
        assert r.status_code == 200 and r.json()["export_saved"] is False
        ok(dart(c, mid, "T20"))  # Spiel läuft weiter


def test_existing_v1_database_opens_with_app_and_game_continues(tmp_path):
    with make(tmp_path) as c:
        mid = new_match(c)["match_id"]
        ok(dart(c, mid, "T20"))
    conn = sqlite3.connect(tmp_path / "localdarts.db", isolation_level=None)
    conn.execute("PRAGMA journal_mode=DELETE")
    for t in ("annotations_no_update", "annotations_no_delete", "annotations_no_replace"):
        conn.execute(f"DROP TRIGGER {t}")
    conn.execute("DROP TABLE annotations")
    conn.execute("UPDATE schema_meta SET value='1' WHERE key='schema_version'")
    conn.close()
    with make(tmp_path) as c2:
        assert c2.post(f"/api/matches/{mid}/resume", json={}, headers=SAME).status_code == 200
        ok(dart(c2, mid, "S1"))
        enable(c2, mid)
        assert post(c2, mid, {"type": "dart_verdict", "dart_id": "v0001-d2", "verdict": "richtig"}).status_code == 200


# ==== aus test_confirmation_review2.py (Review-Runde 2, PK-19a) ====================
# PK-19a Runde 2 (Review 1, Befunde 3 bis 8): Ableitung, HTTP, Serialisierung der Exporte, Moduscache.
# Die Reproduktionen des Reviewers (probes.py) stehen hier dauerhaft.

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


def r2_post(client, mid, body, **fields):
    body = {"annotation_id": uuid4().hex, **body, **fields}
    return client.post(f"/api/matches/{mid}/confirmation", json=body, headers=SAME)


def r2_enable(client, mid):
    r = r2_post(client, mid, {"type": "meta", "confirmation_mode": True})
    assert r.status_code == 200, r.text


def shown(client, mid, dart_id="v0001-d1"):
    row = next(x for x in client.get(f"/api/matches/{mid}/confirmation").json()["darts"] if x["dart_id"] == dart_id)
    return {"shown_field": row["final_field"], "dart_rev": row["dart_rev"]}


def verdicts(client, mid):
    return [a for a in client.app.state.matches.store.load_annotations(mid) if a.kind == "dart_verdict"]


def test_stale_display_cannot_confirm_a_different_field(client):
    """Review-Reproduktion: Anzeige T20 laden, parallel auf S1 korrigieren, 'Richtig' aus der alten Anzeige senden."""
    mid = new_match(client)["match_id"]
    r2_enable(client, mid)
    ok(dart(client, mid, "T20"))
    old = shown(client, mid)
    assert old["shown_field"] == "T20"
    ok(command(client, mid, "correct_dart", dart_id="v0001-d1", segment="S1", base_revision=get_state(client, mid)["revision"]))
    r = r2_post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig", **old})
    assert r.status_code == 409
    assert r.json() == {"status": "REJECTED", "reason": "anzeige_veraltet"}
    assert verdicts(client, mid) == []  # nichts gespeichert


def test_stale_revision_is_rejected_even_when_the_field_is_the_same_again(client):
    mid = new_match(client)["match_id"]
    r2_enable(client, mid)
    ok(dart(client, mid, "T20"))
    old = shown(client, mid)
    ok(command(client, mid, "correct_dart", dart_id="v0001-d1", segment="S1", base_revision=get_state(client, mid)["revision"]))
    ok(command(client, mid, "correct_dart", dart_id="v0001-d1", segment="T20", base_revision=get_state(client, mid)["revision"]))
    assert shown(client, mid)["shown_field"] == old["shown_field"]
    r = r2_post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "unklar", **old})
    assert r.status_code == 409 and r.json()["reason"] == "anzeige_veraltet"
    assert verdicts(client, mid) == []


def test_current_display_is_accepted_and_a_wrong_shown_field_alone_is_rejected(client):
    mid = new_match(client)["match_id"]
    r2_enable(client, mid)
    ok(dart(client, mid, "T20"))
    now = shown(client, mid)
    wrong = r2_post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig",
                               "shown_field": "S1", "dart_rev": now["dart_rev"]})
    assert wrong.status_code == 409 and wrong.json()["reason"] == "anzeige_veraltet"
    good = r2_post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig", **now})
    assert good.status_code == 200 and good.json()["status"] == "ACCEPTED"
    assert good.json()["confirmation"]["darts"][0]["confirmed_field"] == "T20"


def test_verdict_without_display_basis_is_invalid(client):
    mid = new_match(client)["match_id"]
    r2_enable(client, mid)
    ok(dart(client, mid, "T20"))
    for partial in ({}, {"shown_field": "T20"}, {"dart_rev": 2}):
        r = r2_post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d1", "verdict": "richtig", **partial})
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
    r2_enable(client, mid)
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
    assert r2_post(client, mid, {"type": "meta", "annotation_id": "A", "confirmation_mode": True}).json()["status"] == "ACCEPTED"
    assert r2_post(client, mid, {"type": "meta", "annotation_id": "B", "confirmation_mode": False}).json()["status"] == "ACCEPTED"
    again = r2_post(client, mid, {"type": "meta", "annotation_id": "A", "confirmation_mode": True})
    assert again.json()["status"] == "DUPLICATE"
    assert again.json()["confirmation"]["meta"]["confirmation_mode"] is False
    assert cf.mode_on(mid) is False
    assert cf.link_capture(mid, "another", {"run_id": "run1", "capture_id": "cap2"}) is False
    assert [a for a in client.app.state.matches.store.load_annotations(mid) if a.kind == "capture_link"] == []


def test_rejected_requests_never_change_the_mode_cache(client):
    mid = new_match(client)["match_id"]
    cf = client.app.state.confirmations
    r2_enable(client, mid)
    assert cf.mode_on(mid) is True
    r = r2_post(client, mid, {"type": "dart_verdict", "dart_id": "v0001-d9", "verdict": "richtig",
                           "shown_field": "T20", "dart_rev": 1})
    assert r.status_code == 409
    assert cf.mode_on(mid) is True
    cf._mode[mid] = False  # veralteter Cache
    r2_post(client, mid, {"type": "meta", "annotation_id": "again", "dart_model": "x"})
    assert cf.mode_on(mid) is True  # aus dem persistierten Zustand abgeleitet


def test_capture_link_decides_on_the_persisted_mode_not_the_cache(client):
    mid = new_match(client)["match_id"]
    cf = client.app.state.confirmations
    r2_enable(client, mid)
    assert cf.mode_on(mid) is True
    cf._mode[mid] = True
    r2_post(client, mid, {"type": "meta", "confirmation_mode": False})
    cf._mode[mid] = True  # fälschlich gesetzter Cache
    assert cf.link_capture(mid, "c1", {"run_id": "run1", "capture_id": "cap1"}) is False


# --- Befund 7a: Mehrdeutigkeiten haben derzeit keine Capture-Referenz des Workers ----------------------------
def r2_lock(d, evidence="kamera_zuordnung_unklar"):
    d.send(ObserveBoard(d.new_id("lk"), 50.0 + last_seq(d), BoardState.UNBEKANNT, evidence=evidence,
                        visit_id=d.view.current_visit_id))


def test_worker_ambiguity_states_honestly_that_it_has_no_capture():
    d = driver()
    d.record("T20")
    r2_lock(d)
    [item] = doc(d, [])["ambiguities"]
    assert item["capture"] is None
    assert item["capture_reason"] == "worker_ohne_capture_referenz"


def test_linked_ambiguity_has_no_missing_capture_reason():
    d = driver()
    d.record("T20")
    r2_lock(d)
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
    r2_lock(d)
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
    r2_lock(d)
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
    r2_lock(d)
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
    r2_lock(d)
    json.dumps(doc(d, []), allow_nan=False)
