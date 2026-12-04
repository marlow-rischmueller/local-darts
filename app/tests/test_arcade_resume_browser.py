"""Ergebniskorrektur in der TV-Ansicht nach einem Serverneustart."""

import pytest

from test_a2_arcade_browser import advance, create, portrait
from test_bingo_golf_browser import record
from test_neu_browser import no_errors
from test_ui_flows import edge, page, start_server, stop  # noqa: F401


@pytest.mark.browser
def test_result_correction_is_only_offered_while_the_session_exists(page, tmp_path):
    data = tmp_path / "arcade-restart"
    process, base = start_server(data)
    try:
        mid = create(base, "treasure-hunt-v1", "schatz-beispiel", ["Anna"])
        record(base, mid, "T13")
        for _ in range(10):
            advance(base, mid)
        portrait(page, base, f"sieg/{mid}")
        page.wait("!!document.querySelector('#result-correction summary')", "Ergebniskorrektur verfügbar")
    finally:
        stop(process)

    process, base = start_server(data)
    try:
        page.goto(f"{base}/#/sieg/{mid}")
        page.wait("document.querySelector('#wn')?.textContent === 'Anna'", "Gespeichertes Ergebnis")
        assert page.js("document.querySelector('#result-correction') === null")
        no_errors(page)
    finally:
        stop(process)
