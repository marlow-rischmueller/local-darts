"""F3.1a: manueller Nachtrag per Board in echtem Edge (CDP, ohne Kamera)."""
from __future__ import annotations

import pytest

from test_correction_browser import (  # noqa: F401
    IDLE, RECORD_FETCH, TIP, client_of, mouse_click, press_key, settle_layout,
)
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

HINT_ON = "document.getElementById('board-hint').textContent.includes('nachtragen')"


def start(page, server, darts=()):
    page.cdp("Emulation.setDeviceMetricsOverride", width=1280, height=720, deviceScaleFactor=1, mobile=False)
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=RECORD_FETCH)
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    for n, (seg, pos) in enumerate(darts):
        r = call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": f"f31a-x{n}", "visit_id": st["current_visit_id"],
            "segment": seg, "position": list(pos), "source": "MANUELL",
        })
        assert r["status"] == "ACCEPTED", r
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('#numbers button').length === 20 && "
              "document.querySelectorAll('#slots .slot').length === 3", "bereit")
    page.js("document.querySelector('#board-host svg.dartboard').scrollIntoView({block: 'center'})")
    settle_layout(page)
    return mid


def records(page):
    return [p for p in page.js("window.__posts") if p.get("type") == "record_dart"]


def slot_disabled(page, i):
    return page.js(f"document.querySelectorAll('#slots .slot')[{i}].disabled")


def pick_slot(page, i):
    page.click(f"#slots .slot[data-slot='{i}']")


def settle(page):
    page.js("new Promise(r => setTimeout(r, 300))")


def test_empty_slot_then_board_click_books_one_dart_with_position(page, server):
    mid = start(page, server)
    pick_slot(page, 0)
    page.wait("document.getElementById('board-hint').textContent.includes("
              "'Dart 1 nachtragen: Feld wählen oder auf das Board klicken')", "Hinweis")
    assert page.js("document.querySelector('#slots .slot[data-slot=\"0\"]').classList.contains('selected')")
    mouse_click(page, client_of(page, TIP))
    page.wait(f"window.__posts.length === 1 && {IDLE}", "gesendet")
    cmds = records(page)
    assert len(cmds) == 1 and cmds[0]["segment"] == "T20" and cmds[0]["source"] == "MANUELL", cmds
    assert abs(cmds[0]["position"][0] - TIP[0]) < 1.5 and abs(cmds[0]["position"][1] - TIP[1]) < 1.5, cmds
    assert [d["segment"] for d in state(server, mid)["darts"]] == ["T20"]
    page.wait(f"!({HINT_ON})", "Nachtrag beendet")
    mouse_click(page, client_of(page, [0.0, -166.0]))
    settle(page)
    assert len(records(page)) == 1, "Boardklick nach dem Nachtrag bucht nichts"


def test_board_click_without_selection_books_nothing(page, server):
    start(page, server)
    mouse_click(page, client_of(page, TIP))
    settle(page)
    assert page.js("window.__posts.length") == 0


def test_escape_cancels_and_board_click_books_nothing(page, server):
    start(page, server)
    pick_slot(page, 0)
    page.wait(HINT_ON, "Nachtrag aktiv")
    press_key(page, "Escape")
    page.wait(f"!({HINT_ON})", "abgebrochen")
    mouse_click(page, client_of(page, TIP))
    settle(page)
    assert page.js("window.__posts.length") == 0


def test_cancel_button_cancels(page, server):
    start(page, server)
    pick_slot(page, 0)
    page.wait("!document.getElementById('cancel-correct').hidden", "Knopf sichtbar")
    page.click("#cancel-correct")
    page.wait(f"!({HINT_ON})", "abgebrochen")
    mouse_click(page, client_of(page, TIP))
    settle(page)
    assert page.js("window.__posts.length") == 0


def test_only_next_free_slot_selectable(page, server):
    start(page, server)
    assert slot_disabled(page, 0) is False
    assert slot_disabled(page, 1) is True and slot_disabled(page, 2) is True


def test_only_next_free_slot_selectable_after_one_dart(page, server):
    start(page, server, darts=[("T20", TIP)])
    assert slot_disabled(page, 1) is False
    assert slot_disabled(page, 2) is True


def test_pad_click_in_manual_add_books_without_position(page, server):
    mid = start(page, server)
    pick_slot(page, 0)
    page.wait(HINT_ON, "aktiv")
    page.click("#mult button[data-m='2']")
    page.click_text("#numbers button", "16")
    page.wait(f"window.__posts.length === 1 && {IDLE}", "gesendet")
    cmd = records(page)[0]
    assert cmd["segment"] == "D16" and "position" not in cmd, cmd
    page.wait(f"!({HINT_ON})", "beendet")
    assert [d["segment"] for d in state(server, mid)["darts"]] == ["D16"]


def test_existing_correction_after_manual_add_unchanged(page, server):
    mid = start(page, server)
    pick_slot(page, 0)
    mouse_click(page, client_of(page, TIP))
    page.wait(f"window.__posts.length === 1 && {IDLE}", "Nachtrag gesendet")
    page.wait("document.querySelector('.slot-v').textContent === 'T20'", "angezeigt")
    pick_slot(page, 0)  # gebuchter Dart: Korrektur wie bisher
    page.wait("document.getElementById('pad-hint').textContent.includes('korrigieren')", "Korrekturmodus")
    mouse_click(page, client_of(page, [0.0, -166.0]))
    page.wait(f"window.__posts.length === 2 && {IDLE}", "Korrektur gesendet")
    assert page.js("window.__posts[1].type") == "correct_dart"
    assert page.js("window.__posts[1].segment") == "D3"
    assert state(server, mid)["darts"][0]["segment"] == "D3"
