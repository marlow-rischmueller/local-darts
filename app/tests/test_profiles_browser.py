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


def open_start(page, server, query=""):
    url = f"{server}/{query}"
    page.goto(url)
    page.wait(f"""location.href === {json.dumps(url)} &&
        !document.getElementById('start').hidden && !document.getElementById('profiles-open').disabled""")


def started_config(page, server):
    page.wait("""(!document.getElementById('game').hidden && document.querySelectorAll('#players .card').length > 0)
                 || !document.getElementById('start-msg').hidden""")
    assert not page.js("document.getElementById('game').hidden"), page.js("document.getElementById('start-msg').textContent")
    mid = page.js("new URLSearchParams(location.search).get('match')")
    return call(server, "GET", f"/api/matches/{mid}/config")


def test_mobile_profile_creation_mixed_start_and_last_setup_after_rename(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    open_start(page, server)
    page.click("#profiles-open")
    page.wait("document.getElementById('profiles-dialog').open && !document.getElementById('profile-fields').disabled")
    set_field(page, "#profile-form [name=name]", "Anna")
    set_field(page, "#profile-form [name=avatar]", "star")
    set_field(page, "#profile-form [name=start_score]", "701")
    page.click("#profile-form button[type=submit]")
    page.wait("document.querySelector('#profile-edit option:checked').textContent === 'Anna'")
    assert page.js("document.querySelector('#profiles-dialog').scrollWidth <= document.querySelector('#profiles-dialog').clientWidth + 1")
    page.click("#profiles-close")

    [anna] = call(server, "GET", "/api/profiles")["profiles"]
    ben = call(server, "POST", "/api/profiles", {"name": "Ben"})
    open_start(page, server, "?reload=players")
    page.wait("document.querySelectorAll('#new [name=profile1] option').length === 3")
    set_field(page, "#new [name=profile1]", anna["profile_id"])
    set_field(page, "#new [name=p2]", "Gast")
    set_field(page, "#new [name=profile3]", ben["profile_id"])
    assert page.js("document.documentElement.scrollWidth <= 390")
    page.click("#new button[type=submit]")
    config = started_config(page, server)
    assert config["players"] == ["Anna", "Gast", "Ben"]
    assert config["profiles"] == {"Anna": anna["profile_id"], "Gast": None, "Ben": ben["profile_id"]}
    page.wait("[...document.querySelectorAll('#players .profile-avatar')].filter(n => n.textContent).length === 2")
    assert page.js("document.querySelector('#players .profile-avatar').textContent") == "⭐"
    historical = page.js("location.href")

    call(server, "PATCH", f"/api/profiles/{anna['profile_id']}", {"name": "Annika"})
    open_start(page, server, "?reload=last")
    page.wait("!document.getElementById('start-last').disabled")
    page.click("#start-last")
    recent = started_config(page, server)
    assert recent["match_id"] != config["match_id"]
    assert recent["players"] == ["Annika", "Gast", "Ben"]
    assert recent["profiles"] == {"Annika": anna["profile_id"], "Gast": None, "Ben": ben["profile_id"]}
    assert recent["start_score"] == config["start_score"] == 501
    page.goto(historical)
    page.wait("[...document.querySelectorAll('#players .profile-avatar')].filter(n => n.textContent).length === 2")
    assert "Anna" in page.js("document.getElementById('players').textContent")
    assert "Annika" not in page.js("document.getElementById('players').textContent")


def test_tv_preference_quickstart_and_archive_check(page, server):
    anna = call(server, "POST", "/api/profiles", {"name": "Anna", "prefs": {"start_score": 301}})
    ben = call(server, "POST", "/api/profiles", {"name": "Ben", "prefs": {
        "start_score": 701, "in_rule": "DOUBLE", "out_rule": "MASTER", "legs_to_win_set": 3,
        "sets_to_win_match": 2,
    }})
    open_start(page, server)
    page.wait("document.querySelectorAll('#new [name=profile1] option').length === 3")
    set_field(page, "#new [name=profile2]", ben["profile_id"])
    set_field(page, "#new [name=profile3]", anna["profile_id"])
    page.wait("!document.getElementById('start-preferred').disabled")
    page.js("document.getElementById('start-preferred').focus()")
    assert page.js("document.activeElement.id") == "start-preferred"
    page.cdp("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r")
    page.cdp("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
    config = started_config(page, server)
    assert config["players"] == ["Spieler 1", "Ben", "Anna"]
    assert {key: config[key] for key in ben["prefs"]} == ben["prefs"]

    open_start(page, server, "?reload=archive")
    set_field(page, "#new [name=profile2]", ben["profile_id"])
    page.click("#profiles-open")
    page.wait("document.getElementById('profiles-dialog').open && !document.getElementById('profile-fields').disabled")
    set_field(page, "#profile-edit", ben["profile_id"])
    page.click("#profile-archive")
    page.wait("document.getElementById('profile-archive').textContent === 'Reaktivieren'")
    page.click("#profiles-close")
    assert page.js(f"!Array.from(document.forms.new.profile1.options).some(o => o.value === '{ben['profile_id']}')")
    assert_archived_slot_blocks_start(page, server)

    open_start(page, server, "?reload=last-with-archive")
    page.click("#start-last")
    page.wait("document.getElementById('start-msg').textContent.includes('archiviert')")
    assert_archived_slot_blocks_start(page, server)
    set_field(page, "#new [name=profile2]", "")
    set_field(page, "#new [name=p2]", "Ersatz")
    page.click("#start-play")
    replacement = started_config(page, server)
    assert replacement["players"] == ["Spieler 1", "Ersatz", "Anna"]
    assert replacement["profiles"] == {"Spieler 1": None, "Ersatz": None, "Anna": anna["profile_id"]}


def assert_archived_slot_blocks_start(page, server):
    assert page.js("document.forms.new.profile2.selectedOptions[0].textContent") == "Profil archiviert – bitte neu wählen"
    assert page.js("['start-play', 'start-last', 'start-preferred'].every(id => document.getElementById(id).disabled)")
    page.js("document.forms.new.requestSubmit()")
    assert page.js("document.getElementById('game').hidden")
    assert len(call(server, "GET", "/api/matches")["matches"]) == 1
