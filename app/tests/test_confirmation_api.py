"""PK-19a: HTTP-Schnittstelle des Bestätigungsmodus, Exportdatei, Absturz-Wiederherstellung."""
from __future__ import annotations

import json
import sqlite3
from uuid import uuid4

from test_server_support import (  # noqa: F401
    SAME, FakeClock, client, clock, command, dart, get_state, make_app, make_client, new_match, ok,
)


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
    assert saved["schema"] == "localdarts.pk19a-confirmation/2"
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
