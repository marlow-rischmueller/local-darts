"""Feedback auf Start und im Spiel in Firefox, mit temporärem Datenstamm."""

from pathlib import Path

import pytest

from test_neu_browser import key, open_neu
from test_ui_flows import call, state

pytestmark = pytest.mark.browser


@pytest.fixture
def feedback_server(tmp_path, monkeypatch, request):
    monkeypatch.setenv("LOCALDARTS_DATA_DIR", str(tmp_path / "data-root"))
    monkeypatch.setenv("LOCALDARTS_NETWORK_BACKUP_DIR", str(tmp_path / "network-disabled"))
    return request.getfixturevalue("server_instance")[0]


def test_feedback_submission_and_game_shortcuts(page, feedback_server):
    server = feedback_server
    assert call(server, "GET", "/api/feedback") == {"entries": [], "skipped": 0}
    clock = Path(__file__).with_name("browser_clock.js").read_text(encoding="utf-8")
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=clock)
    open_neu(page, server)
    page.wait("!!document.querySelector('[data-act=feedback]')", "Feedback auf Start")
    page.click("[data-act=feedback]")
    assert page.js("document.activeElement.id") == "feedback-text"
    assert page.js("document.querySelector('#feedback-kind').value") == "wunsch"
    page.click("#feedback-send")
    page.wait("document.querySelector('#feedback-error').textContent.includes('Text eingeben')")
    page.js("document.querySelector('#feedback-text').value = 'Größere Schrift'")
    page.js("""{
      const request = window.fetch;
      window.fetch = (...args) => {
        if (args[0] !== '/api/feedback' || args[1]?.method !== 'POST') return request(...args);
        window.fetch = request;
        return Promise.resolve(new Response('{}', {status: 503}));
      };
    }""")
    page.click("#feedback-send")
    page.wait("document.querySelector('#feedback-error').textContent.includes('nicht gespeichert')")
    assert page.js("document.querySelector('#feedback-text').value") == "Größere Schrift"
    page.click("#feedback-send")
    page.wait("!document.querySelector('#feedback-dialog').open && "
              "document.querySelector('#toast').textContent === 'Danke – gespeichert'")
    assert page.js("document.activeElement.dataset.act") == "feedback"
    entry, = call(server, "GET", "/api/feedback")["entries"]
    assert entry["text"] == "Größere Schrift" and entry["context"]["page"] == "#/start"
    assert "match_id" not in entry["context"]

    match = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = match["match_id"]
    page.js(f"location.hash = '#/spiel/{mid}'")
    page.wait("!!document.querySelector('#g .player')", "Spiel geladen")
    page.js("""{
      const request = window.fetch;
      window.gameCommands = [];
      window.fetch = (...args) => {
        if (String(args[0]).endsWith('/commands') && args[1]?.method === 'POST') window.gameCommands.push(args[1].body);
        return request(...args);
      };
      window.testClock.pause();
    }""")
    key(page, "1")
    page.click("#g-menu")
    page.click("[data-g=feedback]")
    assert page.js("document.activeElement.id") == "feedback-text"
    page.js("document.querySelector('#feedback-cancel').focus()")
    key(page, "5")
    key(page, "ArrowLeft")
    page.js("window.testClock.advance(700)")
    assert page.js("window.gameCommands.length") == 0
    key(page, "Escape")
    page.wait("!document.querySelector('#feedback-dialog').open", "Escape schließt Feedback")
    assert page.js("document.activeElement.id") == "g-menu"
    assert state(server, mid)["revision"] == match["revision"]

    key(page, "5")
    page.wait("window.gameCommands.length === 1", "Spielkürzel nach Escape wieder aktiv")
    page.click("#g-menu")
    page.click("[data-g=feedback]")
    page.js("""document.querySelector('#feedback-kind').value = 'fehler';
      document.querySelector('#feedback-text').value = 'Meldung aus dem Spiel';""")
    page.click("#feedback-send")
    page.wait("!document.querySelector('#feedback-dialog').open")
    entry = call(server, "GET", "/api/feedback")["entries"][0]
    assert entry["kind"] == "fehler"
    assert entry["context"]["page"] == f"#/spiel/{mid}"
    assert entry["context"]["match_id"] == mid
