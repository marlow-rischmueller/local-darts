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
