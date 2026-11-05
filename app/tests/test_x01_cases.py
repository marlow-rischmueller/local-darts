"""Zusatzorakel der Fälle X01-01…19 über die Tabellenwerte hinaus (Verbotene Wirkungen)."""

import pytest

from helpers import ACCEPTED, REJECTED, assert_no_effect, driver, solo_at_rest
from localdarts.game.commands import Source
from localdarts.game.config import InRule, OutRule
from localdarts.game.state import BoardState, MatchStatus, VisitPhase

LOCKED = VisitPhase.VORLAEUFIG_GESPERRT


def test_x01_01_second_dart_counts_sixty_and_no_leg():
    """X01-01: 3 Plätze verbraucht, T20 zählt 60 (nicht 120), noch kein Legsieg."""
    game = driver()
    darts = game.throws("S20", "T20", "S1")
    assert darts[0].score_after - darts[1].score_after == 60
    game.advance()
    assert game.view.scores == {"A": 420}
    assert game.view.legs == {"A": 0}


def test_x01_02_in_opens_with_d20_only():
    """X01-02: Erster S20 senkt den Score nicht; In ab D20 eröffnet."""
    game = driver(in_rule=InRule.DOUBLE)
    game.play("S20")
    assert game.view.in_open is False
    game.play("D20")
    assert game.view.in_open is True
    game.play("T20")
    assert game.view.in_open is True


def test_x01_03_master_in_opens_with_triple():
    """X01-03: Master In erfordert nicht nur Double, T20 öffnet und zählt."""
    game = driver(in_rule=InRule.MASTER, out_rule=OutRule.STRAIGHT)
    assert game.play("S20").score_after == 501
    assert game.view.in_open is False
    assert game.play("T20").score_after == 441
    assert game.view.in_open is True


@pytest.mark.parametrize("closer", ["next", "takeout"])
def test_x01_04_checkout_is_provisional_until_closed(closer):
    """X01-04 / GAME-005: Zwei Plätze ungeworfen, vor Abschluss 0 Legs, danach genau ein Sieg."""
    game = solo_at_rest(40)
    game.play("D20")
    view = game.view
    assert view.provisional_checkout is True
    assert view.legs == {"A": 0}
    assert view.winner is None
    assert view.status is MatchStatus.LAEUFT
    assert len(game.visit_darts()) == 1

    before = game.view
    assert_no_effect(before, game, game.record("S1"), REJECTED)

    game.close_visit(closer)
    assert game.view.legs == {"A": 1}
    assert game.view.winner == "A"
    assert game.view.status is MatchStatus.BEENDET


def test_x01_05_third_dart_stays_unthrown():
    """X01-05: Nach Checkout mit Dart 2 wird kein dritter Wert hinzugezählt."""
    game = solo_at_rest(40)
    game.throws("S20", "D10")
    before = game.view
    assert_no_effect(before, game, game.record("S20"), REJECTED)
    assert len(game.visit_darts()) == 2


def test_x01_06_single_to_zero_never_claims_win():
    """X01-06: 0 durch S20 ist kein Sieg, Rest wieder 40."""
    game = solo_at_rest(40)
    game.throws("S20", "S20")
    assert game.view.provisional_checkout is False
    game.advance()
    assert game.view.legs == {"A": 0}
    assert game.view.winner is None
    assert game.view.scores == {"A": 40}


@pytest.mark.parametrize(
    "darts", [("T20",), ("S20", "D20")], ids=["X01-07", "X01-15"]
)
def test_x01_07_x01_15_rest_is_never_negative(darts):
    """X01-07, X01-15: Kein negatives Restscore, weder am Dart noch im Spielstand."""
    game = solo_at_rest(40)
    thrown = game.throws(*darts)
    assert all(dart.score_after >= 0 for dart in thrown)
    assert thrown[-1].score_after == 40
    assert game.view.scores == {"A": 40}


@pytest.mark.parametrize(
    "out_rule", [OutRule.DOUBLE, OutRule.MASTER], ids=["X01-08", "X01-09"]
)
def test_x01_08_x01_09_rest_one_busts_and_blocks_next_dart(out_rule):
    """X01-08, X01-09: Rest 1 ist Bust; der nächste Dart wird nicht regulär gewertet."""
    game = solo_at_rest(2, out_rule=out_rule)
    game.play("S1")
    assert game.view.phase is LOCKED
    assert game.view.scores == {"A": 2}
    before = game.view
    assert_no_effect(before, game, game.record("D1"), REJECTED)


def test_x01_10_bullseye_is_final_only_after_close():
    """X01-10: D25 auf 50 ist vorläufiger Checkout, final erst durch Abschluss."""
    game = solo_at_rest(50)
    assert game.play("D25").checkout is True
    assert game.view.winner is None
    game.close_visit("next")
    assert game.view.winner == "A"


def test_x01_11_second_outer_bull_is_no_checkout():
    """X01-11: Letzter S25 ist kein Double; kein Checkout gemeldet."""
    game = solo_at_rest(50)
    darts = game.throws("S25", "S25")
    assert darts[-1].checkout is False
    assert darts[-1].bust is True
    assert game.view.provisional_checkout is False


def test_x01_12_triple_finish_under_master_wins():
    """X01-12: T1 auf 3 ist bei Master Out gültig und endet nach Abschluss im Sieg."""
    game = solo_at_rest(3, out_rule=OutRule.MASTER)
    assert game.play("T1").checkout is True
    game.close_visit("takeout")
    assert game.view.winner == "A"


def test_x01_13_straight_out_needs_no_double():
    """X01-13: Straight Out verlangt kein D20."""
    game = solo_at_rest(40, out_rule=OutRule.STRAIGHT)
    assert game.throws("S20", "S20")[-1].checkout is True
    game.close_visit("next")
    assert game.view.winner == "A"


def test_x01_14_two_checkouts_never_count_twice():
    """X01-14: Korrigierter erster Checkout erzeugt nach neuem Finish keinen zweiten Sieg."""
    game = solo_at_rest(40)
    first = game.play("D20")
    game.correct(first.dart_id, "S20")
    game.play("D10")
    game.close_visit("next")
    assert game.view.legs == {"A": 1}


def test_x01_16_three_slots_and_miss_has_no_position():
    """X01-16: 501→501→461, genau 3 Darts, Miss ohne automatische Messkoordinate."""
    game = driver(in_rule=InRule.DOUBLE, out_rule=OutRule.DOUBLE)
    darts = game.throws("S20", "MISS", "D20")
    assert [dart.score_after for dart in darts] == [501, 501, 461]
    assert [dart.slot for dart in darts] == [1, 2, 3]
    assert darts[1].position is None
    assert game.view.phase is LOCKED


def test_x01_19_manual_zero_darts_count_as_attempts():
    """X01-19: Miss, Null, S20: 501, 501, 481; 3 Versuche, 2 ohne Punkte, keine Position.

    Die Schnittstelle kennt für Treffer auf Null nur MISS, daher zweimal MISS.
    """
    game = driver()
    darts = game.throws("MISS", "MISS", "S20", source=Source.MANUELL)
    assert [dart.score_after for dart in darts] == [501, 501, 481]
    assert len(game.visit_darts()) == 3
    assert all(dart.position is None for dart in darts)
    assert all(dart.source is Source.MANUELL for dart in darts)
    assert game.view.phase is LOCKED


def test_x01_08_after_bust_next_visit_is_regular():
    """X01-08: Nach finalem Bust beginnt der nächste Visit mit drei freien Plätzen ab Rest 2."""
    game = solo_at_rest(2)
    game.play("S1")
    game.advance()
    dart = game.play("D1")
    assert dart.slot == 1
    assert dart.checkout is True


def test_game_006_uncertain_dart_counts_and_is_marked():
    """GAME-006 / §2: Unsicherer Dart wird gewertet, verbraucht einen Platz und bleibt markiert."""
    game = driver()
    game.arm()
    outcome = game.auto("T20", uncertain=True, position=(1.0, 2.0))
    assert outcome.status == ACCEPTED
    dart = game.visit_darts()[0]
    assert dart.uncertain is True
    assert dart.score_after == 441
    assert dart.slot == 1
    assert game.view.board is BoardState.BELEGT_VERIFIZIERT


def test_game_006_uncertain_dart_can_cause_provisional_checkout():
    """§2: Aus dem unsicheren Wert folgt gegebenenfalls ein vorläufiger Checkout."""
    game = solo_at_rest(40)
    game.arm()
    game.play_auto("D20", uncertain=True)
    assert game.view.provisional_checkout is True
    assert game.view.phase is LOCKED
    assert game.visit_darts()[0].uncertain is True
