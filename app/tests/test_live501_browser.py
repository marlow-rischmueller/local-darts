"""Actual Edge mouse corrections in both orientations; entirely synthetic darts."""

import pytest

from test_ui_flows import call, edge, page, server, state  # noqa: F401

pytestmark = pytest.mark.browser


@pytest.mark.parametrize("width,height", [(1920, 1080), (1080, 1920)])
def test_board_mouse_correction_reset_remove_restore_and_manual_add(page, server, width, height):
    page.cdp("Emulation.setDeviceMetricsOverride", width=width, height=height,
             deviceScaleFactor=1, mobile=False)
    start = call(server, "POST", "/api/matches", {"players": ["A"]})
    mid = start["match_id"]
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "synthetic-position",
        "visit_id": start["current_visit_id"], "segment": "S20",
        "position": [2.0, 130.0], "uncertain": True,
    })
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.querySelector('.game-marker') !== null", "real SVG marker")
    page.js("document.querySelector('.game-marker').dispatchEvent(new MouseEvent('click', {bubbles:true}))")
    page.wait("!document.getElementById('remove-dart').hidden", "marker selected")
    # A concrete board point (x=0, y=103) in the triple ring, translated through SVG CTM.
    expected_position = page.js("""(() => {
      const svg = document.querySelector('.dartboard');
      const point = svg.createSVGPoint(); point.x = 0; point.y = -103;
      const screen = point.matrixTransform(svg.getScreenCTM());
      const event = new MouseEvent('click', { bubbles:true, clientX:screen.x, clientY:screen.y });
      // MouseEvent client coordinates are integer pixels. Compare against the
      // actual pixel sent, transformed independently through SVG's inverse CTM.
      const actualPixel = svg.createSVGPoint(); actualPixel.x = event.clientX; actualPixel.y = event.clientY;
      const expected = actualPixel.matrixTransform(svg.getScreenCTM().inverse());
      svg.dispatchEvent(event);
      return [expected.x, -expected.y];
    })()""")
    page.wait("document.querySelector('.slot .slot-v').textContent === 'T20'", "mouse corrected")
    current = state(server, mid)
    corrected = current["darts"][0]
    assert current["scores"]["A"] == 441
    assert corrected["position"] == [2.0, 130.0]
    assert expected_position == pytest.approx([0.0, 103.0], abs=1.0)
    # SVGPoint uses float32 internally; the production geometry uses doubles.
    assert corrected["corrected_position"] == pytest.approx(expected_position, abs=1e-4)
    assert corrected["uncertain"] and corrected["corrected"]
    assert page.js("document.querySelectorAll('.raw-point').length") == 1
    page.click(".slot[data-slot='0']")
    page.click("#reset-correction")
    page.wait("document.querySelector('.slot .slot-v').textContent === 'S20'", "reset")
    reset = state(server, mid)["darts"][0]
    assert reset["corrected_position"] is None and not reset["corrected"]
    page.click(".slot[data-slot='0']")
    page.click("#remove-dart")
    page.wait("document.querySelector('.removed-row button') !== null", "removed event retained")
    assert state(server, mid)["scores"]["A"] == 501
    page.click(".removed-row button")
    page.wait("document.querySelector('.removed-row') === null", "restored")
    assert state(server, mid)["darts"][0]["position"] == [2.0, 130.0]
    page.click("#miss")
    page.wait("document.querySelectorAll('.slot .slot-v')[1].textContent === 'MISS'", "manual fallback")
    darts = state(server, mid)["darts"]
    assert len(darts) == 2 and darts[1]["segment"] == "MISS"
    assert darts[1]["position"] is None
    # Rotating the existing page must retain the corrected game and SVG.
    page.cdp("Emulation.setDeviceMetricsOverride", width=height, height=width,
             deviceScaleFactor=1, mobile=False)
    assert page.js("document.querySelectorAll('.game-marker').length") == 1
    assert page.js("document.documentElement.scrollWidth <= innerWidth")
