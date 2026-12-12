"""Arcade-Modi in der Hochkantansicht und auf der bisherigen Spielerkarte."""

import json

import pytest

from test_neu2_browser import bind, create, open_game, visit, win_page
from test_neu_browser import no_errors, open_neu
from test_product_browser import started_match
from test_ui_flows import call, server, state  # noqa: F401


pytestmark = pytest.mark.browser


def record(server, mid, segment):
    current = state(server, mid)
    return call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": f"test-dart-{current['revision']}", "visit_id": current["current_visit_id"],
        "segment": segment, "source": "MANUELL",
    })


@pytest.mark.parametrize("difficulty", ["EINFACH", "MITTEL"])
def test_bingo_preview_option_and_individual_grids_on_portrait_tv(page, server, difficulty):
    open_neu(page, server)
    page.wait("!!document.querySelector('a[href=\"#/setup/bingo\"]')", "Dart-Bingo im Startmenü")
    assert "Vorschau" not in page.js("document.querySelector('a[href=\"#/setup/bingo\"]').textContent")
    page.click('a[href="#/setup/bingo"]')
    page.wait("!!document.querySelector('[data-name=variant]')", "Variantenwahl")
    for index, name in enumerate(("Anna", "Ben")):
        page.click("[data-act=add-guest]")
        page.js(f"""(() => {{
          const input = document.querySelector('[data-guest="{index}"]');
          input.value = {json.dumps(name)};
          input.dispatchEvent(new Event('input', {{bubbles: true}}));
        }})()""")
    page.click('[data-name=variant][data-val=\'"VOLLE_KARTE"\']')
    assert "Einfach" in page.js("document.querySelector('#tldr').textContent")
    page.click("#more summary")
    page.wait("document.querySelector('#more').open", "Weitere Optionen")
    assert page.js("[...document.querySelectorAll('[data-name=difficulty]')].map(e => e.textContent.trim())") == [
        "Einfach", "Mittel", "Schwer",
    ]
    assert page.js("document.querySelector('[data-name=difficulty][aria-pressed=true]').textContent.trim()") == "Einfach"
    if difficulty != "EINFACH":
        page.click(f'''[data-name=difficulty][data-val='"{difficulty}"']''')
    page.click("[data-act=start]")
    page.wait("document.querySelectorAll('#g .bingo-grid').length === 2", "zwei Bingo-Karten")
    mid = page.js("location.hash.split('/')[2]")
    config = call(server, "GET", f"/api/matches/{mid}/config")
    assert config["variant"] == "VOLLE_KARTE"
    assert config["rules_version"] == "bingo-v2" and config["difficulty"] == difficulty
    page.wait(f"document.querySelector('#g-label').textContent.includes('{difficulty.capitalize()}')", "Schwierigkeit im Spiel")
    fields = state(server, mid)["presentation"]["bingo_card"]
    assert fields[4] == "Bull"
    for name in ("Anna", "Ben"):
        assert page.js(f"[...document.querySelectorAll('[data-player={name}] .bingo-grid [data-field]')].map(e => e.dataset.field)") == fields
    assert page.js("getComputedStyle(document.querySelector('.bingo-grid')).gridTemplateColumns.split(' ').length") == 3
    record(server, mid, fields[0])
    page.wait("!!document.querySelector('[data-player=Anna] .bingo-grid .marked')", "Annas Treffer markiert")
    assert page.js("document.querySelector('[data-player=Anna] .bingo-grid .marked').textContent.includes('✓')")
    assert page.js("!document.querySelector('[data-player=Ben] .bingo-grid .marked')")
    assert page.js("document.querySelector('#view').scrollWidth === document.querySelector('#view').clientWidth")
    no_errors(page)


def test_golf_18_hole_scorecard_and_early_confirmation_on_portrait_tv(page, server):
    mid = create(server, "golf-v1", holes=18)
    open_game(page, server, mid)
    bind(page, server, mid)
    assert "Bahn 1 von 18" in page.js("document.querySelector('#g-label').textContent")
    assert page.js("document.querySelector('#g-co b').textContent") == "1"
    assert page.js("document.querySelectorAll('.golf-scorecard thead [data-hole]').length") == 18
    record(server, mid, "D1")
    page.wait("document.querySelector('.golf-scorecard [data-player=Anna] [data-hole=\"1\"]')?.textContent === '1'", "Schlag eingetragen")
    assert page.js("document.querySelector('[data-g=next]').textContent.includes('Einlochen')")
    page.click("#g-visit [data-g=next]")
    page.wait("document.querySelector('.player[aria-current]')?.dataset.player === 'Ben'", "Ben auf Bahn 1")
    visit(page, ["M"], "Ben")
    assert page.js("document.querySelector('#g-co b').textContent") == "2"
    assert page.js("document.querySelector('.golf-scorecard [data-player=Ben] [data-hole=\"1\"]').textContent") == "5"
    assert page.js("document.querySelector('#g-players [data-player=Ben] .p-score').textContent") == "5"
    assert page.js("document.querySelector('#view').scrollWidth === document.querySelector('#view').clientWidth")
    no_errors(page)


def test_golf_scorecard_is_available_on_the_result_page(page, server):
    mid = create(server, "golf-v1", players=("Anna",))
    for hole in range(1, 10):
        record(server, mid, f"D{hole}")
        current = state(server, mid)
        call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "manual_next", "command_id": f"test-next-{hole}", "visit_id": current["current_visit_id"],
        })
    open_neu(page, server, f"#/sieg/{mid}")
    assert win_page(page, mid) == "Anna"
    assert page.js("[...document.querySelectorAll('.golf-scorecard tbody td')].map(td => td.textContent)") == ["1"] * 9
    no_errors(page)


@pytest.mark.parametrize("mode,version,field,value", [
    ("bingo", "bingo-v2", "difficulty", "SCHWER"), ("golf", "golf-v1", "holes", "18"),
])
def test_old_ui_uses_the_shared_player_card(page, server, mode, version, field, value):
    page.goto(server + "/alt")  # alte Oberfläche seit E-143 unter /alt
    button = f"#overview-modes button[data-mode='{version}']"
    page.wait(f"document.querySelector(\"{button}\")&& !document.querySelector(\"{button}\").textContent.includes('Vorschau')", "freigegeben im Startmenü")
    page.click(button)
    page.wait(
        "!document.querySelector('#start').hidden && "
        f"document.querySelector('#new select[name=rules_version]').value === '{version}'",
        "Spielaufbau mit gewähltem Modus",
    )
    page.click(f"#start-{mode}-options input[value='{value}']")
    if mode == "bingo":
        page.click("#start-bingo-options input[value='VOLLE_KARTE']")
    page.click("#start-play")
    config, current = started_match(page, server)
    assert config["rules_version"] == version
    assert str(config[field]) == value
    if mode == "bingo":
        assert config["variant"] == "VOLLE_KARTE"
    segment = current["presentation"]["bingo_card"][0] if mode == "bingo" else "D1"
    record(server, current["match_id"], segment)
    expected = f"{segment} ✓" if mode == "bingo" else "1: 1"
    page.wait(f"document.querySelector('#players .active .legs')?.textContent.includes({json.dumps(expected)})", "Treffer auf gemeinsamer Karte")
