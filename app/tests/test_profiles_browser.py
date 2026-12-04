"""F3.2a: Profilverwaltung, Spielerauswahl und Schnellstart in Edge headless."""
from __future__ import annotations

import json
import urllib.request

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
    url = f"{server}/alt{query}"
    page.goto(url)
    page.click("#new-game")
    page.wait(f"""location.href === {json.dumps(url)} &&
        !document.getElementById('start').hidden && !document.getElementById('profiles-open').disabled""")


def started_config(page, server):
    page.wait("""(!document.getElementById('game').hidden && document.querySelectorAll('#players .card').length > 0)
                 || !document.getElementById('start-msg').hidden""")
    assert not page.js("document.getElementById('game').hidden"), page.js("document.getElementById('start-msg').textContent")
    mid = page.js("new URLSearchParams(location.search).get('match')")
    return call(server, "GET", f"/api/matches/{mid}/config")


def test_count_up_profile_start_correction_and_last_setup(page, server):
    open_start(page, server)
    assert page.js("document.querySelector('#new [name=rules_version]').value") == "x01-v1"
    page.click("#profiles-open")
    page.wait("document.getElementById('profiles-dialog').open && !document.getElementById('profile-fields').disabled")
    set_field(page, "#profile-form [name=name]", "Anna")
    page.click("#profile-form [name=segment-profile-form-rules_version][value='count-up-v1']")
    set_field(page, "#profile-form [name=rounds]", "1")
    page.click("#profile-form button[type=submit]")
    page.wait("document.querySelector('#profile-edit option:checked').textContent === 'Anna'")
    page.click("#profiles-close")

    [anna] = call(server, "GET", "/api/profiles")["profiles"]
    page.click("#new [name=segment-new-rules_version][value='count-up-v1']")
    assert page.js("document.querySelector('#start-x01-options').hidden")
    assert not page.js("document.querySelector('#start-count-up-options').hidden")
    assert page.js("document.querySelectorAll('#new [name=profile1] optgroup').length") == 0
    set_field(page, "#new [name=profile1]", anna["profile_id"])
    page.click("#start-preferred")
    first = started_config(page, server)
    assert (first["rules_version"], first["rounds"]) == ("count-up-v1", 1)
    assert "Runde 1 von 1" in page.js("document.querySelector('#turn-status').textContent")
    assert "Summe" in page.js("document.querySelector('#players .card').textContent")

    page.click("#numbers button:nth-child(20)")
    page.wait("document.querySelector('#players .rest').textContent === '20'")
    page.click("#next")
    page.wait("document.querySelector('#banner').textContent === 'Sieger: Anna'")
    page.click("#slots button[data-slot='0']")
    page.click("#numbers button:nth-child(5)")
    page.wait("document.querySelector('#players .rest').textContent === '5' && !document.querySelector('#next').disabled")
    match_path = f"/api/matches/{first['match_id']}"
    reopened = call(server, "GET", match_path)
    call(server, "POST", f"{match_path}/commands", {
        "type": "manual_next", "command_id": "count-up-refinalize", "visit_id": reopened["current_visit_id"],
    })
    page.wait("document.querySelector('#banner').textContent === 'Sieger: Anna'")

    page.click("#go-home")
    page.wait("document.querySelector('#last-setup-summary').textContent.includes('Count Up')")
    page.click("#new-game")
    page.click("#start-last")
    replay = started_config(page, server)
    assert replay["match_id"] != first["match_id"]
    assert (replay["rules_version"], replay["rounds"]) == ("count-up-v1", 1)


def test_start_actions_prioritize_the_last_lineup_and_hide_unavailable_profile_rules(page, server):
    anna = call(server, "POST", "/api/profiles", {"name": "Anna"})
    open_start(page, server)
    visible_actions = """[...document.querySelectorAll('.setup-actions button')]
        .filter(button => button.getClientRects().length)
        .map(button => [button.id, button.classList.contains('primary')])"""
    assert page.js(visible_actions) == [["start-play", True], ["profiles-open", False]]

    set_field(page, "#new [name=profile1]", "bot:60")
    assert page.js(visible_actions) == [["start-play", True], ["profiles-open", False]]
    set_field(page, "#new [name=profile1]", anna["profile_id"])
    assert page.js(visible_actions) == [
        ["start-play", True], ["start-preferred", False], ["profiles-open", False],
    ]
    set_field(page, "#new [name=p2]", "Ben")
    page.click("#start-play")
    started_config(page, server)

    page.click("#go-home")
    page.click("#new-game")
    page.wait("!document.getElementById('start').hidden && document.getElementById('start-last').getClientRects().length")
    assert page.js(visible_actions)[:2] == [["start-last", True], ["start-play", False]]
    assert page.js("""(() => {
        const button = document.getElementById('start-last');
        const summary = document.getElementById(button.getAttribute('aria-describedby'));
        const buttonRect = button.getBoundingClientRect();
        const summaryRect = summary.getBoundingClientRect();
        return summaryRect.height > 0 && summaryRect.top >= buttonRect.bottom && summary.textContent.trim();
    })()""") == "Anna, Ben · 501 · Double Out"


def test_team_cards_share_score_and_last_setup_restores_membership_after_rename(page, server):
    anna = call(server, "POST", "/api/profiles", {"name": "Anna"})
    open_start(page, server)
    page.click("#team-mode")
    set_field(page, "[name=profile1]", anna["profile_id"])
    set_field(page, "[name=p2]", "Ben")
    set_field(page, "[name=p5]", "Cem")
    set_field(page, "[name=team5]", "A")
    page.click("#start-play")
    first = started_config(page, server)
    assert first["teams"] == [
        {"name": "Team A", "players": ["Anna", "Cem"]}, {"name": "Team B", "players": ["Ben"]},
    ]
    assert page.js("document.querySelectorAll('#players .card').length") == 2
    active = page.js("document.querySelector('#players .card.active').textContent")
    assert all(label in active for label in ("Team A", "Anna", "Cem"))
    state = call(server, "GET", f"/api/matches/{first['match_id']}")
    call(server, "POST", f"/api/matches/{first['match_id']}/commands", {
        "type": "record_dart", "command_id": "team-dart", "segment": "T20",
        "visit_id": state["current_visit_id"],
    })
    page.wait("document.querySelector('#players .card.active .rest').textContent === '441'")

    call(server, "PATCH", f"/api/profiles/{anna['profile_id']}", {"name": "Annika"})
    open_start(page, server, "?reload=teams")
    page.click("#start-last")
    page.wait("document.getElementById('replace-confirm').open")
    page.click("#replace-confirm-yes")
    assert started_config(page, server)["teams"] == [
        {"name": "Team A", "players": ["Annika", "Cem"]}, {"name": "Team B", "players": ["Ben"]},
    ]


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
    page.wait("document.querySelectorAll('#new [name=profile1] > option').length === 3")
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
    page.wait("document.getElementById('start-last').getClientRects().length && !document.getElementById('start-last').disabled")
    page.click("#start-last")
    page.wait("document.getElementById('replace-confirm').open")
    page.click("#replace-confirm-yes")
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
    page.wait("document.querySelectorAll('#new [name=profile1] > option').length === 3")
    set_field(page, "#new [name=profile2]", ben["profile_id"])
    set_field(page, "#new [name=profile3]", anna["profile_id"])
    page.wait("document.getElementById('start-preferred').getClientRects().length && !document.getElementById('start-preferred').disabled")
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
    watch_match_posts(page)
    page.click("#start-play")
    assert_refused_slot(page, 2, "archived", ben["profile_id"])
    assert len(call(server, "GET", "/api/matches")["matches"]) == 1

    open_start(page, server, "?reload=last-with-archive")
    watch_match_posts(page)
    page.click("#start-last")
    assert_refused_slot(page, 2, "archived", ben["profile_id"])
    assert len(call(server, "GET", "/api/matches")["matches"]) == 1
    set_field(page, "#new [name=profile2]", "")
    set_field(page, "#new [name=p2]", "Ersatz")
    page.click("#start-play")
    page.wait("document.getElementById('replace-confirm').open")
    page.click("#replace-confirm-yes")
    replacement = started_config(page, server)
    assert replacement["players"] == ["Spieler 1", "Ersatz", "Anna"]
    assert replacement["profiles"] == {"Spieler 1": None, "Ersatz": None, "Anna": anna["profile_id"]}


def watch_match_posts(page, *, hold_catalog=False):
    page.js("""(() => {
      window.matchPosts = [];
      const fetchServer = window.fetch;
      window.fetch = async (url, init) => {
        if (HOLD && url.startsWith('/api/profiles?')) await new Promise(() => {});
        const response = await fetchServer(url, init);
        if (url === '/api/matches' && init?.method === 'POST') {
          matchPosts.push({status: response.status, body: await response.clone().json(), sent: JSON.parse(init.body)});
        }
        return response;
      };
    })()""".replace("HOLD", json.dumps(hold_catalog)))


def assert_refused_slot(page, slot, reason, pid):
    page.wait(f"window.matchPosts.length === 1 && !document.getElementById('profile-error-{slot}')?.hidden")
    post, = page.js("window.matchPosts")
    assert post["status"] == 409
    assert post["body"] == {"detail": "profile_unavailable", "slot": slot, "reason": reason}
    assert {"slot": slot, "profile_id": pid} in post["sent"]["lineup"]
    assert page.js(f"document.forms.new.profile{slot}.value") == pid
    assert page.js(f"document.forms.new.profile{slot}.getAttribute('aria-invalid')") == "true"
    assert page.js(f"document.getElementById('profile-error-{slot}').textContent").endswith("bitte neu wählen")
    assert page.js("document.getElementById('game').hidden")


@pytest.mark.parametrize("reason", ["archived", "missing"])
def test_stale_browser_sends_all_occupied_slots_and_shows_409_on_slot(page, server, reason):
    anna = call(server, "POST", "/api/profiles", {"name": "Anna"})
    pid = anna["profile_id"]
    open_start(page, server)
    set_field(page, "#new [name=profile4]", pid)
    watch_match_posts(page, hold_catalog=True)
    if reason == "archived":
        call(server, "PATCH", f"/api/profiles/{pid}", {"archived": True})
    else:
        request = urllib.request.Request(
            f"{server}/api/profiles/{pid}", method="DELETE", data=b"{}",
            headers={"Content-Type": "application/json", "X-LocalDarts": "1"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            assert response.status == 204
    page.click("#start-play")
    assert_refused_slot(page, 4, reason, pid)
    assert page.js("window.matchPosts[0].sent.lineup") == [
        {"slot": 1, "guest_name": "Spieler 1"}, {"slot": 4, "profile_id": pid},
    ]
    assert call(server, "GET", "/api/matches")["matches"] == []


def test_guest_names_are_trimmed_before_start_and_duplicate_is_rejected(page, server):
    open_start(page, server)
    watch_match_posts(page)
    set_field(page, "#new [name=p1]", "Anna ")
    set_field(page, "#new [name=p2]", "Anna")
    page.click("#start-play")
    page.wait("window.matchPosts.length === 1 && !document.getElementById('start-msg').hidden")
    rejected, = page.js("window.matchPosts")
    assert rejected["status"] == 422 and rejected["body"]["detail"] == "duplicate_players"
    assert page.js("document.getElementById('start-msg').textContent") == "Spielernamen müssen verschieden sein."
    assert call(server, "GET", "/api/matches")["matches"] == []

    set_field(page, "#new [name=p2]", "   ")
    page.click("#start-play")
    assert_empty_guest_slot(page, 1)
    assert call(server, "GET", "/api/matches")["matches"] == []

    set_field(page, "#new [name=p2]", "")
    page.click("#start-play")
    config = started_config(page, server)
    assert config["players"] == ["Anna"]
    assert page.js("window.matchPosts[2].sent.lineup") == [{"slot": 1, "guest_name": "Anna "}]


def assert_empty_guest_slot(page, request_index):
    page.wait(f"window.matchPosts.length > {request_index} && !document.getElementById('profile-error-2').hidden")
    rejected = page.js(f"window.matchPosts[{request_index}]")
    assert rejected["status"] == 422
    assert rejected["body"] == {"detail": "empty_guest_name", "slot": 2}
    assert page.js("document.forms.new.p2.getAttribute('aria-invalid')") == "true"
    assert page.js("document.getElementById('game').hidden")


def test_last_setup_with_whitespace_guest_is_rejected_at_the_original_slot(page, server):
    # Der GET liefert dieselbe Aufstellung wie ein Altlog. Der POST geht an den echten lokalen Server.
    legacy_setup = {"players": ["Anna ", "   ", "Ben"], "start_score": 501, "in_rule": "STRAIGHT",
                    "out_rule": "DOUBLE", "legs_to_win_set": 1, "sets_to_win_match": 1}
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""(() => {
      const fetchServer = window.fetch;
      window.fetch = (url, init) => url === '/api/match-setup/last'
        ? Promise.resolve(new Response(JSON.stringify(LEGACY))) : fetchServer(url, init);
    })()""".replace("LEGACY", json.dumps(legacy_setup)))
    open_start(page, server)
    watch_match_posts(page)
    page.click("#start-last")
    assert_empty_guest_slot(page, 0)
    assert page.js("window.matchPosts[0].sent.lineup") == [
        {"slot": 1, "guest_name": "Anna "}, {"slot": 2, "guest_name": "   "}, {"slot": 3, "guest_name": "Ben"},
    ]
    assert call(server, "GET", "/api/matches")["matches"] == []

    set_field(page, "#new [name=p2]", "")
    page.click("#start-play")
    page.wait("window.matchPosts.length === 2")
    assert page.js("window.matchPosts[1].status") == 201
    assert page.js("window.matchPosts[1].sent.lineup") == [
        {"slot": 1, "guest_name": "Anna "}, {"slot": 3, "guest_name": "Ben"},
    ]
    assert started_config(page, server)["players"] == ["Anna", "Ben"]


def test_remove_inherited_guest_after_returning_with_new_501(page, server):
    previous = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    open_start(page, server)
    watch_match_posts(page)
    page.click("#start-last")
    page.wait("document.getElementById('replace-confirm').open")
    page.click("#replace-confirm-yes")
    copied = started_config(page, server)
    assert copied["match_id"] != previous["match_id"]
    assert copied["players"] == ["Anna", "Ben"]

    page.open_game_menu("#abort")
    page.click("#confirm-yes")
    page.wait("!document.getElementById('new-501').hidden")
    page.click("#new-501")
    page.wait("!document.getElementById('start').hidden")
    assert page.js("document.forms.new.p2.value") == "Ben"
    set_field(page, "#new [name=p2]", "")
    page.click("#start-play")
    page.wait("window.matchPosts.length === 3")
    assert page.js("window.matchPosts[2].status") == 201
    assert page.js("window.matchPosts[2].sent.lineup") == [{"slot": 1, "guest_name": "Anna"}]
    solo = started_config(page, server)
    assert solo["match_id"] != copied["match_id"]
    assert solo["players"] == ["Anna"]
