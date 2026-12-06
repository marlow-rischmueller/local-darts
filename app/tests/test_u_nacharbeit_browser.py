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


@pytest.mark.parametrize("count", [3, 6])
def test_cricket_marks_large_and_dead_number_marked(page, server, count):
    names = tuple(f"Spieler {i}" for i in range(1, count + 1))
    mid = create(server, "cricket-standard-v1", players=names)
    # Alle schließen die 20; danach ist sie tot, die 19 bleibt offen.
    for i in range(count):
        record(server, mid, f"t20-{i}", "T20")
        visit_id = state(server, mid)["current_visit_id"]
        call(server, "POST", f"/api/matches/{mid}/commands", {"type": "manual_next", "command_id": f"n{i}", "visit_id": visit_id})
    open_neu(page, server, f"#/spiel/{mid}", size=(1080, 1920))
    if count == 3:  # Karten mit Marks je Spieler
        page.wait("!!document.querySelector('.p-marks .mark')", "Marks auf den Karten")
        assert page.js("document.querySelectorAll('.p-marks .mark[data-target=\"20\"].dead').length") == 3
        assert page.js("document.querySelectorAll('.p-marks .mark[data-target=\"19\"].dead').length") == 0
        assert page.js("parseFloat(getComputedStyle(document.querySelector('.p-marks .mark b')).fontSize)") >= 22
        no_errors(page)
        return
    page.wait("!!document.querySelector('#g-cricket')", "Cricket-Tabelle")
    row20 = "[...document.querySelectorAll('#g-cricket tbody tr')].find((r) => r.cells[0].firstChild.textContent === '20')"
    row19 = "[...document.querySelectorAll('#g-cricket tbody tr')].find((r) => r.cells[0].firstChild.textContent === '19')"
    assert page.js(f"{row20}.classList.contains('dead')")
    assert page.js(f"{row20}.cells[0].textContent.includes('tot')")
    assert page.js(f"{row20}.cells[1].getAttribute('aria-label')") == "geschlossen, tot"
    assert not page.js(f"{row19}.classList.contains('dead')")
    assert page.js("[...document.querySelectorAll('#g-cricket tbody tr.dead')].map((r) => r.dataset.dead)") == ["true"]
    # Marks deutlich größer als bisher (.85rem ≈ 14 px)
    assert page.js(f"parseFloat(getComputedStyle({row19}.cells[1]).fontSize)") >= 24
    no_errors(page)
