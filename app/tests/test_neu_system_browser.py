"""U-Neu Teil 2: Systembereich in der neuen Oberfläche (Firefox, BiDi): Sicherung jetzt anlegen, Kameras, Kalibrierung,
Service. Kameradaten kommen aus einem Fetch-Stub (keine Hardware); Sicherungen laufen gegen den echten Testserver."""
from __future__ import annotations

import json

import pytest

from test_neu_browser import no_errors, open_neu
from test_ui_flows import call, server, start_server, stop  # noqa: F401

pytestmark = pytest.mark.browser

LIVE = {
    "enabled": True, "running": True, "standby": True, "ready": False, "reason": "kein Spiel", "attached_match": None,
    "cameras": {"S15": {"status": "FRISCH", "fps": 14.8}, "S16": {"status": "AUSGEFALLEN", "fps": 0}},
    "metrics": {"cpu_percent": 21.5, "rss_mb": 310, "cameras": {"S15": {"dropouts": 0}, "S16": {"dropouts": 3}}},
    "server_metrics": {"cpu_percent": 2, "rss_mb": 80.5},
    "calibration": {"dir": "2026-11-06_abend", "created_at": "2026-11-06T20:00:00",
                    "cameras": {"S15": {"fit_rms_mm": 0.6, "cv_rms_mm": 0.7, "image_rms_mm": 1.0, "rms_px": 0.4}}},
    "calibration_job": None, "previous_calibration_dir": None,
}

STUB = """
window.__posts = [];
const real = window.fetch.bind(window);
window.fetch = async (url, init = {}) => {
  const path = String(url);
  const reply = (code, data) => new Response(JSON.stringify(data), { status: code, headers: { "Content-Type": "application/json" } });
  if (path === "/api/live") return reply(200, window.__live);
  if (path === "/api/live/snapshot") return reply(200, { available: true, cameras: {
    S15: { jpeg: "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q==", at: 1 },
    S16: { reason: "Kein aktuelles Bild" } } });
  if (path.startsWith("/api/calibration/")) {
    window.__posts.push([path, JSON.parse(init.body)]);
    window.__live = { ...window.__live, calibration_job: { state: "running" } };
    return reply(202, { state: "running" });
  }
  return real(url, init);
};
"""


def stubbed(page, server, hash_, size=(1920, 1080)):
    open_neu(page, server, "#/start", size=size)
    page.wait("!!document.querySelector('[data-category]')", "Start")
    page.js(f"window.__live = {json.dumps(LIVE)};" + STUB)
    page.js(f"location.hash = {hash_!r}")


def test_backup_now_creates_listed_generation(page, server):
    open_neu(page, server, "#/system/sicherungen", size=(1920, 1080))
    page.wait("document.querySelectorAll('#backups li[data-backup]').length >= 1", "Liste geladen", timeout=20)
    assert page.js("document.querySelector('.tabs a[aria-current]').textContent") == "Sicherungen"
    page.click("[data-act=backup-now]")
    page.wait("document.querySelector('#backup-msg').dataset.tone === 'ok'", "Sicherung angelegt", timeout=60)
    assert page.js("document.querySelector('#backup-msg').textContent") == "Sicherung angelegt und geprüft."
    page.wait("document.querySelector('#backups li[data-backup]').textContent.includes('Von Hand')", "neue Zeile oben")
    assert "Geprüft" in page.js("document.querySelector('#backups li').textContent")
    after = call(server, "GET", "/api/backups")["generations"]
    assert [g["reason"] for g in after].count("manual") == 1
    # Rotation 7/4/3 behält je Tag die neueste Generation; Liste der Seite = Liste des Servers.
    assert page.js("[...document.querySelectorAll('#backups li[data-backup]')].map((l) => l.dataset.backup)") ==         sorted((g["name"] for g in after), reverse=True)
    assert page.js("document.querySelector('#restore-cmd').textContent").strip()
    no_errors(page)


def test_network_backup_on_click_and_status_after_reload(page, tmp_path, monkeypatch):
    target = tmp_path / "fehlendes-laufwerk" / "netz-ziel"
    monkeypatch.setenv("LOCALDARTS_NETWORK_BACKUP_DIR", str(target))
    proc, base = start_server(tmp_path / "data")
    try:
        open_neu(page, base, "#/system/sicherungen", size=(390, 844), path="/")
        page.wait("document.querySelectorAll('#backups li[data-backup]').length >= 1", "Liste geladen", timeout=20)
        button = "[data-act=backup-network]"
        assert page.js(f"document.querySelector('{button}')?.textContent.trim()") == "Auf Netzlaufwerk sichern"
        assert not target.exists()
        page.click(button)
        page.wait("document.querySelector('#network-backup-msg').dataset.tone === 'bad'", "Fehlendes Ziel")
        assert page.js("document.querySelector('#network-backup-msg').textContent") == "Netzlaufwerk nicht erreichbar"
        assert page.js("document.querySelector('#backup-msg').textContent") == ""
        target.parent.mkdir()
        page.click(button)
        page.wait("document.querySelector('#network-backup-msg').dataset.tone === 'ok'", "Netzsicherung geprüft")
        assert len(list(target.glob("*/FERTIG.sha256"))) == 1
        page.cdp("Page.reload")
        page.wait("document.querySelector('#network-backup-status')?.textContent.includes('Byte')", "Letzte Netzsicherung")
        assert "Letzte Netzsicherung" in page.js("document.querySelector('#network-backup-status').textContent")
        no_errors(page)
    finally:
        stop(proc)


def test_network_backup_polls_running_status_after_navigation(page, server):
    open_neu(page, server, "#/start", path="/")
    page.js("""
      window.__networkPolls = 0;
      const realFetch = window.fetch.bind(window);
      window.fetch = async (url, init = {}) => {
        if (String(url) !== "/api/backups/network") return realFetch(url, init);
        window.__networkPolls += 1;
        const running = window.__networkPolls < 3;
        return new Response(JSON.stringify({
          status: running ? "running" : "ok",
          message: running ? "Netzsicherung läuft …" : "Netzsicherung angelegt und geprüft.",
          last_network_backup: running ? null : { created_at: "2026-12-04T12:00:00", size_bytes: 12345 }
        }), { status: 200, headers: { "Content-Type": "application/json" } });
      };
      location.hash = "#/system/sicherungen";
    """)
    page.wait("document.querySelector('[data-act=backup-network]')?.disabled", "Laufende Kopie")
    page.wait("document.querySelector('#network-backup-msg')?.dataset.tone === 'ok'", "Status abgefragt")
    assert page.js("window.__networkPolls") == 3
    assert not page.js("document.querySelector('[data-act=backup-network]').disabled")
    assert "12.345 Byte" in page.js("document.querySelector('#network-backup-status').textContent")
    assert "VOLLSTÄNDIG" in page.js("document.querySelector('#network-backup-help').textContent")
    no_errors(page)


def test_cameras_read_only_with_system_cpu(page, server):
    stubbed(page, server, "#/system/kameras")
    page.wait("document.querySelectorAll('#cam-rows tr[data-camera]').length === 2", "Kamerazeilen")
    rows = page.js("[...document.querySelectorAll('#cam-rows tr')].map((r) => [...r.cells].map((c) => c.textContent.trim()))")
    assert rows[0][:4] == ["S15", "OK (frisches Bild)", "14.8", "0"]
    assert rows[1][:4] == ["S16", "Kamera ausgefallen", "0.0", "3"]
    assert page.js("document.querySelector('#cam-rows tr[data-camera=S16] .pill').classList.contains('bad')")
    procs = page.js("[...document.querySelectorAll('#proc-rows li')].map((l) => l.textContent)")
    assert procs == ["Worker · CPU 21,5 % des Systems · RAM 310 MB", "Server · CPU 2 % des Systems · RAM 80,5 MB"]
    assert page.js("document.querySelector('#cam-overall').textContent").startswith("Kameras im Standby")
    assert page.js("[...document.querySelectorAll('.sys button[data-act]')].map((button) => button.dataset.act)") == ["back"]
    no_errors(page)


def test_calibration_quality_snapshot_and_capture(page, server):
    stubbed(page, server, "#/system/kalibrierung")
    page.wait("document.querySelector('#cal-quality').dataset.tone === 'ok'", "Qualität")
    assert "0,6 mm" in page.js("document.querySelector('#cal-quality').textContent")
    assert "2026-11-06_abend" in page.js("document.querySelector('#cal-overall').textContent")
    page.click("[data-act=snapshot]")
    page.wait("document.querySelectorAll('#snapshots figure').length === 2", "Kamerabilder")
    assert page.js("!!document.querySelector('#snapshots img[alt=\"Kamerabild S15\"]')")
    assert "Kein aktuelles Bild" in page.js("document.querySelectorAll('#snapshots figure')[1].textContent")
    page.wait("!document.querySelector('[data-act=cal-capture]').disabled", "Kalibrieren möglich")
    page.click("[data-act=cal-capture]")
    page.wait("document.querySelector('#dlg').open", "Rückfrage")
    assert page.js("document.querySelector('#dlg-p').textContent") == "Board leer, Lichtring an?"
    page.click("#dlg-ok")
    page.wait("window.__posts.length === 1", "Auftrag gesendet")
    assert page.js("window.__posts") == [["/api/calibration/capture", {"confirm_board_empty": True}]]
    page.wait("document.querySelector('#cal-job').textContent.includes('läuft')", "Auftrag läuft")
    assert page.js("document.querySelector('[data-act=cal-capture]').disabled")
    no_errors(page)


def test_calibration_blocked_without_worker(page, server):
    open_neu(page, server, "#/system/kalibrierung", size=(800, 600))
    page.wait("document.querySelector('#cal-blocked').textContent !== ''", "Sperrgrund")
    assert page.js("document.querySelector('[data-act=cal-capture]').disabled")
    assert page.js("document.querySelector('#cal-blocked').textContent") == "Keine Live-Erkennung aktiv."
    no_errors(page)


def test_calibration_review_on_portrait_tv(page, server):
    stubbed(page, server, "#/system/kalibrierung", size=(1080, 1920))
    page.wait("document.querySelector('#cal-quality').dataset.tone === 'ok'", "Aktive Kalibrierung")
    page.js("""window.__live.calibration_job = { state: "running",
      progress: { phase: "fit", cameras: ["S15"] } };""")
    page.wait("document.querySelector('#cal-job').textContent.includes('Fit berechnen · S15')", "Fit-Fortschritt")
    assert page.js("document.querySelector('#cal-steps [aria-current=step]').textContent") == "Fit berechnen"
    page.js("""window.__live.calibration.drift_reason = 'S15 · Drift 15.0 px überschreitet Grenze 12.0 px';
      window.__live.calibration.cameras.S15.overlay_dir = 'S15';
      window.__live.calibration_job = { state: 'done', ok: true, dir: 'neuer-fit', cameras: {
        S15: { ok: true, normal_rms_mm: 0.62, cv_rms_mm: 0.55, overlay_dir: 'S15' } } };""")
    page.wait("!document.querySelector('[data-act=cal-activate]').hidden", "Aktivierung möglich")
    assert page.js("[...document.querySelectorAll('#cal-comparison tbody tr')].map(r => r.cells[3].textContent)") == [
        "+0,02schlechter", "-0,15besser",
    ]
    assert "Kalibrierung prüfen empfohlen · S15" in page.js("document.querySelector('#cal-drift').textContent")
    assert page.js("[...document.querySelectorAll('details .snapshots img')].map(img => img.getAttribute('src'))") == [
        "/api/calibration/overlay?directory=2026-11-06_abend&camera=S15",
        "/api/calibration/overlay?directory=neuer-fit&camera=S15",
    ]
    assert page.js("window.__posts") == []
    no_errors(page)


def test_service_diagnostic_toggle_and_quit_dialog(page, server):
    open_neu(page, server, "#/system/service", size=(1080, 1920))
    page.wait("document.querySelector('#diag-hint').textContent !== ''", "Einstellung geladen")
    available = call(server, "GET", "/api/settings/diagnostic-captures")["available"]
    assert page.js("document.querySelector('#diag').disabled") is (not available)
    page.js("location.hash = '#/system/beenden'")
    page.wait("!!document.querySelector('[data-act=quit]')", "Beenden")
    page.click("[data-act=quit]")
    page.wait("document.querySelector('#dlg').open", "Rückfrage Beenden")
    page.click("#dlg-no")
    page.wait("!document.querySelector('#dlg').open", "abgebrochen")
    no_errors(page)


def test_calibration_releases_binding_to_ended_match(page, server):
    """HW3/H4: Kameras an ein abgebrochenes Spiel gebunden → „Spiel lösen“ ruft end-test, danach Kalibrieren möglich."""
    stubbed(page, server, "#/start")
    bound = {**LIVE, "standby": False, "attached_match": "m-ende", "reason": ""}
    page.js(f"window.__live = {json.dumps(bound)}; window.__standby = {json.dumps(LIVE)};" + """
      window.__ended = [];
      const inner = window.fetch;
      window.fetch = async (url, init = {}) => {
        const path = String(url);
        const reply = (code, data) => new Response(JSON.stringify(data), { status: code, headers: { "Content-Type": "application/json" } });
        if (path === "/api/matches/m-ende") return reply(200, { match_id: "m-ende", status: "ABGEBROCHEN" });
        if (path === "/api/matches/m-ende/end-test") {
          window.__ended.push(init.method);
          window.__live = window.__standby;
          return reply(200, { status: "stopped", live: window.__standby });
        }
        return inner(url, init);
      };
      location.hash = "#/system/kalibrierung";
    """)
    page.wait("!document.querySelector('[data-act=cal-release]')?.hidden", "Knopf „Spiel lösen“")
    assert "ohne gebundenes Spiel" in page.js("document.querySelector('#cal-blocked').textContent")
    assert page.js("document.querySelector('[data-act=cal-capture]').disabled")
    page.click("[data-act=cal-release]")
    page.wait("document.querySelector('#cal-release-msg').textContent !== ''", "Rückmeldung")
    assert page.js("window.__ended") == ["POST"]
    assert page.js("document.querySelector('#cal-release-msg').textContent") == "Spiel gelöst. Kameras im Standby."
    page.wait("document.querySelector('[data-act=cal-release]').hidden", "Knopf weg")
    page.wait("!document.querySelector('[data-act=cal-capture]').disabled", "Kalibrieren möglich")
    no_errors(page)


def test_calibration_offers_no_release_for_running_match(page, server):
    stubbed(page, server, "#/start")
    bound = {**LIVE, "standby": False, "attached_match": "m-laeuft", "reason": ""}
    page.js(f"window.__live = {json.dumps(bound)};" + """
      const inner = window.fetch;
      window.__matchGets = 0;
      window.fetch = async (url, init = {}) => {
        if (String(url) === "/api/matches/m-laeuft") {
          window.__matchGets += 1;
          return new Response(JSON.stringify({ match_id: "m-laeuft", status: "LAEUFT" }),
            { status: 200, headers: { "Content-Type": "application/json" } });
        }
        return inner(url, init);
      };
      location.hash = "#/system/kalibrierung";
    """)
    page.wait("window.__matchGets >= 2", "Spielstatus abgefragt")
    assert page.js("document.querySelector('[data-act=cal-release]').hidden")
    assert page.js("document.querySelector('#cal-blocked').textContent") == "Kalibrierung ist nur ohne gebundenes Spiel möglich."
    no_errors(page)
