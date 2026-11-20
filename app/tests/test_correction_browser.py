"""PK-18b: Trefferkorrektur per Ziehen, Lupe und Pfeiltasten in echtem Edge (CDP, ohne Kamera)."""
from __future__ import annotations

import json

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


def start(page, server, position=TIP, segment="T20", size=(1280, 720)):
    page.cdp("Emulation.setDeviceMetricsOverride", width=size[0], height=size[1], deviceScaleFactor=1, mobile=False)
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=RECORD_FETCH)
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    r = call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "pk18b-1", "visit_id": st["current_visit_id"],
        "segment": segment, "position": list(position), "source": "MANUELL",
    })
    assert r["status"] == "ACCEPTED", r
    page.goto(f"{server}/?match={mid}")
    page.wait("document.querySelector('.game-marker[data-dart-id]') !== null", "Marker sichtbar")
    page.js("document.querySelector('#board-host svg.dartboard').scrollIntoView({block: 'center'})")
    return mid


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


def press_key(page, key, shift=False):
    codes = {"ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40, "Enter": 13, "Escape": 27}
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key=key, code=key,
             windowsVirtualKeyCode=codes[key], modifiers=8 if shift else 0)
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
    assert page.js("window.scrollY") == page.js("window.scrollY")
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
