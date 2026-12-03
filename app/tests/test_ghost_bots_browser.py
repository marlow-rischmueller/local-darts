"""BOT-002: Auswahl und Herkunft eines Ghost-Legs in Edge."""

import json

import pytest

from test_ghost_bots import FAST, GHOST
from test_profiles_browser import open_start, set_field, started_config
from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


def test_ghost_shows_matching_leg_error_then_plays_saved_leg(page, server):
    profile = call(server, "POST", "/api/profiles", {"name": "Anna"})["profile_id"]
    historic = call(server, "POST", "/api/matches", {
        "match_id": "anna-301", "start_score": 301, "lineup": [{"slot": 1, "profile_id": profile}],
    })
    for i, segments in enumerate(FAST):
        visit = historic["current_visit_id"]
        for j, segment in enumerate(segments):
            call(server, "POST", "/api/matches/anna-301/commands", {
                "type": "record_dart", "command_id": f"historic-{i}-{j}", "visit_id": visit, "segment": segment,
            })
        historic = call(server, "POST", "/api/matches/anna-301/commands", {
            "type": "manual_next", "command_id": f"historic-next-{i}", "visit_id": visit,
        })["state"]
    assert historic["winner"] == "Anna"

    open_start(page, server)
    ghost = f"ghost:{profile}"
    page.wait(f"document.querySelector('[name=profile1] option[value={json.dumps(ghost)}]')?.textContent === '{GHOST}'")
    set_field(page, "#new [name=profile1]", ghost)
    assert page.js("document.querySelector('#new [name=p1]').hidden")
    set_field(page, "#new [name=p2]", "")
    page.click("#start-play")
    page.wait("!document.querySelector('#start-msg').hidden")
    assert "kein passendes" in page.js("document.querySelector('#start-msg').textContent")
    page.click_text("#new .start-score-choices button", "301")
    page.click("#start-play")
    config = started_config(page, server)
    assert config["players"] == [GHOST]
    assert config["bots"][GHOST]["legs"][0]["match_id"] == "anna-301"
    page.wait("document.querySelector('#players .ghost-source')?.textContent.includes('anna-301')"
              " && document.querySelector('#players .ghost-source')?.textContent.includes('Leg 1')")
    page.wait("document.getElementById('banner').textContent === 'Sieger: Ghost von Anna'")
    mid = config["match_id"]
    state = call(server, "GET", f"/api/matches/{mid}")
    assert [dart["segment"] for dart in state["darts"]] == [code for visit in FAST for code in visit]

    page.click("#go-home")
    page.click("#new-game")
    page.wait("!document.getElementById('start-last').disabled")
    page.click("#start-last")
    replay = started_config(page, server)
    assert replay["match_id"] != mid
    assert replay["bots"] == config["bots"]
