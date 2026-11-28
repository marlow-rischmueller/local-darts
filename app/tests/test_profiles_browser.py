"""F3.2a: Profilverwaltung, Spielerauswahl und Schnellstart in Edge headless."""
from __future__ import annotations

import json

import pytest

from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


def set_field(page, selector, value):
    page.js(f"""(() => {{
      const element = document.querySelector({json.dumps(selector)});
      element.value = {json.dumps(value)};
      element.dispatchEvent(new Event('input', {{bubbles: true}}));
      element.dispatchEvent(new Event('change', {{bubbles: true}}));
    }})()""")


def started_config(page, server):
    page.wait("!document.getElementById('game').hidden && document.querySelectorAll('#players .card').length > 0")
    mid = page.js("new URLSearchParams(location.search).get('match')")
    return call(server, "GET", f"/api/matches/{mid}/config")


def test_mobile_profile_creation_mixed_start_and_last_setup_after_rename(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    page.goto(server + "/")
    page.wait("!document.getElementById('profiles-open').disabled")
    page.click("#profiles-open")
    page.wait("document.getElementById('profiles-dialog').open")
    set_field(page, "#profile-form [name=name]", "Anna")
    set_field(page, "#profile-form [name=avatar]", "star")
    set_field(page, "#profile-form [name=start_score]", "701")
    page.click("#profile-form button[type=submit]")
    page.wait("document.querySelector('#profile-edit option:checked').textContent === 'Anna'")
    assert page.js("document.querySelector('#profiles-dialog').scrollWidth <= document.querySelector('#profiles-dialog').clientWidth + 1")
    page.click("#profiles-close")

    [anna] = call(server, "GET", "/api/profiles")["profiles"]
    ben = call(server, "POST", "/api/profiles", {"name": "Ben"})
    page.goto(server + "/?reload=players")
    page.wait("document.querySelectorAll('#new [name=profile1] option').length === 3")
    set_field(page, "#new [name=profile1]", anna["profile_id"])
    set_field(page, "#new [name=p2]", "Gast")
    set_field(page, "#new [name=profile3]", ben["profile_id"])
    assert page.js("document.documentElement.scrollWidth <= 390")
    page.click("#new button[type=submit]")
    config = started_config(page, server)
    assert config["players"] == ["Anna", "Gast", "Ben"]
    assert config["profiles"] == {"Anna": anna["profile_id"], "Gast": None, "Ben": ben["profile_id"]}
    page.wait("document.querySelectorAll('#players .profile-avatar').length === 2")
    historical = page.js("location.href")

    call(server, "PATCH", f"/api/profiles/{anna['profile_id']}", {"name": "Annika"})
    page.goto(server + "/?reload=last")
    page.wait("!document.getElementById('start-last').disabled")
    page.click("#start-last")
    recent = started_config(page, server)
    assert recent["match_id"] != config["match_id"]
    assert recent["players"] == ["Annika", "Gast", "Ben"]
    assert recent["profiles"] == {"Annika": anna["profile_id"], "Gast": None, "Ben": ben["profile_id"]}
    assert recent["start_score"] == config["start_score"] == 501
    page.goto(historical)
    page.wait("document.querySelectorAll('#players .profile-avatar').length === 2")
    assert "Anna" in page.js("document.getElementById('players').textContent")
    assert "Annika" not in page.js("document.getElementById('players').textContent")


def test_tv_preference_quickstart_and_archive_check(page, server):
    anna = call(server, "POST", "/api/profiles", {"name": "Anna", "prefs": {"start_score": 301}})
    ben = call(server, "POST", "/api/profiles", {"name": "Ben", "prefs": {
        "start_score": 701, "in_rule": "DOUBLE", "out_rule": "MASTER", "legs_to_win_set": 3,
        "sets_to_win_match": 2,
    }})
    page.goto(server + "/")
    page.wait("document.querySelectorAll('#new [name=profile1] option').length === 3")
    set_field(page, "#new [name=profile2]", ben["profile_id"])
    set_field(page, "#new [name=profile3]", anna["profile_id"])
    page.wait("!document.getElementById('start-preferred').disabled")
    page.js("document.getElementById('start-preferred').focus()")
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13)
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
    config = started_config(page, server)
    assert config["players"] == ["Spieler 1", "Ben", "Anna"]
    assert {key: config[key] for key in ben["prefs"]} == ben["prefs"]

    page.goto(server + "/?reload=archive")
    page.wait("!document.getElementById('profiles-open').disabled")
    page.click("#profiles-open")
    set_field(page, "#profile-edit", ben["profile_id"])
    page.click("#profile-archive")
    page.wait("document.getElementById('profile-archive').textContent === 'Reaktivieren'")
    page.click("#profiles-close")
    assert page.js(f"!Array.from(document.forms.new.profile1.options).some(o => o.value === '{ben['profile_id']}')")
    page.click("#start-last")
    page.wait("document.getElementById('start-msg').textContent.includes('archiviert')")
    assert page.js("document.getElementById('game').hidden")
    assert len(call(server, "GET", "/api/matches")["matches"]) == 1
