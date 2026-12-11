"""Neue Oberfläche unter / und /neu in echtem Firefox (BiDi, ohne Kamera, manueller Betrieb)."""
from __future__ import annotations

import json
import math

import pytest

from test_ui_flows import call, server, state  # noqa: F401

pytestmark = pytest.mark.browser

# WebSocket-Instanzen merken, damit ein Test eine Live-Meldung wie vom Server einspielen kann.
HOOKS = """
  window.__errs = [];
  window.addEventListener('error', (e) => window.__errs.push(String(e.message)));
  window.addEventListener('unhandledrejection', (e) => window.__errs.push('rej ' + String(e.reason)));
  window.__sockets = [];
  const NativeWS = window.WebSocket;
  window.WebSocket = class extends NativeWS { constructor(...a) { super(...a); window.__sockets.push(this); } };
"""


def open_neu(page, server, hash_="#/start", size=(1080, 1920), *, path="/neu"):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=HOOKS)
    page.cdp("Emulation.setDeviceMetricsOverride", width=size[0], height=size[1], deviceScaleFactor=1, mobile=False)
    page.goto(f"{server}{path}{hash_}")


def no_errors(page):
    assert page.js("window.__errs") == []


def profiles(server, *names):
    return {n: call(server, "POST", "/api/profiles", {"name": n})["profile_id"] for n in names}


def key(page, k):
    named = {"ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40, "Enter": 13, "Escape": 27}
    if k in named:
        extra = {"text": "\r"} if k == "Enter" else {}
        page.cdp("Input.dispatchKeyEvent", type="keyDown", key=k, code=k, windowsVirtualKeyCode=named[k], **extra)
        page.cdp("Input.dispatchKeyEvent", type="keyUp", key=k, code=k, windowsVirtualKeyCode=named[k])
        return
    code = f"Digit{k}" if k.isdigit() else f"Key{k.upper()}"
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key=k, code=code, text=k, windowsVirtualKeyCode=ord(k.upper()))
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key=k, code=code, windowsVirtualKeyCode=ord(k.upper()))


def key_shift(page, k):
    code = {"ArrowDown": 40, "ArrowUp": 38, "ArrowLeft": 37, "ArrowRight": 39}[k]
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key=k, code=k, windowsVirtualKeyCode=code, modifiers=8)
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key=k, code=k, windowsVirtualKeyCode=code, modifiers=8)


def field_click(page, ring_mm, number):
    """Tippt auf die Mitte eines Feldes (Radius in mm, Zahl nach Boardreihenfolge)."""
    order = [20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5]
    angle = math.radians(order.index(number) * 18)
    board_click(page, round(ring_mm * math.sin(angle), 1), round(ring_mm * math.cos(angle), 1))


def board_click(page, x_mm, y_mm):
    x, y = page.js(f"""(() => {{ const r = document.querySelector('#g-board').getBoundingClientRect();
      const s = Math.min(r.width, r.height) / 480;
      return [r.left + r.width / 2 + {x_mm} * s, r.top + r.height / 2 - {y_mm} * s]; }})()""")
    for t in ("mousePressed", "mouseReleased"):
        page.cdp("Input.dispatchMouseEvent", type=t, x=x, y=y, button="left", clickCount=1)


def visit(page):
    return page.js("[...document.querySelectorAll('#g-visit .dchip')].map((c) => c.textContent.trim())")


def wait_visit(page, expected, what):
    page.wait(f"JSON.stringify([...document.querySelectorAll('#g-visit .dchip')].map((c) => c.textContent.trim())) === {json.dumps(json.dumps(expected, separators=(',', ':'), ensure_ascii=False))}", what)


def current_darts(server, mid):
    st = state(server, mid)
    return [d for d in st["darts"] if d["visit_id"] == st["current_visit_id"] and not d["removed"]]


def start_x01(page, server, legs=1, *, path="/neu"):
    ids = profiles(server, "Anna", "Ben")
    open_neu(page, server, "#/setup/x01", path=path)
    page.wait("!!document.querySelector('[data-act=add-profile]')", "Setup bereit")
    page.click(f"[data-act=add-profile][data-id='{ids['Anna']}']")
    page.wait(f"!!document.querySelector(\"[data-act=add-profile][data-id='{ids['Ben']}']\")", "Ben wählbar")
    page.click(f"[data-act=add-profile][data-id='{ids['Ben']}']")
    page.click("[data-act=opt][data-name=start_score][data-val='301']")
    if legs > 1:
        page.js("document.querySelector('#more').open = true")
        for _ in range(legs - 1):
            page.click("[data-act=step][data-name=legs_to_win_set][data-d='1']")
        page.wait(f"document.querySelector('#more summary').textContent.includes('Best of {2 * legs - 1} Legs')", "Best of im Setup")
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Spiel offen")
    return page.js("location.hash.split('/')[2]")


def test_default_ui_can_switch_to_fallback_and_back(page, server):
    page.goto(f"{server}/")
    page.wait("location.pathname === '/' && location.hash === '#/start' && !!document.querySelector('[data-mode=x01]')")
    page.click('a[href="#/system"]')
    fallback = '[data-system] a[href="/alt"]'
    page.wait(f"document.querySelector({fallback!r})?.textContent === 'Alte Oberfläche (Fallback)'")
    page.click(fallback)
    new_ui = '#overview a[href="/"]'
    page.wait(f"location.pathname === '/alt' && document.querySelector({new_ui!r})?.textContent === 'Neue Oberfläche'")
    page.click(new_ui)
    page.wait("location.pathname === '/' && location.hash === '#/start' && !!document.querySelector('[data-mode=x01]')")


@pytest.mark.parametrize("warning", [False, True])
def test_systemcheck_on_start(page, server, warning):
    checks = {key: {"tone": "ok", "text": "OK"}
              for key in ("cameras", "calibration", "storage", "backup", "database")}
    if warning:
        checks["cameras"] = {"tone": "neutral", "text": "Erkennung nicht gestartet."}
        checks["backup"] = {"tone": "warn", "text": "Sicherung ist älter als 7 Tage."}
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=HOOKS + f"""
        const realFetch = window.fetch.bind(window);
        window.fetch = (url, ...args) => url === "/api/selftest"
          ? Promise.resolve(new Response(JSON.stringify({json.dumps({"checks": checks})})))
          : realFetch(url, ...args);
    """)
    page.goto(f"{server}/")
    if warning:
        page.wait("document.querySelector('#systemcheck')?.textContent.includes('älter als 7 Tage')")
        assert page.js("document.querySelector('#systemcheck').textContent.includes('Erkennung nicht gestartet')")
        page.click('#systemcheck a[href="#/system/sicherungen"]')
        page.wait("document.querySelector('.tabs a[aria-current]')?.textContent === 'Sicherungen'")
    else:
        page.wait("document.querySelector('#systemcheck')?.textContent.trim() === 'System bereit'")
        assert not page.js("document.querySelector('#systemcheck a')")
    no_errors(page)


def test_neu_bookmark_opens_match(page, server):
    mid = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})["match_id"]
    hash_ = f"#/spiel/{mid}"
    open_neu(page, server, hash_)
    page.wait("!!document.querySelector('#g-board') && document.querySelector('main').textContent.includes('Anna')")
    assert page.js("location.pathname") == "/neu"
    assert page.js("location.hash") == hash_


def test_router_back_and_addresses(page, server):
    open_neu(page, server, "")
    page.wait("location.hash === '#/start' && !!document.querySelector('[data-category]')", "Start")
    page.click("a.tile[data-mode='x01']")
    page.wait("location.hash === '#/setup/x01' && !!document.querySelector('[data-setup=x01]')", "Setup X01")
    page.js("history.back()")
    page.wait("location.hash === '#/start' && !!document.querySelector('[data-category]')", "zurück auf Start")
    page.js("location.hash = '#/profile'")
    page.wait("!!document.querySelector('.prof')", "Profile")
    page.js("location.hash = '#/system'")
    page.wait("!!document.querySelector('.tabs')", "System")
    page.js("history.back()")
    page.wait("location.hash === '#/profile' && !!document.querySelector('.prof')", "Browser-Zurück zur vorigen Seite")
    page.js("history.forward()")
    page.wait("location.hash === '#/system' && !!document.querySelector('.tabs')", "Browser-Vorwärts")
    page.js("window.beforeReload = true; location.reload()")
    page.wait("!window.beforeReload && !!document.querySelector('.tabs')", "System nach Reload")
    page.click("[data-act=back]")
    page.wait("location.hash === '#/start' && !!document.querySelector('[data-category]')", "App-Zurück überspringt Profile")
    page.js("history.forward()")
    page.wait("location.hash === '#/profile' && !!document.querySelector('.prof')", "Browser-Vorwärts erhält den Verlauf")
    # Direkt aufgerufene Unterseite: Zurück führt zur logischen Elternseite, nicht aus der App.
    page.goto("about:blank")
    page.goto(f"{server}/neu#/system/beenden")
    page.wait("!!document.querySelector('[data-act=back]')", "System direkt")
    page.click("[data-act=back]")
    page.wait("location.hash === '#/start'", "Systemreiter führt ohne Spielherkunft zum Start")
    assert page.js("location.pathname") == "/neu"
    no_errors(page)


@pytest.mark.parametrize(("path", "parent", "ready"), [
    ("#/setup/x01", "#/start", "[data-setup]"),
    ("#/profile", "#/start", ".prof"),
    ("#/profile/fehlend", "#/profile", ".prof"),
    ("#/turnier", "#/start", "[data-turnier=liste]"),
    ("#/turnier/neu", "#/turnier", "[data-turnier=neu]"),
    ("#/turnier/fehlend", "#/turnier", ".notice"),
    ("#/sieg/fehlend", "#/start", ".notice"),
    ("#/system/service/fehlend", "#/system/service", ".tabs"),
])
def test_app_back_replaces_entry_without_parent(page, server, path, parent, ready):
    open_neu(page, server, path)
    page.wait(f"!!document.querySelector({ready!r}) && !!document.querySelector('[data-act=back]')")
    length = page.js("history.length")
    page.click("[data-act=back]")
    page.wait(f"location.hash === {parent!r}")
    assert page.js("history.length") == length
    no_errors(page)


def test_systemcheck_polls_only_while_visible_and_keeps_equal_markup(page, server):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=HOOKS + """
      const realFetch = window.fetch.bind(window);
      const realTimeout = window.setTimeout.bind(window);
      window.polls = [];
      window.setTimeout = (fn, ms, ...args) =>
        realTimeout(fn, fn.name === "poll" && ms === 5000 ? 50 : ms, ...args);
      window.setVisible = (value) => {
        Object.defineProperty(document, 'hidden', { value: !value, configurable: true });
        document.dispatchEvent(new Event('visibilitychange'));
      };
      setVisible(true);
      window.fetch = (url, init) => {
        if (url !== '/api/selftest') return realFetch(url, init);
        return new Promise((resolve, reject) => {
          const poll = { aborted: false, answer(tone) {
            const checks = Object.fromEntries(['cameras','calibration','storage','backup','database']
              .map(key => [key, { tone: key === 'backup' ? tone : 'ok', text: 'Prüfstatus' }]));
            resolve(new Response(JSON.stringify({checks})));
          }};
          polls.push(poll);
          init.signal.addEventListener('abort', () => { poll.aborted = true; reject(Error('aborted')); });
        });
      };
    """)
    page.goto(f"{server}/neu")
    page.wait("polls.length === 1")
    page.js("setVisible(true); setVisible(true)")
    assert page.js("polls.length") == 1
    page.js("polls[0].answer('ok')")
    page.wait("polls.length === 2 && !!document.querySelector('.selftest-ready')")
    page.js("window.firstCheck = document.querySelector('.selftest-ready'); polls[1].answer('ok')")
    page.wait("polls.length === 3")
    assert page.js("firstCheck === document.querySelector('.selftest-ready')")
    page.js("polls[2].answer('bad')")
    page.wait("polls.length === 4 && !!document.querySelector('.selftest[data-tone=bad]')")
    page.js("polls[3].answer('ok')")
    page.wait("polls.length === 5 && !!document.querySelector('.selftest-ready')")
    page.js("setVisible(false)")
    page.wait("polls[4].aborted")
    page.js("setVisible(true)")
    page.wait("polls.length === 6")
    page.click("[data-mode=x01]")
    page.wait("polls[5].aborted && !!document.querySelector('[data-setup]')")
    page.js("setVisible(true)")
    assert page.js("polls.length") == 6
    no_errors(page)


def test_start_page_categories_titles_only(page, server):
    """U1: Startseite nur mit Modustiteln (ohne Erklärtexte); Cricket-Varianten nicht als eigene Kacheln."""
    open_neu(page, server)
    page.wait("document.querySelectorAll('[data-category]').length >= 4", "Kategorien")
    cats = page.js("[...document.querySelectorAll('[data-category]')].map((c) => c.dataset.category)")
    assert cats[:4] == ["x01", "cricket", "training", "party"], cats
    tiles = page.js("""[...document.querySelectorAll('a.tile[data-mode]')].map((t) => ({
      mode: t.dataset.mode, href: t.getAttribute('href'), title: t.querySelector('b').textContent.trim(),
      desc: t.querySelector('.d')?.textContent.trim() ?? '' }))""")
    assert len(tiles) >= 18
    for t in tiles:
        # Turnier hat eine eigene Seite (Teil 2), alle Spielmodi führen ins Setup.
        assert t["href"] == ("#/turnier" if t["mode"] == "turnier" else f"#/setup/{t['mode']}"), t
        assert t["desc"] == "", t  # kein Erklärtext auf der Kachel
    cricket = [t for t in tiles if t["mode"].startswith("cricket")]
    assert [(t["mode"], t["title"]) for t in cricket] == [("cricket-standard", "Cricket")], cricket
    assert page.js("document.querySelectorAll('.cat > header .dim').length") == 0  # keine Kategorie-Erklärung
    # Kein großer Start-Knopf und kein „Letztes Spiel wiederholen“ auf der Startseite.
    assert page.js("[...document.querySelectorAll('button')].filter((b) => /^\\s*Spiel starten\\s*$/.test(b.textContent)).length") == 0
    assert page.js("!document.body.textContent.includes('Letztes Spiel wiederholen') && !document.querySelector('[data-act=repeat]')")
    no_errors(page)


def test_cricket_variants_are_options_in_setup(page, server):
    """U1: Cricket-Varianten werden im Cricket-Setup gewählt; Wechsel ersetzt den Verlaufseintrag."""
    open_neu(page, server)
    page.wait("!!document.querySelector('a.tile[data-mode=cricket-standard]')", "Cricket-Kachel")
    page.click("a.tile[data-mode=cricket-standard]")
    page.wait("location.hash === '#/setup/cricket-standard' && !!document.querySelector('#cricket-variants')", "Cricket-Setup")
    labels = page.js("[...document.querySelectorAll('#cricket-variants button')].map((b) => b.textContent.trim())")
    assert labels == ["Standard", "Cut-Throat", "No Score", "Tactics", "Random", "Hidden"], labels
    assert page.js("document.querySelector('#cricket-variants [aria-pressed=true]').textContent.trim()") == "Standard"
    page.click("#cricket-variants [data-id=cricket-no-score]")
    page.wait("location.hash === '#/setup/cricket-no-score' && document.querySelector('#cricket-variants [aria-pressed=true]')?.textContent.trim() === 'No Score'", "Variante")
    page.js("history.back()")
    page.wait("location.hash === '#/start'", "Zurück führt auf die Startseite, nicht zur Vorvariante")
    no_errors(page)


def test_x01_book_correct_by_click_and_keys_then_win(page, server):
    mid = start_x01(page, server, path="/")
    assert page.js("document.querySelector('#g-throw').textContent") == "Dart 1 von 3"
    board_click(page, 0, 103)  # T20
    wait_visit(page, ["T20", "–", "–"], "T20 gebucht")
    board_click(page, -30, 125)  # S5
    wait_visit(page, ["T20", "5", "–"], "S5 gebucht")
    darts = current_darts(server, mid)
    assert [d["segment"] for d in darts] == ["T20", "S5"]
    assert darts[0]["source"] == "MANUELL" and darts[0]["position"] is not None
    assert page.js("document.querySelector('#g-throw').textContent") == "Dart 3 von 3"

    # Korrektur per Klick: Dart 2 wählen, dann Feld im Board.
    page.click("#g-visit [data-g=chip][data-i='1']")
    page.wait("document.querySelector('#g-status').textContent.includes('Dart 2 ändern')", "Auswahl sichtbar")
    board_click(page, 0, 166)  # D20
    wait_visit(page, ["T20", "D20", "–"], "Korrektur per Klick")
    assert current_darts(server, mid)[1]["corrected"] is True

    # Korrektur per Tastatur (U2): ← wählt Dart, Pfeiltasten verschieben die Position fein, Lupe, Enter bestätigt.
    key(page, "ArrowLeft")
    page.wait("document.querySelector('#g-status').textContent.includes('Dart 2 ändern')", "Dart per Pfeil")
    key(page, "ArrowLeft")  # mit Auswahl verschiebt der Pfeil die Position, wählt keinen anderen Dart
    page.wait("!!document.querySelector('[data-field-sel]') && !document.querySelector('#g-loupe').hidden", "Lupe sichtbar")
    assert "Dart 2 ändern" in page.js("document.querySelector('#g-status').textContent")
    key(page, "Escape")
    page.wait("!document.querySelector('[data-field-sel]') && document.querySelector('#g-status').textContent === ''", "Esc bricht ab")
    assert page.js("document.querySelector('#g-loupe').hidden")
    assert [d["segment"] for d in current_darts(server, mid)] == ["T20", "D20"]
    origin = current_darts(server, mid)[0]["position"]
    key(page, "ArrowRight")  # wählt Dart 1 (T20 bei y = 103)
    page.wait("document.querySelector('#g-status').textContent.includes('Dart 1 ändern')", "Dart 1 per Pfeil")
    key(page, "ArrowUp")
    page.wait("document.querySelector('[data-field-sel]')?.dataset.fieldSel === 'T20'", "0,5 mm bleibt im Triple 20")
    key_shift(page, "ArrowDown")  # 103,5 - 5 = 98,5: Single 20
    page.wait("document.querySelector('[data-field-sel]')?.dataset.fieldSel === 'S20'", "S20 unter der Position")
    key(page, "Enter")
    wait_visit(page, ["20", "D20", "–"], "Korrektur per Tastatur")
    darts = current_darts(server, mid)
    assert [d["segment"] for d in darts] == ["S20", "D20"]
    assert darts[0]["corrected_position"] == pytest.approx([origin[0], origin[1] + 0.5 - 5], abs=0.011)

    # Tastatureingabe T/D/S+Zahl, B, M: dritter Dart T19.
    for ch in "T19":
        key(page, ch)
    wait_visit(page, ["20", "D20", "T19"], "T19 getippt")
    page.wait("document.querySelector('#g-status').textContent.includes('Weiter')", "Ziehen-Hinweis mit Weiter")
    page.click("#g-status [data-g=next]")
    page.wait("document.querySelector('.player[aria-current] .p-name').textContent.startsWith('Ben')", "Ben am Wurf")
    key(page, "M")
    wait_visit(page, ["Miss", "–", "–"], "Miss getippt")
    key(page, "B")
    wait_visit(page, ["Miss", "25", "–"], "B = 25")
    page.click("#g-visit [data-g=undo]")
    wait_visit(page, ["Miss", "–", "–"], "Rückgängig")
    page.click("#g-visit [data-g=next]")
    page.wait("document.querySelector('.player[aria-current] .p-name').textContent.startsWith('Anna')", "Anna am Wurf")

    # Anna: Rest 301-20-40-57 = 184 → T20 T20 … dann über API zu Ende spielen und Siegseite prüfen.
    st = state(server, mid)
    assert st["scores"]["Anna"] == 184
    for n, seg in enumerate(["T20", "T20", "T8"]):
        call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": f"w{n}",
             "visit_id": st["current_visit_id"], "segment": seg, "source": "MANUELL"})
    st = state(server, mid)
    call(server, "POST", f"/api/matches/{mid}/commands", {"type": "manual_next", "command_id": "wn1", "visit_id": st["current_visit_id"]})
    st = state(server, mid)
    for n, seg in enumerate(["S1", "S1", "S1"]):
        call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": f"b{n}",
             "visit_id": st["current_visit_id"], "segment": seg, "source": "MANUELL"})
    st = state(server, mid)
    call(server, "POST", f"/api/matches/{mid}/commands", {"type": "manual_next", "command_id": "wn2", "visit_id": st["current_visit_id"]})
    page.wait("document.querySelector('.player[aria-current] .p-name').textContent.startsWith('Anna') && document.querySelector('.player[aria-current] .p-score').textContent === '40'", "Rest 40")
    page.wait("document.querySelector('#g-co').textContent.includes('D20')", "Checkout-Vorschlag")
    board_click(page, 0, 166)  # D20 → Checkout, Bestätigung mit „Weiter“
    page.wait("!!document.querySelector('#g-status [data-g=next]')", "Weiter nach Checkout")
    shot_text = page.js("document.querySelector('#g-status').textContent")
    assert "SICHER" not in shot_text.upper()
    page.click("#g-status [data-g=next]")
    page.wait(f"location.hash === '#/sieg/{mid}' && !!document.querySelector('.win h1')", "Siegseite")
    assert page.js("document.querySelector('.win h1').textContent") == "Anna"
    assert "D20" in page.js("document.querySelector('.win .co').textContent")
    assert page.js("document.querySelectorAll('.win .kpi').length") >= 3
    assert page.js("!!document.querySelector('[data-act=rematch]')")
    # Zurück vom Sieg führt nicht in die beendete Spielansicht.
    page.js("history.back()")
    page.wait("location.hash === '#/setup/x01'", "Zurück zum Setup")
    page.js("history.forward()")
    page.wait("location.hash.startsWith('#/sieg/')", "wieder Sieg")
    page.wait("!!document.querySelector('[data-act=rematch]')", "Revanche-Knopf")
    page.click("[data-act=rematch]")
    page.wait(f"location.hash.startsWith('#/spiel/') && location.hash !== '#/spiel/{mid}' && !!document.querySelector('#g .player')", "Revanche läuft")
    first = page.js("document.querySelector('.player[aria-current] .p-name').textContent")
    assert first.startswith("Ben"), first  # Startreihenfolge rotiert
    created = page.js("location.hash")
    page.js("history.back()")
    page.wait(f"location.hash === '#/sieg/{mid}' && !!document.querySelector('[data-act=rematch]')")
    page.click("[data-act=rematch]")
    page.wait(f"location.hash === {created!r} && !!document.querySelector('#g .player')", "Dieselbe Revanche wieder geöffnet")
    assert len(call(server, "GET", "/api/matches")["matches"]) == 2
    no_errors(page)


def test_rematch_hidden_on_aborted_and_tournament_results(page, server):
    aborted = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})["match_id"]
    call(server, "POST", f"/api/matches/{aborted}/commands", {"type": "abort", "command_id": "abort"})
    page.goto(f"{server}/#/sieg/{aborted}")
    page.wait("document.querySelector('.win h1')?.textContent === 'Spiel abgebrochen'")
    assert not page.js("!!document.querySelector('[data-act=rematch]')")

    tournament = call(server, "POST", "/api/tournaments", {
        "participants": [{"guest_name": name} for name in ("Anna", "Ben", "Cleo", "Dirk")],
        "rules": {"start_score": 301},
    })
    tid = tournament["tournament_id"]
    mid = call(server, "POST", f"/api/tournaments/{tid}/start", {"pair_id": tournament["next_pairing_id"]})["match_id"]
    for i, segments in enumerate((("T20", "T20", "T20"), (), ("T20", "T11", "D14"))):
        visit_id = state(server, mid)["current_visit_id"]
        for j, segment in enumerate(segments):
            call(server, "POST", f"/api/matches/{mid}/commands", {
                "type": "record_dart", "command_id": f"dart-{i}-{j}",
                "visit_id": visit_id, "segment": segment, "source": "MANUELL",
            })
        call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "manual_next", "command_id": f"next-{i}", "visit_id": visit_id,
        })
    page.goto(f"{server}/#/sieg/{mid}")
    page.wait("document.querySelector('[data-act-link=turnier]')?.textContent === 'Zum Turnierbaum'")
    assert not page.js("!!document.querySelector('[data-act=rematch]')")


def test_best_of_legs_display(page, server):
    mid = start_x01(page, server, legs=2)
    page.wait("document.querySelector('#g-label').textContent.includes('Best of 3 Legs')", "Best of in Kopfzeile")
    assert page.js("document.querySelectorAll('#g-players [data-legs]').length") == 2
    st = state(server, mid)
    # Anna gewinnt Leg 1 per API (301 = T20 T20 T20 | T20 T7 D20).
    seq = [("Anna", ["T20", "T20", "T20"]), ("Ben", ["S1", "S1", "S1"]), ("Anna", ["T20", "T7", "D20"])]
    for i, (_, segs) in enumerate(seq):
        for n, seg in enumerate(segs):
            r = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": f"l{i}{n}",
                     "visit_id": st["current_visit_id"], "segment": seg, "source": "MANUELL"})
            st = r["state"]
        # Auch der Checkout wird mit „Weiter“ bestätigt.
        st = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "manual_next", "command_id": f"ln{i}",
                  "visit_id": st["current_visit_id"]})["state"]
    page.wait("document.querySelector('#g-players [data-player=Anna] [data-legs]')?.dataset.legs === '1'", "Leg gezählt")
    assert page.js("document.querySelector('#g-label').textContent").count("Leg 2") == 1
    assert location_is_game(page, mid)
    no_errors(page)


def location_is_game(page, mid):
    return page.js("location.hash") == f"#/spiel/{mid}"


def test_live_hint_visible_in_plain_text(page, server):
    mid = start_x01(page, server)
    page.wait("window.__sockets.some((s) => s.readyState === 1)", "WebSocket offen")
    st = state(server, mid)
    if st["mode"] != "AUTOMATIK_FREI":
        call(server, "POST", f"/api/matches/{mid}/commands", {"type": "set_mode", "command_id": "m1", "mode": "AUTOMATIK_FREI"})
    hint = "Board leer? Darts entfernen und Hand weg – Leerbild wird automatisch übernommen."
    live = {"enabled": True, "reference_hint": hint, "board_evidence": "leerbild_bestaetigen"}
    page.js(f"""(() => {{ const ws = window.__sockets.find((s) => s.readyState === 1);
      ws.dispatchEvent(new MessageEvent('message', {{ data: JSON.stringify({{ type: 'live', live: {json.dumps(live)} }}) }})); }})()""")
    page.wait(f"document.querySelector('#g-status').textContent.includes({json.dumps(hint)})", "Live-Hinweis sichtbar")
    text = page.js("document.querySelector('#g').innerText")
    assert "SICHER" not in text.upper().replace("SICHERUNG", "")
    no_errors(page)


def play_x01(server, ids, order, plan):
    st = call(server, "POST", "/api/matches", {"rules_version": "x01-v1", "start_score": 301,
              "lineup": [{"slot": i + 1, "profile_id": ids[n]} for i, n in enumerate(order)]})
    mid, k, idx = st["match_id"], 0, {n: 0 for n in order}
    while st["status"] == "LAEUFT":
        p = st["current_player"]
        visit_ = plan[p][idx[p]]
        idx[p] += 1
        for seg in visit_:
            k += 1
            st = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": f"{mid}-{k}",
                      "visit_id": st["current_visit_id"], "segment": seg, "source": "MANUELL"})["state"]
        k += 1
        st = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "manual_next", "command_id": f"{mid}-{k}",
                  "visit_id": st["current_visit_id"]})["state"]


def test_profiles_statistics_compare_and_h2h(page, server):
    ids = profiles(server, "Anna", "Ben", "Clara")
    play_x01(server, ids, ["Anna", "Ben"], {"Anna": [["T20"] * 3, ["T20", "T7", "D20"]], "Ben": [["S1"] * 3] * 3})
    play_x01(server, ids, ["Ben", "Anna"], {"Ben": [["T20"] * 3, ["T20", "T7", "D20"]], "Anna": [["S5"] * 3] * 3})
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=HOOKS + """
      window.__gets = [];
      const nf = window.fetch.bind(window);
      window.fetch = (url, init) => { if (!init || !init.method || init.method === 'GET') window.__gets.push(String(url)); return nf(url, init); };
    """)
    page.cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
    page.goto(f"{server}/neu#/start")
    page.wait("!!document.querySelector('[data-category]')", "Start")
    page.js(f"location.hash = '#/profile/{ids['Anna']}'")
    page.wait("!!document.querySelector('#profile-kpis') && !!document.querySelector('#h2h-score')", "Profil + H2H")
    assert page.js("document.querySelector('[data-kpi=wins] b').textContent") == "1 / 2"
    chart = page.js("document.querySelector('#profile-stats svg.chart').textContent")
    assert "3-Dart-Average (Punkte)" in chart and "Spiel (Datum)" in chart
    assert page.js("document.querySelector('[data-kpi=h2h-wins] b').textContent") == "1 : 1"
    assert page.js("document.querySelectorAll('#h2h svg.chart .legend .series').length") == 2
    assert "2 gewertete Partien · vorläufig" in page.js("document.querySelector('#profile-elo').textContent")
    assert page.js("!!document.querySelector('#profile-elo svg polyline')")
    page.click("#profile-elo summary")
    assert "1000" in page.js("document.querySelector('#profile-elo details p').innerText")
    assert page.js("document.querySelector('#h2h [data-metric=elo]').textContent.includes('vorläufig')")
    # Zeitraum: neue Abfrage mit period=7d für Profil und H2H.
    page.click("[data-period='7d']")
    page.wait("window.__gets.some((u) => u.includes('/stats?period=7d')) && window.__gets.some((u) => u.includes('/api/stats/h2h') && u.includes('period=7d'))", "7 Tage geladen")
    page.wait("document.querySelector('[data-kpi=wins] b')?.textContent === '1 / 2'", "Kennzahlen im Zeitraum")
    # Gegner ohne gemeinsame Spiele: Klartext.
    page.click(f"[data-opponent='{ids['Clara']}']")
    page.wait("document.querySelector('#h2h').textContent.includes('Noch keine gemeinsamen Spiele')", "leeres H2H")
    # Vergleich auf der Profilübersicht, der Elternseite des direkt geöffneten Profils.
    page.click("[data-act=back]")
    page.wait("location.hash === '#/profile' && document.querySelectorAll('[data-compare]').length === 3", "Vergleichsauswahl")
    page.click(f"[data-compare='{ids['Anna']}']")
    page.wait("document.querySelector('#compare').textContent.includes('Mindestens zwei')", "Hinweis bei einem Spieler")
    page.click(f"[data-compare='{ids['Ben']}']")
    page.wait("!!document.querySelector('#compare-table')", "Vergleichstabelle")
    head = page.js("[...document.querySelectorAll('#compare-table th')].map((t) => t.textContent)")
    assert head[1:] == ["Anna", "Ben"], head
    assert page.js("document.querySelector('#compare-table tr[data-metric=average] td.best')?.textContent.includes('105,33')")
    assert page.js("!!document.querySelector('#compare svg.chart')")
    assert page.js("document.querySelector('#compare [data-metric=elo]').textContent.includes('X01-Elo')")
    no_errors(page)


def test_team_setup_starts_team_match(page, server):
    ids = profiles(server, "Anna", "Ben", "Clara")
    open_neu(page, server, "#/setup/x01")
    page.wait("!!document.querySelector('[data-act=teams]')", "Teams wählbar")
    page.click("[data-act=teams][data-val='1']")
    for name in ("Anna", "Ben", "Clara"):
        page.wait(f"!!document.querySelector(\"[data-act=add-profile][data-id='{ids[name]}']\")", name)
        page.click(f"[data-act=add-profile][data-id='{ids[name]}']")
    page.wait("document.querySelectorAll('select[data-team]').length === 3", "Teamwahl je Spieler")
    assert page.js("[...document.querySelectorAll('select[data-team]')].map((s) => s.value)") == ["0", "1", "0"]
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/') && document.querySelectorAll('#g .player').length === 2", "Teamspiel offen")
    mid = page.js("location.hash.split('/')[2]")
    st = state(server, mid)
    assert [t["name"] for t in st["teams"]] == ["Team A", "Team B"]
    assert st["teams"][0]["players"] == ["Anna", "Clara"]
    assert "Anna" in page.js("document.querySelector('#g .player').textContent")
    no_errors(page)


def board_xy(page, x_mm, y_mm):
    return page.js(f"""(() => {{ const r = document.querySelector('#g-board').getBoundingClientRect();
      const s = Math.min(r.width, r.height) / 480;
      return [r.left + r.width / 2 + {x_mm} * s, r.top + r.height / 2 - {y_mm} * s]; }})()""")


def mouse(page, type_, x, y):
    page.cdp("Input.dispatchMouseEvent", type=type_, x=x, y=y, button="left" if type_ != "mouseMoved" else "none",
             buttons=1 if type_ != "mouseReleased" else 0, clickCount=1)


def test_x01_markers_small_drag_with_loupe_and_tap_hits_board(page, server):
    mid = start_x01(page, server, path="/")
    board_click(page, 0, 103)    # T20
    board_click(page, 6, 103)    # T20, 6 mm daneben
    wait_visit(page, ["T20", "T20", "–"], "zwei eng steckende Darts")
    # U3: Punkt klein, Nummern daneben, Segment darunter bleibt sichtbar.
    geo = page.js("""[...document.querySelectorAll('#g-board .mk')].map((g) => {
      const dot = g.querySelector('.m-dot').getBoundingClientRect(), num = g.querySelector('.m-num');
      return { dot: dot.width, anchor: num.getAttribute('text-anchor'), x: num.getAttribute('x'), sel: g.classList.contains('sel') };
    })""")
    board = page.js("document.querySelector('#g-board').getBoundingClientRect().width")
    assert len(geo) == 2 and all(g["dot"] < board * 0.02 for g in geo), geo
    assert geo[0]["x"] != geo[1]["x"] and geo[0]["anchor"] != geo[1]["anchor"]
    assert page.js("!!document.querySelector('#g-board .mk .m-dot')")
    assert page.js("document.querySelectorAll('#g-board .mk .m-lab').length") == 0

    # Dart 1 wählen; Tippen auf das Board (auch genau auf den anderen Marker) setzt die Position, wählt keinen Marker.
    page.click("#g-visit [data-g=chip][data-i='0']")
    page.wait("document.querySelector('#g-status').textContent.includes('Dart 1 ändern')", "Dart 1 gewählt")
    board_click(page, 6, 103)  # Marker von Dart 2
    page.wait("document.querySelector('#g-status').textContent === ''", "Auswahl beendet, Korrektur gesendet")
    d = current_darts(server, mid)
    assert d[0]["corrected"] is True and d[1]["corrected"] is False
    assert d[0]["corrected_position"] == pytest.approx([6, 103], abs=0.6)

    # Ziehen mit Lupe: Dart 2 von T20 nach D20 (y = 166).
    x0, y0 = board_xy(page, 6, 103)
    x1, y1 = board_xy(page, 0, 166)
    mouse(page, "mouseMoved", x0, y0)
    mouse(page, "mousePressed", x0, y0)
    for i in range(1, 6):
        mouse(page, "mouseMoved", x0 + (x1 - x0) * i / 5, y0 + (y1 - y0) * i / 5)
    page.wait("!document.querySelector('#g-loupe').hidden", "Lupe beim Ziehen")
    page.wait("document.querySelector('#g-loupe .loupe-label').textContent === 'D20'", "Lupenbeschriftung")
    mouse(page, "mouseReleased", x1, y1)
    wait_visit(page, ["T20", "D20", "–"], "Ziehen korrigiert Dart 2")
    assert current_darts(server, mid)[1]["segment"] == "D20"
    assert page.js("document.querySelector('#g-loupe').hidden")
    no_errors(page)
