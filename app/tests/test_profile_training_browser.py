"""Trainingsverlauf und Zielbearbeitung in Edge, ohne Hardware."""

from test_profiles_browser import set_field
from test_ui_flows import call, edge, page, pytestmark, server  # noqa: F401


def test_training_goal_shows_target_last_best_and_progress(page, server):
    pid = call(server, "POST", "/api/profiles", {"name": "Anna"})["profile_id"]
    state = call(server, "POST", "/api/matches", {
        "lineup": [{"slot": 1, "profile_id": pid}], "rules_version": "count-up-v1", "rounds": 1,
    })
    visit = state["current_visit_id"]
    commands = f"/api/matches/{state['match_id']}/commands"
    for slot, segment in enumerate(("T20", "S20")):
        call(server, "POST", commands, {
            "type": "record_dart", "command_id": f"dart-{slot}", "segment": segment, "visit_id": visit,
        })
    result = call(server, "POST", commands, {
        "type": "manual_next", "command_id": "finish", "visit_id": visit,
    })
    assert result["state"]["status"] == "BEENDET"

    page.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    page.goto(server + "/alt")
    page.wait("!document.getElementById('overview').hidden")
    page.wait("!document.getElementById('overview-profiles').disabled", "Profile geladen")
    page.click("#overview-profiles")
    page.wait("document.getElementById('profiles-dialog').open && !document.getElementById('profile-edit').disabled")
    set_field(page, "#profile-edit", pid)
    page.click("#profile-stats-open")
    page.wait("Boolean(document.querySelector('#profile-stats-mode option[value=count-up-v1]'))")
    set_field(page, "#profile-stats-mode", "count-up-v1")
    page.click("#profile-stats-history")
    page.wait("document.querySelector('#profile-stats-content tbody')?.textContent.includes('80')")
    page.click_text("#profile-stats-content button", "Ziel setzen")
    assert page.js("document.querySelector('#profile-goal-metric').value") == "average"
    set_field(page, "#profile-goal-target", "100")
    page.click_text("#profile-stats-content button", "Speichern")
    page.wait("document.querySelector('#profile-stats-content progress')?.value === 0.8")
    text = page.js("document.getElementById('profile-stats-content').textContent")
    for label in ("≥ 100", "Zuletzt 80", "Bester Wert 80"):
        assert label in text
    assert page.js("""(() => {
        const dialog = document.getElementById('profile-stats-dialog');
        return dialog.scrollWidth <= dialog.clientWidth + 1;
    })()""")

    page.click_text("#profile-stats-content button", "Ziel bearbeiten")
    set_field(page, "#profile-goal-target", "80")
    page.click_text("#profile-stats-content button", "Speichern")
    page.wait("document.querySelector('#profile-stats-content progress')?.value === 1")
    assert "Ziel erreicht" in page.js("document.getElementById('profile-stats-content').textContent")
    page.click_text("#profile-stats-content button", "Ziel bearbeiten")
    page.click_text("#profile-stats-content button", "Ziel löschen")
    page.wait("!document.querySelector('#profile-stats-content progress') && "
              "document.getElementById('profile-stats-content').textContent.includes('Ziel setzen')")
