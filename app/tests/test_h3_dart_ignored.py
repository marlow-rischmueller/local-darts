"""HW3/H3: Ein nach Worker-Neustart gemeldeter, noch steckender Dart verlangt kein Nachtragen.

Geschützte Aufnahme (E-78) und Warten auf leeres Board (`wait_for_empty`) melden `dart_ignoriert`
(„Steckender Dart ignoriert – bitte Darts ziehen.“). `dart_verworfen` („nachtragen“) bleibt für einen
verworfenen neuen Wurf einer offenen Aufnahme.
"""
from __future__ import annotations

import pytest

from localdarts.game import ManualNext
from test_live_bridge import Env, wait_for
from test_live_restart_guard import _active, _crash_and_restart, _darts_then_occupied


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()


def test_stuck_dart_in_guarded_visit_after_restart_is_ignored_not_to_be_added(env):
    """Gerätefall B3: S1 gebucht, Neustart, neuer Worker meldet den steckenden Dart."""
    _darts_then_occupied(env)
    darts = _active(env.view())
    _crash_and_restart(env)
    assert env.bridge.status()["visit_guard"]
    env.dart(1, "T20")                              # derselbe, noch steckende Dart
    assert _active(env.view()) == darts             # keine Buchung
    assert env.bridge.status()["notice"] == "dart_ignoriert"


def test_dart_while_waiting_for_empty_board_after_restart_is_ignored(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    _crash_and_restart(env)                         # Durchgang ohne Darts: kein Schutz, aber wait_for_empty
    assert env.bridge.status()["visit_guard"] is None
    discarded = env.counters["discarded"]
    env.dart(1, "S1")
    assert _active(env.view()) == []
    assert env.counters["discarded"] == discarded + 1
    assert env.bridge.status()["notice"] == "dart_ignoriert"

    env.board(2, "LEER")                            # Board leer: Hinweis erledigt, nächster Dart zählt
    assert env.bridge.status()["notice"] is None
    env.dart(3, "S5")
    assert [code for _, code in _active(env.view())] == ["S5"]


def test_counter_check_new_dart_with_stale_binding_still_asks_to_add_manually(env):
    """Gegenprobe: neuer Wurf in einer offenen Aufnahme mit veralteter Bindung bleibt `dart_verworfen`."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.session.handle(ManualNext("man-x", 99.0, "v0001"))
    env.dart(2, "T20")
    assert env.counters["stale"] == 1
    assert env.bridge.status()["notice"] == "dart_verworfen"


def test_counter_check_worker_discarded_dart_still_asks_to_add_manually(env):
    """Gegenprobe K1: vom Worker verworfener neuer Dart bleibt `dart_verworfen`."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.line({"type": "dart_discarded", "binding": env.binding(), "reason": "Referenz unbestätigt"})
    wait_for(lambda: env.bridge.status()["notice"] == "dart_verworfen", what="Hinweis verworfen")
