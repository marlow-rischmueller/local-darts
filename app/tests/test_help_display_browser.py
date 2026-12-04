"""F3.8b: Regelhilfe, Anzeigeoptionen und Kompaktansicht im echten Browser (Edge headless)."""
from __future__ import annotations

import json
import time

import pytest

from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser

LAYOUT = """JSON.stringify(['#board-host', '#players', '#slots', '#numbers', '#next', '#turn-status'].map((s) => {
  const r = document.querySelector(s).getBoundingClientRect();
  return [s, Math.round(r.left), Math.round(r.top + scrollY), Math.round(r.width), Math.round(r.height)];
}))"""


def stable_layout(page, reads: int = 4, timeout: float = 10.0) -> str:
    """Layout erst messen, wenn es sich über mehrere Lesungen nicht mehr ändert (Statuszeile setzt sich nach dem Laden)."""
    end = time.time() + timeout
    last, same = None, 0
    while time.time() < end:
        now = page.js(LAYOUT)
        same = same + 1 if now == last else 0
        if same >= reads - 1:
            return now
        last = now
        time.sleep(0.15)
    pytest.fail("Layout wird nicht stabil")


def game(server, players=("Anna", "Ben"), **cfg):
    st = call(server, "POST", "/api/matches", {"players": list(players), **cfg})
    return st["match_id"]


def test_rules_dialog_on_start_screen_follows_form(page, server):
    page.goto(f"{server}/alt")
    page.click("#new-game")
    page.wait("!document.getElementById('profiles-open').disabled")
    page.js("""(() => { const f = document.getElementById('new'); f.start_score.value = '301'; f.in_rule.value = 'DOUBLE';
      f.out_rule.value = 'MASTER'; f.legs_to_win_set.value = '3'; })()""")
    page.click("#rules-open")
    page.wait("document.getElementById('rules-dialog').open")
    body = page.js("document.getElementById('rules-body').textContent")
    assert "301" in body and "Double In" in body and "Master Out" in body and "141" in body
    page.click("#rules-close")
    page.wait("!document.getElementById('rules-dialog').open")


def test_rules_dialog_in_game_has_no_layout_shift(page, server):
    mid = game(server, start_score=301, in_rule="DOUBLE", out_rule="DOUBLE")
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    before = stable_layout(page)
    page.open_game_menu("#rules-open")
    page.wait("document.getElementById('rules-dialog').open")
    assert page.js(LAYOUT) == before
    body = page.js("document.getElementById('rules-body').textContent")
    assert "301" in body and "Double In" in body and "141" in body
    page.click("#rules-close")
    page.wait("!document.getElementById('rules-dialog').open")
    assert page.js(LAYOUT) == before


def test_rules_in_game_use_config_from_start_form(page, server):
    page.goto(f"{server}/alt")
    page.click("#new-game")
    page.wait("!document.getElementById('profiles-open').disabled")
    page.js("""(() => { const f = document.getElementById('new'); f.p1.value = 'Anna'; f.p2.value = 'Ben';
      f.start_score.value = '701'; f.in_rule.value = 'MASTER'; })()""")
    page.click("#new button[type=submit]")
    page.wait("!document.getElementById('game').hidden")
    page.open_game_menu("#rules-open")
    page.wait("document.getElementById('rules-dialog').open")
    body = page.js("document.getElementById('rules-body').textContent")
    assert "701" in body and "Master In" in body and "521" in body


def test_rules_in_game_come_from_server_in_fresh_profile(page, server):
    mid = game(server, start_score=301, in_rule="DOUBLE", out_rule="MASTER")
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    assert page.js("localStorage.getItem('localdarts.matchconfigs.v1')") is None
    page.open_game_menu("#rules-open")
    page.wait("document.getElementById('rules-dialog').open")
    body = page.js("document.getElementById('rules-body').textContent")
    assert "301" in body and "Double In" in body and "Master Out" in body
    assert "nicht bekannt" not in page.js("document.getElementById('rules-note').textContent")


def test_display_options_apply_and_survive_reload(page, server):
    mid = game(server)
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    base = page.js("parseFloat(getComputedStyle(document.querySelector('.name')).fontSize)")
    before_state = call(server, "GET", f"/api/matches/{mid}")
    page.open_game_menu("#display-open")
    page.wait("document.getElementById('display-dialog').open")
    page.js("""(() => { const s = document.getElementById('opt-font'); s.value = '150'; s.dispatchEvent(new Event('change', {bubbles: true}));
      const c = document.getElementById('opt-contrast'); c.checked = true; c.dispatchEvent(new Event('change', {bubbles: true}));
      const m = document.getElementById('opt-motion'); m.value = 'on'; m.dispatchEvent(new Event('change', {bubbles: true})); })()""")
    classes = "[...document.documentElement.classList].sort().join(' ')"
    page.wait(f"{classes} === 'fs-150 hc rm'")
    assert page.js("parseFloat(getComputedStyle(document.querySelector('.name')).fontSize)") > base * 1.4
    page.click("#display-close")
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    assert page.js(classes) == "fs-150 hc rm"
    page.open_game_menu("#display-open")
    assert page.js("document.getElementById('opt-font').value") == "150"
    assert page.js("document.getElementById('opt-contrast').checked") is True
    assert page.js("document.getElementById('opt-motion').value") == "on"
    assert call(server, "GET", f"/api/matches/{mid}") == before_state  # Optionen ändern keinen Spielstand


def test_header_contrast_toggle_shares_the_saved_display_setting(page, server):
    page.goto(f"{server}/alt")
    page.wait("!document.getElementById('profiles-open').disabled")
    toggle = "document.getElementById('contrast-toggle')"
    pressed = f"{toggle}.getAttribute('aria-pressed')"
    contrast = "document.documentElement.classList.contains('hc')"
    checked = "document.getElementById('opt-contrast').checked"
    dialog_open = "document.getElementById('display-dialog').open"
    assert page.js(f"{toggle} === document.getElementById('display-open').nextElementSibling && "
                   f"{toggle}.getClientRects().length > 0 && {pressed} === 'false'")

    page.click("#contrast-toggle")
    assert page.js(f"{contrast} && !{dialog_open} && {pressed} === 'true'")
    page.goto(f"{server}/alt?reload=contrast")
    page.wait(f"location.search === '?reload=contrast' && {contrast} && {pressed} === 'true'")
    page.click("#overview-display")
    assert page.js(f"{dialog_open} && {checked}")
    page.click("#opt-contrast")
    assert page.js(f"!{contrast} && {pressed} === 'false'")
    page.click("#display-close")
    page.goto(f"{server}/alt?reload=contrast-off")
    page.wait("location.search === '?reload=contrast-off' && !document.getElementById('profiles-open').disabled")
    assert page.js(f"!{contrast} && {pressed} === 'false'")


def test_default_options_without_storage(page, server):
    mid = game(server)
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    assert page.js("document.documentElement.className") in ("", "rm")  # rm nur bei Systemvorgabe
    assert page.js("localStorage.clear(), 1") == 1
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    assert not page.js("document.documentElement.classList.contains('hc')")


def test_corrupt_storage_falls_back_to_defaults(page, server):
    mid = game(server)
    page.goto(f"{server}/alt?match={mid}")
    page.js("localStorage.setItem('localdarts.display.v1', '{kaputt')")
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 2")
    assert not page.js("document.documentElement.classList.contains('hc') || document.documentElement.classList.contains('fs-150')")


def test_compact_cards_are_one_row_and_keep_active_highlight(page, server):
    mid = game(server, players=("Anna", "Ben", "Cleo", "Dirk"))
    page.goto(f"{server}/alt?match={mid}&cards=compact")
    page.wait("document.querySelectorAll('.card').length === 4")
    assert page.js("document.getElementById('players').classList.contains('compact')")
    assert page.js("document.querySelector('.card.active .name').textContent.includes('Anna')")
    rows = json.loads(page.js("""JSON.stringify([...document.querySelectorAll('.card')].map((c) => {
      const n = c.querySelector('.name').getBoundingClientRect(), r = c.querySelector('.rest').getBoundingClientRect(),
        l = c.querySelector('.legs').getBoundingClientRect();
      return [Math.abs(n.top + n.height / 2 - (r.top + r.height / 2)) < n.height, Math.abs(l.top + l.height / 2 - (r.top + r.height / 2)) < r.height,
        c.getBoundingClientRect().right <= innerWidth];
    }))"""))
    assert all(all(row) for row in rows)
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 4")
    assert not page.js("document.getElementById('players').classList.contains('compact')")
