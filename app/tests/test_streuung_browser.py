"""Streuung vermessen in Firefox, ohne Hardware."""
import base64
import os
from pathlib import Path

import pytest

from test_a2_arcade_browser import open_alt_match
from test_neu_browser import board_click, key, no_errors, open_neu, profiles, wait_visit
from test_ui_flows import call, server  # noqa: F401

pytestmark = pytest.mark.browser

AIM = '[data-arcade-object="aim"]'
DARTS = '[data-field=darts_per_target]'


def screenshot(page, name):
    if os.environ.get("LOCALDARTS_STREUUNG_SCREENS"):
        image = page.cdp("Page.captureScreenshot")["data"]
        (Path(os.environ["TEMP"]) / f"{name}.png").write_bytes(base64.b64decode(image))


def set_darts(page, value):
    page.js(f"""(() => {{
      const e = document.querySelector('{DARTS}');
      e.value = '{value}';
      e.dispatchEvent(new Event('input', {{bubbles:true}}));
    }})()""")


def test_targets_portrait(page, server):
    profiles(server, "Anna")
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      window.violations = [];
      addEventListener('securitypolicyviolation', e => violations.push(e.violatedDirective));
    """)
    open_neu(page, server)
    link = '[data-category=training] [data-mode=streuung-vermessen]'
    page.wait(f"!!document.querySelector('{link}')", "Training")
    page.click(link)
    page.wait("!!document.querySelector('#target-board')", "Zielliste")
    page.click("[data-act=add-profile]")
    labels = "document.querySelector('[data-field=targets]').value"
    assert page.js(labels) == "T20, D16, Bull"
    assert page.js("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
    assert page.js("[...document.querySelectorAll('.targets button')].every(b => b.offsetHeight >= 44 && b.offsetWidth >= 44)")
    screenshot(page, "ziele")
    for _ in range(3):
        page.click('[data-edit=remove]')
    assert page.js("document.querySelector('[data-act=start]').disabled")
    # Echter Boardklick ins Triple oberhalb vom Bull.
    x, y = page.js("""(() => {
      const board = document.querySelector('#target-board');
      board.scrollIntoView({block:'center'});
      const r = board.getBoundingClientRect();
      return [r.left + r.width / 2, r.top + r.height * (225 - 103.4) / 450];
    })()""")
    for event in ("mousePressed", "mouseReleased"):
        page.cdp("Input.dispatchMouseEvent", type=event, x=x, y=y, button="left", clickCount=1)
    assert page.js(labels) == "T20"
    key(page, "Enter")
    assert "bereits" in page.js("document.querySelector('.targets [role=status]').textContent")
    page.click("[data-kind=point]")
    key(page, "ArrowUp")
    key(page, "ArrowLeft")
    key(page, "Enter")
    assert page.js(labels) == "T20, P(-1;1)"
    page.click('[data-index="1"] [data-edit=up]')
    assert page.js(labels) == "P(-1;1), T20"
    page.click('[data-index="0"] [data-edit=down]')
    set_darts(page, 4)
    assert page.js("document.querySelector('[data-act=start]').disabled")
    assert "Drei" in page.js("document.querySelector('#setup-problem').textContent")
    set_darts(page, 3)
    page.js("location.hash='#/setup/x01'")
    page.wait("!!document.querySelector('[data-setup=x01]')", "Modus gewechselt")
    assert not page.js("!!document.querySelector('#target-board')")
    page.js("history.back()")
    page.wait("!!document.querySelector('#target-board')", "Ziele wiederhergestellt")
    assert page.js(labels) == "T20, P(-1;1)"
    assert page.js(f"document.querySelector('{DARTS}').value") == "3"
    page.click("[data-act=start]")
    page.wait(f"!!document.querySelector('#g-board {AIM} circle')", "Zielmarke")
    mid = page.js("location.hash.split('/')[2]")
    assert page.js(f"document.querySelector('{AIM} g').getAttribute('transform')") == "translate(0 -103.4)"
    assert page.js(f"document.querySelector('{AIM} circle').getBoundingClientRect().width > 30")
    board_click(page, 0, 103)
    wait_visit(page, ["T20", "–", "–"], "Treffer auf Marke")
    screenshot(page, "treffer")
    page.click("#g-visit [data-g=chip]")
    board_click(page, 0, 115)
    wait_visit(page, ["20", "–", "–"], "Korrektur durch Zielring")
    page.click("#g-visit [data-g=next]")
    page.wait(f"document.querySelector('{AIM} g')?.getAttribute('transform') === 'translate(-1 -1)'", "Punkt")
    assert not page.js(f"!!document.querySelector('{AIM} > path')")
    screenshot(page, "punkt")
    board_click(page, 0, 0)
    page.wait("document.querySelector('#g-visit [data-g=next]')?.disabled === false", "Abschluss")
    page.click("#g-visit [data-g=next]")
    page.wait("document.querySelector('.win h1')?.textContent === 'Vermessung abgeschlossen'", "Ergebnis")
    assert not page.js("!!document.querySelector('.win .kicker')")
    screenshot(page, "abschluss")
    page.click("[data-act=rematch]")
    page.wait(f"!!document.querySelector('#g-board {AIM}')", "Revanche")
    again = page.js("location.hash.split('/')[2]")
    assert mid != again
    config = call(server, "GET", f"/api/matches/{again}/config")
    assert config["targets"] == "T20, P(-1;1)" and config["darts_per_target"] == 3
    assert page.js("window.violations") == []
    no_errors(page)
    open_alt_match(page, server)
    page.wait(f"!!document.querySelector('#board-svg {AIM} circle')", "Ziel auch auf /alt")
    assert page.js("window.violations") == []


def test_profile_targets(page, server):
    pid = profiles(server, "Bea")["Bea"]
    open_neu(page, server, f"#/profile/{pid}", size=(390, 844))
    page.wait("!!document.querySelector('#pref-mode')", "Profilvorgaben")
    page.js("""(() => {
      document.querySelector('.pedit').open = true;
      const mode = document.querySelector('#pref-mode');
      mode.value = 'streuung-vermessen-v1';
      mode.dispatchEvent(new Event('change', {bubbles:true}));
    })()""")
    page.wait("!!document.querySelector('#pref-fields .targets')", "Ziele im Profil")
    page.click("[data-edit=remove]")
    page.click("[data-kind=point]")
    page.click('[data-arrow="ArrowRight"]')
    key(page, "Enter")
    page.js("document.querySelector('[data-pref=darts_per_target]').value='9'")
    page.click("#profile-prefs [type=submit]")
    page.wait("document.querySelector('#profile-msg')?.textContent.includes('Gespeichert')", "Profil gespeichert")
    page.js("location.hash='#/setup/streuung-vermessen'")
    page.wait("!!document.querySelector('[data-act=add-profile]')", "Einrichtung")
    page.click("[data-act=add-profile]")
    page.click("[data-act=target-prefs]")
    assert page.js("document.querySelector('[data-field=targets]').value") == "D16, Bull, P(1;0)"
    assert page.js(f"document.querySelector('{DARTS}').value") == "9"
    assert page.js("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
    no_errors(page)
