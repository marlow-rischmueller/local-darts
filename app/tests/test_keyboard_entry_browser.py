"""F3.8a: Tastatureingabe für Würfe in echtem Edge (CDP, ohne Kamera)."""
from __future__ import annotations

import time

import pytest

from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

RECORD_FETCH = """
  window.__posts = [];
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (url, init) => {
    if (init && init.method === 'POST' && String(url).endsWith('/commands')) {
      try { window.__posts.push(JSON.parse(init.body)); } catch (e) { window.__posts.push({unparsable: true}); }
    }
    return nativeFetch(url, init);
  };
"""
IDLE = "document.getElementById('game').getAttribute('aria-busy') === 'false'"


def start(page, server, darts=()):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=RECORD_FETCH)
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    for n, (seg, pos) in enumerate(darts):
        r = call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": f"f38a-x{n}", "visit_id": st["current_visit_id"],
            "segment": seg, "position": list(pos), "source": "MANUELL",
        })
        assert r["status"] == "ACCEPTED", r
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('#numbers button').length === 20", "Pad bereit")
    # Das Zahlenfeld entsteht vor dem ersten Spielstand; Tasten vor dem ersten Rendern verwirft die UI (kein app.state).
    # aria-busy setzt erst render() → erst dann tippen (Flake: unter Last ging die „1“ von „15“ verloren, Ergebnis S5).
    page.wait(IDLE, "Spielstand geladen")
    return mid


def type_key(page, ch):
    named = {"Backspace": 8, "ArrowRight": 39, "Enter": 13, "Escape": 27}
    if ch in named:
        page.cdp("Input.dispatchKeyEvent", type="keyDown", key=ch, code=ch, windowsVirtualKeyCode=named[ch])
        page.cdp("Input.dispatchKeyEvent", type="keyUp", key=ch, code=ch, windowsVirtualKeyCode=named[ch])
        return
    code = f"Digit{ch}" if ch.isdigit() else f"Key{ch.upper()}"
    vk = ord(ch.upper())
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key=ch, code=code, text=ch, windowsVirtualKeyCode=vk)
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key=ch, code=code, windowsVirtualKeyCode=vk)


def records(page):
    return [p for p in page.js("window.__posts") if p.get("type") == "record_dart"]


def stripped(cmd):
    return {k: v for k, v in cmd.items() if k != "command_id"}


def test_keys_t_2_0_equal_click_t_then_20(page, server):
    mid = start(page, server)
    page.click("#mult button[data-m='3']")
    page.click_text("#numbers button", "20")
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Klick gesendet")
    clicked = stripped(records(page)[0])
    for ch in "T20":
        type_key(page, ch)
    page.wait(f"window.__posts.length === 2 && {IDLE}", "Tasten gesendet")
    typed = stripped(records(page)[1])
    # gleicher Befehl bis auf visit_id (neuer Besuch folgt erst nach drei Darts, hier gleicher Besuch)
    assert typed == clicked, (typed, clicked)
    assert typed["segment"] == "T20" and typed["source"] == "MANUELL"
    assert [d["segment"] for d in state(server, mid)["darts"]] == ["T20", "T20"]


def test_single_digit_sends_immediately_and_multiplier_resets(page, server):
    start(page, server)
    for ch in "D5":
        type_key(page, ch)
    page.wait(f"window.__posts.length === 1 && {IDLE}", "D5 gesendet")
    assert records(page)[0]["segment"] == "D5"
    page.wait("document.querySelector('#mult button[data-m=\"1\"]').getAttribute('aria-pressed') === 'true'",
              "Multiplikator zurückgesetzt")
    type_key(page, "7")
    page.wait(f"window.__posts.length === 2 && {IDLE}", "S7 gesendet")
    assert records(page)[1]["segment"] == "S7"


def test_one_waits_then_sends_s1_after_timeout_and_shows_buffer(page, server):
    start(page, server)
    type_key(page, "1")
    page.wait("document.getElementById('pad-hint').textContent.includes('Eingabe: S1')", "Puffer sichtbar")
    assert page.js("window.__posts.length") == 0
    page.wait(f"window.__posts.length === 1 && {IDLE}", "S1 nach Frist", timeout=5.0)
    assert records(page)[0]["segment"] == "S1"
    assert "Eingabe:" not in page.js("document.getElementById('pad-hint').textContent")


def test_one_five_sends_s15_and_b_and_m(page, server):
    start(page, server)
    for ch in "15":
        type_key(page, ch)
    page.wait(f"window.__posts.length === 1 && {IDLE}", "S15")
    type_key(page, "B")
    page.wait(f"window.__posts.length === 2 && {IDLE}", "Bull")
    type_key(page, "M")
    page.wait(f"window.__posts.length === 3 && {IDLE}", "Miss")
    assert [r["segment"] for r in records(page)] == ["S15", "S25", "MISS"]


def test_triple_bull_is_rejected_without_command(page, server):
    start(page, server)
    for ch in "TB":
        type_key(page, ch)
    page.wait("document.getElementById('notice').textContent.includes('Triple Bull')", "Abweisung sichtbar")
    assert page.js("window.__posts.length") == 0


def test_digits_typed_into_a_text_field_trigger_nothing(page, server):
    start(page, server)
    page.js("(() => { const i = document.createElement('input'); i.type = 'text'; i.id = 'probe'; "
            "document.body.appendChild(i); i.focus(); })()")
    for ch in "T20":
        type_key(page, ch)
    time.sleep(0.9)
    assert page.js("document.getElementById('probe').value") == "T20"
    assert page.js("window.__posts.length") == 0


def test_arrow_correction_unchanged_and_digits_do_not_interfere(page, server):
    mid = start(page, server, darts=[("T20", [0.0, 103.0])])
    # laufende Pfeilkorrektur hat Vorrang: Ziffern senden dann nichts
    page.click(".slot[data-slot='0']")
    type_key(page, "ArrowRight")
    type_key(page, "5")
    time.sleep(0.3)
    assert [p for p in page.js("window.__posts") if p.get("type") == "record_dart"] == []
    type_key(page, "Enter")
    page.wait(f"window.__posts.some((p) => p.type === 'correct_dart') && {IDLE}", "Korrektur per Enter")
    assert len([p for p in page.js("window.__posts") if p.get("type") == "correct_dart"]) == 1
    assert len(state(server, mid)["darts"]) == 1


def test_player_change_cancels_pending_correction_digit(page, server):
    mid = start(page, server, darts=[("T20", [0.0, 103.0])])
    current = state(server, mid)
    # Dem Zustandswechsel Vorrang vor dem Tastatur-Timeout geben.
    page.js("""(() => {
      const schedule = window.setTimeout.bind(window);
      window.setTimeout = (callback, delay, ...args) => schedule(callback, delay === 600 ? 2000 : delay, ...args);
    })()""")
    page.click(".slot[data-slot='0']")
    type_key(page, "1")
    page.wait("document.getElementById('pad-hint').textContent.includes('Eingabe: S1')")
    advanced = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "manual_next", "command_id": "switch-during-key-buffer", "visit_id": current["current_visit_id"],
    })["state"]
    assert advanced["current_player"] == "Ben"
    page.wait("document.querySelector('.card.active .name')?.textContent.startsWith('Ben')")
    type_key(page, "4")  # Rest von "14": darf nicht als S4 für Ben gebucht werden (Review 2 B2)
    time.sleep(2.1)
    assert page.js("window.__posts") == []
    assert "Eingabe:" not in page.js("document.getElementById('pad-hint').textContent")
    assert state(server, mid)["darts"] == advanced["darts"]
