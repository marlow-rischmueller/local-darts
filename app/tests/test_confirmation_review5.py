"""PK-19a Runde 5 (Review 4, NIEDRIG 3 und 6): Export darf nie ein Spielkommando stören; Definition „danach kein Dart gebucht“."""
from __future__ import annotations

import logging

import pytest

import localdarts.server.confirmation as conf
from localdarts.game import RemoveDart
from test_confirmation_api import SAME, enable, export_file, make, post
from test_confirmation_logic import doc, driver
from test_confirmation_review3 import answer, lock
from test_server_support import dart, get_state, new_match, ok


def _boom(*args, **kwargs):
    raise ZeroDivisionError("injizierter Fehler im Export")


@pytest.fixture
def published(monkeypatch):
    """Hub-Veröffentlichungen mitschneiden (jede Nachricht der Spiel-Hub)."""
    from localdarts.server.hub import Hub

    seen: list = []
    original = Hub.publish
    monkeypatch.setattr(Hub, "publish", lambda self, mid, msg: (seen.append((mid, msg)), original(self, mid, msg))[1])
    return seen


@pytest.mark.parametrize("target", ["build_confirmation", "save_report"])
def test_export_error_never_fails_a_game_command_nor_the_publication(tmp_path, monkeypatch, published, target):
    """NIEDRIG 3 (blockprobe4.py): jede Ausnahme im Export: Kommando 200, Veröffentlichung kommt an, Stand korrekt."""
    client = make(tmp_path)
    mid = new_match(client)["match_id"]
    enable(client, mid)
    before = get_state(client, mid)["revision"]
    published.clear()
    monkeypatch.setattr(conf, target, _boom)
    r = dart(client, mid, "T20")
    assert r.status_code == 200, r.text
    answer_state = ok(r)
    assert any(m["type"] == "state" for _, m in published), "Hub-Veröffentlichung muss trotz Exportfehler erfolgen"
    state = get_state(client, mid)
    assert state["revision"] > before
    assert state["revision"] == answer_state["revision"]


def test_failed_export_is_logged_marked_stale_and_retried_at_the_next_occasion(tmp_path, monkeypatch, caplog):
    client = make(tmp_path)
    mid = new_match(client)["match_id"]
    enable(client, mid)
    confirmations = client.app.state.confirmations
    assert confirmations.stale(mid) is False
    monkeypatch.setattr(conf, "save_report", _boom)
    with caplog.at_level(logging.ERROR):
        ok(dart(client, mid, "T20"))
    assert confirmations.stale(mid) is True
    assert any("export" in rec.getMessage().lower() for rec in caplog.records), "Fehler muss protokolliert werden"
    monkeypatch.undo()
    ok(dart(client, mid, "S5"))  # nächster Anlass: Export erneut versucht
    assert confirmations.stale(mid) is False
    assert export_file(tmp_path, mid).exists()
    exported = export_file(tmp_path, mid).read_text(encoding="utf-8")
    assert "S5" in exported and '"T20"' in exported


def test_export_error_after_an_annotation_still_answers_ok_with_export_saved_false(tmp_path, monkeypatch):
    """Gleiche Klasse im Aufrufer `apply` (POST /confirmation): die Angabe ist gespeichert, Export nur markiert."""
    client = make(tmp_path)
    mid = new_match(client)["match_id"]
    monkeypatch.setattr(conf, "save_report", _boom)
    r = post(client, mid, {"type": "meta", "confirmation_mode": True})
    assert r.status_code == 200, r.text
    assert r.json()["export_saved"] is False
    assert r.json()["confirmation"]["meta"]["confirmation_mode"] is True
    assert client.app.state.confirmations.stale(mid) is True


def test_other_export_callers_swallow_everything(tmp_path, monkeypatch):
    """`link_capture` (Bridge) und `rebuild_all` (Start) werfen nie, auch nicht bei unerwarteten Fehlern."""
    client = make(tmp_path)
    mid = new_match(client)["match_id"]
    enable(client, mid)
    confirmations = client.app.state.confirmations
    monkeypatch.setattr(conf, "save_report", _boom)
    ref = {"binding": 1, "capture_id": "c1", "run_id": "r", "seq": 2, "path": "x"}
    confirmations.link_capture(mid, "cmd-1", ref)  # wirft nicht
    confirmations.rebuild_all()  # wirft nicht
    monkeypatch.setattr(conf, "build_confirmation", _boom)
    confirmations.link_capture(mid, "cmd-2", ref)
    assert confirmations.rebuild_all() == 0
    assert confirmations.save(mid) is False


# === NIEDRIG 6: „Antwort ja, danach ein Dart gebucht und wieder entfernt“ (zprobe4.py Z1) =========================
def test_answer_yes_then_a_dart_booked_and_removed_is_unknown_not_proven():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    lock(d)
    a = answer(d, doc(d, []), "ja")
    d.record("S5", position=(5.0, 103.0))
    d.send(RemoveDart(d.new_id("rm"), 120.0, "v0001-d2", d.view.revision))
    document = doc(d, [a])
    item = document["ambiguities"][0]
    assert item["further_dart_booked"] == conf.UNKNOWN, "ein später gebuchter Dart existierte: nicht belegbar"
    counts = document["counts"]
    assert counts["darts_actual"]["unbooked_confirmed"] == 0
    assert counts["darts_actual"]["value"] == conf.UNKNOWN
    assert counts["ambiguities_per_100_darts"] == conf.UNKNOWN
    assert counts["darts_actual"]["min"] == 1 and counts["darts_actual"]["max"] == 2


def test_answer_yes_with_no_later_booking_at_all_stays_proven():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    lock(d)
    a = answer(d, doc(d, []), "ja")
    item = doc(d, [a])["ambiguities"][0]
    assert item["further_dart_booked"] is False
