"""PK-18b: Trefferkorrektur per Ziehen, Lupe und Pfeiltasten in echtem Edge (CDP, ohne Kamera)."""
from __future__ import annotations

import json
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
TIP = [0.0, 103.0]  # Mitte des Triple-Rings der 20


def start(page, server, position=TIP, segment="T20", size=(1280, 720), extra=()):
    page.cdp("Emulation.setDeviceMetricsOverride", width=size[0], height=size[1], deviceScaleFactor=1, mobile=False)
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=RECORD_FETCH)
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "pk18b-1", "visit_id": st["current_visit_id"],
        "segment": segment, "position": list(position), "source": "MANUELL",
    })
    assert r["status"] == "ACCEPTED", r
    for n, (seg, pos) in enumerate(extra):
        r = call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": f"pk18b-x{n}", "visit_id": st["current_visit_id"],
            "segment": seg, "position": list(pos), "source": "MANUELL",
        })
        assert r["status"] == "ACCEPTED", r
    page.goto(f"{server}/?match={mid}")
    page.wait("document.querySelector('.game-marker[data-dart-id]') !== null", "Marker sichtbar")
    page.js("document.querySelector('#board-host svg.dartboard').scrollIntoView({block: 'center'})")
    settle_layout(page)
    return mid


def settle_layout(page, samples=4):
    """Wartet, bis die Boardposition über mehrere Messungen stabil ist (Layout verschiebt sich unter Last noch kurz)."""
    last, stable = None, 0
    for _ in range(100):
        now = page.js("(() => { const r = document.querySelector('#board-host svg.dartboard').getBoundingClientRect(); return [r.left, r.top, r.width, r.height, scrollY]; })()")
        stable = stable + 1 if now == last else 0
        last = now
        if stable >= samples:
            return
        time.sleep(0.05)
    raise AssertionError(f"Layout wird nicht stabil: {last}")


def client_of(page, mm):
    return page.js(f"""(() => {{
      const r = document.querySelector('#board-host svg.dartboard').getBoundingClientRect();
      const k = Math.min(r.width, r.height) / 480;
      return [r.left + r.width / 2 + {mm[0]} * k, r.top + r.height / 2 - {mm[1]} * k];
    }})()""")


def mouse(page, kind, point, pressed=False):
    page.cdp("Input.dispatchMouseEvent", type=kind, x=point[0], y=point[1],
             button="left" if kind != "mouseMoved" or pressed else "none",
             buttons=1 if pressed else 0, clickCount=1 if kind != "mouseMoved" else 0)


def drag(page, start_mm, end_mm, release=True, steps=6):
    a, b = client_of(page, start_mm), client_of(page, end_mm)
    mouse(page, "mouseMoved", a)
    mouse(page, "mousePressed", a, pressed=True)
    for i in range(1, steps + 1):
        mouse(page, "mouseMoved", [a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps], pressed=True)
    if release:
        mouse(page, "mouseReleased", b)
    return a, b


def press_key(page, key, shift=False, text=None):
    codes = {"ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40, "Enter": 13, "Escape": 27}
    extra = {"text": text} if text else {}
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key=key, code=key,
             windowsVirtualKeyCode=codes[key], modifiers=8 if shift else 0, **extra)
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key=key, code=key,
             windowsVirtualKeyCode=codes[key], modifiers=8 if shift else 0)


def posts(page):
    return page.js("window.__posts")


def corrections(page):
    return [p for p in posts(page) if p.get("type") == "correct_dart"]


def test_drag_sends_exactly_one_correction_with_position_and_segment(page, server):
    mid = start(page, server)
    before = state(server, mid)["revision"]
    a, b = drag(page, TIP, [0.0, -166.0], release=False)
    # Während des Ziehens: Lupe sichtbar, nicht unter dem Zeiger, nennt das Zielfeld; nichts gesendet.
    page.wait("!document.getElementById('loupe').hidden", "Lupe sichtbar")
    loupe = page.js("""(() => { const r = document.getElementById('loupe').getBoundingClientRect();
      return {left: r.left, right: r.right, top: r.top, bottom: r.bottom,
              label: document.querySelector('#loupe .loupe-label').textContent}; })()""")
    assert not (loupe["left"] <= b[0] <= loupe["right"] and loupe["top"] <= b[1] <= loupe["bottom"]), loupe
    assert "D3" in loupe["label"], loupe
    assert "D3" in page.js("document.getElementById('correction-readout').textContent")
    assert corrections(page) == []
    mouse(page, "mouseReleased", b)
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Korrektur gesendet")
    page.wait("document.getElementById('loupe').hidden", "Lupe wieder weg")
    cmds = corrections(page)
    assert len(cmds) == 1, cmds
    cmd = cmds[0]
    assert cmd["segment"] == "D3" and cmd["base_revision"] == before
    assert abs(cmd["position"][0]) < 1.5 and abs(cmd["position"][1] + 166) < 1.5, cmd
    s = state(server, mid)
    assert s["revision"] == before + 1
    dart = s["darts"][0]
    assert dart["segment"] == "D3" and dart["corrected"] is True
    assert abs(dart["corrected_position"][1] + 166) < 1.5
    assert dart["position"] == list(TIP), "Rohposition bleibt gespeichert"
    page.wait("document.querySelector('.slot-v').textContent === 'D3'", "Anzeige aktualisiert")


def test_small_wobble_below_threshold_sends_nothing_but_selects(page, server):
    mid = start(page, server)
    before = state(server, mid)["revision"]
    a, _ = drag(page, TIP, TIP)
    mouse(page, "mouseMoved", [a[0] + 1, a[1] + 1], pressed=False)
    # Zweiter Versuch: zwei Pixel Wackeln statt Ziehen
    mouse(page, "mousePressed", a, pressed=True)
    mouse(page, "mouseMoved", [a[0] + 2, a[1] + 1], pressed=True)
    mouse(page, "mouseReleased", [a[0] + 2, a[1] + 1])
    page.wait("document.querySelector('.slot.selected') !== null", "Treffer ausgewählt")
    assert page.js("document.getElementById('loupe').hidden")
    assert corrections(page) == [] and posts(page) == []
    assert state(server, mid)["revision"] == before


def test_release_outside_board_and_escape_send_nothing(page, server):
    mid = start(page, server)
    before = state(server, mid)["revision"]
    drag(page, TIP, [0.0, 330.0])  # weit außerhalb der Boardgrafik
    page.wait("document.getElementById('loupe').hidden", "Lupe weg nach Abbruch")
    assert posts(page) == []
    # Escape während des Ziehens
    a, b = drag(page, TIP, [60.0, -60.0], release=False)
    page.wait("!document.getElementById('loupe').hidden")
    press_key(page, "Escape")
    page.wait("document.getElementById('loupe').hidden", "Lupe weg nach Escape")
    mouse(page, "mouseReleased", b)
    assert posts(page) == []
    assert state(server, mid)["revision"] == before
    # Das Marker-Element ist wieder an der alten Stelle
    assert page.js("!(document.querySelector('.game-marker').getAttribute('transform'))")


def test_arrow_keys_then_enter_send_one_correction(page, server):
    mid = start(page, server)
    before = state(server, mid)["revision"]
    a = client_of(page, TIP)
    mouse(page, "mouseMoved", a)
    mouse(page, "mousePressed", a, pressed=True)
    mouse(page, "mouseReleased", a)
    page.wait("document.querySelector('.slot.selected') !== null")
    for key, shift in [("ArrowLeft", False), ("ArrowLeft", False), ("ArrowDown", True), ("ArrowDown", True)]:
        press_key(page, key, shift)
    assert posts(page) == [], "Pfeiltasten allein senden nichts"
    page.wait("!document.getElementById('loupe').hidden", "Vorschau mit Lupe")
    readout = page.js("document.getElementById('correction-readout').textContent")
    assert "Enter" in readout and ("S20" in readout or "T20" in readout or "Single 20" in readout), readout
    press_key(page, "Enter")
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Korrektur gesendet")
    cmd = corrections(page)[0]
    assert abs(cmd["position"][0] - (-1.0)) < 1e-6 and abs(cmd["position"][1] - (103.0 - 10.0)) < 1e-6, cmd
    assert cmd["segment"] == "S20" and cmd["base_revision"] == before
    s = state(server, mid)
    assert s["revision"] == before + 1 and s["darts"][0]["segment"] == "S20"


def test_escape_cancels_arrow_adjustment_without_sending(page, server):
    mid = start(page, server)
    before = state(server, mid)["revision"]
    page.js("document.querySelector('.game-marker[data-dart-id]').focus()")
    press_key(page, "Enter")  # Tastaturauswahl des Markers
    page.wait("document.querySelector('.slot.selected') !== null", "ausgewählt")
    press_key(page, "ArrowUp", True)
    press_key(page, "ArrowRight")
    page.wait("!document.getElementById('loupe').hidden")
    press_key(page, "Escape")
    page.wait("document.getElementById('loupe').hidden", "Vorschau verworfen")
    assert page.js("document.querySelector('.slot.selected') !== null"), "Auswahl bleibt nach erstem Escape"
    press_key(page, "Enter")  # ohne Verschiebung nichts senden
    assert posts(page) == []
    press_key(page, "Escape")
    page.wait("document.querySelector('.slot.selected') === null", "zweites Escape hebt Auswahl auf")
    assert posts(page) == [] and state(server, mid)["revision"] == before


def test_old_click_paths_still_work(page, server):
    mid = start(page, server)
    page.click(".slot[data-slot='0']")
    c = client_of(page, [0.0, -134.0])  # Single 3
    mouse(page, "mouseMoved", c)
    mouse(page, "mousePressed", c, pressed=True)
    mouse(page, "mouseReleased", c)
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Klickkorrektur")
    cmd = corrections(page)[0]
    assert cmd["segment"] == "S3" and abs(cmd["position"][1] + 134) < 1.5
    assert state(server, mid)["darts"][0]["segment"] == "S3"


def test_touch_drag_on_phone_sends_one_correction_and_does_not_scroll(page, server):
    mid = start(page, server, size=(390, 844))
    page.cdp("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=1)
    before = state(server, mid)["revision"]
    scroll = page.js("window.scrollY")
    a, b = client_of(page, TIP), client_of(page, [0.0, -166.0])
    page.cdp("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": a[0], "y": a[1], "id": 1}])
    for i in range(1, 7):
        page.cdp("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{
            "x": a[0] + (b[0] - a[0]) * i / 6, "y": a[1] + (b[1] - a[1]) * i / 6, "id": 1}])
    assert page.js("!document.getElementById('loupe').hidden")
    page.cdp("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Korrektur per Touch")
    cmd = corrections(page)[0]
    assert cmd["segment"] == "D3", cmd
    assert page.js("window.scrollY") == scroll, "Seite darf beim Ziehen nicht scrollen"
    assert page.js("document.documentElement.scrollWidth") <= 390
    assert state(server, mid)["revision"] == before + 1


@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920)])
def test_drag_works_on_tv_sizes(page, server, size):
    mid = start(page, server, size=size)
    drag(page, TIP, [0.0, -134.0])
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Korrektur")
    assert corrections(page)[0]["segment"] == "S3"
    assert state(server, mid)["darts"][0]["segment"] == "S3"


def test_rendering_does_not_rebuild_board_while_dragging(page, server):
    start(page, server)
    page.js("""(() => {
      const svg = document.querySelector('#board-host svg.dartboard');
      window.__mutations = 0;
      new MutationObserver((list) => { window.__mutations += list.length; })
        .observe(svg, {childList: true, subtree: true});
    })()""")
    a, b = drag(page, TIP, [0.0, -166.0], release=False, steps=20)
    page.wait("!document.getElementById('loupe').hidden")
    # Nur Attribute ändern sich (nicht beobachtet) und höchstens wenige Knoten für Zielumriss/Geist
    assert page.js("window.__mutations") <= 12, page.js("window.__mutations")
    mouse(page, "mouseReleased", b)


def tap(page, mm):
    c = client_of(page, mm)
    page.cdp("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": c[0], "y": c[1], "id": 1}])
    page.cdp("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])


def test_enter_on_buttons_keeps_default_and_never_sends_a_correction(page, server):
    """Review 1 MITTEL-1: Enter auf „Abbrechen“ und „Nächster Spieler“ bleibt Knopfaktion."""
    mid = start(page, server)
    a = client_of(page, TIP)
    mouse(page, "mouseMoved", a)
    mouse(page, "mousePressed", a, pressed=True)
    mouse(page, "mouseReleased", a)
    page.wait("document.querySelector('.slot.selected') !== null")
    press_key(page, "ArrowRight", True)
    page.wait("!document.getElementById('loupe').hidden", "Vorschau läuft")
    page.js("document.getElementById('cancel-correct').focus()")
    press_key(page, "Enter", text="\r")
    page.wait("document.querySelector('.slot.selected') === null", "Abbrechen hat die Auswahl aufgehoben")
    assert corrections(page) == [] and posts(page) == []
    # Nächster Spieler: Enter löst den Knopf aus (manual_next), keine Korrektur
    mouse(page, "mousePressed", a, pressed=True)
    mouse(page, "mouseReleased", a)
    page.wait("document.querySelector('.slot.selected') !== null")
    press_key(page, "ArrowRight", True)
    page.wait("!document.getElementById('loupe').hidden")
    page.js("document.getElementById('next').focus()")
    press_key(page, "Enter", text="\r")
    page.wait("window.__posts.length === 1", "Knopf Nächster Spieler ausgelöst")
    assert corrections(page) == [] and posts(page)[0]["type"] == "manual_next"
    assert state(server, mid)["darts"][0]["segment"] == "T20"


def test_tap_beyond_old_hit_radius_still_corrects_selected_dart_on_phone(page, server):
    """Review 1 MITTEL-2: Tippen 12 mm und 18 mm neben Markern nutzt den alten Klickweg."""
    mid = start(page, server, size=(390, 844), extra=[("S20", [0.0, 128.0])])
    page.cdp("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=1)
    dart2 = state(server, mid)["darts"][1]["dart_id"]
    page.click(".slot[data-slot='1']")
    page.wait("document.querySelector('.slot.selected') !== null")
    tap(page, [0.0, 140.0])  # 12 mm neben Dart 2
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Korrektur per Tippen")
    cmd = corrections(page)[0]
    assert cmd["dart_id"] == dart2 and cmd["segment"] == "S20" and abs(cmd["position"][1] - 140) < 2.5, cmd
    page.click(".slot[data-slot='1']")
    page.wait("document.querySelector('.slot.selected') !== null")
    tap(page, [0.0, 85.0])  # 18 mm neben Dart 1, weit von Dart 2
    page.wait(f"window.__posts.length === 2 && {IDLE}", "zweite Korrektur per Tippen")
    cmd = corrections(page)[1]
    assert cmd["dart_id"] == dart2, "Auswahl bleibt Dart 2"
    assert abs(cmd["position"][1] - 85) < 2.5, cmd


def test_tap_within_old_radius_only_selects(page, server):
    start(page, server, size=(390, 844))
    page.cdp("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=1)
    tap(page, [4.0, 103.0])
    page.wait("document.querySelector('.slot.selected') !== null", "ausgewählt")
    assert posts(page) == []


def test_touch_action_only_while_markers_are_draggable(page, server):
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    page.goto(f"{server}/?match={mid}")
    page.wait("document.querySelector('#board-host svg.dartboard') !== null && document.querySelectorAll('.card').length === 2")
    touch = "getComputedStyle(document.querySelector('#board-host svg.dartboard')).touchAction"
    assert page.js(touch) == "auto", "ohne ziehbare Marker normales Scrollen"
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "ta-1", "visit_id": st["current_visit_id"],
        "segment": "T20", "position": [0.0, 103.0], "source": "MANUELL"})
    page.wait(f"{touch} === 'none'", "mit Marker kein Scrollen auf dem Board")
    s = state(server, mid)
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "remove_dart", "command_id": "ta-2", "dart_id": s["darts"][0]["dart_id"], "base_revision": s["revision"]})
    page.wait(f"{touch} === 'auto'", "ohne Marker wieder Scrollen")


def test_scroll_during_drag_keeps_marker_under_pointer(page, server):
    start(page, server, size=(390, 844))
    a, b = drag(page, TIP, [0.0, -60.0], release=False)
    time.sleep(0.3)  # letzte Bewegung ist im Frame angekommen
    before = page.js("document.querySelector('.game-marker').getAttribute('transform')")
    delta = page.js("(() => { const before = scrollY; scrollBy(0, scrollY > 40 ? -40 : 40); return scrollY - before; })()")
    assert delta != 0, "Seite muss scrollbar sein"
    page.wait(f"document.querySelector('.game-marker').getAttribute('transform') !== {json.dumps(before)}", "Marker folgt dem Zeiger nach dem Scrollen")
    mouse(page, "mouseReleased", b)
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Korrektur gesendet")
    back = client_of(page, corrections(page)[0]["position"])
    assert abs(back[0] - b[0]) < 2.5 and abs(back[1] - b[1]) < 2.5, (back, b)


def test_mouse_move_without_button_cancels_drag(page, server):
    start(page, server)
    a, b = drag(page, TIP, [0.0, -100.0], release=False)
    page.wait("!document.getElementById('loupe').hidden")
    mouse(page, "mouseMoved", [b[0] + 3, b[1] + 3], pressed=False)  # Taste wurde unbemerkt losgelassen
    page.wait("document.getElementById('loupe').hidden", "Ziehen abgebrochen")
    mouse(page, "mouseReleased", b)
    assert posts(page) == []


def test_blur_cancels_drag(page, server):
    start(page, server)
    a, b = drag(page, TIP, [0.0, -100.0], release=False)
    page.wait("!document.getElementById('loupe').hidden")
    page.js("window.dispatchEvent(new Event('blur'))")
    page.wait("document.getElementById('loupe').hidden", "Ziehen bei Fokusverlust abgebrochen")
    mouse(page, "mouseReleased", b)
    assert posts(page) == []


def test_marker_focus_survives_render_and_announcements_are_throttled(page, server):
    mid = start(page, server)
    page.js("document.querySelector('.game-marker[data-dart-id]').focus()")
    press_key(page, "Enter")
    page.wait("document.querySelector('.slot.selected') !== null")
    page.js("""window.__announce = 0;
      new MutationObserver((l) => { window.__announce += l.length; })
        .observe(document.getElementById('correction-announce'), {childList: true, characterData: true, subtree: true});""")
    assert page.js("document.getElementById('correction-readout').getAttribute('aria-live')") in (None, "off")
    for _ in range(3):
        press_key(page, "ArrowLeft")  # bleibt im selben Feld (Triple 20)
    page.wait("!document.getElementById('loupe').hidden")
    assert page.js("window.__announce") == 1, "nur die erste Vorschau wird angesagt"
    press_key(page, "ArrowDown", True)  # y=98: Single 20, Feldwechsel
    press_key(page, "ArrowDown", True)  # y=93: weiter Single 20, keine neue Ansage
    page.wait("document.getElementById('correction-announce').textContent.includes('Single 20')")
    assert page.js("window.__announce") == 2
    press_key(page, "Escape")
    # neuer Serverzustand erzeugt render(); der Fokus bleibt auf dem Marker
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "pk18b-focus", "visit_id": state(server, mid)["current_visit_id"],
        "segment": "S5", "position": [-60.0, 100.0], "source": "MANUELL"})
    page.wait("document.querySelectorAll('.game-marker[data-dart-id]').length === 2")
    assert page.js("document.activeElement && document.activeElement.classList.contains('game-marker')")


def mouse_click(page, point):
    mouse(page, "mouseMoved", point)
    mouse(page, "mousePressed", point, pressed=True)
    mouse(page, "mouseReleased", point)


def test_click_right_after_selecting_a_marker_is_not_swallowed(page, server):
    """Review 2 MITTEL-2: Klicksperre ist nicht zeitbasiert; Marker antippen, 100 ms später Zielposition klicken."""
    mid = start(page, server)
    mouse_click(page, client_of(page, TIP))
    page.wait("document.querySelector('.slot.selected') !== null", "Treffer ausgewählt")
    time.sleep(0.1)
    mouse_click(page, client_of(page, [0.0, -134.0]))  # Single 3
    page.wait(f"window.__posts.length === 1 && {IDLE}", "genau eine Korrektur")
    cmd = corrections(page)[0]
    assert cmd["segment"] == "S3" and abs(cmd["position"][1] + 134) < 1.5, cmd
    assert len(corrections(page)) == 1


def test_click_after_touch_drag_is_not_swallowed(page, server):
    """Review 2 MITTEL-2: Nach Touch-Ziehen (kein click) darf der nächste Klick nach 100 ms nicht verworfen werden."""
    mid = start(page, server, size=(390, 844))
    page.cdp("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=1)
    a, b = client_of(page, TIP), client_of(page, [0.0, -166.0])
    page.cdp("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": a[0], "y": a[1], "id": 1}])
    for i in range(1, 7):
        page.cdp("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{
            "x": a[0] + (b[0] - a[0]) * i / 6, "y": a[1] + (b[1] - a[1]) * i / 6, "id": 1}])
    page.cdp("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Korrektur durch das Ziehen")
    page.js("document.querySelector(\".slot[data-slot='0']\").click()")  # Dart wieder wählen (alter Klickweg)
    page.wait("document.querySelector('.slot.selected') !== null")
    time.sleep(0.1)
    # Hybridgerät: Maus nach Touch. Abseits der gestrichelten Korrekturlinie (die gehört zum Marker und wählt nur aus).
    mouse_click(page, client_of(page, [60.0, -134.0]))
    page.wait(f"window.__posts.length === 2 && {IDLE}", "Korrektur durch den Klick")
    cmds = corrections(page)
    assert cmds[0]["segment"] == "D3" and cmds[1]["position"][0] > 50, cmds


def test_marker_focus_restore_never_scrolls_the_page(page, server):
    """Review 2 MITTEL-1: render() durch ein Zustandsupdate holt die Seite nicht zum Board zurück."""
    mid = start(page, server, size=(390, 844))
    page.js("document.querySelector('.game-marker[data-dart-id]').focus()")
    press_key(page, "Enter")
    page.wait("document.querySelector('.slot.selected') !== null")
    page.js("window.scrollTo(0, document.documentElement.scrollHeight)")
    before = page.js("window.scrollY")
    assert before > 0, "Seite muss scrollbar sein"
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "pk18b-scroll", "visit_id": state(server, mid)["current_visit_id"],
        "segment": "S5", "position": [-60.0, 100.0], "source": "MANUELL"})
    page.wait("document.querySelectorAll('.game-marker[data-dart-id]').length === 2")
    time.sleep(0.2)
    assert page.js("window.scrollY") == before


def test_busy_notice_disappears_after_the_correction_finished(page, server):
    """Review 2 NIEDRIG-1: Die Wartemeldung bleibt nach Abschluss der Korrektur nicht stehen."""
    start(page, server)
    page.js("""(() => { const f = window.fetch; window.fetch = async (...a) => {
      const r = await f(...a);
      if (String(a[1] && a[1].body).includes('correct_dart')) await new Promise((ok) => setTimeout(ok, 800));
      return r; }; })()""")
    a, b = drag(page, TIP, [0.0, -60.0])
    page.wait("window.__posts.length === 1", "Korrektur gesendet, Antwort verzögert")
    mouse(page, "mousePressed", a, pressed=True)  # zweiter Griff während die erste Korrektur noch läuft
    mouse(page, "mouseReleased", a)
    page.wait("document.getElementById('notice').textContent.includes('noch gespeichert')", "Wartemeldung sichtbar")
    page.wait(f"{IDLE}", "Korrektur abgeschlossen")
    page.wait("!document.getElementById('notice').textContent.includes('noch gespeichert')", "Wartemeldung entfernt")
    assert len(corrections(page)) == 1


def select_dart_by_button(page):
    page.click(".slot[data-slot='0']")
    page.wait("document.querySelector('.slot.selected') !== null", "Dart über den Knopf gewählt")


def assert_normal_click_still_corrects(page, expected_posts):
    mouse_click(page, client_of(page, [60.0, -134.0]))
    page.wait(f"window.__posts.length === {expected_posts} && {IDLE}", "normaler Klick korrigiert wieder")


def test_escape_during_drag_with_selected_dart_sends_nothing_on_release(page, server):
    """Review 3 HOCH-1: Escape bricht ab; das Loslassen darf nicht über den alten Klickweg korrigieren."""
    start(page, server)
    select_dart_by_button(page)
    a, b = drag(page, TIP, [60.0, -60.0], release=False)
    page.wait("!document.getElementById('loupe').hidden", "Ziehen läuft")
    press_key(page, "Escape")
    page.wait("document.getElementById('loupe').hidden", "Vorschau verworfen")
    mouse(page, "mouseReleased", b)
    time.sleep(0.4)
    assert posts(page) == []
    assert_normal_click_still_corrects(page, 1)


def test_blur_during_drag_with_selected_dart_sends_nothing_on_release(page, server):
    """Review 3 HOCH-1: Fokusverlust beim Ziehen, dann Loslassen: keine Korrektur; danach geht der normale Klick."""
    start(page, server)
    select_dart_by_button(page)
    a, b = drag(page, TIP, [60.0, -60.0], release=False)
    page.wait("!document.getElementById('loupe').hidden")
    page.js("window.dispatchEvent(new Event('blur'))")
    page.wait("document.getElementById('loupe').hidden", "Ziehen bei Fokusverlust abgebrochen")
    mouse(page, "mouseReleased", b)
    time.sleep(0.4)
    assert posts(page) == []
    assert_normal_click_still_corrects(page, 1)


def test_escape_while_pressed_before_dragging_sends_nothing_on_release(page, server):
    """Review 3 HOCH-1 (c): Escape im Modus pressed (Greifzone 8 bis 12 mm neben dem Marker)."""
    start(page, server)
    select_dart_by_button(page)
    a = client_of(page, [0.0, TIP[1] + 10.0])
    mouse(page, "mouseMoved", a)
    mouse(page, "mousePressed", a, pressed=True)
    press_key(page, "Escape")
    mouse(page, "mouseReleased", a)
    time.sleep(0.4)
    assert posts(page) == []
    select_dart_by_button(page)
    assert_normal_click_still_corrects(page, 1)


def test_layout_shift_during_drag_is_followed_by_a_render(page, server):
    """Review 3 NIEDRIG-2: Verschiebt sich das Board während der Geste und folgt ein Neuzeichnen, gilt das neue Rechteck."""
    mid = start(page, server)
    a, b = drag(page, TIP, [60.0, -60.0], release=False)
    page.wait("!document.getElementById('loupe').hidden")
    page.js("""(() => { const s = document.createElement('div'); s.id = 'spacer'; s.innerHTML = '<br><br><br><br><br>';
      document.getElementById('game').insertAdjacentElement('afterbegin', s); })()""")
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "pk18b-shift", "visit_id": state(server, mid)["current_visit_id"],
        "segment": "S5", "position": [-60.0, 100.0], "source": "MANUELL"})
    page.wait("document.querySelectorAll('.game-marker[data-dart-id]').length === 2", "Neuzeichnen durch Serverzustand")
    time.sleep(0.2)
    mouse(page, "mouseReleased", b)
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Korrektur gesendet")
    back = client_of(page, corrections(page)[0]["position"])
    assert abs(back[0] - b[0]) < 2.5 and abs(back[1] - b[1]) < 2.5, (back, b)


def test_busy_notice_is_cleared_after_a_correction_via_the_old_click_path(page, server):
    """Review 3 NIEDRIG-3: Wartemeldung verschwindet auch nach einer Korrektur per Klick auf das Board."""
    start(page, server)
    page.js("""(() => { const f = window.fetch; window.fetch = async (...a) => {
      const r = await f(...a);
      if (String(a[1] && a[1].body).includes('correct_dart')) await new Promise((ok) => setTimeout(ok, 800));
      return r; }; })()""")
    select_dart_by_button(page)
    mouse_click(page, client_of(page, [60.0, -134.0]))  # alter Klickweg, Antwort verzögert
    page.wait("window.__posts.length === 1", "Korrektur gesendet")
    time.sleep(0.2)  # Serverzustand ist da (Marker an der neuen Position), die Antwort des Browsers noch nicht
    moved = client_of(page, [60.0, -134.0])
    mouse(page, "mousePressed", moved, pressed=True)  # Griff während die Korrektur läuft: Wartemeldung
    mouse(page, "mouseReleased", moved)
    page.wait("document.getElementById('notice').textContent.includes('noch gespeichert')", "Wartemeldung sichtbar")
    page.wait(f"{IDLE}", "Korrektur abgeschlossen")
    page.wait("!document.getElementById('notice').textContent.includes('noch gespeichert')", "Wartemeldung entfernt")
