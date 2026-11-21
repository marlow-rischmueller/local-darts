"""PK-19a Runde 5b (Nachprüfung Runde 5, NIEDRIG): Fehler in der Ableitung NACH dem Commit der Angabe."""
from __future__ import annotations

import localdarts.server.confirmation as conf
from test_confirmation_api import enable, make, post
from test_server_support import new_match


def _boom(*args, **kwargs):
    raise ZeroDivisionError("injizierter Fehler in der Ableitung")


def test_derivation_error_after_the_commit_reports_the_saved_entry_not_a_500(tmp_path, monkeypatch):
    client = make(tmp_path)
    mid = new_match(client)["match_id"]
    monkeypatch.setattr(conf, "build_confirmation", _boom)
    r = post(client, mid, {"type": "meta", "confirmation_mode": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ACCEPTED"
    assert body["export_saved"] is False
    assert body["confirmation"] is None
    assert body["notice"] == "gespeichert_anzeige_wird_nachgeladen"
    monkeypatch.undo()
    assert client.get(f"/api/matches/{mid}/confirmation").json()["meta"]["confirmation_mode"] is True


def test_normal_answers_do_not_carry_a_notice(tmp_path):
    client = make(tmp_path)
    mid = new_match(client)["match_id"]
    body = enable(client, mid)
    assert body["confirmation"]["match_id"] == mid and "notice" not in body
