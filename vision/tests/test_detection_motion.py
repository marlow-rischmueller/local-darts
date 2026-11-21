"""PK-05f: Bewegung und Ruhe bei realem Rauschen (Vertrag `docs/schnittstellen/PK-05f-ruhe.md`).

Die Tests prüfen Verhalten der echten `DetectionMachine`, nicht ein bestimmtes Verfahren. Zwei Bilder, die nur
Sensorrauschen trennt, sind keine Bewegung; Hand, Dart (auch nur in einer Kamera) und Entnahme sind es. Beobachtet
wird über `_moved` (erlaubter Prüfpunkt) und über das Verhalten von `feed` (Zustand, Ereignisse).
Der letzte Abschnitt liest echte Datensätze (nur dev/probe, nie holdout) und wird ohne Daten übersprungen.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from localdarts_vision.detection import BoardChanged, BoardObservation, DartDetected, DetectionMachine, MachineConfig
from machine_helpers import CAMERAS, DT, EMPTY, S3, S6, S20, Scene, make_calibrations, render_all

SETTLE = 0.3
CONFIRM = 0.6
SIGMA = 5.0          # Rauschen je Pixel und Bild, frisch gezogen (Sensorniveau, weit über den Resten der Helfer)
CONFIG = MachineConfig(settle_s=SETTLE, empty_confirm_s=CONFIRM)


class NoisyRig:
    """Füttert die echte Maschine mit Szenen, auf die je Bild frisches Gaußrauschen gelegt wird."""

    def __init__(self, sigma: float = SIGMA, seed: int = 11) -> None:
        self.machine = DetectionMachine(make_calibrations(), CONFIG)
        self.rng = np.random.default_rng(seed)
        self.sigma = sigma
        self.index = 0
        self.events: list = []
        self.states: list[str] = []
        self.machine.set_empty_reference(self.frames(EMPTY))
        self.index += 1

    def frames(self, scene: Scene, *, frozen: dict[str, np.ndarray] | None = None) -> dict[str, np.ndarray]:
        out = {}
        for cid, image in render_all(scene, 3, self.index).items():
            if frozen and cid in frozen:
                out[cid] = frozen[cid].copy()
                continue
            noise = self.rng.normal(0.0, self.sigma, image.shape)
            out[cid] = np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)
        return out

    @property
    def now(self) -> float:
        return self.index * DT

    def hold(self, scene: Scene, seconds: float, *, frozen: dict[str, np.ndarray] | None = None) -> list:
        out: list = []
        for _ in range(round(seconds / DT)):
            out.extend(self.machine.feed(self.frames(scene, frozen=frozen), self.now))
            self.states.append(self.machine.state)
            self.index += 1
        self.events.extend(out)
        return out


def moved(rig: NoisyRig, before: dict[str, np.ndarray], after: dict[str, np.ndarray]) -> bool:
    return bool(rig.machine._moved(before, after))


def hits(events) -> list[DartDetected]:
    return [e for e in events if isinstance(e, DartDetected)]


def empties(events) -> list[BoardChanged]:
    return [e for e in events if isinstance(e, BoardChanged) and e.board is BoardObservation.LEER]


# --- Rauschen allein ist keine Bewegung -------------------------------------------------------------


def test_noise_between_frames_is_not_motion() -> None:
    rig = NoisyRig()
    pairs = [(rig.frames(EMPTY), rig.frames(EMPTY)) for _ in range(20)]
    flagged = sum(moved(rig, a, b) for a, b in pairs)
    assert flagged == 0, f"{flagged} von {len(pairs)} Rauschpaaren als Bewegung"


def test_noise_with_darts_in_place_is_not_motion() -> None:
    rig = NoisyRig()
    scene = Scene((S20, S6, S3))
    pairs = [(rig.frames(scene), rig.frames(scene)) for _ in range(20)]
    assert sum(moved(rig, a, b) for a, b in pairs) == 0


def test_noise_premise_is_real_level() -> None:
    """Das Rauschen liegt deutlich über dem Maß der Helfer (sonst prüft der Test nichts)."""
    rig = NoisyRig()
    a, b = rig.frames(EMPTY), rig.frames(EMPTY)
    diff = np.abs(a["S20"].astype(int) - b["S20"].astype(int)).max(axis=2)
    assert int((diff >= 20).sum()) > 1000


def test_machine_reaches_rest_on_noisy_empty_board() -> None:
    rig = NoisyRig()
    rig.hold(EMPTY, 3.0)
    assert "BEWEGUNG" not in rig.states
    assert hits(rig.events) == []


def test_dart_is_detected_after_rest_under_noise() -> None:
    """Ohne Ruhe bei Rauschen gäbe es nie eine Auswertung: Der Dart muss nach Ende der Bewegung gemeldet werden."""
    rig = NoisyRig()
    rig.hold(EMPTY, 1.0)
    rig.hold(Scene((S20,)), 2.0)
    assert len(hits(rig.events)) == 1
    assert rig.states[-1] != "BEWEGUNG"


def test_empty_is_reported_after_removal_under_noise() -> None:
    rig = NoisyRig()
    rig.hold(EMPTY, 1.0)
    rig.hold(Scene((S20, S6)), 2.0)
    rig.hold(Scene((S20, S6), hand=True), 0.8)
    rig.events.clear()
    rig.hold(EMPTY, 4.0)
    assert len(empties(rig.events)) == 1


# --- Echte Veränderung ist Bewegung -----------------------------------------------------------------


def test_hand_entering_is_motion_under_noise() -> None:
    rig = NoisyRig()
    assert moved(rig, rig.frames(EMPTY), rig.frames(Scene(hand=True)))


def test_hand_moving_through_the_image_is_motion_in_every_step() -> None:
    rig = NoisyRig()
    previous = rig.frames(Scene(hand=True, hand_shift_px=-400))
    for shift in range(-300, 401, 100):
        current = rig.frames(Scene(hand=True, hand_shift_px=shift))
        assert moved(rig, previous, current), f"Hand bei Versatz {shift} nicht als Bewegung erkannt"
        previous = current


def test_hand_through_image_blocks_evaluation_until_rest() -> None:
    rig = NoisyRig()
    rig.hold(EMPTY, 1.0)
    rig.events.clear()
    rig.states.clear()
    for shift in range(-300, 401, 100):
        rig.hold(Scene((S20,), hand=True, hand_shift_px=shift), DT)
    assert set(rig.states) == {"BEWEGUNG"}
    assert hits(rig.events) == []
    rig.hold(Scene((S20,)), 2.0)
    assert rig.states[-1] != "BEWEGUNG"
    assert len(hits(rig.events)) == 1


@pytest.mark.parametrize("scene", [Scene((S20,)), Scene((S20, S6), hidden_on=("S16",))], ids=["drei", "zwei_kameras"])
def test_dart_appearing_is_motion_under_noise(scene) -> None:
    rig = NoisyRig()
    assert moved(rig, rig.frames(EMPTY), rig.frames(scene))


@pytest.mark.parametrize("seen_in", ["S16", "S20", "S15"])
def test_small_dart_in_only_one_camera_is_motion(seen_in: str) -> None:
    hidden = tuple(c for c in CAMERAS if c != seen_in)
    rig = NoisyRig()
    assert moved(rig, rig.frames(EMPTY), rig.frames(Scene((S20,), hidden_on=hidden)))


@pytest.mark.parametrize("seen_in", ["S16", "S20", "S15"])
def test_dart_removal_seen_in_one_camera_is_motion(seen_in: str) -> None:
    hidden = tuple(c for c in CAMERAS if c != seen_in)
    rig = NoisyRig()
    assert moved(rig, rig.frames(Scene((S20,), hidden_on=hidden)), rig.frames(EMPTY))


def test_dart_removal_is_motion_under_noise() -> None:
    rig = NoisyRig()
    assert moved(rig, rig.frames(Scene((S20, S6))), rig.frames(Scene((S6,))))
    assert moved(rig, rig.frames(Scene((S20,))), rig.frames(EMPTY))


# --- Eingefrorene Kamera ------------------------------------------------------------------------------


def test_frozen_camera_with_noise_elsewhere_is_not_motion() -> None:
    rig = NoisyRig()
    frozen = {"S16": rig.frames(EMPTY)["S16"]}
    a = rig.frames(EMPTY, frozen=frozen)
    b = rig.frames(EMPTY, frozen=frozen)
    assert not moved(rig, a, b)


def test_hand_is_motion_while_one_camera_is_frozen() -> None:
    rig = NoisyRig()
    frozen = {"S16": rig.frames(EMPTY)["S16"]}
    before = rig.frames(EMPTY, frozen=frozen)
    after = rig.frames(Scene(hand=True), frozen=frozen)
    assert moved(rig, before, after)


def test_dart_in_live_cameras_is_motion_while_one_camera_is_frozen() -> None:
    rig = NoisyRig()
    frozen = {"S15": rig.frames(EMPTY)["S15"]}
    assert moved(rig, rig.frames(EMPTY, frozen=frozen), rig.frames(Scene((S20,)), frozen=frozen))


def test_frozen_camera_does_not_prevent_rest() -> None:
    rig = NoisyRig()
    frozen = {"S15": rig.frames(EMPTY)["S15"]}
    rig.hold(EMPTY, 1.0, frozen=frozen)
    rig.hold(Scene((S20,)), 2.0, frozen=frozen)
    assert rig.states[-1] != "BEWEGUNG"


@pytest.mark.parametrize("width", [4, 5])
def test_low_contrast_shaft_without_flight_is_below_motion_limit(width: int) -> None:
    """Festlegung 3: 4/5×120 px, Kontrast 30, kein Flight: keine Bewegung/Auswertung.

    Die volle Leerprüfung sieht die Struktur. Das ist eine dokumentierte Grenze,
    kein Nachweis für die Erkennung echter geworfener Darts mit Flights.
    """
    reference = {cid: np.full_like(image, 100) for cid, image in render_all(EMPTY, 3, 0).items()}
    shaft = {cid: image.copy() for cid, image in reference.items()}
    for image in shaft.values():
        h, w = image.shape[:2]
        image[h // 2 - 60:h // 2 + 60, w // 2:w // 2 + width] = 130
    machine = DetectionMachine(make_calibrations())
    machine.set_empty_reference(reference)
    machine.feed(reference, 0.0)
    assert not machine._moved(reference, shaft)
    events = []
    for step in range(1, 31):
        events.extend(machine.feed(shaft, round(step * DT, 6)))
    assert all(machine._deviating_px(cid) == 120 * width for cid in CAMERAS)
    assert events == []
    assert machine.state == "RUHE"


# --- Echte Bilder (lesend, nur dev/probe, ohne Daten übersprungen) --------------------------------------

DATASETS = ("probe-2026-11-06", "haupt-teil1-2026-11-06")


def _dataset_root() -> Path:
    root = Path(os.environ.get("USERPROFILE") or Path.home()) / "LocalDartsData" / "datasets"
    present = [root / name for name in DATASETS if (root / name / "dataset.json").is_file()]
    if not present:
        pytest.skip(f"keine Datensätze unter {root}")
    return root


def _scenes():
    """(Pfad, Kameras, Kalibrierungen, Truth) je Datensatz und Split, nie holdout."""
    from localdarts_vision.calibration import load_calibration
    from localdarts_vision.dataset.store import open_dataset
    from localdarts_vision.evaluation.truth import SPLITS, load_truth

    root = _dataset_root()
    out = []
    for name in DATASETS:
        path = root / name
        if not (path / "dataset.json").is_file():
            continue
        view = open_dataset(path)
        splits = sorted({scene["split"] for scene in view.plan["scenes"]} & set(SPLITS))   # nie holdout
        cameras = sorted(p.name for p in (path / "calibration").iterdir() if (p / "board.json").is_file())
        base = {cid: load_calibration(path / "calibration" / cid / "board.json") for cid in cameras}
        for split in splits:
            out.append((path, cameras, base, load_truth(path, split)))
    if not out:
        pytest.skip("keine auswertbaren Datensätze")
    return out


@pytest.fixture(scope="module")
def real_scenes():
    return _scenes()


def _burst(path: Path, cameras: list[str], state_id: str) -> list[dict[str, np.ndarray]]:
    from localdarts_vision.evaluation.truth import read_frames, state_dir

    folder = state_dir(path, state_id)
    per_camera = {c: read_frames(folder, c) for c in cameras}
    count = min(len(v) for v in per_camera.values())
    return [{c: per_camera[c][i] for c in cameras} for i in range(count)]


@pytest.mark.replay
def test_real_consecutive_burst_frames_are_never_motion(real_scenes) -> None:
    """0 Bewegung zwischen aufeinanderfolgenden Burstbildern in empty, after und removed."""
    checked: dict[str, int] = {}
    flagged = []
    for path, cameras, base, truth in real_scenes:
        machine = DetectionMachine(base)
        for infos in truth.scenes.values():
            for info in infos:
                if info.kind not in ("empty", "after", "removed"):
                    continue
                burst = _burst(path, cameras, info.state_id)
                for a, b in zip(burst, burst[1:]):
                    checked[info.kind] = checked.get(info.kind, 0) + 1
                    if machine._moved(a, b):
                        flagged.append((path.name, info.state_id, info.kind))
    assert checked.get("empty") and checked.get("after") and checked.get("removed"), f"zu wenige Paare: {checked}"
    assert flagged == [], f"Bewegung in {len(flagged)} von {sum(checked.values())} Burstpaaren: {flagged[:10]}"


@pytest.mark.replay
def test_real_every_placement_is_motion(real_scenes) -> None:
    """Vorher -> Nachher jeder Platzierung: Bewegung in mindestens einer Kamera."""
    total = 0
    missed = []
    for path, cameras, base, truth in real_scenes:
        machine = DetectionMachine(base)
        for placement in truth.placements:
            before = _burst(path, cameras, placement.before_state_id)
            after = _burst(path, cameras, placement.state_id)
            total += 1
            if not machine._moved(before[-1], after[-1]):
                missed.append((path.name, placement.state_id))
    assert total > 0, "keine Platzierungen"
    assert missed == [], f"keine Bewegung bei {len(missed)} von {total} Platzierungen: {missed[:10]}"


@pytest.mark.replay
def test_real_removals_are_motion(real_scenes) -> None:
    """Vollständige und teilweise Entnahmen: Bewegung zwischen dem Zustand davor und dem Zustand danach."""
    total = 0
    missed = []
    for path, cameras, base, truth in real_scenes:
        machine = DetectionMachine(base)
        for infos in truth.scenes.values():
            for previous, info in zip(infos, infos[1:]):
                if info.kind != "removed":
                    continue
                total += 1
                a = _burst(path, cameras, previous.state_id)
                b = _burst(path, cameras, info.state_id)
                if not machine._moved(a[-1], b[-1]):
                    missed.append((path.name, info.state_id, "voll" if not info.darts else "teil"))
    assert total > 0, "keine Entnahmen"
    assert missed == [], f"keine Bewegung bei {len(missed)} von {total} Entnahmen: {missed[:10]}"


def _gap_scene(path, cameras, base, infos, timed=False, audit=None):
    """Alle Burstbilder zyklisch, echte Maschine und Standardzeiten, frischer Start je Szene."""
    from localdarts_vision.evaluation.automat import FRAME_STEP_S, rest_steps
    from localdarts_vision.evaluation.truth import read_frame, state_dir
    from replay_timing import ReplayClock

    empty = next((i for i in infos if i.kind == "empty" and not i.darts), None)
    assert empty is not None, f"keine Leerreferenz: {path.name}, {infos[0].state_id}"
    config = MachineConfig()
    machine = DetectionMachine(base, config)
    machine.set_empty_reference({c: read_frame(state_dir(path, empty.state_id), c, 0) for c in cameras})
    previous = empty
    clock = ReplayClock(path, cameras, audit)
    clock.reference(empty.state_id)
    for info in infos[infos.index(empty) + 1:]:
        burst = _burst(path, cameras, info.state_id)
        assert burst, f"keine Burstbilder: {info.state_id}"
        events = []
        clock.select(info.state_id)
        for i in range(len(burst) + rest_steps(config)):
            frames = burst[i % len(burst)]
            events.extend(clock.feed(machine, frames, timed=timed, cyclic=True))
        yield previous, info, events, machine.state
        previous = info


def _cyclic_scene(path, cameras, base, infos, timed=False):
    """Vertrag A aus 88618a8: sofortiges Erscheinen im lückenlosen 10-Hz-Strom.

    Historische Pausen werden ausdrücklich nicht modelliert (dafür Vertrag B).
    Einzelzeiten erhalten den relativen Kameraversatz aus state.json, auch beim
    zyklischen Rauschnachlauf; sie laufen stets vorwärts. Keine Wurfattrappe.
    """
    import json
    from localdarts_vision.evaluation.automat import FRAME_STEP_S, rest_steps
    from localdarts_vision.evaluation.truth import read_frame, state_dir

    empty = next(i for i in infos if i.kind == "empty" and not i.darts)
    machine = DetectionMachine(base)
    machine.set_empty_reference({c: read_frame(state_dir(path, empty.state_id), c, 0) for c in cameras})
    step, previous = 0, empty
    for info in infos[infos.index(empty) + 1:]:
        burst = _burst(path, cameras, info.state_id)
        data = json.loads((state_dir(path, info.state_id) / "state.json").read_text(encoding="utf-8"))
        times = {c: [f["t"] for f in data["cameras"][c]["frames"]] for c in cameras}
        events = []
        for i in range(len(burst) + rest_steps(machine._config)):
            index = i % len(burst)
            at = round(step * FRAME_STEP_S, 6)
            latest = max(times[c][index] for c in cameras)
            offsets = {c: times[c][index] - latest for c in cameras}
            # Die Analyse rundete auf 40 ms; das Archiv enthält bis 44,54 ms.
            # Originalversatz beibehalten. Er muss kleiner als der Modellschritt
            # bleiben, damit auch beim zyklischen Nachlauf alle Zeiten steigen.
            assert min(offsets.values()) > -FRAME_STEP_S, offsets
            source_times = {c: at + offsets[c] for c in cameras}
            events.extend(machine.feed_timed(burst[index], at, source_times) if timed
                          else machine.feed(burst[index], at))
            step += 1
        yield previous, info, events, machine.state
        previous = info


@pytest.mark.replay
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_real_hb1_partial_removal_never_creates_a_hit(real_scenes, timed) -> None:
    """Festlegung 4: HB1 vollständig bis zur echten Teilentnahme einspielen."""
    target = "0014_HB1-04"
    for path, cameras, base, truth in real_scenes:
        for infos in truth.scenes.values():
            ids = [i.state_id for i in infos]
            if target not in ids:
                continue
            prefix = infos[:ids.index(target) + 1]
            rows = list(_cyclic_scene(path, cameras, base, prefix, timed))
            previous, info, events, state = rows[-1]
            assert info.state_id == target and info.kind == "removed"
            assert 0 < len(info.darts) < len(previous.darts)
            assert any(hits(row[2]) for row in rows[:-1]), "Vorbedingung: kein Dart vor Teilentnahme erkannt"
            assert hits(events) == [], f"zusätzlicher Treffer bei {target}: {events}"
            assert empties(events) == []
            assert all(e.board in (BoardObservation.TEILENTNAHME, BoardObservation.UNBEKANNT)
                       for e in events if isinstance(e, BoardChanged)), events
            assert state not in ("BEWEGUNG", "GESPERRT")
            return
    pytest.skip(f"keine Dev-/Probe-Daten für {target}")


@pytest.mark.replay
@pytest.mark.sweep
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_real_replay_without_repeating_the_last_frame_reaches_rest(real_scenes, timed) -> None:
    """Festlegung 5: Alle Szenen, alle Ereignisse und Endzustände ohne eingefrorenes Schlussbild."""
    seen_states = 0
    stuck = []
    missing_empty = []
    false_empty = []
    removal_hits = []
    full_removals = 0
    scenes_done = 0
    first_hits, following_hits = [], []
    expected_scenes = sum(len(truth.scenes) for _, _, _, truth in real_scenes)
    for path, cameras, base, truth in real_scenes:
        for scene_id, infos in truth.scenes.items():
            for previous, info, events, state in _cyclic_scene(path, cameras, base, infos, timed):
                seen_states += 1
                if info.kind == "after" and len(info.darts) > len(previous.darts):
                    (following_hits if previous.darts else first_hits).append((info.state_id, len(hits(events))))
                if state in ("BEWEGUNG", "GESPERRT"):
                    stuck.append((path.name, info.state_id, state))
                if info.darts and empties(events):
                    false_empty.append((path.name, info.state_id))
                if (info.kind == "removed" or len(info.darts) < len(previous.darts)) and hits(events):
                    removal_hits.append((path.name, info.state_id, len(hits(events))))
                if info.kind == "removed" and not info.darts:
                    full_removals += 1
                    if not empties(events):
                        missing_empty.append((path.name, info.state_id))
            scenes_done += 1
    assert seen_states > 0, "keine Zustände eingespielt"
    assert scenes_done == expected_scenes
    assert full_removals > 0, "keine vollständigen Entnahmen eingespielt"
    assert (scenes_done, seen_states, len(first_hits), len(following_hits), full_removals) == (31, 121, 32, 53, 32)
    assert all(n == 1 for _, n in first_hits + following_hits), (first_hits, following_hits)
    assert not (stuck or false_empty or removal_hits or missing_empty), (
        f"{scenes_done} Szenen, {seen_states} Zustände; keine Ruhe: {stuck}; "
        f"falsches LEER: {false_empty}; Treffer bei Entnahmen: {removal_hits}; "
        f"LEER fehlt bei {len(missing_empty)}/{full_removals} Entnahmen: {missing_empty}"
    )


@pytest.mark.replay
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_review4_real_healthy_scenes_settle_with_hits(real_scenes, timed):
    targets = {"0015_P03-03", "0005_H01A-02", "0006_H01A-03", "0007_H01A-04",
               "0008_H01A-05", "0020_H20C-03"}
    seen, bad = set(), []
    for path, cameras, base, truth in real_scenes:
        for infos in truth.scenes.values():
            if not any(i.state_id in targets for i in infos):
                continue
            last = max(n for n, i in enumerate(infos) if i.state_id in targets)
            for previous, info, events, state in _cyclic_scene(path, cameras, base, infos[:last + 1], timed):
                if info.state_id in targets:
                    seen.add(info.state_id)
                    if state in ("BEWEGUNG", "GESPERRT") or (info.kind == "after" and not hits(events)):
                        bad.append((info.state_id, state, len(hits(events))))
    assert seen == targets
    assert not bad, bad


@pytest.fixture(scope="module", params=(False, True), ids=("feed", "feed_timed"))
def archive_gap_replay(real_scenes, request):
    """Ein Replay pro Feed-Pfad; nur Ereignisse/Zustände halten, keine Bildkopien.

    Vertrag B mit historischen Lücken, getrennt vom Dauerstromvertrag A. Die Ruhe innerhalb
    der gespeicherten Bursts prüft test_real_consecutive_burst_frames_are_never_motion.
    """
    rows = []
    scenes_done = 0
    for path, cameras, base, truth in real_scenes:
        for infos in truth.scenes.values():
            audit = []
            replay = list(_gap_scene(path, cameras, base, infos, request.param, audit))
            for (previous, info, events, state), timing in zip(replay, audit, strict=True):
                assert timing["state"] == info.state_id
                rows.append((path.name, previous, info, events, state, timing))
            scenes_done += 1
    assert rows, "keine archivierten Zustände geprüft"
    assert scenes_done == sum(len(truth.scenes) for _, _, _, truth in real_scenes)
    return rows


@pytest.mark.replay
def test_real_archive_gaps_never_report_false_empty(archive_gap_replay):
    occupied = [row for row in archive_gap_replay if row[2].darts]
    assert occupied, "keine belegten Archivzustände geprüft"
    assert [(dataset, info.state_id) for dataset, _, info, events, _, _ in occupied
            if empties(events)] == []


@pytest.mark.replay
def test_real_archive_gaps_never_report_a_hit_during_removal(archive_gap_replay):
    removals = [row for row in archive_gap_replay
                if row[2].kind == "removed" or len(row[2].darts) < len(row[1].darts)]
    assert removals, "keine Entnahmen geprüft"
    assert [(dataset, info.state_id) for dataset, _, info, events, _, _ in removals
            if hits(events)] == []


@pytest.mark.replay
def test_real_archive_gaps_never_book_unobserved_throws(archive_gap_replay):
    """Nach Ausfall bei belegtem Board darf ein ruhiger Burst nicht automatisch entsperren."""
    limit = MachineConfig().max_frame_gap_s
    assert all(timing["gap_s"] > limit and timing["loss"]
               for _, _, _, _, _, timing in archive_gap_replay), "Archivlücke nicht als Bildausfall eingespielt"
    assert [(dataset, info.state_id) for dataset, _, info, events, _, _ in archive_gap_replay
            if hits(events)] == []


@pytest.mark.replay
def test_real_archive_gaps_never_stay_in_motion(archive_gap_replay):
    assert [(dataset, info.state_id) for dataset, _, info, _, state, _ in archive_gap_replay
            if state == "BEWEGUNG"] == []


@pytest.mark.replay
def test_real_archive_gaps_full_removals_end_empty(archive_gap_replay):
    removals = [row for row in archive_gap_replay if row[2].kind == "removed" and not row[2].darts]
    assert removals, "keine vollständigen Entnahmen geprüft"
    for dataset, _, info, events, state, _ in removals:
        boards = [event.board for event in events if isinstance(event, BoardChanged)]
        assert boards and boards[-1] is BoardObservation.LEER, (dataset, info.state_id, boards)
        assert state == "RUHE", (dataset, info.state_id, state)


@pytest.mark.replay
def test_real_archive_p02_accepted_reference_reaches_rest(archive_gap_replay):
    accepted = [row for row in archive_gap_replay
                if row[0] == "probe-2026-11-06" and row[2].state_id == "0008_P02-02-before"]
    assert len(accepted) == 1, "P02-Referenzannahme fehlt oder ist doppelt"
    _, _, _, events, state, timing = accepted[0]
    assert timing["loss"] and timing["recorded_reset"]
    assert state == "RUHE"
    assert not hits(events) and not empties(events)
