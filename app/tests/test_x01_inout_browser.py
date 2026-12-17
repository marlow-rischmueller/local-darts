import pytest

from test_neu_browser import field_click, no_errors, open_neu, profiles, wait_visit
from test_profiles_browser import set_field
from test_ui_flows import call, server, state  # noqa: F401

pytestmark = pytest.mark.browser


def test_single_out_in_handicap_books_second_players_win(page, server):
    ids = profiles(server, "Anna", "Ben")
    open_neu(page, server, "#/setup/x01")
    page.wait("document.querySelectorAll('[data-act=add-profile]').length === 2")
    for pid in ids.values():
        page.click(f"[data-act=add-profile][data-id='{pid}']")
    assert page.js("!document.querySelector('#setup-handicap').open")
    page.click("#setup-handicap summary")
    set_field(page, "[data-handicap-slot='2']", "5")
    selector = "#setup-handicap select[aria-label='Ausgang für Ben']"
    assert page.js(f"!!document.querySelector(\"{selector}\")")
    set_field(page, selector, "STRAIGHT")
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g-board')")
    mid = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{mid}/config")["out_rules"] == ["DOUBLE", "STRAIGHT"]
    assert page.js("[...document.querySelectorAll('.player .p-name')].map(e => e.textContent.trim().includes('SO'))") == [
        False, True,
    ]
    page.click("#g-visit [data-g=next]")
    page.wait("document.querySelector('.player[aria-current] .p-name')?.textContent.includes('Ben')")
    page.wait("document.querySelector('#g-co').textContent.includes('S5')", "Single-Checkout als Vorschlag")
    field_click(page, 135, 5)
    wait_visit(page, ["5", "–", "–"], "Single 5 gebucht")
    page.wait("!!document.querySelector('#g-status [data-g=next]')", "Checkout bestätigen")
    page.click("#g-status [data-g=next]")
    page.wait(f"location.hash === '#/sieg/{mid}' && !!document.querySelector('.win h1')", "Siegseite")
    assert page.js("document.querySelector('.win h1').textContent") == "Ben"
    assert "Straight Out" in page.js("document.querySelector('.win').innerText")
    assert state(server, mid)["winner"] == "Ben"
    no_errors(page)
