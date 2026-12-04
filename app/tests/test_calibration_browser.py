"""F3.6b2, SIMULIERT: geführte Neukalibrierung im Edge mit Fake-Live."""
import pytest

from test_ui_flows import call, edge, page, server  # noqa: F401


pytestmark = pytest.mark.browser


def test_calibration_from_standby_with_confirmation_failure_activation_and_rollback(page, server):
    call(server, "POST", "/api/matches", {"players": ["Anna"]})
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      const nativeFetch = window.fetch.bind(window);
      const old = "2026-11-06_abend", next = "2026-11-30_123456";
      window.fakeLive = { enabled: true, running: true, standby: true,
        attached_match: null, calibration: { dir: old }, calibration_job: null };
      window.calibrationPosts = [];
      window.completeFit = (ok) => {
        Object.assign(fakeLive.calibration_job, {
          state: ok ? "done" : "failed", ok, dir: next, reason: ok ? null : "Fit zu ungenau",
          cameras: { S20: { ok, normal_rms_mm: 0.61, cv_rms_mm: ok ? 0.8 : 1.9,
            reason: ok ? null : "CV zu hoch" } },
        });
      };
      window.fetch = async (path, init) => {
        if (path === "/api/live") return Response.json(fakeLive);
        if (init.method === "POST" && (path === "/api/matches" || path.endsWith("/resume"))
            && fakeLive.calibration_job?.state === "running") {
          return Response.json({ detail: "calibration_in_progress",
            message: "Ein Kalibrierauftrag läuft. Bitte warte, bis er abgeschlossen ist." }, { status: 409 });
        }
        if (!path.startsWith("/api/calibration/")) return nativeFetch(path, init);
        const body = JSON.parse(init.body);
        calibrationPosts.push({ path, body, method: init.method, marker: init.headers["X-LocalDarts"] });
        const request_id = String(calibrationPosts.length);
        if (path.endsWith("/capture")) {
          fakeLive.calibration_job = { request_id, state: "running", cameras: {} };
        } else {
          fakeLive.previous_calibration_dir = fakeLive.calibration.dir;
          fakeLive.calibration = { dir: body.dir };
          fakeLive.calibration_job = { request_id, state: "done", ok: true, dir: body.dir, cameras: {} };
        }
        return Response.json(fakeLive.calibration_job, { status: 202 });
      };
    """)
    page.goto(server + "/alt")
    page.click("#overview-calibration")
    page.wait("document.querySelector('#calibration-status').getClientRects().length > 0")
    page.wait("!document.querySelector('#calibration-capture').disabled")

    page.click("#calibration-capture")
    assert page.js("document.querySelector('#calibration-confirm').open")
    assert "Board leer, Lichtring an?" in page.js("document.querySelector('#calibration-confirm').textContent")
    assert page.js("calibrationPosts.length") == 0
    page.click("#calibration-confirm-no")
    page.click("#calibration-capture")
    page.click("#calibration-confirm-yes")
    page.wait("document.querySelector('#calibration-job-status').textContent.includes('läuft')")
    assert page.js("document.querySelector('#calibration-capture').disabled")
    assert page.js("calibrationPosts[0]") == {
        "path": "/api/calibration/capture", "body": {"confirm_board_empty": True},
        "method": "POST", "marker": "1",
    }
    page.click("#system-close")
    page.click("#new-game")
    page.click("#start-play")
    page.wait("document.querySelector('#start-msg').textContent.includes('Kalibrierauftrag läuft')")
    page.js("document.querySelector('#start-msg').textContent = ''")
    page.click("#resume-list button")
    page.wait("document.querySelector('#start-msg').textContent.includes('Kalibrierauftrag läuft')")
    page.click("#setup-back")
    page.click("#overview-calibration")
    page.js("completeFit(false)")
    page.wait("document.querySelector('#calibration-job-list').textContent.includes('CV zu hoch')")
    assert page.js("document.querySelector('#calibration-activate').hidden")

    page.click("#calibration-capture")
    page.click("#calibration-confirm-yes")
    page.wait("calibrationPosts.length === 2")
    page.js("completeFit(true)")
    page.wait("!document.querySelector('#calibration-activate').hidden && !document.querySelector('#calibration-activate').disabled")
    assert "0,61 mm" in page.js("document.querySelector('#calibration-job-list').textContent")
    page.click("#calibration-activate")
    assert page.js("document.querySelector('#calibration-confirm').open && calibrationPosts.length === 2")
    page.click("#calibration-confirm-yes")
    page.wait("document.querySelector('#calibration-rollback').textContent.includes('Zurück zu 2026-11-06_abend')")
    assert page.js("calibrationPosts[2].body.dir") == "2026-11-30_123456"

    page.js("Object.assign(fakeLive, { standby: false, attached_match: 'spiel' })")
    page.wait("document.querySelector('#calibration-rollback').disabled")
    assert page.js("document.querySelector('#calibration-capture').disabled")
    assert "Spiel" in page.js("document.querySelector('#calibration-blocked').textContent")
    page.js("Object.assign(fakeLive, { standby: true, attached_match: null })")
    page.wait("!document.querySelector('#calibration-rollback').disabled")
    page.click("#calibration-rollback")
    page.click("#calibration-confirm-yes")
    page.wait("calibrationPosts.length === 4 && document.querySelector('#calibration-overall').textContent.includes('2026-11-06_abend')")
    assert page.js("calibrationPosts[3].body.dir") == "2026-11-06_abend"
