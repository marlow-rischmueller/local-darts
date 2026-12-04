"""Vorschaumodi A2 auf dem Hochkant-TV und der gemeinsamen alten Spielerkarte."""

import pytest

from test_bingo_golf_browser import record
from test_neu2_browser import open_game
from test_neu_browser import no_errors, open_neu
from test_ui_flows import call, edge, page, server, state  # noqa: F401


pytestmark = pytest.mark.browser


def create(server, version, match_id, players):
    return call(server, "POST", "/api/matches", {
        "match_id": match_id, "rules_version": version, "players": players,
    })["match_id"]


def test_treasure_preview_and_each_hint_on_the_portrait_tv(page, server):
    open_neu(page, server)
    link = 'a[href="#/setup/treasure-hunt"]'
    page.wait(f"document.querySelector({link!r})?.textContent.includes('Vorschau')", "Schatzsuche als Vorschau")
    mid = create(server, "treasure-hunt-v1", "schatz-beispiel", ["Anna"])
    open_game(page, server, mid)
    page.cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
    for code, hint in [("T18", "Warm · richtiger Ring"), ("D4", "Heiß · falscher Ring"), ("T13", "Schatz gehoben · 10 Punkte")]:
        record(server, mid, code)
        page.wait(f"document.querySelector('.dart-feedback li:last-child')?.textContent.includes({hint!r})", hint)
    assert page.js("document.querySelectorAll('.dart-feedback li').length") == 3
    assert page.js("parseFloat(getComputedStyle(document.querySelector('.dart-feedback li')).fontSize)") >= 24
    assert page.js("document.querySelector('#view').scrollWidth === document.querySelector('#view').clientWidth")
    no_errors(page)


def test_space_board_shared_card_and_cooperative_result(page, server):
    mid = create(server, "space-defense-v1", "weltraum-beispiel", ["Anna", "Ben"])
    open_game(page, server, mid)
    page.cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
    assert page.js("[...document.querySelectorAll('[data-arcade-object=attacker] text')].map(e => e.textContent)") == ["1", "1"]
    record(server, mid, "T18")
    page.wait("document.querySelectorAll('[data-arcade-object=attacker]').length === 1", "Angreifer vom Board entfernt")
    assert page.js("document.querySelector('#g-players').textContent.includes('3 Leben')")
    assert page.js("document.querySelectorAll('#g-players .p-score').length") == 1
    assert page.js("document.querySelector('#g-players .p-score').textContent") == "10"

    page.goto(server + "/alt")
    page.wait("!!document.querySelector('#overview [data-action=resume], #overview [data-resume]') || !!document.querySelector('#players .active .legs')", "Alte Spielerkarte oder Wiederaufnahme")
    page.js("document.querySelector('#overview [data-action=resume], #overview [data-resume]')?.click()")
    page.wait("document.querySelector('#players .active .legs')?.textContent.includes('3 Leben')", "Gemeinsame Karte mit Leben")
    for index in range(10):
        current = state(server, mid)
        call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "manual_next", "command_id": f"a2-next-{index}", "visit_id": current["current_visit_id"],
        })
    open_neu(page, server, f"#/sieg/{mid}")
    page.wait("document.querySelector('#wn')?.textContent === 'Basis verloren'", "Kooperatives Ergebnis")
    assert page.js("document.querySelector('.cooperative-result').textContent.includes('10 Punkte')")
    assert page.js("document.querySelector('.cooperative-result').textContent.includes('Runde 6')")
    no_errors(page)
