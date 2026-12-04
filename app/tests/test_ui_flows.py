"""PK-07: Klickabläufe im Browser (Edge headless, Steuerung per CDP). Ohne Edge: skip."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from websockets.sync.client import connect

pytestmark = pytest.mark.browser

SRC = Path(__file__).resolve().parents[1] / "src"
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def edge() -> str:
    # Sicherheitsstopp (04.12.2026): Edge mit frischem Profil ruft unter Windows LogonUser mit leerem Kennwort auf
    # (Ereignis 4625) und sperrte das Nutzerkonto. Nur nach ausdrücklicher Freigabe starten; Ersatz durch Firefox geplant.
    if os.environ.get("LOCALDARTS_ALLOW_CHROMIUM") != "1":
        pytest.skip("Edge-Start gesperrt (Windows-Kontosperre, siehe docs/DECISIONS.md E-144)")
    path = shutil.which("msedge") or next((p for p in EDGE_CANDIDATES if Path(p).is_file()), None)
    if path is None:
        pytest.skip("Edge nicht gefunden")
    return path


def start_server(data: Path) -> tuple[subprocess.Popen, str]:
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "localdarts.server", "--data-dir", str(data), "--port", str(port)],
        env={**os.environ, "PYTHONPATH": str(SRC)},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(base + "/api/health", timeout=0.5).read()
            return proc, base
        except Exception:
            if proc.poll() is not None:
                pytest.fail("Server beendet")
            time.sleep(0.1)
    proc.kill()
    pytest.fail("Server startet nicht")


def stop(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture
def server(tmp_path):
    proc, base = start_server(tmp_path / "data")
    yield base
    stop(proc)


def call(base: str, method: str, path: str, body: dict | None = None):
    req = urllib.request.Request(
        base + path, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-LocalDarts": "1"},
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


class Page:
    def __init__(self, ws) -> None:
        self.ws, self.n = ws, 0

    def cdp(self, method: str, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv(timeout=20))
            if msg.get("id") == self.n:
                assert "error" not in msg, msg
                return msg["result"]

    def js(self, expr: str):
        res = self.cdp("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        assert "exceptionDetails" not in res, res
        return res["result"].get("value")

    def wait(self, expr: str, what: str = "", timeout: float = 10.0):
        end = time.time() + timeout
        while time.time() < end:
            if self.js(expr):
                return
            time.sleep(0.05)
        pytest.fail(f"Zeitüberschreitung: {what or expr}")

    def goto(self, url: str) -> None:
        self.cdp("Page.navigate", url=url)
        self.wait("document.readyState === 'complete'", "Seite geladen")

    def click(self, selector: str) -> None:
        assert self.js(
            f"(() => {{ const e = document.querySelector({json.dumps(selector)}); "
            "if (!e || e.disabled) return false; e.click(); return true; })()"
        ), selector

    def click_text(self, selector: str, text: str) -> None:
        assert self.js(
            f"(() => {{ const e = [...document.querySelectorAll({json.dumps(selector)})]"
            f".find((x) => x.textContent.trim() === {json.dumps(text)}); "
            "if (!e || e.disabled) return false; e.click(); return true; })()"
        ), (selector, text)

    def open_game_menu(self, selector: str) -> None:
        self.click("#header-menu")
        self.wait("document.querySelector('#menu-dialog').open")
        self.click(selector)


@pytest.fixture
def page(edge, tmp_path):
    port = free_port()
    proc = subprocess.Popen(
        [edge, "--headless", "--disable-gpu", "--no-first-run", "--disable-extensions",
         f"--user-data-dir={tmp_path / 'profile'}", f"--remote-debugging-port={port}",
         "--window-size=1280,720", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        target = None
        for _ in range(100):
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{port}/json/new?about:blank", method="PUT")
                target = json.loads(urllib.request.urlopen(req, timeout=1).read())
                break
            except Exception:
                time.sleep(0.2)
        assert target, "Edge-Debugport nicht erreichbar"
        with connect(target["webSocketDebuggerUrl"], max_size=None) as ws:
            p = Page(ws)
            p.cdp("Page.enable")
            yield p
    finally:
        proc.kill()


def new_match(base: str, players=("Anna", "Ben")) -> dict:
    return call(base, "POST", "/api/matches", {"players": list(players)})


def state(base: str, mid: str) -> dict:
    return call(base, "GET", f"/api/matches/{mid}")


SLOT0 = "document.querySelector('.slot .slot-v').textContent"


def test_return_home_cancel_replacement_and_resume_on_mobile(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    start = new_match(server)
    mid = start["match_id"]
    before = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "u1-throw", "visit_id": start["current_visit_id"], "segment": "T20",
    })["state"]
    page.goto(f"{server}/alt?match={mid}")
    page.wait("!document.getElementById('game').hidden")
    assert page.js("document.getElementById('go-home').textContent") == "Zur Startseite"
    page.click("#go-home")
    page.wait("document.querySelectorAll('#resume-list button').length === 1")
    assert page.js("document.getElementById('resume-title').textContent") == "Laufendes Spiel"
    assert page.js("location.search") == ""
    page.click("#new-game")
    page.click("#start-play")
    page.wait("document.getElementById('replace-confirm').open")
    warning = page.js("document.getElementById('replace-warning').textContent")
    assert all(text in warning for text in ("Anna", "441", "Ben", "501"))
    page.click("#replace-confirm-no")
    page.wait("!document.getElementById('replace-confirm').open && !document.getElementById('start-play').disabled")
    assert state(server, mid) == before
    assert len(call(server, "GET", "/api/matches")["matches"]) == 1
    page.click("#resume-list button")
    page.wait(f"!document.getElementById('game').hidden && location.search === '?match={mid}'")
    assert state(server, mid) == before


def test_stale_resume_button_refreshes_the_list(page, server):
    old = new_match(server, ("Anna",))
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      const originalFetch = window.fetch;
      window.matchListRequests = [];
      window.fetch = (url, init) => {
        if (init?.method === 'GET' && (url === '/api/matches' || url.startsWith('/api/matches?'))) {
          window.matchListRequests.push(url);
        }
        return originalFetch(url, init);
      };
    """)
    page.goto(server + "/alt")
    page.wait("document.querySelector('.resume-btn')?.textContent.includes('Anna')")
    fresh = call(server, "POST", "/api/matches", {"players": ["Ben"], "replace_match_ids": [old["match_id"]]})
    page.click(".resume-btn")
    page.wait("document.querySelector('.resume-btn')?.textContent.includes('Ben')")
    assert page.js("window.matchListRequests") == ["/api/matches?unfinished=true"] * 2
    assert not page.js("document.getElementById('overview-msg').hidden")
    page.click(".resume-btn")
    page.wait(f"!document.getElementById('game').hidden && location.search === '?match={fresh['match_id']}'")


def test_start_game_and_enter_dart(page, server):
    page.goto(server + "/alt")
    page.click("#new-game")
    page.js("(() => { const f = document.getElementById('new'); f.p1.value = 'Anna'; f.p2.value = 'Ben'; })()")
    page.click("#new button[type=submit]")
    page.wait("!document.getElementById('game').hidden", "Spielbildschirm")
    mid = page.js("new URLSearchParams(location.search).get('match')")
    assert mid
    page.wait("document.querySelectorAll('.card').length === 2", "zwei Spielerkarten")
    page.click_text("#mult button", "Triple")
    page.click_text("#numbers button", "20")
    page.wait(f"{SLOT0} === 'T20'", "Dart angezeigt")
    page.wait("document.querySelector('.card.active .rest').textContent === '441'", "Rest 441")
    assert state(server, mid)["scores"]["Anna"] == 441


def test_correction_replaces_dart(page, server):
    st = new_match(server)
    page.goto(f"{server}/alt?match={st['match_id']}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.click_text("#numbers button", "10")
    page.wait(f"{SLOT0} === 'S10'")
    page.click(".slot[data-slot='0']")
    page.click_text("#mult button", "Double")
    page.click_text("#numbers button", "10")
    page.wait(f"{SLOT0} === 'D10'", "Korrektur")
    page.wait("document.querySelector('.slot.corrected') !== null", "als korrigiert markiert")
    s = state(server, st["match_id"])
    assert len(s["darts"]) == 1 and s["darts"][0]["segment"] == "D10" and s["scores"]["Anna"] == 481


def test_stats_block_shows_timing_and_heatmap_only_at_end(page, server):
    st = new_match(server)
    mid = st["match_id"]
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "hm-1", "visit_id": st["current_visit_id"],
        "segment": "T20", "source": "MANUELL", "position": [3.0, 50.0]})
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    assert page.js("document.getElementById('stats-block').hidden") is True
    call(server, "POST", f"/api/matches/{mid}/commands", {"type": "abort", "command_id": "hm-2"})
    page.wait("!document.getElementById('stats-block').hidden", "Statistikblock am Ende")
    page.wait("document.getElementById('stats-timing').textContent.startsWith('Spielzeit')", "Spielzeit")
    page.wait("document.querySelectorAll('#stats-heatmaps .heatmap').length === 2", "zwei Heatmaps")
    assert page.js("document.querySelectorAll('#stats-heatmaps .heat-dot').length") == 1
    assert page.js("[...document.querySelectorAll('#stats-heatmaps .board-number')].every((t) => getComputedStyle(t).display === 'none')") is True


IDLE = "document.getElementById('game').getAttribute('aria-busy') === 'false'"


def test_double_click_next_player_moves_only_once(page, server):
    st = new_match(server, ("Anna", "Ben", "Cleo"))
    mid = st["match_id"]
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 3")
    page.js("(() => { const b = document.getElementById('next'); b.click(); b.click(); })()")
    page.wait("document.querySelector('.card.active .name').textContent.startsWith('Ben')", "Ben am Wurf")
    # Push kann vor der HTTP-Antwort eintreffen: auf den wieder aktivierten Button warten.
    page.wait(f"!document.getElementById('next').disabled && {IDLE}", "Antwort abgeschlossen")
    page.js("document.getElementById('next').click()")  # Doppelklick nach schneller Antwort
    time.sleep(1.0)
    assert state(server, mid)["current_player"] == "Ben"
    assert page.js("document.querySelector('.card.active .name').textContent.startsWith('Ben')")


def test_three_quick_identical_darts_all_count(page, server):
    st = new_match(server)
    page.goto(f"{server}/alt?match={st['match_id']}")
    page.wait("document.querySelectorAll('.card').length === 2")
    for n in range(1, 4):
        page.click_text("#numbers button", "20")
        page.wait(f"[...document.querySelectorAll('.slot .slot-v')].filter((x) => x.textContent !== '-').length === {n} && {IDLE}", f"Dart {n}")
    s = state(server, st["match_id"])
    assert [d["segment"] for d in s["darts"]] == ["S20", "S20", "S20"] and s["scores"]["Anna"] == 441


def test_double_click_same_dart_in_one_tick_counts_once(page, server):
    st = new_match(server)
    page.goto(f"{server}/alt?match={st['match_id']}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.js("""(() => { const b = [...document.querySelectorAll('#numbers button')]
      .find((x) => x.textContent === '20'); b.click(); b.click(); })()""")
    page.wait(f"{SLOT0} === 'S20' && {IDLE}")
    time.sleep(0.5)
    assert len(state(server, st["match_id"])["darts"]) == 1


def test_rejected_dart_then_reload_and_continue(page, server):
    st = new_match(server)
    mid = st["match_id"]
    call(server, "POST", f"/api/matches/{mid}/commands", {"type": "set_mode", "command_id": "p1", "mode": "PAUSE"})
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.click_text("#numbers button", "20")
    page.wait(f"document.getElementById('notice').textContent.startsWith('Abgelehnt') && {IDLE}", "Ablehnung")
    assert state(server, mid)["darts"] == []
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.click("#pause")  # Beschriftung "Fortsetzen"
    page.wait("document.getElementById('banner').hidden", "Pause beendet")
    page.click_text("#numbers button", "20")
    page.wait(f"{SLOT0} === 'S20'", "Dart angenommen")
    assert [d["segment"] for d in state(server, mid)["darts"]] == ["S20"]


def test_resume_after_restart(page, tmp_path):
    data = tmp_path / "resume"
    proc, base = start_server(data)
    try:
        mid = new_match(base)["match_id"]
    finally:
        stop(proc)
    proc, base = start_server(data)
    try:
        page.goto(base + "/alt")
        page.wait("!document.getElementById('resume').hidden", "Fortsetzen-Liste")
        page.click(".resume-btn")
        page.wait("!document.getElementById('game').hidden", "Spielbildschirm nach Fortsetzen")
        page.wait(f"location.search.includes({json.dumps(mid)})")
        assert state(base, mid)["mode"] == "RECOVERY_PRUEFUNG"
        page.wait("document.getElementById('banner').dataset.kind === 'RECOVERY'", "Recovery-Banner")
    finally:
        stop(proc)


def test_visit_change_during_correction_discards_input(page, server):
    st = new_match(server)
    mid = st["match_id"]
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.click_text("#numbers button", "5")
    page.wait(f"{SLOT0} === 'S5'")
    page.click(".slot[data-slot='0']")
    page.click_text("#mult button", "Triple")
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "manual_next", "command_id": "ext-1", "visit_id": st["current_visit_id"]})
    page.wait("document.querySelector('.card.active .name').textContent.startsWith('Ben')", "Besuchswechsel")
    page.wait("!document.getElementById('notice').hidden", "Hinweis sichtbar")
    assert page.js("document.querySelector('#mult [aria-pressed=true]').textContent") == "Single"
    assert page.js("document.querySelector('.slot.selected') === null")
    page.click_text("#numbers button", "20")
    page.wait(f"{SLOT0} === 'S20'", "neuer Dart für Ben")
    s = state(server, mid)
    assert [(d["player"], d["segment"]) for d in s["darts"]] == [("Anna", "S5"), ("Ben", "S20")]


def test_orientation_change_keeps_input(page, server):
    st = new_match(server)
    page.goto(f"{server}/alt?match={st['match_id']}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.click_text("#numbers button", "7")
    page.wait(f"{SLOT0} === 'S7'")
    page.click(".slot[data-slot='0']")
    page.click_text("#mult button", "Double")
    for w, h in ((1280, 720), (720, 1280), (1280, 720)):
        page.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        page.wait(f"window.innerWidth === {w}", f"Fenster {w}x{h}")
        assert page.js("document.querySelector('.slot.selected') !== null")
        assert page.js("document.querySelector('#mult [aria-pressed=true]').textContent") == "Double"
        assert page.js("document.documentElement.scrollWidth <= window.innerWidth")
        cols = page.js("getComputedStyle(document.getElementById('game')).gridTemplateColumns.split(' ').length")
        assert cols == (2 if w > h else 1)
    page.click_text("#numbers button", "7")
    page.wait(f"{SLOT0} === 'D7'", "Korrektur nach Layoutwechsel")


def test_abort_dialog_is_modal_and_restores_focus(page, server):
    st = new_match(server)
    page.goto(f"{server}/alt?match={st['match_id']}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.open_game_menu("#abort")
    assert page.js("document.getElementById('confirm').open")
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27)
    page.wait("!document.getElementById('confirm').open", "Dialog geschlossen")
    page.wait("document.activeElement.id === 'abort'", "Fokus zurück")
    assert state(server, st["match_id"])["status"] == "LAEUFT"


HOLD = """(() => {
  const orig = window.fetch.bind(window);
  window.__pending = null;
  window.fetch = (u, i) => {
    if (i && i.method === 'POST' && String(u).endsWith('/commands')) {
      return orig(u, i).then((r) => new Promise((ok) => { window.__pending = () => ok(r); }));
    }
    return orig(u, i);
  };
})()"""


def release(page) -> None:
    page.wait("window.__pending !== null", "gehaltene Antwort")
    page.js("(() => { const f = window.__pending; window.__pending = null; f(); })()")


def test_no_second_dart_while_first_response_pending_after_push(page, server):
    st = new_match(server)
    page.goto(f"{server}/alt?match={st['match_id']}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.js(HOLD)
    page.click_text("#numbers button", "20")
    page.wait(f"{SLOT0} === 'S20'", "Push vor HTTP-Antwort")
    assert page.js("window.__pending === null") is False  # Antwort liegt noch beim Test
    page.click_text("#numbers button", "20")  # Antwort steht noch aus
    release(page)
    page.wait(IDLE)
    time.sleep(0.5)
    assert len(state(server, st["match_id"])["darts"]) == 1
    page.click_text("#numbers button", "20")  # danach sofort wieder frei
    release(page)
    page.wait("[...document.querySelectorAll('.slot .slot-v')].filter((x) => x.textContent !== '-').length === 2", "zweiter Dart")
    assert len(state(server, st["match_id"])["darts"]) == 2


def test_selection_made_before_pending_response_survives_it(page, server):
    st = new_match(server)
    mid = st["match_id"]
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.js(HOLD)
    page.click_text("#numbers button", "10")
    page.wait(f"{SLOT0} === 'S10'", "Push vor HTTP-Antwort")
    page.click(".slot[data-slot='0']")
    page.click_text("#mult button", "Double")
    release(page)
    page.wait(IDLE)
    assert page.js("document.querySelector('.slot.selected') !== null")
    assert page.js("document.querySelector('#mult [aria-pressed=true]').textContent") == "Double"
    page.click_text("#numbers button", "10")
    page.wait(f"{SLOT0} === 'D10'", "Korrektur statt zweitem Dart")
    release(page)
    page.wait(IDLE)
    s = state(server, mid)
    assert [d["segment"] for d in s["darts"]] == ["D10"]


HANG = """(() => {
  const orig = window.fetch.bind(window);
  window.__ids = [];
  window.__mode = %s;
  window.__hang = true;
  const never = (signal) => new Promise((_, rej) => signal.addEventListener(
    'abort', () => rej(new DOMException('abort', 'AbortError'))));
  window.fetch = (u, i) => {
    if (window.__hang && i && i.method === 'POST' && String(u).endsWith('/commands')) {
      window.__ids.push(JSON.parse(i.body).command_id);
      if (window.__mode === 'fetch') return never(i.signal);
      return orig(u, i).then((r) => ({ status: r.status, json: () => never(i.signal) }));
    }
    return orig(u, i);
  };
})()"""


@pytest.mark.parametrize("mode", ["fetch", "body"])
def test_hanging_request_times_out_retries_and_releases_lock(page, server, mode):
    st = new_match(server)
    mid = st["match_id"]
    page.goto(f"{server}/alt?match={mid}&request_timeout_ms=300")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.js(HANG % json.dumps(mode))
    page.click_text("#numbers button", "20")
    page.wait("!document.getElementById('notice').hidden", "Fehleranzeige nach Zeitgrenze", timeout=10)
    ids = page.js("window.__ids")
    assert len(ids) == 3 and len(set(ids)) == 1, ids
    page.js("window.__hang = false")
    page.click_text("#numbers button", "5")  # Sperre ist gelöst
    page.wait("[...document.querySelectorAll('.slot .slot-v')].filter((x) => x.textContent !== '-').length >= 1 && "
              "document.getElementById('game').getAttribute('aria-busy') === 'false'", "Antwort")
    time.sleep(0.5)
    darts = [d["segment"] for d in state(server, mid)["darts"]]
    assert darts == (["S5"] if mode == "fetch" else ["S20", "S5"])


def test_timeout_then_network_errors_stop_after_three_attempts(page, server):
    st = new_match(server)
    mid = st["match_id"]
    page.goto(f"{server}/alt?match={mid}&request_timeout_ms=300")
    page.wait("document.querySelectorAll('.card').length === 2")
    page.js("""(() => {
      const orig = window.fetch.bind(window);
      window.__ids = [];
      window.__down = true;
      window.fetch = (u, i) => {
        if (window.__down && i && i.method === 'POST' && String(u).endsWith('/commands')) {
          window.__ids.push(JSON.parse(i.body).command_id);
          if (window.__ids.length === 1) {
            return new Promise((_, rej) => i.signal.addEventListener(
              'abort', () => rej(new DOMException('abort', 'AbortError'))));
          }
          return Promise.reject(new TypeError('Failed to fetch'));
        }
        return orig(u, i);
      };
    })()""")
    page.click_text("#numbers button", "20")
    page.wait("!document.getElementById('notice').hidden", "Fehleranzeige", timeout=8)
    time.sleep(2.0)  # keine weiteren Versuche
    ids = page.js("window.__ids")
    assert len(ids) == 3 and len(set(ids)) == 1, ids
    page.js("window.__down = false")
    page.click_text("#numbers button", "5")  # Sperre ist gelöst
    page.wait(f"{SLOT0} === 'S5'", "Dart nach Fehlerzustand")
    assert [d["segment"] for d in state(server, mid)["darts"]] == ["S5"]
