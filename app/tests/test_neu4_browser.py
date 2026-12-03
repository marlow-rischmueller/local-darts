"""U-Neu Teil 4: Lücken der neuen Oberfläche (Edge, CDP, simulierte Daten, keine Kamera/Hardware)."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest

from test_neu3_browser import add_guests, live, start_camera_bull_off, throw  # noqa: F401
from test_neu_browser import no_errors, open_neu, profiles, start_x01
from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser

SHOTS = os.environ.get("LOCALDARTS_SHOT_DIR")


def shot(page, name):
    """Bildschirmfoto nur, wenn LOCALDARTS_SHOT_DIR gesetzt ist (Prüflauf des Managers)."""
    if not SHOTS:
        return
    Path(SHOTS).mkdir(parents=True, exist_ok=True)
    data = page.cdp("Page.captureScreenshot", format="png")["data"]
    (Path(SHOTS) / f"{name}.png").write_bytes(base64.b64decode(data))


def cmd(server, mid, **fields):
    return call(server, "POST", f"/api/matches/{mid}/commands", {"command_id": uuid4().hex, **fields})


def finish_bull_off(page, server, mid, names=("Anna", "Ben")):
    throw(page, server, mid, names[0], "D25", [3, 0])
    throw(page, server, mid, names[1], "S25", [13, 0])
    page.wait("!!document.querySelector('[data-g=bull-apply]')", "Ergebnis steht")


# --- 1. Ausbullen im Spielverlauf und auf der Ergebnisseite -----------------------------------------------------------
def test_bull_off_labelled_in_history_and_ranking_result_page(page, server):
    mid = start_camera_bull_off(page, server)
    finish_bull_off(page, server, mid)
    page.js(f"location.hash = '#/sieg/{mid}'")
    page.wait("!!document.querySelector('.win.bullresult')", "Ausbullen-Ergebnisseite")
    text = page.js("document.querySelector('.win').innerText")
    assert "Gewinner" not in text and "Punkte" not in text and "noch 0" not in text
    assert "rangfolge" in text.lower() and "ausbullen" in text.lower()
    rank = page.js("document.querySelector('#bull-result').innerText")
    assert rank.index("Anna") < rank.index("Ben") and "mm" in rank
    shot(page, "bulloff-ergebnis-1080x1920")
    page.js("location.hash = '#/profile'")
    page.wait("!!document.querySelector('#history')", "Profile")
    page.js("document.querySelector('#history').open = true; document.querySelector('#history').dispatchEvent(new Event('toggle'))")
    page.wait("document.querySelectorAll('#history-list li').length >= 1 && !document.querySelector('#history-list').textContent.includes('Lade')", "Verlauf")
    assert "Ausbullen" in page.js("document.querySelector('#history-list').textContent")
    no_errors(page)


# --- 2. 800x600: Ausbullen-Panel ohne inneres Scrollen ---------------------------------------------------------------
def test_bull_off_panel_fits_800x600(page, server):
    open_neu(page, server, "#/setup/x01", size=(800, 600))
    page.wait("!!document.querySelector('[data-setup=x01]')", "Setup")
    add_guests(page, "Anna", "Ben")
    page.click("[data-act=opt][data-name=start_score][data-val='301']")
    page.wait("!document.querySelector('[data-act=bull]').disabled", "Ausbullen möglich")
    page.click("[data-act=bull]")
    page.wait("document.querySelector('#dlg').open", "Dialog")
    page.click("[data-bull=camera]")
    page.wait("!!document.querySelector('#g-bull .bullpanel')", "Panel")
    mid = page.js("location.hash.split('/')[2]")
    check = """(() => { const s = document.querySelector('.scores'); const h = document.querySelector('.bullpanel .dim').getBoundingClientRect();
      const b = document.querySelector('.bull-acts').getBoundingClientRect();
      return { overflow: s.scrollHeight - s.clientHeight, hintBottom: h.bottom, actsBottom: b.bottom, vh: innerHeight }; })()"""
    m = page.js(check)
    shot(page, "bulloff-800x600-start")
    assert m["overflow"] <= 1, m
    assert m["hintBottom"] <= m["vh"] and m["actsBottom"] <= m["vh"], m
    finish_bull_off(page, server, mid)
    m = page.js(check)
    shot(page, "bulloff-800x600-ende")
    assert m["overflow"] <= 1, m
    assert m["actsBottom"] <= m["vh"], m
    no_errors(page)


# --- 3. Leerbild neu aufnehmen mit Kamerabild-Vorschau ----------------------------------------------------------------
JPEG = ("/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/"
        "wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q==")
REF_STUB = """
window.__posts = [];
const real = window.fetch.bind(window);
window.fetch = async (url, init = {}) => {
  const path = String(url);
  const reply = (code, data) => new Response(JSON.stringify(data), { status: code, headers: { "Content-Type": "application/json" } });
  if (path === "/api/live/snapshot") return reply(200, { available: true, cameras: { S15: { jpeg: %s, at: 1 }, S16: { reason: "Kein aktuelles Bild" } } });
  if (path.endsWith("/reference-recapture")) {
    const body = JSON.parse(init.body); window.__posts.push([path, body]);
    return reply(202, { request_id: body.request_id, state: "checking", message: "Leerbildaufnahme angefordert. Keine Darts werfen." });
  }
  return real(url, init);
};
""" % json.dumps(JPEG)


def test_reference_recapture_with_snapshot_preview(page, server):
    mid = start_x01(page, server)
    page.wait("window.__sockets.some((s) => s.readyState === 1)", "WebSocket offen")
    page.js(REF_STUB)
    if state(server, mid)["mode"] != "AUTOMATIK_FREI":
        cmd(server, mid, type="set_mode", mode="AUTOMATIK_FREI")
    assert page.js("document.querySelector('#g-ref').hidden")  # ohne Bedarf nichts sichtbar
    base = {"enabled": True, "ready": True, "automation": "aktiv", "attached_match": mid, "reference_context_id": "ctx-1"}
    live(page, {"enabled": True, "attached_match": mid})  # ohne Kontext-ID: kein Leerbild-Bereich
    assert page.js("document.querySelector('#g-ref').hidden")
    live(page, {**base, "board_evidence": "leerbild_bestaetigen"})
    page.wait("!document.querySelector('#g-ref').hidden && !document.querySelector('#g-ref-btn').hidden", "Leerbild-Bereich")
    page.wait("!!document.querySelector('#g-ref-snap img[alt=\"Kamerabild S15\"]')", "Kamerabild-Vorschau")
    assert "Kein aktuelles Bild" in page.js("document.querySelector('#g-ref-snap').textContent")
    assert "Leerbild neu aufnehmen" in page.js("document.querySelector('#g-status').textContent")
    shot(page, "leerbild-1080x1920")
    page.click("#g-ref-btn")
    page.wait("document.querySelector('#dlg').open", "Rückfrage")
    page.click("#dlg-ok")
    page.wait("window.__posts.length === 1", "Anfrage gesendet")
    path, body = page.js("window.__posts[0]")
    assert path == f"/api/matches/{mid}/reference-recapture"
    assert body["confirmed"] is True and body["reference_context_id"] == "ctx-1" and len(body["request_id"]) == 32
    assert body["base_revision"] == state(server, mid)["revision"]
    page.wait("document.querySelector('#g-ref-msg').textContent.includes('Keine Darts werfen') && document.querySelector('#g-ref-btn').hidden", "läuft")
    live(page, {**base, "board_evidence": "leerbild_bestaetigen",
                "reference_recapture": {"request_id": body["request_id"], "state": "succeeded", "message": "Leerbild übernommen."}})
    page.wait("document.querySelector('#g-ref-msg').textContent === 'Leerbild übernommen.'", "Ergebnis")
    # Live-Hinweis im Klartext
    live(page, {**base, "reference_hint": "Licht prüfen – Leerbild wird automatisch übernommen."})
    page.wait("document.querySelector('#g-status').textContent.includes('Licht prüfen')", "Hinweis")
    live(page, {"enabled": True})
    page.wait("document.querySelector('#g-ref').hidden", "wieder ausgeblendet")
    no_errors(page)


# --- 4. Testmodus kenntlich -------------------------------------------------------------------------------------------
def test_test_mode_badge_in_game(page, server):
    st = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = st["match_id"]
    open_neu(page, server, f"#/spiel/{mid}")
    page.wait("!!document.querySelector('#g .player')", "Spiel")
    page.wait("document.querySelector('#g-test') !== null", "Abzeichen vorhanden")
    assert page.js("document.querySelector('#g-test').hidden")
    call(server, "POST", f"/api/matches/{mid}/confirmation", {"type": "meta", "annotation_id": uuid4().hex, "confirmation_mode": True})
    page.js(f"location.hash = '#/start'")
    page.wait("!!document.querySelector('[data-category]')", "Start")
    page.js(f"location.hash = '#/spiel/{mid}'")
    page.wait("!!document.querySelector('#g .player')", "Spiel erneut")
    page.wait("!document.querySelector('#g-test').hidden", "Test-Abzeichen sichtbar")
    assert page.js("document.querySelector('#g-test').textContent.trim()") == "Test"
    shot(page, "testmodus-1080x1920")
    no_errors(page)


# --- 5. Anzeigeoptionen -----------------------------------------------------------------------------------------------
def test_display_options_persist(page, server):
    open_neu(page, server, "#/system/service", size=(1920, 1080))
    page.wait("!!document.querySelector('#display-card')", "Anzeige-Karte")
    base_font = page.js("parseFloat(getComputedStyle(document.documentElement).fontSize)")
    page.click("[data-disp=font][data-val='150']")
    page.wait("document.documentElement.classList.contains('fs-150')", "Schrift groß")
    assert page.js("parseFloat(getComputedStyle(document.documentElement).fontSize)") > base_font * 1.4
    page.click("#disp-contrast")
    page.wait("document.documentElement.classList.contains('hc')", "Kontrast")
    assert page.js("getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)"
    page.click("[data-disp=motion][data-val='on']")
    page.wait("document.documentElement.classList.contains('rm')", "Bewegung reduziert")
    stored = json.loads(page.js("localStorage.getItem('localdarts.display.v1')"))
    assert stored == {"fontPercent": 150, "highContrast": True, "reducedMotion": True}
    shot(page, "anzeige-1920x1080")
    page.js("location.reload()")
    page.wait("document.documentElement.classList.contains('fs-150') && document.documentElement.classList.contains('hc')", "nach Neuladen")
    no_errors(page)


# --- 6. Profil: Avatar, Vorlieben, Trainingsziele ---------------------------------------------------------------------
def test_profile_avatar_prefs_and_training_goal(page, server):
    pid = profiles(server, "Anna")["Anna"]
    open_neu(page, server, f"#/profile/{pid}")
    page.wait("!!document.querySelector('#profile-prefs') && !!document.querySelector('#training-goals')", "Profilseite")
    page.js("document.querySelector('.pedit').open = true")
    page.js("(() => { const s = document.querySelector('#pref-avatar'); s.value = 'rocket'; })()")
    page.js("(() => { const s = document.querySelector('#pref-fields [data-pref=start_score]'); if (s) s.value = '301'; })()")
    page.click("#profile-prefs [type=submit]")
    page.wait(f"document.querySelector('.avatar')?.textContent.includes('🚀') ", "Avatar gespeichert")
    row = [p for p in call(server, "GET", "/api/profiles")["profiles"] if p["profile_id"] == pid][0]
    assert row["avatar"] == "rocket"
    assert row["prefs"].get("start_score") == 301
    # Trainingsziel Count-Up
    page.js("document.querySelector('#training-goals').open = true")
    page.js("document.querySelector('[data-goal-mode=\"count-up-v1\"]').open = true")
    page.js("""(() => { const f = document.querySelector('[data-goal-form="count-up-v1"]');
      f.elements.target.value = '60'; })()""")
    shot(page, "profil-ziele-1080x1920")
    page.js("document.querySelector('[data-goal-form=\"count-up-v1\"]').requestSubmit()")
    page.wait("document.querySelector('[data-goal-mode=\"count-up-v1\"] summary').textContent.includes('60')", "Ziel angezeigt")
    goals = [p for p in call(server, "GET", "/api/profiles")["profiles"] if p["profile_id"] == pid][0]["prefs"]["training_goals"]
    assert goals["count-up-v1"] == {"metric": "average", "direction": "gte", "target": 60}
    page.wait("!!document.querySelector('[data-goal-delete=\"count-up-v1\"]')", "Löschen möglich")
    page.click("[data-goal-delete='count-up-v1']")
    page.wait("document.querySelector('[data-goal-mode=\"count-up-v1\"] summary').textContent.includes('Kein Ziel')", "Ziel gelöscht")
    no_errors(page)


# --- 7. Statistikblock am Spielende -----------------------------------------------------------------------------------
def test_end_stats_heatmap_and_times(page, server):
    ids = profiles(server, "Anna", "Ben")
    st = call(server, "POST", "/api/matches", {"rules_version": "x01-v1", "start_score": 301,
              "lineup": [{"slot": 1, "profile_id": ids["Anna"]}, {"slot": 2, "profile_id": ids["Ben"]}]})
    mid = st["match_id"]
    plan = {"Anna": [[("T20", [1, 103]), ("T20", [-3, 104]), ("T20", [4, 101])], [("T20", [0, 105]), ("T7", [-60, -80]), ("D20", [2, 165])]],
            "Ben": [[("S1", [30, 120])] * 3] * 3}
    idx = {"Anna": 0, "Ben": 0}
    while st["status"] == "LAEUFT":
        p = st["current_player"]
        for seg, pos in plan[p][idx[p]]:
            st = cmd(server, mid, type="record_dart", visit_id=st["current_visit_id"], segment=seg, position=pos, source="MANUELL")["state"]
        idx[p] += 1
        st = cmd(server, mid, type="manual_next", visit_id=st["current_visit_id"])["state"]
    open_neu(page, server, f"#/sieg/{mid}")
    page.wait("!!document.querySelector('#endstats')", "Statistikblock")
    assert "Spieldauer" in page.js("document.querySelector('#win-duration').textContent")
    page.js("document.querySelector('#endstats').open = true")
    assert page.js("document.querySelectorAll('.heatmap').length") == 2
    anna = page.js("document.querySelector('[data-heat=Anna] svg').querySelectorAll('.heat-dot').length")
    assert anna == 6
    assert "mm" in page.js("document.querySelector('.heatmap svg').textContent")
    assert "Heatmap" in page.js("document.querySelector('#endstats').innerText")
    assert page.js("document.querySelector('.legtimes') !== null")
    page.js("document.querySelector('#endstats').scrollIntoView()")
    shot(page, "endstats-1080x1920")
    page.cdp("Emulation.setDeviceMetricsOverride", width=1920, height=1080, deviceScaleFactor=1, mobile=False)
    shot(page, "endstats-1920x1080")
    no_errors(page)
