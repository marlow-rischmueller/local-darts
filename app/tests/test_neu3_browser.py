"""U-Neu Teil 3: Kamera-Ausbullen, Bestätigungsmodus und Service in der neuen Oberfläche (Edge, CDP, simulierte Würfe)."""
from __future__ import annotations

import json
from uuid import uuid4

import pytest

from test_neu_browser import board_click, no_errors, open_neu
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser


def add_guests(page, *names):
    for name in names:
        page.click("[data-act=add-guest]")
        page.js(f"(() => {{ const i = [...document.querySelectorAll('[data-guest]')].pop(); i.value = {name!r}; i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")


def start_camera_bull_off(page, server, names=("Anna", "Ben"), teams=False):
    open_neu(page, server, "#/setup/x01")
    page.wait("!!document.querySelector('[data-setup=x01]')", "Setup")
    if teams:
        page.click("[data-act=teams][data-val='1']")
    add_guests(page, *names)
    page.click("[data-act=opt][data-name=start_score][data-val='301']")
    page.wait("!document.querySelector('[data-act=bull]').disabled", "Ausbullen möglich")
    page.click("[data-act=bull]")
    page.wait("document.querySelector('#dlg').open", "Ausbullen offen")
    page.click("[data-bull=camera]")
    page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g-bull .bullpanel')", "Kamera-Ausbullen offen")
    mid = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{mid}/config")["rules_version"] == "bull-off-v1"
    assert "RULE-004" in page.js("document.querySelector('#g-bull').textContent")
    return mid


def throw(page, server, mid, name, segment, position):
    page.wait(f"document.querySelector('#g-bull-turn')?.textContent.includes({(name + ' ist dran')!r})", f"{name} dran")
    path = f"/api/matches/{mid}"
    st = call(server, "GET", path)
    call(server, "POST", f"{path}/commands", {"type": "record_dart", "command_id": uuid4().hex,
                                             "visit_id": st["current_visit_id"], "segment": segment, "position": position})
    page.wait("document.querySelector('#g-bull-dist')?.textContent.includes('mm')", "Abstand sichtbar")
    page.wait("!document.querySelector('#g-visit [data-g=next]').disabled", "Weiter möglich")
    page.click("#g-visit [data-g=next]")
    page.wait(f"!document.querySelector('#g-bull-turn')?.textContent.includes({(name + ' ist dran')!r})", f"{name} fertig")


def live(page, payload):
    page.wait("window.__sockets.some((s) => s.readyState === 1)", "WebSocket offen")
    page.js(f"""(() => {{ const ws = window.__sockets.find((s) => s.readyState === 1);
      ws.dispatchEvent(new MessageEvent('message', {{ data: JSON.stringify({{ type: 'live', live: {json.dumps(payload)} }}) }})); }})()""")


@pytest.mark.parametrize("teams", [False, True])
def test_camera_bull_off_applies_order_and_starts_game(page, server, teams):
    names = ("Anna", "Ben", "Cem", "Dana") if teams else ("Anna", "Ben")
    mid = start_camera_bull_off(page, server, names, teams=teams)
    first, second = ("Team A", "Team B") if teams else ("Anna", "Ben")
    # Live-Hinweis im Klartext, ohne „sicher/unsicher“ (E-135)
    hint = "Board leer? Darts entfernen und Hand weg – Leerbild wird automatisch übernommen."
    if state(server, mid)["mode"] != "AUTOMATIK_FREI":
        call(server, "POST", f"/api/matches/{mid}/commands", {"type": "set_mode", "command_id": uuid4().hex, "mode": "AUTOMATIK_FREI"})
    live(page, {"enabled": True, "reference_hint": hint, "board_evidence": "leerbild_bestaetigen"})
    page.wait(f"document.querySelector('#g-status').textContent.includes({json.dumps(hint)})", "Live-Hinweis")
    live(page, {"enabled": True})
    throw(page, server, mid, first, "D25", [3, 0])
    throw(page, server, mid, second, "D25", [5, 0])
    page.wait("document.querySelector('#g-bull-turn').textContent.includes('Nachwurf')", "Nachwurf")
    throw(page, server, mid, first, "S25", [13, 0])
    throw(page, server, mid, second, "D25", [1, 0])
    page.wait("!!document.querySelector('[data-g=bull-apply]')", "Übernehmen möglich")
    rank = page.js("document.querySelector('#g-bull-rank').innerText")
    assert rank.index(second) < rank.index(first)
    assert location_is(page, f"#/spiel/{mid}")  # kein Sprung zur Siegseite
    text = page.js("document.querySelector('#g').innerText").upper().replace("SICHERUNG", "")
    assert "SICHER" not in text
    page.click("[data-g=bull-apply]")
    page.wait(f"location.hash.startsWith('#/spiel/') && location.hash !== '#/spiel/{mid}' && !!document.querySelector('#g .player')", "Spiel gestartet")
    new = page.js("location.hash.split('/')[2]")
    config = call(server, "GET", f"/api/matches/{new}/config")
    assert config["rules_version"] == "x01-v1" and config["start_score"] == 301
    if teams:
        assert config["teams"] == [{"name": "Team B", "players": ["Ben", "Dana"]}, {"name": "Team A", "players": ["Anna", "Cem"]}]
    else:
        assert config["players"] == ["Ben", "Anna"]
    assert state(server, new)["current_player"] == "Ben"
    assert state(server, mid)["status"] == "BEENDET"
    assert page.js("localStorage.getItem('localdarts.neu.bullOffSetup.v1')") == "null"
    no_errors(page)


def location_is(page, hash_):
    return page.js("location.hash") == hash_


def test_camera_bull_off_cancel_returns_to_setup(page, server):
    mid = start_camera_bull_off(page, server)
    page.click("#g-menu")
    page.click("[data-g=rules]")
    page.wait("document.querySelector('#dlg').open", "Regeln")
    assert page.js("document.querySelector('#dlg-t').textContent") == "Ausbullen mit Kamera"
    page.click("#dlg-no")
    page.click("[data-g=bull-cancel]")
    page.wait("location.hash === '#/setup/x01' && !!document.querySelector('[data-guest]')", "zurück im Setup")
    assert page.js("[...document.querySelectorAll('[data-guest]')].map((i) => i.value)") == ["Anna", "Ben"]
    assert state(server, mid)["status"] == "ABGEBROCHEN"
    no_errors(page)


def test_camera_bull_off_missing_position_repaired_by_board_click_and_after_reload(page, server):
    mid = start_camera_bull_off(page, server)
    st = state(server, mid)
    call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": uuid4().hex,
                                                           "visit_id": st["current_visit_id"], "segment": "S20", "source": "MANUELL"})
    page.wait("document.querySelector('#g-status').textContent.includes('Position fehlt')", "Position fehlt")
    assert page.js("document.querySelector('#g-status').classList.contains('warn')")
    page.click("#g-visit [data-g=chip][data-i='0']")
    board_click(page, 0, 30)
    page.wait("!document.querySelector('#g-status').textContent.includes('Position fehlt')", "Position nachgetragen")
    page.click("#g-visit [data-g=next]")
    throw(page, server, mid, "Ben", "S20", [40, 0])
    page.wait("!!document.querySelector('[data-g=bull-apply]')", "Ergebnis")
    # Neu laden: Ergebnis bleibt, Position nach Ende korrigierbar, Übernahme möglich
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("!!document.querySelector('[data-g=bull-apply]') && !!document.querySelector('#g-visit [data-g=chip]')", "nach Neuladen")
    page.click("#g-visit [data-g=chip][data-i='0']")
    board_click(page, 0, 0)
    page.wait("document.querySelector('#g-bull-rank li')?.innerText.startsWith('Ben · Bull')", "korrigiert")
    page.click("[data-g=bull-apply]")
    page.wait(f"location.hash.startsWith('#/spiel/') && location.hash !== '#/spiel/{mid}'", "Spiel gestartet")
    new = page.js("location.hash.split('/')[2]")
    assert call(server, "GET", f"/api/matches/{new}/config")["players"] == ["Ben", "Anna"]
    no_errors(page)


# --- Bestätigungsmodus (Testmodus) unter System › Service ----------------------------------------------------------

TIP = [0.0, 103.0]  # Mitte des Triple-Rings der 20


def start_test_match(server):
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    r = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": uuid4().hex,
                                                              "visit_id": st["current_visit_id"], "segment": "T20", "position": TIP, "source": "MANUELL"})
    assert r["status"] == "ACCEPTED"
    return mid


def confirmation(server, mid):
    return call(server, "GET", f"/api/matches/{mid}/confirmation")


def svg_click(page, selector, x_mm, y_mm):
    x, y = page.js(f"""(() => {{ const r = document.querySelector({selector!r}).getBoundingClientRect();
      const s = Math.min(r.width, r.height) / 480;
      return [r.left + r.width / 2 + {x_mm} * s, r.top + r.height / 2 - {y_mm} * s]; }})()""")
    for t in ("mousePressed", "mouseReleased"):
        page.cdp("Input.dispatchMouseEvent", type=t, x=x, y=y, button="left", clickCount=1)


def test_confirmation_mode_from_game_menu(page, server):
    mid = start_test_match(server)
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("!!document.querySelector('#g .player')", "Spiel offen")
    page.click("#g-menu")
    page.click("#g-menu-box [data-g=service]")
    page.wait(f"location.hash === '#/system/service/{mid}' && document.querySelector('#cf-mode')?.disabled === false", "Service mit Spiel")
    assert page.js("document.querySelector('#cf-mode').checked") is False
    assert page.js("document.querySelector('#cf-body').hidden") is True
    assert confirmation(server, mid)["meta"]["confirmation_mode"] is False
    page.click("#cf-mode")
    page.wait("!document.querySelector('#cf-body').hidden && !!document.querySelector('.cf-dart')", "Liste sichtbar")
    assert confirmation(server, mid)["meta"]["confirmation_mode"] is True
    # Wurfart und Dartmodell
    page.js("(() => { const s = document.querySelector('#cf-throw'); s.value = 'wurf'; s.dispatchEvent(new Event('change', {bubbles: true})); })()")
    page.js("(() => { const i = document.querySelector('#cf-model'); i.value = 'schwarz'; i.dispatchEvent(new Event('change', {bubbles: true})); })()")
    page.wait("document.querySelector('#cf-summary').textContent.includes('offen')", "Zusammenfassung")
    # Richtig
    page.click(".cf-dart [data-act=cf-richtig]")
    page.wait("!!document.querySelector('.cf-dart.verdict-richtig')", "richtig")
    doc = confirmation(server, mid)
    assert doc["meta"]["throw_mode"] == "wurf" and doc["meta"]["dart_model"] == "schwarz"
    assert doc["darts"][0]["verdict"] == "richtig" and doc["darts"][0]["confirmed_field"] == "T20"
    # Spitze setzen per Boardklick, dann löschen
    page.click(".cf-dart [data-act=cf-tip]")
    page.wait("!document.querySelector('#cf-tip-hint').hidden", "Spitzenmodus")
    page.js("document.querySelector('#cf-board').scrollIntoView({block: 'center'})")
    svg_click(page, "#cf-board", 0, 103)
    page.wait("!!document.querySelector('#cf-board .tip-mark')", "Spitze markiert")
    tip = confirmation(server, mid)["darts"][0]["tip_position_mm"]
    assert abs(tip[0]) < 2 and abs(tip[1] - 103) < 2
    page.click(".cf-dart [data-act=cf-cleartip]")
    page.wait("!document.querySelector('#cf-board .tip-mark')", "Spitze gelöscht")
    assert confirmation(server, mid)["darts"][0].get("tip_position_mm") is None
    # Unklaren Fall melden
    page.js("document.querySelector('#cf-note').value = 'zwei Darts im Bild'")
    page.click("[data-act=cf-report]")
    page.wait("document.querySelectorAll('#cf-amb li').length === 1", "Mehrdeutigkeit gelistet")
    page.click("#cf-amb [data-act=cf-answer][data-val=nein]")
    page.wait("document.querySelector('#cf-amb [data-val=nein]').getAttribute('aria-pressed') === 'true'", "Antwort")
    assert confirmation(server, mid)["ambiguities"][0]["further_dart"] == "nein"
    assert not page.js("document.querySelector('#cf-download').hidden")
    # Spielstand unverändert: die Bestätigung sendet kein Spielkommando
    assert state(server, mid)["scores"]["Anna"] == 441
    # Änderung von außen (anderes Gerät) erscheint per Abgleich
    call(server, "POST", f"/api/matches/{mid}/confirmation", {"type": "meta", "annotation_id": uuid4().hex, "dart_model": "silber"})
    page.wait("document.querySelector('#cf-model').value === 'silber'", "fremde Änderung sichtbar", timeout=10)
    # Ausschalten
    page.click("#cf-mode")
    page.wait("document.querySelector('#cf-body').hidden", "Liste aus")
    assert confirmation(server, mid)["meta"]["confirmation_mode"] is False
    no_errors(page)


def test_service_picks_single_running_match_and_ends_test(page, server):
    mid = start_test_match(server)
    open_neu(page, server, "#/system/service")
    page.wait(f"document.querySelector('#cf')?.dataset.match === {mid!r} && document.querySelector('#cf-mode')?.disabled === false", "Spiel gewählt")
    assert page.js("!!document.querySelector('.fallback a[href=\"/\"]')")  # Rückfall unauffällig vorhanden
    page.click("#cf-diag > summary")
    page.wait("document.querySelector('#cf-json').textContent.includes('\"match\"') && document.querySelector('#cf-json').textContent.includes(" + json.dumps(mid) + ")", "Diagnose-JSON")
    page.click("[data-act=cf-end]")
    page.wait("document.querySelector('#dlg').open", "Rückfrage")
    page.click("#dlg-ok")
    page.wait("document.querySelector('#cf-end-msg').textContent !== ''", "Testende gemeldet")
    text = page.js("document.querySelector('#cf-end-msg').textContent")
    assert state(server, mid)["status"] == "ABGEBROCHEN"
    assert text.startswith("Test beendet") or text == "Testende konnte nicht bestätigt werden."
    no_errors(page)


def test_service_without_running_match_explains(page, server):
    open_neu(page, server, "#/system/service")
    page.wait("document.querySelector('#cf')?.textContent.includes('Kein laufendes Spiel')", "Hinweis")
    no_errors(page)


DIAG_STUB = """
window.__diag = { available: true, enabled: false };
const realFetch = window.fetch.bind(window);
window.fetch = async (url, init = {}) => {
  if (String(url) === '/api/settings/diagnostic-captures') {
    if (init.method === 'PUT') window.__diag = { ...window.__diag, enabled: JSON.parse(init.body).diagnostic_captures };
    return new Response(JSON.stringify({ available: window.__diag.available, diagnostic_captures: window.__diag.enabled }),
      { status: 200, headers: { 'Content-Type': 'application/json' } });
  }
  return realFetch(url, init);
};
"""


def test_diagnostic_captures_switch(page, server):
    open_neu(page, server, "#/start")
    page.wait("!!document.querySelector('[data-category]')", "Start")
    page.js(DIAG_STUB)
    page.js("location.hash = '#/system/service'")
    page.wait("!document.querySelector('#diag').disabled", "Schalter bereit")
    assert page.js("document.querySelector('#diag').checked") is False
    page.click("#diag")
    page.wait("window.__diag.enabled === true && document.querySelector('#diag').checked && !document.querySelector('#diag').disabled", "eingeschaltet")
    page.click("#diag")
    page.wait("window.__diag.enabled === false && !document.querySelector('#diag').checked", "ausgeschaltet")
    no_errors(page)

# --- Lückenschluss (Funktionsabgleich alt/neu) --------------------------------------------------------------------

def test_profile_create_rename_archive_restore(page, server):
    open_neu(page, server, "#/profile")
    page.wait("!!document.querySelector('#profile-new')", "Profilseite")
    page.js("document.querySelector('#profile-new input').value = 'Anna'")
    page.click("#profile-new button[type=submit]")
    page.wait("location.hash.startsWith('#/profile/') && !!document.querySelector('[data-profile]')", "Profil angelegt")
    pid = page.js("location.hash.split('/')[2]")
    page.js("document.querySelector('.pedit').open = true; document.querySelector('#profile-rename input').value = 'Anna B.'")
    page.click("#profile-rename button[type=submit]")
    page.wait("document.querySelector('#pn')?.textContent === 'Anna B.'", "umbenannt")
    # gleicher Name wie ein anderes Profil: Klartext
    call(server, "POST", "/api/profiles", {"name": "Ben"})
    page.js("document.querySelector('.pedit').open = true; document.querySelector('#profile-rename input').value = 'Ben'")
    page.click("#profile-rename button[type=submit]")
    page.wait("document.querySelector('#profile-msg').textContent.includes('bereits vergeben')", "Name vergeben")
    page.click(f"[data-archive='{pid}']")
    page.wait("document.querySelector('#dlg').open", "Rückfrage")
    page.click("#dlg-ok")
    page.wait("location.hash === '#/profile' && !!document.querySelector('#profile-archived')", "archiviert")
    assert next(p for p in call(server, "GET", "/api/profiles?include_archived=true")["profiles"] if p["profile_id"] == pid)["archived"] is True
    page.js("document.querySelector('#profile-archived').open = true")
    page.click(f"[data-unarchive='{pid}']")
    page.wait(f"location.hash === '#/profile/{pid}'", "wiederhergestellt")
    assert not next(p for p in call(server, "GET", "/api/profiles")["profiles"] if p["profile_id"] == pid).get("archived")
    no_errors(page)


def test_start_lists_every_running_match_and_history(page, server):
    a = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})["match_id"]
    call(server, "POST", f"/api/matches/{a}/commands", {"type": "abort", "command_id": uuid4().hex})
    b = call(server, "POST", "/api/matches", {"players": ["Cem", "Dana"]})["match_id"]
    open_neu(page, server, "#/start")
    page.wait("document.querySelectorAll('[data-act=resume]').length >= 1", "Fortsetzen")
    ids = page.js("[...document.querySelectorAll('[data-act=resume]')].map((b) => b.dataset.id)")
    assert b in ids and a not in ids
    page.js("location.hash = '#/profile'")
    page.wait("!!document.querySelector('#history')", "Verlauf")
    page.click("#history > summary")
    page.wait(f"!!document.querySelector('#history-list a[href=\"#/sieg/{a}\"]')", "abgebrochenes Spiel im Verlauf")
    page.click(f"#history-list a[href='#/sieg/{a}']")
    page.wait("document.querySelector('.win h1')?.textContent === 'Spiel abgebrochen'", "Ergebnisseite")
    assert page.js(f"!!document.querySelector('.downloads a[href=\"/api/matches/{a}/report\"]')")
    no_errors(page)


def test_restore_removed_dart_and_reset_correction(page, server):
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    for seg in ("T20", "S5"):
        st = call(server, "POST", f"/api/matches/{mid}/commands", {"type": "record_dart", "command_id": uuid4().hex,
                  "visit_id": st["current_visit_id"], "segment": seg, "source": "MANUELL"})["state"]
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("document.querySelectorAll('#g-visit .dchip:not(.empty)').length === 2", "zwei Darts")
    page.click("#g-visit [data-g=undo]")
    page.wait("!!document.querySelector('#g-visit [data-g=restore]')", "Wiederherstellen angeboten")
    page.click("#g-visit [data-g=restore]")
    page.wait("document.querySelectorAll('#g-visit .dchip:not(.empty)').length === 2 && !document.querySelector('[data-g=restore]')", "wiederhergestellt")
    # Dart 1 korrigieren, dann Korrektur zurücksetzen
    page.click("#g-visit [data-g=chip][data-i='0']")
    board_click(page, 0, 166)  # Double 20
    page.wait("document.querySelector('#g-visit [data-g=chip][data-i=\"0\"]').textContent.trim() === 'D20'", "korrigiert")
    page.click("#g-visit [data-g=chip][data-i='0']")
    page.wait("!!document.querySelector('#g-visit [data-g=reset]')", "Zurücksetzen angeboten")
    page.click("#g-visit [data-g=reset]")
    page.wait("document.querySelector('#g-visit [data-g=chip][data-i=\"0\"]').textContent.trim() === 'T20'", "zurückgesetzt")
    no_errors(page)


def test_connection_loss_is_shown_in_plain_text(page, server):
    mid = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})["match_id"]
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("window.__sockets.some((s) => s.readyState === 1)", "WebSocket offen")
    page.js("window.__sockets.forEach((s) => s.close())")
    page.wait("document.querySelector('#g-status').textContent.includes('Verbindung zum Server unterbrochen')", "Hinweis")
    page.wait("!document.querySelector('#g-status').textContent.includes('Verbindung zum Server unterbrochen')", "neu verbunden", timeout=15)
    no_errors(page)