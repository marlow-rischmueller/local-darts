"""PK-02 GameSession: Replay nach Laden, resume, DUPLICATE nach Neustart (SYS-01, SYS-02, Vertrag 04 §2/§3)."""

from __future__ import annotations

import pytest

from helpers import config, event_type, rich_config, rich_scenario
from localdarts.game import Match, MatchStatus, OperatingMode, Source, VisitPhase
from localdarts.storage import EventStore, GameSession
from test_storage_support import (
    attach,
    collect_events,
    norm,
    start_session,
    types_of,
)


def _correction(d):
    d.arm()
    d.play_auto("T20", position=(1.0, 2.0))
    dart = d.play_auto("S5")
    d.correct(dart.dart_id, "S20")


def _bust(d):
    d.reach_rest(40)
    d.play("T20")


def _checkout(d):
    d.reach_rest(40)
    d.play("D20")
    d.advance()


def _final_visit(d):
    d.throws("S1", "S1", "S1")
    d.advance()


def _conflict(d):
    finish = d.win_leg("A")
    d.arm()
    d.play_auto("S20")
    d.correct(finish[-1].dart_id, "S20")


SOLO = config(("A",), match_id="sc-solo")
DUO = config(("A", "B"), match_id="sc-duo")
BEST_OF = config(("A", "B"), match_id="sc-bo", legs_to_win_set=2)

SCENARIOS = [
    pytest.param(DUO, _correction, id="correction"),
    pytest.param(SOLO, _bust, id="bust"),
    pytest.param(SOLO, _checkout, id="checkout"),
    pytest.param(DUO, _final_visit, id="final-visit"),
    pytest.param(BEST_OF, _conflict, id="historical-conflict"),
    pytest.param(rich_config(), rich_scenario, id="rich"),
]


@pytest.mark.parametrize("cfg, scenario", SCENARIOS)
def test_pk02_replay_after_load_equals_live_state(tmp_path, cfg, scenario):
    """SYS-01 / DATA-BASE-001: Replay der gespeicherten Events (auch nach Neuöffnen) gleicht dem Live-Zustand."""
    db = tmp_path / "replay.db"
    store = EventStore(db)
    session, driver = start_session(store, cfg)
    collected = collect_events(driver)
    scenario(driver)
    live = session.state()
    match_id = cfg.match_id

    assert store.load_match(match_id).state() == live
    store.close()

    reopened = EventStore(db)
    try:
        stored = reopened.load_events(match_id)
        assert Match.replay(stored).state() == live
        assert reopened.load_match(match_id).state() == live
        tail = [norm(e) for e in stored][-len(collected) :]
        assert tail == [norm(e) for e in collected], "gespeichert ist genau, was die Sitzung gemeldet hat"
        assert [e.seq for e in stored] == list(range(stored[0].seq, stored[0].seq + len(stored)))
    finally:
        reopened.close()


def test_pk02_scenarios_cover_their_topic(tmp_path):
    """DATA-BASE-001: die Szenarien erreichen wirklich Bust, Checkout/Ende und historischen Konflikt."""
    seen = {}
    for name, cfg, scenario in (
        ("bust", SOLO, _bust),
        ("checkout", SOLO, _checkout),
        ("conflict", BEST_OF, _conflict),
    ):
        store = EventStore(tmp_path / f"{name}.db")
        session, driver = start_session(store, cfg)
        scenario(driver)
        seen[name] = session.state()
        store.close()
    assert any(dart.bust for dart in seen["bust"].darts)
    assert seen["checkout"].status is MatchStatus.BEENDET
    assert seen["conflict"].status is MatchStatus.HISTORISCH_KONFLIKT


def test_pk02_events_use_command_time_not_clock(tmp_path):
    """Zeitangaben stammen aus dem Kommando: start- und resume-`at` landen unverändert im Log."""
    db = tmp_path / "time.db"
    store = EventStore(db)
    GameSession.start(store, config(match_id="t-1"), 123.25)
    assert store.load_events("t-1")[0].at == 123.25
    GameSession.resume(store, "t-1", 98765.5)
    assert store.load_events("t-1")[-1].at == 98765.5
    store.close()


def test_pk02_resume_sets_recovery_mode_and_keeps_provisional_darts(tmp_path):
    """SYS-01: resume setzt RECOVERY_PRUEFUNG, Automatik nicht scharf, vorläufige Darts bleiben sichtbar."""
    db = tmp_path / "resume.db"
    cfg = config(("A", "B"), match_id="r-1")
    store = EventStore(db)
    session, driver = start_session(store, cfg)
    driver.arm()
    driver.play_auto("T20", position=(1.0, 2.0))
    driver.play_auto("S5", uncertain=True)
    before = session.state()
    assert before.armed
    store.close()

    reopened = EventStore(db)
    try:
        resumed = GameSession.resume(reopened, "r-1", 777.5)
        view = resumed.state()
        assert view.mode is OperatingMode.RECOVERY_PRUEFUNG
        assert view.armed is False
        assert view.darts == before.darts
        assert view.scores == before.scores
        assert view.current_visit_id == before.current_visit_id
        assert view.phase == before.phase
        assert view.phase not in (VisitPhase.FINAL, VisitPhase.HISTORISCH_KONFLIKT)
        assert view.status is MatchStatus.LAEUFT
        assert view.revision == before.revision + 1, "Moduswechsel ist ein reguläres SetMode-Kommando"
        stored = reopened.load_events("r-1")
        assert event_type(stored[-1]) == "MODE_CHANGED"
        assert types_of(stored).count("DART_RECORDED") == 2
        assert Match.replay(stored).state() == view
        assert not resumed.write_failed
    finally:
        reopened.close()


def test_pk02_duplicate_command_after_restart_stays_duplicate(tmp_path):
    """SYS-01 / Vertrag 04 §2: gleiche command_id nach Neustart ergibt DUPLICATE, kein zweiter Dart."""
    db = tmp_path / "dup.db"
    cfg = config(("A", "B"), match_id="d-1")
    store = EventStore(db)
    session, driver = start_session(store, cfg)
    driver.arm()
    command = driver.record_command("T20", source=Source.AUTOMATISCH)
    assert session.handle(command).status == "ACCEPTED"
    store.close()

    reopened = EventStore(db)
    try:
        resumed = GameSession.resume(reopened, "d-1", 50.0)
        before = resumed.state()
        outcome = resumed.handle(command)
        after = resumed.state()
        assert outcome.status == "DUPLICATE"
        assert after.darts == before.darts and len(after.darts) == 1
        assert after.revision == before.revision
        assert all(event_type(e) == "COMMAND_REJECTED" for e in outcome.events)
        stored = reopened.load_events("d-1")
        assert types_of(stored).count("DART_RECORDED") == 1
        assert Match.replay(stored).state() == after
    finally:
        reopened.close()


def test_pk02_rejected_audit_event_is_stored_like_others(tmp_path):
    """Audit-Events werden wie andere Events gespeichert (Schnittstelle PK-02, Regel DUPLICATE/Audit)."""
    db = tmp_path / "audit.db"
    store = EventStore(db)
    session, driver = start_session(store, config(("A", "B"), match_id="a-1"))
    driver.arm()
    stale = driver.view.current_visit_id
    driver.play_auto("S1")
    driver.next_player()
    before = len(store.load_events("a-1"))
    outcome = driver.auto("S20", visit_id=stale)
    assert outcome.status == "REJECTED"
    stored = store.load_events("a-1")
    assert len(stored) == before + len(outcome.events)
    assert [norm(e) for e in stored[before:]] == [norm(e) for e in outcome.events]
    assert all(event_type(e) == "COMMAND_REJECTED" for e in stored[before:])
    assert session.state().revision == Match.replay(stored).state().revision
    store.close()


def test_pk02_new_session_commands_do_not_collide_with_old_ids(tmp_path):
    """SYS-01: nach resume angenommene Kommandos landen hinter dem alten Log mit fortlaufender seq."""
    db = tmp_path / "cont.db"
    store = EventStore(db)
    session, driver = start_session(store, config(("A", "B"), match_id="c-1"))
    driver.arm()
    driver.play_auto("T20")
    old = [norm(e) for e in store.load_events("c-1")]
    store.close()

    reopened = EventStore(db)
    try:
        resumed = GameSession.resume(reopened, "c-1", 10.0)
        second = attach(resumed, serial=2000)
        assert second.record("S5").status == "ACCEPTED"
        stored = reopened.load_events("c-1")
        assert [norm(e) for e in stored][: len(old)] == old
        assert [e.seq for e in stored] == list(range(stored[0].seq, stored[0].seq + len(stored)))
        assert Match.replay(stored).state() == resumed.state()
    finally:
        reopened.close()
