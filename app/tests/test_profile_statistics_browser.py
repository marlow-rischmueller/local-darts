"""Der Profilstatistik-Ablauf in Edge ohne angeschlossene Geräte."""

from test_profiles_browser import set_field
from test_ui_flows import call, edge, page, pytestmark, server  # noqa: F401


def test_overview_profile_statistics_filters_and_empty_state(page, server):
    pid = call(server, "POST", "/api/profiles", {"name": "Anna"})["profile_id"]
    mid = call(server, "POST", "/api/matches", {
        "lineup": [{"slot": 1, "profile_id": pid}], "start_score": 301,
    })["match_id"]
    state = call(server, "GET", f"/api/matches/{mid}")
    for index, segments in enumerate((("T20", "T20", "T20"), ("T20", "T11", "D14"))):
        visit_id = state["current_visit_id"]
        for slot, segment in enumerate(segments):
            call(server, "POST", f"/api/matches/{mid}/commands", {
                "type": "record_dart", "command_id": f"dart-{index}-{slot}", "segment": segment, "visit_id": visit_id,
            })
        state = call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "manual_next", "command_id": f"next-{index}", "visit_id": visit_id,
        })["state"]
    assert state["status"] == "BEENDET"

    page.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    page.goto(server + "/alt")
    page.wait("!document.getElementById('overview').hidden")
    # Der Knopf ist bis zum Laden der Profile gesperrt (vorher ging ein früher Klick still verloren – Flake unter Last).
    page.wait("!document.getElementById('overview-profiles').disabled", "Profile geladen")
    page.click("#overview-profiles")
    page.wait("document.getElementById('profiles-dialog').open && !document.getElementById('profile-edit').disabled")
    assert page.js("document.getElementById('profile-stats-open').hidden")
    set_field(page, "#profile-edit", pid)
    page.click("#profile-stats-open")
    page.wait("document.getElementById('profile-stats-dialog').open")
    page.wait("Boolean(document.querySelector('#profile-stats-content svg circle'))")
    assert "Anna" in page.js("document.getElementById('profile-stats-title').textContent")
    assert "T20" in page.js("document.querySelector('#profile-stats-content table').textContent")
    assert "Schätzung" in page.js("document.getElementById('profile-stats-content').textContent")
    assert page.js("""(() => {
        const dialog = document.getElementById('profile-stats-dialog');
        return dialog.scrollWidth <= dialog.clientWidth + 1;
    })()""")

    set_field(page, "#profile-stats-period", "7")
    page.wait("Boolean(document.querySelector('#profile-stats-content svg circle'))")
    set_field(page, "#profile-stats-mode", "count-up-v1")
    page.wait("document.getElementById('profile-stats-status').textContent.includes('Keine beendeten Partien')")
    assert page.js("!document.querySelector('#profile-stats-content table')")
    set_field(page, "#profile-stats-mode", "x01-v1")
    page.wait("Boolean(document.querySelector('#profile-stats-content table'))")
    page.click("#profile-stats-close")
    assert page.js("document.getElementById('profiles-dialog').open && !document.getElementById('profile-stats-dialog').open")
    assert page.js("document.activeElement.id === 'profile-stats-open'")
