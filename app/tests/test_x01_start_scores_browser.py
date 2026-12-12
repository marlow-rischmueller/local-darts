import pytest

from test_neu_browser import open_neu, play_x01, profiles
from test_profiles_browser import set_field, started_config
from test_start_order_browser import open_lineup, pick_order
from test_ui_flows import call, server  # noqa: F401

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


def test_neu_handicap_suggestion_is_opt_in_for_match_and_tournament(page, server):
    ids = profiles(server, "Anna", "Ben", "Clara")
    for _ in range(5):
        play_x01(server, ids, ["Anna", "Ben"], {"Anna": [["T20"] * 3, ["T20", "T7", "D20"]], "Ben": [["S20"]]})

    open_neu(page, server, "#/setup/x01")
    page.wait("document.querySelectorAll('#lineup li').length === 2")
    page.click("#setup-handicap summary")
    page.wait("!!document.querySelector('#setup-handicap [data-handicap-apply]')", "Vorschlag vorhanden")
    assert page.js("[...document.querySelectorAll('#setup-handicap input')].map(e => e.value)") == ["", ""]
    set_field(page, "input[name=start_score]", "701")
    page.click("#setup-handicap [data-handicap-apply]")
    assert page.js("[...document.querySelectorAll('#setup-handicap input')].map(e => e.value)") == ["701", "280"]
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/')")
    mid = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{mid}/config")["start_scores"] == [701, 280]

    page.js("location.hash = '#/turnier/neu'")
    page.wait("!!document.querySelector('[data-act=t-add-profile]')", "Turnierseite geladen")
    for name in ids:
        page.click(f"[data-act=t-add-profile][data-id='{ids[name]}']")
    page.click("[data-act=t-add-knockout]")
    page.click("#t-handicap summary")
    page.wait("!!document.querySelector('#t-handicap [data-handicap-apply]')", "Turniervorschlag vorhanden")
    set_field(page, "#t-handicap [data-handicap-slot='3']", "301")
    assert page.js("[...document.querySelectorAll('#t-handicap input')].map(e => e.value)") == ["", "", "301"]
    page.click("#t-handicap [data-handicap-apply]")
    assert page.js("[...document.querySelectorAll('#t-handicap input')].map(e => e.value)") == ["501", "200", "301"]
