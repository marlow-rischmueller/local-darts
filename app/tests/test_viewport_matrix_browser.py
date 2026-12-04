"""F3.8b/d: Viewport-Matrix und Touch-Ziele in Firefox headless (ohne Kameras)."""
from __future__ import annotations

import json

import pytest

from test_profiles_browser import set_field
from browser_harness import BiDiError
from test_ui_flows import call, server  # noqa: F401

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


def start_four(server, start_score=501, **dart):
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben", "Cleo", "Dirk"], "start_score": start_score})
    call(server, "POST", f"/api/matches/{st['match_id']}/commands", {
        "type": "record_dart", "command_id": "vm-1", "visit_id": st["current_visit_id"], "segment": "T20", **dart,
    })
    return st["match_id"]


@pytest.mark.parametrize("name,width,height,factor,mobile", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_game_screen_fits_viewport(page, server, name, width, height, factor, mobile):
    mid = start_four(server)
    viewport(page, width, height, factor, mobile)
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelectorAll('.card').length === 4 && document.querySelectorAll('#numbers button').length >= 20")
    assert json.loads(page.js(CHECK)) == [], name
    page.click("#header-menu")
    assert json.loads(page.js(CHECK)) == [], name


@pytest.mark.parametrize("name,width,height,factor,mobile", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_start_screen_fits_viewport(page, server, name, width, height, factor, mobile):
    viewport(page, width, height, factor, mobile)
    page.goto(f"{server}/alt")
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
    page.goto(f"{server}/alt?match={mid}")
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
    page.goto(f"{server}/alt?match={mid}")
    page.js("localStorage.setItem('localdarts.display.v1', JSON.stringify({fontPercent: 150, highContrast: true, reducedMotion: true}))")
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.documentElement.classList.contains('fs-150') && document.querySelectorAll('.card').length === 4")
    assert json.loads(page.js(CHECK)) == [], name


def target_geometry(page, scope):
    return page.js("""((scope) => {
      const root = document.documentElement;
      const dialog = document.querySelector(`:is(${scope}):modal`);
      const targets = [...document.querySelectorAll('button, a, input, select, summary, [role=button]')]
        .filter(e => e.closest(scope) && e.checkVisibility() && getComputedStyle(e).visibility === 'visible')
        .filter(e => !e.closest('details:not([open])') ||
          e === e.closest('details:not([open])').querySelector(':scope > summary'))
        .map(e => {
          const label = e.id || e.getAttribute('aria-label') || e.closest('.segments label')?.textContent.trim()
            || e.name || e.textContent.trim();
          // Native Checkboxen lassen sich auf der gesamten beschrifteten Fläche antippen.
          const hit = e.matches('input[type=checkbox]') ? e.closest('label') || e : e;
          const rect = hit.getBoundingClientRect();
          return {
            label, x: rect.x, y: rect.y, width: rect.width, height: rect.height,
            // SVG-Marker teilen sich die Wurfscheibe und können auf derselben Position liegen.
            // Ihr gleichwertiges Korrekturziel ist das Dartfeld in der Besuchsliste.
            boardMarker: e.matches('#board-host .game-marker'),
          };
        });
      return {
        targets, width: root.clientWidth,
        overflow: Math.max(root.scrollWidth - root.clientWidth, dialog ? dialog.scrollWidth - dialog.clientWidth : 0),
      };
    })(""" + json.dumps(scope) + ")")


def touch_problems(geometry):
    targets = [target for target in geometry["targets"] if not target["boardMarker"]]
    assert targets, "Keine sichtbaren Ziele gemessen"
    problems = []
    if geometry["overflow"] > 1:
        problems.append(f"Horizontales Scrollen: {geometry['overflow']} px")
    for i, a in enumerate(targets):
        label = a["label"]
        if min(a["width"], a["height"]) < 44:
            problems.append(f"{label}: {a['width']} × {a['height']} px")
        right, bottom = a["x"] + a["width"], a["y"] + a["height"]
        if a["x"] < -0.5 or right > geometry["width"] + 0.5:
            problems.append(f"{label}: horizontal außerhalb")
        for b in targets[i + 1:]:
            overlap_x = min(right, b["x"] + b["width"]) - max(a["x"], b["x"])
            overlap_y = min(bottom, b["y"] + b["height"]) - max(a["y"], b["y"])
            if overlap_x > 0.5 and overlap_y > 0.5:
                problems.append(f"Überlappung: {label} / {b['label']}")
    return problems


def measure_screens(page, server):
    measures = {}

    def measure(name, scope):
        measures[name] = target_geometry(page, scope)

    def dialog(selector, open_button, close_button):
        if open_button:
            page.click(open_button)
        else:
            # Geometrie bedingter Bestätigungen ohne Gerätezugriff messen.
            page.js(f"document.querySelector('{selector}').showModal()")
        page.wait(f"document.querySelector('{selector}').matches(':modal')")
        measure(selector, selector)
        page.click(close_button)

    pid = call(server, "POST", "/api/profiles", {"name": "Anna"})["profile_id"]
    mid = start_four(server, source="MANUELL", position=[0, 100])
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelector('.game-marker') && document.querySelector('.slot-v').textContent === 'T20'")
    page.wait("document.querySelector('#conn').textContent === 'Verbunden'")
    measure("Spiel", "#bar, #game")
    dialog("#menu-dialog", "#header-menu", "#menu-close")
    assert target_geometry(page, "#bar, #game") == measures["Spiel"], "Menü verschiebt die Spielbedienung"
    page.click(".slot")
    page.wait("!document.querySelector('#cancel-correct').hidden")
    measure("Korrektur", "#bar, #game")
    page.click("#cancel-correct")

    page.open_game_menu("#abort")
    page.wait("document.querySelector('#confirm').matches(':modal')")
    measure("Spielabbruch", "#confirm")
    page.click("#confirm-no")
    page.open_game_menu("#service-open")
    page.wait("!document.querySelector('#game-details').hidden")
    for selector in ("#diagnostics", "#camera-status", "#calibration-status", "#calibration-explanation", "#confirm-panel"):
        page.click(f"{selector} > summary")
    measure("Service", "#bar, #game")
    dialog("#reference-confirm", None, "#reference-no")
    dialog("#calibration-confirm", None, "#calibration-confirm-no")

    page.click("#go-home")
    page.wait("document.querySelectorAll('#resume-list button').length === 1")
    measure("Übersicht", "#bar, #overview")
    dialog("#rules-dialog", "#overview-rules", "#rules-close")
    dialog("#display-dialog", "#overview-display", "#display-close")
    dialog("#backups-dialog", "#overview-backups", "#backups-close")
    dialog("#history-dialog", "#history-open", "#history-close")
    dialog("#system-dialog", "#overview-cameras", "#system-close")
    dialog("#shutdown-dialog", "#overview-shutdown", "#shutdown-no")

    page.wait("!document.getElementById('overview-profiles').disabled", "Profile geladen")
    page.click("#overview-profiles")
    page.wait("document.querySelector('#profiles-dialog').open && !document.querySelector('#profile-edit').disabled")
    set_field(page, "#profile-edit", pid)
    page.wait("!document.querySelector('#profile-stats-open').hidden")
    measure("Profile", "#profiles-dialog")
    page.click("#profile-stats-open")
    page.wait("document.querySelector('#profile-stats-dialog').matches(':modal')")
    measure("Statistik", "#profile-stats-dialog")
    page.click("#profile-stats-close")
    page.click("#profiles-close")

    page.click("#new-game")
    page.wait("!document.querySelector('#start-play').disabled")
    measure("Spiel einrichten", "#bar, #start")
    dialog("#replace-confirm", "#start-play", "#replace-confirm-no")
    dialog("#bull-off-dialog", None, "#bull-off-cancel")
    page.click("#setup-back")
    page.click("#overview-tournaments")
    page.wait("!document.querySelector('#tournament-new').disabled")
    page.click("#tournament-new")
    page.wait("!document.querySelector('#tournament-create').disabled")
    measure("Turnier einrichten", "#bar, #tournaments")
    for seed, name in enumerate(("Anna", "Ben", "Cleo", "Dirk"), 1):
        set_field(page, f"#tournament-guest-{seed}", name)
    page.click("#tournament-create")
    page.wait("!document.querySelector('#tournament-bracket').hidden")
    measure("Turnierbaum", "#bar, #tournaments")
    dialog("#tournament-abort-dialog", "#tournament-abort", "#tournament-abort-dialog [value=cancel]")
    return measures


@pytest.mark.parametrize(
    "width,height,factor,touch", [(390, 844, 3, True), (1080, 1920, 1, True), (390, 844, 1, False)],
    ids=["390x844-Touch", "1080x1920-Touch", "390x844-Maus"],
)
def test_touch_targets_fit_without_overlap(page, server, width, height, factor, touch):
    viewport(page, width, height, factor, mobile=True)
    try:
        page.cdp("Emulation.setTouchEmulationEnabled", enabled=touch, maxTouchPoints=5)
    except BiDiError as error:
        if error.code != "unknown command":
            raise
        if touch:
            pytest.skip("Firefox 161 kann die CSS-Medienabfrage (pointer: coarse) über BiDi nicht emulieren")
    measures = measure_screens(page, server)
    assert page.js("matchMedia('(pointer: coarse)').matches") is touch
    assert page.js("innerWidth") == width
    problems = {screen: touch_problems(geometry) for screen, geometry in measures.items()}
    report = "\n".join(f"{screen}: {'; '.join(issues)}" for screen, issues in problems.items() if issues)
    assert not report, report
