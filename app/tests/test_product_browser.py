"""Übersicht und Produktnavigation in Edge."""

from test_ui_flows import call, edge, page, pytestmark, server, start_server, stop  # noqa: F401


def test_overview_opens_setup_and_lists_server_modes(page, server):
    page.goto(server + "/")
    page.wait("!document.querySelector('#overview').hidden")
    assert page.js("document.querySelector('#start').hidden")
    page.wait("document.querySelectorAll('#overview-modes button').length === 2")
    modes = call(server, "GET", "/api/modes")["modes"]
    assert page.js("Array.from(document.querySelectorAll('#overview-modes button'), b => b.dataset.mode)") == [
        mode["rules_version"] for mode in modes
    ]
    page.click("#overview-modes button[data-mode='count-up-v1']")
    page.wait("!document.querySelector('#start').hidden")
    assert page.js("document.querySelector('#new [name=rules_version]').value") == "count-up-v1"
    page.click("#go-home")
    page.wait("!document.querySelector('#overview').hidden")
    page.click("#new-game")
    page.wait("!document.querySelector('#start').hidden")


def test_shutdown_sheet_cancel_then_exit(page, tmp_path):
    proc, base = start_server(tmp_path / "data")
    try:
        page.goto(base + "/")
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
