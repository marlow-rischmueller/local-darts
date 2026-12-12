"""Zielflotten auf dem Hochkant-TV, Ergebniskorrektur und gemeinsame alte Karte."""

import pytest

from test_a2_arcade_browser import advance, open_alt_match, portrait
from test_bingo_golf_browser import record
from test_neu_browser import field_click, no_errors
from test_ui_flows import call, server, state  # noqa: F401


pytestmark = pytest.mark.browser


def create(server, mid, players, difficulty="EINFACH"):
    return call(server, "POST", "/api/matches", {
        "match_id": mid, "rules_version": "battleship-v1", "players": players, "difficulty": difficulty,
    })["match_id"]


def test_fleets_options_and_split_ring_correction_on_portrait_tv(page, server):
    portrait(page, server, "start")
    link = 'a[href="#/setup/battleship"]'
    page.wait(f"document.querySelector({link!r})&& !document.querySelector({link!r}).textContent.includes('Vorschau')", "Modus im Startmenü")
    page.click(link)
    page.wait("document.querySelectorAll('[data-name=difficulty]').length === 3", "Drei Stufen")
    assert page.js("document.querySelector('[data-name=difficulty][aria-pressed=true]').textContent") == "Einfach"

    mid = create(server, "schiffe-tv", ["Anna", "Ben"], "SCHWER")
    page.goto(f"{server}/#/spiel/{mid}")
    page.wait("document.querySelector('#g-board')?.getAttribute('aria-label').includes('Ben')", "Zielflotte Ben")
    assert page.js("document.querySelector('[data-fleet=Anna] svg') !== null")
    assert page.js("document.querySelectorAll('[data-fleet-status]').length") == 0
    for code in ("D16", "T16", "S16"):
        record(server, mid, code)
    page.wait("document.querySelectorAll('#g-board [data-fleet-status=sighted]').length === 1", "Schiff gesichtet")
    assert page.js("document.querySelectorAll('#g-board [data-fleet-status=water]').length") == 2
    assert page.js("getComputedStyle(document.querySelector('[data-fleet-status=water]')).fill") == "rgb(33, 113, 204)"
    assert page.js("getComputedStyle(document.querySelector('[data-fleet-status=hit]')).fill") == "rgb(200, 56, 61)"
    page.click('#g-visit [data-g=chip][data-i="2"]')
    field_click(page, 57.65, 16)  # inneres Single 16 per Tippen auf das Board
    page.wait("document.querySelectorAll('#g-board [data-fleet-status=sunk]').length === 2", "Zerstörer versenkt")
    assert state(server, mid)["darts"][-1]["corrected_position"]
    assert page.js("document.querySelector('#view').scrollWidth === document.querySelector('#view').clientWidth")
    advance(server, mid)
    page.wait("document.querySelector('[data-fleet=Ben] figcaption')?.textContent.includes('Zerstörer versenkt')", "Ben als Nebenboard")
    no_errors(page)

    open_alt_match(page, server)
    page.wait("document.querySelector('#players').textContent.includes('Flotte Ben · 1/5 Schiffe versenkt')", "Gemeinsame Karte")


def test_easy_result_shows_fleets_and_reopens_for_correction(page, server):
    mid = create(server, "schiffe-beispiel", ["A", "B"])
    for code in ("T9", "T1", "T3"):
        record(server, mid, code)
    advance(server, mid)
    portrait(page, server, f"sieg/{mid}")
    page.wait("document.querySelector('#wn')?.textContent === 'A'", "Ergebnis")
    assert page.js("document.querySelectorAll('[data-fleet] svg').length") == 2
    assert page.js("document.querySelectorAll('[data-fleet=\"B\"] [data-fleet-status=sunk]').length") == 9
    page.click("#result-correction summary")
    page.click("#result-correction a")
    page.wait("document.querySelectorAll('#g-visit [data-g=chip]').length === 3", "Schlussaufnahme")
    page.click('#g-visit [data-g=chip][data-i="2"]')
    field_click(page, 166, 3)  # Double 3 per Tippen auf das Board
    page.wait("document.querySelector('[data-g=next]')?.disabled === false", "Aufnahme wieder offen")
    assert state(server, mid)["status"] == "LAEUFT"
    no_errors(page)
