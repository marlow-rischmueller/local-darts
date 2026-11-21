"""PK-16k/F-23: Worker-Protokoll -> echte Bridge, Spielkern und SQLite (SIMULIERT)."""
import itertools

import pytest

from localdarts.game import BoardState, ManualNext, RecordDart, Source, parse_segment
from localdarts.storage import GameSession
from test_live_bridge import env  # bewährter Fake-Prozess und Bridge-Lifecycle

IDS = ("S15", "S16", "S20")
SUBSETS = [s for n in (1, 2, 3) for s in itertools.combinations(IDS, n)]


@pytest.mark.parametrize("drop", SUBSETS, ids=lambda s: "+".join(s))
@pytest.mark.parametrize("accepted", (0, 1, 2))
def test_camera_loss_preserves_score_supports_manual_and_persists(env, drop, accepted):
    env.start()
    env.ready()
    env.board(1, "LEER")
    for seq in range(2, 2 + accepted):
        env.dart(seq, "S20", quality="UNSICHER")
    before = env.view()
    assert before.scores["Anna"] == 501 - accepted * 20
    cameras = {cid: {"status": "AUSGEFALLEN" if cid in drop else "FRISCH", "fps": 0. if cid in drop else 30.}
               for cid in IDS}
    env.line({"type": "status", "ready": False, "reason": "Bildsatz unvollständig",
              "cameras": cameras, "calibration": "synthetisch"})
    status, view = env.bridge.status(), env.view()
    assert not status["ready"] and status["cameras"] == cameras
    assert "unvollständig" in status["reason"]
    assert view.board is BoardState.UNBEKANNT and not view.armed
    assert view.scores == before.scores and view.darts == before.darts
    # Auch ein bereits unterwegs befindlicher Dart darf bei ready=false nicht buchen.
    env.dart(10, "T20", quality="UNSICHER")
    env.board(11, "LEER")
    assert env.view().scores == before.scores and env.view().darts == before.darts
    outcome = env.session.handle(RecordDart("manual-outage", 99., view.current_visit_id,
                                          parse_segment("S5"), Source.MANUELL))
    assert outcome.status == "ACCEPTED"
    assert env.view().scores["Anna"] == before.scores["Anna"] - 5
    assert len(env.view().darts) == accepted + 1
    env.bridge.notify_changed(env.mid)
    # Statusrückkehr allein erzeugt kein Spielereignis und keinen zusätzlichen Wurf.
    after_manual = env.view()
    env.line({"type": "status", "ready": True, "reason": "", "cameras": {
        cid: {"status": "FRISCH", "fps": 30.} for cid in IDS}, "calibration": "synthetisch"})
    assert env.view().scores == after_manual.scores
    assert env.view().darts == after_manual.darts
    restored = GameSession.resume(env.store, env.mid, 100.)
    assert restored.state().scores == after_manual.scores
    assert restored.state().darts == after_manual.darts


@pytest.mark.parametrize("drop", SUBSETS, ids=lambda s: "+".join(s))
def test_recovery_empty_then_next_detection_books_exactly_once(env, drop):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "S20", quality="UNSICHER")
    env.line({"type": "status", "ready": False, "reason": "Bildsatz unvollständig",
              "cameras": {cid: {"status": "NICHT_FRISCH" if cid in drop else "FRISCH", "fps": 10.}
                          for cid in IDS}, "calibration": "synthetisch"})
    env.line({"type": "status", "ready": True, "reason": "", "cameras": {}, "calibration": "synthetisch"})
    assert not env.view().armed and env.view().scores["Anna"] == 481
    env.board(3, "LEER")  # echte Entnahme nach Rückkehr schließt die alte Aufnahme
    assert env.view().current_player == "Ben"
    env.board(4, "LEER")
    assert env.view().armed
    env.dart(5, "S20", quality="UNSICHER")
    env.dart(5, "S20", quality="UNSICHER")
    assert env.view().scores == {"Anna": 481, "Ben": 481}
    assert len(env.view().darts) == 2  # der abgeschlossene erste Visit bleibt erhalten
    current = [d for d in env.view().darts if d.visit_id == env.view().current_visit_id]
    assert len(current) == 1 and current[0].uncertain


def test_unassigned_camera_views_disarm_without_losing_the_existing_dart(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "S20", quality="UNSICHER")
    env.board(3, "UNBEKANNT", evidence="kamera_zuordnung_unklar")
    view = env.view()
    assert not view.armed and view.board is BoardState.UNBEKANNT
    assert len(view.darts) == 1 and view.scores["Anna"] == 481
    assert env.bridge.status()["board_evidence"] == "kamera_zuordnung_unklar"


@pytest.mark.parametrize("drop", SUBSETS, ids=lambda s: "+".join(s))
def test_three_recorded_darts_survive_outage_and_manual_next(env, drop):
    env.start()
    env.ready()
    env.board(1, "LEER")
    for seq in (2, 3, 4):
        env.dart(seq, "S20", quality="UNSICHER")
    env.line({"type": "status", "ready": False, "reason": "Bildsatz unvollständig",
              "cameras": {cid: {"status": "AUSGEFALLEN" if cid in drop else "FRISCH", "fps": 0.}
                          for cid in IDS}, "calibration": "synthetisch"})
    assert env.view().scores["Anna"] == 441 and len(env.view().darts) == 3
    outcome = env.session.handle(ManualNext("manual-next-outage", 99., env.view().current_visit_id))
    assert outcome.status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    assert env.view().current_player == "Ben" and env.view().scores["Anna"] == 441
    restored = GameSession.resume(env.store, env.mid, 100.).state()
    assert len(restored.darts) == 3 and restored.scores["Anna"] == 441
