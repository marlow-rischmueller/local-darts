"""Board-Beobachtung und Finalisierung: EVT-01, 02, 05, 06, 07, 08, 09, 17, GAME-005/007/008."""

import pytest

from helpers import (
    ACCEPTED,
    DUPLICATE,
    REJECTED,
    assert_no_effect,
    driver,
    solo_at_rest,
)
from localdarts.game.state import BoardState, OperatingMode, VisitPhase

LEER = BoardState.LEER_VERIFIZIERT
BELEGT = BoardState.BELEGT_VERIFIZIERT
TEIL = BoardState.TEILENTNAHME
UNBEKANNT = BoardState.UNBEKANNT
PLAYERS = ("A", "B", "C")


def three_auto_darts(game):
    game.arm()
    for segment in ("S20", "S19", "S18"):
        game.play_auto(segment)


def test_evt_01_takeout_then_next_finalises_once():
    """EVT-01 / GAME-BASE-002: Reihenfolge Entnahme, dann Next: ein Abschluss, ein Wechsel."""
    game = driver(PLAYERS)
    three_auto_darts(game)
    v1 = game.view.current_visit_id

    assert game.observe(LEER, visit_id=v1).status == ACCEPTED
    view = game.view
    v2 = view.current_visit_id
    assert v2 != v1
    assert view.current_player == "B"
    assert view.scores["A"] == 501 - 57

    before = game.view
    assert_no_effect(before, game, game.next_player(visit_id=v1), REJECTED)


def test_evt_01_next_then_takeout_finalises_once():
    """EVT-01: Reihenfolge Next, dann Entnahme: kein zweiter Spielerwechsel."""
    game = driver(PLAYERS)
    three_auto_darts(game)
    v1 = game.view.current_visit_id

    assert game.next_player(visit_id=v1).status == ACCEPTED
    view = game.view
    v2 = view.current_visit_id
    assert v2 != v1
    assert view.current_player == "B"

    game.observe(LEER, visit_id=v1)
    assert game.view.current_visit_id == v2
    assert game.view.current_player == "B"
    assert game.view.scores == view.scores


def test_evt_02_same_command_id_twice():
    """EVT-02: Derselbe Button mit gleicher Kommando-ID: DUPLICATE, Folgespieler bleibt."""
    game = driver(PLAYERS)
    game.throws("S20", "S20", "S20")
    command = game.next_command()
    assert game.send(command).status == ACCEPTED
    before = game.view
    assert_no_effect(before, game, game.send(command), DUPLICATE)
    assert game.view.current_player == "B"


def test_evt_02_new_command_id_with_old_visit():
    """EVT-02: Verschiedene Kommando-ID mit altem Visit v1: abgewiesen, C wird nicht erreicht."""
    game = driver(PLAYERS)
    game.throws("S20", "S20", "S20")
    v1 = game.view.current_visit_id
    game.advance()
    before = game.view
    assert_no_effect(before, game, game.next_player(visit_id=v1), REJECTED)
    assert game.view.current_player == "B"
    game.advance()
    assert game.view.current_player == "C", "regulärer Next für v2 bleibt möglich"


def test_evt_05_partial_takeout_never_finalises():
    """EVT-05 / DET-BASE-002: TEILENTNAHME: v1 nicht final, kein Wechsel, Board zeigt Teilentnahme."""
    game = driver(PLAYERS)
    three_auto_darts(game)
    v1 = game.view.current_visit_id
    game.observe(TEIL)
    view = game.view
    assert view.current_visit_id == v1
    assert view.current_player == "A"
    assert view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert view.board is TEIL


def test_evt_06_unknown_board_never_finalises():
    """EVT-06: UNBEKANNT (Hand verdeckt): keine Finalisierung."""
    game = driver(PLAYERS)
    three_auto_darts(game)
    v1 = game.view.current_visit_id
    game.observe(UNBEKANNT)
    view = game.view
    assert view.current_visit_id == v1
    assert view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert view.board is UNBEKANNT


def test_evt_05_partial_then_empty_finalises_once():
    """EVT-05 / §2: Teilentnahme gefolgt von vollständiger Entnahme schließt genau einmal ab."""
    game = driver(PLAYERS)
    three_auto_darts(game)
    game.observe(TEIL)
    game.observe(LEER)
    assert game.view.current_player == "B"
    game.observe(LEER)
    assert game.view.current_player == "B"


def test_evt_07_short_visit_finalises_without_invented_darts():
    """EVT-07 / DEF-V02-01: Ein Dart, nachweisbar entnommen: einmal final, Dart 2/3 nicht geworfen."""
    game = driver(PLAYERS)
    game.arm()
    dart = game.play_auto("S20")
    assert len(game.visit_darts()) == 1
    assert game.view.board is BELEGT, "automatischer Dart belegt das Board"

    assert game.observe(LEER).status == ACCEPTED
    view = game.view
    assert view.current_player == "B"
    assert view.current_visit_id != dart.visit_id
    assert view.scores["A"] == 481
    assert view.board is LEER
    assert [d for d in view.darts if d.visit_id == dart.visit_id and d.dart_id != dart.dart_id] == []


def test_evt_07_empty_without_prior_occupancy_does_not_finalise():
    """EVT-07 (Gegenfall, DEF-V02-01): Manueller Dart ohne Belegungsnachweis: 'jetzt leer' reicht nicht."""
    game = driver(PLAYERS)
    game.play("S20")
    v1 = game.view.current_visit_id
    game.observe(LEER)
    view = game.view
    assert view.current_visit_id == v1
    assert view.current_player == "A"
    assert view.phase is VisitPhase.OFFEN


def test_evt_07_manual_dart_with_occupancy_proof_finalises():
    """EVT-07 / DEF-V02-01: Mit Belegungsnachweis schließt die Entnahme auch den manuellen Visit."""
    game = driver(PLAYERS)
    game.play("S20")
    game.observe(BELEGT)
    game.observe(LEER)
    assert game.view.current_player == "B"


def test_evt_07_occupancy_of_previous_visit_does_not_count():
    """EVT-07 (Gegenfall): Der Belegungsnachweis muss für diesen Visit vorliegen, nicht für den alten."""
    game = driver(PLAYERS)
    game.throws("S20")
    game.observe(BELEGT)
    game.advance()
    v2 = game.view.current_visit_id
    game.play("S20")
    game.observe(LEER)
    assert game.view.current_visit_id == v2
    assert game.view.current_player == "B"


@pytest.mark.parametrize("boards", [(LEER, LEER), (BELEGT, LEER), (UNBEKANNT, LEER), (TEIL, LEER)])
def test_evt_08_no_darts_means_no_finalisation(boards):
    """EVT-08 und Gegenfall Takeout vor erstem Dart: Keine Wende, keine erfundenen 0-Darts."""
    game = driver(PLAYERS)
    v1 = game.view.current_visit_id
    for board in boards:
        game.observe(board)
    view = game.view
    assert view.current_visit_id == v1
    assert view.current_player == "A"
    assert view.phase is VisitPhase.OFFEN
    assert game.visit_darts() == []
    assert view.scores["A"] == 501


def test_evt_08_user_may_consciously_next_without_darts():
    """EVT-08: Der Nutzer kann bei null Darts bewusst Next benutzen; es entstehen keine Darts."""
    game = driver(PLAYERS)
    game.observe(LEER)
    v1 = game.view.current_visit_id
    assert game.next_player().status == ACCEPTED
    view = game.view
    assert view.current_player == "B"
    assert view.scores["A"] == 501
    assert [dart for dart in view.darts if dart.visit_id == v1] == []


def test_evt_09_next_with_occupied_board_warns_and_keeps_automation_off():
    """EVT-09 / GAME-007/008: Next bei belegtem Board warnt, setzt nicht leer, Automatik bleibt aus."""
    game = driver(PLAYERS)
    game.arm()
    game.play_auto("S20")
    assert game.next_player().status == ACCEPTED
    view = game.view
    assert view.current_player == "B"
    assert view.warnings, "Warnung bei belegtem Board fehlt"
    assert view.board is not LEER
    assert view.armed is False

    before = game.view
    assert_no_effect(before, game, game.auto("S20"), REJECTED)
    assert game.play("S1").score_after == 500, "manuell bleibt bedienbar"


def test_evt_09_new_empty_board_rearms_next_visit():
    """EVT-09: Erst der neue sichere Boardnachweis schaltet die Automatik für v2 scharf."""
    game = driver(PLAYERS)
    game.arm()
    game.play_auto("S20")
    game.next_player()
    assert game.view.armed is False
    game.observe(LEER)
    assert game.view.armed is True
    assert game.auto("S1").status == ACCEPTED


def test_evt_17_manual_game_without_any_observation():
    """EVT-17: Keine Kameras: Dart S20, Next; Score final, Folgespieler ohne Leer-Signal."""
    game = driver(PLAYERS)
    game.play("S20")
    assert game.next_player().status == ACCEPTED
    view = game.view
    assert view.scores["A"] == 481
    assert view.current_player == "B"
    assert view.phase is VisitPhase.OFFEN
    assert view.armed is False


def test_evt_17_explicit_manual_mode():
    """EVT-17 / GAME-001: Auch im Modus MANUELL ist die vollständige Partie möglich."""
    game = solo_at_rest(40)
    game.set_mode(OperatingMode.MANUELL)
    game.play("D20")
    assert game.next_player().status == ACCEPTED
    assert game.view.winner == "A"


def test_game_007_next_closes_open_visit_once():
    """GAME-007 / §2: Next aus OFFEN schließt ab; nicht genutzte Plätze bleiben ungeworfen."""
    game = driver(("A", "B"))
    first = game.play("S20")
    game.advance()
    view = game.view
    assert view.scores["A"] == 481
    assert [dart for dart in view.darts if dart.visit_id == first.visit_id and dart.slot > 1] == []


def test_auto_dart_sets_board_occupied():
    """Schnittstelle: Ein automatisch gebuchter Dart setzt board=BELEGT_VERIFIZIERT."""
    game = driver()
    game.arm()
    assert game.view.board is LEER
    game.play_auto("S20")
    assert game.view.board is BELEGT
    assert game.view.armed is True, "Dart 2 desselben Visits bleibt automatisch möglich"


def test_repeated_empty_observation_without_visit_id_switches_once():
    """I1 / EVT-01: Zweite Leer-Beobachtung ohne visit_id trifft den leeren v2 und wechselt nicht."""
    game = driver(PLAYERS)
    game.arm()
    game.play_auto("S20")
    game.observe(LEER, visit_id=None)
    game.observe(LEER, visit_id=None)
    assert game.view.current_player == "B"
