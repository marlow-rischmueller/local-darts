"""PK-19a: Testmodus/Bestätigung in echtem Firefox (BiDi, ohne Kamera)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from test_correction_browser import IDLE, TIP, client_of, mouse, settle_layout  # noqa: F401
from test_ui_flows import call, server, state  # noqa: F401
from test_correction_browser import drag
from uuid import uuid4
import threading
import uvicorn
from localdarts.game import BoardState, ObserveBoard
from localdarts.server import Settings, create_app
from test_server_support import FakeClock
from test_ui_flows import free_port

pytestmark = pytest.mark.browser


@pytest.fixture
def clock(page):
    source = Path(__file__).with_name("browser_clock.js").read_text(encoding="utf-8")
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=source)
    return page


def advance(page, ms, until=None):
    predicate = f", () => ({until})" if until else ""
    reached = page.js(f"window.testClock.advance({ms}{predicate})")
    if until:
        assert reached, f"Nach {ms} ms simulierter Zeit nicht erreicht: {until}"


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
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelector('.game-marker[data-dart-id]') !== null", "Marker sichtbar")
    return mid


def confirmation(server, mid):
    return call(server, "GET", f"/api/matches/{mid}/confirmation")


def enable(page):
    if page.js("document.getElementById('game-details').hidden"):
        page.open_game_menu("#service-open")
    if not page.js("document.getElementById('confirm-panel').open"):
        page.click("#confirm-panel > summary")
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


def test_bouncer_can_be_toggled_on_a_corrected_miss(page, server):
    mid = start(page, server)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null")
    button = ".confirm-dart [data-action=bouncer]"
    assert page.js(f"!document.querySelector('{button}') || document.querySelector('{button}').hidden")
    reply = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "correct_dart", "command_id": "bouncer-correction", "dart_id": "v0001-d1",
        "segment": "MISS", "base_revision": state(server, mid)["revision"],
    })
    assert reply["status"] == "ACCEPTED"
    page.wait(f"document.querySelector('{button}:not([hidden])')?.textContent === 'Bouncer'")
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.querySelector('.confirm-dart.verdict-richtig') !== null")
    assert "1 korrigiert (gesamt)" in page.js("document.getElementById('confirm-summary').textContent")
    page.click(button)
    page.wait(f"document.querySelector('{button}[aria-pressed=true]') !== null")
    marked = confirmation(server, mid)["darts"][0]
    assert marked["bouncer"] is True and marked["confirmed_field"] == "MISS"
    page.click(button)
    page.wait(f"document.querySelector('{button}[aria-pressed=false]') !== null")
    assert confirmation(server, mid)["darts"][0]["bouncer"] is False
    assert page.js("window.__commands.length") == 0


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


# ==== aus test_confirmation_browser_review2.py ====================
# PK-19a Runde 2 (Review 1, Befunde 4, 9, 10) in echtem Firefox: veraltete Anzeige, Lese-Schreib-Rennen, Spitzenmodus.
# Die Reproduktionen folgen browser_probe.py des Reviewers.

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


def server_post_r2(server, mid, body):
    return call(server, "POST", f"/api/matches/{mid}/confirmation", {"annotation_id": uuid4().hex, **body})


def prepared_r2(page, server):
    mid = start(page, server)
    page.js(HOLD_GET)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null", "Dart in der Liste")
    return mid


def test_late_get_response_never_overwrites_a_successful_write(page, server):
    """Befund 9: GET zurückhalten, POST 'Richtig' abschließen, GET freigeben: die Anzeige bleibt 'richtig'."""
    mid = prepared_r2(page, server)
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
    mid = prepared_r2(page, server)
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
    mid = prepared_r2(page, server)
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
    mid = prepared_r2(page, server)
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.dartboard.tip-mode') !== null", "Spitzenmodus aktiv")
    server_post_r2(server, mid, {"type": "meta", "confirmation_mode": False})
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
    mid = prepared_r2(page, server)
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.dartboard.tip-mode') !== null")
    rev = state(server, mid)["revision"]
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "remove_dart", "command_id": "rm-1", "dart_id": "v0001-d1", "base_revision": rev})
    assert r["status"] == "ACCEPTED", r
    page.wait("document.querySelector('svg.dartboard.tip-mode') === null", "Spitzenmodus beendet")


# ==== aus test_confirmation_browser_review3.py ====================
# PK-19a Runde 3 (Review 2, Befund 3; Invariante I-A) in echtem Firefox.
#
# I-A: Nach jeder Ruhephase zeigt der Bestätigungsbereich einen Serverstand, der jünger ist als jede beobachtete
# Spieländerung und jeder eigene Schreibvorgang; der Spitzenmodus fängt Boardklicks nur ab, solange er sichtbar ist.
# Die ersten drei Tests sind die Gegenprobe test_independent_browser_r2.py des Reviewers (dauerhaft, mit Assertions).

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


def prepared_r3(page, server):
    mid = start(page, server)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null", "Dart in der Liste")
    time.sleep(0.5)
    return mid


def server_post_r3(server, mid, body):
    return call(server, "POST", f"/api/matches/{mid}/confirmation", {"annotation_id": uuid4().hex, **body})


# --- Gegenprobe des Reviewers (test_independent_browser_r2.py) ---------------------------------------------------
def test_game_change_during_annotation_post_is_eventually_visible(page, server):
    """Review 2, Befund 3: POST 'Richtig' zurückhalten, parallel auf S1 korrigieren, POST freigeben."""
    mid = prepared_r3(page, server)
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
    prepared_r3(page, server)
    page.js("document.getElementById('confirm-panel').open = true")
    page.click(".confirm-dart [data-action=tip]")
    page.wait("document.querySelector('svg.tip-mode') !== null", "Spitzenmodus aktiv")
    page.js("document.getElementById('confirm-panel').open = false")
    page.wait("document.querySelector('svg.tip-mode') === null", "Spitzenmodus endet mit dem Zuklappen")


def test_original_browser_layout_and_fixed_cases(page, server):
    mid = prepared_r3(page, server)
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
    mid = prepared_r3(page, server)
    server_post_r3(server, mid, {"type": "meta", "confirmation_mode": False})
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.getElementById('confirm-msg').textContent.includes('ausgeschaltet')", "Hinweis")
    page.wait("document.getElementById('confirm-body').hidden && !document.getElementById('confirm-mode').checked",
              "Serverstand (Modus aus) nachgeladen")
    assert "ausgeschaltet" in page.js("document.getElementById('confirm-msg').textContent")


def test_lost_response_of_a_committed_write_is_reloaded(page, server):
    """Der Server speichert, die Antwort geht verloren (Netzfehler): die Anzeige darf nicht 'offen' behalten."""
    mid = prepared_r3(page, server)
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
    server_post_r3(server, mid, {"type": "meta", "confirmation_mode": True})
    st = state(server, mid)
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "elsewhere-2", "visit_id": st["current_visit_id"],
        "segment": "S5", "position": [0.0, -60.0], "source": "MANUELL"})
    assert r["status"] == "ACCEPTED", r
    page.wait("!document.getElementById('confirm-body').hidden && document.getElementById('confirm-mode').checked",
              "Testmodus des anderen Geräts sichtbar")
    page.wait("document.querySelectorAll('.confirm-dart').length === 2", "beide Darts gelistet")


def test_held_write_of_the_previous_match_never_replaces_the_new_match(clock, server):
    """Spielwechsel in derselben Seite (history.replaceState wie app.js) während eine Angabe läuft."""
    page = clock
    mid = prepared_r3(page, server)
    # U1/E-89: ein zweites Spiel ersetzt das laufende nur mit ausdrücklicher Bestätigung.
    other = call(server, "POST", "/api/matches", {"players": ["Cora", "Dirk"], "replace_match_ids": [mid]})
    oid = other["match_id"]
    r = call(server, "POST", f"/api/matches/{oid}/commands", {
        "type": "record_dart", "command_id": "other-1", "visit_id": other["current_visit_id"],
        "segment": "S5", "position": [0.0, -60.0], "source": "MANUELL"})
    assert r["status"] == "ACCEPTED", r
    server_post_r3(server, oid, {"type": "meta", "confirmation_mode": True})
    page.js(HOLD_POST)
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("window.postReady", "POST für das erste Spiel zurückgehalten")
    page.js(f"window.testClock.pause(); history.replaceState(null, '', '?match={oid}')")
    advance(page, 1500)  # Sekundentakt erkennt den Wechsel
    page.js("window.testClock.resume(); window.releasePost()")
    page.wait("document.querySelector('.confirm-dart') !== null"
              " && document.querySelector('.confirm-dart').textContent.includes('S5')", "zweites Spiel angezeigt")
    time.sleep(0.8)
    text = page.js("document.getElementById('confirm-darts').textContent")
    assert "S5" in text and "T20" not in text, text
    assert confirmation(server, mid)["darts"][0]["verdict"] == "richtig"  # die Angabe ging an das gemeinte Spiel
    assert confirmation(server, oid)["darts"][0]["verdict"] == "offen"
    print(json.dumps({"probe": "match_switch", "ui": text}, ensure_ascii=False))


# ==== aus test_confirmation_browser_review4.py ====================
# PK-19a Runde 4 (Review 3, Befunde 1 und 3, NIEDRIG 3; Invariante I-A) in echtem Firefox.
#
# I-A, erweitert: (a) Neu zeichnen ersetzt nie Knoten, auf denen gerade gezeigt, getippt oder fokussiert wird; eine
# begonnene Eingabe geht nie verloren. (b) Jede Änderung des Bestätigungsdokuments erreicht die Anzeige, auch ohne
# Revisionssprung des Spiels (Dokumentversion vom Server). (c) Ein Hinweis bleibt stehen, bis der Nutzer handelt.
# Die Gegenproben des Reviewers (.local/pk19a-review3/test_r3_browser.py) sind hier dauerhaft.

def center(page, selector):
    return page.js(f"(() => {{ const r = document.querySelector({json.dumps(selector)}).getBoundingClientRect();"
                   " return [r.left + r.width / 2, r.top + r.height / 2]; })()")


def real_click(page, point):
    mouse(page, "mouseMoved", point)
    mouse(page, "mousePressed", point, pressed=True)
    mouse(page, "mouseReleased", point)


def prepared(page, server):
    mid = start(page, server)
    enable(page)
    page.wait("document.querySelector('.confirm-dart') !== null", "Dart in der Liste")
    time.sleep(0.5)
    page.js("document.getElementById('confirm-panel').open = true")
    return mid


def type_model(page, text="silber"):
    page.js("document.getElementById('confirm-model').scrollIntoView({block: 'center'})")
    time.sleep(0.2)
    real_click(page, center(page, "#confirm-model"))
    page.cdp("Input.insertText", text=text)
    time.sleep(0.1)


# --- Befund 1: Klick nach Eingabe ins Modellfeld (test_r3_browser.py) ---------------------------------------------
@pytest.mark.parametrize("action, expected", [("richtig", "richtig"), ("unklar", "unklar")])
def test_model_typed_then_verdict_clicked_directly(page, server, action, expected):
    """Reviewer: Modell tippen, direkt „Richtig“ klicken. Vorher: Modell gespeichert, Urteil blieb offen, lautlos."""
    mid = prepared(page, server)
    type_model(page)
    selector = f".confirm-dart [data-action={action}]"
    page.js(f"document.querySelector({json.dumps(selector)}).scrollIntoView({{block: 'center'}})")
    time.sleep(0.2)
    real_click(page, center(page, selector))
    page.wait(f"document.querySelector('.confirm-dart.verdict-{expected}') !== null", "Urteil angezeigt")
    time.sleep(0.5)
    document = confirmation(server, mid)
    assert document["meta"]["dart_model"] == "silber"
    assert document["darts"][0]["verdict"] == expected


def test_model_typed_then_tip_button_clicked_directly(page, server):
    prepared(page, server)
    type_model(page)
    page.js("document.querySelector('.confirm-dart [data-action=tip]').scrollIntoView({block: 'center'})")
    time.sleep(0.2)
    real_click(page, center(page, ".confirm-dart [data-action=tip]"))
    page.wait("document.querySelector('svg.tip-mode') !== null", "Spitzenmodus aktiv")


def test_model_typed_then_mode_checkbox_clicked_directly(page, server):
    mid = prepared(page, server)
    type_model(page)
    real_click(page, center(page, "#confirm-mode"))
    page.wait("document.getElementById('confirm-body').hidden", "Testmodus aus")
    time.sleep(0.5)
    document = confirmation(server, mid)
    assert document["meta"]["dart_model"] == "silber" and document["meta"]["confirmation_mode"] is False


def test_keyboard_focus_stays_on_the_button_after_an_answer(page, server):
    """Gleiche Fehlerklasse (Fokus): Vorher ersetzte jedes Neuzeichnen die Schaltflächen, der Fokus fiel nach der
    Antwort per Tastatur auf <body>. Die Antwortknöpfe einer Mehrdeutigkeit bleiben nach der Antwort bedienbar."""
    mid = prepared(page, server)
    out = call(server, "POST", f"/api/matches/{mid}/confirmation", {
        "annotation_id": "report-1", "type": "ambiguity_report", "note": None})
    assert out["status"] == "ACCEPTED", out
    # Zu- und Aufklappen lädt nach (auch im alten Stand), damit dieser Test nur den Fokus prüft.
    page.js("document.getElementById('confirm-panel').open = false")
    time.sleep(0.3)
    page.js("document.getElementById('confirm-panel').open = true")
    page.wait("document.querySelector('#confirm-ambiguities li [data-answer=ja]') !== null", "Mehrdeutigkeit gelistet")
    page.js("window.answerButton = document.querySelector('#confirm-ambiguities li [data-answer=ja]');"
            "window.answerButton.scrollIntoView({block: 'center'}); window.answerButton.focus()")
    assert page.js("document.activeElement === window.answerButton")
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13,
             nativeVirtualKeyCode=13, text="\r")
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13,
             nativeVirtualKeyCode=13)
    page.wait("document.querySelector('#confirm-ambiguities li [data-answer=ja]')"
              ".getAttribute('aria-pressed') === 'true'", "Antwort ja angezeigt")
    time.sleep(0.5)
    assert confirmation(server, mid)["ambiguities"][0]["further_dart"] == "ja"
    assert page.js("document.activeElement === window.answerButton && document.body.contains(window.answerButton)")


# --- NIEDRIG 3: Hinweis bleibt stehen -----------------------------------------------------------------------------
def test_failure_notice_survives_a_later_automatic_reload(page, server):
    mid = prepared(page, server)
    page.js("""
      const failFetch = window.fetch.bind(window);
      window.failPost = true;
      window.fetch = async (url, init) => {
        if (window.failPost && String(url).endsWith('/confirmation') && init?.method === 'POST') {
          window.failPost = false;
          return new Response('{}', {status: 500, headers: {'Content-Type': 'application/json'}});
        }
        return failFetch(url, init);
      };""")
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.getElementById('confirm-msg').textContent.includes('nicht gespeichert')", "Hinweis")
    st = state(server, mid)
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "later-2", "visit_id": st["current_visit_id"],
        "segment": "S5", "position": [0.0, -60.0], "source": "MANUELL"})
    assert r["status"] == "ACCEPTED", r
    page.wait("document.querySelectorAll('.confirm-dart').length === 2", "automatisch nachgeladen")
    time.sleep(1.5)
    assert "nicht gespeichert" in page.js("document.getElementById('confirm-msg').textContent")
    assert page.js("!document.getElementById('confirm-msg').hidden")


# --- Befund 3: Mehrdeutigkeit ohne Revisionssprung ----------------------------------------------------------------
@pytest.fixture
def inproc(tmp_path):
    """Server im selben Prozess, damit der Test eine Workermeldung wie die Live-Bridge einspeisen kann."""
    port = free_port()
    app = create_app(Settings(data_dir=tmp_path / "data", port=port), clock=FakeClock())
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    assert srv.started
    yield f"http://127.0.0.1:{port}", app
    srv.should_exit = True
    thread.join(5)


def test_confirmation_export_notice_reports_pending_failure_and_recovery(page, inproc, monkeypatch):
    from localdarts.server import confirmation as confirmation_module

    base, _ = inproc
    mid = prepared(page, base)
    entered, release = threading.Event(), threading.Event()
    original = confirmation_module.save_report

    def fail_once(directory, document, *, cancelled):
        if document["meta"]["dart_model"] == "disk-error":
            entered.set()
            assert release.wait(8)
            raise OSError("blockierter Bestätigungsexport")
        return original(directory, document, cancelled=cancelled)

    monkeypatch.setattr(confirmation_module, "save_report", fail_once)
    try:
        call(base, "POST", f"/api/matches/{mid}/confirmation", {
            "type": "meta", "annotation_id": "failed-export", "dart_model": "disk-error",
        })
        assert entered.wait(2)
        page.wait("document.getElementById('export-notice').textContent.includes('Bestätigungsexport steht aus')",
                  "ausstehender Export")
    finally:
        release.set()
    page.wait("document.getElementById('export-notice').textContent.includes('Bestätigungsexport nicht gespeichert')",
              "fehlgeschlagener Export")
    assert confirmation(base, mid)["meta"]["dart_model"] == "disk-error"
    call(base, "POST", f"/api/matches/{mid}/confirmation", {
        "type": "meta", "annotation_id": "recovered-export", "dart_model": "silber",
    })
    page.wait("document.getElementById('export-notice').hidden", "Exporthinweis nach erfolgreichem Export entfernt")


def test_second_ambiguity_without_board_change_is_listed(page, inproc):
    """Reviewer: zweimal ObserveBoard(UNBEKANNT, kamera_zuordnung_unklar) wie die Live-Bridge. Die Spielrevision bleibt
    gleich; vorher zeigte die Oberfläche 0 Einträge."""
    base, app = inproc
    matches = app.state.matches
    mid = prepared(page, base)
    vid = state(base, mid)["current_visit_id"]
    for n in (1, 2):
        out = matches.live_session(mid).handle(ObserveBoard(
            f"probe-obs-{n}", 1000.0 + n, BoardState.UNBEKANNT, evidence="kamera_zuordnung_unklar", visit_id=vid))
        assert out.status == "ACCEPTED", out
        matches.publish_state(mid)
        page.wait(f"document.querySelectorAll('#confirm-ambiguities li').length === {n}", f"{n} Mehrdeutigkeit(en)")
    assert len(confirmation(base, mid)["ambiguities"]) == 2


def test_answer_from_another_device_appears_without_any_game_change(page, server):
    """Gleiche Klasse: Angaben eines zweiten Geräts ändern das Dokument, aber nie das Spiel."""
    mid = prepared(page, server)
    row = confirmation(server, mid)["darts"][0]
    out = call(server, "POST", f"/api/matches/{mid}/confirmation", {
        "annotation_id": "other-device-1", "type": "dart_verdict", "dart_id": row["dart_id"], "verdict": "unklar",
        "shown_field": row["final_field"], "dart_rev": row["dart_rev"]})
    assert out["status"] == "ACCEPTED", out
    page.wait("document.querySelector('.confirm-dart.verdict-unklar') !== null", "Angabe des anderen Geräts sichtbar")


# ==== aus test_confirmation_browser_review5.py ====================
# PK-19a Runde 5 (Review 4, NIEDRIG 1, 2, 4, 5) in echtem Firefox.
#
# NIEDRIG 1: Ohne Testmodus und zugeklappt fragt der Takt nichts ab; jede Spieländerung löst höchstens einen vollen GET aus.
# NIEDRIG 2: Je Tab höchstens eine Leseanfrage gleichzeitig; Backoff bei Fehlern und Hängern.
# NIEDRIG 4: Der Fokus bleibt erhalten, wenn ein mittlerer Dart entfernt wird (sonst geht er auf den Nachbarn).
# NIEDRIG 5: Das Kästchen springt beim Ausschalten während des Schreibvorgangs nicht zurück.

SPY = """
  window.__reqs = []; window.__live = {}; window.__max = {}; window.__delay = 0; window.__mode = null;
  const spyFetch = window.fetch.bind(window);
  window.fetch = (url, init) => {
    const u = String(url);
    const post = !!(init && init.method === 'POST');
    const kind = u.endsWith('/confirmation/version') ? 'version' : u.endsWith('/confirmation') ? (post ? 'post' : 'get') : null;
    if (!kind) return spyFetch(url, init);
    window.__reqs.push([kind, Date.now()]);
    window.__live[kind] = (window.__live[kind] || 0) + 1;
    window.__max[kind] = Math.max(window.__max[kind] || 0, window.__live[kind]);
    let finished = false;
    const done = () => { if (!finished) { finished = true; window.__live[kind] -= 1; } };
    // Abbrechen gibt die Verbindung sofort frei (so verhält sich ein echtes fetch).
    if (init && init.signal) init.signal.addEventListener('abort', done);
    let result;
    if (kind !== 'post' && window.__mode === '500') {
      const response = new Response(null, {status: 500, headers: {'Content-Type': 'application/json'}});
      // Der simulierte HTTP-Fehler ist vollständig da, bevor die Uhr weiterläuft.
      response.json = async () => ({});
      result = Promise.resolve(response);
    } else if (kind !== 'post' && window.__mode === 'hang') {
      result = new Promise((res, rej) => { const s = init && init.signal;
        if (s) s.addEventListener('abort', () => rej(new DOMException('aborted', 'AbortError'))); });
    } else if (post && window.__delay) {
      result = new Promise((res) => setTimeout(res, window.__delay)).then(() => spyFetch(url, init));
    } else {
      result = spyFetch(url, init);
    }
    return result.finally(done);
  };
"""


def count(page, kind):
    return page.js(f"window.__reqs.filter((r) => r[0] === {json.dumps(kind)}).length")


def record(server, mid, n, segment="S20"):
    vid = state(server, mid)["current_visit_id"]
    out = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": f"r5-{n}-{time.time()}", "visit_id": vid,
        "segment": segment, "position": [0.0, 120.0 - n], "source": "MANUELL"})
    assert out["status"] == "ACCEPTED", out


# --- NIEDRIG 1 ----------------------------------------------------------------------------------------------------
def test_idle_is_quiet_and_each_game_change_causes_one_full_read_at_most_while_mode_off_and_closed(clock, server):
    """Dokumentiertes Verhalten (§7): Der Sekundentakt fragt ohne Testmodus und zugeklappt nichts ab; eine Spieländerung
    löst höchstens einen vollen GET aus (nötig, damit ein anderes Gerät den Modus einschalten kann, Review 3 Befund 3)."""
    page = clock
    mid = start(page, server)
    time.sleep(1.5)  # erstes Laden abwarten
    page.js(SPY)
    assert page.js("document.getElementById('confirm-panel').open") is False
    page.js("window.testClock.pause()")
    advance(page, 4000)
    assert page.js("window.__reqs.length") == 0, page.js("JSON.stringify(window.__reqs)")
    page.js("window.testClock.resume()")
    for n in (1, 2):
        record(server, mid, n)
        time.sleep(1.2)
    time.sleep(1.5)
    assert count(page, "version") == 0 and count(page, "get") <= 2, page.js("JSON.stringify(window.__reqs)")


def test_opening_the_panel_after_game_changes_shows_the_current_state(page, server):
    mid = start(page, server)
    time.sleep(1.2)
    record(server, mid, 1)
    record(server, mid, 2)
    time.sleep(1.0)
    enable(page)
    page.js("document.getElementById('confirm-panel').open = true")
    page.wait("document.querySelectorAll('.confirm-dart').length === 3", "alle drei Darts sichtbar")


# --- NIEDRIG 2 ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["500", "hang"])
def test_read_failures_back_off_and_never_run_concurrently(clock, server, mode):
    page = clock
    mid = prepared(page, server)
    time.sleep(1.5)
    page.js(SPY)
    call(server, "POST", f"/api/matches/{mid}/confirmation", {"annotation_id": "ext5", "type": "ambiguity_report"})
    page.js("window.testClock.pause()")
    page.js(f"window.__mode = '{mode}'; window.__reqs.length = 0")
    for visible, n in enumerate((11, 12), start=2):  # Änderungen lösen keine parallelen Abfragen aus
        record(server, mid, n)
        page.wait(f"document.querySelectorAll('.game-marker[data-dart-id]').length === {visible}")
        advance(page, 400)
    advance(page, 11200)  # zusammen mit den zwei 400-ms-Schritten: volle 12 s
    gets, versions = count(page, "get"), count(page, "version")
    assert page.js("window.__max.get || 0") <= 1 and page.js("window.__max.version || 0") <= 1
    assert gets + versions <= 8, (mode, gets, versions)  # vorher 12 + 12 in 12 s
    # Nach Erfolg: zurück auf den Takt von 1 s, die Anzeige holt den Stand nach.
    page.js("window.__mode = null; window.testClock.resume()")
    page.wait("document.querySelector('#confirm-ambiguities li') !== null", "Stand nach Erholung sichtbar", 25)
    page.js("window.__reqs.length = 0")
    time.sleep(5)
    assert 4 <= count(page, "version") <= 6, page.js("JSON.stringify(window.__reqs)")


# --- NIEDRIG 4 ----------------------------------------------------------------------------------------------------
def test_focus_survives_removal_of_a_middle_dart(page, server):
    mid = start(page, server)
    record(server, mid, 1, "S5")
    record(server, mid, 2, "S1")
    enable(page)
    page.js("document.getElementById('confirm-panel').open = true")
    page.wait("document.querySelectorAll('.confirm-dart').length === 3", "3 Darts")
    time.sleep(1.0)
    page.js("window.fb = document.querySelector('.confirm-dart[data-dart-id=\"v0001-d1\"] [data-action=unklar]');"
            "window.fb.focus()")
    assert page.js("document.activeElement === window.fb")
    out = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "remove_dart", "command_id": "rm-d2", "dart_id": "v0001-d2",
        "base_revision": state(server, mid)["revision"]})
    assert out["status"] == "ACCEPTED", out
    page.wait("document.querySelectorAll('.confirm-dart').length === 2", "Dart entfernt")
    assert page.js("document.activeElement === window.fb && document.body.contains(window.fb)")


def test_focus_moves_to_the_neighbour_when_the_focused_dart_itself_is_removed(page, server):
    mid = start(page, server)
    record(server, mid, 1, "S5")
    record(server, mid, 2, "S1")
    enable(page)
    page.js("document.getElementById('confirm-panel').open = true")
    page.wait("document.querySelectorAll('.confirm-dart').length === 3", "3 Darts")
    time.sleep(1.0)
    page.js("document.querySelector('.confirm-dart[data-dart-id=\"v0001-d2\"] [data-action=unklar]').focus()")
    out = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "remove_dart", "command_id": "rm-d2b", "dart_id": "v0001-d2",
        "base_revision": state(server, mid)["revision"]})
    assert out["status"] == "ACCEPTED", out
    page.wait("document.querySelectorAll('.confirm-dart').length === 2", "Dart entfernt")
    assert page.js("document.activeElement.closest('.confirm-dart') !== null"
                   " && document.activeElement.dataset.action === 'unklar'"), page.js("document.activeElement.outerHTML")


# --- NIEDRIG 5 ----------------------------------------------------------------------------------------------------
def test_checkbox_does_not_flip_back_while_the_switch_off_is_being_written(clock, server):
    page = clock
    mid = prepared(page, server)
    time.sleep(1.0)
    page.js(SPY)
    page.js("window.__delay = 1200")
    page.js("document.getElementById('confirm-mode').scrollIntoView({block: 'center'})")
    time.sleep(0.2)
    page.js("window.testClock.pause()")
    real_click(page, center(page, "#confirm-mode"))
    samples = []
    for _ in range(6):
        advance(page, 150)
        samples.append(page.js("document.getElementById('confirm-mode').checked"))
    assert samples == [False] * 6, samples
    advance(page, 300)
    page.js("window.testClock.resume()")
    page.wait("document.getElementById('confirm-body').hidden", "Testmodus aus")
    time.sleep(0.5)
    assert page.js("document.getElementById('confirm-mode').checked") is False
    assert confirmation(server, mid)["meta"]["confirmation_mode"] is False


# ==== aus test_confirmation_browser_review5b.py ====================
# PK-19a Runde 5b (Nachprüfung Runde 5, MITTEL; Invariante I-A) in echtem Firefox.
#
# Eine hängende Leseanfrage darf die Anzeige nicht bis zum Timeout veraltet lassen:
#  - Nutzergetriebenes Nachladen (eigener Schreibvorgang, Ablehnung, `anzeige_veraltet`) bricht die laufende Leseanfrage
#    ab und übernimmt das Tor sofort.
#  - Ein Ereignis aus dem Spielzustand führt während einer hängenden Abfrage höchstens nach STALL_BOUND_S zum Nachladen.

STALL_BOUND_S = 3.5  # obere Schranke: Spieländerung bis angezeigtes Nachladen bei hängender Leseanfrage

# 'hang' beachtet das Abbrechen (echtes fetch), 'hang-ignore' ignoriert es (Fehlerfall im Fetch selbst).
SPY2 = (SPY.replace("window.__mode === 'hang'", "(window.__mode === 'hang' || window.__mode === 'hang-ignore')")
        .replace("if (s) s.addEventListener", "if (s && window.__mode === 'hang') s.addEventListener"))


@pytest.mark.parametrize("honour_abort", [True, False])
def test_game_change_during_a_hanging_read_reaches_the_display_within_the_bound(page, server, honour_abort):
    mid = prepared(page, server)
    time.sleep(1.5)
    page.js(SPY2)
    page.js(f"window.__mode = {'`hang`' if honour_abort else '`hang-ignore`'}")
    page.wait("(window.__live.version || 0) + (window.__live.get || 0) >= 1", "eine Leseanfrage hängt", 5)
    page.js("window.__mode = null")
    started = time.time()
    record(server, mid, 1)
    page.wait("document.querySelectorAll('.confirm-dart').length === 2", "zweiter Dart angezeigt", 15)
    took = time.time() - started
    assert took <= STALL_BOUND_S, f"Anzeige erst nach {took:.1f} s aktuell (Schranke {STALL_BOUND_S} s)"


def test_stale_rejection_reloads_at_once_although_a_read_hangs(page, server):
    """Wie `test_stale_display_is_rejected_reloaded_and_explained`, aber mit hängender Leseanfrage, die das Abbrechen
    beachtet (Ablehnung `anzeige_veraltet` löst ein nutzergetriebenes Nachladen aus, das die hängende Anfrage ablöst)."""
    mid = prepared(page, server)
    time.sleep(1.5)
    page.js(SPY2)
    rev = state(server, mid)["revision"]
    page.js("window.__mode = 'hang'")
    page.wait("(window.__live.version || 0) + (window.__live.get || 0) >= 1", "eine Leseanfrage hängt", 5)
    page.js("window.__mode = null")
    out = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "correct_dart", "command_id": "stale-5b", "dart_id": "v0001-d1", "segment": "S1", "base_revision": rev})
    assert out["status"] == "ACCEPTED", out
    assert "S1" not in page.js("document.querySelector('.confirm-dart').textContent")
    started = time.time()
    page.click(".confirm-dart [data-action=richtig]")
    page.wait("document.getElementById('confirm-msg').textContent.includes('veraltet')", "deutscher Hinweis", 5)
    page.wait("document.querySelector('.confirm-dart').textContent.includes('S1')", "neu geladen, zeigt S1", 10)
    took = time.time() - started
    assert took <= 2.5, f"Nachladen erst nach {took:.1f} s"
    assert "veraltet" in page.js("document.getElementById('confirm-msg').textContent")
    assert confirmation(server, mid)["darts"][0]["verdict"] == "korrigiert"


# ==== aus test_confirmation_browser_review6.py ====================
# PK-19a Runde 6: Ereignisse umgehen Lesebackoff; nur der Takt wartet (I-A).

BOUND_S = 3.5


def backoff_then_hang(page):
    time.sleep(1.5)
    page.js(SPY)
    page.js("window.testClock.pause(); window.__mode = '500'")
    advance(page, 20000, "window.__reqs.filter(x => x[0] === 'version').length >= 3")
    assert page.js("window.__reqs.filter(x => x[0] === 'version').length") == 3
    page.js("window.__mode = 'hang'")
    advance(page, 15000, "(window.__live.version || 0) + (window.__live.get || 0) === 1")
    page.js("window.__mode = null; window.testClock.resume()")


def within_bound(page, started, expression, label):
    page.wait(expression, label, 20)
    took = time.monotonic() - started
    print(f"{label}: {took:.3f} s", flush=True)
    assert took <= BOUND_S, f"{label} erst nach {took:.3f} s (Schranke {BOUND_S} s)"
    assert page.js("(window.__max.version || 0) <= 1 && (window.__max.get || 0) <= 1")


def test_game_change_same_revision_hang_after_backoff(clock, inproc):
    """Unabhängige Reviewer-Probe aus Nachprüfung 5b, gleiche Schranke."""
    page = clock
    base, app = inproc
    mid = prepared(page, base)
    matches = app.state.matches
    vid = matches.live_session(mid).state().current_visit_id

    def observe(n):
        result = matches.live_session(mid).handle(ObserveBoard(
            f"review-obs-{n}", 1000 + n, BoardState.UNBEKANNT,
            evidence="kamera_zuordnung_unklar", visit_id=vid))
        assert result.status == "ACCEPTED"
        matches.publish_state(mid)

    observe(1)
    page.wait("document.querySelectorAll('#confirm-ambiguities li').length === 1")
    revision = state(base, mid)["revision"]
    backoff_then_hang(page)
    started = time.monotonic()
    observe(2)
    assert state(base, mid)["revision"] == revision
    within_bound(page, started, "document.querySelectorAll('#confirm-ambiguities li').length === 2",
                 "Spieländerung ohne Revisionssprung")


def test_game_change_new_revision_hang_after_backoff(clock, server):
    page = clock
    mid = prepared(page, server)
    backoff_then_hang(page)
    started = time.monotonic()
    record(server, mid, 1)
    within_bound(page, started, "document.querySelectorAll('.confirm-dart').length === 2",
                 "Spieländerung mit Revisionssprung")


def test_stale_rejection_hang_after_backoff(clock, server):
    page = clock
    mid = prepared(page, server)
    backoff_then_hang(page)
    out = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "correct_dart", "command_id": "r6-stale", "dart_id": "v0001-d1",
        "segment": "S1", "base_revision": state(server, mid)["revision"]})
    assert out["status"] == "ACCEPTED", out
    assert "S1" not in page.js("document.querySelector('.confirm-dart').textContent")
    started = time.monotonic()
    page.click(".confirm-dart [data-action=richtig]")
    within_bound(page, started,
                 "document.querySelector('.confirm-dart').textContent.includes('S1') && "
                 "document.getElementById('confirm-msg').textContent.includes('veraltet')", "Ablehnung")
    assert confirmation(server, mid)["darts"][0]["verdict"] == "korrigiert"


@pytest.mark.parametrize("event", ["write", "open", "mode_on"])
def test_user_event_hang_after_backoff(clock, server, event):
    page = clock
    mid = prepared(page, server)
    if event == "mode_on":
        page.click("#confirm-mode")
        page.wait("document.getElementById('confirm-body').hidden")
    if event == "open":
        page.js("document.getElementById('confirm-panel').open = false")
    backoff_then_hang(page)
    # Änderung eines anderen Geräts ohne Spielereignis; der jeweilige Nutzerpfad muss sie laden.
    change = ({"type": "meta", "dart_model": "r6-external"} if event == "mode_on"
              else {"type": "ambiguity_report"})
    out = call(server, "POST", f"/api/matches/{mid}/confirmation", {
        "annotation_id": "r6-external", **change})
    assert out["status"] == "ACCEPTED"
    if event in ("write", "mode_on"):
        # Erfolg ohne Dokument erzwingt das geschuldete Nachladen nach eigenem Schreiben.
        page.js("""const r6Fetch = window.fetch.bind(window);
          window.fetch = async (url, init) => {
            const r = await r6Fetch(url, init);
            if (String(url).endsWith('/confirmation') && init?.method === 'POST' && r.status === 200)
              return new Response(JSON.stringify({status: 'ACCEPTED', confirmation: null, export_saved: false}),
                {status: 200, headers: {'Content-Type': 'application/json'}});
            return r;
          };""")
    started = time.monotonic()
    if event == "open":
        page.js("document.getElementById('confirm-panel').open = true")
    elif event == "mode_on":
        page.click("#confirm-mode")
    else:
        page.click(".confirm-dart [data-action=richtig]")
    changed = ("document.getElementById('confirm-model').value === 'r6-external'" if event == "mode_on"
               else "document.querySelectorAll('#confirm-ambiguities li').length === 1")
    within_bound(page, started, changed + " && !document.getElementById('confirm-body').hidden", event)
    if event == "write":
        assert confirmation(server, mid)["darts"][0]["verdict"] == "richtig"


def test_periodic_500_keeps_backoff_in_twelve_seconds(clock, server):
    page = clock
    prepared(page, server)
    time.sleep(1.5)
    page.js(SPY)
    page.js("window.testClock.pause(); window.__mode = '500'")
    advance(page, 12000)
    reads = page.js("window.__reqs.filter(x => x[0] === 'version' || x[0] === 'get')")
    print(f"Periodischer Takt, 12 s HTTP 500: {len(reads)} Anfragen", flush=True)
    assert 3 <= len(reads) <= 6, reads


# ==== aus test_confirmation_browser_review7.py ====================
# Review-6-Serverdruckprobe, auf 12 s gekürzt; busy bleibt ein stiller Lesefehler.

def test_hanging_version_cannot_starve_game_commands(page, inproc, monkeypatch):
    base, app = inproc
    mid = prepared(page, base)
    time.sleep(1.5)
    service, release, guard = app.state.confirmations, threading.Event(), threading.Lock()
    original = service.version
    counts = {"active": 0, "max": 0, "starts": 0}

    def hang(match_id):
        with guard:
            counts["starts"] += 1
            counts["active"] += 1
            counts["max"] = max(counts["max"], counts["active"])
        try:
            assert release.wait(20)
            return original(match_id)
        finally:
            with guard:
                counts["active"] -= 1

    monkeypatch.setattr(service, "version", hang)
    # Wie die Reviewer-Probe: echtes fetch, Abbruch im Browser und Neuzeichnen gleicher Revision alle 5 ms.
    page.js("""window.r7 = {busy: 0, active: 0, max: 0};
      const originalFetch = window.fetch.bind(window);
      window.fetch = (url, init) => {
        if (!String(url).includes('/confirmation') || init?.method === 'POST') return originalFetch(url, init);
        const s = window.r7; s.active++; s.max = Math.max(s.max, s.active);
        let finished = false;
        const end = () => { if (!finished) { finished = true; s.active--; } };
        init.signal.addEventListener('abort', end);
        return originalFetch(url, init).then(r => { if (r.status === 503) s.busy++; return r; }).finally(end);
      };
      window.eventTimer = setInterval(() => {
        const g = document.getElementById('game'); g.dataset.revision = g.dataset.revision;
      }, 5);""")
    try:
        time.sleep(12)
        page.js("clearInterval(window.eventTimer)")
        started = time.monotonic()
        view = state(base, mid)
        view_time = time.monotonic() - started
        started = time.monotonic()
        result = call(base, "POST", f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": "r7-under-load", "visit_id": view["current_visit_id"],
            "segment": "S1", "position": [0, 100], "source": "MANUELL"})
        command_time = time.monotonic() - started
        with guard:
            measured = dict(counts)
        print("12 s Serverdruck", measured, "view/command seconds", view_time, command_time,
              "browser", page.js("window.r7"), flush=True)
        assert result["status"] == "ACCEPTED" and command_time < 1
        assert view_time < 1
        assert measured["max"] == 2
        assert page.js("window.r7.max") == 1
        assert page.js("window.r7.busy") > 0
    finally:
        page.js("clearInterval(window.eventTimer)")
        release.set()
    page.wait("document.querySelectorAll('.confirm-dart').length === 2", "nach Freigabe aktuell", 15)


@pytest.mark.parametrize("read_path", ["version", "document"])
def test_busy_then_success_is_quiet_and_recovers(clock, server, read_path):
    page = clock
    prepared(page, server)
    time.sleep(1.5)
    page.js("""window.r7busy = 0; window.r7success = 0; window.r7badMessage = false;
      new MutationObserver(() => {
        if (document.getElementById('confirm-msg').textContent.includes('nicht lesbar')) window.r7badMessage = true;
      }).observe(document.getElementById('confirm-msg'), {childList: true, subtree: true});
      const busyFetch = window.fetch.bind(window);
      window.fetch = (url, init) => {
        if (String(url).includes('/confirmation') && init?.method !== 'POST') {
          if (++window.r7busy <= 3) {
            const response = new Response(null,
              {status: 503, headers: {'Retry-After': '1', 'Cache-Control': 'no-store'}});
            response.json = async () => ({status: 'busy'});
            return Promise.resolve(response);
          }
          window.r7success++;
        }
        return busyFetch(url, init);
      };""")
    if read_path == "document":
        page.js("document.getElementById('confirm-panel').open = false")
        time.sleep(0.1)
        page.js("document.getElementById('confirm-panel').open = true")
    page.js("window.testClock.pause()")
    advance(page, 15000, "window.r7success > 0")
    page.js("window.testClock.resume()")
    assert page.js("window.r7badMessage") is False
