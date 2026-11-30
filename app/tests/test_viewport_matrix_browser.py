"""F3.8b UI-008/UI-014: Viewport-Matrix in Edge headless (ohne Kameras). Kleinster garantierter Viewport 390x844."""
from __future__ import annotations

import json

import pytest

from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser

# (Name, CSS-Breite, CSS-Höhe, deviceScaleFactor, mobil). 4K: physisch 3840x2160, CSS-Pixel = physisch / Faktor.
VIEWPORTS = [
    ("1280x720", 1280, 720, 1, False),
    ("1920x1080", 1920, 1080, 1, False),
    ("3840x2160@1", 3840, 2160, 1, False),
    ("3840x2160@1.75", round(3840 / 1.75), round(2160 / 1.75), 1.75, False),
    ("3840x2160@2", 1920, 1080, 2, False),
    ("960x1080", 960, 1080, 1, False),
    ("1080x1920", 1080, 1920, 1, False),
    ("390x844", 390, 844, 3, True),
]

CRITICAL = ("#numbers button", "#mult button", "#bull", "#miss", "#next", "#pause", "#header-menu")

CHECK = """(() => {
  const vw = innerWidth, de = document.documentElement;
  const box = (e) => { const r = e.getBoundingClientRect(); return {l: r.left, r: r.right, t: r.top, b: r.bottom, w: r.width, h: r.height}; };
  const shown = (e) => { const r = box(e); return r.w > 1 && r.h > 1 && getComputedStyle(e).visibility !== 'hidden'; };
  const inside = (e) => { const r = box(e); return r.l >= -0.5 && r.r <= vw + 0.5; };
  const problems = [];
  if (de.scrollWidth > de.clientWidth + 1) problems.push('horizontales Scrollen: ' + de.scrollWidth + ' > ' + de.clientWidth);
  const need = (sel, count) => {
    const list = [...document.querySelectorAll(sel)];
    if (list.length < count) problems.push(sel + ': ' + list.length + ' statt ' + count);
    for (const e of list) { if (!shown(e)) problems.push(sel + ' nicht sichtbar'); else if (!inside(e)) problems.push(sel + ' außerhalb'); }
  };
  need('.card', 4); need('.dartboard', 1); need('#numbers button', 20); need('#mult button', 3);
  need('#bull', 1); need('#miss', 1); need('#next', 1); need('.slot', 3);
  need('#go-home', 1); need('#header-menu', 1);
  const noOverlap = (controls) => {
    for (let i = 0; i < controls.length; i++) for (let j = i + 1; j < controls.length; j++) {
      const a = box(controls[i]), b = box(controls[j]);
      const overlap = Math.min(a.r, b.r) - Math.max(a.l, b.l) > 1 && Math.min(a.b, b.b) - Math.max(a.t, b.t) > 1;
      if (overlap) problems.push('Überlappung: ' + (controls[i].id || controls[i].textContent) + ' / ' + (controls[j].id || controls[j].textContent));
    }
  };
  noOverlap(CRITICAL_SELECTORS.flatMap((s) => [...document.querySelectorAll(s)]));
  const menu = document.querySelector('#menu-dialog');
  if (menu.open) {
    need('#contrast-toggle', 1); need('#abort', 1);
    noOverlap([...menu.querySelectorAll('button, a')].filter(shown));
  }
  return JSON.stringify(problems);
})()""".replace("CRITICAL_SELECTORS", json.dumps(list(CRITICAL)))


def viewport(page, width, height, factor, mobile):
    page.cdp("Emulation.setDeviceMetricsOverride", width=width, height=height,
             deviceScaleFactor=factor, mobile=mobile)


def start_four(server, start_score=501):
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben", "Cleo", "Dirk"], "start_score": start_score})
    call(server, "POST", f"/api/matches/{st['match_id']}/commands", {
        "type": "record_dart", "command_id": "vm-1", "visit_id": st["current_visit_id"], "segment": "T20",
    })
    return st["match_id"]


@pytest.mark.parametrize("name,width,height,factor,mobile", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_game_screen_fits_viewport(page, server, name, width, height, factor, mobile):
    mid = start_four(server)
    viewport(page, width, height, factor, mobile)
    page.goto(f"{server}/?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 4 && document.querySelectorAll('#numbers button').length >= 20")
    assert json.loads(page.js(CHECK)) == [], name
    page.click("#header-menu")
    assert json.loads(page.js(CHECK)) == [], name


@pytest.mark.parametrize("name,width,height,factor,mobile", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_start_screen_fits_viewport(page, server, name, width, height, factor, mobile):
    viewport(page, width, height, factor, mobile)
    page.goto(f"{server}/")
    page.click("#new-game")
    page.wait("!document.getElementById('start').hidden")
    assert page.js("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), name
    assert page.js("document.getElementById('go-home').getClientRects().length === 0"), name
    fits = """(() => [...document.querySelectorAll('#new input, #new select, #new button, #rules-open, #display-open, #contrast-toggle')]
      .filter((e) => !e.closest('[hidden]'))  // ausgeblendete Teamwahl (F3.2b) zählt nicht
      .every((e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.left >= -0.5 && r.right <= innerWidth + 0.5; }))()"""
    assert page.js(fits), name
    page.js("document.getElementById('team-mode').click()")
    page.wait("!document.getElementById('team-choice-1').hidden")
    assert page.js(fits), f"{name} Teams"
    assert page.js("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"), f"{name} Teams"


def test_resize_during_leg_keeps_game_state(page, server):
    mid = start_four(server)
    page.goto(f"{server}/?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 4")
    before = call(server, "GET", f"/api/matches/{mid}")
    rests = "[...document.querySelectorAll('.card .rest')].map((e) => e.textContent).join(',')"
    shown = page.js(rests)
    for _, width, height, factor, mobile in VIEWPORTS:
        viewport(page, width, height, factor, mobile)
        page.wait(f"innerWidth === {width}")
        assert page.js(rests) == shown
        assert page.js("document.querySelector('.card.active .name').textContent.includes('Anna')")
        assert json.loads(page.js(CHECK)) == [], (width, height)
    after = call(server, "GET", f"/api/matches/{mid}")
    assert after == before
    assert not page.js("document.getElementById('game').hidden")


@pytest.mark.parametrize("name,width,height,factor,mobile", [VIEWPORTS[0], VIEWPORTS[-1]], ids=["1280x720", "390x844"])
def test_largest_font_and_contrast_still_fit(page, server, name, width, height, factor, mobile):
    mid = start_four(server)
    viewport(page, width, height, factor, mobile)
    page.goto(f"{server}/?match={mid}")
    page.js("localStorage.setItem('localdarts.display.v1', JSON.stringify({fontPercent: 150, highContrast: true, reducedMotion: true}))")
    page.goto(f"{server}/?match={mid}")
    page.wait("document.documentElement.classList.contains('fs-150') && document.querySelectorAll('.card').length === 4")
    assert json.loads(page.js(CHECK)) == [], name
