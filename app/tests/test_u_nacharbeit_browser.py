"""HW3-Nacharbeit Oberfläche (U4 Überworfen, U5 Browser-Zurück, U6 Cricket-Marks) in echtem Firefox."""
from __future__ import annotations

import pytest

from test_neu_browser import no_errors, open_neu
from test_neu2_browser import create
from test_ui_flows import call, server, state  # noqa: F401

pytestmark = pytest.mark.browser


def record(server, mid, command_id, segment):
    visit_id = state(server, mid)["current_visit_id"]
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": command_id, "visit_id": visit_id, "segment": segment, "source": "MANUELL"})


def test_bust_is_clearly_visible_in_game_area(page, server):
    mid = create(server, "x01-v1", start_score=20)
    record(server, mid, "d1", "T20")
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("!!document.querySelector('#g-players .player[data-bust=true] .p-bust')", "Überworfen am Spielerfeld")
    assert page.js("document.querySelector('.player[data-bust=true] .p-bust').textContent") == "Überworfen"
    assert page.js("document.querySelector('#g-visit .vsum').textContent") == "Überworfen"
    # ruhig: keine Animation am Hinweis
    assert page.js("getComputedStyle(document.querySelector('.p-bust')).animationName") == "none"
    assert page.js("document.querySelector('.p-bust').getBoundingClientRect().height") > 20
    # Weiter: der nächste Spieler ist ohne Überworfen-Markierung
    page.click("#g-visit [data-g=next]")
    page.wait("!document.querySelector('.player[data-bust=true]')", "Markierung weg")
    no_errors(page)


def test_system_menus_do_not_add_history_entries(page, server):
    mid = create(server, "x01-v1")
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("!!document.querySelector('#g-menu')", "Spiel offen")
    page.click("#g-menu")
    page.click("#g-menu-box [data-g=service]")
    page.wait("location.hash.startsWith('#/system/service/')", "Service")
    for tab in ("kameras", "kalibrierung", "beenden"):
        link = f".tabs a[href='#/system/{tab}']"
        page.wait(f"!!document.querySelector({link!r})", f"Reiter {tab}")
        page.click(link)
        page.wait(f"location.hash === '#/system/{tab}'", f"Reiter {tab} offen")
    page.js("history.back()")
    page.wait(f"location.hash === '#/spiel/{mid}' && !!document.querySelector('#g-board')", "Zurück führt direkt ins Spiel")
    no_errors(page)


