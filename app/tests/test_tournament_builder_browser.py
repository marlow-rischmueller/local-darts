"""D1 in Firefox auf dem Hochkant-TV, ohne Hardwarezugriff."""

from test_neu2_browser import call, finish_x01_301, no_errors, open_neu
from test_ui_flows import pytestmark, server  # noqa: F401


TREE_LAYOUT_ERRORS = """(() => {
    const tree = document.querySelector('.elimination');
    const cards = [...tree.querySelectorAll('.pair')];
    const boxes = cards.map(card => card.getBoundingClientRect());
    const bounds = tree.getBoundingClientRect();
    const errors = [];
    if (document.querySelector('#view').scrollWidth > innerWidth) errors.push('Seite zu breit');
    cards.forEach((card, i) => {
        const a = boxes[i];
        const code = card.querySelector('.pair-code').textContent;
        if (card.scrollWidth > card.clientWidth + 2) {
            errors.push(`${code}: Inhalt ${card.scrollWidth}px bei ${card.clientWidth}px`);
        }
        // Firefox kann beim Auflösen der Spaltenbreite auf CSS-Subpixel runden.
        if (a.left < bounds.left - 1 || a.right > bounds.right + 1 ||
            a.top < bounds.top - 1 || a.bottom > bounds.bottom + 1) {
            errors.push(`${code}: Karte außerhalb des Baums (${a.right} > ${bounds.right})`);
        }
        for (let j = i + 1; j < boxes.length; j++) {
            const b = boxes[j];
            if (a.right > b.left && b.right > a.left && a.bottom > b.top && b.bottom > a.top) {
                errors.push(`${code}: Überlappung mit ${cards[j].querySelector('.pair-code').textContent}`);
            }
        }
    });
    return errors;
})()"""


def test_double_setup_and_brackets_at_1080x1920(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
    open_neu(page, server, "#/turnier/neu")
    page.wait("!!document.querySelector('[data-turnier=neu]')", "Turnieraufbau")
    assert page.js("document.querySelectorAll('[data-phase]').length") == 0
    assert page.js("document.querySelector('#t-problem').textContent") == "Spielphase wählen"
    assert page.js("document.querySelector('[data-act=t-create]').disabled")
    for seed in range(1, 17):
        page.click("[data-act=t-add-guest]")
        page.js(f"""(() => {{
            const input = [...document.querySelectorAll('[data-tguest]')].pop();
            input.value = 'Gast {seed} mit einem langen Anzeigenamen';
            input.dispatchEvent(new Event('input', {{bubbles: true}}));
        }})()""")
    assert page.js("document.querySelector('[data-act=t-create]').disabled")
    page.click("[data-act=t-add-double]")
    assert not page.js("document.querySelector('[data-act=t-create]').disabled")
    page.click_text("[data-phase='0'] summary", "Double-Elimination-Regeln")
    assert page.js("document.querySelector('[data-phase=\"0\"]').innerText.includes("
                   "'Der Verlierer belegt Platz 2, auch wenn es seine erste Niederlage ist.')")
    page.click("[data-phase-rounds] > summary")
    page.js("""(() => {
        const input = document.querySelector('[data-phase-field=final_best_of]');
        input.value = '3';
        input.dispatchEvent(new Event('input', {bubbles: true}));
    })()""")
    page.click("[data-act=t-create]")
    page.wait("!!document.querySelector('[data-bracket=final]')", "Grand Final im Spielplan")
    tid = page.js("document.querySelector('[data-turnier=baum]').dataset.tid")
    tournament = call(server, "GET", f"/api/tournaments/{tid}")
    assert tournament["phases"][0]["kind"] == "double_elimination"
    assert next(row for row in tournament["pairings"] if row["bracket"] == "final")["best_of"] == 3
    assert page.js("document.querySelectorAll('[data-bracket=winner] [data-pair]').length") == 15
    assert page.js("document.querySelectorAll('[data-bracket=loser] [data-pair]').length") == 14
    assert page.js(TREE_LAYOUT_ERRORS) == []
    scroll_width, client_width, final_right, scroll_right = page.js("""(() => {
        const scroll = document.querySelector('.tree-scroll');
        scroll.scrollLeft = scroll.scrollWidth;
        return [scroll.scrollWidth, scroll.clientWidth,
            document.querySelector('[data-bracket=final] .pair').getBoundingClientRect().right,
            scroll.getBoundingClientRect().right];
    })()""")
    assert scroll_width > client_width
    assert final_right <= scroll_right + 1
    page.click("[data-act=t-next]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Partie offen")
    no_errors(page)


def test_eight_player_tree_and_hide_at_1080x1920(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
    tournament = call(server, "POST", "/api/tournaments", {
        "participants": [{"guest_name": f"Spieler {seed} mit langem Anzeigenamen"} for seed in range(1, 9)],
        "phases": [{"kind": "double_elimination"}],
    })
    tid = tournament["tournament_id"]
    open_neu(page, server, f"#/turnier/{tid}")
    page.wait("document.querySelectorAll('.tree-lines path').length === 13", "nur Siegerlinien")
    assert page.js("innerWidth === 1080 && innerHeight === 1920")
    assert page.js(TREE_LAYOUT_ERRORS) == []
    assert page.js("""(() => {
        const center = id => {
            const r = document.querySelector(`[data-pair="${id}"]`).getBoundingClientRect();
            return (r.top + r.bottom) / 2;
        };
        const gf = document.querySelector('[data-bracket=final]').getBoundingClientRect();
        const winner = document.querySelector('[data-bracket=winner]').getBoundingClientRect();
        const loser = document.querySelector('[data-bracket=loser]').getBoundingClientRect();
        return Math.abs(center(2) - (center(4) + center(5)) / 2) < 1 &&
            Math.abs(center(21) - (center(19) + center(20)) / 2) < 1 &&
            gf.top >= winner.bottom && gf.bottom <= loser.top &&
            document.querySelector('[data-pair="19"]').textContent.includes('Verlierer HF2');
    })()""")
    width = page.js("document.querySelector('.elimination').offsetWidth")
    assert page.js("document.querySelector('.tree-scroll').scrollWidth <= document.querySelector('.tree-scroll').clientWidth")
    page.click("[data-act=t-lines]")
    assert page.js("getComputedStyle(document.querySelector('.tree-lines')).display === 'none'")
    assert page.js("document.querySelector('.elimination').offsetWidth") < width
    assert page.js(TREE_LAYOUT_ERRORS) == []
    page.js("location.hash = '#/turnier'")
    page.wait("!!document.querySelector('[data-turnier=liste] [data-tid]')", "Turnierliste")
    assert not page.js("!!document.querySelector('[data-act=t-hide]')")
    assert not page.js("!!document.querySelector('#t-hidden')")
    page.click(".tlist a")
    page.wait("document.querySelector('[data-act=t-lines]')?.getAttribute('aria-pressed') === 'false'", "Linienwahl")
    page.click("[data-act=t-abort]")
    page.click("#dlg-ok")
    page.wait("document.querySelector('.tbanner')?.textContent.includes('Turnier abgebrochen')", "Abbruch")
    page.js("location.hash = '#/turnier'")
    page.wait("!!document.querySelector('[data-act=t-hide]')", "Ausblenden verfügbar")
    page.click("[data-act=t-hide]")
    assert page.js("document.querySelector('#dlg-t').textContent") == "Turnier ausblenden?"
    page.click("#dlg-no")
    assert page.js("document.querySelectorAll('.tlist li').length") == 1
    page.click("[data-act=t-hide]")
    page.click("#dlg-ok")
    page.wait("!!document.querySelector('#t-hidden summary')", "Turnier ausgeblendet")
    assert page.js("document.querySelector('#t-hidden summary').textContent") == "Ausgeblendete anzeigen (1)"
    assert not page.js("document.querySelector('#t-hidden').open")
    assert not page.js("!!document.querySelector('[data-turnier=liste] > .tlist li')")
    assert call(server, "GET", f"/api/tournaments/{tid}")["status"] == "aborted"
    page.click("#t-hidden summary")
    assert page.js("document.querySelector('#t-hidden').open")
    assert page.js("document.querySelector('#t-hidden li a').dataset.tid") == tid
    assert page.js("document.querySelector('#t-hidden li').classList.contains('dim')")
    page.click("#t-hidden [data-act=t-unhide]")
    page.wait("!document.querySelector('#t-hidden') && !!document.querySelector('.tlist [data-act=t-hide]')",
              "Turnier wieder eingeblendet")
    assert page.js("document.querySelector('.tlist a').dataset.tid") == tid
    no_errors(page)


def test_swiss_rules_explain_priority_of_cross_pairings(page, server):
    open_neu(page, server, "#/turnier/neu")
    page.wait("!!document.querySelector('[data-turnier=neu]')", "Turnieraufbau")
    page.click("[data-act=t-add-swiss]")
    text = page.js("""[...document.querySelectorAll('summary')]
        .find(s => s.textContent === 'Swiss-Regeln').nextElementSibling.textContent""")
    assert "zuerst die Anzahl der Ausweichpaarungen" in text
    assert "danach ihr Gesamtbilanzabstand" in text


def test_builder_creates_and_plays_group_at_1080x1920(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=1080, height=1920, deviceScaleFactor=1, mobile=False)
    open_neu(page, server, "#/turnier/neu")
    page.wait("!!document.querySelector('[data-turnier=neu]')", "Turnieraufbau")
    for name in ("Anna", "Ben", "Cem"):
        page.click("[data-act=t-add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-tguest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    page.click("[data-act=t-add-group]")
    page.click("[data-act=t-add-knockout]")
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
    page.click("[data-act=t-add-knockout]")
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
    page.click("[data-act=t-add-knockout]")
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


def test_swiss_setup_and_rematch_notice_in_neu(page, server):
    open_neu(page, server, "#/turnier/neu")
    page.wait("!!document.querySelector('[data-turnier=neu]')", "Turnieraufbau")
    for name in ("Anna", "Ben", "Cem"):
        page.click("[data-act=t-add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-tguest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    page.click("[data-act=t-add-swiss]")
    assert page.js("document.querySelector('[data-act=t-create]').disabled")
    page.click("[data-act=t-add-knockout]")
    page.click("[data-phase='0'] [data-act=opt][data-name=start_score][data-val='301']")
    for key, value in (("first_round", "seeded"), ("win_target", "3"), ("loss_limit", "3")):
        page.js(f"""(() => {{
            const field = document.querySelector('[data-phase-field={key}]');
            field.value = {value!r};
            field.dispatchEvent(new Event('input', {{ bubbles: true }}));
        }})()""")
    page.click("[data-phase-rounds] summary")
    page.js("""(() => {
        const field = document.querySelector('[data-phase-field=editRecord]');
        field.value = '2-0';
        field.dispatchEvent(new Event('input', { bubbles: true }));
        const bestOf = document.querySelector('[data-phase-field=record-2-0]');
        bestOf.value = '3';
        bestOf.dispatchEvent(new Event('input', { bubbles: true }));
    })()""")
    page.click("[data-act=t-create]")
    page.wait("document.body.innerText.includes('Swiss-Tabelle')", "Swiss-Tabelle")
    tid = page.js("document.querySelector('[data-turnier=baum]').dataset.tid")
    tournament = call(server, "GET", f"/api/tournaments/{tid}")
    assert [phase["kind"] for phase in tournament["phases"]] == ["swiss", "knockout"]
    assert tournament["phases"][0]["record_best_of"] == {"2-0": 3}
    assert tournament["pairings"][0]["seeds"] == [1, 2]
    page.click("[data-act=t-next]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Swiss-Partie offen")
    match_id = page.js("location.hash.split('/')[2]")
    assert finish_x01_301(server, match_id, "swiss-neu")["winner"] == "Anna"
    rematch = call(server, "POST", "/api/tournaments", {
        "participants": [{"guest_name": name} for name in ("Alice", "Bob", "Charlie", "Dora")],
        "phases": [{"kind": "swiss", "first_round": "seeded", "win_target": 4,
                    "loss_limit": 4, "rules": {"start_score": 2}}],
    })
    url = f"/api/tournaments/{rematch['tournament_id']}"
    for index in range(7):
        if any(p["rematch_round"] for p in rematch["pairings"]):
            break
        mid = call(server, "POST", f"{url}/start", {"pair_id": rematch["next_pairing_id"]})["match_id"]
        match = call(server, "GET", f"/api/matches/{mid}")
        if index == 3:
            match = call(server, "POST", f"/api/matches/{mid}/commands", {
                "type": "manual_next", "command_id": "swiss-pass", "visit_id": match["current_visit_id"],
            })["state"]
        visit = match["current_visit_id"]
        call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": f"swiss-dart-{index}", "visit_id": visit, "segment": "D1",
        })
        call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "manual_next", "command_id": f"swiss-next-{index}", "visit_id": visit,
        })
        rematch = call(server, "GET", url)
    open_neu(page, server, f"#/turnier/{rematch['tournament_id']}")
    page.wait("!!document.querySelector('[data-swiss-pairing-notice]')", "Hinweis auf Wiederholung")
    assert "Wiederholung" in page.js("document.querySelector('[data-swiss-pairing-notice]').textContent")
    no_errors(page)
