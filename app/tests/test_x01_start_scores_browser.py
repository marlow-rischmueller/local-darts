import pytest

from test_neu_browser import open_neu
from test_profiles_browser import set_field, started_config
from test_start_order_browser import open_lineup, pick_order
from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


def test_old_setup_free_start_and_handicap_follows_player(page, server):
    open_lineup(page, server, ("Anna", "Ben"))
    assert page.js("!document.querySelector('#start-handicap').open")
    page.click_text("#start-x01-options .start-score-choices button", "701")
    assert page.js("document.querySelector('#new input[name=start_score]').value") == "701"
    set_field(page, "#new input[name=start_score]", "1")
    assert not page.js("document.querySelector('#new input[name=start_score]').validity.valid")
    set_field(page, "#new input[name=start_score]", "100001")
    page.click("#start-handicap summary")
    set_field(page, "#new [data-handicap-slot='2']", "301")
    pick_order(page, "manual")
    page.click("#start-order-list li:first-child button[aria-label='Anna nach unten']")
    page.click("#start-play")
    config = started_config(page, server)
    assert config["players"] == ["Ben", "Anna"]
    assert config["start_score"] == 100001
    assert config["start_scores"] == [301, 100001]
    page.wait("document.body.innerText.includes('Startwert 301')")


def test_neu_setup_quick_pick_override_and_handicap(page, server):
    for name in ("Anna", "Ben"):
        call(server, "POST", "/api/profiles", {"name": name})
    open_neu(page, server, "#/setup/x01")
    page.wait("document.querySelectorAll('[data-act=add-profile]').length === 2")
    page.click_text("[data-act=add-profile]", "+ Anna")
    page.click("[data-act=add-profile]")
    page.click("[data-act=opt][data-name=start_score][data-val='301']")
    assert page.js("document.querySelector('input[name=start_score]').value") == "301"
    set_field(page, "input[name=start_score]", "100002")
    assert page.js("document.querySelector('[data-act=start]').disabled")
    set_field(page, "input[name=start_score]", "100001")
    page.click("#setup-handicap summary")
    set_field(page, "[data-handicap-slot='2']", "2.5")
    assert page.js("document.querySelector('[data-act=start]').disabled")
    set_field(page, "[data-handicap-slot='2']", "2")
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/')")
    mid = page.js("location.hash.split('/')[2]")
    config = call(server, "GET", f"/api/matches/{mid}/config")
    assert config["start_score"] == 100001
    assert config["start_scores"] == [100001, 2]
    page.wait("document.querySelector('#g').innerText.includes('Startwert 2')")
