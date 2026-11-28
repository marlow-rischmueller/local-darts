"""PK-05 Teil b: Zustandsautomat mit injizierten Zeiten (EVT-05, 06, 07, 15)."""
from __future__ import annotations

import dataclasses
import inspect
import statistics
import time

import cv2
import numpy as np
import pytest

from localdarts_vision.detection import (
    BoardChanged,
    BoardObservation,
    DartDetected,
    DartQuality,
    DetectionMachine,
    MachineConfig,
)
from machine_helpers import CAMERAS, DT, EMPTY, S3, S6, S11, S20, Dart, Scene, Sim, make_calibrations, render_all

SETTLE = 0.3
CONFIRM = 0.6
# Lang genug für Ruhe plus Auswertung.
AFTER_SETTLE = SETTLE + 0.3
AFTER_CONFIRM = CONFIRM + 0.5
STATES = {"RUHE", "BEWEGUNG", "BEREIT_ZUR_AUSWERTUNG", "ENTNAHME", "GESPERRT"}
EPS = 1e-9


def hits(events) -> list[DartDetected]:
    return [e for e in events if isinstance(e, DartDetected)]


def boards(events, board: BoardObservation) -> list[BoardChanged]:
    return [e for e in events if isinstance(e, BoardChanged) and e.board is board]


def start(seed: int = 3) -> Sim:
    """Automat mit Leer-Referenz nach eingeschwungener Ruhe; Ereignisse des Anlaufs zählen nicht."""
    sim = Sim(DetectionMachine(make_calibrations(), MachineConfig(settle_s=SETTLE, empty_confirm_s=CONFIRM)), seed)
    sim.set_reference()
    sim.hold(EMPTY, AFTER_CONFIRM)
    sim.events.clear()
    return sim


@pytest.mark.parametrize("reset", [False, True], ids=["ohne_reset", "reset_visit"])
@pytest.mark.parametrize("occupied", [False, True], ids=["wieder_leer", "dart_steckt"])
def test_empty_motion_requires_fresh_confirmation_without_duplicate_board(reset, occupied):
    """PK-08b Review 3: LEER bleibt als Zustand, seine Bestätigung muss neu entstehen."""
    sim = start()
    assert sim.machine.confirmed_empty
    # Nur ein bewegtes Bild: keine Abdeckungsauswertung, Board bleibt LEER.
    sim.hold(Scene(hand=True), DT)
    assert sim.machine.board is BoardObservation.LEER
    assert not sim.machine.confirmed_empty
    if reset:
        sim.machine.reset_visit()
    scene = Scene((S20,)) if occupied else EMPTY
    sim.hold(scene, CONFIRM - DT)
    assert not sim.machine.confirmed_empty
    assert boards(sim.events, BoardObservation.LEER) == []
    sim.hold(scene, AFTER_CONFIRM)
    assert sim.machine.confirmed_empty is (not occupied)
    assert boards(sim.events, BoardObservation.LEER) == []
    if occupied:
        assert sim.machine.board is BoardObservation.BELEGT


def throw(sim: Sim, *darts: Dart) -> tuple[Dart, ...]:
    on_board: tuple[Dart, ...] = ()
    for dart in darts:
        on_board = (*on_board, dart)
        sim.hold(Scene(on_board), AFTER_SETTLE)
    return on_board


def assert_near(event: DartDetected, dart: Dart, label: str) -> None:
    assert event.dart.quality is not DartQuality.KEIN_TREFFER
    assert event.dart.segment == label
    assert abs(event.dart.x_mm - dart.x) <= 10.0 and abs(event.dart.y_mm - dart.y) <= 10.0


# --- Treffer ---------------------------------------------------------------------------------


def test_one_dart_is_reported_exactly_once() -> None:
    sim = start()
    sim.hold(Scene((S20,)), 2.0)
    assert len(hits(sim.events)) == 1
    assert_near(hits(sim.events)[0], S20, "S20")
    assert sim.machine.state == "RUHE"


def test_three_fast_darts_without_loss_or_duplicate() -> None:
    sim = start()
    gap = SETTLE + 0.2  # jeder Dart landet kurz nach Ablauf der Ruhezeit des vorigen
    on_board: tuple[Dart, ...] = ()
    for dart in (S20, S6, S3):
        on_board = (*on_board, dart)
        sim.hold(Scene(on_board), gap)
    sim.hold(Scene(on_board), 1.0)
    found = hits(sim.events)
    assert [e.dart.segment for e in found] == ["S20", "S6", "S3"]
    assert found[0].at < found[1].at < found[2].at


@pytest.mark.parametrize("flight_s", [DT, 0.2])
def test_bounce_gives_no_hit(flight_s: float) -> None:
    """Der Dart ist kurz sichtbar und fällt ab; das Board ist danach unverändert."""
    sim = start()
    sim.hold(Scene((S20,)), flight_s)
    sim.hold(EMPTY, 1.5)
    assert hits(sim.events) == []


def test_bounce_with_old_dart_gives_no_new_hit() -> None:
    sim = start()
    on_board = throw(sim, S20)
    sim.hold(Scene((*on_board, S6)), DT)
    sim.hold(Scene(on_board), 1.5)
    assert len(hits(sim.events)) == 1


def test_hit_comes_only_after_settle_time() -> None:
    sim = start()
    first_change = sim.now
    early = sim.hold(Scene((S20,)), SETTLE - 2 * DT)
    assert hits(early) == []
    assert sim.machine.state == "BEWEGUNG"
    sim.hold(Scene((S20,)), 1.0)
    found = hits(sim.events)
    assert len(found) == 1
    assert first_change + SETTLE - EPS <= found[0].at <= first_change + SETTLE + 0.3


def test_ongoing_motion_delays_the_hit() -> None:
    """Solange sich das Bild ändert, läuft die Ruhezeit nicht ab."""
    sim = start()
    for azimuth in (150.0, 200.0, 140.0, 210.0, 160.0, 190.0, 145.0, 205.0):
        assert hits(sim.hold(Scene((Dart(0.0, 130.0, azimuth_deg=azimuth),)), DT)) == []
    last_change = sim.now
    sim.hold(Scene((S20,)), 1.0)
    found = hits(sim.events)
    assert len(found) == 1
    assert found[0].at >= last_change + SETTLE - EPS


def test_wobbling_old_dart_is_not_a_new_dart() -> None:
    sim = start()
    throw(sim, S20)
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=26.0, azimuth_deg=170.0),)), 1.5)
    assert len(hits(sim.events)) == 1


def test_old_dart_wobbled_by_new_dart_gives_exactly_the_new_one() -> None:
    sim = start()
    throw(sim, S20)
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=26.0, azimuth_deg=170.0), S6)), 1.5)
    found = hits(sim.events)
    assert [e.dart.segment for e in found] == ["S20", "S6"]
    assert_near(found[1], S6, "S6")


# --- Hand (EVT-06) ---------------------------------------------------------------------------


def test_static_hand_gives_unknown_without_empty() -> None:
    sim = start()
    on_board = throw(sim, S20, S6, S3)
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True), 3.0)
    assert boards(sim.events, BoardObservation.UNBEKANNT)
    assert boards(sim.events, BoardObservation.LEER) == []
    assert hits(sim.events) == []


def test_moving_hand_gives_neither_hit_nor_empty() -> None:
    sim = start()
    on_board = throw(sim, S20, S6, S3)
    sim.events.clear()
    for i in range(30):
        sim.hold(Scene(on_board, hand=True, hand_shift_px=(i % 5) * 12), DT)
    assert boards(sim.events, BoardObservation.LEER) == []
    assert hits(sim.events) == []


def test_hand_on_one_camera_while_others_look_empty_is_not_empty() -> None:
    """EVT-06: Das Bild wirkt in zwei Kameras leer, die dritte ist verdeckt."""
    sim = start()
    on_board = throw(sim, S20, S6, S3)
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True, hand_on=("S20",), hidden_on=("S16", "S15")), 3.0)
    assert boards(sim.events, BoardObservation.UNBEKANNT)
    assert boards(sim.events, BoardObservation.LEER) == []
    assert hits(sim.events) == []


def test_hand_leaving_with_all_darts_in_place_reports_nothing_new() -> None:
    sim = start()
    on_board = throw(sim, S20, S6, S3)
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True), 1.5)
    sim.hold(Scene(on_board), 2.0)
    assert boards(sim.events, BoardObservation.LEER) == []
    assert boards(sim.events, BoardObservation.TEILENTNAHME) == []
    assert hits(sim.events) == []


def test_hand_over_empty_board_gives_no_hit() -> None:
    sim = start()
    sim.hold(Scene(hand=True), 1.0)
    sim.hold(EMPTY, 1.5)
    assert hits(sim.events) == []


# --- Entnahme (EVT-05, EVT-07) ---------------------------------------------------------------


@pytest.mark.parametrize("darts", [(S20,), (S20, S6, S3)], ids=["ein_dart", "drei_darts"])
def test_full_removal_gives_empty_exactly_once(darts) -> None:
    sim = start()
    on_board = throw(sim, *darts)
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True), 0.8)
    gone = sim.now
    sim.hold(EMPTY, 4.0)
    empty = boards(sim.events, BoardObservation.LEER)
    assert len(empty) == 1
    assert empty[0].at >= gone + CONFIRM - EPS
    assert hits(sim.events) == []


def test_removal_without_visible_hand_gives_empty_once() -> None:
    sim = start()
    throw(sim, S20, S6)
    sim.events.clear()
    sim.hold(EMPTY, 3.0)
    assert len(boards(sim.events, BoardObservation.LEER)) == 1
    assert hits(sim.events) == []


def test_empty_needs_uninterrupted_confirmation() -> None:
    sim = start()
    on_board = throw(sim, S20)
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True), 0.8)
    sim.hold(EMPTY, CONFIRM - 2 * DT)
    sim.hold(Scene(hand=True), 0.5)
    assert boards(sim.events, BoardObservation.LEER) == []
    sim.hold(EMPTY, 2.0)
    assert len(boards(sim.events, BoardObservation.LEER)) == 1


@pytest.mark.parametrize("left", [(S3,), (S6, S3)], ids=["einer_steckt", "zwei_stecken"])
def test_partial_removal_gives_partial_without_empty(left) -> None:
    sim = start()
    on_board = throw(sim, S20, S6, S3)
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True), 0.8)
    sim.hold(Scene(left), 4.0)
    assert len(boards(sim.events, BoardObservation.TEILENTNAHME)) == 1
    assert boards(sim.events, BoardObservation.LEER) == []
    assert hits(sim.events) == []


def test_empty_after_partial_removal() -> None:
    sim = start()
    on_board = throw(sim, S20, S6, S3)
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True), 0.8)
    sim.hold(Scene((S3,)), 2.0)
    sim.hold(Scene((S3,), hand=True), 0.8)
    sim.hold(EMPTY, 3.0)
    assert len(boards(sim.events, BoardObservation.LEER)) == 1


# --- Fehlende Bilder (EVT-15) ----------------------------------------------------------------


def test_frames_none_gives_unknown_and_no_empty() -> None:
    sim = start()
    sim.hold_none(2.0)
    assert boards(sim.events, BoardObservation.UNBEKANNT)
    assert boards(sim.events, BoardObservation.LEER) == []
    assert hits(sim.events) == []


def test_frames_none_event_on_first_call() -> None:
    sim = start()
    assert boards(sim.hold_none(DT), BoardObservation.UNBEKANNT)


@pytest.mark.parametrize("missing", list(CAMERAS))
def test_missing_camera_gives_unknown_and_no_hit(missing: str) -> None:
    sim = start()
    sim.hold(Scene((S20,)), 1.5, drop=(missing,))
    assert boards(sim.events, BoardObservation.UNBEKANNT)
    assert boards(sim.events, BoardObservation.LEER) == []
    assert hits(sim.events) == []


def test_empty_dict_counts_as_missing_cameras() -> None:
    sim = start()
    sim.hold_frames({}, 1.0)
    assert boards(sim.events, BoardObservation.UNBEKANNT)
    assert hits(sim.events) == []


def test_missing_camera_blocks_empty_even_if_others_are_empty() -> None:
    sim = start()
    throw(sim, S20, S6)
    sim.events.clear()
    sim.hold(EMPTY, 3.0, drop=("S20",))
    assert boards(sim.events, BoardObservation.LEER) == []
    back = sim.now
    sim.hold(EMPTY, 2.0)
    empty = boards(sim.events, BoardObservation.LEER)
    assert len(empty) == 1
    assert empty[0].at >= back + CONFIRM - EPS


# --- Zeit ------------------------------------------------------------------------------------


def test_time_alone_never_gives_empty_with_darts_on_board() -> None:
    sim = start()
    on_board = throw(sim, S20, S6)
    sim.events.clear()
    sim.hold(Scene(on_board), 3.0)
    sim.index += 100_000  # großer Zeitsprung ohne Bilder
    sim.hold(Scene(on_board), 3.0)
    assert sim.events == []


def test_time_alone_never_gives_empty_with_hand_or_without_frames() -> None:
    sim = start()
    on_board = throw(sim, S20)
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True), 1.5)
    sim.index += 100_000
    sim.hold(Scene(on_board, hand=True), 1.5)
    sim.hold_none(1.0)
    sim.index += 100_000
    sim.hold_none(1.0)
    assert boards(sim.events, BoardObservation.LEER) == []


# --- Rückkehr in die Ruhe, reset_visit --------------------------------------------------------


def test_returns_to_rest_after_removal_and_detects_again() -> None:
    sim = start()
    on_board = throw(sim, S20)
    sim.hold(Scene(on_board, hand=True), 0.8)
    sim.hold(EMPTY, 2.0)
    assert sim.machine.state == "RUHE"
    sim.machine.reset_visit()
    assert sim.machine.state == "RUHE"
    sim.events.clear()
    sim.hold(Scene((S11,)), 1.5)
    assert [e.dart.segment for e in hits(sim.events)] == ["S11"]


def test_reset_visit_with_darts_on_board_does_not_report_them_again() -> None:
    sim = start()
    on_board = throw(sim, S20, S6)
    sim.machine.reset_visit()
    sim.events.clear()
    sim.hold(Scene(on_board), 1.5)
    assert hits(sim.events) == []
    sim.hold(Scene((*on_board, S3)), 1.5)
    assert [e.dart.segment for e in hits(sim.events)] == ["S3"]


def test_state_stays_within_the_defined_set() -> None:
    sim = start()
    seen = {sim.machine.state}
    for scene in (Scene((S20,)), Scene((S20,), hand=True), EMPTY):
        for _ in range(15):
            sim.hold(scene, DT)
            seen.add(sim.machine.state)
    sim.hold_none(0.5)
    seen.add(sim.machine.state)
    assert seen <= STATES


# --- Determinismus, Abgrenzung ---------------------------------------------------------------


def _run_sequence() -> tuple[list, list[str]]:
    sim = start(seed=11)
    trace = []
    steps = ((Scene((S20,)), 1.0), (Scene((S20, S6)), 1.0), (Scene((S20, S6), hand=True), 1.0), (EMPTY, 2.0))
    for scene, seconds in steps:
        for _ in range(round(seconds / DT)):
            sim.hold(scene, DT)
            trace.append(sim.machine.state)
    return sim.events, trace


def test_same_frames_give_same_events_and_states() -> None:
    first, first_states = _run_sequence()
    second, second_states = _run_sequence()
    assert first
    assert repr(first) == repr(second)
    assert first_states == second_states


def test_machine_knows_no_players() -> None:
    forbidden = ("spieler", "player", "score", "turn", "x01")
    names = [n.lower() for n in dir(DetectionMachine) if not n.startswith("_")]
    names += [n.lower() for n in inspect.signature(DetectionMachine.__init__).parameters]
    names += [f.name.lower() for f in dataclasses.fields(MachineConfig)]
    assert not [n for n in names if any(word in n for word in forbidden)]
    assert [f.name for f in dataclasses.fields(DartDetected)] == ["at", "dart"]
    assert [f.name for f in dataclasses.fields(BoardChanged)] == ["at", "board", "evidence"]
    assert list(inspect.signature(DetectionMachine.feed).parameters) == ["self", "frames", "at"]


# --- Regressionen Codex-Review 1 ---------------------------------------------------------------


def _with_change(scene: Scene, seed: int, index: int, paint) -> dict:
    frames = render_all(scene, seed, index)
    for image in frames.values():
        paint(image)
    return frames


def _feed_painted(sim: Sim, scene: Scene, seconds: float, paint) -> list:
    out: list = []
    for _ in range(round(seconds / DT)):
        out.extend(sim._feed(_with_change(scene, sim.seed, sim.index, paint)))
    return out


def _low_contrast_block(image) -> None:
    """161 geänderte Pixel (mehr als empty_max_full_px) mitten im Board, Kontrast 100: bleibende dünne Struktur."""
    h, w = image.shape[:2]
    image[h // 2 - 80:h // 2 + 81, w // 2] = np.clip(
        image[h // 2 - 80:h // 2 + 81, w // 2].astype(np.int16) + 100, 0, 255).astype(np.uint8)


def _same_gray_color(image) -> None:
    """Flächige Farbänderung gleicher Grauhelligkeit."""
    gray = cv2.cvtColor(image[300:380, 500:580], cv2.COLOR_BGR2GRAY)
    image[300:380, 500:580, 0] = np.clip(gray.astype(np.int16) + 80, 0, 255).astype(np.uint8)
    image[300:380, 500:580, 2] = np.clip(gray.astype(np.int16) - 30, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("paint", [_low_contrast_block, _same_gray_color], ids=["duenn", "farbig"])
def test_empty_counts_only_fully_checked_frames(paint) -> None:
    sim = start()
    throw(sim, S20)
    sim.events.clear()
    _feed_painted(sim, EMPTY, CONFIRM, paint)
    assert boards(sim.events, BoardObservation.LEER) == []
    clean = sim.now
    sim.hold(EMPTY, 2.0)
    empty = boards(sim.events, BoardObservation.LEER)
    assert len(empty) == 1
    assert empty[0].at >= clean + CONFIRM - EPS


@pytest.mark.parametrize("offset", [2.0, 3.0, 4.0])
def test_close_second_dart_is_reported_at_most_unsure(offset: float) -> None:
    sim = start()
    throw(sim, S20, Dart(offset, 130.0))
    found = hits(sim.events)
    assert len(found) == 2
    assert found[1].dart.quality is DartQuality.UNSICHER


def test_close_second_dart_with_other_lean_is_new() -> None:
    sim = start()
    throw(sim, S20, Dart(4.0, 130.0, tilt_deg=35.0, azimuth_deg=120.0))
    found = hits(sim.events)
    assert len(found) == 2
    assert found[1].dart.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("seed", [3, 11])
@pytest.mark.parametrize("tilts", [(50.0, 40.0), (40.0, 50.0)], ids=["steiler", "flacher"])
def test_wobble_with_fixed_tip_gives_no_second_hit(seed: int, tilts) -> None:
    sim = start(seed)
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=tilts[0], azimuth_deg=0.0),)), 1.5)
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=tilts[1], azimuth_deg=0.0),)), 1.5)
    assert len(hits(sim.events)) == 1
    assert boards(sim.events, BoardObservation.TEILENTNAHME) == []


def test_new_dart_after_wobble_is_still_reported() -> None:
    """Gegenfall: Das Wackeln macht den Automaten nicht blind für den nächsten Dart."""
    sim = start()
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=50.0, azimuth_deg=0.0),)), 1.5)
    wobbled = Dart(0.0, 130.0, tilt_deg=40.0, azimuth_deg=0.0)
    sim.hold(Scene((wobbled,)), 1.5)
    sim.hold(Scene((wobbled, S6)), 1.5)
    assert [e.dart.segment for e in hits(sim.events)][1:] == ["S6"]


def _shaft(image) -> None:
    """Kleinste realistische Struktur am Board: 4 × 120 px, Kontrast 60."""
    h, w = image.shape[:2]
    image[h // 2 - 60:h // 2 + 60, w // 2:w // 2 + 4] = 160


def _thin_line(image) -> None:
    """Bewusste Grenze: 1 px breiter Strich, 200 px lang, Kontrast 30 (unter Rauschgrenze 40 im Kleinbild)."""
    h, w = image.shape[:2]
    image[h // 2 - 100:h // 2 + 100, w // 2] = 130


def _motion_after(paint, *, threshold=MachineConfig().motion_threshold) -> str:
    frames = render_all(EMPTY, 3, 0)
    flat = {cid: np.full_like(image, 100) for cid, image in frames.items()}
    machine = DetectionMachine(make_calibrations(), MachineConfig(settle_s=SETTLE, empty_confirm_s=CONFIRM,
                                                                 motion_threshold=threshold))
    machine.set_empty_reference(flat)
    machine.feed({c: i.copy() for c, i in flat.items()}, 0.0)
    painted = {cid: image.copy() for cid, image in flat.items()}
    for image in painted.values():
        paint(image)
    machine.feed(painted, 0.1)
    return machine.state


def test_thin_line_triggers_motion() -> None:
    assert _motion_after(_shaft) == "BEWEGUNG"


def test_line_below_limit_is_no_motion() -> None:
    """Dokumentierte Grenze: ein einzelner 1-px-Strich gilt als Rauschen, nicht als Bewegung."""
    assert _motion_after(_thin_line) == "RUHE"
    assert _motion_after(_thin_line, threshold=0) == "BEWEGUNG"


def test_same_gray_color_change_triggers_motion() -> None:
    sim = start()
    _feed_painted(sim, EMPTY, DT, _same_gray_color)
    assert sim.machine.state == "BEWEGUNG"


def test_sensor_noise_is_not_motion() -> None:
    """Gegenfall zum Max-Pooling: Rauschen allein bleibt Ruhe."""
    sim = start()
    for _ in range(20):
        sim.hold(EMPTY, DT)
        assert sim.machine.state == "RUHE"


def test_time_step_back_gives_unknown_and_drops_window() -> None:
    sim = start()
    sim.hold(Scene((S20,)), DT)
    assert sim.machine.state == "BEWEGUNG"
    frames = render_all(Scene((S20,)), sim.seed, sim.index)
    events = sim.machine.feed(frames, sim.now - 100.0)
    assert [(e.board, e.evidence) for e in events] == [(BoardObservation.UNBEKANNT, "zeitruecksprung")]
    later = [sim.machine.feed(render_all(Scene((S20,)), sim.seed, i), sim.now - 100.0 + i * DT) for i in range(1, 20)]
    assert hits([e for part in later for e in part]) == []
    assert sim.machine.state == "GESPERRT"


def test_equal_time_is_no_step_back() -> None:
    """Gegenfall: Nur ein echter Rücksprung sperrt."""
    sim = start()
    frames = render_all(EMPTY, sim.seed, sim.index)
    sim.machine.feed(frames, sim.now - DT)
    assert sim.machine.state == "RUHE"


def test_empty_after_time_step_back_needs_full_confirmation() -> None:
    sim = start()
    sim.machine.feed(render_all(EMPTY, sim.seed, 0), -50.0)
    events = []
    for i in range(1, 30):
        events += sim.machine.feed(render_all(EMPTY, sim.seed, i), -50.0 + i * DT)
    empty = boards(events, BoardObservation.LEER)
    assert len(empty) == 1
    assert empty[0].at >= -50.0 + DT + CONFIRM - EPS


# --- Regressionen Codex-Review 2 ---------------------------------------------------------------

STEEP = Dart(0.0, 130.0, tilt_deg=50.0, azimuth_deg=0.0)
WOBBLED = Dart(0.0, 130.0, tilt_deg=40.0, azimuth_deg=0.0)


@pytest.mark.parametrize("seed", [3, 11])
@pytest.mark.parametrize("offset", [2.0, 4.0, 8.0])
def test_new_dart_during_wobble_is_not_discarded(seed: int, offset: float) -> None:
    sim = start(seed)
    sim.hold(Scene((STEEP,)), 1.5)
    sim.hold(Scene((WOBBLED, Dart(offset, 130.0, tilt_deg=40.0, azimuth_deg=0.0))), 1.5)
    found = hits(sim.events)
    assert len(found) == 2
    assert found[1].dart.quality is DartQuality.UNSICHER
    assert found[1].dart.segment == "S20"


@pytest.mark.parametrize("tilts", [(50.0, 35.0), (35.0, 50.0), (20.0, 26.0), (45.0, 30.0)])
def test_pure_wobble_is_not_taken_for_a_mixed_case(tilts) -> None:
    """Gegenfall: Ohne neuen Dart bleibt es bei einem Treffer."""
    sim = start()
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=tilts[0], azimuth_deg=0.0),)), 1.5)
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=tilts[1], azimuth_deg=0.0),)), 1.5)
    assert len(hits(sim.events)) == 1


def test_wobble_after_reset_visit_gives_no_second_hit() -> None:
    sim = start()
    sim.hold(Scene((S20,)), 1.5)
    sim.machine.reset_visit()
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=26.0, azimuth_deg=170.0),)), 1.5)
    assert len(hits(sim.events)) == 1


def test_removed_dart_is_forgotten_by_reset_visit() -> None:
    """Gegenfall: Nach Entnahme und reset_visit zählt die alte Spitze nicht mehr."""
    sim = start()
    throw(sim, S20, S6)
    sim.hold(Scene((S6,)), 1.5)
    sim.machine.reset_visit()
    sim.events.clear()
    sim.hold(Scene((S6, S20)), 1.5)
    assert [e.dart.segment for e in hits(sim.events)] == ["S20"]


@pytest.mark.parametrize("hand", [False, True], ids=["ohne_hand", "mit_hand"])
def test_partial_removal_of_close_darts(hand: bool) -> None:
    sim = start()
    near = Dart(4.0, 130.0)
    throw(sim, S20, near)
    sim.events.clear()
    if hand:
        sim.hold(Scene((S20, near), hand=True), 0.8)
    sim.hold(Scene((S20,)), 3.0)
    assert len(boards(sim.events, BoardObservation.TEILENTNAHME)) == 1
    assert boards(sim.events, BoardObservation.LEER) == []
    assert hits(sim.events) == []


def test_close_darts_stay_when_nothing_is_removed() -> None:
    """Gegenfall: Hand kommt und geht, beide Darts stecken weiter."""
    sim = start()
    on_board = throw(sim, S20, Dart(4.0, 130.0))
    sim.events.clear()
    sim.hold(Scene(on_board, hand=True), 0.8)
    sim.hold(Scene(on_board), 2.0)
    assert boards(sim.events, BoardObservation.TEILENTNAHME) == []


def test_wobble_evaluation_stays_in_budget() -> None:
    """Median der Auswertungszeit unter 400 ms (Budget 150 ms); der Median ist lastunempfindlich gegen Ausreißer."""
    machine = DetectionMachine(make_calibrations(), MachineConfig(settle_s=0.3, empty_confirm_s=0.6))
    machine.set_empty_reference(render_all(EMPTY, 3, 0))
    index, now = 1, 0.0
    times = []
    for scene in (Scene((STEEP,)), Scene((WOBBLED,))):
        for _ in range(15):
            frames = render_all(scene, 3, index)
            begin = time.perf_counter()
            machine.feed(frames, now)
            times.append(time.perf_counter() - begin)
            index += 1
            now += DT
    median = statistics.median(times)
    print(f"Median Auswertung {median * 1000:.0f} ms ({len(times)} Wiederholungen)")
    assert len(times) >= 7
    assert median < 0.4


# --- Regressionen Codex-Review 3 ---------------------------------------------------------------


@pytest.mark.parametrize("seed", [3, 11])
def test_wobble_outvotes_one_contradicting_camera(seed: int) -> None:
    sim = start(seed)
    sim.hold(Scene((STEEP,)), 1.5)
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=58.0, azimuth_deg=10.0),)), 1.5)
    assert len(hits(sim.events)) == 1
    assert boards(sim.events, BoardObservation.TEILENTNAHME) == []


@pytest.mark.parametrize("seed", [3, 11])
def test_far_new_dart_survives_the_wobble_majority(seed: int) -> None:
    """Gegenfall: Eine eigenständige Struktur bleibt ein neuer Dart."""
    sim = start(seed)
    sim.hold(Scene((STEEP,)), 1.5)
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=58.0, azimuth_deg=10.0), S6)), 1.5)
    assert [e.dart.segment for e in hits(sim.events)][1:] == ["S6"]


@pytest.mark.parametrize("seed", [3, 11])
def test_vanished_and_new_structure_give_unsure_hit(seed: int) -> None:
    sim = start(seed)
    sim.hold(Scene((Dart(0.0, 130.0, tilt_deg=50.0, azimuth_deg=10.0),)), 1.5)
    both = (Dart(0.0, 130.0, tilt_deg=58.0, azimuth_deg=10.0), Dart(4.0, 130.0, tilt_deg=58.0, azimuth_deg=180.0))
    sim.hold(Scene(both), 1.5)
    found = hits(sim.events)
    assert len(found) == 2
    assert found[1].dart.quality is DartQuality.UNSICHER
    assert boards(sim.events, BoardObservation.TEILENTNAHME) == []
    sim.events.clear()
    sim.hold(EMPTY, 2.0)
    assert len(boards(sim.events, BoardObservation.LEER)) == 1
    assert hits(sim.events) == []


@pytest.mark.parametrize("seed", [3, 11])
def test_absence_without_new_structure_stays_partial_removal(seed: int) -> None:
    """Gegenfall: Ohne neue Struktur bleibt es eine reine Teilentnahme."""
    sim = start(seed)
    throw(sim, S20, S6)
    sim.events.clear()
    sim.hold(Scene((S6,)), 1.5)
    assert len(boards(sim.events, BoardObservation.TEILENTNAHME)) == 1
    assert hits(sim.events) == []


# --- Regressionen Codex-Review 4 ---------------------------------------------------------------


@pytest.mark.parametrize("seed", [3, 11])
@pytest.mark.parametrize("hand", [False, True], ids=["ohne_hand", "mit_hand"])
def test_small_remainder_does_not_overrule_confirmed_absence(seed: int, hand: bool) -> None:
    sim = start(seed)
    near = Dart(4.0, 130.0, tilt_deg=35.0, azimuth_deg=120.0)
    throw(sim, S20, near)
    sim.events.clear()
    if hand:
        sim.hold(Scene((S20, near), hand=True), 0.8)
    sim.hold(Scene((near,)), 3.0)
    assert len(boards(sim.events, BoardObservation.TEILENTNAHME)) == 1
    assert hits(sim.events) == []
    assert len(sim.machine._known) == 1


@pytest.mark.parametrize("seed", [3, 11])
@pytest.mark.parametrize("hand", [False, True], ids=["ohne_hand", "mit_hand"])
def test_confirmed_wobble_of_close_darts_is_no_removal(seed: int, hand: bool) -> None:
    """Gegenfall: In zwei Kameras bestätigtes Wackeln bleibt Wackeln."""
    sim = start(seed)
    near = Dart(4.0, 130.0, tilt_deg=35.0, azimuth_deg=120.0)
    throw(sim, S20, near)
    sim.events.clear()
    moved = Dart(0.0, 130.0, tilt_deg=26.0, azimuth_deg=170.0)
    if hand:
        sim.hold(Scene((S20, near), hand=True), 0.8)
    sim.hold(Scene((moved, near)), 3.0)
    assert boards(sim.events, BoardObservation.TEILENTNAHME) == []
    assert len(sim.machine._known) == 2
