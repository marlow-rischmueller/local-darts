"""P1.2a: Bridge/Spiel mit dem Bestätigungshinweis `leerbild_bestaetigen` (docs/pakete/P1.2-bestaetigte-leerreferenz.md).

Simulierte Worker-Zeilen in der Form des P1.2a-Workers (vor Bestätigung nur `board UNBEKANNT` mit
`evidence: "leerbild_bestaetigen"`, nach `reference_recapture` `LEER`/`leerbild_neu`). Das Worker-Verhalten selbst
prüft vision/tests/test_p12a_confirmed_reference.py (dort auch echte Worker-Zeilen durch diese Bridge).
"""
from __future__ import annotations

import pytest

from localdarts.game import BoardState, ManualNext, RecordDart, Source, parse_segment
from test_live_bridge import Env, wait_for
from test_live_restart_guard import _crash_and_restart, _darts_then_occupied
from test_reference_recapture import succeed

HINT = "leerbild_bestaetigen"


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()


def test_hint_is_published_as_board_evidence_and_never_arms(env):
    env.start()
    env.ready()
    env.board(1, "UNBEKANNT", evidence=HINT)
    view = env.view()
    assert view.board is BoardState.UNBEKANNT and not view.armed
    assert env.bridge.status()["board_evidence"] == HINT
    assert env.bridge.status()["ready"] is True, "Bestätigung muss möglich sein"
    succeed(env)
    env.board(2, "LEER", evidence="leerbild_neu")
    assert env.view().armed and env.bridge.status()["board_evidence"] == "leerbild_neu"
    env.dart(3, "S20")
    assert [d.raw_segment.code for d in env.view().darts] == ["S20"]


def test_restart_with_darts_weiter_without_removal_waits_for_confirmation(env):
    """Nachtrag P1.4 (E-78): nach „Weiter“ meldet der unbestätigte Worker nur den Hinweis; erst die Bestätigung schärft."""
    _darts_then_occupied(env)
    _crash_and_restart(env)
    env.board(1, "UNBEKANNT", evidence=HINT)        # geschützter Durchgang: verworfen
    assert env.bridge.status()["visit_guard"]
    assert env.session.handle(RecordDart("man-2", 90.0, "v0001", parse_segment("S1"),
                                         Source.MANUELL)).status == "ACCEPTED"
    assert env.session.handle(ManualNext("weiter", 91.0, "v0001")).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
    assert env.bridge.status()["visit_guard"] is None
    env.board(2, "UNBEKANNT", evidence=HINT)        # Darts stecken noch: kein LEER vom Worker
    view = env.view()
    assert view.current_visit_id == "v0002" and not view.armed
    assert env.bridge.status()["board_evidence"] == HINT
    succeed(env)                                     # Nutzer entfernt Darts und bestätigt
    env.board(3, "LEER", evidence="leerbild_neu")
    assert env.view().armed and env.view().current_visit_id == "v0002"
