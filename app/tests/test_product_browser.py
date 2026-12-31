"""Übersicht und Produktnavigation in Firefox."""

from test_profiles_browser import set_field
from test_ui_flows import call, pytestmark, server, start_server, stop  # noqa: F401


def open_bull_off_setup(page, server, names):
    page.goto(server + "/alt")
    page.click("#new-game")
    page.wait("!document.querySelector('#start').hidden")
    for slot, name in enumerate(names, 1):
        page.js(f"""(() => {{
            const input = document.querySelector('#new [name=p{slot}]');
            input.value = '{name}';
            input.dispatchEvent(new Event('input', {{bubbles: true}}));
        }})()""")


def bull_off_name(page):
    return page.js("document.querySelector('#bull-off-prompt').textContent")


def started_match(page, server):
    page.wait("!document.querySelector('#game').hidden")
    mid = page.js("new URLSearchParams(location.search).get('match')")
    return (call(server, "GET", f"/api/matches/{mid}/config"),
            call(server, "GET", f"/api/matches/{mid}"))


def test_bull_off_hit_ties_repeat_only_the_leaders_and_start_in_rank_order(page, server):
    page.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    open_bull_off_setup(page, server, ("Anna", "Ben", "Cem", "Dana"))
    set_field(page, "#start-order", "bull")
    page.click("#start-play")
    assert page.js("document.querySelector('#bull-off-dialog').open")
    page.click_text("#bull-off-choices button", "Nach Treffer")
    assert page.js("""[...document.querySelectorAll('#bull-off-choices button')]
        .every(button => button.getBoundingClientRect().height >= 44)""")
    for name, result in (("Anna", "kein Bull"), ("Ben", "Bull"), ("Cem", "Outer Bull"), ("Dana", "Bull")):
        assert name in bull_off_name(page)
        page.click_text("#bull-off-choices button", result)

    for first, second in (("Outer Bull", "Outer Bull"), ("kein Bull", "Bull")):
        assert "Gleichstand" in bull_off_name(page)
        page.click_text("#bull-off-choices button", "Wiederholen")
        for name, result in (("Ben", first), ("Dana", second)):
            assert name in bull_off_name(page)
            page.click_text("#bull-off-choices button", result)

    assert page.js("[...document.querySelectorAll('#bull-off-order li')].map(li => li.textContent)") == [
        "Dana", "Ben", "Cem", "Anna",
    ]
    assert call(server, "GET", "/api/matches")["matches"] == []
    page.click_text("#bull-off-choices button", "Übernehmen")
    page.wait("!document.querySelector('#bull-off-dialog').open")
    config, state = started_match(page, server)
    assert config["players"] == ["Dana", "Ben", "Cem", "Anna"]
    assert state["current_player"] == "Dana"
    assert state["scores"] == dict.fromkeys(config["players"], 501)


def test_bull_off_distance_ranks_teams_and_preserves_membership(page, server):
    open_bull_off_setup(page, server, ("Anna", "Ben", "Cem", "Dana"))
    page.click("#team-mode")
    page.js("""(() => {
        const team = document.querySelector('#new [name=team4]');
        team.value = 'C';
        team.dispatchEvent(new Event('change', {bubbles: true}));
    })()""")
    set_field(page, "#start-order", "bull")
    page.click("#start-play")
    page.click_text("#bull-off-choices button", "Nach Abstand")
    page.click_text("#bull-off-choices button", "Gleichstand")
    page.click_text("#bull-off-choices button", "Team B")
    page.click_text("#bull-off-choices button", "Team A")
    page.click_text("#bull-off-choices button", "Gleichstand übernehmen")
    page.click_text("#bull-off-choices button", "Team C")
    page.click_text("#bull-off-choices button", "Wiederholen")
    assert page.js("""[...document.querySelectorAll('#bull-off-choices button')].map(b => b.textContent)
        .filter(label => label.startsWith('Team '))""") == ["Team A", "Team B"]
    page.click_text("#bull-off-choices button", "Team B")
    page.click_text("#bull-off-choices button", "Team A")
    page.click_text("#bull-off-choices button", "Übernehmen")
    config, state = started_match(page, server)
    assert config["teams"] == [
        {"name": "Team B", "players": ["Ben"]},
        {"name": "Team A", "players": ["Anna", "Cem"]},
        {"name": "Team C", "players": ["Dana"]},
    ]
    assert state["current_player"] == "Ben"


def test_bull_off_cancel_keeps_the_form_order(page, server):
    open_bull_off_setup(page, server, ("Anna", "Ben"))
    set_field(page, "#start-order", "bull")
    page.click("#start-play")
    page.click_text("#bull-off-choices button", "Nach Abstand")
    page.click_text("#bull-off-choices button", "Ben")
    page.click_text("#bull-off-choices button", "Anna")
    page.click("#bull-off-cancel")
    page.wait("!document.querySelector('#bull-off-dialog').open && !document.querySelector('#start-play').disabled")
    assert call(server, "GET", "/api/matches")["matches"] == []
    set_field(page, "#start-order", "added")
    page.click("#start-play")
    config, state = started_match(page, server)
    assert config["players"] == ["Anna", "Ben"]
    assert state["current_player"] == "Anna"


def test_overview_opens_setup_and_lists_server_modes(page, server):
    page.goto(server + "/alt")
    page.wait("!document.querySelector('#overview').hidden")
    assert page.js("document.querySelector('#start').hidden")
    modes = call(server, "GET", "/api/modes")["modes"]
    page.wait(f"document.querySelectorAll('#overview-modes button').length === {len(modes)}")
    assert page.js("Array.from(document.querySelectorAll('#overview-modes button'), b => b.dataset.mode)") == [
        mode["rules_version"] for mode in modes
    ]
    page.click("#overview-modes button[data-mode='count-up-v1']")
    page.wait("!document.querySelector('#start').hidden")
    assert page.js("document.querySelector('#new [name=rules_version]').value") == "count-up-v1"
    page.click("#setup-back")
    page.wait("!document.querySelector('#overview').hidden")
    page.click("#new-game")
    page.wait("!document.querySelector('#start').hidden")


def test_party_previews_keep_start_and_profile_controls_independent(page, server):
    page.goto(server + "/alt")
    for mode in ("shanghai", "halve-it", "bermuda"):
        button = f"#overview-modes button[data-mode='{mode}-v1']"
        page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{button}\")?.textContent ?? '')")
    page.click("#overview-modes button[data-mode='shanghai-v1']")
    shanghai = "#start-shanghai-options"
    page.wait(f"!document.querySelector('{shanghai}').hidden")
    assert page.js("""
        ['shanghai-v1', 'halve-it-v1', 'bermuda-v1'].every(mode => {
            const start = document.querySelector(`#new input[type=radio][value="${mode}"]`);
            const profile = document.querySelector(`#profile-form input[type=radio][value="${mode}"]`);
            return start.name !== profile.name;
        })
    """)
    rounds = f"{shanghai} input[name=rounds]"
    assert page.js(f"document.querySelector('{rounds}').value") == "7"
    page.js(f"document.querySelector('{rounds}').value = '20'")
    for mode in ("halve-it", "bermuda", "shanghai"):
        page.click(f"#new input[type=radio][value='{mode}-v1']")
        assert page.js(f"!document.querySelector('#start-{mode}-options').hidden")
        assert page.js("document.querySelector('#team-mode').closest('.team-toggle').hidden")
        assert page.js("""document.querySelectorAll('#new select[name^=profile] option[value^="bot:"]').length""") == 0
    assert page.js(f"document.querySelector('{rounds}').value") == "20"
    assert page.js("document.querySelector('#profile-shanghai-options input[name=rounds]').value") == "7"
    page.click("#start-play")
    page.wait("!document.querySelector('#game').hidden")
    assert page.js("document.querySelector('#players .active .checkout').textContent") == "Ziel: 1"
    assert "Runde 1 von 20" in page.js("document.querySelector('#turn-technical').textContent")


def test_killer_gotcha_elimination_have_independent_setup_controls(page, server):
    page.goto(server + "/alt")
    for mode in ("killer", "gotcha", "elimination"):
        button = f"#overview-modes button[data-mode='{mode}-v1']"
        page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{button}\")?.textContent ?? '')")
    page.click("#overview-modes button[data-mode='gotcha-v1']")
    page.wait("!document.querySelector('#start-gotcha-options').hidden")
    assert page.js("""
        ['killer', 'gotcha', 'elimination'].every(mode => {
            const start = document.querySelector(`#new input[type=radio][value="${mode}-v1"]`);
            const profile = document.querySelector(`#profile-form input[type=radio][value="${mode}-v1"]`);
            return start.name !== profile.name;
        })
    """)
    for mode, field, default, value in (
        ("gotcha", "target_score", "301", "101"),
        ("elimination", "target_score", "301", "501"),
        ("killer", "lives", "3", "5"),
    ):
        page.click(f"#new input[type=radio][value='{mode}-v1']")
        selector = f"#start-{mode}-options input[name={field}]"
        assert page.js(f"document.querySelector('{selector}').value") == default
        page.js(f"document.querySelector('{selector}').value = '{value}'")
        assert page.js(f"document.querySelector('#profile-{mode}-options input[name={field}]').value") == default
        assert page.js("document.querySelector('#team-mode').closest('.team-toggle').hidden")
    page.click("#new input[type=radio][value='gotcha-v1']")
    assert page.js("document.querySelector('#start-gotcha-options input[name=target_score]').value") == "101"
    page.js("document.querySelector('#new [name=p2]').value = 'Ben'")
    page.click("#start-play")
    page.wait("!document.querySelector('#game').hidden")
    assert page.js("document.querySelector('#players .active .checkout').textContent") == "Ziel: 101"


def test_exercise_previews_keep_form_groups_and_options_independent(page, server):
    page.goto(server + "/alt")
    target_mode = "#overview-modes button[data-mode='target-training-v1']"
    page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{target_mode}\")?.textContent ?? '')")
    page.click(target_mode)
    target = "#start-target-training-options"
    highscore = "#start-highscore-options"
    checkout = "#start-checkout-training-options"
    page.wait(f"!document.querySelector('{target}').hidden")
    assert page.js("""
        document.querySelector('#new input[type=radio][value="target-training-v1"]').name !==
        document.querySelector('#profile-form input[type=radio][value="target-training-v1"]').name
    """)
    page.js(f"document.querySelector('{target} input[name=targets]').value = '7, Bull'")
    for mode, group, field, default in (
        ("catch-40", "#start-catch-40-options", None, None),
        ("highscore", highscore, "rounds", "10"),
        ("checkout-training", checkout, "checkout_start", "170"),
    ):
        page.click(f"#new input[type=radio][value='{mode}-v1']")
        assert page.js(f"!document.querySelector('{group}').hidden")
        if field:
            assert page.js(f"document.querySelector('{group} input[name={field}]').value") == default
        assert page.js("document.querySelector('#team-mode').closest('.team-toggle').hidden")

    page.click("#new input[type=radio][value='target-training-v1']")
    assert page.js(f"document.querySelector('{target} input[name=targets]').value") == "7, Bull"
    page.click("#start-play")
    page.wait("!document.querySelector('#game').hidden")
    assert page.js("document.querySelector('#players .active .checkout').textContent") == "Ziel: 7"


def test_training_previews_hide_unsupported_lineup_and_start_with_selected_options(page, server):
    page.goto(server + "/alt")
    for mode in ("around-the-clock", "bobs-27", "segment-training"):
        button = f"#overview-modes button[data-mode='{mode}-v1']"
        page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{button}\")?.textContent ?? '')")
        page.click(button)
        page.wait(f"!document.querySelector('#start-{mode}-options').hidden")
        assert page.js("document.querySelector('#team-mode').closest('.team-toggle').hidden")
        assert page.js("""document.querySelectorAll('#new select[name^=profile] option[value^="bot:"]').length""") == 0
        if mode != "segment-training":
            page.click("#setup-back")
    page.click("#start-segment-training-options input[type=radio][value='25']")
    page.click("#start-play")
    page.wait("!document.querySelector('#game').hidden")
    assert page.js("document.querySelector('#players .active .checkout').textContent") == "Ziel: Bull"
    assert "Runde 1 von 10" in page.js("document.querySelector('#turn-technical').textContent")


def test_arcade_previews_draw_objects_and_show_dart_effects(page, server):
    page.goto(server + "/alt")
    for mode in ("monster-hunt", "fruit-samurai"):
        button = f"#overview-modes button[data-mode='{mode}-v1']"
        page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{button}\")?.textContent ?? '')")
        page.click(button)
        page.wait(f"!document.querySelector('#start-{mode}-options').hidden")
        assert page.js("document.querySelector('#team-mode').closest('.team-toggle').hidden")
        if mode == "monster-hunt":
            page.click("#start-monster-hunt-options input[type=radio][value=SCHWER]")
            page.click("#setup-back")

    page.click("#start-fruit-samurai-options input[type=radio][value='8']")
    page.click("#start-play")
    config, state = started_match(page, server)
    assert config["rounds"] == 8
    page.wait("!!document.querySelector('#board-host [data-arcade-object=fruit-rest]')")
    assert page.js("document.querySelector('#board-host [data-layer=arcade]').getAttribute('pointer-events')") == "none"
    mid = state["match_id"]
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "arcade-cut", "visit_id": state["current_visit_id"],
        "segment": "S20", "source": "MANUELL", "position": [0.0, 85.0],
    })
    page.wait("!!document.querySelector('#board-host [data-arcade-object=fruit-piece]')")
    assert "Schnitt · +195 Punkte" in page.js("document.querySelector('.slot .slot-m').textContent")
    assert page.js("!!document.querySelector('#board-host [data-dart-id=v0001-d1]')")


def test_monster_preview_draws_target_and_moves_to_the_next_after_a_hit(page, server):
    page.goto(server + "/alt")
    button = "#overview-modes button[data-mode='monster-hunt-v1']"
    page.wait(f"!!document.querySelector(\"{button}\")")
    page.click(button)
    page.wait("!document.querySelector('#start').hidden")
    page.click("#start-monster-hunt-options input[type=radio][value=SCHWER]")
    page.click("#start-play")
    config, state = started_match(page, server)
    assert config["difficulty"] == "SCHWER"
    mid = state["match_id"]
    page.wait("!!document.querySelector('#board-host [data-arcade-object=monster]')")
    target = state["presentation"]["arcade"]["monster"]
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "record_dart", "command_id": "arcade-hit", "visit_id": state["current_visit_id"],
        "segment": "S20", "source": "MANUELL", "position": [target["x"], target["y"]],
    })
    page.wait("document.querySelector('#board-host [data-arcade-object=monster]')?.dataset.index === '2'")
    assert "Kopftreffer" in page.js("document.querySelector('.slot .slot-m').textContent")


def test_bull_choices_keep_separate_radio_selections_on_mode_switch(page, server):
    page.goto(server + "/alt")
    page.wait("!!document.querySelector(\"#overview-modes button[data-mode='around-the-clock-v1']\")")
    page.click("#overview-modes button[data-mode='around-the-clock-v1']")
    clock = "#start-around-the-clock-options input[type=radio]"
    bobs = "#start-bobs-27-options input[type=radio]"
    page.wait(f"!!document.querySelector(\"{clock}[value='0']\")")
    for mode, field, other in (("around-the-clock", clock, bobs), ("bobs-27", bobs, clock)):
        page.click(f"#new input[type=radio][value='{mode}-v1']")
        assert page.js(f"document.querySelector(\"{field}[value='1']\").checked")
        assert page.js(f"document.querySelector(\"{field}[value='1']\").name !== "
                       f"document.querySelector(\"{other}[value='1']\").name")
    page.click(f"{bobs}[value='0']")
    page.click("#new input[type=radio][value='around-the-clock-v1']")
    assert page.js(f"document.querySelector(\"{clock}[value='1']\").checked")
    page.click("#new input[type=radio][value='bobs-27-v1']")
    assert page.js(f"document.querySelector(\"{bobs}[value='0']\").checked")


def test_round_the_world_bull_radio_is_unique_by_mode_and_field(page, server):
    page.goto(server + "/alt")
    world_mode = "#overview-modes button[data-mode='round-the-world-v1']"
    page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{world_mode}\")?.textContent ?? '')")
    page.click(world_mode)
    world = "#start-round-the-world-options input[type=radio]"
    clock = "#start-around-the-clock-options input[type=radio]"
    page.wait(f"!!document.querySelector(\"{world}[value='1']\")")
    assert page.js(f"""
        new Set(["{world}[value='1']", "{clock}[value='1']", "{clock}[value='ANY']"]
          .map(selector => document.querySelector(selector).name)).size
    """) == 3
    page.click(f"{world}[value='0']")
    page.click("#new input[type=radio][value='around-the-clock-v1']")
    assert page.js(f"document.querySelector(\"{clock}[value='1']\").checked")
    page.click("#new input[type=radio][value='round-the-world-v1']")
    assert page.js(f"document.querySelector(\"{world}[value='0']\").checked")
    page.click("#start-play")
    page.wait("!document.querySelector('#game').hidden")
    assert page.js("document.querySelector('#players .active .checkout').textContent") == "Ziel: 1"
    assert "Runde 1 von 20" in page.js("document.querySelector('#turn-technical').textContent")


def test_checkout_previews_share_attempt_option_and_render_hint(page, server):
    page.goto(server + "/alt")
    for mode in ("checkout-121", "random-checkout", "finish-170"):
        button = f"#overview-modes button[data-mode='{mode}-v1']"
        page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{button}\")?.textContent ?? '')")
        page.click(button)
        group = f"#start-{mode}-options"
        page.wait(f"!document.querySelector('{group}').hidden")
        assert page.js(f"document.querySelector('{group} [name=attempts]').value") == "10"
        assert page.js("document.querySelector('#team-mode').closest('.team-toggle').hidden")
        if mode != "finish-170":
            page.js(f"document.querySelector('{group} [name=attempts]').value = '50'")
            page.click("#setup-back")
    page.js("document.querySelector('#start-finish-170-options [name=attempts]').value = '1'")
    page.click("#start-play")
    page.wait("!document.querySelector('#game').hidden")
    assert page.js("document.querySelector('#players .active .checkout').dataset.checkout") == "T20 T20 D25"
    assert "Versuch 1 von 1" in page.js("document.querySelector('#turn-technical').textContent")


def test_cricket_modes_have_unique_radio_buttons_and_keep_round_options(page, server):
    page.goto(server + "/alt")
    standard = "#overview-modes button[data-mode='cricket-standard-v1']"
    page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{standard}\")?.textContent ?? '')")
    page.click(standard)
    modes = ("cricket-standard", "cricket-cut-throat", "cricket-no-score")
    for mode in modes:
        page.click(f"#new input[type=radio][value='{mode}-v1']")
        page.wait(f"!document.querySelector('#start-{mode}-options').hidden")
        assert page.js(f"document.querySelector('#new [name=rules_version]').value") == f"{mode}-v1"
        assert page.js('document.querySelector("#lineup-legend").textContent') == "Spieler (2 bis 16)"
    assert page.js("""
        [...document.querySelectorAll('#new input[type=radio]:checked')]
          .filter(input => input.value.startsWith('cricket-')).length
    """) == 1
    for mode, value in zip(modes[:2], (5, 50)):
        page.click(f"#new input[type=radio][value='{mode}-v1']")
        selector = f"#start-{mode}-options input[name=rounds]"
        assert page.js(f"document.querySelector('{selector}').value") == "20"
        page.js(f"document.querySelector('{selector}').value = '{value}'")
    page.click("#new input[type=radio][value='cricket-standard-v1']")
    assert page.js("document.querySelector('#start-cricket-standard-options input[name=rounds]').value") == "5"
    page.click("#start-play")
    page.wait("document.querySelector('#start-msg').textContent.includes('mindestens 2 Spieler')")
    page.js("document.querySelector('#new').p2.value = 'Ben'")
    page.click("#start-play")
    page.wait("!document.querySelector('#game').hidden")
    page.click_text("#mult button", "Triple")
    page.click_text("#numbers button", "20")
    page.wait("document.querySelector('#players .active .legs').textContent.includes('20: 3')")
    assert page.js("getComputedStyle(document.querySelector('#players .active .legs')).whiteSpace") == "normal"
    assert page.js("document.querySelector('#sum').parentElement.hidden")
    page.click_text("#mult button", "Single")
    page.click_text("#numbers button", "20")
    page.wait("document.querySelector('#players .active .rest').textContent === '20'")
    assert "0 Marks · 20 Punkte" in page.js("document.querySelector('.slot[data-slot=\"1\"] .slot-m').textContent")
    assert "Runde 1 von 5" in page.js("document.querySelector('#turn-technical').textContent")


def test_random_and_hidden_cricket_keep_separate_bull_controls_and_render_hidden_targets(page, server):
    page.goto(server + "/alt")
    random_mode = "#overview-modes button[data-mode='cricket-random-v1']"
    page.wait(f"(t => t.length > 0 && !t.includes('Vorschau'))(document.querySelector(\"{random_mode}\")?.textContent ?? '')")
    page.click(random_mode)
    modes = ("cricket-random", "cricket-hidden", "round-the-world")
    selectors = [f"#start-{mode}-options input[type=radio]" for mode in modes]
    random_bull, hidden_bull, world_bull = selectors
    page.wait(f"!!document.querySelector(\"{random_bull}[value='0']\")")
    assert page.js(f"""
        new Set(["{random_bull}[value='1']", "{hidden_bull}[value='1']", "{world_bull}[value='1']"]
          .map(selector => document.querySelector(selector).name)).size
    """) == 3
    page.click(f"{random_bull}[value='0']")
    page.click("#new input[type=radio][value='cricket-hidden-v1']")
    assert page.js(f"document.querySelector(\"{hidden_bull}[value='1']\").checked")
    page.click("#new input[type=radio][value='cricket-random-v1']")
    assert page.js(f"document.querySelector(\"{random_bull}[value='0']\").checked")
    page.click("#new input[type=radio][value='cricket-hidden-v1']")
    page.js("document.querySelector('#start-cricket-hidden-options [name=target_count]').value = '3'")
    page.js("document.querySelector('#new').p2.value = 'Ben'")
    page.click("#start-play")
    page.wait("!document.querySelector('#game').hidden")
    targets = "document.querySelector('#players .active .legs').textContent.split(' · ').slice(0, 4)"
    assert page.js(targets) == ["?"] * 4
    page.click_text("#mult button", "Single")
    page.click("#bull")
    page.wait(f"{targets}[0] === 'Bull: 1'")
    assert page.js(targets) == ["Bull: 1", "?", "?", "?"]
    assert page.js(
        "document.querySelector('#players .card:not(.active) .legs').textContent.split(' · ').slice(0, 4)"
    ) == ["Bull: 0", "?", "?", "?"]


def test_shutdown_sheet_cancel_then_exit(page, tmp_path):
    proc, base = start_server(tmp_path / "data")
    try:
        page.goto(base + "/alt")
        page.click("#overview-shutdown")
        page.wait("document.querySelector('#shutdown-dialog').open")
        assert "bleibt gespeichert" in page.js("document.querySelector('#shutdown-dialog').textContent")
        page.click("#shutdown-no")
        assert proc.poll() is None
        page.click("#header-menu")
        page.click("#shutdown-open")
        page.click("#shutdown-yes")
        page.wait("!document.querySelector('#stopped').hidden")
        assert "Fenster kann geschlossen werden" in page.js("document.querySelector('#stopped').innerText")
        assert proc.wait(5) == 130
    finally:
        if proc.poll() is None:
            stop(proc)


def test_calibration_explains_units_and_limits(page, server):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      const request = fetch.bind(window);
      window.fetch = (url, init) => url === "/api/live" ? Promise.resolve(Response.json({
        enabled: true, running: true, standby: true,
        calibration: { dir: "simuliert", cameras: {
          S15: { fit_rms_mm: .62, cv_rms_mm: .78, image_rms_mm: .89, rms_px: 4.2 },
        } },
      })) : request(url, init);
    """)
    page.goto(server + "/alt")
    page.wait("document.querySelector('#overview-calibration-status').dataset.tone === 'ok'")
    page.click("#overview-calibration")
    page.wait("document.querySelector('#calibration-quality').innerText.includes('0,6 mm')")
    assert not page.js("document.querySelector('#calibration-explanation').open")
    page.click("#calibration-explanation > summary")
    explanation = page.js("document.querySelector('#calibration-explanation').innerText")
    for text in ("RMS Fit", "RMS Kreuzvalidierung", "RMS Bild", "1,5 mm", "1,8 mm", "Pixel", "0,55–0,68 mm"):
        assert text in explanation


def test_game_menu_service_and_tappable_turn_details(page, server):
    match = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    page.goto(f"{server}/alt?match={match['match_id']}")
    page.wait("document.querySelector('#turn-instruction')?.innerText.includes('Dart 1')")
    assert not page.js("document.querySelector('#turn-instruction').innerText.includes('Aufnahme')")
    assert page.js("document.querySelector('#game-details').hidden")
    assert page.js("document.querySelector('#flags').hidden")
    page.click("#turn-details-toggle")
    assert page.js("document.querySelector('#turn-technical').innerText.includes('Aufnahme 1')")
    page.click("#turn-details-toggle")
    page.click("#header-menu")
    page.wait("document.querySelector('#menu-dialog').open")
    assert page.js("document.querySelector('#report-download').getClientRects().length > 0")
    page.click("#service-open")
    page.wait("!document.querySelector('#game-details').hidden")
    for selector in ("#diagnostics > summary", "#camera-status > summary", "#calibration-status > summary",
                     "#confirm-panel > summary", "#end-test"):
        assert page.js(f"document.querySelector('{selector}').getClientRects().length > 0")
    page.click("#confirm-panel > summary")
    page.click("#confirm-mode")
    page.wait("!document.querySelector('#confirm-body').hidden")
    page.goto(f"{server}/alt?match={match['match_id']}")
    page.wait("""!document.querySelector('#game-details').hidden &&
                 document.querySelector('#confirm-panel').open && document.querySelector('#confirm-mode').checked""")
