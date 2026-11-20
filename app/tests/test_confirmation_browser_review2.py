"""PK-19a Runde 2 (Review 1, Befunde 4, 9, 10) in echtem Edge: veraltete Anzeige, Lese-Schreib-Rennen, Spitzenmodus.
Die Reproduktionen folgen browser_probe.py des Reviewers."""
from __future__ import annotations

import time
from uuid import uuid4

import pytest

from test_confirmation_browser import RECORD_COMMANDS, confirmation, enable, start  # noqa: F401
from test_correction_browser import TIP, client_of, drag, settle_layout  # noqa: F401
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

HOLD_GET = """
  window.holdGet = false; window.heldCount = 0; window.delayGet = false;
  const baseFetch = window.fetch.bind(window);
  window.fetch = async (url, init) => {
    const isGet = String(url).endsWith('/confirmation') && init && init.method === 'GET';
    if (isGet && window.holdGet) { window.heldCount += 1; return new Promise(() => {}); }
    const r = await baseFetch(url, init);
    if (isGet && window.delayGet) {
      const text = await r.text();
      window.getReady = true;
      await new Promise((resolve) => { window.releaseGet = resolve; });
      return new Response(text, {status: r.status, headers: r.headers});
    }
    return r;
  };
"""


def server_post(server, mid, body):
    return call(server, "POST", f"/api/matches/{mid}/confirmation", {"annotation_id": uuid4().hex, **body})


def prepared(page, server):
    mid = start(page, server)
    page.js(HOLD_GET)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null", "Dart in der Liste")
    return mid


def test_late_get_response_never_overwrites_a_successful_write(page, server):
    """Befund 9: GET zurückhalten, POST 'Richtig' abschließen, GET freigeben: die Anzeige bleibt 'richtig'."""
    mid = prepared(page, server)
    # Runde 3: Nachgeladen wird nur bei veraltetem Stand (höhere angezeigte Spielrevision), nicht bei jedem Rendern.
    page.js("window.delayGet = true; document.getElementById('game').dataset.revision = '1000000'")
    page.wait("window.getReady === true", "GET zurückgehalten")
    page.js("window.delayGet = false")
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.querySelector('.confirm-dart.verdict-richtig') !== null", "Schreibvorgang angezeigt")
    page.js("window.releaseGet()")
    time.sleep(0.9)  # genug Zeit für die verspätete Antwort und ein Nachladen
    assert page.js("document.querySelector('.confirm-dart').className").endswith("verdict-richtig"), \
        page.js("document.querySelector('.confirm-dart').className")
    assert confirmation(server, mid)["darts"][0]["verdict"] == "richtig"


def test_stale_display_is_rejected_reloaded_and_explained(page, server):
    """Befund 4: Anzeige T20 bleibt stehen, der Server korrigiert auf S1, 'Richtig' aus der alten Anzeige wird abgelehnt."""
    mid = prepared(page, server)
    page.js("window.holdGet = true")
    rev = state(server, mid)["revision"]
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "correct_dart", "command_id": "stale-1", "dart_id": "v0001-d1", "segment": "S1", "base_revision": rev})
    assert r["status"] == "ACCEPTED", r
    page.wait("window.heldCount >= 1", "Nachladen hängt, Anzeige bleibt veraltet")
    assert "S1" not in page.js("document.querySelector('.confirm-dart').textContent")
    page.js("window.holdGet = false")
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.getElementById('confirm-msg').textContent.includes('veraltet')", "deutscher Hinweis")
    page.wait("document.querySelector('.confirm-dart').textContent.includes('S1')", "neu geladen, zeigt S1")
    assert "veraltet" in page.js("document.getElementById('confirm-msg').textContent")  # Hinweis bleibt nach dem Neuladen
    row = confirmation(server, mid)["darts"][0]
    assert row["verdict"] == "korrigiert" and row["current_field"] == "S1"
    assert row["confirmed_field"] == "S1"  # nur die Korrektur, keine Bestätigung aus der alten Anzeige
    stored = [a for a in call(server, "GET", f"/api/matches/{mid}/confirmation")["darts"] if a["verdict"] == "richtig"]
    assert stored == []


def test_tip_mode_is_fully_reset_when_the_test_mode_is_switched_off(page, server):
    """Befund 10: Spitze setzen, Testmodus ausschalten, danach geht die Zeigerfolge in die normale Korrektur."""
    mid = prepared(page, server)
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.dartboard.tip-mode') !== null", "Spitzenmodus aktiv")
    page.click("#confirm-mode")
    page.wait("document.getElementById('confirm-body').hidden", "Testmodus aus")
    assert page.js("document.querySelector('svg.dartboard.tip-mode') === null")
    assert page.js("document.getElementById('confirm-tip-hint').hidden") is True
    page.js("document.querySelector('#board-host svg.dartboard').scrollIntoView({block: 'center'})")
    settle_layout(page)
    drag(page, TIP, [0.0, -166.0])
    page.wait("window.__commands.length >= 1", "normale Korrektur gesendet")
    deadline = time.time() + 5
    while time.time() < deadline and not state(server, mid)["darts"][0]["corrected"]:
        time.sleep(0.05)
    assert state(server, mid)["darts"][0]["corrected"] is True
    assert confirmation(server, mid)["darts"][0]["tip_position_mm"] is None  # keine Spitzenangabe abgefangen


def test_tip_mode_does_not_come_back_with_a_new_game_state_while_open(page, server):
    """Befund 10: Modus wird bei offenem Spitzenmodus ausgeschaltet (anderer Client), dann kommt ein neuer Spielzustand."""
    mid = prepared(page, server)
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.dartboard.tip-mode') !== null", "Spitzenmodus aktiv")
    server_post(server, mid, {"type": "meta", "confirmation_mode": False})
    st = state(server, mid)
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "pk19a-2", "visit_id": st["current_visit_id"],
        "segment": "S5", "position": [0.0, -60.0], "source": "MANUELL"})
    assert r["status"] == "ACCEPTED", r
    page.wait("document.querySelector('svg.dartboard.tip-mode') === null", "Spitzenmodus zurückgesetzt")
    time.sleep(0.8)
    assert page.js("document.querySelector('svg.dartboard.tip-mode') === null")
    assert page.js("document.getElementById('confirm-tip-hint').hidden") is True


def test_tip_mode_ends_when_its_dart_disappears(page, server):
    """Befund 10 (Dartwechsel): Wird der Dart des offenen Spitzenmodus entfernt, endet der Modus."""
    mid = prepared(page, server)
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.dartboard.tip-mode') !== null")
    rev = state(server, mid)["revision"]
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "remove_dart", "command_id": "rm-1", "dart_id": "v0001-d1", "base_revision": rev})
    assert r["status"] == "ACCEPTED", r
    page.wait("document.querySelector('svg.dartboard.tip-mode') === null", "Spitzenmodus beendet")
