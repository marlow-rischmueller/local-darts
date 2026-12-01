"""F3.11 C: große Aufstellungen und Spielanzeige in Edge headless."""

import json

import pytest

from test_large_lineups import names
from test_profiles_browser import open_start, set_field, started_config
from test_start_order_browser import ROWS, order_names, pick_order
from test_ui_flows import call, edge, page, server  # noqa: F401
from test_viewport_matrix_browser import CHECK, viewport

pytestmark = pytest.mark.browser


@pytest.mark.parametrize("method", ("manual", "bull"))
def test_start_twelve_with_order_and_removable_places(page, server, method):
    viewport(page, 390, 844, 3, True)
    open_start(page, server)
    players = list(names(12))
    for slot, name in enumerate(players, 1):
        if not page.js(f"!!document.querySelector('#new [name=p{slot}]')"):
            page.click_text("#new button", "Spieler hinzufügen")
        set_field(page, f"#new [name=p{slot}]", name)
    page.click_text("#new button", "Spieler hinzufügen")
    set_field(page, "#new [name=p13]", "Wird entfernt")
    page.click(".player-choice:has([name=p13]) button[data-remove-player]")
    assert page.js("!document.querySelector('#new [name=p13]')")
    assert page.js("document.documentElement.scrollWidth <= innerWidth")
    pick_order(page, method)
    if method == "manual":
        assert order_names(page) == players
        assert page.js("document.querySelector('#start-order-list').scrollHeight > "
                       "document.querySelector('#start-order-list').clientHeight")
        page.click(f"{ROWS}:last-child button[aria-label='Spieler 12 nach oben']")
        players[-2:] = reversed(players[-2:])
        assert order_names(page) == players
        page.click("#start-play")
    else:
        page.click("#start-play")
        page.wait("document.querySelector('#bull-off-dialog').open")
        assert page.js("[...document.querySelectorAll('#bull-off-choices button')]"
                       ".find(b => b.textContent === 'Mit Kamera').disabled")
        page.click_text("#bull-off-choices button", "Nach Abstand")
        players.reverse()
        for name in players:
            page.click_text("#bull-off-choices button", name)
        page.click_text("#bull-off-choices button", "Übernehmen")
    assert started_config(page, server)["players"] == players


@pytest.mark.parametrize("width,height,factor,mobile", ((1920, 1080, 1, False), (390, 844, 3, True)))
@pytest.mark.parametrize("mode", ("x01-v1", "cricket-standard-v1"))
def test_large_game_view_keeps_turn_cards_visible_and_scrolls(page, server, width, height, factor, mobile, mode):
    players = names(20)
    state = call(server, "POST", "/api/matches", {"players": players, "rules_version": mode})
    viewport(page, width, height, factor, mobile)
    page.goto(f"{server}/?match={state['match_id']}")
    page.wait("document.querySelectorAll('#players .card').length === 20")
    assert json.loads(page.js(CHECK)) == []
    assert page.js("""(() => {
      const box = document.querySelector('#players'), queue = box.querySelector('.next-players');
      const active = box.querySelector('.active .rest'), upcoming = queue.querySelector('.rest');
      const list = box.querySelector('.remaining-players');
      return active.getBoundingClientRect().height > upcoming.getBoundingClientRect().height
        && queue.textContent.includes('Spieler 2') && queue.textContent.includes('Spieler 3')
        && queue.getBoundingClientRect().bottom <= innerHeight
        && list.scrollHeight > list.clientHeight
        && [...list.children].every(row => row.querySelector('.name')?.textContent
          && row.querySelector('.rest')?.textContent && row.querySelector('.legs')?.textContent.includes('Ø'));
    })()""")
    if mode.startswith("cricket"):
        assert page.js("""(() => {
          const wrap = document.querySelector('#cricket-scroll');
          const field = wrap.querySelector('tbody th');
          const left = field.getBoundingClientRect().left;
          wrap.scrollLeft = 120;
          return wrap.scrollLeft > 0 && Math.abs(field.getBoundingClientRect().left - left) < 1;
        })()""")
    page.click("#next")
    page.wait("document.querySelector('#players .active .name').textContent === 'Spieler 2'")
    assert page.js("document.querySelector('.next-players .name').textContent") == "Spieler 3"
