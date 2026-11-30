"""F3.9: Bot-Stufe im Startformular und Kennzeichnung im Spiel."""
import pytest

from test_profiles_browser import open_start, set_field, started_config
from test_ui_flows import edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


def test_start_form_adds_bot_with_level_and_remembers_it(page, server):
    open_start(page, server)
    assert page.js("document.querySelector('[name=profile2] optgroup[label=\"Bot hinzufügen\"]') !== null")
    set_field(page, "[name=profile2]", "bot:40")
    assert page.js("document.querySelector('[name=p2]').hidden")
    page.click("#start-play")
    config = started_config(page, server)
    assert config["players"] == ["Spieler 1", "Bot 40"]
    assert config["bots"]["Bot 40"]["level"] == 40
    page.wait("document.querySelector('#players .card:nth-child(2) .bot-level')?.textContent === 'Bot 40'")

    page.click("#go-home")
    page.click("#new-game")
    page.wait("document.getElementById('start-last').getClientRects().length && !document.getElementById('start-last').disabled")
    page.click("#start-last")
    page.wait("document.getElementById('replace-confirm').open")
    page.click("#replace-confirm-yes")
    new_config = started_config(page, server)
    assert new_config["match_id"] != config["match_id"]
    assert new_config["bots"]["Bot 40"]["level"] == 40
    assert new_config["bots"]["Bot 40"]["seed"] != config["bots"]["Bot 40"]["seed"]
