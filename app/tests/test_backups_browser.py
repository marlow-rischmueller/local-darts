"""Backup-Anzeige in Edge mit temporärem Server und simulierter Fehlermeldung."""
import pytest

from test_ui_flows import edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


def test_backup_dialog_shows_generation_restore_hint_and_warning(page, server, tmp_path):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      const realFetch = window.fetch;
      window.fetch = (url, ...args) => url === '/api/health'
        ? Promise.resolve(new Response(JSON.stringify({backup_failed: true})))
        : realFetch(url, ...args);
    """)
    page.goto(server)
    page.wait("document.querySelector('#backup-warning')?.hidden === false")
    page.js("document.querySelector('#backups-open').click()")
    page.wait("document.querySelector('#backup-list li')?.textContent.includes('Geprüft')")
    assert page.js("document.querySelector('#backups-dialog').open") is True
    command = page.js("document.querySelector('#backups-dialog code').textContent")
    assert "python -m localdarts.storage.restore" in command
    assert f"--data-dir '{(tmp_path / 'data').resolve()}'" in command
    page.js("document.querySelector('#backups-close').click()")
    assert page.js("document.querySelector('#backups-dialog').open") is False
