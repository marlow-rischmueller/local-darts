"""F3.11 C: neue Oberfläche (/neu) mit vielen Spielern – Startdialog bis zur Modus-Höchstzahl, kompakte Spielansicht."""
from __future__ import annotations

import json
import os
from pathlib import Path
import base64

import pytest

from test_neu_browser import no_errors, open_neu
from test_neu2_browser import create
from test_profiles_browser import set_field
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

SHOTS = os.environ.get("LOCALDARTS_SHOT_DIR")
NAMES = [f"Spieler {i}" for i in range(1, 13)]

# Kein horizontales Scrollen, sichtbare Bedienelemente im Bild und ohne gegenseitige Überlappung.
LAYOUT = """(() => {
  const box = (e) => e.getBoundingClientRect();
  const problems = [];
  const de = document.documentElement;
  if (de.scrollWidth > de.clientWidth + 1) problems.push('horizontales Scrollen');
  const parts = ['#g-board', '#g-players .player', '#g-players .pnext', '#g-players .prest', '#g-visit', '#g-menu']
    .map((s) => [s, document.querySelector(s)]);
  for (const [s, e] of parts) {
    if (!e) { problems.push(s + ' fehlt'); continue; }
    const r = box(e);
    if (r.width < 1 || r.height < 1) problems.push(s + ' unsichtbar');
    if (r.left < -0.5 || r.right > innerWidth + 0.5) problems.push(s + ' seitlich außerhalb');
    if (r.bottom > innerHeight + 0.5) problems.push(s + ' unten außerhalb ' + Math.round(r.bottom - innerHeight));
  }
  for (let i = 0; i < parts.length; i++) for (let j = i + 1; j < parts.length; j++) {
    const a = parts[i][1] && box(parts[i][1]), b = parts[j][1] && box(parts[j][1]);
    if (!a || !b) continue;
    const overlap = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
    if (overlap) problems.push('Überlappung ' + parts[i][0] + ' / ' + parts[j][0]);
  }
  return JSON.stringify(problems);
})()"""


def shot(page, name):
    if not SHOTS:
        return
    Path(SHOTS).mkdir(parents=True, exist_ok=True)
    data = page.cdp("Page.captureScreenshot", format="png")["data"]
    (Path(SHOTS) / f"{name}.png").write_bytes(base64.b64decode(data))


def test_setup_twelve_guests_up_to_mode_limit_and_start(page, server):
    open_neu(page, server, "#/setup/x01", size=(390, 844))
    page.wait("!!document.querySelector('[data-act=add-guest]')", "Startdialog")
    assert "1 bis 100" in page.js("document.querySelector('#sp').textContent")
    for i, name in enumerate(NAMES):
        page.wait(f"document.querySelectorAll('[data-guest]').length === {i}", f"{i} Plätze")
        page.click("[data-act=add-guest]")
        page.wait(f"!!document.querySelector('[data-guest=\"{i}\"]')", f"Platz {i + 1}")
        set_field(page, f"[data-guest=\"{i}\"]", name)
    assert page.js("document.documentElement.scrollWidth <= innerWidth")
    assert page.js("(() => { const v = document.querySelector('#view'); return v.scrollWidth <= v.clientWidth + 1; })()")
    # Mit fünf Plätzen gibt es keinen Bot mehr (Bot-Partien bleiben bei vier Plätzen).
    assert page.js("!document.querySelector('[data-add=bot]')")
    # Letzten Spieler eine Position nach oben: Reihenfolge per Pfeil funktioniert auch bei vielen Spielern.
    page.click("[data-act=mv][data-i='11'][data-d='-1']")
    page.wait("document.querySelector('[data-guest=\"10\"]').value === 'Spieler 12'", "verschoben")
    shot(page, "neu-setup-12-390x844")
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g-players.compact')", "Spiel offen")
    mid = page.js("location.hash.split('/')[2]")
    expected = NAMES[:10] + ["Spieler 12", "Spieler 11"]
    assert call(server, "GET", f"/api/matches/{mid}/config")["players"] == expected
    no_errors(page)


def test_setup_limit_follows_mode(page, server):
    open_neu(page, server, "#/setup/round-the-world", size=(1080, 1920))
    page.wait("!!document.querySelector('#sp')", "Startdialog")
    assert "1 bis 4" in page.js("document.querySelector('#sp').textContent")
    for i in range(4):
        page.click("[data-act=add-guest]")
        page.wait(f"document.querySelectorAll('[data-guest]').length === {i + 1}", f"Platz {i + 1}")
    assert page.js("!document.querySelector('[data-act=add-guest]')")


@pytest.mark.parametrize("width,height", ((1080, 1920), (1920, 1080), (390, 844)), ids=("hochkant", "quer", "handy"))
@pytest.mark.parametrize("mode", ("x01-v1", "cricket-standard-v1"))
def test_twelve_players_compact_game_view(page, server, width, height, mode):
    mid = create(server, mode, players=NAMES)
    open_neu(page, server, f"#/spiel/{mid}", size=(width, height))
    page.wait("document.querySelectorAll('#g-players .prest .prow').length === 9", "kompakte Ansicht")
    assert page.js("document.querySelectorAll('#g-players .player').length") == 1
    assert page.js("document.querySelector('#g-players .player[aria-current] .p-name').textContent").startswith("Spieler 1")
    assert page.js("[...document.querySelectorAll('.pnext .p-name')].map((e) => e.textContent)") == ["Spieler 2", "Spieler 3"]
    assert page.js("""(() => { const l = document.querySelector('.prest'); return l.scrollHeight > l.clientHeight; })()""")
    assert page.js("""document.querySelector('.player[aria-current] .p-score').getBoundingClientRect().height
      > document.querySelector('.pnext .p-score').getBoundingClientRect().height""")
    shot(page, f"neu-spiel-12-{mode.split('-')[0]}-{width}x{height}")
    assert json.loads(page.js(LAYOUT)) == []
    page.click("#g-visit [data-g=next]")
    page.wait("document.querySelector('.player[aria-current] .p-name').textContent.startsWith('Spieler 2')", "Spieler 2 am Wurf")
    assert page.js("document.querySelector('.pnext .p-name').textContent") == "Spieler 3"
    assert page.js("document.querySelector('.prest .prow:last-child .p-name').textContent") == "Spieler 1"
    no_errors(page)


def test_four_players_keep_card_view(page, server):
    mid = create(server, "x01-v1", players=NAMES[:4])
    open_neu(page, server, f"#/spiel/{mid}", size=(1080, 1920))
    page.wait("document.querySelectorAll('#g-players .player').length === 4", "vier Karten")
    assert page.js("!document.querySelector('#g-players.compact, .pnext, .prest')")
    no_errors(page)


@pytest.mark.parametrize("width,height", ((390, 844), (1080, 1920), (1920, 1080)))
def test_cut_throat_shows_opponent_marks_in_scrollable_table(page, server, width, height):
    mid = create(server, "cricket-cut-throat-v1", players=NAMES)
    path = f"/api/matches/{mid}"
    visit_id = state(server, mid)["current_visit_id"]
    call(server, "POST", f"{path}/commands", {
        "type": "record_dart", "command_id": "close-20", "visit_id": visit_id,
        "segment": "T20", "source": "MANUELL",
    })
    call(server, "POST", f"{path}/commands", {
        "type": "manual_next", "command_id": "next-player", "visit_id": visit_id,
    })
    open_neu(page, server, f"#/spiel/{mid}", size=(width, height))
    page.wait("document.querySelector('.player[aria-current] .p-name')?.textContent.startsWith('Spieler 2')")
    assert page.js("[...document.querySelectorAll('#g-cricket table thead th[scope=col]')].slice(1).map(th => th.textContent)") == NAMES
    assert page.js("document.querySelector('#g-cricket thead [aria-current=true]').textContent") == NAMES[1]
    mark = "[...document.querySelectorAll('#g-cricket tbody tr')].find(row => row.cells[0].textContent === '20').cells[1]"
    assert page.js(f"{mark}.getAttribute('aria-label')") == "geschlossen"
    assert page.js(f"{mark}.textContent") == "⊗"
    assert page.js("""(() => {
      const scroller = document.querySelector('#g-cricket');
      const field = scroller.querySelector('tbody th');
      const left = field.getBoundingClientRect().left;
      scroller.scrollLeft = 120;
      return scroller.scrollLeft > 0 && Math.abs(field.getBoundingClientRect().left - left) < 1;
    })()""")
    assert page.js("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert page.js("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
    no_errors(page)
