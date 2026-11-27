"""P1.2c: JPEG-Kacheln und Viewport-Matrix in Edge, mit flüchtigen Testbildern."""
import json

import pytest

from test_camera_status_browser import _deliver, _open
from test_ui_flows import edge, page, server  # noqa: F401 - fixtures
from test_viewport_matrix_browser import VIEWPORTS, viewport

pytestmark = pytest.mark.browser


def test_snapshot_images_fit_all_viewports_and_disappear_after_confirmation(page, server):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      const realFetch = window.fetch;
      window.snapshotCalls = 0;
      window.fetch = (url, ...args) => {
        if (url !== '/api/live/snapshot') return realFetch(url, ...args);
        window.snapshotCalls++;
        const canvas = document.createElement('canvas');
        canvas.width = 480;
        canvas.height = 270;
        const jpeg = canvas.toDataURL('image/jpeg').split(',')[1];
        const image = {status: 'FRISCH', at: Date.now() / 1000, jpeg, reason: null};
        const failed = {status: 'AUSGEFALLEN', at: null, jpeg: null, reason: 'Kamera ausgefallen'};
        return Promise.resolve(new Response(JSON.stringify({
          available: true, cameras: {S15: image, S16: image, S20: failed}
        })));
      };
    """)
    match = _open(page, server)
    # Die simulierte Spielansicht entspricht der echten Live-Ansicht mit unbestätigtem Leerbild.
    _deliver(page, {"type": "state", "state": {**match, "mode": "AUTOMATIK_FREI", "board": "UNBEKANNT"}})
    live = {"enabled": True, "running": True, "ready": True, "automation": "aktiv",
            "attached_match": match["match_id"], "reference_context_id": "worker-1",
            "board_evidence": "leerbild_bestaetigen", "standby": False}
    assert page.js("window.snapshotCalls") == 0
    _deliver(page, {"type": "live", "live": live})
    assert page.js("document.querySelector('#reference-recapture').disabled") is False
    assert page.js("document.querySelector('#reference-recapture').textContent") == "Leerbild neu aufnehmen"
    page.wait("""(() => {
      const images = [...document.querySelectorAll('#reference-snapshot img')];
      return images.length === 2 && images.every(img => img.naturalWidth === 480);
    })()""", "zwei geladene JPEGs")
    assert page.js("document.querySelectorAll('#reference-snapshot figure').length") == 3
    assert page.js("document.querySelectorAll('#reference-snapshot time').length") == 2
    assert "Kamera ausgefallen" in page.js("document.querySelector('#reference-snapshot').textContent")
    for name, width, height, factor, mobile in VIEWPORTS:
        viewport(page, width, height, factor, mobile)
        page.wait(f"innerWidth === {width}")
        assert page.js("""(() => {
          const root = document.documentElement;
          return root.scrollWidth <= root.clientWidth + 1 &&
            [...document.querySelectorAll('#reference-snapshot figure, #reference-snapshot img')].every(node => {
              const bounds = node.getBoundingClientRect();
              return bounds.width > 0 && bounds.left >= 0 && bounds.right <= innerWidth + 0.5;
            });
        })()"""), name
    page.wait("window.snapshotCalls >= 2", "regelmäßige Vorschau")
    _deliver(page, {"type": "live", "live": {**live, "board_evidence": "leerbild_neu"}})
    assert page.js("document.querySelector('#reference-snapshot').hidden")
    assert page.js("document.querySelectorAll('#reference-snapshot img').length") == 0
    calls = page.js("window.snapshotCalls")
    page.js("window.snapshotWait = false; setTimeout(() => window.snapshotWait = true, 2300); true")
    page.wait("window.snapshotWait")
    assert page.js("window.snapshotCalls") == calls
