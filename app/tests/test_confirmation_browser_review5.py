"""PK-19a Runde 5 (Review 4, NIEDRIG 1, 2, 4, 5) in echtem Edge.

NIEDRIG 1: Ohne Testmodus und zugeklappt fragt der Takt nichts ab; jede Spieländerung löst höchstens einen vollen GET aus.
NIEDRIG 2: Je Tab höchstens eine Leseanfrage gleichzeitig; Backoff bei Fehlern und Hängern.
NIEDRIG 4: Der Fokus bleibt erhalten, wenn ein mittlerer Dart entfernt wird (sonst geht er auf den Nachbarn).
NIEDRIG 5: Das Kästchen springt beim Ausschalten während des Schreibvorgangs nicht zurück.
"""
from __future__ import annotations

import json
import time

import pytest

from test_confirmation_browser import confirmation, enable, start  # noqa: F401
from test_confirmation_browser_review4 import center, prepared, real_click  # noqa: F401
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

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
      result = Promise.resolve(new Response('{}', {status: 500, headers: {'Content-Type': 'application/json'}}));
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
def test_idle_is_quiet_and_each_game_change_causes_one_full_read_at_most_while_mode_off_and_closed(page, server):
    """Dokumentiertes Verhalten (§7): Der Sekundentakt fragt ohne Testmodus und zugeklappt nichts ab; eine Spieländerung
    löst höchstens einen vollen GET aus (nötig, damit ein anderes Gerät den Modus einschalten kann, Review 3 Befund 3)."""
    mid = start(page, server)
    time.sleep(1.5)  # erstes Laden abwarten
    page.js(SPY)
    assert page.js("document.getElementById('confirm-panel').open") is False
    time.sleep(4)
    assert page.js("window.__reqs.length") == 0, page.js("JSON.stringify(window.__reqs)")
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
def test_read_failures_back_off_and_never_run_concurrently(page, server, mode):
    mid = prepared(page, server)
    time.sleep(1.5)
    page.js(SPY)
    call(server, "POST", f"/api/matches/{mid}/confirmation", {"annotation_id": "ext5", "type": "ambiguity_report"})
    page.js(f"window.__mode = '{mode}'; window.__reqs.length = 0")
    for n in (11, 12):  # Spieländerungen während des Fehlers lösen keine parallelen Abfragen aus
        record(server, mid, n)
        time.sleep(0.4)
    time.sleep(10.5)
    gets, versions = count(page, "get"), count(page, "version")
    assert page.js("window.__max.get || 0") <= 1 and page.js("window.__max.version || 0") <= 1
    assert gets + versions <= 8, (mode, gets, versions)  # vorher 12 + 12 in 12 s
    # Nach Erfolg: zurück auf den Takt von 1 s, die Anzeige holt den Stand nach.
    page.js("window.__mode = null")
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
def test_checkbox_does_not_flip_back_while_the_switch_off_is_being_written(page, server):
    mid = prepared(page, server)
    time.sleep(1.0)
    page.js(SPY)
    page.js("window.__delay = 1200")
    page.js("document.getElementById('confirm-mode').scrollIntoView({block: 'center'})")
    time.sleep(0.2)
    real_click(page, center(page, "#confirm-mode"))
    samples = []
    for _ in range(6):
        time.sleep(0.15)
        samples.append(page.js("document.getElementById('confirm-mode').checked"))
    assert samples == [False] * 6, samples
    page.wait("document.getElementById('confirm-body').hidden", "Testmodus aus")
    time.sleep(0.5)
    assert page.js("document.getElementById('confirm-mode').checked") is False
    assert confirmation(server, mid)["meta"]["confirmation_mode"] is False
