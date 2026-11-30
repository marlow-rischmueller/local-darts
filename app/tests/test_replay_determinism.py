"""Replay: `Match.replay(match.events)` ergibt denselben Zustand (Schnittstelle, GAME-004/009/010)."""

import dataclasses
import hashlib
import json

import pytest

from helpers import (
    GameDriver,
    business_fields,
    driver,
    rich_config,
    rich_scenario,
    solo_at_rest,
)
from localdarts.game.match import Match
from localdarts.game.state import BoardState, GameState
from localdarts.game.stats import match_statistics
from localdarts.server.serialize import state_json


def test_legacy_singles_replay_has_identical_events_states_and_statistics():
    game = GameDriver(rich_config())
    rich_scenario(game)
    events = game.match.events
    fold = GameState(rich_config())
    snapshots = []
    for index, event in enumerate(events, start=1):
        fold.apply(event)
        snapshots.append([
            event.to_dict(), state_json(Match.replay(events[:index]).state()), match_statistics(fold),
        ])
    # Die 45 synthetischen Ereignisse samt Präfix-Replays stammen aus 513da86.
    encoded = json.dumps(snapshots, separators=(",", ":")).encode()
    assert hashlib.sha256(encoded).hexdigest() == "5adb472cdc87a49c47cd7727ef72402b9c72c4c334274e09011923b56f47c591"


def test_rep_01_replay_of_fresh_match():
    """REP-01: Sofort nach dem Start ergibt Replay denselben Zustand."""
    game = driver(("A", "B"))
    assert Match.replay(game.match.events).state() == game.view


def test_rep_02_replay_after_every_single_command():
    """REP-02: Nach jedem Kommando, auch abgewiesenen und doppelten, ist Replay zustandsgleich."""
    game = GameDriver(rich_config())
    steps = []

    def check(_command, _outcome):
        steps.append(1)
        assert Match.replay(game.match.events).state() == game.view

    game.after_send = check
    rich_scenario(game)
    assert len(steps) > 20


def test_rep_03_replay_reproduces_the_log():
    """REP-03: Das Replay-Log ist dasselbe Log, keine Events kommen hinzu oder gehen verloren."""
    game = GameDriver(rich_config())
    rich_scenario(game)
    assert Match.replay(game.match.events).events == game.match.events


def test_rep_04_replay_is_repeatable():
    """REP-04: Zweimaliges Replay desselben Logs ist identisch."""
    game = GameDriver(rich_config())
    rich_scenario(game)
    assert Match.replay(game.match.events).state() == Match.replay(game.match.events).state()


def test_rep_05_same_commands_give_same_events():
    """REP-05: Gleiche Kommandos ergeben gleiche Events, also auch gleiche dart_id und visit_id."""
    first = GameDriver(rich_config())
    second = GameDriver(rich_config())
    rich_scenario(first)
    rich_scenario(second)
    assert first.match.events == second.match.events
    assert first.view == second.view


def test_rep_06_restored_match_continues_like_live_one():
    """REP-06 / GAME-009: Nach Replay verhält sich das Match wie das Original."""
    game = driver(("A", "B"))
    game.throws("S20", "T20")
    restored = Match.replay(game.match.events)
    commands = [
        game.record_command("S1"),
        game.next_command(),
    ]
    for command in commands:
        live = game.send(command)
        replayed = restored.handle(command)
        assert (replayed.status, replayed.events) == (live.status, live.events)
    assert restored.state() == game.view


def test_rep_07_replay_survives_json_round_trip():
    """REP-07 / PK-02-Vorbedingung: Replay aus JSON-gesicherten `data`-Feldern bleibt gleich."""
    game = GameDriver(rich_config())
    rich_scenario(game)
    stored = tuple(
        dataclasses.replace(event, data=json.loads(json.dumps(event.to_dict()["data"])))
        for event in game.match.events
    )
    assert Match.replay(stored).state() == game.view


def test_rep_08_dart_identity_is_stable():
    """REP-08 / SYS-01-Vorbedingung: Ein bestätigter Dart behält nach Replay seine Identität."""
    game = driver()
    dart = game.play("T20")
    assert Match.replay(game.match.events).state().darts[-1] == dart


def test_rep_09_provisional_state_is_restored_not_finalised():
    """REP-09 / GAME-009: Vorläufiger Checkout bleibt nach Wiederherstellung vorläufig."""
    game = solo_at_rest(40)
    game.play("D20")
    view = Match.replay(game.match.events).state()
    assert view.provisional_checkout is True
    assert view.legs == {"A": 0}
    assert view.winner is None


@pytest.mark.parametrize("cut", [1, 2, 3])
def test_rep_10_replay_of_prefix_equals_state_at_that_time(cut):
    """REP-10 / SYS-01-Vorbedingung: Replay eines Log-Anfangs ergibt den damaligen Zustand."""
    game = driver()
    game.arm()
    states = []
    for segment in ("S20", "T20", "S1"):
        game.play_auto(segment)
        states.append((len(game.match.events), game.view))
    length, expected = states[cut - 1]
    assert Match.replay(game.match.events[:length]).state() == expected


def test_rep_11_replay_keeps_board_and_arming():
    """REP-11 / GAME-008: Replay schaltet die Automatik weder ab noch unbelegt scharf."""
    game = driver()
    game.arm()
    game.observe(BoardState.UNBEKANNT)
    assert business_fields(Match.replay(game.match.events).state()) == business_fields(game.view)
