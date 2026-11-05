"""Legs, Sets, Startfolge und Matchende (X01-17, EVT-12, GAME-001/003, DEF-V02-05)."""

import pytest

from helpers import REJECTED, assert_no_effect, driver
from localdarts.game.commands import Source
from localdarts.game.config import InRule
from localdarts.game.state import BoardState, MatchStatus, OperatingMode


def test_x01_17_best_of_three():
    """X01-17 / GAME-003: Legs 1/0, 1/1, 2/1; A gewinnt erst mit Leg 3; Starter A, B, A."""
    game = driver(("A", "B"), legs_to_win_set=2)
    assert game.view.current_player == "A"
    assert (game.view.leg_number, game.view.set_number) == (1, 1)

    game.win_leg("A")
    view = game.view
    assert view.legs == {"A": 1, "B": 0}
    assert view.current_player == "B"
    assert view.leg_number == 2
    assert view.status is MatchStatus.LAEUFT
    assert view.winner is None

    game.win_leg("B")
    view = game.view
    assert view.legs == {"A": 1, "B": 1}
    assert view.current_player == "A"
    assert view.leg_number == 3
    assert view.winner is None

    game.win_leg("A")
    view = game.view
    assert view.legs == {"A": 2, "B": 1}
    assert view.status is MatchStatus.BEENDET
    assert view.winner == "A"


def test_x01_17_no_fourth_leg_after_match_end():
    """X01-17 (Gegenfall): Nach abgeschlossenem Match startet kein Leg 4."""
    game = driver(("A", "B"), legs_to_win_set=2)
    game.win_leg("A")
    game.win_leg("A")
    view = game.view
    assert view.status is MatchStatus.BEENDET
    assert view.leg_number == 2
    assert_no_effect(view, game, game.record("S20"), REJECTED)


@pytest.mark.parametrize(
    "checkout",
    [("D20",), ("S20", "D10"), ("S10", "S10", "D10")],
    ids=["dart-1", "dart-2", "dart-3"],
)
def test_game_003_checkout_on_each_dart(checkout):
    """GAME-003 / §3: Checkout an Dart 1/2/3: kein nachgelegter Platz, Folgeleg startet regulär."""
    game = driver(("A", "B"), legs_to_win_set=2)
    thrown = game.win_leg("A", checkout=checkout)
    assert len(thrown) == len(checkout)
    assert thrown[-1].checkout is True
    view = game.view
    assert view.legs == {"A": 1, "B": 0}
    assert view.current_player == "B", "Starter hängt nicht am Finish-Dart (DEF-V02-05)"
    assert view.scores == {"A": 501, "B": 501}
    assert game.play("S20").slot == 1


def test_leg_01_new_leg_resets_scores_and_in_status():
    """LEG-01 / §2: Neues Leg: Score = Start, In-Status und Darts frisch."""
    game = driver(("A",), in_rule=InRule.DOUBLE, legs_to_win_set=2)
    # Unabhängig gerechnet: 501 -40 -60 -60 = 341; -180 = 161; -60 -51 = 50; -50 (D25) = 0.
    game.throws("D20", "T20", "T20")
    game.advance()
    game.throws("T20", "T20", "T20")
    game.advance()
    game.throws("T20", "T17", "D25")
    game.advance()

    view = game.view
    assert view.legs == {"A": 1}
    assert view.scores == {"A": 501}
    assert view.visit_start_score == 501
    assert view.in_open is False
    assert game.visit_darts() == []
    assert game.play("S20").score_after == 501
    assert game.play("D20").score_after == 461


@pytest.mark.parametrize(
    "winners",
    [("A", "A", "A", "A"), ("C", "C", "C", "C"), ("B", "A", "C", "B")],
    ids=["immer-A", "immer-C", "gemischt"],
)
def test_def_v02_05_starters_rotate_independent_of_winner(winners):
    """DEF-V02-05: Starter rotieren je Leg über die feste Folge, egal wer gewonnen hat."""
    game = driver(("A", "B", "C"), legs_to_win_set=5)
    starters = []
    for winner in winners:
        starters.append(game.view.current_player)
        game.win_leg(winner)
    starters.append(game.view.current_player)
    assert starters == ["A", "B", "C", "A", "B"]


def test_def_v02_05_four_players_rotate():
    """DEF-V02-05: Auch vier Spieler rotieren vollständig."""
    game = driver(("A", "B", "C", "D"), legs_to_win_set=9)
    starters = []
    for _ in range(5):
        starters.append(game.view.current_player)
        game.win_leg("D")
    assert starters == ["A", "B", "C", "D", "A"]


def test_def_v02_05_turn_order_within_leg_follows_starter():
    """DEF-V02-05: In Leg 2 läuft die Reihenfolge B, C, A."""
    game = driver(("A", "B", "C"), legs_to_win_set=2)
    game.win_leg("A")
    order = []
    for _ in range(4):
        order.append(game.view.current_player)
        game.advance()
    assert order == ["B", "C", "A", "B"]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_game_001_turn_rotation_and_unique_visits(count):
    """GAME-001: 1 bis 4 Spieler ziehen reihum; jeder Visit hat eine eigene ID."""
    players = tuple("ABCD"[:count])
    game = driver(players)
    order = []
    visits = []
    for _ in range(count * 2):
        order.append(game.view.current_player)
        visits.append(game.view.current_visit_id)
        game.play("S1")
        game.advance()
    assert order == list(players) * 2
    assert len(set(visits)) == len(visits)


def test_game_001_solo_game_ends_regularly():
    """GAME-001: Solo-Partie läuft vollständig bis zum Sieg."""
    game = driver(("A",))
    game.win_leg("A")
    assert game.view.winner == "A"
    assert game.view.status is MatchStatus.BEENDET


def test_set_01_two_sets_with_two_legs_each():
    """SET-01 / §3: Pro Set eigene Siegerzählung; Match endet mit dem zweiten Set."""
    game = driver(("A", "B"), legs_to_win_set=2, sets_to_win_match=2)
    game.win_leg("A")
    view = game.view
    assert view.legs == {"A": 1, "B": 0}
    assert view.sets == {"A": 0, "B": 0}
    assert view.set_number == 1

    game.win_leg("A")
    view = game.view
    assert view.sets == {"A": 1, "B": 0}
    assert view.legs == {"A": 0, "B": 0}, "Legs zählen je Set neu"
    assert view.set_number == 2
    assert view.status is MatchStatus.LAEUFT
    assert view.winner is None

    game.win_leg("A")
    game.win_leg("A")
    view = game.view
    assert view.sets == {"A": 2, "B": 0}
    assert view.status is MatchStatus.BEENDET
    assert view.winner == "A"


def test_set_02_one_leg_sets_best_of_three_sets():
    """SET-02: Sets zu je einem Leg; 1:0, 1:1, 2:1."""
    game = driver(("A", "B"), legs_to_win_set=1, sets_to_win_match=2)
    game.win_leg("A")
    assert game.view.sets == {"A": 1, "B": 0}
    game.win_leg("B")
    assert game.view.sets == {"A": 1, "B": 1}
    assert game.view.status is MatchStatus.LAEUFT
    game.win_leg("A")
    assert game.view.sets == {"A": 2, "B": 1}
    assert game.view.winner == "A"


def test_set_03_loser_of_first_set_can_turn_the_match():
    """SET-03: Legs und Sets werden unabhängig je Spieler geführt."""
    game = driver(("A", "B"), legs_to_win_set=2, sets_to_win_match=2)
    for winner in ("A", "B", "A"):
        game.win_leg(winner)
    assert game.view.sets == {"A": 1, "B": 0}
    for winner in ("B", "B", "B", "B"):
        game.win_leg(winner)
    view = game.view
    assert view.sets == {"A": 1, "B": 2}
    assert view.winner == "B"
    assert view.status is MatchStatus.BEENDET


def test_set_04_best_of_five_legs():
    """SET-04 / GAME-003: Best of 5 endet mit dem dritten gewonnenen Leg."""
    game = driver(("A", "B"), legs_to_win_set=3)
    for winner in ("A", "B", "A", "B"):
        game.win_leg(winner)
    assert game.view.status is MatchStatus.LAEUFT
    game.win_leg("B")
    assert game.view.legs == {"A": 2, "B": 3}
    assert game.view.winner == "B"


LATE_COMMANDS = {
    "takeout": lambda game, visit: game.observe(BoardState.LEER_VERIFIZIERT, visit_id=visit),
    "belegt": lambda game, visit: game.observe(BoardState.BELEGT_VERIFIZIERT, visit_id=visit),
    "bot-dart": lambda game, visit: game.record("T20", source=Source.BOT, visit_id=visit),
    "auto-dart": lambda game, visit: game.record("T20", source=Source.AUTOMATISCH, visit_id=visit),
    "manuell-dart": lambda game, visit: game.record("T20", visit_id=visit),
    "next": lambda game, visit: game.next_player(visit_id=visit),
    "modus": lambda game, _visit: game.set_mode(OperatingMode.PAUSE),
    "abbruch": lambda game, _visit: game.abort(),
}


@pytest.mark.parametrize("name", list(LATE_COMMANDS))
def test_evt_12_finished_match_rejects_everything_but_correction(name):
    """EVT-12: Spätes Takeout/Bot/Scoring: Sieger, Legs und Statistik bleiben unverändert."""
    game = driver(("A", "B"))
    finish = game.win_leg("A")
    before = game.view
    assert before.status is MatchStatus.BEENDET
    outcome = LATE_COMMANDS[name](game, finish[-1].visit_id)
    assert_no_effect(before, game, outcome, REJECTED)
    assert game.view.winner == "A"
    assert game.view.legs == {"A": 1, "B": 0}
