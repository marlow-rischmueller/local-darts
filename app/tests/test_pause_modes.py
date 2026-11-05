"""Betriebsmodus, Pause, Scharfschaltung, Abbruch (EVT-10, GAME-BASE-001/003, GAME-008, DEF-V02-03)."""

import pytest

from helpers import ACCEPTED, REJECTED, assert_no_effect, driver, solo_at_rest
from localdarts.game.commands import Source
from localdarts.game.state import BoardState, MatchStatus, OperatingMode, VisitPhase

FREE = OperatingMode.AUTOMATIK_FREI
LOCKED_AUTO = OperatingMode.AUTOMATIK_GESPERRT
MANUAL = OperatingMode.MANUELL
PAUSE = OperatingMode.PAUSE
RECOVERY = OperatingMode.RECOVERY_PRUEFUNG

LEER = BoardState.LEER_VERIFIZIERT
BELEGT = BoardState.BELEGT_VERIFIZIERT


def armed_game():
    game = driver(("A", "B"))
    game.arm()
    return game


def paused_after_one_dart():
    game = armed_game()
    dart = game.play_auto("S20")
    game.set_mode(PAUSE)
    return game, dart


# Scharfschaltung


def test_arm_01_not_armed_at_match_start():
    """ARM-01 / Schnittstelle: Beim Matchstart ist armed falsch, automatische Darts werden abgewiesen."""
    game = driver()
    assert game.view.armed is False
    before = game.view
    assert_no_effect(before, game, game.auto("S20"), REJECTED)


def test_arm_02_empty_board_arms_at_start():
    """ARM-02 / Schnittstelle: Beim Matchstart macht ObserveBoard(LEER) die Automatik scharf."""
    game = armed_game()
    assert game.view.armed is True
    assert game.view.board is LEER
    assert game.auto("S20").status == ACCEPTED


@pytest.mark.parametrize("board", [BoardState.TEILENTNAHME, BoardState.UNBEKANNT, BELEGT])
def test_arm_03_other_observations_do_not_arm_at_start(board):
    """ARM-03 / I4: Ohne verifiziert leeres Board bleibt die Automatik beim Start aus."""
    game = driver()
    if game.view.mode is not FREE:
        game.set_mode(FREE)
    game.observe(board)
    assert game.view.armed is False


@pytest.mark.parametrize("mode", [LOCKED_AUTO, MANUAL, PAUSE, RECOVERY])
def test_arm_04_automatic_dart_rejected_outside_free_mode(mode):
    """ARM-04 / I4: Außerhalb von AUTOMATIK_FREI ist nichts scharf, automatische Darts abgewiesen."""
    game = armed_game()
    game.set_mode(mode)
    before = game.view
    assert before.armed is False
    assert_no_effect(before, game, game.auto("S20"), REJECTED)


@pytest.mark.parametrize("mode", [LOCKED_AUTO, MANUAL, RECOVERY])
def test_arm_05_empty_board_does_not_arm_outside_free_mode(mode):
    """ARM-05: Boardnachweis allein hebt den Modus nicht auf."""
    game = driver()
    if game.view.mode is not mode:
        game.set_mode(mode)
    game.observe(LEER)
    assert game.view.armed is False


def test_arm_06_returning_to_free_needs_new_board_proof():
    """ARM-06 / §2: Reaktivierung erst nach neuer Boardprüfung, nicht durch den Moduswechsel."""
    game = armed_game()
    game.set_mode(LOCKED_AUTO)
    game.set_mode(FREE)
    assert game.view.armed is False
    game.observe(LEER)
    assert game.view.armed is True


@pytest.mark.parametrize("mode", [FREE, LOCKED_AUTO, MANUAL, RECOVERY])
def test_mode_01_manual_dart_allowed_outside_pause(mode):
    """MODE-01 / §1: Manuelle Darts sind in jedem Betriebsmodus außer PAUSE erlaubt."""
    game = driver()
    if game.view.mode is not mode:
        game.set_mode(mode)
    assert game.play("S20").score_after == 481
    assert game.play("S20", source=Source.MANUELL).score_after == 461


def test_mode_02_mode_does_not_touch_phase_or_board():
    """MODE-02 / GAME-BASE-001: Modus, Wertungsphase und Board sind unabhängige Dimensionen."""
    game = armed_game()
    game.play_auto("S20")
    before = game.view
    game.set_mode(LOCKED_AUTO)
    view = game.view
    assert view.mode is LOCKED_AUTO
    assert view.phase is before.phase
    assert view.board is before.board
    assert view.scores == before.scores
    assert view.current_visit_id == before.current_visit_id


def test_mode_03_board_observation_does_not_touch_mode():
    """MODE-03 / GAME-BASE-001: Eine Boardbeobachtung ändert den Betriebsmodus nicht."""
    game = armed_game()
    mode = game.view.mode
    game.observe(BoardState.UNBEKANNT)
    assert game.view.mode is mode


# Pause


@pytest.mark.parametrize(
    "source", [Source.AUTOMATISCH, Source.MANUELL], ids=["automatisch", "manuell"]
)
def test_pause_01_darts_rejected(source):
    """PAUSE-01 / GAME-BASE-003: Im Pausenmodus werden automatische und manuelle Darts abgewiesen."""
    game, _dart = paused_after_one_dart()
    before = game.view
    assert before.mode is PAUSE
    assert_no_effect(before, game, game.record("S20", source=source), REJECTED)


@pytest.mark.parametrize(
    ("darts", "phase"),
    [
        (("S20",), VisitPhase.OFFEN),
        (("S20", "S20", "S20"), VisitPhase.VORLAEUFIG_GESPERRT),
    ],
    ids=["offen", "gesperrt"],
)
def test_pause_02_phase_and_score_are_kept(darts, phase):
    """PAUSE-02 / §2: Pause behält Bewertungsphase und Score, auch nach der Rückkehr."""
    game = armed_game()
    for segment in darts:
        game.play_auto(segment)
    visit = game.view.current_visit_id
    rest = game.visit_darts()[-1].score_after

    game.set_mode(PAUSE)
    assert game.view.phase is phase
    game.set_mode(FREE)
    assert game.view.phase is phase
    assert game.view.current_visit_id == visit
    assert game.visit_darts()[-1].score_after == rest


def test_pause_03_takeout_during_pause_does_not_finalise():
    """PAUSE-03 / §2: 'Score fixieren, Bewertungsphase beibehalten' gilt auch für Entnahmen."""
    game, dart = paused_after_one_dart()
    game.observe(LEER)
    view = game.view
    assert view.current_visit_id == dart.visit_id
    assert view.current_player == "A"
    assert view.phase is VisitPhase.OFFEN


def test_evt_10_resume_does_not_arm_silently():
    """EVT-10 / GAME-BASE-003: Rückkehr ohne Boardprüfung: kein stilles Dart 2."""
    game, _dart = paused_after_one_dart()
    game.set_mode(FREE)
    before = game.view
    assert before.armed is False
    assert_no_effect(before, game, game.auto("S20"), REJECTED)
    assert len(game.visit_darts()) == 1


def test_evt_10_matching_occupied_board_rearms_open_visit():
    """EVT-10 / Schnittstelle: Passendes BELEGT für den offenen Visit schaltet wieder scharf."""
    game, dart = paused_after_one_dart()
    game.set_mode(FREE)
    game.observe(BELEGT, visit_id=dart.visit_id)
    assert game.view.armed is True
    assert game.play_auto("S19").slot == 2


@pytest.mark.parametrize("board", [BoardState.TEILENTNAHME, BoardState.UNBEKANNT])
def test_evt_10_unclear_board_does_not_rearm(board):
    """EVT-10 (Gegenfall): Unklare Beobachtung nach der Pause schaltet nicht scharf."""
    game, _dart = paused_after_one_dart()
    game.set_mode(FREE)
    game.observe(board)
    assert game.view.armed is False


def test_evt_10_manual_choice_after_resume():
    """EVT-10: Nach der Pause ist die manuelle Wahl ohne Boardprüfung möglich."""
    game, _dart = paused_after_one_dart()
    game.set_mode(FREE)
    assert game.play("S19").slot == 2


def test_pause_04_empty_visit_rearms_with_empty_board():
    """PAUSE-04 / Schnittstelle: Visit ohne Dart: ObserveBoard(LEER) schaltet nach der Pause scharf."""
    game = armed_game()
    game.set_mode(PAUSE)
    game.set_mode(FREE)
    assert game.view.armed is False
    game.observe(LEER)
    assert game.view.armed is True


def test_pause_05_occupied_board_without_dart_does_not_rearm():
    """PAUSE-05 / §2: Belegung ohne Dart im Visit ist nicht passend (Würfe nicht rückdatieren)."""
    game = armed_game()
    game.set_mode(PAUSE)
    game.set_mode(FREE)
    game.observe(BELEGT)
    assert game.view.armed is False


# Abbruch


def test_def_v02_03_abort_has_own_status_and_no_winner():
    """DEF-V02-03: Abbruch ergibt ABGEBROCHEN ohne Sieger, Treffer bleiben im Log."""
    game = driver(("A", "B"))
    game.play("S20")
    events = game.match.events
    assert game.abort().status == ACCEPTED
    view = game.view
    assert view.status is MatchStatus.ABGEBROCHEN
    assert view.winner is None
    assert view.legs == {"A": 0, "B": 0}
    assert game.match.events[: len(events)] == events


def test_def_v02_03_abort_during_provisional_checkout_gives_no_leg():
    """DEF-V02-03 / I3: Abbruch wandelt einen vorläufigen Checkout nicht in einen Sieg."""
    game = solo_at_rest(40)
    game.play("D20")
    game.abort()
    view = game.view
    assert view.status is MatchStatus.ABGEBROCHEN
    assert view.legs == {"A": 0}
    assert view.winner is None


def test_def_v02_03_abort_keeps_won_legs():
    """DEF-V02-03: Bereits gewonnene Legs bleiben, ohne dadurch einen Sieger zu erzeugen."""
    game = driver(("A", "B"), legs_to_win_set=2)
    game.win_leg("A")
    game.abort()
    view = game.view
    assert view.legs == {"A": 1, "B": 0}
    assert view.winner is None
