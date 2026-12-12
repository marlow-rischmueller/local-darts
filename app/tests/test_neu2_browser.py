"""U-Neu Teil 2: alle Modus-Typen in der neuen Spielansicht bis zum Sieg, Ausbullen, Teamnamen, Ghost-Legs (Firefox, BiDi)."""
from __future__ import annotations

import pytest

from test_neu_browser import key, no_errors, open_neu, profiles
from test_ui_flows import call, server, state  # noqa: F401

pytestmark = pytest.mark.browser


def create(server, rules_version, players=("Anna", "Ben"), **rules):
    body = {"rules_version": rules_version, "lineup": [{"slot": i + 1, "guest_name": n} for i, n in enumerate(players)], **rules}
    return call(server, "POST", "/api/matches", body)["match_id"]


def open_game(page, server, mid):
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("!!document.querySelector('#g .player') && document.querySelector('#g-throw').textContent === 'Dart 1 von 3'", "Spiel offen")


def chips(page):
    return page.js("[...document.querySelectorAll('#g-visit .dchip')].filter((c) => !c.classList.contains('empty')).length")


def visit(page, darts, who=None):
    """Eine Aufnahme per Tastatur eingeben (z. B. ["T20", "M", "D1"]) und mit „Weiter“ abschließen."""
    if who:
        page.wait(f"document.querySelector('.player[aria-current] .p-name')?.textContent.startsWith({who!r})", f"{who} am Wurf")
    rev = state(page.server, page.mid)["revision"]
    for n, dart in enumerate(darts, start=1):
        for _attempt in range(3):
            page.js("document.querySelector('#toast').textContent = ''")
            for ch in dart:
                key(page, ch)
            # Schnelle Eingabe während der Speicherung des vorigen Darts wird bewusst verworfen (Toast, kein POST) → erneut tippen.
            page.wait(f"[...document.querySelectorAll('#g-visit .dchip')].filter((c) => !c.classList.contains('empty')).length >= {n}"
                      " || location.hash.startsWith('#/sieg/')"
                      " || document.querySelector('#toast').textContent.includes('noch gespeichert')", f"Dart {n} ({dart}) oder Hinweis", timeout=10)
            if not page.js("document.querySelector('#toast').textContent.includes('noch gespeichert')"):
                break
        page.wait(f"[...document.querySelectorAll('#g-visit .dchip')].filter((c) => !c.classList.contains('empty')).length >= {n}"
                  f" || location.hash.startsWith('#/sieg/')", f"Dart {n} ({dart})", timeout=10)
        if page.js("location.hash.startsWith('#/sieg/')"):
            return
    page.wait("!document.querySelector('#g-visit [data-g=next]')?.disabled || location.hash.startsWith('#/sieg/')", "Weiter möglich")
    if page.js("location.hash.startsWith('#/sieg/')"):
        return
    page.click("#g-visit [data-g=next]")
    page.wait(f"location.hash.startsWith('#/sieg/') || (document.querySelector('#g-throw').textContent === 'Dart 1 von 3')", "nächste Aufnahme")
    assert state(page.server, page.mid)["revision"] > rev


def win_page(page, mid):
    page.wait(f"location.hash === '#/sieg/{mid}' && !!document.querySelector('.win h1')", "Siegseite")
    return page.js("document.querySelector('.win h1').textContent")


def final_rows(page):
    return page.js("[...document.querySelectorAll('.win table.final tbody tr')].map((r) => [r.dataset.final, r.classList.contains('winner'), r.cells[1].textContent.trim()])")


def bind(page, server, mid):
    page.server, page.mid = server, mid


def test_cricket_setup_marks_and_win(page, server):
    open_neu(page, server, "#/setup/cricket-standard")
    page.wait("!!document.querySelector('[data-setup=cricket-standard]')", "Setup Cricket", timeout=30)  # erster Aufruf der Datei: erster Seitenaufruf unter Volllast
    assert "Kurzregel" in page.js("document.querySelector('.tldr').textContent")
    assert page.js("!!document.querySelector('.tldr details')")  # ganze Regel einen Tipp entfernt
    for name in ("Anna", "Ben"):
        page.click("[data-act=add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-guest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    # Rundenlimit auf das Minimum
    while page.js("!document.querySelector('[data-act=step][data-name=rounds][data-d=\"-1\"]')?.disabled"):
        page.js("document.querySelector('#more') && (document.querySelector('#more').open = true)")
        page.click("[data-act=step][data-name=rounds][data-d='-1']")
    rounds = int(page.js("document.querySelector('#f-rounds').textContent"))
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Spiel offen")
    mid = page.js("location.hash.split('/')[2]")
    bind(page, server, mid)
    assert page.js("document.querySelectorAll('#g [data-player=Anna] .mark').length") == 7
    visit(page, ["T20", "T19", "D18"], "Anna")
    page.wait("document.querySelector('#g [data-player=Anna] .mark[data-target=\"20\"]')?.classList.contains('closed')", "20 geschlossen")
    assert page.js("document.querySelector('#g [data-player=Anna] .mark[data-target=\"18\"] b').textContent") == "X"
    assert page.js("document.querySelector('#g [data-player=Anna] .p-meta')") is None  # kein Fließtext mehr
    visit(page, ["M", "M", "M"], "Ben")
    for _ in range(rounds - 1):
        visit(page, ["T20", "T20", "T20"], "Anna")
        if page.js("location.hash.startsWith('#/sieg/')"):
            break
        visit(page, ["M", "M", "M"], "Ben")
    assert win_page(page, mid) == "Anna"
    rows = final_rows(page)
    assert rows[0][0] == "Anna" and rows[0][1] is True and rows[1][1] is False, rows
    assert page.js("document.querySelector('.win table.final th.num').textContent") == "Punkte"
    no_errors(page)


def test_training_checkout_121_single_player_win(page, server):
    mid = create(server, "checkout-121-v1", players=("Anna",), attempts=1)
    open_game(page, server, mid)
    bind(page, server, mid)
    page.wait("document.querySelector('#g-co').textContent.length > 0", "Checkout-Vorschlag")
    visit(page, ["T20", "T11", "D14"], "Anna")
    win_page(page, mid)
    assert page.js("document.querySelectorAll('.win table.final tbody tr').length") == 1
    assert page.js("!!document.querySelector('[data-act=rematch]')")
    no_errors(page)


def test_party_shanghai_win_and_rules_in_menu(page, server):
    mid = create(server, "shanghai-v1", rounds=1)
    open_game(page, server, mid)
    bind(page, server, mid)
    page.wait("document.querySelector('#g-co').textContent.includes('1')", "Ziel 1")
    page.click("#g-menu")
    page.click("[data-g=rules]")
    page.wait("document.querySelector('#dlg').open && document.querySelector('#dlg-body .rules')?.textContent.length > 20", "volle Regel")
    page.click("#dlg-no")
    visit(page, ["1D", "1T", "1"], "Anna")  # S1, D1, T1 = Shanghai (Tastatur: „1“ dann Multiplikator schließt ab)
    assert win_page(page, mid) == "Anna"
    assert [r[0] for r in final_rows(page)] == ["Anna", "Ben"]
    no_errors(page)


def test_count_up_highscore_and_arcade_until_end(page, server):
    mid = create(server, "highscore-v1", rounds=1)
    open_game(page, server, mid)
    bind(page, server, mid)
    visit(page, ["T20", "T20", "T20"], "Anna")
    visit(page, ["S5", "M", "M"], "Ben")
    assert win_page(page, mid) == "Anna"
    rows = final_rows(page)
    assert rows == [["Anna", True, "180"], ["Ben", False, "5"]], rows
    # Arcade-Modus (Board-Überlagerung) läuft in derselben Spielansicht.
    mid2 = create(server, "fruit-samurai-v1", players=("Anna",))
    open_game(page, server, mid2)
    bind(page, server, mid2)
    page.wait("document.querySelector('#g-board [data-layer=arcade]')?.children.length > 0", "Arcade-Überlagerung")
    visit(page, ["T20", "S5", "M"], "Anna")
    no_errors(page)


def test_x01_bot_plays_its_turn(page, server):
    body = {"rules_version": "x01-v1", "start_score": 301, "lineup": [{"slot": 1, "guest_name": "Anna"}, {"slot": 2, "bot_level": 50}]}
    mid = call(server, "POST", "/api/matches", body)["match_id"]
    open_game(page, server, mid)
    bind(page, server, mid)
    visit(page, ["T20", "T20", "T20"], "Anna")
    page.wait("document.querySelector('.player[aria-current] .p-name')?.textContent.startsWith('Anna') && document.querySelector('#g-throw').textContent === 'Dart 1 von 3'",
              "Bot hat geworfen", timeout=30)
    st = state(server, mid)
    assert any(d["player"] == "Bot 50" for d in st["darts"]) or st["scores"][next(n for n in st["scores"] if n != "Anna")] < 301
    no_errors(page)


def test_bull_off_orders_lineup_before_start(page, server):
    open_neu(page, server, "#/setup/x01")
    page.wait("!!document.querySelector('[data-setup=x01]')", "Setup")
    for name in ("Anna", "Ben", "Clara"):
        page.click("[data-act=add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-guest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    page.wait("!document.querySelector('[data-act=bull]').disabled", "Ausbullen möglich")
    page.click("[data-act=bull]")
    page.wait("document.querySelector('#dlg').open", "Ausbullen offen")
    page.click("[data-bull=method][data-id=hit]")
    for label in ("Outer Bull", "Bull", "Bull"):  # Anna, Ben, Clara
        page.click_text("[data-bull=hit]", label)
    page.wait("document.querySelector('#dlg-p').textContent.includes('Gleichstand')", "Gleichstand")
    page.click("[data-bull=repeat]")
    page.click_text("[data-bull=hit]", "kein Bull")  # Ben
    page.click_text("[data-bull=hit]", "Outer Bull")  # Clara
    page.wait("document.querySelectorAll('.bull-order li').length === 3", "Ergebnis")
    assert page.js("[...document.querySelectorAll('.bull-order li')].map((l) => l.textContent)") == ["Clara", "Ben", "Anna"]
    page.click("[data-bull=apply]")
    page.wait("!document.querySelector('#dlg').open", "Blatt zu")
    assert page.js("[...document.querySelectorAll('[data-guest]')].map((i) => i.value)") == ["Clara", "Ben", "Anna"]
    assert "Clara → Ben → Anna" in page.js("document.querySelector('#setup-notice').textContent")
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Spiel offen")
    mid = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{mid}/config")["players"] == ["Clara", "Ben", "Anna"]
    no_errors(page)


def test_custom_team_names(page, server):
    open_neu(page, server, "#/setup/x01")
    page.wait("!!document.querySelector('[data-act=teams]')", "Setup")
    page.click("[data-act=teams][data-val='1']")
    for name in ("Anna", "Ben", "Clara", "Dora"):
        page.click("[data-act=add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-guest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    page.wait("document.querySelectorAll('[data-teamname]').length === 2", "Teamnamen-Felder")
    page.js("(() => { const i = document.querySelector('[data-teamname=\"0\"]'); i.value = 'Haie'; i.dispatchEvent(new Event('input', {bubbles: true})); })()")
    page.js("(() => { const i = document.querySelector('[data-teamname=\"1\"]'); i.value = 'haie'; i.dispatchEvent(new Event('input', {bubbles: true})); })()")
    page.wait("document.querySelector('[data-act=start]').disabled && document.querySelector('#setup-problem').textContent.includes('verschieden')", "doppelter Name gesperrt")
    page.js("(() => { const i = document.querySelector('[data-teamname=\"1\"]'); i.value = 'Wölfe'; i.dispatchEvent(new Event('input', {bubbles: true})); })()")
    page.wait("!document.querySelector('[data-act=start]').disabled", "Start frei")
    assert page.js("document.querySelector('select[data-team] option[value=\"0\"]').textContent") == "Haie"
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/') && document.querySelectorAll('#g .player').length === 2", "Teamspiel")
    mid = page.js("location.hash.split('/')[2]")
    assert [t["name"] for t in state(server, mid)["teams"]] == ["Haie", "Wölfe"]
    assert page.js("document.querySelector('#g .player .p-name').textContent").startswith("Haie")
    no_errors(page)


def test_ghost_leg_count_is_sent(page, server):
    ids = profiles(server, "Anna")
    # Anna spielt ein vollständiges Leg (301: T20 T20 T20 | T20 T7 D20) gegen einen Gast.
    mid = call(server, "POST", "/api/matches", {"rules_version": "x01-v1", "start_score": 301,
               "lineup": [{"slot": 1, "profile_id": ids["Anna"]}, {"slot": 2, "guest_name": "Gast"}]})["match_id"]
    st = state(server, mid)
    for i, segs in enumerate([["T20", "T20", "T20"], ["S1", "S1", "S1"], ["T20", "T7", "D20"]]):
        for n, seg in enumerate(segs):
            st = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": f"g{i}{n}",
                      "visit_id": st["current_visit_id"], "segment": seg, "source": "MANUELL"})["state"]
        st = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "manual_next", "command_id": f"gn{i}",
                  "visit_id": st["current_visit_id"]})["state"]
    assert st["status"] == "BEENDET"
    open_neu(page, server, "#/setup/x01")
    page.wait("!!document.querySelector('[data-add=ghost]')", "Ghost wählbar")
    page.js("(() => { const i = document.querySelector('[data-act=add-guest]'); i.click(); })()")
    page.js("(() => { const i = [...document.querySelectorAll('[data-guest]')].pop(); i.value = 'Ben'; i.dispatchEvent(new Event('input', {bubbles: true})); })()")
    page.js(f"(() => {{ const s = document.querySelector('[data-add=ghost]'); s.value = {ids['Anna']!r}; s.dispatchEvent(new Event('change', {{bubbles: true}})); }})()")
    page.wait("!!document.querySelector('[data-ghostlegs]')", "Leg-Auswahl am Ghost")
    page.js("(() => { const s = document.querySelector('[data-ghostlegs]'); s.value = '1'; s.dispatchEvent(new Event('change', {bubbles: true})); })()")
    page.wait("document.querySelector('[data-ghostlegs]').value === '1'", "1 Leg gewählt")
    page.click("[data-act=opt][data-name=start_score][data-val='301']")  # Ghost braucht ein Leg mit gleichem Startwert
    page.click("[data-act=start]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Spiel mit Ghost")
    mid2 = page.js("location.hash.split('/')[2]")
    cfg = call(server, "GET", f"/api/matches/{mid2}/config")
    ghost = next(v for v in cfg["bots"].values() if v.get("profile_id"))
    assert ghost["limit"] == 1, cfg["bots"]
    no_errors(page)


def finish_x01_301(server, mid, prefix):
    """Erster Spieler gewinnt ein 301-Leg (T20 T20 T20 | Gegner S1×3 | T20 T7 D20)."""
    st = state(server, mid)
    for i, segs in enumerate([["T20", "T20", "T20"], ["S1", "S1", "S1"], ["T20", "T7", "D20"]]):
        for n, seg in enumerate(segs):
            st = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": f"{prefix}{i}{n}",
                      "visit_id": st["current_visit_id"], "segment": seg, "source": "MANUELL"})["state"]
        st = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "manual_next", "command_id": f"{prefix}n{i}",
                  "visit_id": st["current_visit_id"]})["state"]
    return st


def test_tournament_create_play_and_abort(page, server):
    open_neu(page, server, "#/start")
    page.wait("!!document.querySelector('a.tile[data-mode=turnier]')", "Turnier-Kachel")
    page.click("a.tile[data-mode=turnier]")
    page.wait("location.hash === '#/turnier' && !!document.querySelector('[data-turnier=liste]')", "Turnierliste")
    page.click("[data-t=new]")
    page.wait("location.hash === '#/turnier/neu' && !!document.querySelector('[data-turnier=neu]')", "Formular")
    assert page.js("document.querySelector('[data-act=t-create]').disabled")
    for name in ("Anna", "Ben", "Clara", "Dora", "Emil"):
        page.click("[data-act=t-add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-tguest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
    page.click("[data-act=t-add-knockout]")
    page.click("[data-act=opt][data-name=start_score][data-val='301']")
    page.wait("!document.querySelector('[data-act=t-create]').disabled", "Anlegen möglich")
    page.click("[data-act=t-create]")
    page.wait("location.hash.startsWith('#/turnier/') && !!document.querySelector('[data-turnier=baum]')", "Turnierbaum")
    tid = page.js("document.querySelector('[data-turnier=baum]').dataset.tid")
    data = call(server, "GET", f"/api/tournaments/{tid}")
    assert [p["name"] for p in data["participants"]] == ["Anna", "Ben", "Clara", "Dora", "Emil"]
    assert data["rules"]["start_score"] == 301
    labels = page.js("[...document.querySelectorAll('.tree-section h4')].map((h) => h.textContent)")
    assert labels == ["Viertelfinale", "Halbfinale", "Finale"], labels
    assert page.js("[...document.querySelectorAll('.pair .side')].some((s) => s.textContent.includes('Freilos'))")
    nxt = page.js("document.querySelector('[data-act=t-next]').textContent")
    assert "Dora gegen Emil" in nxt, nxt
    page.click("[data-act=t-next]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Turnierpartie offen")
    mid = page.js("location.hash.split('/')[2]")
    assert finish_x01_301(server, mid, "t")["status"] == "BEENDET"
    page.wait(f"location.hash === '#/sieg/{mid}' && !!document.querySelector('[data-act-link=turnier]')", "Sieg mit Turnierlink")
    assert page.js("!document.querySelector('[data-act=rematch]')")  # keine Revanche in Turnierpartien
    page.click("[data-act-link=turnier]")
    page.wait(f"location.hash === '#/turnier/{tid}' && !!document.querySelector('.pair .side.won')", "Sieger im Baum")
    won = page.js("[...document.querySelectorAll('.pair[data-status=finished] .side.won')].map((s) => s.textContent.trim())")
    assert won == ["Dora (weiter)"] or won == ["Dora"], won
    assert page.js("!!document.querySelector('.pair[data-status=finished] a[href^=\"#/sieg/\"]')")
    page.click("[data-act=t-abort]")
    page.wait("document.querySelector('#dlg').open", "Abbruch-Dialog")
    page.click("#dlg-ok")
    page.wait("document.querySelector('.tbanner')?.textContent.includes('abgebrochen')", "Turnier abgebrochen")
    assert call(server, "GET", f"/api/tournaments/{tid}")["status"] == "aborted"
    page.click("[data-act=back]")  # HW4-N 1: Zurück = eine Ebene nach oben (Turnierliste), unabhängig vom Verlauf
    page.wait("location.hash === '#/turnier'", "zurück zur Turnierliste")
    page.wait("document.querySelectorAll('.tlist li').length === 1 && document.querySelector('.tlist .tag').textContent === 'Abgebrochen'", "Liste mit Turnier")
    no_errors(page)
