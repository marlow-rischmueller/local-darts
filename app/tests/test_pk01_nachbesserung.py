"""Regressionen der Nachbesserung 1 zu PK-01 (Review-Befunde 1 bis 6, Version 3)."""

import json

import pytest

from helpers import ACCEPTED, CONFLICT, REJECTED, assert_audit_only, driver
from localdarts.game.events import Event
from localdarts.game.match import Match
from localdarts.game.state import BoardState, MatchStatus, VisitPhase

LEER = BoardState.LEER_VERIFIZIERT
BELEGT = BoardState.BELEGT_VERIFIZIERT
TEIL = BoardState.TEILENTNAHME


def conflict_game():
    """A gewinnt Leg 1 (D20), B wirft S20 in Leg 2, dann D20 -> S20: historischer Konflikt."""
    game = driver(("A", "B"), legs_to_win_set=2)
    finish = game.win_leg("A")[-1]
    game.play("S20")
    assert game.correct(finish.dart_id, "S20").status == ACCEPTED
    assert game.view.status is MatchStatus.HISTORISCH_KONFLIKT
    return game, finish


# Befund 1: Eventdaten unveränderlich


def test_f1_event_data_cannot_be_mutated_and_replay_stays_equal():
    game = driver(("A",))
    game.play("S20")
    live = game.view
    event = game.match.events[-1]
    with pytest.raises(TypeError):
        event.data["segment"] = "T20"
    with pytest.raises(TypeError):
        del event.data["segment"]
    with pytest.raises(TypeError):
        event.data.update(segment="T20")
    assert Match.replay(game.match.events).state() == live


def test_f1_nested_values_and_outcome_events_are_immutable():
    game = driver(("A",))
    outcome = game.record("S20", position=(1.0, 2.0))
    event = outcome.events[0]
    assert isinstance(event.data["position"], tuple)
    with pytest.raises(TypeError):
        event.data["position"][0] = 9.0
    with pytest.raises(TypeError):
        outcome.events[0].data["segment"] = "T20"
    assert game.match.events[0].data["players"] is not None
    with pytest.raises(TypeError):
        game.match.events[0].data["players"][0] = "X"


def test_f1_input_is_copied():
    raw = {"a": [1, {"b": [2]}]}
    event = Event(seq=1, type="X", at=0.0, command_id="c", data=raw)
    raw["a"][1]["b"].append(3)
    raw["a"].append(4)
    assert event.to_dict()["data"] == {"a": [1, {"b": [2]}]}
    thawed = event.to_dict()
    thawed["data"]["a"].append(5)  # Kopie, verändert das Event nicht
    assert event.to_dict()["data"] == {"a": [1, {"b": [2]}]}


def test_f1_to_dict_from_dict_json_roundtrip_replays():
    game = driver(("A", "B"))
    game.play("T20", position=(1.5, 2.5))
    game.advance()
    raw = json.loads(json.dumps([event.to_dict() for event in game.match.events]))
    replayed = Match.replay(Event.from_dict(item) for item in raw)
    assert replayed.state() == game.view
    assert replayed.events == game.match.events


# Befund 2: historischer Konflikt sperrt wertende Kommandos


def test_f2_conflict_rejects_record_next_and_finalizing_observation():
    game, _ = conflict_game()
    before = game.view
    for outcome in (
        game.record("S20"),
        game.next_player(),
        game.observe(BELEGT) and game.observe(LEER),
    ):
        assert outcome.status == REJECTED
        assert outcome.reason == "historischer_konflikt"
        assert_audit_only(outcome)
    assert game.view.legs == before.legs
    assert game.view.sets == before.sets
    assert game.view.status is MatchStatus.HISTORISCH_KONFLIKT


def test_f2_conflict_still_allows_correction_and_abort():
    game, _ = conflict_game()
    other = game.view.darts[-1]
    assert game.correct(other.dart_id, "S5").status == ACCEPTED
    assert game.abort().status == ACCEPTED


def test_f2_reverting_correction_resolves_conflict_and_game_continues():
    game, finish = conflict_game()
    events_before = game.match.events
    assert game.correct(finish.dart_id, "D20").status == ACCEPTED
    view = game.view
    assert view.status is MatchStatus.LAEUFT
    assert view.conflict_visit_ids == ()
    assert "historischer_konflikt" not in view.warnings
    assert game.match.events[: len(events_before)] == events_before
    assert game.record("S1").status == ACCEPTED
    assert Match.replay(game.match.events).state() == game.view


# Befund 3: Revision bei wirksamer Beobachtung


def test_f3_effective_observation_bumps_revision_and_invalidates_base():
    game = driver(("A",))
    dart = game.play("S20")
    stale = game.view.revision
    assert game.observe(LEER).status == ACCEPTED
    assert game.view.armed and game.view.revision == stale + 1
    assert game.correct(dart.dart_id, "S1", base_revision=stale).status == CONFLICT


def test_f3_ineffective_repeat_keeps_revision():
    game = driver(("A",))
    game.observe(LEER)
    revision = game.view.revision
    assert game.observe(LEER).status == ACCEPTED
    assert game.view.revision == revision


def test_f3_observation_plus_finalization_is_one_revision():
    game = driver(("A", "B"))
    game.arm()
    game.play_auto("S20")
    revision = game.view.revision
    assert game.observe(LEER).status == ACCEPTED
    assert game.view.current_player == "B"
    assert game.view.revision == revision + 1
    assert Match.replay(game.match.events).state() == game.view


# Befund 4: Belegungsnachweis je Visit


def test_f4_occupancy_before_manual_dart_counts():
    game = driver(("A", "B"))
    game.observe(BELEGT)
    assert not game.view.armed  # Belegung ohne Dart schaltet nicht scharf
    game.play("S20")
    assert game.observe(LEER).status == ACCEPTED
    assert game.view.current_player == "B"
    assert Match.replay(game.match.events).state() == game.view


def test_f4_occupancy_of_previous_visit_does_not_count():
    game = driver(("A", "B"))
    game.observe(BELEGT)
    game.play("S20")
    game.advance()
    game.play("S19")
    game.observe(LEER)
    assert game.view.current_player == "B"


# Befund 5: Phase je Visit


def test_f5_visit_phases_mark_conflict_visit():
    game, finish = conflict_game()
    view = game.view
    assert view.visit_phases[finish.visit_id] is VisitPhase.HISTORISCH_KONFLIKT
    assert view.conflict_visit_ids == (finish.visit_id,)
    assert view.visit_phases[view.current_visit_id] is VisitPhase.OFFEN
    assert view.phase is VisitPhase.OFFEN
    others = {k: p for k, p in view.visit_phases.items() if k != finish.visit_id}
    assert VisitPhase.HISTORISCH_KONFLIKT not in others.values()
    assert set(view.visit_phases) >= {finish.visit_id, view.current_visit_id}


def test_f5_visit_phases_without_conflict():
    game = driver(("A", "B"))
    game.play("S20")
    first = game.view.current_visit_id
    game.advance()
    phases = game.view.visit_phases
    assert phases[first] is VisitPhase.FINAL
    assert phases[game.view.current_visit_id] is VisitPhase.OFFEN


# Befund 6: ManualNext bei Teilentnahme


def test_f6_manual_next_warns_on_partial_removal():
    game = driver(("A", "B"))
    game.arm()
    game.play_auto("S20")
    game.play_auto("S19")
    game.observe(TEIL)
    assert game.next_player().status == ACCEPTED
    assert "next_bei_belegtem_board" in game.view.warnings


def test_f6_manual_next_on_empty_board_has_no_warning():
    game = driver(("A", "B"))
    game.play("S20")
    game.observe(LEER)
    game.next_player()
    assert "next_bei_belegtem_board" not in game.view.warnings
