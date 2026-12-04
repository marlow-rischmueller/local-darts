"""Kamera-Auswahl und Regelablauf in Edge mit simulierten Würfen."""

from uuid import uuid4

import pytest

from test_correction_browser import client_of, mouse_click, settle_layout
from test_profiles_browser import started_config
from test_start_order_browser import open_lineup, pick_order
from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


def start_camera_bull_off(page, server, *, teams=False):
    open_lineup(page, server, ("Anna", "Ben", "Cem", "Dana") if teams else ("Anna", "Ben"))
    if teams:
        page.click("#team-mode")
    pick_order(page, "bull")
    page.click("#start-play")
    page.click_text("#bull-off-choices button", "Mit Kamera")
    config = started_config(page, server)
    assert config["rules_version"] == "bull-off-v1"
    page.wait("document.body.innerText.includes('Vorschau – Messgenauigkeit noch nicht abgenommen (RULE-004)')")
    return config["match_id"]


def throw(page, server, mid, name, segment, position):
    page.wait(f"document.getElementById('bull-off-live').innerText.includes('{name} ist dran')")
    path = f"/api/matches/{mid}"
    state = call(server, "GET", path)
    call(server, "POST", f"{path}/commands", {
        "type": "record_dart", "command_id": uuid4().hex, "visit_id": state["current_visit_id"],
        "segment": segment, "position": position,
    })
    page.wait("document.getElementById('bull-off-live').innerText.includes('mm')")
    page.wait("!document.getElementById('next').disabled")
    page.click("#next")
    page.wait(f"!document.getElementById('bull-off-live').innerText.includes('{name} ist dran')")


@pytest.mark.parametrize("teams", [False, True])
def test_apply_starts_regular_game_in_camera_order(page, server, teams):
    mid = start_camera_bull_off(page, server, teams=teams)
    first, second = ("Team A", "Team B") if teams else ("Anna", "Ben")
    throw(page, server, mid, first, "D25", [3, 0])
    throw(page, server, mid, second, "D25", [5, 0])
    page.wait("document.getElementById('bull-off-live').innerText.includes('Nachwurf')")
    throw(page, server, mid, first, "S25", [13, 0])
    throw(page, server, mid, second, "D25", [1, 0])
    assert page.js(f"document.getElementById('bull-off-rank').innerText.indexOf('{second}') < "
                   f"document.getElementById('bull-off-rank').innerText.indexOf('{first}')")
    page.click("#bull-off-apply")
    page.wait(f"new URLSearchParams(location.search).get('match') !== '{mid}'")
    config = started_config(page, server)
    assert config["rules_version"] == "x01-v1"
    if teams:
        assert config["teams"] == [{"name": "Team B", "players": ["Ben", "Dana"]},
                                   {"name": "Team A", "players": ["Anna", "Cem"]}]
    else:
        assert config["players"] == ["Ben", "Anna"]
    assert call(server, "GET", f"/api/matches/{config['match_id']}")["current_player"] == "Ben"
    assert call(server, "GET", f"/api/matches/{mid}")["status"] == "BEENDET"


def test_cancel_camera_bull_off_aborts_and_returns_to_start(page, server):
    mid = start_camera_bull_off(page, server)
    page.click("#rules-open")
    page.wait("document.getElementById('rules-dialog').open")
    assert page.js("document.getElementById('rules-title').textContent") == "Ausbullen mit Kamera"
    page.click("#rules-close")
    page.click("#bull-off-live-cancel")
    page.wait("!document.getElementById('start').hidden && !document.getElementById('start-play').disabled")
    assert page.js("document.getElementById('new').p1.value") == "Anna"
    assert call(server, "GET", f"/api/matches/{mid}")["status"] == "ABGEBROCHEN"
    assert len(call(server, "GET", "/api/matches")["matches"]) == 1


def test_board_click_repairs_missing_position_and_finished_result_can_be_applied_after_reload(page, server):
    mid = start_camera_bull_off(page, server)
    page.click_text("#numbers button", "20")
    page.wait("document.getElementById('turn-instruction').textContent.includes('Position fehlt')")
    assert page.js("document.getElementById('next').disabled")
    page.click("#slots .slot")
    page.js("document.querySelector('#board-host svg.dartboard').scrollIntoView({block: 'center'})")
    settle_layout(page)
    mouse_click(page, client_of(page, [0, 30]))
    page.wait("!document.getElementById('next').disabled && !!document.querySelector('#board-host .position-point')")
    page.click("#next")
    throw(page, server, mid, "Ben", "S20", [40, 0])
    page.goto(f"{server}/alt?match={mid}")
    page.wait("!document.getElementById('bull-off-apply').hidden")
    page.click("#slots .slot")
    page.js("document.querySelector('#board-host svg.dartboard').scrollIntoView({block: 'center'})")
    settle_layout(page)
    mouse_click(page, client_of(page, [0, 0]))
    page.wait("document.querySelector('#bull-off-rank li').innerText.startsWith('Ben · D25')")
    page.click("#bull-off-apply")
    page.wait(f"new URLSearchParams(location.search).get('match') !== '{mid}'")
    assert started_config(page, server)["players"] == ["Ben", "Anna"]
