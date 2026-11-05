"""Sicherheitsinvarianten I1–I8 aus Vertrag §1, soweit im reinen Kern prüfbar.

I6 (Schreibfehler) gehört zur Persistenz (PK-02). Geprüft wird hier nur die Vorbedingung:
Der Zustand folgt vollständig aus den gemeldeten Events.
"""

import pytest

from helpers import (
    ACCEPTED,
    MISS_VISIT,
    REJECTED,
    GameDriver,
    assert_no_effect,
    driver,
    rich_config,
    rich_scenario,
    solo_at_rest,
)
from localdarts.game.dart import parse_segment
from localdarts.game.match import Match
from localdarts.game.state import BoardState, MatchStatus

LEER = BoardState.LEER_VERIFIZIERT
BELEGT = BoardState.BELEGT_VERIFIZIERT


@pytest.mark.parametrize(
    "signals",
    [
        ("takeout", "takeout", "next"),
        ("next", "next", "takeout"),
        ("next", "takeout", "next"),
        ("takeout", "next", "takeout"),
    ],
    ids=lambda signals: "-".join(signals),
)
def test_i1_only_one_close_per_visit(signals):
    """I1: Beliebige Folge von Abschlusssignalen für v1 ergibt genau einen Wechsel."""
    game = driver(("A", "B", "C"))
    game.arm()
    for segment in ("S20", "S20", "S20"):
        game.play_auto(segment)
    v1 = game.view.current_visit_id
    for signal in signals:
        if signal == "takeout":
            game.observe(LEER, visit_id=v1)
        else:
            game.next_player(visit_id=v1)
    assert game.view.current_player == "B"
    assert game.view.scores["A"] == 441


def test_i1_checkout_is_counted_once_despite_repeated_close():
    """I1 / §2: Wiederholter Abschluss eines Checkouts erzeugt höchstens einen Legsieg."""
    game = driver(("A", "B"), legs_to_win_set=3)
    finish = game.win_leg("A")
    assert game.view.legs == {"A": 1, "B": 0}
    game.next_player(visit_id=finish[-1].visit_id)
    game.observe(LEER, visit_id=finish[-1].visit_id)
    assert game.view.legs == {"A": 1, "B": 0}
    assert game.view.current_player == "B"


def test_i2_dart_stays_with_original_visit_and_player():
    """I2: Dart gehört seinem Visit und Spieler, auch nach Spielerwechsel und Korrektur."""
    game = driver(("A", "B"))
    dart = game.play("S20")
    assert dart.player == "A"
    assert dart.visit_id == game.view.current_visit_id
    game.advance()
    game.correct(dart.dart_id, "S19")
    for shown in (d for d in game.view.darts if d.dart_id == dart.dart_id):
        assert shown.player == "A"
        assert shown.visit_id == dart.visit_id
        assert shown.slot == dart.slot


def test_i2_new_visit_books_for_current_player():
    """I2: Der Dart des Folgevisits zählt für den Folgespieler und nur für ihn."""
    game = driver(("A", "B"))
    game.play("S20")
    game.advance()
    dart = game.play("T20")
    assert dart.player == "B"
    game.advance()
    assert game.view.scores == {"A": 481, "B": 441}


def test_i3_provisional_display_claims_no_final_win():
    """I3: Vorläufiger Checkout mitten im Match: kein Sieger, kein Leg, kein Spielerwechsel."""
    game = driver(("A", "B"), legs_to_win_set=2)
    for _ in range(2):
        game.throws("T20", "T20", "T20")
        game.advance()
        game.throws(*MISS_VISIT)
        game.advance()
    # Unabhängig gerechnet: 501 -180 -180 = 141; -51 (T17) = 90; -50 (D25) = 40; D20 = 0.
    assert game.throws("T17", "D25", "D20")[-1].checkout is True
    view = game.view
    assert view.provisional_checkout is True
    assert view.legs == {"A": 0, "B": 0}
    assert view.winner is None
    assert view.current_player == "A"
    assert view.status is MatchStatus.LAEUFT


def test_i3_provisional_match_point_keeps_match_running():
    """I3: Auch der letzte Checkout des Matches bleibt bis zum Abschluss vorläufig."""
    game = solo_at_rest(40)
    game.arm()
    game.play_auto("D20")
    view = game.view
    assert view.provisional_checkout is True
    assert view.status is MatchStatus.LAEUFT
    assert view.winner is None
    assert view.legs == {"A": 0}


def test_i4_no_silent_automatic_booking_without_arming():
    """I4: Ohne armed keine automatische Buchung."""
    game = driver()
    before = game.view
    assert_no_effect(before, game, game.auto("T20"), REJECTED)


def test_i4_automatic_dart_needs_valid_visit():
    """I4: Auch scharf geschaltet braucht ein automatischer Dart eine gültige Zuordnung."""
    game = driver()
    game.arm()
    before = game.view
    assert_no_effect(before, game, game.auto("T20", visit_id="fremd"), REJECTED)


def test_i5_manual_next_is_no_board_empty_confirmation():
    """I5: Next bestätigt kein leeres Board."""
    game = driver(("A", "B"))
    game.play("S20")
    game.observe(BELEGT)
    assert game.next_player().status == ACCEPTED
    view = game.view
    assert view.board is not LEER
    assert view.armed is False


def test_i6_precondition_state_follows_from_reported_events():
    """I6-Vorbedingung: Start-Events plus Outcome.events genügen zur Wiederherstellung."""
    game = GameDriver(rich_config())
    log = list(game.match.events)
    game.after_send = lambda _command, outcome: log.extend(outcome.events)
    rich_scenario(game)
    assert Match.replay(tuple(log)).state() == game.view


def test_i7_measurement_and_correction_stay_distinguishable():
    """I7: Rohsegment, gültiges Segment und Korrekturkennzeichen bleiben getrennt."""
    game = driver()
    game.arm()
    dart = game.play_auto("T20", position=(5.0, 6.0))
    game.correct(dart.dart_id, "T19")
    shown = game.visit_darts()[0]
    assert shown.raw_segment == parse_segment("T20")
    assert shown.segment == parse_segment("T19")
    assert shown.corrected is True
    assert tuple(shown.position) == (5.0, 6.0)


def test_i8_log_is_append_only_across_all_paths():
    """I8: Kein Pfad entfernt oder verändert frühere Events, auch nicht der Konflikt."""
    game = GameDriver(rich_config())
    previous = [game.match.events]

    def check(_command, _outcome):
        events = game.match.events
        assert events[: len(previous[0])] == previous[0]
        previous[0] = events

    game.after_send = check
    rich_scenario(game)
    assert game.view.status is MatchStatus.HISTORISCH_KONFLIKT
