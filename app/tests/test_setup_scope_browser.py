"""Spieleinstellungen über zwei Serverstarts am selben Browser-Ursprung."""
from contextlib import contextmanager
import threading
import time

import pytest
import uvicorn

from localdarts.server import Settings, create_app
from test_neu_browser import no_errors, open_neu
from test_ui_flows import call, free_port

pytestmark = pytest.mark.browser


@contextmanager
def serve(data, port):
    app = create_app(Settings(data_dir=data, port=port))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error",
                                           timeout_graceful_shutdown=3))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive()


def test_setup_drafts_are_remembered_until_server_restart(page, tmp_path):
    port = free_port()
    cricket = "#/setup/cricket-standard"
    tournament = "#/turnier/neu"
    ready = "!!document.querySelector('[data-setup=cricket-standard]')"
    tour_ready = "!!document.querySelector('[data-turnier=neu]')"
    limit = '[data-act=opt][data-name=rounds]'
    stepper_value = "document.querySelector('#f-rounds').textContent"
    with serve(tmp_path, port) as base:
        anna = call(base, "POST", "/api/profiles", {"name": "Anna"})["profile_id"]
        ben = call(base, "POST", "/api/profiles", {"name": "Ben"})["profile_id"]
        open_neu(page, base, cricket)
        page.wait(ready, "Cricket-Setup", timeout=30)
        assert page.js(stepper_value) == "20"
        assert page.js(f"document.querySelector({limit!r}).textContent") == "Kein Limit"
        page.click(limit)
        assert page.js(f"document.querySelector({limit!r}).getAttribute('aria-pressed')") == "true"
        page.click(limit)
        assert page.js(stepper_value) == "20"
        page.click(limit)
        page.click(".tldr summary")
        assert "Ohne Limit" in page.js("document.querySelector('.tldr .rules').textContent")
        assert "nach  runden" not in page.js("document.querySelector('.tldr .rules').textContent").lower()
        for player in (anna, ben):
            page.click(f'[data-act=add-profile][data-id="{player}"]')
        page.cdp("Page.reload")
        page.wait(ready, "Cricket nach Neuladen")
        assert page.js(f"document.querySelector({limit!r}).getAttribute('aria-pressed')") == "true"
        assert page.js("document.querySelectorAll('[data-act=rm]').length") == 2
        page.click("[data-act=start]")
        page.wait("location.hash.startsWith('#/spiel/') && !!document.querySelector('#g .player')", "Spiel offen")
        mid = page.js("location.hash.split('/')[2]")
        assert call(base, "GET", f"/api/matches/{mid}/config")["rounds"] is None

        page.js(f"location.hash = {tournament!r}")
        page.wait(tour_ready, "Turnierentwurf")
        page.click(f'[data-act=t-add-profile][data-id="{anna}"]')
        page.click("[data-act=t-add-knockout]")
        page.click("[data-act=opt][data-name=start_score][data-val='301']")
        page.cdp("Page.reload")
        page.wait(tour_ready, "Turnierentwurf nach Neuladen")
        assert page.js("document.querySelector('input[name=start_score]').value") == "301"
        assert page.js(f"!document.querySelector('[data-act=t-add-profile][data-id=\"{anna}\"]')")
        page.js(f"location.hash = {cricket!r}")
        page.wait(ready, "Cricket erneut geöffnet")
        assert page.js("document.querySelectorAll('[data-act=rm]').length") == 2

    with serve(tmp_path, port) as base:
        page.js(f"location.hash = {tournament!r}")
        page.wait(tour_ready, "Turnierentwurf nach Serverneustart")
        assert page.js("document.querySelectorAll('[data-phase]').length") == 0
        assert page.js("document.querySelector('#t-problem').textContent") == "Spielphase wählen"
        page.click("[data-act=t-add-knockout]")
        assert page.js("document.querySelector('input[name=start_score]').value") == "501"
        assert page.js(f"!!document.querySelector('[data-act=t-add-profile][data-id=\"{anna}\"]')")
        page.js(f"location.hash = {cricket!r}")
        page.wait(ready, "Cricket nach Serverneustart im offenen Tab")
        assert page.js(stepper_value) == "20"
        assert page.js("document.querySelectorAll('[data-act=rm]').length") == 0
        page.cdp("Page.reload")
        page.wait(ready, "Cricket nach Serverneustart und Neuladen")
        assert page.js(stepper_value) == "20"
        assert page.js("document.querySelectorAll('[data-act=rm]').length") == 0
        assert call(base, "GET", "/api/matches?unfinished=true")["matches"][0]["match_id"] == mid
        no_errors(page)
