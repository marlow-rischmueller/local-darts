"""P1.4 (I1): LEER eines neu gebundenen Worker-Laufs schließt keinen Durchgang mit aktiven Darts.

Spezifikation: docs/pakete/P1.4-i1-neustart-leer.md. Ein neu gestarteter Worker bildet seine
Leer-Referenz ohne Nutzerbestätigung aus dem aktuellen Bildsatz; steckt ein Dart, meldet er LEER.
Die Bridge setzt deshalb beim ersten Binden eines Laufs an einen Durchgang mit aktiven Darts den
bestehenden Durchgangsschutz (`_reference_visit_guards`). LEER bleibt bis „Weiter“ wirkungslos.

Fake-Worker und Hilfen aus test_live_bridge (injizierte spawn-Funktion, keine Hardware).
"""
from __future__ import annotations

import pytest

from localdarts.game import (
    BoardState,
    CorrectDart,
    ManualNext,
    OperatingMode,
    SetMode,
    parse_segment,
)
from localdarts.game.events import EventType
from localdarts.game.commands import ResetDartCorrection
from test_live_bridge import BOOT_ID, Env, wait_for


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()


def _finalized(session) -> list:
    return [e for e in session.events if e.type is EventType.VISIT_FINALIZED]


def _active(view) -> list:
    return [(d.dart_id, d.raw_segment.code) for d in view.darts
            if d.visit_id == view.current_visit_id and not d.removed]


def _crash_and_restart(e: Env) -> None:
    runs = len(e.spawner.procs)
    e.proc.end(1)
    wait_for(lambda: e.bridge.status()["running"] is False, what="Ausfall erkannt")
    wait_for(lambda: e.view().board is BoardState.UNBEKANNT, what="UNBEKANNT nach Ausfall")
    e.gate.release()
    wait_for(lambda: len(e.spawner.procs) == runs + 1, what="Neustart")
    e.proc.binding()  # neuer Lauf ist an den aktuellen Durchgang gebunden
    e.ready()


def _new_mark(e: Env, command) -> None:
    """Manuelle Korrektur im UI: neue Revision -> neue Marke beim Worker (bind)."""
    before = e.proc.binding()
    assert e.session.handle(command).status == "ACCEPTED"
    e.bridge.notify_changed(e.mid)
    wait_for(lambda: e.proc.binding() > before, what="neue Marke nach Korrektur")


def _darts_then_occupied(e: Env) -> None:
    e.start()
    e.ready()
    e.board(1, "LEER")
    e.dart(2, "T20")
    e.board(3, "BELEGT")
    view = e.view()
    assert view.current_visit_id == "v0001" and _active(view) == [("v0001-d1", "T20")]


def _assert_visit_protected(e: Env, darts, finalized_before: int) -> None:
    view = e.view()
    assert view.current_visit_id == "v0001", "Durchgang darf nicht geschlossen werden"
    assert _active(view) == darts
    assert view.board is not BoardState.LEER_VERIFIZIERT
    assert len(_finalized(e.session)) == finalized_before


def test_restart_with_darts_leer_keeps_visit_open_also_after_new_mark(env):
    _darts_then_occupied(env)
    darts = _active(env.view())
    finalized = len(_finalized(env.session))
    _crash_and_restart(env)

    env.board(1, "LEER")                       # Marke 1 des neuen Laufs
    _assert_visit_protected(env, darts, finalized)

    revision = env.view().revision
    _new_mark(env, CorrectDart("cor-1", 99.0, "v0001-d1", parse_segment("S20"), revision))
    env.board(2, "LEER")                       # erneut nach neuer Marke (_resend_leer)
    _assert_visit_protected(env, [("v0001-d1", "T20")], finalized)

    _new_mark(env, ResetDartCorrection("cor-2", 99.5, "v0001-d1", env.view().revision))
    env.board(3, "LEER")
    _assert_visit_protected(env, darts, finalized)
    assert env.counters["discarded"] >= 3


def test_after_weiter_the_next_visit_runs_normally(env):
    _darts_then_occupied(env)
    _crash_and_restart(env)
    env.board(1, "LEER")
    assert env.view().current_visit_id == "v0001"

    assert env.session.handle(ManualNext("weiter-1", 99.0, "v0001")).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
    finalized = len(_finalized(env.session))

    env.board(2, "LEER")                       # schärft den neuen Durchgang
    assert env.view().board is BoardState.LEER_VERIFIZIERT and env.view().armed
    env.dart(3, "S5")
    env.board(4, "BELEGT")
    env.board(5, "LEER")                       # reguläre Entnahme schließt
    view = env.view()
    assert view.current_visit_id == "v0003"
    assert len(_finalized(env.session)) == finalized + 1
    assert [d.raw_segment.code for d in view.darts if d.visit_id == "v0002"] == ["S5"]


def test_restart_without_active_darts_leer_arms_as_before(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    env.board(3, "BELEGT")
    env.board(4, "LEER")                       # Durchgang 1 regulär geschlossen
    assert env.view().current_visit_id == "v0002" and not _active(env.view())
    _crash_and_restart(env)

    env.board(1, "LEER")                       # heutiges Verhalten: LEER schärft
    view = env.view()
    assert view.board is BoardState.LEER_VERIFIZIERT and view.armed
    env.dart(2, "S1")
    assert _active(env.view()) == [("v0002-d1", "S1")]


def test_server_restart_and_resume_with_darts_keeps_visit_open(tmp_path):
    first = Env(tmp_path, boot_id="boot-a")
    try:
        _darts_then_occupied(first)
        darts = _active(first.view())
        first.proc.end(1)                       # Server/Worker fallen aus
        wait_for(lambda: first.waits, what="erster Server ausgefallen")
    finally:
        first.close()

    second = Env(tmp_path, boot_id="boot-b", resume=True)
    try:
        finalized = len(_finalized(second.session))
        second.start()                          # Server-Start: Worker läuft, dann Fortsetzen (attach)
        assert second.session.handle(
            SetMode("manual-resume", 99, OperatingMode.AUTOMATIK_FREI)).status == "ACCEPTED"
        second.bridge.notify_changed(second.mid)
        second.ready()
        second.board(1, "LEER")
        _assert_visit_protected(second, darts, finalized)

        revision = second.view().revision
        _new_mark(second, CorrectDart("cor-1", 99.0, "v0001-d1", parse_segment("S20"), revision))
        second.board(2, "LEER")
        _assert_visit_protected(second, [("v0001-d1", "T20")], finalized)

        assert second.session.handle(ManualNext("weiter-1", 99.5, "v0001")).status == "ACCEPTED"
        second.bridge.notify_changed(second.mid)
        wait_for(lambda: second.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
        second.board(3, "LEER")
        assert second.view().board is BoardState.LEER_VERIFIZIERT and second.view().armed
    finally:
        second.close()


def test_resume_into_worker_started_before_attach_keeps_visit_open(tmp_path):
    """Serverstart startet den Worker ohne Spiel; erst „Fortsetzen“ bindet den Lauf."""
    first = Env(tmp_path)
    try:
        _darts_then_occupied(first)
        darts = _active(first.view())
    finally:
        first.close()

    second = Env(tmp_path, boot_id="boot-b", resume=True)
    try:
        assert second.session.handle(
            SetMode("manual-resume", 99, OperatingMode.AUTOMATIK_FREI)).status == "ACCEPTED"
        second.start(attach=False)
        second.ready()                          # Lauf bereit, noch ohne Spiel
        assert second.bridge.attach(second.mid) is True
        second.proc.binding()
        second.board(1, "LEER")
        _assert_visit_protected(second, darts, 0)
    finally:
        second.close()


def test_reattach_same_run_keeps_existing_behaviour(env):
    """Ohne neuen Lauf (gleicher Worker, gleiche Referenz) kein zusätzlicher Schutz."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    env.board(3, "BELEGT")
    assert env.bridge.attach(env.mid) is True   # gleiches Spiel: kein Neustart
    assert len(env.spawner.procs) == 1
    env.board(4, "LEER")                        # reguläre Entnahme gegen die Ausgangsreferenz
    assert env.view().current_visit_id == "v0002"
    assert env.live_ids()[0].startswith(f"live:{BOOT_ID}:1:")
