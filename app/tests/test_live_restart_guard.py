"""P1.4 (I1): LEER eines neu gebundenen Worker-Laufs schließt keinen Durchgang mit aktiven Darts.

Spezifikation: docs/pakete/P1.4-i1-neustart-leer.md. Ein neu gestarteter Worker bildet seine
Leer-Referenz ohne Nutzerbestätigung aus dem aktuellen Bildsatz; steckt ein Dart, meldet er LEER.
Die Bridge setzt deshalb beim ersten Binden eines Laufs an einen Durchgang mit aktiven Darts den
bestehenden Durchgangsschutz (`_reference_visit_guards`). E-78: Der geschützte Durchgang ist bis
„Weiter“/Spielende vollständig manuell; alle automatischen Board- und Dart-Ereignisse werden verworfen.

Fake-Worker und Hilfen aus test_live_bridge (injizierte spawn-Funktion, keine Hardware).
"""
from __future__ import annotations

import pytest

from localdarts.game import (
    BoardState,
    CorrectDart,
    ManualNext,
    OperatingMode,
    RecordDart,
    SetMode,
    Source,
    parse_segment,
)
from localdarts.game.events import EventType
from localdarts.game.commands import ResetDartCorrection
from test_live_bridge import BOOT_ID, Env, changed_binding, wait_for

GUARD_TEXT = "Automatik für diesen Durchgang pausiert"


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


def test_g3_restart_with_may_resume_requires_new_leer_even_after_manual_dart(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    assert env.view().armed and not env.view().darts
    old_context = env.bridge.status()["reference_context_id"]

    _crash_and_restart(env)
    assert not env.view().armed and env.bridge.status()["visit_guard"] is None
    assert env.bridge.status()["reference_context_id"] != old_context
    visit = env.view().current_visit_id
    _new_mark(env, RecordDart("manuell", env.clock(), visit, parse_segment("S20"), Source.MANUELL))
    env.board(1, "BELEGT")
    assert not env.view().armed and env.view().board is BoardState.UNBEKANNT
    env.dart(2, "S5")
    assert _active(env.view()) == [(f"{visit}-d1", "S20")]

    env.board(3, "LEER", evidence="leerbild_neu")
    assert env.view().armed and env.view().current_visit_id == visit
    env.dart(4, "S5")
    assert [code for _, code in _active(env.view())] == ["S20", "S5"]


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


# ------------------------------------------------- Nachbesserung Runde 1 (Review W1/W2)

def test_remove_restore_without_intermediate_leer_keeps_visit_open(env):
    """W1: Entfernen + Wiederherstellen darf den Schutz nicht aufheben."""
    from localdarts.game.commands import RemoveDart, RestoreDart
    _darts_then_occupied(env)
    darts = _active(env.view())
    finalized = len(_finalized(env.session))
    _crash_and_restart(env)
    env.board(1, "LEER")
    _assert_visit_protected(env, darts, finalized)
    _new_mark(env, RemoveDart("rm", 99.0, "v0001-d1", env.view().revision))
    _new_mark(env, RestoreDart("rs", 99.5, "v0001-d1", env.view().revision))
    env.board(2, "LEER")                       # _resend_leer nach neuer Marke
    _assert_visit_protected(env, darts, finalized)


def test_remove_restore_with_intermediate_leer_keeps_visit_manual_and_open(env):
    """W1/E-78: auch ohne aktive Darts bleibt der Durchgang manuell; LEER wird nie weitergegeben."""
    from localdarts.game.commands import RemoveDart, RestoreDart
    _darts_then_occupied(env)
    darts = _active(env.view())
    finalized = len(_finalized(env.session))
    _crash_and_restart(env)
    _new_mark(env, RemoveDart("rm", 99.0, "v0001-d1", env.view().revision))
    discarded = env.counters["discarded"]
    env.board(1, "LEER")                       # keine aktiven Darts: trotzdem verworfen (E-78)
    assert env.view().board is BoardState.UNBEKANNT and not env.view().armed
    assert env.counters["discarded"] == discarded + 1
    _new_mark(env, RestoreDart("rs", 99.5, "v0001-d1", env.view().revision))
    env.board(2, "LEER")
    _assert_visit_protected(env, darts, finalized)


def test_match_switch_rearms_worker_and_keeps_visit_with_darts_open(tmp_path):
    from localdarts.game import ObserveBoard, RecordDart, Source
    from test_live_bridge import cfg
    e = Env(tmp_path)
    try:
        other = e.add_match(cfg("m2"))
        assert other.handle(ObserveBoard("o1", 2.0, BoardState.LEER_VERIFIZIERT)).status == "ACCEPTED"
        assert other.handle(ObserveBoard("o2", 2.5, BoardState.BELEGT_VERIFIZIERT)).status == "ACCEPTED"
        assert other.handle(RecordDart("d1", 3.0, "v0001", parse_segment("T20"), Source.MANUELL)).status == "ACCEPTED"
        e.start()
        e.ready()
        e.board(1, "LEER")
        proc = e.proc
        old_binding = proc.binding()
        before = other.state()
        finalized = len(_finalized(other))
        assert e.bridge.attach("m2") is True
        e.mid = "m2"
        binding = changed_binding(proc, "m2", old_binding)
        assert e.bridge.status()["ready"] is False
        assert GUARD_TEXT in e.bridge.status()["visit_guard"]
        e.line({"type": "status", "ready": True, "binding": binding})
        stale = e.counters["stale"]
        e.board(2, "LEER", binding=old_binding)
        e.dart(3, binding=old_binding)
        assert e.counters["stale"] == stale + 2

        discarded = e.counters["discarded"]
        e.board(4, "UNBEKANNT", binding=binding, evidence="leerbild_bestaetigen")
        e.board(5, "LEER", binding=binding)
        e.dart(6, "S5", binding=binding)
        assert e.counters["discarded"] == discarded + 3
        _assert_visit_protected(e, _active(before), finalized)
        assert other.state() == before and not _finalized(other)

        _new_mark(e, ManualNext("weiter-nach-rearm", e.clock(), before.current_visit_id))
        assert e.bridge.status()["visit_guard"] is None
        assert e.view().current_visit_id != before.current_visit_id and not e.view().armed
        e.board(7, "UNBEKANNT", evidence="leerbild_bestaetigen")
        assert not e.view().armed and e.bridge.status()["board_evidence"] == "leerbild_bestaetigen"
        e.board(8, "LEER", evidence="leerbild_neu")
        assert e.view().armed
        assert len(e.spawner.calls) == 1 and e.spawner.procs == [proc]
        assert proc.stops() == 0 and proc.poll() is None
    finally:
        e.close()


def test_third_dart_after_restart_is_discarded_and_guard_notice_is_visible(env):
    """W2/E-78: Zustand sichtbar; automatischer Dart in der Bridge verworfen; nach „Weiter“ Hinweis weg."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    env.board(3, "BELEGT")
    env.dart(4, "S5")
    assert env.bridge.status()["visit_guard"] is None
    _crash_and_restart(env)
    notice = env.bridge.status()["visit_guard"]
    assert notice and GUARD_TEXT in notice and "Weiter" in notice
    env.board(1, "LEER")
    rejected, discarded = env.counters["rejected"], env.counters["discarded"]
    env.dart(2, "S1")                          # E-78: gar nicht erst an das Spiel weitergegeben
    env.board(3, "LEER")
    view = env.view()
    assert view.current_visit_id == "v0001"
    assert [c for _, c in _active(view)] == ["T20", "S5"]
    assert env.counters["rejected"] == rejected
    assert env.counters["discarded"] == discarded + 2
    # HW3/H3: geschützte Aufnahme ist nur manuell (visit_guard nennt das); der Bridge-Hinweis verlangt kein
    # Nachtragen, weil ein nach Neustart gemeldeter Dart meist der schon gebuchte, steckende ist.
    assert env.bridge.status()["notice"] == "dart_ignoriert"
    assert env.bridge.status()["visit_guard"] == notice

    assert env.session.handle(ManualNext("weiter-1", 99.0, "v0001")).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
    assert env.bridge.status()["visit_guard"] is None


def test_restart_without_active_darts_shows_no_guard_notice(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    _crash_and_restart(env)
    assert env.bridge.status()["visit_guard"] is None


# ------------------------------------------------- E-78: geschützter Durchgang = nur manuell


def _codes(view, visit_id) -> list:
    return [d.raw_segment.code for d in view.darts if d.visit_id == visit_id and not d.removed]


def _manual_then_weiter_then_normal(e: Env, visit_id: str, seq: int) -> None:
    """Nutzer trägt den Rest manuell ein und drückt „Weiter“; danach Automatik für den nächsten Spieler."""
    from localdarts.game import RecordDart, Source
    player = e.view().current_player
    assert e.session.handle(RecordDart("manual-1", 98.0, visit_id, parse_segment("S7"),
                                       Source.MANUELL)).status == "ACCEPTED"
    assert e.session.handle(ManualNext("weiter-e78", 99.0, visit_id)).status == "ACCEPTED"
    e.bridge.notify_changed(e.mid)
    following = e.view().current_visit_id
    assert following != visit_id
    wait_for(lambda: e.proc.resets()[-1:] == [following], what="Reset nach Weiter")
    assert e.bridge.status()["visit_guard"] is None
    next_player = e.view().current_player
    assert next_player != player
    finalized = len(_finalized(e.session))
    e.board(seq, "LEER")                       # schärft den neuen Durchgang
    assert e.view().armed
    e.dart(seq + 1, "S19")
    e.board(seq + 2, "BELEGT")
    e.board(seq + 3, "LEER")                   # reguläre Entnahme schließt
    view = e.view()
    assert [(d.raw_segment.code, d.player) for d in view.darts if d.visit_id == following] == [("S19", next_player)]
    assert view.current_visit_id not in (visit_id, following)
    assert len(_finalized(e.session)) == finalized + 1


def test_e78_restart_remove_all_automatic_events_never_book_into_guarded_visit(env):
    """Review B1/H: nach Neustart und Entfernen aller Darts darf die Automatik den Durchgang nicht
    wieder schärfen; sonst landen Darts des nächsten Spielers im alten Durchgang."""
    from localdarts.game.commands import RemoveDart
    _darts_then_occupied(env)
    finalized = len(_finalized(env.session))
    _crash_and_restart(env)
    _new_mark(env, RemoveDart("rm", 99.0, "v0001-d1", env.view().revision))
    discarded = env.counters["discarded"]
    env.board(1, "LEER")
    env.dart(2, "S1")
    env.board(3, "BELEGT")
    env.board(4, "LEER")
    env.dart(5, "S19")                         # nächster Spieler wirft bereits
    env.dart(6, "S18")
    view = env.view()
    assert view.current_visit_id == "v0001" and _codes(view, "v0001") == []
    assert len(_finalized(env.session)) == finalized
    assert not any(d.source.name == "AUTOMATISCH" and d.dart_id != "v0001-d1" for d in view.darts)
    assert env.counters["discarded"] == discarded + 6
    assert GUARD_TEXT in (env.bridge.status()["visit_guard"] or "")
    _manual_then_weiter_then_normal(env, "v0001", 7)


def test_e78_restart_then_recapture_keeps_guard_visible_and_manual(env):
    """Review W3/C: Leerbild-Neuaufnahme während eines Neustart-Schutzes lässt den Hinweis sichtbar."""
    from test_reference_recapture import succeed
    _darts_then_occupied(env)
    _crash_and_restart(env)
    assert GUARD_TEXT in env.bridge.status()["visit_guard"]
    succeed(env)
    env.board(1, "LEER", evidence="leerbild_neu")
    env.dart(2, "S1")
    view = env.view()
    assert view.current_visit_id == "v0001" and _codes(view, "v0001") == ["T20"]
    assert GUARD_TEXT in env.bridge.status()["visit_guard"]
    _manual_then_weiter_then_normal(env, "v0001", 3)
