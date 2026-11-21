"""Review-6-Serverdruckprobe, auf 12 s gekürzt; busy bleibt ein stiller Lesefehler."""
from __future__ import annotations

import threading
import time

import pytest

from test_confirmation_browser_review4 import inproc, prepared  # noqa: F401
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser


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
def test_busy_then_success_is_quiet_and_recovers(page, server, read_path):
    prepared(page, server)
    time.sleep(1.5)
    page.js("""window.r7busy = 0; window.r7success = 0; window.r7badMessage = false;
      new MutationObserver(() => {
        if (document.getElementById('confirm-msg').textContent.includes('nicht lesbar')) window.r7badMessage = true;
      }).observe(document.getElementById('confirm-msg'), {childList: true, subtree: true});
      const busyFetch = window.fetch.bind(window);
      window.fetch = (url, init) => {
        if (String(url).includes('/confirmation') && init?.method !== 'POST') {
          if (++window.r7busy <= 3) return Promise.resolve(new Response('{"status":"busy"}',
            {status: 503, headers: {'Retry-After': '1', 'Cache-Control': 'no-store'}}));
          window.r7success++;
        }
        return busyFetch(url, init);
      };""")
    if read_path == "document":
        page.js("document.getElementById('confirm-panel').open = false")
        time.sleep(0.1)
        page.js("document.getElementById('confirm-panel').open = true")
    page.wait("window.r7success > 0", "Erholung nach drei busy-Antworten", 15)
    assert page.js("window.r7badMessage") is False
