"""U-Neu Teil 3: Kamera-Ausbullen, Bestätigungsmodus und Service in der neuen Oberfläche (Edge, CDP, simulierte Würfe)."""
from __future__ import annotations

import json
from uuid import uuid4

import pytest

from test_neu_browser import board_click, no_errors, open_neu
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser


def add_guests(page, *names):
    for name in names:
        page.click("[data-act=add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-guest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")


def start_camera_bull_off(page, server, names=("Anna", "Ben"), teams=False):
    open_neu(page, server, "#/setup/x01")
    page.wait("!!document.querySelector('[data-setup=x01]')", "Setup")
    if teams:
        page.click("[data-act=teams][data-val='1']")
    add_guests(page, *names)
    page.click("[data-act=opt][data-name=start_score][data-val='301']")
    page.wait("!document.querySelector('[data-act=bull]').disabled", "Ausbullen möglich")
    page.click("[data-act=bull]")
    page.wait("document.querySelector('#dlg').open", "Ausbullen offen")
    page.click("[data-bull=camera]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g-bull .bullpanel')", "Kamera-Ausbullen offen")
    mid = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{mid}/config")["rules_version"] == "bull-off-v1"
    assert "RULE-004" in page.js("document.querySelector('#g-bull').textContent")
    return mid


def throw(page, server, mid, name, segment, position):
    page.wait(f"document.querySelector('#g-bull-turn')?.textContent.includes({(name + ' ist dran')!r})", f"{name} dran")
    path = f"/api/matches/{mid}"
    st = call(server, "GET", path)
    call(server, "POST", f"{path}/commands", {"type": "record_dart", "command_id": uuid4().hex,
                                             "visit_id": st["current_visit_id"], "segment": segment, "position": position})
    page.wait("document.querySelector('#g-bull-dist')?.textContent.includes('mm')", "Abstand sichtbar")
    page.wait("!document.querySelector('#g-visit [data-g=next]').disabled", "Weiter möglich")
    page.click("#g-visit [data-g=next]")
    page.wait(f"!document.querySelector('#g-bull-turn')?.textContent.includes({(name + ' ist dran')!r})", f"{name} fertig")


def live(page, payload):
    page.wait("window.__sockets.some((s) => s.readyState === 1)", "WebSocket offen")
    page.js(f"""(() => {{ const ws = window.__sockets.find((s) => s.readyState === 1);
      ws.dispatchEvent(new MessageEvent('message', {{ data: JSON.stringify({{ type: 'live', live: {json.dumps(payload)} }}) }})); }})()""")


@pytest.mark.parametrize("teams", [False, True])
def test_camera_bull_off_applies_order_and_starts_game(page, server, teams):
    names = ("Anna", "Ben", "Cem", "Dana") if teams else ("Anna", "Ben")
    mid = start_camera_bull_off(page, server, names, teams=teams)
    first, second = ("Team A", "Team B") if teams else ("Anna", "Ben")
    # Live-Hinweis im Klartext, ohne „sicher/unsicher“ (E-135)
    hint = "Board leer? Darts entfernen und Hand weg – Leerbild wird automatisch übernommen."
    if state(server, mid)["mode"] != "AUTOMATIK_FREI":
        call(server, "POST", f"/api/matches/{mid}/commands", {"type": "set_mode", "command_id": uuid4().hex, "mode": "AUTOMATIK_FREI"})
    live(page, {"enabled": True, "reference_hint": hint, "board_evidence": "leerbild_bestaetigen"})
    page.wait(f"document.querySelector('#g-status').textContent.includes({json.dumps(hint)})", "Live-Hinweis")
    live(page, {"enabled": True})
    throw(page, server, mid, first, "D25", [3, 0])
    throw(page, server, mid, second, "D25", [5, 0])
    page.wait("document.querySelector('#g-bull-turn').textContent.includes('Nachwurf')", "Nachwurf")
    throw(page, server, mid, first, "S25", [13, 0])
    throw(page, server, mid, second, "D25", [1, 0])
    page.wait("!!document.querySelector('[data-g=bull-apply]')", "Übernehmen möglich")
    rank = page.js("document.querySelector('#g-bull-rank').innerText")
    assert rank.index(second) < rank.index(first)
    assert location_is(page, f"#/spiel/{mid}")  # kein Sprung zur Siegseite
    text = page.js("document.querySelector('#g').innerText").upper().replace("SICHERUNG", "")
    assert "SICHER" not in text
    page.click("[data-g=bull-apply]")
    page.wait(f"location.hash.startsWith('#/spiel/') && location.hash !== '#/spiel/{mid}' && !!document.querySelector('#g .player')", "Spiel gestartet")
    new = page.js("location.hash.split('/')[2]")
    config = call(server, "GET", f"/api/matches/{new}/config")
    assert config["rules_version"] == "x01-v1" and config["start_score"] == 301
    if teams:
        assert config["teams"] == [{"name": "Team B", "players": ["Ben", "Dana"]}, {"name": "Team A", "players": ["Anna", "Cem"]}]
    else:
        assert config["players"] == ["Ben", "Anna"]
    assert state(server, new)["current_player"] == "Ben"
    assert state(server, mid)["status"] == "BEENDET"
    assert page.js("localStorage.getItem('localdarts.neu.bullOffSetup.v1')") == "null"
    no_errors(page)


def location_is(page, hash_):
    return page.js("location.hash") == hash_


def test_camera_bull_off_cancel_returns_to_setup(page, server):
    mid = start_camera_bull_off(page, server)
    page.click("#g-menu")
    page.click("[data-g=rules]")
    page.wait("document.querySelector('#dlg').open", "Regeln")
    assert page.js("document.querySelector('#dlg-t').textContent") == "Ausbullen mit Kamera"
    page.click("#dlg-no")
    page.click("[data-g=bull-cancel]")
    page.wait("location.hash === '#/setup/x01' && !!document.querySelector('[data-guest]')", "zurück im Setup")
    assert page.js("[...document.querySelectorAll('[data-guest]')].map((i) => i.value)") == ["Anna", "Ben"]
    assert state(server, mid)["status"] == "ABGEBROCHEN"
    no_errors(page)


def test_camera_bull_off_missing_position_repaired_by_board_click_and_after_reload(page, server):
    mid = start_camera_bull_off(page, server)
    st = state(server, mid)
    call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": uuid4().hex,
                                                           "visit_id": st["current_visit_id"], "segment": "S20", "source": "MANUELL"})
    page.wait("document.querySelector('#g-status').textContent.includes('Position fehlt')", "Position fehlt")
    assert page.js("document.querySelector('#g-status').classList.contains('warn')")
    page.click("#g-visit [data-g=chip][data-i='0']")
    board_click(page, 0, 30)
    page.wait("!document.querySelector('#g-status').textContent.includes('Position fehlt')", "Position nachgetragen")
    page.click("#g-visit [data-g=next]")
    throw(page, server, mid, "Ben", "S20", [40, 0])
    page.wait("!!document.querySelector('[data-g=bull-apply]')", "Ergebnis")
    # Neu laden: Ergebnis bleibt, Position nach Ende korrigierbar, Übernahme möglich
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("!!document.querySelector('[data-g=bull-apply]') && !!document.querySelector('#g-visit [data-g=chip]')", "nach Neuladen")
    page.click("#g-visit [data-g=chip][data-i='0']")
    board_click(page, 0, 0)
    page.wait("document.querySelector('#g-bull-rank li')?.innerText.startsWith('Ben · Bull')", "korrigiert")
    page.click("[data-g=bull-apply]")
    page.wait(f"location.hash.startsWith('#/spiel/') && location.hash !== '#/spiel/{mid}'", "Spiel gestartet")
    new = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{new}/config")["players"] == ["Ben", "Anna"]
    no_errors(page)
