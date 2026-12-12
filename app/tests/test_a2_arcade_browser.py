"""Arcade-Modi A2 auf dem Hochkant-TV und der gemeinsamen alten Spielerkarte."""

import pytest

from test_bingo_golf_browser import record
from test_neu_browser import HOOKS, field_click, no_errors
from test_ui_flows import call, server, state  # noqa: F401


pytestmark = pytest.mark.browser


def create(server, version, match_id, players):
    return call(server, "POST", "/api/matches", {
        "match_id": match_id, "rules_version": version, "players": players,
    })["match_id"]


def portrait(page, server, route):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source=HOOKS)
    page.cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
    page.goto(f"{server}/#/{route}")


def advance(server, mid):
    current = state(server, mid)
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "manual_next", "command_id": f"a2-next-{current['revision']}", "visit_id": current["current_visit_id"],
    })


def open_alt_match(page, server):
    page.goto(server + "/alt")
    page.wait("!!document.querySelector('#resume-list .resume-btn')", "Wiederaufnahme in der alten UI")
    page.click("#resume-list .resume-btn")


def test_treasure_preview_and_each_hint_on_the_portrait_tv(page, server):
    portrait(page, server, "start")
    link = 'a[href="#/setup/treasure-hunt"]'
    page.wait(f"document.querySelector({link!r})&& !document.querySelector({link!r}).textContent.includes('Vorschau')", "Schatzsuche freigegeben")
    mid = create(server, "treasure-hunt-v1", "schatz-beispiel", ["Anna"])
    page.goto(f"{server}/#/spiel/{mid}")
    page.wait("!!document.querySelector('#g-players .player')", "Spiel offen")
    for code, hint in [("T18", "Warm · richtiger Ring"), ("D4", "Heiß · falscher Ring"), ("T13", "Schatz gehoben · 10 Punkte")]:
        record(server, mid, code)
        page.wait(f"document.querySelector('.dart-feedback li:last-child')?.textContent.includes({hint!r})", hint)
    assert page.js("document.querySelectorAll('.dart-feedback li').length") == 3
    assert page.js("parseFloat(getComputedStyle(document.querySelector('.dart-feedback li')).fontSize)") >= 24
    assert page.js("document.querySelector('#view').scrollWidth === document.querySelector('#view').clientWidth")
    no_errors(page)
    open_alt_match(page, server)
    page.wait("document.querySelector('#players .active .legs')?.textContent.includes('1 Schatz gehoben')", "Schatz auf der gemeinsamen Karte")


def test_space_board_shared_card_and_cooperative_result(page, server):
    mid = create(server, "space-defense-v1", "weltraum-beispiel", ["Anna", "Ben"])
    portrait(page, server, f"spiel/{mid}")
    page.wait("document.querySelectorAll('[data-arcade-object=attacker]').length === 2", "Zwei Angreifer")
    assert page.js("[...document.querySelectorAll('[data-arcade-object=attacker] text')].map(e => e.textContent)") == ["1", "1"]
    record(server, mid, "T18")
    page.wait("document.querySelectorAll('[data-arcade-object=attacker]').length === 1", "Angreifer vom Board entfernt")
    assert page.js("document.querySelector('#g-players').textContent.includes('3 Leben')")
    assert page.js("document.querySelectorAll('#g-players .p-score').length") == 1
    assert page.js("document.querySelector('#g-players .p-score').textContent") == "10"
    advance(server, mid)
    advance(server, mid)
    page.wait("document.querySelector('[data-arcade-object=attacker] text')?.textContent === '2'", "Angreifer im äußeren Single")

    open_alt_match(page, server)
    page.wait("document.querySelector('#players .active .legs')?.textContent.includes('3 Leben')", "Gemeinsame Karte mit Leben")
    for _ in range(8):
        advance(server, mid)
    page.goto(f"{server}/#/sieg/{mid}")
    page.wait("document.querySelector('#wn')?.textContent === 'Basis verloren'", "Kooperatives Ergebnis")
    assert page.js("document.querySelector('.cooperative-result').textContent.includes('10 Punkte')")
    assert page.js("document.querySelector('.cooperative-result').textContent.includes('Runde 6')")
    final = state(server, mid)["current_visit_id"]
    page.click("#result-correction summary")
    page.click("#result-correction a")
    page.wait("document.querySelector('#g-visit [data-g=chip]')?.textContent === 'T18'", "Dart aus der früheren Aufnahme")
    page.js("document.querySelector('#g-visit [data-g=chip]').focus()")
    page.click("#g-visit [data-g=chip]")
    field_click(page, 57.65, 18)  # inneres Single 18 per Tippen auf das Board
    page.wait("document.querySelector('[data-g=next]')?.disabled === false", "Schlussaufnahme erneut geöffnet")
    reopened = state(server, mid)
    assert reopened["status"] == "LAEUFT" and reopened["current_visit_id"] == final
    assert reopened["presentation"]["cooperative"]["points"] == 0
    assert reopened["darts"][0]["segment"] == "S18" and reopened["darts"][0]["corrected_position"]
    assert sum(v * v for v in reopened["darts"][0]["corrected_position"]) ** 0.5 < 99.4  # inneres Single
    no_errors(page)
