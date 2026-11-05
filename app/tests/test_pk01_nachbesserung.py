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


# Nachbesserung 2 (Review 2): Befunde 1 bis 3

import pickle

from helpers import config
from localdarts.game.events import FrozenMapping
from localdarts.game.state import OperatingMode


def test_n2_f1_data_is_not_a_dict_and_json_only_via_to_dict():
    game = driver(("A",))
    game.play("S20", position=(1.0, 2.0))
    data = game.match.events[-1].data
    assert not isinstance(data, dict)
    assert isinstance(data, FrozenMapping)
    with pytest.raises(TypeError):
        json.dumps(data)
    json.dumps(game.match.events[-1].to_dict())


def test_n2_f1_inherited_dict_write_paths_change_nothing():
    game = driver(("A",))
    game.play("S20")
    live = game.view
    data = game.match.events[-1].data
    with pytest.raises(TypeError):
        dict.__init__(data, segment="T20")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        dict.__setitem__(data, "segment", "T20")  # type: ignore[arg-type]
    assert data["segment"] == "S20"
    assert game.view == live


def test_n2_f1_dict_write_paths_fail_or_are_noop_on_data_and_nested():
    game = driver(("A", "B"), legs_to_win_set=2)
    game.play("S20", position=(1.0, 2.0))
    live = game.view
    for event in (game.match.events[-1], game.match.events[0]):
        containers = [event.data] + [v for v in event.data.values() if isinstance(v, FrozenMapping)]
        for data in containers:
            before = event.to_dict()
            for call in (
                lambda: data.__init__(segment="T20"),
                lambda: data.__init__({"segment": "T20"}),
                lambda: data.__setitem__("segment", "T20"),
                lambda: dict.__init__(data, segment="T20"),
                lambda: dict.__setitem__(data, "segment", "T20"),
                lambda: data.setdefault("x", 1),
                lambda: data.pop("segment", None),
                lambda: data.clear(),
                lambda: data.update(segment="T20"),
                lambda: data.__ior__({"segment": "T20"}),
                lambda: setattr(data, "_store", {}),
            ):
                try:
                    call()
                except (TypeError, AttributeError):
                    pass
                assert event.to_dict() == before
    assert Match.replay(game.match.events).state() == live


def test_n2_f1_nested_mapping_is_frozen_mapping_and_init_is_noop():
    event = Event(seq=1, type="X", at=0.0, command_id="c", data={"a": {"b": {"c": 1}}})
    inner = event.data["a"]["b"]
    assert isinstance(inner, FrozenMapping) and not isinstance(inner, dict)
    inner.__init__(c=2)
    event.data["a"].__init__({"b": 5})
    assert event.to_dict()["data"] == {"a": {"b": {"c": 1}}}


def test_n2_f1_equality_with_plain_mappings_and_pickle():
    event = Event(seq=1, type="X", at=0.0, command_id="c", data={"a": {"b": 1}, "t": [1, 2]})
    assert event.data == {"a": {"b": 1}, "t": (1, 2)}
    assert event.data["a"] == {"b": 1}
    for protocol in range(0, pickle.HIGHEST_PROTOCOL + 1):
        copy = pickle.loads(pickle.dumps(event, protocol))
        assert copy == event and isinstance(copy.data["a"], FrozenMapping)
        with pytest.raises(TypeError):
            copy.data["a"]["b"] = 2


def finished_conflict_game():
    """Zwei Legs zum Sieg, A gewinnt beide; Finish aus Leg 1 D20 -> S20: Konflikt nach Matchende."""
    game = driver(("A", "B"), legs_to_win_set=2)
    finish = game.win_leg("A")[-1]
    game.win_leg("A")
    assert game.view.status is MatchStatus.BEENDET
    assert game.correct(finish.dart_id, "S20").status == ACCEPTED
    assert game.view.status is MatchStatus.HISTORISCH_KONFLIKT
    return game, finish


def test_n2_f2_abort_possible_in_conflict_after_match_end():
    game, _ = finished_conflict_game()
    assert game.abort().status == ACCEPTED
    assert game.view.status is MatchStatus.ABGEBROCHEN


def test_n2_f2_set_mode_and_correction_possible_in_conflict_after_match_end():
    game, finish = finished_conflict_game()
    assert game.set_mode(OperatingMode.PAUSE).status == ACCEPTED
    assert game.view.mode is OperatingMode.PAUSE
    assert game.set_mode(OperatingMode.MANUELL).status == ACCEPTED
    assert game.correct(finish.dart_id, "D20").status == ACCEPTED
    assert game.view.status is MatchStatus.BEENDET


def test_n2_f2_conflict_free_finished_match_still_locked():
    game = driver(("A", "B"), legs_to_win_set=2)
    game.win_leg("A")
    game.win_leg("A")
    for outcome in (game.abort(), game.set_mode(OperatingMode.PAUSE), game.record("S1")):
        assert outcome.status == REJECTED and outcome.reason == "match_finished"


def test_n2_f2_conflict_after_end_still_rejects_evaluating_commands():
    game, _ = finished_conflict_game()
    assert game.record("S1").status == REJECTED
    assert game.next_player().status == REJECTED


def test_n2_f3_consumed_occupancy_does_not_finalize_later_dart():
    game = driver(("A", "B"))
    game.observe(BELEGT)
    game.observe(LEER)  # verbraucht den Nachweis, keine Darts: keine Finalisierung
    assert game.view.current_player == "A"
    visit = game.view.current_visit_id
    game.play("MISS")
    assert game.observe(LEER).status == ACCEPTED
    assert game.view.current_player == "A"
    assert game.view.current_visit_id == visit
    assert Match.replay(game.match.events).state() == game.view


def test_n2_f3_occupancy_before_manual_dart_still_counts_until_takeout():
    game = driver(("A", "B"))
    game.observe(BELEGT)
    game.play("S20")
    game.observe(LEER)
    assert game.view.current_player == "B"


# --- Nachbesserung 3 -------------------------------------------------------------------------


def test_n3_f1_mutating_handed_out_structures_never_affects_event():
    game = driver(("A", "B"), legs_to_win_set=2)
    game.play("S20", position=(1.0, 2.0))
    live = game.view
    event = game.match.events[-1]
    before = event.to_dict()
    for access in (
        lambda: event.data.__reduce__()[1][0],
        lambda: event.data.__reduce_ex__(5)[1][0],
        lambda: event.data.__getstate__(),
        lambda: event.data._store,
    ):
        try:
            target = access()
        except (TypeError, AttributeError):
            continue
        stack = [target]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                try:
                    node["segment"] = "T20"
                except TypeError:
                    pass
                stack.extend(node.values())
            elif isinstance(node, (tuple, list)):
                stack.extend(node)
    assert event.to_dict() == before
    assert event.data["segment"] == "S20"
    assert Match.replay(game.match.events).state() == live


def test_n3_f1_event_data_view_is_fresh_and_event_stays_hashable_picklable():
    event = Event(seq=1, type="X", at=0.0, command_id="c", data={"a": {"b": [1, {"c": 2}]}})
    assert event.data is not event.data
    assert event.data == event.data
    hash(event)
    copy = pickle.loads(pickle.dumps(event))
    assert copy == event and hash(copy) == hash(event)
    with pytest.raises(TypeError):
        event.data["a"]["b"] = 1
    with pytest.raises(Exception):
        event.seq = 2  # type: ignore[misc]


def test_n3_f2_conflict_after_match_end_allows_nonfinalizing_observation():
    game, _ = finished_conflict_game()
    assert game.observe(BoardState.TEILENTNAHME).status == ACCEPTED
    assert game.view.status is MatchStatus.HISTORISCH_KONFLIKT


def test_n3_f2_conflict_after_match_end_nonfinalizing_empty_in_pause():
    game, _ = finished_conflict_game()
    assert game.set_mode(OperatingMode.PAUSE).status == ACCEPTED
    assert game.observe(LEER).status == ACCEPTED


def test_n3_f2_conflict_after_match_end_rejects_with_conflict_reason():
    game, _ = finished_conflict_game()
    for outcome in (game.record("S1"), game.next_player()):
        assert outcome.status == REJECTED and outcome.reason == "historischer_konflikt"
