"""Korrekturen: Replay des Visits, Rohwerte, finale Visits, Konflikte (EVT-11, 13, 14, GAME-010/011)."""

import pytest

from helpers import (
    ACCEPTED,
    CONFLICT,
    DUPLICATE,
    MISS_VISIT,
    REJECTED,
    assert_no_effect,
    driver,
    solo_at_rest,
)
from localdarts.game.config import InRule
from localdarts.game.dart import parse_segment
from localdarts.game.match import Match
from localdarts.game.state import MatchStatus, VisitPhase
import json
from helpers import assert_audit_only
from localdarts.game.events import Event
from localdarts.game.state import BoardState

OPEN = VisitPhase.OFFEN
LOCKED = VisitPhase.VORLAEUFIG_GESPERRT


def rests(game) -> list[int]:
    return [dart.score_after for dart in game.visit_darts()]


# Korrektur im nicht finalen Visit


def test_cor_01_visit_is_replayed_in_order():
    """COR-01 / §2: Alle Darts des Visits werden in unveränderter Reihenfolge neu gerechnet."""
    game = driver()
    darts = game.throws("S20", "T20", "S1")
    assert game.correct(darts[1].dart_id, "S20").status == ACCEPTED
    assert rests(game) == [481, 461, 460]
    assert [dart.corrected for dart in game.visit_darts()] == [False, True, False]
    assert [dart.slot for dart in game.visit_darts()] == [1, 2, 3]
    assert game.view.phase is LOCKED


def test_cor_02_opening_dart_shifts_following_darts():
    """COR-02 / §3: Korrektur des öffnenden Darts wertet den Rest des Visits neu."""
    game = driver(in_rule=InRule.DOUBLE)
    darts = game.throws("S20", "D20")
    assert rests(game) == [501, 461]
    game.correct(darts[0].dart_id, "D10")
    assert rests(game) == [481, 441]
    assert game.view.in_open is True


def test_cor_03_correction_can_close_in_again():
    """COR-03 / §3: Fällt das öffnende Double weg, ist der Spieler wieder ungeöffnet."""
    game = driver(in_rule=InRule.DOUBLE)
    darts = game.throws("D20", "S20")
    assert rests(game) == [461, 441]
    game.correct(darts[0].dart_id, "S20")
    assert rests(game) == [501, 501]
    assert game.view.in_open is False


def test_cor_04_removing_bust_reopens_free_slot():
    """COR-04 / §2: Hebt die Korrektur den Bust auf, ist der Visit bei freiem Platz wieder OFFEN."""
    game = solo_at_rest(40)
    darts = game.throws("S20", "S20")
    assert game.view.provisional_bust is True
    game.correct(darts[1].dart_id, "S10")
    view = game.view
    assert view.phase is OPEN
    assert view.provisional_bust is False
    assert rests(game) == [20, 10]
    third = game.play("D5")
    assert third.slot == 3
    assert third.checkout is True


def test_cor_05_removing_checkout_on_last_slot_stays_locked():
    """COR-05 / §2: Keine Plätze frei: gesperrt bleiben, Checkout-Hinweis fällt weg."""
    game = solo_at_rest(40)
    darts = game.throws("S1", "S1", "D19")
    assert game.view.provisional_checkout is True
    game.correct(darts[2].dart_id, "S19")
    view = game.view
    assert view.phase is LOCKED
    assert view.provisional_checkout is False
    assert rests(game) == [39, 38, 19]


def test_cor_06_correction_can_introduce_bust():
    """COR-06 / §3: 40: S10, T10 ergibt Rest 0 ohne Double: Bust, zurück auf 40."""
    game = solo_at_rest(40)
    darts = game.throws("S10", "S10")
    assert game.view.phase is OPEN
    game.correct(darts[1].dart_id, "T10")
    view = game.view
    assert view.phase is LOCKED
    assert view.provisional_bust is True
    assert view.scores == {"A": 40}


def test_cor_07_correction_can_introduce_checkout():
    """COR-07: Korrektur auf gültiges Finish ist vorläufiger Checkout, kein finaler Sieg."""
    game = solo_at_rest(40)
    darts = game.throws("S20", "S10")
    game.correct(darts[1].dart_id, "D10")
    view = game.view
    assert view.phase is LOCKED
    assert view.provisional_checkout is True
    assert view.legs == {"A": 0}
    assert view.winner is None


def test_cor_08_bust_on_first_dart_keeps_all_recorded_darts():
    """COR-08 / I8: Neuer Bust auf Dart 1: Rest auf Visit-Anfang, spätere Darts bleiben erfasst."""
    game = solo_at_rest(40)
    darts = game.throws("S1", "S1", "S1")
    game.correct(darts[0].dart_id, "T20")
    view = game.view
    assert view.scores == {"A": 40}
    assert view.provisional_bust is True
    assert view.phase is LOCKED
    assert len(game.visit_darts()) == 3


def test_cor_09_unknown_dart_id_is_rejected():
    """COR-09 (Gegenfall Korrektur unbekannter dart_id): Abgewiesen ohne Wirkung."""
    game = driver()
    game.play("S20")
    before = game.view
    assert_no_effect(before, game, game.correct("gibt-es-nicht", "S1"), REJECTED)


def test_cor_10_duplicate_correction_applies_once():
    """COR-10: Doppelt zugestellte Korrektur wirkt einmal."""
    game = driver()
    dart = game.play("S20")
    command = game.correct_command(dart.dart_id, "T20")
    game.send(command)
    before = game.view
    assert_no_effect(before, game, game.send(command), DUPLICATE)
    assert rests(game) == [441]


# EVT-14 und Rohwerte


def test_evt_14_correction_keeps_raw_measurement():
    """EVT-14 / DATA-BASE-002: Rohsegment und Position bleiben, gültig ist S20, Korrektur markiert."""
    game = driver()
    game.arm()
    position = (12.5, -3.25)
    dart = game.play_auto("D20", position=position)
    game.correct(dart.dart_id, "S20")
    corrected = game.visit_darts()[0]
    assert corrected.raw_segment == parse_segment("D20")
    assert corrected.segment == parse_segment("S20")
    assert tuple(corrected.position) == position
    assert corrected.corrected is True
    assert corrected.score_after == 481
    assert corrected.dart_id == dart.dart_id


def test_evt_14_uncorrected_dart_has_equal_raw_and_valid_segment():
    """EVT-14 / I7: Ohne Korrektur stimmen Roh- und gültiges Segment überein, corrected ist falsch."""
    game = driver()
    dart = game.play("T20")
    assert dart.raw_segment == parse_segment("T20")
    assert dart.segment == parse_segment("T20")
    assert dart.corrected is False


def test_evt_14_second_correction_keeps_first_measurement():
    """EVT-14 / I7: Auch die zweite Korrektur ersetzt die Ausgangsmessung nicht."""
    game = driver()
    dart = game.play("D20")
    game.correct(dart.dart_id, "S20")
    game.correct(dart.dart_id, "S5")
    corrected = game.visit_darts()[0]
    assert corrected.raw_segment == parse_segment("D20")
    assert corrected.segment == parse_segment("S5")
    assert corrected.score_after == 496


def test_evt_14_correction_after_finalisation_keeps_raw():
    """EVT-14: Auch nach dem Abschluss bleibt der Rohwert, soweit `darts` den Dart noch zeigt."""
    game = driver()
    game.arm()
    dart = game.play_auto("D20", position=(1.0, 2.0))
    game.close_visit("takeout")
    game.correct(dart.dart_id, "S20")
    assert game.view.scores == {"A": 481}
    for shown in (d for d in game.view.darts if d.dart_id == dart.dart_id):
        assert shown.raw_segment == parse_segment("D20")
        assert shown.segment == parse_segment("S20")
        assert tuple(shown.position) == (1.0, 2.0)


def test_game_006_uncertain_dart_is_corrected_quickly():
    """GAME-006: Unsicheres T20 kann schnell korrigiert werden."""
    game = driver()
    game.arm()
    dart = game.play_auto("T20", uncertain=True)
    assert game.correct(dart.dart_id, "S20").status == ACCEPTED
    assert rests(game) == [481]


# EVT-11


def test_evt_11_dart_seen_while_locked_stays_unassigned():
    """EVT-11 / DEF-V02-02: Sperr-Dart bleibt unzuordenbar; Dart 2 kommt nur bewusst manuell."""
    game = solo_at_rest(40)
    game.arm()
    first = game.play_auto("D20", position=(1.0, 2.0))

    before = game.view
    late = game.auto("S5", position=(3.0, 4.0))
    assert_no_effect(before, game, late, REJECTED)

    assert game.correct(first.dart_id, "S20").status == ACCEPTED
    view = game.view
    assert view.phase is OPEN
    assert len(game.visit_darts()) == 1, "nichts still rekonstruieren"
    assert rests(game) == [20]

    second = game.play("D10")
    assert second.slot == 2
    assert second.score_after == 0
    assert game.view.provisional_checkout is True


# Finale Visits ohne Folgewiderspruch


def test_cor_11_final_visit_is_recomputed():
    """COR-11 / §2 FINAL: Früherer Visit korrigiert, Folgevisits rechnen von neuem Anfangsstand."""
    game = driver()
    v1 = game.throws("T20", "T20", "T20")
    game.advance()
    game.throws("S20")
    game.advance()
    assert game.view.scores == {"A": 301}

    assert game.correct(v1[0].dart_id, "S20").status == ACCEPTED
    assert game.view.scores == {"A": 341}
    assert game.view.visit_start_score == 341
    assert game.view.status is MatchStatus.LAEUFT


def test_cor_12_open_visit_follows_corrected_final_visit():
    """COR-12: Der laufende Visit übernimmt den neuen Anfangsstand und seine Darts folgen."""
    game = driver()
    v1 = game.throws("T20", "T20", "T20")
    game.advance()
    game.play("S20")
    game.correct(v1[0].dart_id, "S20")
    assert game.view.visit_start_score == 361
    assert rests(game) == [341]


def test_cor_13_other_players_are_untouched():
    """COR-13 / I2: Korrektur von A ändert weder B noch den aktuellen Spieler."""
    game = driver(("A", "B"))
    first = game.play("T20")
    game.advance()
    game.play("S1")
    game.correct(first.dart_id, "S20")
    view = game.view
    assert view.scores["A"] == 481
    assert view.current_player == "B"
    assert rests(game) == [500]


def test_cor_14_final_bust_can_be_undone():
    """COR-14 / §2 FINAL: Korrektur nimmt einen finalen Bust zurück; Folgevisit startet vom neuen Rest."""
    game = solo_at_rest(40)
    darts = game.throws("S20", "S20")
    game.advance()
    current = game.view.current_visit_id
    assert game.view.scores == {"A": 40}

    game.correct(darts[1].dart_id, "S10")
    assert game.view.scores == {"A": 10}
    assert game.view.visit_start_score == 10
    assert game.view.current_visit_id == current


def test_cor_15_final_correction_with_stale_revision_conflicts():
    """COR-15 / EVT-04: Auch für finale Visits gilt die Revisionsprüfung."""
    game = driver()
    dart = game.play("S20")
    revision = game.view.revision
    game.advance()
    before = game.view
    assert_no_effect(before, game, game.correct(dart.dart_id, "S5", base_revision=revision), CONFLICT)


# EVT-13


def leg_one_won_by_a():
    game = driver(("A", "B"), legs_to_win_set=2)
    finish = game.win_leg("A")
    assert finish[-1].checkout is True
    return game, finish


def play_following(game, follow: str) -> None:
    if follow == "darts":
        game.play("S20")
    if follow in ("leg", "match"):
        game.win_leg("B")
    if follow == "match":
        game.win_leg("A")


FOLLOWS = ["darts", "leg", "match"]


@pytest.mark.parametrize("follow", FOLLOWS)
def test_evt_13_historic_finish_correction_raises_conflict(follow):
    """EVT-13 / GAME-011: D20→S20 mit Folgespiel: HISTORISCH_KONFLIKT, kein behaupteter Sieger."""
    game, finish = leg_one_won_by_a()
    play_following(game, follow)
    outcome = game.correct(finish[-1].dart_id, "S20")
    assert outcome.status not in (REJECTED, DUPLICATE)
    view = game.view
    assert view.status is MatchStatus.HISTORISCH_KONFLIKT
    assert view.winner is None


@pytest.mark.parametrize("follow", FOLLOWS)
def test_evt_13_no_event_is_removed(follow):
    """EVT-13 / I8: Roh-Leg-1 und Leg 2 bleiben; das Log wächst nur."""
    game, finish = leg_one_won_by_a()
    play_following(game, follow)
    before = game.match.events
    game.correct(finish[-1].dart_id, "S20")
    assert game.match.events[: len(before)] == before


def test_evt_13_earlier_dart_of_finish_visit_also_conflicts():
    """EVT-13: Auch die Korrektur eines früheren Darts, der den Checkout entwertet, ist Konflikt."""
    game, finish = leg_one_won_by_a()
    game.play("S20")
    game.correct(finish[0].dart_id, "S17")
    assert game.view.status is MatchStatus.HISTORISCH_KONFLIKT


def test_evt_13_conflict_persists():
    """EVT-13 / Schnittstelle: Ohne ResolveConflict bleibt der Konflikt bestehen."""
    game, finish = leg_one_won_by_a()
    game.play("S20")
    game.correct(finish[-1].dart_id, "S20")
    game.record("S1")
    game.next_player()
    assert game.view.status is MatchStatus.HISTORISCH_KONFLIKT
    assert game.view.winner is None


def test_evt_13_conflict_survives_replay():
    """EVT-13: Der Konflikt ist aus den Events reproduzierbar."""
    game, finish = leg_one_won_by_a()
    game.play("S20")
    game.correct(finish[-1].dart_id, "S20")
    assert Match.replay(game.match.events).state() == game.view


def play_leg_with_loser_darts(game) -> list:
    """A gewinnt das Leg, gibt die DartViews von Bs erstem Visit zurück."""
    game.throws("T20", "T20", "T20")
    game.advance()
    loser = game.throws(*MISS_VISIT)
    game.advance()
    game.throws("T20", "T20", "T20")
    game.advance()
    game.throws(*MISS_VISIT)
    game.advance()
    game.throws("T17", "D25", "D20")
    game.advance()
    return loser


def test_cor_16_correction_without_winner_impact_keeps_status():
    """COR-16 / §2 FINAL: Verlierer-Dart aus Leg 1 korrigieren, ohne dass der Leg-Sieg sich ändert."""
    game = driver(("A", "B"), legs_to_win_set=2)
    loser = play_leg_with_loser_darts(game)
    game.play("S20")
    before = game.view
    assert game.correct(loser[0].dart_id, "S5").status == ACCEPTED
    view = game.view
    assert view.status is MatchStatus.LAEUFT
    assert view.legs == before.legs
    assert view.revision == before.revision + 1
    assert view.current_player == before.current_player
    assert view.current_visit_id == before.current_visit_id


def test_evt_12_correction_remains_possible_after_match_end():
    """EVT-12 / Schnittstelle: Nach BEENDET ist nur Korrektur erlaubt; Sieger bleibt ohne Widerspruch."""
    game = driver(("A", "B"))
    loser = play_leg_with_loser_darts(game)
    assert game.view.status is MatchStatus.BEENDET
    before = game.view
    assert game.correct(loser[0].dart_id, "S5").status == ACCEPTED
    view = game.view
    assert view.status is MatchStatus.BEENDET
    assert view.winner == "A"
    assert view.legs == before.legs
    assert view.revision == before.revision + 1
    assert view.scores["B"] == 496


# ==== aus test_pk01_nachbesserung.py (Nachbesserung 1, PK-01) ====================
# Regressionen der Nachbesserung 1 zu PK-01 (Review-Befunde 1 bis 6, Version 3).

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
