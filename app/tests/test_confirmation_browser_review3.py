"""PK-19a Runde 3 (Review 2, Befund 3; Invariante I-A) in echtem Edge.

I-A: Nach jeder Ruhephase zeigt der Bestätigungsbereich einen Serverstand, der jünger ist als jede beobachtete
Spieländerung und jeder eigene Schreibvorgang; der Spitzenmodus fängt Boardklicks nur ab, solange er sichtbar ist.
Die ersten drei Tests sind die Gegenprobe test_independent_browser_r2.py des Reviewers (dauerhaft, mit Assertions)."""
from __future__ import annotations

import json
import time
from uuid import uuid4

import pytest

from test_confirmation_browser import confirmation, enable, start  # noqa: F401
from test_correction_browser import TIP  # noqa: F401
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

HOLD_POST = """
window.postReady = false;
const reviewFetch = window.fetch.bind(window);
window.fetch = async (url, init) => {
  const r = await reviewFetch(url, init);
  if (String(url).endsWith('/confirmation') && init?.method === 'POST') {
    const text = await r.text();
    window.postReady = true;
    await new Promise((resolve) => { window.releasePost = resolve; });
    return new Response(text, {status: r.status, headers: r.headers});
  }
  return r;
};
"""


def prepared(page, server):
    mid = start(page, server)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null", "Dart in der Liste")
    time.sleep(0.5)
    return mid


def server_post(server, mid, body):
    return call(server, "POST", f"/api/matches/{mid}/confirmation", {"annotation_id": uuid4().hex, **body})


# --- Gegenprobe des Reviewers (test_independent_browser_r2.py) ---------------------------------------------------
def test_game_change_during_annotation_post_is_eventually_visible(page, server):
    """Review 2, Befund 3: POST 'Richtig' zurückhalten, parallel auf S1 korrigieren, POST freigeben."""
    mid = prepared(page, server)
    page.js(HOLD_POST)
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("window.postReady", "POST beim Server angekommen, Antwort zurückgehalten")
    rev = state(server, mid)["revision"]
    out = call(server, "POST", f"/api/matches/{mid}/commands", dict(
        type="correct_dart", command_id="concurrent-correct", dart_id="v0001-d1", segment="S1", base_revision=rev))
    assert out["status"] == "ACCEPTED"
    page.wait("document.querySelector('.slot').textContent.includes('S1')", "Spielanzeige zeigt S1")
    time.sleep(0.8)
    page.js("window.releasePost()")
    page.wait("document.querySelector('.confirm-dart').textContent.includes('S1')", "Bestätigungsbereich zeigt S1")
    time.sleep(0.6)
    db = confirmation(server, mid)["darts"][0]
    ui = page.js("document.querySelector('.confirm-dart').textContent")
    assert db["verdict"] == "korrigiert" and db["final_field"] == "S1"
    assert "S1" in ui and "korrigiert" in ui, ui


def test_closing_the_panel_ends_tip_mode(page, server):
    """Reviewer meldete nur: zugeklappter Bereich, Spitzenmodus blieb aktiv und fing Boardklicks unsichtbar ab."""
    prepared(page, server)
    page.js("document.getElementById('confirm-panel').open = true")
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.tip-mode') !== null", "Spitzenmodus aktiv")
    page.js("document.getElementById('confirm-panel').open = false")
    page.wait("document.querySelector('svg.tip-mode') === null", "Spitzenmodus endet mit dem Zuklappen")


def test_original_browser_layout_and_fixed_cases(page, server):
    mid = prepared(page, server)
    for w, h in [(1280, 720), (1920, 1080), (1080, 1920), (390, 800)]:
        page.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=w < 600)
        time.sleep(0.15)
        width = page.js("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        assert width is True, (w, h)
    page.js("document.getElementById('confirm-panel').open = true")
    time.sleep(0.3)
    assert page.js("document.documentElement.scrollWidth <= document.documentElement.clientWidth") is True
    page.js("window.nativeFetch = window.fetch.bind(window); window.delayGet = true;"
            "window.fetch = async function(url, init) { const r = await window.nativeFetch(url, init);"
            " if (window.delayGet && String(url).endsWith('/confirmation') && init?.method === 'GET') {"
            "  const text = await r.text(); window.getReady = true;"
            "  await new Promise((resolve) => { window.releaseGet = resolve; });"
            "  return new Response(text, {status: r.status, headers: r.headers}); } return r; }")
    # Nachladen auslösen: Der Reviewer hängte ein Element an #players; seit Runde 3 lädt nur ein veralteter Stand nach,
    # deshalb eine höhere angezeigte Spielrevision (reine Oberflächenänderung wie beim Reviewer).
    page.js("document.getElementById('game').dataset.revision = '1000000'")
    page.wait("window.getReady === true", "GET zurückgehalten")
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.querySelector('.confirm-dart.verdict-richtig') !== null")
    page.js("window.delayGet = false; window.releaseGet()")
    time.sleep(1)
    assert confirmation(server, mid)["darts"][0]["verdict"] == "richtig"
    assert page.js("document.querySelector('.confirm-dart.verdict-richtig') !== null")
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.tip-mode') !== null")
    page.click("#confirm-mode")
    page.wait("document.getElementById('confirm-body').hidden")
    assert page.js("document.querySelector('svg.tip-mode') === null")


# --- weitere Verstöße gegen I-A ----------------------------------------------------------------------------------
def test_rejected_write_reloads_and_shows_that_the_mode_is_off(page, server):
    """Ein anderes Gerät schaltet den Testmodus aus; 'Richtig' wird abgelehnt. Vorher blieb der Bereich offen."""
    mid = prepared(page, server)
    server_post(server, mid, {"type": "meta", "confirmation_mode": False})
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.getElementById('confirm-msg').textContent.includes('ausgeschaltet')", "Hinweis")
    page.wait("document.getElementById('confirm-body').hidden && !document.getElementById('confirm-mode').checked",
              "Serverstand (Modus aus) nachgeladen")
    assert "ausgeschaltet" in page.js("document.getElementById('confirm-msg').textContent")


def test_lost_response_of_a_committed_write_is_reloaded(page, server):
    """Der Server speichert, die Antwort geht verloren (Netzfehler): die Anzeige darf nicht 'offen' behalten."""
    mid = prepared(page, server)
    page.js("""
      const lossFetch = window.fetch.bind(window);
      window.fetch = async (url, init) => {
        const r = await lossFetch(url, init);
        if (String(url).endsWith('/confirmation') && init?.method === 'POST') throw new TypeError('verloren');
        return r;
      };""")
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.getElementById('confirm-msg').textContent.includes('Keine Verbindung')", "Fehlerhinweis")
    page.wait("document.querySelector('.confirm-dart.verdict-richtig') !== null", "gespeicherter Stand nachgeladen")
    assert confirmation(server, mid)["darts"][0]["verdict"] == "richtig"


def test_mode_switched_on_elsewhere_appears_with_the_next_game_change(page, server):
    """Vorher filterte die Oberfläche bei ausgeschaltetem Modus jedes Nachladen weg (TV und Handy gleichberechtigt)."""
    mid = start(page, server)
    page.wait("document.getElementById('confirm-mode') !== null")
    time.sleep(0.6)
    assert page.js("document.getElementById('confirm-body').hidden") is True
    server_post(server, mid, {"type": "meta", "confirmation_mode": True})
    st = state(server, mid)
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "elsewhere-2", "visit_id": st["current_visit_id"],
        "segment": "S5", "position": [0.0, -60.0], "source": "MANUELL"})
    assert r["status"] == "ACCEPTED", r
    page.wait("!document.getElementById('confirm-body').hidden && document.getElementById('confirm-mode').checked",
              "Testmodus des anderen Geräts sichtbar")
    page.wait("document.querySelectorAll('.confirm-dart').length === 2", "beide Darts gelistet")


def test_held_write_of_the_previous_match_never_replaces_the_new_match(page, server):
    """Spielwechsel in derselben Seite (history.replaceState wie app.js) während eine Angabe läuft."""
    mid = prepared(page, server)
    other = call(server, "POST", "/api/matches", {"players": ["Cora", "Dirk"]})
    oid = other["match_id"]
    r = call(server, "POST", f"/api/matches/{oid}/commands", {
        "type": "record_dart", "command_id": "other-1", "visit_id": other["current_visit_id"],
        "segment": "S5", "position": [0.0, -60.0], "source": "MANUELL"})
    assert r["status"] == "ACCEPTED", r
    server_post(server, oid, {"type": "meta", "confirmation_mode": True})
    page.js(HOLD_POST)
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("window.postReady", "POST für das erste Spiel zurückgehalten")
    page.js(f"history.replaceState(null, '', '?match={oid}')")
    time.sleep(1.5)  # Sekundentakt erkennt den Wechsel
    page.js("window.releasePost()")
    page.wait("document.querySelector('.confirm-dart') !== null"
              " && document.querySelector('.confirm-dart').textContent.includes('S5')", "zweites Spiel angezeigt")
    time.sleep(0.8)
    text = page.js("document.getElementById('confirm-darts').textContent")
    assert "S5" in text and "T20" not in text, text
    assert confirmation(server, mid)["darts"][0]["verdict"] == "richtig"  # die Angabe ging an das gemeinte Spiel
    assert confirmation(server, oid)["darts"][0]["verdict"] == "offen"
    print(json.dumps({"probe": "match_switch", "ui": text}, ensure_ascii=False))
