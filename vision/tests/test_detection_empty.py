"""PK-05e: Leererkennung bei realem Rauschniveau, Lageverschiebung, Restdarts und Lichtänderung.

Synthetische Fälle mit der echten `DetectionMachine` und ohne Schwellen im Test. Das reale Rauschniveau des Vertrags
(`docs/schnittstellen/PK-05e-leererkennung.md`, gemessen rund 360 px Abweichung bei leerem Board) wird über eine
Lageverschiebung der Live-Bilder von 0,1 px nachgebildet. Die Prämisse prüft `test_noise_premise`.

Ein falsches LEER wechselt den Spieler; deshalb sind alle Gegenfälle (Dart steckt, Licht, Restdart) ebenso hart
wie die Akzeptanzfälle. Der letzte Abschnitt liest echte Datensätze und wird ohne Daten übersprungen.
"""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from localdarts_vision.detection import BoardChanged, BoardObservation, DartDetected, DetectionMachine, MachineConfig
from machine_helpers import CAMERAS, DT, EMPTY, S3, S6, S20, Dart, Scene, Sim, make_calibrations, project, render_all

SETTLE = 0.3
CONFIRM = 0.6
AFTER_SETTLE = SETTLE + 0.3
EPS = 1e-9
NOISE = (0.1, 0.05)       # Lageversatz in px, der rund 360 px Abweichung gegen die Leer-Referenz ergibt
SHIFTS = (0.3, 0.7, 1.0, 1.5)


def boards(events, board: BoardObservation) -> list[BoardChanged]:
    return [e for e in events if isinstance(e, BoardChanged) and e.board is board]


def empties(events) -> list[BoardChanged]:
    return boards(events, BoardObservation.LEER)


def hits(events) -> list[DartDetected]:
    return [e for e in events if isinstance(e, DartDetected)]


class Rig(Sim):
    """Sim, dessen Live-Bilder gegenüber der Leer-Referenz verschoben, aufgehellt oder mit Reststücken versehen sind."""

    def __init__(self, machine, seed: int = 3) -> None:
        super().__init__(machine, seed)
        self.shift = (0.0, 0.0)
        self.gain, self.offset = 1.0, 0.0
        self.stubs: list[tuple[Dart, float, tuple[str, ...]]] = []

    def frame(self, cid: str, image: np.ndarray) -> np.ndarray:
        for dart, fraction, cameras in self.stubs:
            if cid in cameras:
                end = dart.end_mm()
                tip = np.array([dart.x, dart.y, 0.0])
                cv2.line(image, project(cid, tip), project(cid, tip + fraction * (end - tip)), (150, 150, 150), 5,
                         cv2.LINE_AA)
        if self.shift != (0.0, 0.0):
            matrix = np.float32([[1, 0, self.shift[0]], [0, 1, self.shift[1]]])
            image = cv2.warpAffine(image, matrix, (image.shape[1], image.shape[0]), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_REFLECT_101)
        if (self.gain, self.offset) != (1.0, 0.0):
            image = cv2.convertScaleAbs(image, alpha=self.gain, beta=self.offset)
        return image

    def hold(self, scene: Scene, seconds: float, *, drop: tuple[str, ...] = ()) -> list:
        out: list = []
        for _ in range(round(seconds / DT)):
            frames = {cid: self.frame(cid, image) for cid, image in render_all(scene, self.seed, self.index).items()}
            for cid in drop:
                del frames[cid]
            out.extend(self._feed(frames))
        return out


def start(confirm: float = CONFIRM, seed: int = 3) -> Rig:
    rig = Rig(DetectionMachine(make_calibrations(), MachineConfig(settle_s=SETTLE, empty_confirm_s=confirm)), seed)
    rig.set_reference()
    rig.hold(EMPTY, confirm + 0.5)
    rig.events.clear()
    return rig


def throw(rig: Rig, *darts: Dart) -> tuple[Dart, ...]:
    on_board: tuple[Dart, ...] = ()
    for dart in darts:
        on_board = (*on_board, dart)
        rig.hold(Scene(on_board), AFTER_SETTLE)
    return on_board


def take_all(rig: Rig, on_board: tuple[Dart, ...], seconds: float = 4.0) -> float:
    """Hand greift hinein und zieht alle Darts; liefert den Zeitpunkt, ab dem das Board leer ist."""
    rig.hold(Scene(on_board, hand=True), 0.8)
    gone = rig.now
    rig.hold(EMPTY, seconds)
    return gone


# --- Prämisse --------------------------------------------------------------------------------------


def test_noise_premise() -> None:
    """Der nachgebildete Versatz liegt beim gemessenen Niveau (Median 360, P90 551), weit über den Resten der Helfer."""
    rig = start()
    reference = render_all(EMPTY, rig.seed, 0)
    clean = render_all(EMPTY, rig.seed, 1)
    rig.shift = NOISE
    for cid in CAMERAS:
        noisy = rig.frame(cid, clean[cid])
        count = int((np.abs(noisy.astype(int) - reference[cid].astype(int)).max(axis=2) >= 25).sum())
        assert 150 <= count <= 700, f"{cid}: {count} px"


# --- Akzeptanz bei realem Rauschniveau ---------------------------------------------------------------


@pytest.mark.parametrize("darts", [(S20,), (S20, S6, S3)], ids=["ein_dart", "drei_darts"])
def test_full_removal_gives_empty_once_under_realistic_noise(darts) -> None:
    rig = start()
    rig.shift = NOISE
    on_board = throw(rig, *darts)
    rig.events.clear()
    gone = take_all(rig, on_board)
    found = empties(rig.events)
    assert len(found) == 1
    assert found[0].at >= gone + CONFIRM - EPS
    assert hits(rig.events) == []


def test_removal_without_visible_hand_under_realistic_noise() -> None:
    rig = start()
    rig.shift = NOISE
    throw(rig, S20, S6)
    rig.events.clear()
    rig.hold(EMPTY, 4.0)
    assert len(empties(rig.events)) == 1


def test_darts_in_place_are_never_empty_under_realistic_noise() -> None:
    rig = start()
    rig.shift = NOISE
    on_board = throw(rig, S20, S6, S3)
    rig.events.clear()
    rig.hold(Scene(on_board), 5.0)
    rig.hold(Scene(on_board, hand=True), 1.0)
    rig.hold(Scene(on_board), 3.0)
    assert empties(rig.events) == []


def test_empty_after_removal_under_noise_survives_second_visit() -> None:
    """Nach LEER und reset_visit wirft der Spieler erneut und nimmt wieder alles heraus."""
    rig = start()
    rig.shift = NOISE
    take_all(rig, throw(rig, S20, S6))
    assert len(empties(rig.events)) == 1
    rig.machine.reset_visit()
    rig.events.clear()
    take_all(rig, throw(rig, S3))
    assert len(empties(rig.events)) == 1


# --- Lageverschiebung ---------------------------------------------------------------------------------


@pytest.mark.parametrize("pixels", SHIFTS)
def test_bumped_board_with_darts_is_never_empty(pixels: float) -> None:
    """Das Board rutscht, die Darts stecken weiter: Der Versatz gegen die Referenz ist kein Leersignal."""
    rig = start()
    on_board = throw(rig, S20, S6)
    rig.events.clear()
    rig.shift = (pixels, 0.5 * pixels)
    rig.hold(Scene(on_board), 5.0)
    rig.hold(Scene(on_board, hand=True), 1.0)
    rig.hold(Scene(on_board), 4.0)
    assert empties(rig.events) == []


@pytest.mark.parametrize("pixels", SHIFTS)
def test_removal_after_bump_gives_empty_once(pixels: float) -> None:
    rig = start()
    on_board = throw(rig, S20, S6)
    rig.shift = (pixels, 0.5 * pixels)
    rig.hold(Scene(on_board), 2.0)
    rig.events.clear()
    gone = take_all(rig, on_board, 5.0)
    found = empties(rig.events)
    assert len(found) == 1
    assert found[0].at >= gone + CONFIRM - EPS


@pytest.mark.parametrize("pixels", SHIFTS)
def test_bump_during_removal_still_gives_empty_once(pixels: float) -> None:
    """Die Hand stößt beim Herausziehen an das Board: Verschiebung und Entnahme fallen zusammen."""
    rig = start()
    on_board = throw(rig, S20, S6, S3)
    rig.events.clear()
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.shift = (-pixels, 0.5 * pixels)
    gone = rig.now
    rig.hold(EMPTY, 5.0)
    found = empties(rig.events)
    assert len(found) == 1
    assert found[0].at >= gone + CONFIRM - EPS


@pytest.mark.parametrize("pixels", SHIFTS)
def test_partial_removal_after_bump_is_never_empty(pixels: float) -> None:
    rig = start()
    on_board = throw(rig, S20, S6, S3)
    rig.shift = (pixels, 0.5 * pixels)
    rig.hold(Scene(on_board), 2.0)
    rig.events.clear()
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.hold(Scene((S3,)), 5.0)
    assert empties(rig.events) == []


# --- Restdart, den eine Kamera kaum sieht --------------------------------------------------------------


@pytest.mark.parametrize("noise", [False, True], ids=["sauber", "rauschen"])
@pytest.mark.parametrize("seen_in", [("S20", "S15"), ("S16", "S20")], ids=["S20_S15", "S16_S20"])
@pytest.mark.parametrize("fraction", [0.35, 0.6])
def test_small_remainder_in_two_cameras_blocks_empty(noise: bool, seen_in, fraction: float) -> None:
    """Von einem Dart bleibt ein Stück, das nur zwei Kameras zeigen (kleiner als das Rauschniveau); die dritte sieht nichts."""
    rig = start()
    if noise:
        rig.shift = NOISE
    on_board = throw(rig, S20, S6, S3)
    rig.events.clear()
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.stubs = [(S6, fraction, seen_in)]
    rig.hold(EMPTY, 6.0)
    assert empties(rig.events) == []


@pytest.mark.parametrize("noise", [False, True], ids=["sauber", "rauschen"])
def test_remainder_removed_later_gives_empty_after_confirmation(noise: bool) -> None:
    """Gegenfall: Verschwindet der Rest, gilt wieder die volle Bestätigungszeit."""
    rig = start()
    if noise:
        rig.shift = NOISE
    on_board = throw(rig, S20, S6)
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.stubs = [(S6, 0.35, ("S20", "S15"))]
    rig.hold(EMPTY, 3.0)
    assert empties(rig.events) == []
    rig.stubs = []
    gone = rig.now
    rig.hold(EMPTY, 4.0)
    found = empties(rig.events)
    assert len(found) == 1
    assert found[0].at >= gone + CONFIRM - EPS


# --- Lichtänderung ---------------------------------------------------------------------------------------

LIGHTS = [(1.0, 45.0), (1.35, 0.0), (0.7, 0.0)]
LIGHT_IDS = ["heller_addiert", "heller_Gain", "dunkler"]


@pytest.mark.parametrize("light", LIGHTS, ids=LIGHT_IDS)
def test_light_change_with_darts_is_never_empty(light) -> None:
    rig = start()
    on_board = throw(rig, S20, S6)
    rig.events.clear()
    rig.gain, rig.offset = light
    rig.hold(Scene(on_board), 5.0)
    assert empties(rig.events) == []


@pytest.mark.parametrize("light", LIGHTS, ids=LIGHT_IDS)
def test_light_change_without_darts_stays_unconfirmed_until_light_returns(light) -> None:
    """Gegen die alte Referenz ist ein leeres Board bei anderem Licht nicht bestätigbar; mit altem Licht schon."""
    rig = start()
    on_board = throw(rig, S20, S6)
    rig.events.clear()
    rig.gain, rig.offset = light
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.hold(EMPTY, 5.0)
    assert empties(rig.events) == []
    rig.gain, rig.offset = 1.0, 0.0
    back = rig.now
    rig.hold(EMPTY, 4.0)
    found = empties(rig.events)
    assert len(found) == 1
    assert found[0].at >= back + CONFIRM - EPS


@pytest.mark.parametrize("light", LIGHTS, ids=LIGHT_IDS)
def test_light_change_never_reports_a_dart(light) -> None:
    rig = start()
    rig.gain, rig.offset = light
    rig.hold(EMPTY, 4.0)
    assert hits(rig.events) == []
    assert empties(rig.events) == []


# --- empty_confirm_s bleibt wirksam ----------------------------------------------------------------------


@pytest.mark.parametrize("confirm", [0.6, 2.0])
@pytest.mark.parametrize("shift", [(0.0, 0.0), NOISE, (0.5, 0.25)], ids=["ohne", "rauschen", "halber_pixel"])
def test_empty_waits_for_the_configured_confirmation(confirm: float, shift) -> None:
    rig = start(confirm)
    on_board = throw(rig, S20, S6)
    rig.shift = shift
    rig.hold(Scene(on_board), 2.0)
    rig.events.clear()
    gone = take_all(rig, on_board, confirm + 3.0)
    found = empties(rig.events)
    assert len(found) == 1
    assert found[0].at >= gone + confirm - EPS


@pytest.mark.parametrize("shift", [(0.0, 0.0), NOISE], ids=["ohne", "rauschen"])
def test_interrupted_confirmation_starts_over(shift) -> None:
    rig = start(2.0)
    on_board = throw(rig, S20)
    rig.shift = shift
    rig.hold(Scene(on_board), 1.0)
    rig.events.clear()
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.hold(EMPTY, 1.5)
    rig.hold(Scene(hand=True), 0.6)
    assert empties(rig.events) == []
    back = rig.now
    rig.hold(EMPTY, 5.0)
    found = empties(rig.events)
    assert len(found) == 1
    assert found[0].at >= back + 2.0 - EPS


@pytest.mark.parametrize("shift", [(0.0, 0.0), NOISE], ids=["ohne", "rauschen"])
def test_missing_camera_blocks_empty_under_noise(shift) -> None:
    rig = start()
    on_board = throw(rig, S20, S6)
    rig.shift = shift
    rig.events.clear()
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.hold(EMPTY, 3.0, drop=("S16",))
    assert empties(rig.events) == []
    back = rig.now
    rig.hold(EMPTY, 3.0)
    found = empties(rig.events)
    assert len(found) == 1
    assert found[0].at >= back + CONFIRM - EPS


# --- Teilentnahme bleibt Teilentnahme ---------------------------------------------------------------------


@pytest.mark.parametrize("shift", [(0.0, 0.0), NOISE], ids=["ohne", "rauschen"])
@pytest.mark.parametrize("left", [(S3,), (S6, S3)], ids=["einer_steckt", "zwei_stecken"])
def test_partial_removal_stays_partial_under_noise(left, shift) -> None:
    rig = start()
    rig.shift = shift
    on_board = throw(rig, S20, S6, S3)
    rig.events.clear()
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.hold(Scene(left), 5.0)
    assert len(boards(rig.events, BoardObservation.TEILENTNAHME)) == 1
    assert empties(rig.events) == []
    assert hits(rig.events) == []


def test_empty_after_partial_removal_under_noise() -> None:
    rig = start()
    rig.shift = NOISE
    on_board = throw(rig, S20, S6, S3)
    rig.events.clear()
    rig.hold(Scene(on_board, hand=True), 0.8)
    rig.hold(Scene((S3,)), 2.0)
    assert empties(rig.events) == []
    rig.hold(Scene((S3,), hand=True), 0.8)
    rig.hold(EMPTY, 4.0)
    assert len(empties(rig.events)) == 1


# --- Regressionen zu den Festlegungen nach Codex-Runde 1 -------------------------------------------------


def _center_line(reference, contrast: int, cameras=CAMERAS):
    frames = {cid: image.copy() for cid, image in reference.items()}
    for cid in cameras:
        image = frames[cid]
        h, w = image.shape[:2]
        line = image[h // 2 - 80:h // 2 + 81, w // 2]
        line[:] = np.clip(line.astype(np.int16) + contrast, 0, 255).astype(np.uint8)
    return frames


@pytest.mark.parametrize("visible", [tuple(CAMERAS), *((cid,) for cid in CAMERAS)],
                         ids=["alle", *CAMERAS])
def test_known_projection_at_contrast_30_blocks_empty_in_every_saved_camera(visible) -> None:
    """Festlegung 1: Auch eine einzige erhaltene Projektion sperrt LEER trotz Min/Max-Nähe.

    Der 1×161-px-Strich wird zuerst mit hohem Kontrast als Dart erkannt. Danach
    bleibt dieselbe Projektion dauerhaft mit dem ursprünglichen Kontrast 30 stehen.
    Keine Injektion in den Dart-Speicher; die Zeitlücke löst die erste Auswertung aus.
    """
    machine = DetectionMachine(make_calibrations())
    sim = Sim(machine)
    reference = render_all(EMPTY, sim.seed, 0)
    machine.set_empty_reference(reference)
    sim.hold_frames(reference, 1.5)
    sim.index += 20
    detected = sim.hold_frames(_center_line(reference, 100), 2.0)
    assert len(hits(detected)) == 1
    assert len(machine._known) == 1
    known = machine._known[0]
    assert all(cv2.countNonZero(known.masks[cid]) > 0 for cid in visible)
    remainder = _center_line(reference, 30, visible)
    # Die volle Differenz sieht die gespeicherte Projektion noch; nur die
    # tolerante Leerprüfung unterschätzt sie. Genau dafür gilt Festlegung 1.
    for cid in visible:
        mask = machine._change_mask(reference[cid], remainder[cid])
        kept = cv2.countNonZero(cv2.bitwise_and(known.masks[cid], mask))
        assert kept / cv2.countNonZero(known.masks[cid]) >= machine._config.presence_min
    events = sim.hold_frames(remainder, 4.0)
    assert all(machine._deviating_px(cid) <= machine._config.empty_max_full_px for cid in CAMERAS)
    assert empties(events) == []
    assert hits(events) == []
    gone = sim.now
    events = sim.hold_frames(reference, 4.0)
    assert len(empties(events)) == 1
    assert empties(events)[0].at >= gone + machine._config.empty_confirm_s - EPS


def test_unknown_persistent_line_at_contrast_30_does_not_block_empty() -> None:
    """Festlegung 2: Fremde 1-px-Struktur ohne bekannten Dart darf LEER zulassen."""
    machine = DetectionMachine(make_calibrations())
    sim = Sim(machine)
    reference = render_all(EMPTY, sim.seed, 0)
    machine.set_empty_reference(reference)
    events = sim.hold_frames(_center_line(reference, 30), 4.0)
    assert len(empties(events)) == 1
    assert empties(events)[0].at >= machine._config.empty_confirm_s - EPS
    assert hits(events) == []
    assert machine.state == "RUHE"


# --- Echte Bilder (lesend, ohne Daten übersprungen) --------------------------------------------------------

DATASETS = ("probe-2026-11-06", "haupt-teil1-2026-11-06")


def _dataset_root() -> Path:
    root = Path(os.environ.get("USERPROFILE") or Path.home()) / "LocalDartsData" / "datasets"
    present = [root / name for name in DATASETS if (root / name / "dataset.json").is_file()]
    if not present:
        pytest.skip(f"keine Datensätze unter {root}")
    return root


def _replay_real(timed=False) -> tuple[list[tuple[str, str, bool, bool, tuple[int, ...], bool]], int]:
    """(Datensatz, Zustand, Art, erwartet leer, Belegung, LEER gemeldet) je Zustand nach der Leerreferenz."""
    from localdarts_vision.calibration import load_calibration
    from localdarts_vision.dataset.store import open_dataset
    from localdarts_vision.evaluation.automat import replay_scene
    from localdarts_vision.evaluation.truth import SPLITS, load_truth, read_frame, read_frames, state_dir
    from localdarts_vision.evaluation import automat
    from replay_timing import ReplayClock

    root = _dataset_root()
    rows = []
    scenes_seen = 0
    for name in DATASETS:
        path = root / name
        if not (path / "dataset.json").is_file():
            continue
        view = open_dataset(path)
        splits = sorted({scene["split"] for scene in view.plan["scenes"]} & set(SPLITS))   # nie holdout
        cameras = sorted(p.name for p in (path / "calibration").iterdir() if (p / "board.json").is_file())
        base = {cid: load_calibration(path / "calibration" / cid / "board.json") for cid in cameras}
        done: set[str] = set()
        for split in splits:
            truth = load_truth(path, split)
            for scene_id, infos in truth.scenes.items():
                if scene_id in done:
                    continue
                done.add(scene_id)
                placements = [p for p in truth.placements if p.scene_id == scene_id]
                ids = [info.state_id for info in infos]
                empty_id = (placements[0].empty_state_id if placements
                            else next((i.state_id for i in infos if i.kind == "empty"), None))
                if empty_id is None or empty_id not in ids:
                    continue
                empty_images = {c: read_frame(state_dir(path, empty_id), c, 0) for c in cameras}
                after = infos[ids.index(empty_id) + 1:]
                by_id = {info.state_id: info for info in after}
                clock = ReplayClock(path, cameras)
                def load(info):
                    if timed:
                        clock.select(info.state_id)
                    return {c: read_frames(state_dir(path, info.state_id), c) for c in cameras}
                with pytest.MonkeyPatch.context() as patch:
                    if timed:
                        patch.setattr(automat, "DetectionMachine", clock.machine_type())
                    replays = replay_scene(base, empty_images, after, load)
                scenes_seen += 1
                for replay in replays:
                    info = by_id[replay.state_id]
                    rows.append((name, replay.state_id, replay.kind, replay.expects_empty, info.darts,
                                 replay.reported_empty))
    return rows, scenes_seen


@pytest.fixture(scope="module", params=(False, True), ids=("feed", "feed_timed"))
def real_replay(request):
    rows, scenes = _replay_real(request.param)
    if not rows:
        pytest.skip("keine auswertbaren Szenen in den Datensätzen")
    return rows


@pytest.mark.replay
def test_real_no_false_empty_while_darts_stick(real_replay) -> None:
    """Hart: In keinem Zustand mit Darts im Board wird LEER gemeldet (dev/probe, nie holdout)."""
    occupied = [row for row in real_replay if row[4]]
    assert occupied, "keine Zustände mit Darts"
    false_empty = [(row[0], row[1], row[2]) for row in occupied if row[5]]
    assert false_empty == [], f"falsches LEER in {len(false_empty)} von {len(occupied)} Zuständen: {false_empty}"


@pytest.mark.replay
def test_real_full_removals_are_reported_empty(real_replay) -> None:
    """Nahe 32 von 32 (Vertrag): höchstens eine vollständige Entnahme darf ausbleiben; die Fehlmeldungen stehen im Text."""
    expected = [row for row in real_replay if row[3]]
    assert expected, "keine vollständigen Entnahmen"
    missed = [(row[0], row[1]) for row in expected if not row[5]]
    assert len(missed) <= 1, f"{len(expected) - len(missed)} von {len(expected)} als LEER gemeldet; fehlend: {missed}"
