"""SYS-01 und SYS-02: harter Prozessabbruch (Subprozess), PK-02, Vertrag 04 §2/§3."""

from __future__ import annotations

import pytest

from helpers import event_type
from localdarts.game import MatchStatus, VisitPhase
from localdarts.storage import EventStore, GameSession
from test_storage_support import run_probe, types_of

EXIT_CODES = {
    "visit_skip_append": 77,
    "visit_after_append": 78,
    "visit_before_commit": 79,
    "visit_between_inserts": 80,
}
FAULTS = list(EXIT_CODES)


@pytest.mark.parametrize("how", ["os_exit", "kill"])
def test_sys01_confirmed_dart_survives_hard_exit(tmp_path, how):
    """SYS-01 / DATA-BASE-001: bestätigter Dart 1 überlebt harten Abbruch, genau einmal, Visit vorläufig."""
    db = tmp_path / "crash.db"
    if how == "os_exit":
        lines, code, err = run_probe(db, "dart_exit")
        assert code == 9, err
    else:
        lines, _, err = run_probe(db, "dart_wait", kill_after_ack=True)
    ack = lines["ACK"]

    store = EventStore(db)
    try:
        events = store.load_events("probe-match")
        darts = [e for e in events if event_type(e) == "DART_RECORDED"]
        assert len(darts) == 1
        assert darts[0].command_id == ack["command_id"]
        assert darts[0].seq == ack["seq"]
        assert [e.seq for e in events] == list(range(events[0].seq, events[0].seq + len(events)))
        view = store.load_match("probe-match").state()
        assert [d.dart_id for d in view.darts] == [ack["dart_id"]]
        assert view.revision == ack["revision"]
        assert view.phase not in (VisitPhase.FINAL, VisitPhase.HISTORISCH_KONFLIKT)
        assert view.status is MatchStatus.LAEUFT
    finally:
        store.close()


def test_sys01_resume_after_kill_shows_same_dart_once(tmp_path):
    """SYS-01: resume nach hartem Abbruch zeigt denselben Dart (gleiche Dart-ID) einmal."""
    db = tmp_path / "crash.db"
    lines, _, err = run_probe(db, "dart_wait", kill_after_ack=True)
    ack = lines["ACK"]
    store = EventStore(db)
    try:
        session = GameSession.resume(store, "probe-match", 5000.0)
        assert [d.dart_id for d in session.state().darts] == [ack["dart_id"]]
        assert types_of(store.load_events("probe-match")).count("DART_RECORDED") == 1
    finally:
        store.close()


CLOSE_CASES = [(f, c) for f in FAULTS for c in ("next", "takeout") if f != "visit_between_inserts" or c == "takeout"]


@pytest.mark.parametrize(("fault", "closer"), CLOSE_CASES)
def test_sys02_visit_close_is_all_or_nothing(tmp_path, fault, closer):
    """SYS-02: Abbruch beim Visit-Abschluss: entweder unverändert oder genau ein atomarer Übergang."""
    db = tmp_path / "visit.db"
    lines, code, err = run_probe(db, fault, closer)
    assert "PRE" in lines, err
    assert code == EXIT_CODES[fault], f"Absturzstelle nicht erreicht: Exitcode {code} {err}"
    assert "DONE" not in lines, "Visit wurde regulaer abgeschlossen, kein Abbruch"
    pre = lines["PRE"]

    store = EventStore(db)
    try:
        events = store.load_events("probe-match")
        view = store.load_match("probe-match").state()
        finalized = types_of(events).count("VISIT_FINALIZED")
        assert finalized in (0, 1)
        darts = [d.dart_id for d in view.darts]
        assert darts == pre["dart_ids"], "kein Dart darf verloren gehen oder doppelt sein"
        assert len(darts) == 3

        if finalized == 0:
            assert view.revision == pre["revision"]
            assert view.current_player == pre["current_player"] == "A"
            assert view.current_visit_id == pre["visit_id"]
            assert view.phase not in (VisitPhase.FINAL, VisitPhase.HISTORISCH_KONFLIKT)
        else:
            assert view.revision == pre["revision"] + 1
            assert view.current_player == "B"
            assert view.current_visit_id != pre["visit_id"]
            assert view.scores["A"] == 501 - 60 - 20 - 1
            assert view.scores["B"] == 501
            assert {d.visit_id for d in view.darts} == {pre["visit_id"]}
    finally:
        store.close()


@pytest.mark.parametrize("fault", FAULTS)
def test_sys02_resume_after_abort_works(tmp_path, fault):
    """SYS-02: Nach dem Abbruch lässt sich resume ausführen, Spiel läuft, kein Schreibfehlerzustand."""
    db = tmp_path / "visit.db"
    closer = "takeout" if fault == "visit_between_inserts" else "next"
    lines, code, err = run_probe(db, fault, closer)
    assert "PRE" in lines, err
    assert code == EXIT_CODES[fault], err
    assert "DONE" not in lines
    store = EventStore(db)
    try:
        session = GameSession.resume(store, "probe-match", 9000.0)
        assert session.state().status is MatchStatus.LAEUFT
        assert not session.write_failed
    finally:
        store.close()
