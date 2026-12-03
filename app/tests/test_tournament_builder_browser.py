"""D1 in Edge auf dem Hochkant-TV, ohne Hardwarezugriff."""

from test_neu2_browser import call, finish_x01_301, no_errors, open_neu
from test_ui_flows import edge, page, pytestmark, server  # noqa: F401


def test_builder_creates_and_plays_group_at_1080x1920(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
    open_neu(page, server, "#/turnier/neu")
    page.wait("!!document.querySelector('[data-turnier=neu]')", "Turnieraufbau")
    for name in ("Anna", "Ben", "Cem"):
        page.click("[data-act=t-add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-tguest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    page.click("[data-act=t-add-group]")
    page.click("[data-phase='0'] [data-act=opt][data-name=start_score][data-val='301']")
    page.click("[data-act=t-create]")
    page.wait("!!document.querySelector('[data-turnier=baum] table')", "Gruppentabelle")
    tid = page.js("document.querySelector('[data-turnier=baum]').dataset.tid")
    tournament = call(server, "GET", f"/api/tournaments/{tid}")
    assert [phase["kind"] for phase in tournament["phases"]] == ["groups", "knockout"]
    for index in range(3):
        page.click("[data-act=t-next]")
        page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Gruppenpartie offen")
        mid = page.js("location.hash.split('/')[2]")
        assert finish_x01_301(server, mid, f"d1-{index}")["status"] == "BEENDET"
        page.wait(f"location.hash === '#/sieg/{mid}' && !!document.querySelector('[data-act-link=turnier]')", "Turnierlink")
        page.click("[data-act-link=turnier]")
        page.wait("!!document.querySelector('[data-turnier=baum] table')", "Zurück zur Tabelle")
    page.wait("!!document.querySelector('.bracket .pair')", "K.-o.-Baum")
    assert page.js("innerWidth === 1080 && innerHeight === 1920 && document.documentElement.scrollWidth <= innerWidth")
    no_errors(page)


def test_group_recommendations_and_withdrawal_in_neu(page, server):
    open_neu(page, server, "#/turnier/neu")
    page.wait("!!document.querySelector('[data-turnier=neu]')", "Turnieraufbau")
    for name in ("Anna", "Ben", "Cem", "Dana"):
        page.click("[data-act=t-add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-tguest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    page.click("[data-act=t-add-group]")
    assert page.js("document.querySelector('[data-phase-field=group_size]').value") == "4"
    assert page.js("!document.querySelector('[data-group-recommended]').hidden")
    assert "Es kommen 2 Spieler" in page.js("document.querySelector('[data-group-summary]').textContent")
    page.js("""(() => {
        const field = document.querySelector('[data-phase-field=group_size]');
        field.value = '2';
        field.dispatchEvent(new Event('input', { bubbles: true }));
    })()""")
    assert page.js("document.querySelector('[data-group-recommended]').hidden")
    assert "2 Gruppen mit je 2 Spielern" in page.js("document.querySelector('[data-group-summary]').textContent")
    page.click("[data-act=t-create]")
    page.wait("!!document.querySelector('[data-turnier=baum] table')", "Gruppentabelle")
    page.click("details:has([data-act=t-withdraw]) > summary")
    page.click("[data-act=t-withdraw][data-seed='1']")
    page.click("#dlg-ok")
    page.wait("document.body.innerText.includes('Aufgegeben oder nicht angetreten: Anna')", "Aufgabe gewertet")
    tid = page.js("document.querySelector('[data-turnier=baum]').dataset.tid")
    tournament = call(server, "GET", f"/api/tournaments/{tid}")
    assert tournament["withdrawn"] == [1]
    assert tournament["pairings"][0]["status"] == "forfeit"
    no_errors(page)


def test_template_management_and_manual_bull_off_in_neu(page, server):
    open_neu(page, server, "#/turnier/neu")
    page.wait("!!document.querySelector('[data-turnier=neu]')", "Turnieraufbau")
    page.click("[data-act=t-starter][data-val=bull_off]")
    page.click("details:has([data-act=t-template-save]) > summary")
    page.js("document.querySelector('#t-template-name').value = 'Freitag'")
    page.click("[data-act=t-template-save]")
    page.wait("document.querySelector('#t-template option:checked').textContent === 'Freitag'", "Vorlage gespeichert")
    page.click("[data-act=t-starter][data-val=random]")
    page.click("[data-act=t-template-load]")
    page.wait("document.querySelector('[data-act=t-starter][data-val=bull_off]').getAttribute('aria-pressed') === 'true'",
              "Anwurf aus Vorlage geladen")
    assert page.js("document.querySelectorAll('[data-tguest]').length") == 0
    page.js("document.querySelector('#t-template-name').value = 'Liga'")
    page.click("[data-act=t-template-rename]")
    page.wait("document.querySelector('#t-template option:checked').textContent === 'Liga'", "Vorlage umbenannt")
    page.click("[data-act=t-template-delete]")
    page.click("#dlg-ok")
    page.wait("document.querySelectorAll('#t-template option').length === 1", "Vorlage gelöscht")
    for name in ("Anna", "Ben", "Cem"):
        page.click("[data-act=t-add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-tguest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    page.click("[data-act=t-create]")
    page.wait("!!document.querySelector('[data-turnier=baum]')", "Turnier angelegt")
    page.click("[data-act=t-next]")
    page.click("[data-bull=method][data-id=distance]")
    page.click("[data-bull=dist][data-id='3']")
    page.click("[data-bull=dist][data-id='2']")
    page.click("[data-bull=apply]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Turnierpartie offen")
    mid = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{mid}")["current_player"] == "Cem"
    no_errors(page)


def test_camera_bull_off_returns_to_tournament_match_in_neu(page, server):
    tournament = call(server, "POST", "/api/tournaments", {
        "participants": [{"guest_name": name} for name in ("Anna", "Ben", "Cem")],
        "phases": [{"kind": "knockout", "starter": "bull_off"}],
    })
    open_neu(page, server, f"#/turnier/{tournament['tournament_id']}")
    page.wait("!!document.querySelector('[data-act=t-next]')", "Turnier offen")
    page.click("[data-act=t-next]")
    page.click("[data-bull=camera]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Ausbullen offen")
    mid = page.js("location.hash.split('/')[2]")
    url = f"/api/matches/{mid}/commands"
    state = call(server, "GET", f"/api/matches/{mid}")
    for i, (segment, position) in enumerate((("S20", [25, 0]), ("D25", [3, 0]))):
        state = call(server, "POST", url, {"type": "record_dart", "command_id": f"bull-{i}",
                                         "visit_id": state["current_visit_id"], "segment": segment, "position": position})["state"]
        state = call(server, "POST", url, {"type": "manual_next", "command_id": f"bull-next-{i}",
                                         "visit_id": state["current_visit_id"]})["state"]
    page.wait("!!document.querySelector('[data-g=bull-apply]')", "Ausbullergebnis übernehmen")
    page.click("[data-g=bull-apply]")
    page.wait(f"location.hash.startsWith('#/spiel/') && !location.hash.endsWith('{mid}')", "Turnierpartie offen")
    started = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{started}")["current_player"] == "Cem"
    no_errors(page)
