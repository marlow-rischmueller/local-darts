"""PK-19a: Testmodus/Bestätigung in echtem Edge (CDP, ohne Kamera)."""
from __future__ import annotations

import json
import time

import pytest

from test_correction_browser import IDLE, TIP, client_of, mouse, settle_layout  # noqa: F401
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

RECORD_COMMANDS = """
  window.__commands = [];
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (url, init) => {
    if (init && init.method === 'POST' && String(url).endsWith('/commands')) window.__commands.push(String(url));
    return nativeFetch(url, init);
  };
"""


def start(page, server, size=(1280, 720)):
    page.cdp("Emulation.setDeviceMetricsOverride", width=size[0], height=size[1], deviceScaleFactor=1, mobile=size[0] < 600)
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=RECORD_COMMANDS)
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "pk19a-1", "visit_id": st["current_visit_id"],
        "segment": "T20", "position": TIP, "source": "MANUELL"})
    assert r["status"] == "ACCEPTED", r
    page.goto(f"{server}/?match={mid}")
    page.wait("document.querySelector('.game-marker[data-dart-id]') !== null", "Marker sichtbar")
    return mid


def confirmation(server, mid):
    return call(server, "GET", f"/api/matches/{mid}/confirmation")


def enable(page):
    page.js("(() => { const b = document.getElementById('confirm-mode'); b.checked = true; "
            "b.dispatchEvent(new Event('change', {bubbles: true})); })()")
    page.wait("!document.getElementById('confirm-body').hidden", "Bestätigungsbereich sichtbar")


def test_panel_is_off_by_default_and_hides_the_lists(page, server):
    mid = start(page, server)
    page.wait("document.getElementById('confirm-panel') !== null && document.getElementById('confirm-mode') !== null")
    assert page.js("document.getElementById('confirm-mode').checked") is False
    assert page.js("document.getElementById('confirm-body').hidden") is True
    assert page.js("document.getElementById('confirm-fields').hidden") is True
    assert confirmation(server, mid)["meta"]["confirmation_mode"] is False


def test_enable_then_confirm_dart_as_richtig(page, server):
    mid = start(page, server)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null", "Dart in der Liste")
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.querySelector('.confirm-dart.verdict-richtig') !== null", "Dart als richtig angezeigt")
    doc = confirmation(server, mid)
    assert doc["darts"][0]["verdict"] == "richtig" and doc["darts"][0]["confirmed_field"] == "T20"
    assert doc["darts"][0]["replay_truth_class"] == "bestaetigt"
    assert page.js("window.__commands.length") == 0  # die Bestätigung sendet kein Spielkommando
    assert state(server, mid)["scores"]["Anna"] == 441


def test_meta_selection_is_stored(page, server):
    mid = start(page, server)
    enable(page)
    page.js("(() => { const s = document.getElementById('confirm-throw'); s.value = 'handplatziert'; "
            "s.dispatchEvent(new Event('change', {bubbles: true})); })()")
    deadline = time.time() + 5
    while time.time() < deadline and confirmation(server, mid)["meta"]["throw_mode"] != "handplatziert":
        time.sleep(0.05)
    page.js("(() => { const m = document.getElementById('confirm-model'); m.value = 'silber'; "
            "m.dispatchEvent(new Event('change', {bubbles: true})); })()")
    deadline = time.time() + 5
    while time.time() < deadline and confirmation(server, mid)["meta"]["dart_model"] != "silber":
        time.sleep(0.05)
    meta = confirmation(server, mid)["meta"]
    assert meta == {"confirmation_mode": True, "throw_mode": "handplatziert", "dart_model": "silber"}


def test_tip_click_sets_position_without_confirming_field_or_correcting(page, server):
    mid = start(page, server)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null")
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.dartboard.tip-mode') !== null", "Spitzenmodus aktiv")
    settle_layout(page)
    point = client_of(page, [10.0, 100.0])
    mouse(page, "mouseMoved", point)
    mouse(page, "mousePressed", point, pressed=True)
    mouse(page, "mouseReleased", point)
    page.wait("document.querySelector('svg.dartboard.tip-mode') === null", "Spitzenmodus beendet")
    deadline = time.time() + 5
    while time.time() < deadline and confirmation(server, mid)["darts"][0]["tip_position_mm"] is None:
        time.sleep(0.05)
    row = confirmation(server, mid)["darts"][0]
    assert row["tip_position_mm"] is not None
    assert abs(row["tip_position_mm"][0] - 10.0) < 2.0 and abs(row["tip_position_mm"][1] - 100.0) < 2.0
    assert row["verdict"] == "offen" and row["confirmed_field"] is None
    s = state(server, mid)
    assert s["darts"][0]["corrected"] is False and s["darts"][0]["segment"] == "T20"  # keine Korrektur ausgelöst
    assert page.js("window.__commands.length") == 0
    assert page.js("document.querySelector('.tip-mark') !== null")


def test_tip_mode_escape_cancels_and_board_click_works_normally_afterwards(page, server):
    mid = start(page, server)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null")
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.dartboard.tip-mode') !== null")
    page.js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
    page.wait("document.querySelector('svg.dartboard.tip-mode') === null", "abgebrochen")
    assert confirmation(server, mid)["darts"][0]["tip_position_mm"] is None


def test_reported_ambiguity_is_listed_and_answerable(page, server):
    mid = start(page, server)
    enable(page)
    # Die Worker-Sperre selbst entsteht nur über die Live-Bridge (siehe test_confirmation_api); hier die manuelle Meldung.
    page.js("(() => { document.getElementById('confirm-report-note').value = 'Dart verdeckt'; })()")
    page.click("#confirm-report")
    page.wait("document.querySelector('.confirm-ambiguity') !== null", "Mehrdeutigkeit gelistet")
    page.click(".confirm-ambiguity [data-answer=nein]")
    page.wait("document.querySelector('.confirm-ambiguity [data-answer=nein][aria-pressed=true]') !== null", "Antwort gespeichert")
    item = confirmation(server, mid)["ambiguities"][0]
    assert item["further_dart"] == "nein" and item["source"] == "manuell" and item["note"] == "Dart verdeckt"
    assert item["dart_no"] == 2 and item["visit_no"] == 1


def test_mobile_width_has_no_horizontal_overflow(page, server):
    start(page, server, size=(390, 800))
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null")
    assert page.js("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    assert page.js("(() => { const r = document.getElementById('confirm-panel').getBoundingClientRect(); "
                   "return r.left >= 0 && r.right <= document.documentElement.clientWidth + 1; })()")
