"""PK-19a Runde 4 (Review 3, Befunde 1 und 3, NIEDRIG 3; Invariante I-A) in echtem Edge.

I-A, erweitert: (a) Neu zeichnen ersetzt nie Knoten, auf denen gerade gezeigt, getippt oder fokussiert wird; eine
begonnene Eingabe geht nie verloren. (b) Jede Änderung des Bestätigungsdokuments erreicht die Anzeige, auch ohne
Revisionssprung des Spiels (Dokumentversion vom Server). (c) Ein Hinweis bleibt stehen, bis der Nutzer handelt.
Die Gegenproben des Reviewers (.local/pk19a-review3/test_r3_browser.py) sind hier dauerhaft.
"""
from __future__ import annotations

import json
import threading
import time

import pytest
import uvicorn

from localdarts.game import BoardState, ObserveBoard
from localdarts.server import Settings, create_app
from test_confirmation_browser import confirmation, enable, start  # noqa: F401
from test_correction_browser import mouse
from test_server_support import FakeClock
from test_ui_flows import call, edge, free_port, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser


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
