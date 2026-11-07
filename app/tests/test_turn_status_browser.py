"""The new instruction remains prominent in real Edge, without cameras."""

import pytest

from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


@pytest.mark.parametrize("width,height", [(1280, 720), (1080, 1920)])
def test_visible_turn_instruction_tracks_engine_without_claiming_manual_takeout(page, server, width, height):
    page.cdp("Emulation.setDeviceMetricsOverride", width=width, height=height,
             deviceScaleFactor=1, mobile=False)
    initial = call(server, "POST", "/api/matches", {"players": ["A"]})
    mid = initial["match_id"]
    page.goto(f"{server}/?match={mid}")
    page.wait("document.getElementById('turn-status').textContent.includes('Aufnahme 1')")
    assert page.js("document.getElementById('turn-status').textContent.includes('Board prüfen')")
    assert page.js("""(() => {
      const node = document.getElementById('turn-status');
      const rect = node.getBoundingClientRect();
      return node.getAttribute('role') === 'status' && rect.top >= 0 && rect.bottom < innerHeight
        && rect.left >= 0 && rect.right <= innerWidth && getComputedStyle(node).display !== 'none';
    })()""")
    for number in range(1, 4):
        call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": f"instruction-dart-{number}",
            "visit_id": initial["current_visit_id"], "segment": "S20",
        })
    page.wait("document.getElementById('turn-status').textContent.includes('Bitte Darts entfernen')")
    assert page.js("document.getElementById('turn-status').textContent.includes('vorläufig')")
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "manual_next", "command_id": "instruction-manual-next",
        "visit_id": initial["current_visit_id"],
    })
    page.wait("document.getElementById('turn-status').textContent.includes('Aufnahme 2')")
    assert not page.js("document.getElementById('turn-status').textContent.includes('bestätigt')")
