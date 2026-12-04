"""F3.5a: Kamerastatus in der Diagnose, Werte aus simulierten live-Meldungen (kein Worker, keine Kamera)."""
import json

import pytest

from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


def _deliver(page, message):
    page.js(f"window.testSocket.dispatchEvent(new MessageEvent('message', {{data: {json.dumps(json.dumps(message))}}}))")


def _open(page, server, players=2):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      const NativeSocket = WebSocket;
      window.WebSocket = class extends NativeSocket {
        constructor(...args) {
          super(...args);
          window.testSocket = this;
          // Der Server sendet beim Verbinden einen eigenen live-Frame (enabled:false). Kommt er nach einer
          // simulierten Meldung an, überschreibt er sie (Race); daher vor dem Einspielen abwarten.
          this.addEventListener('message', (ev) => {
            try { if (JSON.parse(ev.data).type === 'live' && !window.serverLiveSeen) window.serverLiveSeen = true; } catch {}
          });
        }
      };
    """)
    st = call(server, "POST", "/api/matches", {"players": [f"Spieler {i}" for i in range(1, players + 1)]})
    page.goto(f"{server}/alt?match={st['match_id']}")
    page.wait("window.testSocket?.readyState === 1 && window.serverLiveSeen === true && document.querySelectorAll('.card').length === %d" % players)
    return st


def test_camera_panel_collapsed_by_default_and_shows_simulated_live(page, server):
    _open(page, server)
    assert page.js("document.getElementById('diagnostics').open") is False
    live = {"enabled": True, "ready": False, "automation": "gestoppt", "reason": "Kamera cam2 liefert kein Bild",
            "calibration": "kal-1",
            "metrics": {"cpu_percent": 25.5, "rss_mb": None,
                        "cameras": {"cam1": {"dropouts": 0}, "cam2": {"dropouts": 2}}},
            "server_metrics": {"cpu_percent": 0, "rss_mb": 48.5},
            "cameras": {"cam1": {"status": "FRISCH", "fps": 29.9}, "cam2": {"status": "SCHWARZ", "fps": 0},
                        "cam3": {"status": "Wunder", "fps": 12}}}
    _deliver(page, {"type": "live", "live": live})
    page.wait("document.querySelectorAll('#camera-list li').length === 3")
    page.open_game_menu("#service-open")
    page.js("document.getElementById('camera-status').open = true")
    texts = page.js("[...document.querySelectorAll('#camera-list li')].map(n => n.textContent)")
    assert texts[0].startswith("cam1: OK (frisches Bild) · 29.9 FPS")
    assert texts[1].startswith("cam2: Schwarzes Bild · 0.0 FPS")
    assert texts[2].startswith("cam3: Unbekannt: Wunder")
    assert [row.rsplit(" · ", 1)[1] for row in texts] == ["Aussetzer 0", "Aussetzer 2", "Aussetzer –"]
    diagnostic = page.js("document.getElementById('camera-status').innerText")
    assert "Worker · CPU 25,5 % des Systems · RAM –" in diagnostic
    assert "Server · CPU 0 % des Systems · RAM 48,5 MB" in diagnostic
    overall = page.js("document.getElementById('camera-overall').textContent")
    assert overall == "Erkennung gesperrt: Kamera cam2 liefert kein Bild · Kalibrierung: kal-1"
    assert page.js("document.getElementById('camera-overall').getClientRects().length > 0")
    _deliver(page, {"type": "live", "live": {**live, "ready": True, "reason": "",
                                               "cameras": {"cam1": {"status": "FRISCH", "fps": 30}}}})
    page.wait("document.getElementById('camera-overall').textContent.startsWith('Erkennung bereit')")
    assert page.js("document.querySelectorAll('#camera-list li').length") == 1


def test_collapsed_camera_panel_does_not_shift_layout_when_cameras_change(page, server):
    # Eingeklappt (Standard) darf der Kamerastatus nichts verschieben; Aufklappen verhält sich wie
    # bei der bestehenden Diagnose (Inhalt unten wächst) und ist hier nicht Gegenstand.
    _open(page, server, players=4)
    base = {"enabled": True, "ready": True, "automation": "aktiv", "reason": ""}
    _deliver(page, {"type": "live", "live": {**base, "cameras": {}}})
    page.cdp("Emulation.setDeviceMetricsOverride", width=1280, height=720, deviceScaleFactor=1, mobile=False)
    probe = "[...document.querySelectorAll('.card, .dartboard, #turn-status, #camera-status')].map(n => { const r = n.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height)]; })"
    before = page.js(probe)
    _deliver(page, {"type": "live", "live": {**base, "metrics": {"cpu_percent": 100, "rss_mb": 128}, "cameras": {
        "cam1": {"status": "FRISCH", "fps": 30}, "cam2": {"status": "SCHWARZ", "fps": 0},
        "cam3": {"status": "AUSGEFALLEN", "fps": 0}}}})
    page.wait("document.querySelectorAll('#camera-list li').length === 3")
    assert page.js("document.getElementById('camera-status').open") is False
    assert page.js(probe) == before


def test_calibration_panel_shows_quality_and_then_a_block(page, server):
    _open(page, server)
    assert page.js("document.getElementById('calibration-status')?.open") is False
    live = {"enabled": True, "ready": True, "automation": "aktiv", "cameras": {}}
    calibration = {"dir": "2026-11-06_abend", "created_at": "2026-11-06T17:49:33Z",
                   "cameras": {"S15": {"cv_rms_mm": 0.72}, "S16": {"rms_px": 0.5}, "S20": {}}}
    _deliver(page, {"type": "live", "live": {**live, "calibration": calibration}})
    page.wait("document.querySelectorAll('#calibration-list li').length === 3")
    page.open_game_menu("#service-open")
    page.js("document.getElementById('calibration-status').open = true")
    page.click("#calibration-explanation > summary")
    assert "2026-11-06_abend" in page.js("document.querySelector('#calibration-overall').textContent")
    assert "2026-11-06" in page.js("document.querySelector('#calibration-overall').textContent")
    rows = page.js("[...document.querySelectorAll('#calibration-list li')].map(el => el.textContent)")
    assert "S15" in rows[0] and "0,72 mm" in rows[0]
    assert "S16" in rows[1] and "0,5 px" in rows[1]
    assert "S20" in rows[2] and "nicht verfügbar" in rows[2]
    reason = "Kalibrierung nicht verwendbar: SHA256 stimmt nicht"
    _deliver(page, {"type": "live", "live": {**live, "ready": False, "reason": reason,
                                             "calibration": {"error": reason}}})
    page.wait("document.querySelector('#calibration-overall').textContent.includes('SHA256')")
    assert page.js("document.querySelectorAll('#calibration-list li').length") == 0
    page.click("#turn-details-toggle")
    assert "Manuell weiterspielen" in page.js("document.querySelector('#live-status').textContent")
