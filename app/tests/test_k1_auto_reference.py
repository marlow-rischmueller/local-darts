"""K1 (E-136): automatische Leer-Referenz – Bridge-Seite. SIMULIERT (Fake-Worker, keine Hardware).

- Der Worker meldet den Referenzzustand dauerhaft im `status` (`reference`); `/api/live` zeigt ihn als
  `reference` und als Klartext `reference_hint`, solange die Referenz unbestätigt ist (nicht nur einmal je Bindung).
- `dart_discarded` (Dart wegen unbestätigter Referenz verworfen) erzeugt immer `notice: "dart_verworfen"`.
- Automatische Übernahme (`reference_recapture` mit `request_id` `auto-…`): im geschützten Neustart-Durchgang
  (P1.4/E-78) schließt das folgende LEER den Durchgang nicht; Darts bleiben gezählt, nichts doppelt.
  Beim Spielstart ohne Darts schärft das LEER den Durchgang wie bisher.
"""
from __future__ import annotations

import pytest

from localdarts.game import BoardState, ManualNext
from test_live_bridge import Env, wait_for
from test_live_restart_guard import GUARD_TEXT, _active, _crash_and_restart, _darts_then_occupied, _finalized

RESTART_TEXT = "Erkennung neu gestartet – bitte Darts ziehen; bisherige Darts bleiben gezählt."
OBJECT = {"confirmed": False, "cause": "objekt", "message": "Objekt erkannt (Kamera S20) – bitte entfernen."}
SETTLING = {"confirmed": False, "cause": "einregeln", "message": "Kameras regeln ein – Leerbild folgt automatisch."}


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()


def status(e: Env, reference):
    e.line({"type": "status", "ready": True, "reason": "", "cameras": {}, "calibration": "ok",
            "binding": e.binding(), "reference": reference})


def auto_success(e: Env, number=1):
    e.line({"type": "reference_recapture", "request_id": f"auto-{number}", "binding": e.binding(),
            "state": "succeeded", "message": "Leerbild übernommen und gesichert.", "at": 1.0})


def test_b5_restart_with_darts_shows_persistent_hint_reports_discards_and_never_closes_visit(env):
    _darts_then_occupied(env)
    darts = _active(env.view())
    finalized = len(_finalized(env.session))
    _crash_and_restart(env)
    assert GUARD_TEXT in env.bridge.status()["visit_guard"]

    status(env, OBJECT)
    live = env.bridge.status()
    assert live["reference"] == OBJECT
    assert live["reference_hint"].startswith(RESTART_TEXT), live["reference_hint"]
    # Hinweis bleibt über weitere Statuszeilen und Bindungen sichtbar (nicht nur einmal je Bindung).
    env.board(1, "UNBEKANNT", evidence="leerbild_bestaetigen")
    status(env, OBJECT)
    assert env.bridge.status()["reference_hint"].startswith(RESTART_TEXT)

    discarded = env.counters["discarded"]
    env.line({"type": "dart_discarded", "binding": env.binding(), "reason": "leerbild_unbestaetigt"})
    assert env.bridge.status()["notice"] == "dart_verworfen"
    assert env.counters["discarded"] == discarded + 1
    assert env.counters["ignored_unknown"] == 0

    # Darts gezogen, Veto frei: automatische Übernahme. LEER darf den Durchgang nicht als Entnahme schließen.
    auto_success(env)
    env.board(2, "LEER", evidence="leerbild_neu")
    status(env, {"confirmed": True})
    view = env.view()
    assert view.current_visit_id == "v0001" and _active(view) == darts
    assert view.board is not BoardState.LEER_VERIFIZIERT and not view.armed
    assert len(_finalized(env.session)) == finalized
    live = env.bridge.status()
    assert live["reference_hint"] is None
    assert GUARD_TEXT in live["visit_guard"]

    assert env.session.handle(ManualNext("weiter-k1", 99.0, "v0001")).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
    env.board(3, "LEER", evidence="referenz_bestaetigt")
    assert env.view().armed
    env.dart(4, "S5")
    assert [c for _, c in _active(env.view())] == ["S5"]
    kept = [d.raw_segment.code for d in env.view().darts if d.visit_id == "v0001" and not d.removed]
    assert kept == [c for _, c in darts], "keine Darts verloren oder doppelt"


def test_auto_success_with_stale_binding_still_protects_visit_with_darts(env):
    """Sicherheitsrichtung: eine automatische Übernahme bei aktiven Darts schützt den Durchgang auch dann,
    wenn ihre Meldung wegen einer inzwischen neuen Marke verworfen wird."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    assert env.bridge.status()["visit_guard"] is None
    old = env.binding()
    env.line({"type": "reference_recapture", "request_id": "auto-7", "binding": old - 1,
              "state": "succeeded", "message": "Leerbild übernommen und gesichert.", "at": 1.0})
    assert GUARD_TEXT in (env.bridge.status()["visit_guard"] or "")


def test_game_start_auto_reference_arms_visit_and_hint_disappears(env):
    env.start()
    env.ready()
    status(env, SETTLING)
    live = env.bridge.status()
    assert live["reference_hint"] == SETTLING["message"]
    assert live["visit_guard"] is None
    auto_success(env)
    env.board(1, "LEER", evidence="leerbild_neu")
    status(env, {"confirmed": True})
    view = env.view()
    assert view.armed and view.board is BoardState.LEER_VERIFIZIERT
    assert env.bridge.status()["reference_hint"] is None
    assert env.counters["stale"] == 0
    env.dart(2, "T20")
    assert [c for _, c in _active(env.view())] == ["T20"]


def test_auto_progress_messages_do_not_touch_manual_recapture_state(env):
    env.start()
    env.ready()
    for state in ("checking", "failed"):
        env.line({"type": "reference_recapture", "request_id": "auto-2", "binding": env.binding(),
                  "state": state, "message": "Objekt im Board erkannt (Kamera S20)", "at": 1.0})
    live = env.bridge.status()
    assert live["reference_recapture"] is None
    assert env.counters["protocol_errors"] == 0


def test_worker_without_reference_field_has_no_hint(env):
    env.start()
    env.ready()
    live = env.bridge.status()
    assert live["reference"] is None and live["reference_hint"] is None


def test_restart_clears_reference_state_until_new_status(env):
    env.start()
    env.ready()
    status(env, {"confirmed": True})
    _crash_and_restart(env)
    assert env.bridge.status()["reference"] is None


def test_k1b_leer_lost_during_failed_user_request_is_accepted_when_worker_repeats_it(env):
    """K1b Punkt 3 (Bridge-Seite): Ein LEER unter der Aufnahme-Marke, das während der Nutzeraufnahme eintrifft,
    wird verworfen (auch ein gleichzeitiger Auto-Erfolg ändert den Nutzerzustand nicht). Scheitert die Aufnahme, nimmt
    die Bridge das vom Worker wiederholte LEER (K1b) an; das Board bleibt nicht UNBEKANNT."""
    from test_reference_recapture import finish_reference, request_reference

    env.start()
    env.ready()
    status(env, SETTLING)
    request = request_reference(env, "d" * 32)
    assert env.binding() == request["binding"]
    auto_success(env)
    env.board(1, "LEER", evidence="leerbild_neu")
    assert not env.view().armed, "während der Nutzeraufnahme keine Board-Zeile"
    assert env.bridge.status()["reference_recapture"]["state"] == "checking"
    finish_reference(env, request, state="failed")
    assert env.bridge.status()["reference_recapture"]["state"] == "failed"
    env.board(2, "LEER", evidence="referenz_bestaetigt")
    view = env.view()
    assert view.armed and view.board is BoardState.LEER_VERIFIZIERT
    env.dart(3, "T20")
    assert [c for _, c in _active(env.view())] == ["T20"]


# --------------------------------------------------------------------------- HW3-N H1 (Entnahme mit Restabdruck)

def test_h1_auto_reference_after_removal_closes_visit_as_takeout_and_failure_shows_object_hint(env):
    """H1: Bei bestätigter Referenz meldet der Worker nach dem Ziehen TEILENTNAHME (Restabdruck im Surround). Ein
    Objektveto erscheint als Klartext; die automatische Übernahme (`trigger="entnahme"`) schützt den Durchgang nicht,
    das folgende LEER schließt ihn wie eine normale Entnahme. Erfolg bleibt ohne Meldung."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    env.dart(3, "S13")
    env.board(4, "TEILENTNAHME", evidence="teilweise_rueckkehr")
    finalized = len(_finalized(env.session))
    hint = {"confirmed": True, "cause": "objekt", "message": "Objekt erkannt (Kamera S20) – bitte entfernen."}
    status(env, hint)
    live = env.bridge.status()
    assert live["reference_hint"] == hint["message"]
    assert live["visit_guard"] is None
    env.line({"type": "reference_recapture", "request_id": "auto-3", "binding": env.binding(), "trigger": "entnahme",
              "state": "succeeded", "message": "Leerbild übernommen und gesichert.", "at": 1.0})
    assert env.bridge.status()["visit_guard"] is None, "Entnahme bei bestätigter Referenz: kein Schutz"
    env.board(5, "LEER", evidence="leerbild_neu")
    status(env, {"confirmed": True})
    assert len(_finalized(env.session)) == finalized + 1
    assert _finalized(env.session)[-1].data["via"] == "TAKEOUT"
    live = env.bridge.status()
    assert live["reference_hint"] is None and live["visit_guard"] is None
    assert env.counters["protocol_errors"] == 0
