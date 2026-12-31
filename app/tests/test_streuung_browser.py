"""Streuung vermessen in Firefox, ohne Hardware."""
import base64
import math
import os
from contextlib import closing
from pathlib import Path

import pytest

from helpers import GameDriver
from localdarts.game import MatchConfig
from localdarts.storage import EventStore
from test_a2_arcade_browser import open_alt_match
from test_neu_browser import board_click, key, no_errors, open_neu, profiles, wait_visit
from test_ui_flows import call, server, server_instance, _server_reserve  # noqa: F401

pytestmark = pytest.mark.browser

AIM = '[data-arcade-object="aim"]'
DARTS = '[data-field=darts_per_target]'
NOTICE = "document.querySelector('#g-aim-notice')"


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


def wait_notice(page, goal):
    page.wait(f"{NOTICE}?.textContent === 'Neues Ziel {goal}'", f"Neues Ziel {goal}")
    assert page.js(f"""(() => {{
      const e = {NOTICE};
      const r = e.getBoundingClientRect();
      return e.getAttribute('role') === 'status' && getComputedStyle(e).pointerEvents === 'none'
        && r.width === innerWidth && r.height === innerHeight && !e.contains(document.activeElement)
        && e.scrollWidth <= innerWidth;
    }})()""")


def wait_hidden(page):
    page.wait(f"{NOTICE}?.textContent === ''", "Zielhinweis verschwunden", timeout=4)


def check_shade(page, board, bright, dark):
    """Firefox prüft die tatsächliche SVG-Füllfläche in Board-Koordinaten."""
    selector = f'{board} {AIM} path[fill-rule=evenodd]'
    page.wait(f"!!document.querySelector('{selector}')", "Zielfeld ausgespart")
    assert page.js(f"""(() => {{
      const shade = document.querySelector('{selector}');
      const dimmed = ([x, y]) => shade.isPointInFill(new DOMPoint(x, -y));
      return getComputedStyle(shade).fill !== 'none' && Number(getComputedStyle(shade).fillOpacity) > 0.5
        && !{bright}.some(dimmed) && {dark}.every(dimmed) && !dimmed([0, 190]);
    }})()""")
    assert not page.js(f"!!document.querySelector('{board} {AIM} circle')")


def test_single_and_bull_portrait(page, server):
    mid = call(server, "POST", "/api/matches", {
        "players": ["Anna", "Bea"], "rules_version": "streuung-vermessen-v1",
        "targets": "S20, Bull", "darts_per_target": 3,
    })["match_id"]
    open_neu(page, server, f"#/spiel/{mid}")
    check_shade(page, "#g-board", [[0, 134]], [[0, 57], [0, 103], [0, 166], [0, 0]])
    assert page.js(f"{NOTICE}.textContent") == ""
    screenshot(page, "single")
    board_click(page, 0, 134)
    wait_visit(page, ["20", "–", "–"], "Single")
    page.click("#g-visit [data-g=next]")
    wait_visit(page, ["–", "–", "–"], "Spielerwechsel bei gleichem Ziel")
    assert page.js(f"{NOTICE}.textContent") == ""
    board_click(page, 0, 134)
    wait_visit(page, ["20", "–", "–"], "Zweite Spielerin")
    page.click("#g-visit [data-g=next]")
    wait_notice(page, "Bull")
    wait_hidden(page)
    check_shade(page, "#g-board", [[0, 0], [0, 11]], [[0, 17], [0, 134]])
    screenshot(page, "bull")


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
    assert page.js("document.querySelector('[data-field=alternate_targets]').value") == "1"
    page.js("""(() => {
        const input = document.querySelector('[data-set-start]');
        input.value = 'Blau';
        input.dispatchEvent(new Event('input', {bubbles:true}));
    })()""")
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
    check_shade(page, "#g-board", [[0, 103]], [[0, 95], [0, 112], [32, 98]])
    wait_notice(page, "T20")
    page.js("window.aimStart = performance.now()")
    screenshot(page, "neues-ziel")
    wait_hidden(page)
    assert 1800 < page.js("performance.now() - aimStart") < 3500
    mid = page.js("location.hash.split('/')[2]")
    board_click(page, 0, 103)
    wait_visit(page, ["T20", "–", "–"], "Treffer auf Marke")
    screenshot(page, "treffer")
    page.click("#g-visit [data-g=chip]")
    board_click(page, 0, 115)
    wait_visit(page, ["20", "–", "–"], "Korrektur durch Zielring")
    assert page.js(f"{NOTICE}.textContent") == ""
    page.click("#g-visit [data-g=next]")
    page.wait(f"document.querySelector('{AIM} g')?.getAttribute('transform') === 'translate(-1 -1)'", "Punkt")
    assert not page.js(f"!!document.querySelector('{AIM} > path')")
    wait_notice(page, "P(-1;1)")
    screenshot(page, "zielwechsel")
    wait_hidden(page)
    screenshot(page, "punkt")
    board_click(page, 0, 0)
    page.wait("document.querySelector('#g-visit [data-g=next]')?.disabled === false", "Abschluss")
    page.click("#g-visit [data-g=next]")
    page.wait("document.querySelector('.win h1')?.textContent === 'Vermessung abgeschlossen'", "Ergebnis")
    assert not page.js(f"!!{NOTICE}")
    assert not page.js("!!document.querySelector('.win .kicker')")
    screenshot(page, "abschluss")
    assert page.js("document.querySelector('.dartset input').value") == "Blau"
    page.js("document.querySelector('.dartset input').value = 'Rot'")
    page.click(".dartset button")
    page.wait("document.querySelector('.dartset output').textContent.includes('Gespeichert')", "Dartset geändert")
    assert call(server, "GET", f"/api/matches/{mid}/spread")["players"][0]["dartset"] == "Rot"
    assert page.js("document.querySelectorAll('#endstats .heat-dot').length") == 2
    page.click(f'a[href="#/streuung/spiel/{mid}"]')
    page.wait("document.querySelector('.spread [role=status]')?.textContent.includes('60 Darts')", "Manuelle Darts")
    assert "manuell" in page.js("document.querySelector('#spread-sample').textContent")
    page.js("history.back()")
    page.wait("!!document.querySelector('[data-act=rematch]')", "Zurück zum Abschluss")
    page.click("[data-act=rematch]")
    page.wait(f"!!document.querySelector('#g-board {AIM}')", "Revanche")
    wait_notice(page, "T20")
    again = page.js("location.hash.split('/')[2]")
    assert mid != again
    config = call(server, "GET", f"/api/matches/{again}/config")
    assert config["targets"] == "T20, P(-1;1)" and config["darts_per_target"] == 3
    assert page.js("window.violations") == []
    no_errors(page)
    page.cdp("Page.reload")
    page.wait(f"!!document.querySelector('#g-board {AIM}')", "Spiel neu geladen")
    assert page.js(f"{NOTICE}.textContent") == ""
    assert page.js("window.violations") == []
    open_alt_match(page, server)
    check_shade(page, "#board-svg", [[0, 103]], [[0, 95], [0, 112]])
    screenshot(page, "alt")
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
    page.js("document.querySelector('[data-pref=alternate_targets]').value='0'")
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
    assert page.js("document.querySelector('[data-field=alternate_targets]').value") == "0"
    assert page.js("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
    no_errors(page)


@pytest.mark.parametrize("changed", ["Blau", ""])
def test_next_measurement_after_edit(page, server, changed):
    profiles(server, "Anna")
    open_neu(page, server, "#/setup/streuung-vermessen")
    page.wait("!!document.querySelector('[data-act=add-profile]')", "Aufstellung")
    page.click("[data-act=add-profile]")
    page.js("""(() => {
        const input = document.querySelector('[data-set-start]');
        input.value = 'Rot';
        input.dispatchEvent(new Event('input', {bubbles:true}));
    })()""")
    page.click("[data-act=start]")
    page.wait("!!document.querySelector('#g-board')", "Erste Messung")
    mid = page.js("location.hash.split('/')[2]")
    call(server, "POST", f"/api/matches/{mid}/commands", {"type": "abort", "command_id": "ende"})
    page.js(f"location.hash='#/sieg/{mid}'")
    page.wait("document.querySelector('.dartset input')?.value === 'Rot'", "Dartset vom Start")
    page.js(f"document.querySelector('.dartset input').value = '{changed}'")
    page.click(".dartset button")
    page.wait("document.querySelector('.dartset output').textContent.includes('Gespeichert') || "
              "document.querySelector('.dartset output').textContent.includes('entfernt')", "Änderung bestätigt")
    page.js("location.hash='#/setup/streuung-vermessen'")
    page.wait("!!document.querySelector('[data-set-start]')", "Wiederverwendete Aufstellung")
    if not changed:
        page.cdp("Page.reload")
        page.wait("!!document.querySelector('[data-set-start]')", "Aufstellung aus Browserspeicher")
    value = page.js("document.querySelector('[data-set-start]').value")
    assert value in ("", changed)
    page.click("[data-act=start]")
    page.wait("!!document.querySelector('#g-board')", "Nächste Messung")
    second = page.js("location.hash.split('/')[2]")
    assert second != mid
    assert call(server, "GET", f"/api/matches/{second}/spread")["players"][0]["dartset"] == value
    no_errors(page)


def test_dartset_error_still_starts(page, server):
    pid = profiles(server, "Anna")["Anna"]
    call(server, "POST", "/api/matches", {"match_id": "alt", "players": ["Anna"], "profiles": {"Anna": pid},
                                         "rules_version": "streuung-vermessen-v1"})
    call(server, "POST", "/api/matches/alt/dartset", {"player": "Anna", "name": "Silber"})
    call(server, "POST", "/api/matches/alt/commands", {"type": "abort", "command_id": "ende"})
    open_neu(page, server, "#/setup/streuung-vermessen")
    page.wait("!!document.querySelector('[data-set-start]')", "Profil vom letzten Spiel")
    page.wait("document.querySelector('[data-set-start]').list.options[0]?.value === 'Silber'", "Vorschlag")
    page.js("""(() => {
        const input = document.querySelector('[data-set-start]');
        input.value = 'Blau';
        input.dispatchEvent(new Event('input', {bubbles:true}));
        const original = window.fetch;
        window.fetch = (url, opts) => url.endsWith('/dartset') ? Promise.resolve(new Response('', {status:503}))
          : original(url, opts);
    })()""")
    page.click("[data-act=start]")
    page.wait("!!document.querySelector('#g-board')", "Start trotz Fehler")
    page.wait("document.querySelector('#toast').textContent.includes('Dartset')", "Hinweis zum Dartset")
    no_errors(page)


def measurements(server_instance):
    base, directory = server_instance
    pid = profiles(base, "Anna")["Anna"]
    # Gleichmäßig verteilte Winkel mit bekannter Streuung und festem Versatz.
    with closing(EventStore(directory / "localdarts.db")) as store:
        for mid, count in (("kurz", 60), ("lang", 90)):
            lineup = {"Anna": pid, "Gast": None} if mid == "kurz" else {"Anna": pid}
            config = MatchConfig(mid, tuple(lineup), profiles=lineup, rules_version="streuung-vermessen-v1",
                                 targets="Bull", darts_per_target=count + 3)
            game = GameDriver(config)
            for i in range(0, count, 3):
                game.arm()
                for j in range(i, i + 3):
                    a = 2 * math.pi * j / count
                    pos = (8 + 14 * math.sqrt(2) * math.cos(a), -6 + 21 * math.sqrt(2) * math.sin(a))
                    game.play_auto("S1", position=pos)
                game.advance()
                if mid == "kurz":
                    game.play("S2")
                    game.advance()
            if mid == "kurz":
                game.abort()
            else:
                game.play("S3")
                game.advance()
            store.create_match(config, game.match.events)
    return pid


def test_new_session_during_selection(page, server, server_instance):
    pid = measurements(server_instance)
    open_neu(page, server, f"#/streuung/profil/{pid}")
    sample = "document.querySelector('#spread-sample')?.textContent"
    page.wait(f"{sample}?.startsWith('150 Darts')", "Zwei Messungen")
    page.click('[data-session="lang"]')
    page.wait(f"{sample}?.startsWith('60 Darts')", "Nur die kurze Messung")
    page.js("""document.querySelector('[data-id="kurz"] input').value = 'Entwurf'""")
    with closing(EventStore(server_instance[1] / "localdarts.db")) as store:
        config = MatchConfig("neu", ("Anna",), profiles={"Anna": pid}, rules_version="streuung-vermessen-v1",
                             targets="Bull", darts_per_target=3)
        game = GameDriver(config)
        game.arm()
        game.play_auto("S1", position=(1, 2))
        game.advance()
        store.create_match(config, game.match.events)
    page.click("#spread-all")
    page.wait(f"{sample}?.startsWith('151 Darts')", "Alle Messungen")
    assert page.js("[...document.querySelectorAll('[data-session]:checked')].map(e=>e.dataset.session).sort()") == [
        "kurz", "lang", "neu"]
    assert page.js("""document.querySelector('[data-id="kurz"] input').value""") == "Entwurf"
    page.click('[data-session="neu"]')
    page.wait(f"{sample}?.startsWith('150 Darts')", "Neue Messung abgewählt")
    no_errors(page)


def test_profile_keeps_previous_dartset_suggestions(page, server, server_instance):
    pid = measurements(server_instance)
    for name in ("Silber", "Rot"):
        call(server, "POST", "/api/matches/lang/dartset", {"player": "Anna", "name": name})
    open_neu(page, server, f"#/streuung/profil/{pid}")
    page.wait("document.querySelector('.dartset input')?.value === 'Rot'", "Aktuelles Dartset")
    page.wait("document.querySelector('.dartset input').list.options.length === 2", "Früherer Name")
    page.js("document.querySelector('.dartset input').value = 'Blau'")
    page.click(".dartset button")
    page.wait("document.querySelector('.dartset output').textContent.includes('Gespeichert')", "Dartset geändert")
    choices = "[...document.querySelectorAll('.dartset input')].map(i=>[...i.list.options].map(o=>o.value))"
    assert page.js(choices) == [["Blau", "Rot", "Silber"], ["Blau", "Rot", "Silber"]]
    page.cdp("Page.reload")
    page.wait("document.querySelector('.dartset input')?.value === 'Blau'", "Gespeichertes Set")
    page.wait("document.querySelector('.dartset input').list.options.length === 3", "Dartset-Vorschläge")
    assert page.js(choices) == [["Blau", "Rot", "Silber"], ["Blau", "Rot", "Silber"]]
    no_errors(page)


def test_saved_dartset_survives_older_list_response(page, server, server_instance):
    pid = measurements(server_instance)
    call(server, "POST", "/api/matches/kurz/dartset", {"player": "Anna", "name": "Rot"})
    open_neu(page, server, f"#/streuung/profil/{pid}")
    value = """document.querySelector('[data-id="kurz"] input').value"""
    page.wait(f"{value} === 'Rot'", "Aktuelles Dartset")
    # Die nächste Profilabfrage wird sofort gestellt, ihre Antwort aber zurückgehalten.
    page.js("""(() => { const real = window.fetch; window.release = null; window.fetch = async (...args) => {
        const response = await real(...args);
        if (!window.release && String(args[0]).includes('/spread')) await new Promise(r => window.release = r);
        return response; }; })()""")
    page.click('[data-session="lang"]')
    page.wait("!!window.release", "Antwort zurückgehalten")
    page.js("""document.querySelector('[data-id="kurz"] input').value = 'Blau'""")
    page.click('[data-id="kurz"] button')
    page.wait("""document.querySelector('[data-id="kurz"] output').textContent.includes('Gespeichert')""", "Gespeichert")
    page.js("window.release()")
    page.wait("document.querySelector('#spread-sample')?.textContent.startsWith('60 Darts')", "Auswertung")
    assert page.js(value) == "Blau"
    no_errors(page)


def test_empty_rematch_is_no_measurement(page, server, server_instance):
    pid = measurements(server_instance)
    with closing(EventStore(server_instance[1] / "localdarts.db")) as store:
        config = MatchConfig("leer", ("Anna",), profiles={"Anna": pid}, rules_version="streuung-vermessen-v1",
                             targets="Bull", darts_per_target=3)
        store.create_match(config, GameDriver(config).match.events)
    open_neu(page, server, f"#/streuung/profil/{pid}")
    page.wait("!!document.querySelector('#spread-comparison')", "Vergleich der zwei Messungen", timeout=60)
    assert page.js("document.querySelectorAll('[data-session]').length") == 2
    no_errors(page)


def wait_map(page, level):
    page.wait("!!document.querySelector('#spread-board image') || !!document.querySelector('.spread [role=status] button')",
              "Zielkarte", timeout=20)
    assert level in page.js("document.querySelector('.spread [role=status]').textContent")
    assert page.js("document.querySelector('#spread-board image').getAttribute('href').startsWith('data:image/png')")
    assert page.js("document.querySelectorAll('#spread-board [data-layer=arcade] circle').length") >= 2
    assert page.js("[...document.querySelectorAll('.spread dt')].map(e=>e.textContent)") == ["T20", "T19", "Bull"]
    assert page.js("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
    assert page.js("[...document.querySelectorAll('.spread button')].every(b=>b.offsetWidth>=44 && b.offsetHeight>=44)")
    assert page.js("violations") == []
    no_errors(page)


def test_spread_portrait(page, server, server_instance):
    pid = measurements(server_instance)
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      window.violations = [];
      addEventListener('securitypolicyviolation', e => violations.push(e.violatedDirective));
    """)
    open_neu(page, server, "#/sieg/kurz")
    link = 'a[href="#/streuung/spiel/kurz"]'
    page.wait(f"!!document.querySelector('{link}')", "Auswertung nach Abbruch")
    assert page.js(f"""!!document.querySelector('a[href="#/streuung/profil/{pid}"]')""")
    assert not page.js("document.querySelector('.win .acts').textContent.includes('Gast')")
    page.js(f"""document.querySelector('{link}').focus()""")
    page.js("""(() => {
        const observer = new MutationObserver(() => {
            if (!document.querySelector('#spread-board image')) return;
            observer.disconnect();
            requestAnimationFrame(() => requestAnimationFrame(() => {
                window.mapTime = Math.round(performance.now() - startMap);
            }));
        });
        observer.observe(document.querySelector('#view'), {childList:true, subtree:true});
        window.startMap = performance.now();
    })()""")
    key(page, "Enter")
    wait_map(page, "vorläufig")
    assert not page.js("!!document.querySelector('#spread-comparison')")
    assert page.js("!!document.querySelector('#spread-aim circle')")
    page.wait("Number.isFinite(window.mapTime)", "Karte gezeichnet")
    elapsed = page.js("window.mapTime")
    print(f"Firefox bis Zielkarte (60 Darts): {elapsed} ms")
    screenshot(page, "zielkarte")
    page.js("document.querySelector('[data-choice=Gast]').focus()")
    key(page, "Enter")
    page.wait("document.querySelector('#spread-sample').textContent.includes('20 ausgeschlossen')", "Gast")
    assert "60 Darts" in page.js("document.querySelector('.spread [role=status]').textContent")
    assert not page.js("!!document.querySelector('#spread-board')")
    page.js("history.back()")
    page.wait("!!document.querySelector('.win h1')", "Zurück zum Ergebnis")
    page.js(f"location.hash='#/profile/{pid}'")
    profile_link = f'a[href="#/streuung/profil/{pid}"]'
    page.wait(f"!!document.querySelector('{profile_link}')", "Profilzugang")
    page.click(profile_link)
    wait_map(page, "belastbar")
    assert page.js("[...document.querySelectorAll('#spread-result > section > h2')].map(e=>e.textContent)") == [
        "Fazit: Wohin beim Punkten zielen?", "Warum dort?", "Vergleich deiner beiden Messungen",
        "Wenn das Ziel verdeckt ist", "Was du üben kannst", "Karte"]
    assert page.js("document.querySelectorAll('#spread-comparison svg').length") == 2
    assert page.js("document.querySelectorAll('#spread-comparison tbody tr').length") >= 6
    assert page.js("[...document.querySelectorAll('#spread-comparison h3')].map(e=>e.textContent)") == [
        "1. Messung · 60 Darts", "2. Messung · 90 Darts"]
    assert page.js("[...document.querySelectorAll('#spread-comparison .dartboard')].map(e=>"
                   "e.querySelectorAll('[data-layer=arcade] circle').length)") == [61, 91]
    screenshot(page, "profil-oben")
    page.js("document.querySelector('#spread-comparison').scrollIntoView()")
    screenshot(page, "vergleich")
    page.js("document.querySelector('#spread-comparison').previousElementSibling.scrollIntoView()")
    screenshot(page, "warum")
    page.js("document.querySelector('#spread-comparison').nextElementSibling.scrollIntoView()")
    screenshot(page, "ausweichen")
    check_variants(page, "hoch")
    assert "150 Darts" in page.js("document.querySelector('#spread-sample').textContent")
    values = page.js("[...document.querySelectorAll('.spread-charts section:nth-child(2) b')].map(b=>b.textContent)")
    for value, expected in zip(values[:2], (14, 21), strict=True):
        assert float(value.split()[0].replace(',', '.')) == pytest.approx(expected, abs=3)
    assert "rechts" in values[2] and "unten" in values[2]
    shift = [float(v.replace(',', '.')) for v in values[2].split() if ',' in v]
    assert shift == pytest.approx([8, 6], abs=1)
    screenshot(page, "profilkarte")
    page.js("document.querySelector('#spread-sessions .dartset input').value = 'Training'")
    page.click("#spread-sessions .dartset button")
    page.wait("document.querySelector('.dartset output').textContent.includes('Gespeichert')", "Set im Profil")
    assert "Training" in call(server, "GET", f"/api/profiles/{pid}/dartsets")["names"]
    screenshot(page, "auswahl")
    page.click('[data-session="lang"]')
    wait_map(page, "vorläufig")
    assert not page.js("!!document.querySelector('#spread-comparison')")
    assert page.js("document.querySelector('[data-map=zonen]').getAttribute('aria-pressed')") == "true"
    assert "60 Darts" in page.js("document.querySelector('#spread-sample').textContent")
    page.click('[data-session="kurz"]')
    page.wait("document.querySelector('.spread [role=status]').textContent.includes('Wähle mindestens')", "Leere Auswahl")
    assert not page.js("!!document.querySelector('#spread-board')")
    page.click("#spread-all")
    wait_map(page, "belastbar")
    page.js("""document.querySelector('[data-choice="7d"]').focus()""")
    key(page, "Enter")
    page.wait("document.querySelector('#spread-sample').textContent.startsWith('0 Darts')", "Zeitraum")
    assert not page.js("!!document.querySelector('#spread-board')")
    page.click("[data-act=back]")
    page.wait("!!document.querySelector('#profile-stats')", "Zurück zum Profil")
    assert page.js("violations") == []
    no_errors(page)


def test_spread_narrow_retry(page, server, server_instance):
    measurements(server_instance)
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      window.violations = [];
      addEventListener('securitypolicyviolation', e => violations.push(e.violatedDirective));
      window.busyCamera = true;
      window.starts = 0;
      const nativeFetch = window.fetch;
      window.fetch = (url, opts) => {
        if (busyCamera && url === '/api/live') return Promise.resolve(Response.json({enabled:true, attached_match:'live'}));
        if (url === '/api/matches/live') return Promise.resolve(Response.json({status:'LAEUFT'}));
        return nativeFetch(url, opts);
      };
      const NativeWorker = window.Worker;
      window.Worker = class extends NativeWorker {
        constructor(...args) { super(...args); starts++; }
      };
    """)
    open_neu(page, server, "#/streuung/spiel/kurz", size=(320, 740))
    page.wait("document.querySelector('.spread [role=status]')?.textContent.includes('Kameraspiel')", "Kamerasperre")
    assert page.js("starts") == 0
    page.js("""(() => {
      window.busyCamera = false;
      window.savedWorker = window.Worker;
      window.Worker = class {
        postMessage({id}) {
          this.onmessage({data:{id:id-1, error:"veraltet"}});
          window.ignoredStale = !window.terminated;
          this.onmessage({data:{id, error:"Test"}});
        }
        terminate() { window.terminated = true; }
      };
    })()""")
    page.click(".spread [role=status] button")
    page.wait("document.querySelector('.spread [role=status]').textContent.includes('fehlgeschlagen')", "Workerfehler")
    assert page.js("window.ignoredStale && window.terminated") is True
    page.js("window.Worker = savedWorker")
    page.click(".spread [role=status] button")
    wait_map(page, "vorläufig")
    page.js("document.querySelector('#spread-board').scrollIntoView({block:'center'})")
    screenshot(page, "karte-schmal")
    check_variants(page, "handy")
    assert page.js("starts") == 1


def check_variants(page, size):
    names = ["Felder", "Top 3", "Zahlenkranz", "Trefferwolke", "Zonen"]
    assert page.js("[...document.querySelectorAll('[data-map]')].map(b=>b.textContent)") == names
    page.click("[data-map=felder]")
    page.js("document.querySelector('[data-map=felder]').focus()")
    for i, name in enumerate(names):
        if i:
            key(page, "ArrowRight")
        page.wait(f"document.querySelector('[data-map][aria-pressed=true]')?.textContent === '{name}'", name)
        assert page.js("document.querySelectorAll('#spread-variant .spread-legend i').length") >= 2
        assert page.js("document.querySelector('#view').scrollWidth <= document.querySelector('#view').clientWidth")
        if i == 0:
            assert page.js("document.querySelectorAll('#spread-variant line.rank-line').length") == 3
        if i == 3:
            assert page.js("document.querySelectorAll('#spread-variant .dartboard').length") == 2
        if i == 4:
            assert page.js("document.querySelectorAll('#spread-variant path[stroke-linejoin=round]').length") == 2
        page.js("document.querySelector('#spread-maps').scrollIntoView()")
        screenshot(page, f"{size}-{name.lower().replace(' ', '')}")
        if size == "handy":
            page.js("document.querySelector('#spread-variant .spread-legend').scrollIntoView({block:'end'})")
            screenshot(page, f"{size}-{name.lower().replace(' ', '')}-legende")
        assert page.js("violations") == []
        no_errors(page)
