"""PK-19a Runde 6: Ereignisse umgehen Lesebackoff; nur der Takt wartet (I-A)."""
from __future__ import annotations

import time

import pytest

from localdarts.game import BoardState, ObserveBoard
from test_confirmation_browser import confirmation
from test_confirmation_browser_review4 import inproc, prepared  # noqa: F401
from test_confirmation_browser_review5 import SPY, record
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser
BOUND_S = 3.5


def backoff_then_hang(page):
    time.sleep(1.5)
    page.js(SPY)
    page.js("window.__mode = '500'")
    page.wait("window.__reqs.filter(x => x[0] === 'version').length >= 3", "3 HTTP-500-Fehler", 20)
    assert page.js("window.__reqs.filter(x => x[0] === 'version').length") == 3
    page.js("window.__mode = 'hang'")
    page.wait("(window.__live.version || 0) + (window.__live.get || 0) === 1", "Leseanfrage nach Backoff hängt", 15)
    page.js("window.__mode = null")


def within_bound(page, started, expression, label):
    page.wait(expression, label, 20)
    took = time.monotonic() - started
    print(f"{label}: {took:.3f} s", flush=True)
    assert took <= BOUND_S, f"{label} erst nach {took:.3f} s (Schranke {BOUND_S} s)"
    assert page.js("(window.__max.version || 0) <= 1 && (window.__max.get || 0) <= 1")


def test_game_change_same_revision_hang_after_backoff(page, inproc):
    """Unabhängige Reviewer-Probe aus Nachprüfung 5b, gleiche Schranke."""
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


def test_game_change_new_revision_hang_after_backoff(page, server):
    mid = prepared(page, server)
    backoff_then_hang(page)
    started = time.monotonic()
    record(server, mid, 1)
    within_bound(page, started, "document.querySelectorAll('.confirm-dart').length === 2",
                 "Spieländerung mit Revisionssprung")


def test_stale_rejection_hang_after_backoff(page, server):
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
def test_user_event_hang_after_backoff(page, server, event):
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


def test_periodic_500_keeps_backoff_in_twelve_seconds(page, server):
    prepared(page, server)
    time.sleep(1.5)
    page.js(SPY)
    page.js("window.__mode = '500'")
    time.sleep(12)
    reads = page.js("window.__reqs.filter(x => x[0] === 'version' || x[0] === 'get')")
    print(f"Periodischer Takt, 12 s HTTP 500: {len(reads)} Anfragen", flush=True)
    assert 3 <= len(reads) <= 6, reads
