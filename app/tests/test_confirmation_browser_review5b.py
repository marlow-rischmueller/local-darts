"""PK-19a Runde 5b (Nachprüfung Runde 5, MITTEL; Invariante I-A) in echtem Edge.

Eine hängende Leseanfrage darf die Anzeige nicht bis zum Timeout veraltet lassen:
 - Nutzergetriebenes Nachladen (eigener Schreibvorgang, Ablehnung, `anzeige_veraltet`) bricht die laufende Leseanfrage
   ab und übernimmt das Tor sofort.
 - Ein Ereignis aus dem Spielzustand führt während einer hängenden Abfrage höchstens nach STALL_BOUND_S zum Nachladen.
"""
from __future__ import annotations

import time

import pytest

from test_confirmation_browser import confirmation, enable, start  # noqa: F401
from test_confirmation_browser_review4 import center, prepared, real_click  # noqa: F401
from test_confirmation_browser_review5 import SPY, count, record
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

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
