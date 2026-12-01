"""F3.11 A: Startreihenfolge im Startformular mit Edge headless."""

import pytest
from test_profiles_browser import open_start, set_field, started_config
from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser
ORDER = "#start-order"
ROWS = "#start-order-list li"


def open_lineup(page, server, names):
    open_start(page, server)
    for slot, name in enumerate(names, 1):
        set_field(page, f"#new [name=p{slot}]", name)


def order_names(page):
    return page.js(f"Array.from(document.querySelectorAll('{ROWS} .order-name'), node => node.textContent)")


def pick_order(page, value):
    page.click(f"#new [name=segment-new-start-order][value='{value}']")


def drag_first_to_last(page, touch):
    points = page.js(f"""(async () => {{
      const handles = document.querySelectorAll('{ROWS} .order-handle');
      handles[0].closest('ol').scrollIntoView({{block: 'center'}});
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      return [handles[0], handles[handles.length - 1]].map(handle => {{
        const rect = handle.getBoundingClientRect();
        const x = rect.x + rect.width / 2, y = rect.y + rect.height / 2;
        if (document.elementFromPoint(x, y) !== handle) throw new Error('Zuggriff verdeckt');
        return {{x, y}};
      }});
    }})()""")
    source, target = points
    if touch:
        page.cdp("Input.dispatchTouchEvent", type="touchStart", touchPoints=[source])
        page.cdp("Input.dispatchTouchEvent", type="touchMove", touchPoints=[target])
        page.cdp("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    else:
        page.cdp("Input.dispatchMouseEvent", type="mouseMoved", button="none", buttons=0, **source)
        page.cdp("Input.dispatchMouseEvent", type="mousePressed", button="left", buttons=1, clickCount=1, **source)
        page.cdp("Input.dispatchMouseEvent", type="mouseMoved", button="left", buttons=1, **target)
        page.cdp("Input.dispatchMouseEvent", type="mouseReleased", button="left", buttons=0, clickCount=1, **target)


@pytest.mark.parametrize("touch", [False, True], ids=["Maus", "Touch"])
def test_manual_order_with_buttons_and_pointer_starts_in_that_order(page, server, touch):
    if touch:
        page.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=3, mobile=True)
        page.cdp("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
    open_lineup(page, server, ("Anna", "Ben", "Cem"))
    assert page.js(f"document.querySelector('{ORDER}').value") == "added"
    pick_order(page, "manual")
    assert order_names(page) == ["Anna", "Ben", "Cem"]
    assert page.js(f"""Array.from(document.querySelectorAll(
        '{ROWS} button, {ROWS} .order-handle, [name=segment-new-start-order]'))
        .every(control => Math.min(control.offsetWidth, control.offsetHeight) >= 44)""")
    page.click(f"{ROWS}:first-child button[aria-label='Anna nach unten']")
    assert order_names(page) == ["Ben", "Anna", "Cem"]
    page.js(f'''document.querySelector("{ROWS}:last-child button[aria-label='Cem nach oben']").focus()''')
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r")
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
    assert order_names(page) == ["Ben", "Cem", "Anna"]
    drag_first_to_last(page, touch)
    assert order_names(page) == ["Cem", "Anna", "Ben"]
    page.click("#start-play")
    config = started_config(page, server)
    assert config["players"] == ["Cem", "Anna", "Ben"]
    assert call(server, "GET", f"/api/matches/{config['match_id']}")["current_player"] == "Cem"


def test_order_method_is_remembered_per_mode_after_reload(page, server):
    open_start(page, server)
    pick_order(page, "manual")
    page.click("#new [name=segment-new-rules_version][value='count-up-v1']")
    assert page.js(f"document.querySelector('{ORDER}').value") == "added"
    pick_order(page, "bull")
    page.click("#new [name=segment-new-rules_version][value='x01-v1']")
    assert page.js(f"document.querySelector('{ORDER}').value") == "manual"
    open_start(page, server, "?reload=order")
    assert page.js(f"document.querySelector('{ORDER}').value") == "manual"
    page.click("#new [name=segment-new-rules_version][value='count-up-v1']")
    assert page.js(f"document.querySelector('{ORDER}').value") == "bull"


def test_order_remains_usable_when_storage_is_unavailable(page, server):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
        Object.defineProperty(window, 'localStorage', { get() { throw new Error('blocked'); } });
    """)
    open_lineup(page, server, ("Anna", "Ben"))
    pick_order(page, "manual")
    page.click(f"{ROWS}:first-child button[aria-label='Anna nach unten']")
    page.click("#start-play")
    assert started_config(page, server)["players"] == ["Ben", "Anna"]


def test_bull_off_is_required_and_only_apply_starts_the_match(page, server):
    open_lineup(page, server, ("Anna", "Ben"))
    pick_order(page, "bull")
    page.click("#start-play")
    page.wait("document.querySelector('#bull-off-dialog').open")
    page.click_text("#bull-off-choices button", "Nach Abstand")
    page.click_text("#bull-off-choices button", "Ben")
    page.click_text("#bull-off-choices button", "Anna")
    assert call(server, "GET", "/api/matches")["matches"] == []
    page.click("#bull-off-cancel")
    page.wait("!document.querySelector('#bull-off-dialog').open && !document.querySelector('#start-play').disabled")
    assert page.js("!document.querySelector('#start').hidden")
    assert call(server, "GET", "/api/matches")["matches"] == []

    page.click("#start-play")
    page.wait("document.querySelector('#bull-off-dialog').open")
    page.click_text("#bull-off-choices button", "Nach Abstand")
    page.click_text("#bull-off-choices button", "Ben")
    page.click_text("#bull-off-choices button", "Anna")
    page.click_text("#bull-off-choices button", "Übernehmen")
    assert started_config(page, server)["players"] == ["Ben", "Anna"]


def test_applied_bull_off_survives_cancelled_replacement(page, server):
    previous = call(server, "POST", "/api/matches", {"players": ["Gast"]})
    open_lineup(page, server, ("Anna", "Ben"))
    pick_order(page, "bull")
    page.click("#start-play")
    page.wait("document.querySelector('#bull-off-dialog').open")
    page.click_text("#bull-off-choices button", "Nach Abstand")
    page.click_text("#bull-off-choices button", "Ben")
    page.click_text("#bull-off-choices button", "Anna")
    page.click_text("#bull-off-choices button", "Übernehmen")
    page.wait("document.querySelector('#replace-confirm').open")
    page.click("#replace-confirm-no")
    page.wait("!document.querySelector('#replace-confirm').open && !document.querySelector('#start-play').disabled")
    assert [match["match_id"] for match in call(server, "GET", "/api/matches")["matches"]] == [previous["match_id"]]
    page.click("#start-play")
    page.wait("document.querySelector('#replace-confirm').open")
    assert page.js("!document.querySelector('#bull-off-dialog').open")
    page.click("#replace-confirm-yes")
    assert started_config(page, server)["players"] == ["Ben", "Anna"]


def test_manual_team_order_keeps_players_in_their_team_order(page, server):
    open_lineup(page, server, ("Anna", "Ben", "Cem", "Dana"))
    page.click("#team-mode")
    pick_order(page, "manual")
    page.click(f"{ROWS}:last-child button[aria-label='Team B nach oben']")
    page.click("#start-play")
    config = started_config(page, server)
    assert config["teams"] == [
        {"name": "Team B", "players": ["Ben", "Dana"]},
        {"name": "Team A", "players": ["Anna", "Cem"]},
    ]
    assert call(server, "GET", f"/api/matches/{config['match_id']}")["current_player"] == "Ben"
