"""SYS-03: Schreibfehler führt zu NOT_SAVED, ohne Zustandsänderung und ohne Datenverlust (PK-02, Vertrag 04 §3)."""

from __future__ import annotations

import sqlite3

import pytest

from helpers import config
from localdarts.game import Source
from localdarts.storage import EventStore, GameSession, StorageError
from test_storage_support import attach, count_rows, norm, start_session

ERRORS = [
    pytest.param(StorageError("disk full"), id="StorageError"),
    pytest.param(sqlite3.OperationalError("database or disk is full"), id="sqlite-disk-full"),
]


def _failing(exc):
    def append(self, match_id, events, **_kwargs):
        raise exc

    return append


def _setup(tmp_path, prior_darts: int):
    store = EventStore(tmp_path / "w.db")
    session, driver = start_session(store, config(("A", "B"), match_id="w-1"))
    driver.arm()
    for _ in range(prior_darts):
        driver.play_auto("S20")
    return store, session, driver


@pytest.mark.parametrize("exc", ERRORS)
@pytest.mark.parametrize("prior", [0, 1])
def test_sys03_write_error_gives_not_saved_and_keeps_state(tmp_path, monkeypatch, exc, prior):
    """SYS-03: kein falsches `gespeichert`, Zustand unverändert, write_failed, Events intakt."""
    store, session, driver = _setup(tmp_path, prior)
    before_view = session.state()
    before_events = [norm(e) for e in store.load_events("w-1")]
    before_rows = count_rows(tmp_path / "w.db")
    assert not session.write_failed

    monkeypatch.setattr(EventStore, "append", _failing(exc))
    outcome = driver.record("T20", source=Source.AUTOMATISCH)

    assert outcome.status == "NOT_SAVED"
    assert outcome.status != "ACCEPTED"
    assert session.state() == before_view
    assert session.write_failed is True
    monkeypatch.undo()
    assert [norm(e) for e in store.load_events("w-1")] == before_events
    assert count_rows(tmp_path / "w.db") == before_rows


@pytest.mark.parametrize("source", [Source.AUTOMATISCH, Source.MANUELL])
def test_sys03_follow_up_commands_rejected_while_failed(tmp_path, monkeypatch, source):
    """SYS-03: nach Schreibfehler werden automatische und manuelle Folgekommandos abgewiesen."""
    store, session, driver = _setup(tmp_path, 0)
    monkeypatch.setattr(EventStore, "append", _failing(StorageError("disk full")))
    assert driver.record("T20", source=Source.AUTOMATISCH).status == "NOT_SAVED"
    view = session.state()
    events = [norm(e) for e in store.load_events("w-1")]

    follow_up = driver.record("S5", source=source)

    assert follow_up.status != "ACCEPTED"
    assert session.write_failed is True
    assert session.state() == view
    monkeypatch.undo()
    assert [norm(e) for e in store.load_events("w-1")] == events


def test_sys03_closed_store_gives_not_saved(tmp_path):
    """SYS-03: echter Fehler (Store geschlossen) wird als NOT_SAVED gemeldet, nicht als Erfolg."""
    store, session, driver = _setup(tmp_path, 1)
    before_view = session.state()
    rows = count_rows(tmp_path / "w.db")
    store.close()

    outcome = driver.record("S1", source=Source.AUTOMATISCH)

    assert outcome.status == "NOT_SAVED"
    assert session.state() == before_view
    assert session.write_failed is True
    assert count_rows(tmp_path / "w.db") == rows


def test_sys03_operation_resumes_after_repair(tmp_path, monkeypatch):
    """SYS-03: nach Behebung wieder Betrieb; derselbe Dart wird gespeichert, nicht als DUPLICATE abgetan."""
    store, session, driver = _setup(tmp_path, 1)
    monkeypatch.setattr(EventStore, "append", _failing(StorageError("disk full")))
    command = driver.record_command("T20", source=Source.AUTOMATISCH)
    assert session.handle(command).status == "NOT_SAVED"
    monkeypatch.undo()

    outcomes = []
    for _ in range(2):  # höchstens ein Probelauf vor der eigentlichen Annahme
        outcome = session.handle(command)
        outcomes.append(outcome.status)
        if outcome.status == "ACCEPTED":
            break
    assert "DUPLICATE" not in outcomes
    assert outcomes[-1] == "ACCEPTED", outcomes
    assert session.write_failed is False
    stored = [e for e in store.load_events("w-1") if e.command_id == command.command_id]
    assert len(stored) == 1
    assert len(session.state().darts) == 2


def test_sys03_new_session_after_repair_works(tmp_path, monkeypatch):
    """SYS-03: Neustart (resume) nach Fehler: gespeicherter Bestand intakt, neue Sitzung nimmt Kommandos an."""
    store, session, driver = _setup(tmp_path, 1)
    monkeypatch.setattr(EventStore, "append", _failing(StorageError("disk full")))
    driver.record("T20", source=Source.AUTOMATISCH)
    monkeypatch.undo()
    events = [norm(e) for e in store.load_events("w-1")]

    resumed = GameSession.resume(store, "w-1", 500.0)
    assert not resumed.write_failed
    assert [norm(e) for e in store.load_events("w-1")][: len(events)] == events
    assert len(resumed.state().darts) == 1
    second = attach(resumed, serial=5000)
    assert second.record("S1").status == "ACCEPTED"  # manuell, auch in RECOVERY_PRUEFUNG erlaubt
    assert resumed.write_failed is False

