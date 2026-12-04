"""Ein K.-o. mit vier Teilnehmern über die Produktnavigation in Edge."""

import httpx

from test_profiles import finish
from test_tournaments import FINISH_VISITS
from test_ui_flows import edge, page, pytestmark, server  # noqa: F401


def test_four_participants_play_through_to_tournament_winner(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    page.goto(server + "/alt")
    page.click("#overview-tournaments")
    page.wait("!document.querySelector('#tournament-new').disabled")
    page.click("#tournament-new")
    page.wait("!document.querySelector('#tournament-create').disabled")
    for seed, name in enumerate(("Anna", "Ben", "Cem", "Dana"), 1):
        page.js(f"document.querySelector('#tournament-guest-{seed}').value = '{name}'")
    page.js("document.querySelector('#tournament-form [name=start_score]').value = '301'")
    page.click("#tournament-create")
    page.wait("!document.querySelector('#tournament-bracket').hidden")
    assert page.js("document.querySelectorAll('#tournament-rounds li').length") == 3
    names = [("Anna", "Dana"), ("Ben", "Cem"), ("Anna", "Ben")]
    with httpx.Client(base_url=server) as client:
        for expected in names:
            page.click("#tournament-next")
            page.wait("!document.querySelector('#game').hidden")
            mid = page.js("new URLSearchParams(location.search).get('match')")
            assert list(client.get(f"/api/matches/{mid}").json()["scores"]) == list(expected)
            finish(client, mid, FINISH_VISITS)
            page.wait("!document.querySelector('#tournament-return').hidden")
            page.click("#tournament-return")
            page.wait("!document.querySelector('#tournament-bracket').hidden")
    page.wait("document.querySelector('#tournament-winner').textContent.includes('Anna')")
    assert page.js("document.querySelector('#tournament-next').hidden")
    page.goto(server + "/alt")
    page.click("#overview-tournaments")
    page.wait("document.querySelector('#tournament-list button') !== null")
    page.click("#tournament-list button")
    page.wait("document.querySelector('#tournament-winner').textContent.includes('Anna')")
    assert page.js("document.documentElement.scrollWidth <= innerWidth")
