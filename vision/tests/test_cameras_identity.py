"""PK-03: Kameraidentität per Bildinhalt (E-03, CAM-002, CAM-006, EVT-16).

Alle Bilder sind synthetisch und deterministisch aus Seeds erzeugt. Jede Szene ist eine größere
„Welt“, aus der eine Kameraansicht perspektivisch herausgerechnet wird. So bleibt das Bild auch
bei Verschiebung vollständig gefüllt, und Abweichungen entstehen wie bei einer echten Kamera.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from localdarts_vision.cameras.identity import (
    CameraMatch,
    IdentityConfig,
    IdentityResult,
    IdentityStatus,
    Reference,
    identify,
    load_references,
)

WIDTH, HEIGHT = 640, 360
MARGIN = 100
CAMERA_IDS = ("cam_a", "cam_b", "cam_c")
SCENE_SEEDS = {"cam_a": 101, "cam_b": 202, "cam_c": 303}
FOREIGN_SEED = 909


@pytest.fixture(autouse=True)
def no_real_camera(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("Tests dürfen keine echte Kamera öffnen")

    monkeypatch.setattr(cv2, "VideoCapture", forbidden)


def world(seed: int) -> np.ndarray:
    """Strukturreiche Szene: Grundtextur mit Zufallslinien, Kreisen und Rechtecken."""
    rng = np.random.default_rng(seed)
    height, width = HEIGHT + 2 * MARGIN, WIDTH + 2 * MARGIN
    coarse = rng.integers(40, 216, size=(height // 24, width // 24, 3), dtype=np.uint8)
    image = cv2.resize(coarse, (width, height), interpolation=cv2.INTER_CUBIC)
    for _ in range(1600):
        color = tuple(int(c) for c in rng.integers(0, 256, size=3))
        x, y = int(rng.integers(0, width)), int(rng.integers(0, height))
        kind = int(rng.integers(0, 3))
        if kind == 0:
            dx, dy = (int(v) for v in rng.integers(-70, 71, size=2))
            cv2.line(image, (x, y), (x + dx, y + dy), color, int(rng.integers(1, 3)), cv2.LINE_AA)
        elif kind == 1:
            cv2.circle(image, (x, y), int(rng.integers(2, 16)), color, -1, cv2.LINE_AA)
        else:
            w, h = (int(v) for v in rng.integers(3, 26, size=2))
            cv2.rectangle(image, (x, y), (x + w, y + h), color, -1)
    return image


WORLDS = {seed: world(seed) for seed in (*SCENE_SEEDS.values(), FOREIGN_SEED)}


def full_view_quad() -> np.ndarray:
    return np.float32([[MARGIN, MARGIN], [MARGIN + WIDTH, MARGIN],
                       [MARGIN + WIDTH, MARGIN + HEIGHT], [MARGIN, MARGIN + HEIGHT]])


def view(seed: int, *, quad: np.ndarray | None = None, jitter_seed: int | None = None,
         shift: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    """Kameraansicht der Welt `seed`.

    `quad`: Ausschnitt in Weltkoordinaten; `jitter_seed`: leichte Perspektive (Ecken um bis zu
    3 px) und Sensorrauschen; `shift`: Verschiebung des Bildinhalts in Pixeln.
    """
    source = (full_view_quad() if quad is None else quad).copy()
    source -= np.float32(shift)
    target = np.float32([[0, 0], [WIDTH, 0], [WIDTH, HEIGHT], [0, HEIGHT]])
    if jitter_seed is not None:
        source += np.random.default_rng(jitter_seed).uniform(-3.0, 3.0, size=(4, 2)).astype(
            np.float32)
    matrix = cv2.getPerspectiveTransform(source, target)
    image = cv2.warpPerspective(WORLDS[seed], matrix, (WIDTH, HEIGHT), flags=cv2.INTER_LINEAR)
    if jitter_seed is not None:
        noise = np.random.default_rng(jitter_seed + 1).integers(-4, 5, size=image.shape)
        image = np.clip(image.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return image


def calibration_points() -> np.ndarray:
    angles = np.linspace(0.0, 2.0 * np.pi, num=8, endpoint=False)
    center = np.array([WIDTH / 2.0, HEIGHT / 2.0])
    return center + 130.0 * np.column_stack((np.cos(angles), np.sin(angles)))


def reference(camera_id: str, image: np.ndarray) -> Reference:
    return Reference(camera_id=camera_id, image=image, points=calibration_points())


@pytest.fixture(scope="module")
def references() -> dict[str, Reference]:
    return {cid: reference(cid, view(SCENE_SEEDS[cid])) for cid in CAMERA_IDS}


def frame_of(camera_id: str, jitter_seed: int = 1, **kwargs) -> np.ndarray:
    return view(SCENE_SEEDS[camera_id], jitter_seed=jitter_seed, **kwargs)


def mixed_frame(major: str, minor: str) -> np.ndarray:
    """Bild aus zwei Szenen: `major` belegt 60 % der Breite, damit es der beste Kandidat bleibt
    und erst der fehlende Abstand zum Zweitbesten die Zuordnung verhindert (keine
    Doppelbelegung). Geändert: Statt eines senkrechten Schnitts bei 60 % der Breite wechseln
    20 px breite Streifen (3 von 5 für `major`). Nur der Board-Bereich zählt, und beide Szenen
    sollen ihn weiterhin räumlich abdecken, sonst läge ihr Zweitplatz bei null."""
    from_major = (np.arange(WIDTH) // 20) % 5 < 3
    mixed = frame_of(minor).copy()
    mixed[:, from_major] = frame_of(major)[:, from_major]
    return mixed


def assert_no_wrong_assignment(result: IdentityResult, expected: dict[str, int]) -> None:
    """Eine Teilzuordnung ist nicht festgelegt; was gemeldet wird, darf aber nie falsch sein."""
    for camera_id, device in result.assignment.items():
        assert expected.get(camera_id) == device


# --- Vertrag der Typen --------------------------------------------------------------------------


def test_default_config_matches_contract() -> None:
    config = IdentityConfig()
    assert (config.min_inliers, config.min_ratio, config.max_drift_px) == (150, 3.0, 12.0)


def test_status_members_match_contract() -> None:
    assert {s.name for s in IdentityStatus} == {"EINDEUTIG", "MEHRDEUTIG", "UNBEKANNT"}


# --- Eindeutige Zuordnung -----------------------------------------------------------------------


@pytest.mark.parametrize("order", list(itertools.permutations(CAMERA_IDS)),
                         ids=lambda order: "-".join(c[-1] for c in order))
def test_swapped_devices_give_correct_bijective_assignment(
        references: dict[str, Reference], order: tuple[str, str, str]) -> None:
    frames = {device: frame_of(cid, jitter_seed=10 + device) for device, cid in enumerate(order)}

    result = identify(frames, references)

    assert result.status is IdentityStatus.EINDEUTIG
    assert result.assignment == {cid: device for device, cid in enumerate(order)}


def test_assignment_does_not_depend_on_index_values(references: dict[str, Reference]) -> None:
    frames = {7: frame_of("cam_b"), 0: frame_of("cam_c"), 23: frame_of("cam_a")}

    result = identify(frames, references)

    assert result.status is IdentityStatus.EINDEUTIG
    assert result.assignment == {"cam_a": 23, "cam_b": 7, "cam_c": 0}


def test_matches_report_one_entry_per_device_with_evidence(
        references: dict[str, Reference]) -> None:
    frames = {0: frame_of("cam_c"), 1: frame_of("cam_a"), 2: frame_of("cam_b")}
    config = IdentityConfig()

    result = identify(frames, references, config)

    assert all(isinstance(match, CameraMatch) for match in result.matches)
    by_device = {match.device: match for match in result.matches}
    assert sorted(by_device) == [0, 1, 2] and len(result.matches) == 3
    assert {d: m.camera_id for d, m in by_device.items()} == {0: "cam_c", 1: "cam_a", 2: "cam_b"}
    for match in by_device.values():
        assert match.inliers >= config.min_inliers
        assert match.inliers >= config.min_ratio * match.runner_up
        assert match.drift_px is not None and match.drift_px <= config.max_drift_px


def test_identify_is_stateless_after_replugging(references: dict[str, Reference]) -> None:
    """EVT-16: Nach dem Umstecken gilt nur das neue Bild, nie die alte Zuordnung."""
    before = identify({0: frame_of("cam_a"), 1: frame_of("cam_b"), 2: frame_of("cam_c")},
                      references)
    after = identify({0: frame_of("cam_b"), 1: frame_of("cam_c"), 2: frame_of("cam_a")},
                     references)

    assert before.assignment == {"cam_a": 0, "cam_b": 1, "cam_c": 2}
    assert after.status is IdentityStatus.EINDEUTIG
    assert after.assignment == {"cam_b": 0, "cam_c": 1, "cam_a": 2}


def test_repeated_call_gives_same_decision(references: dict[str, Reference]) -> None:
    frames = {0: frame_of("cam_b"), 1: frame_of("cam_a"), 2: frame_of("cam_c")}

    first = identify(frames, references)
    second = identify(frames, references)

    assert (first.status, first.assignment) == (second.status, second.assignment)


def test_inputs_stay_unchanged(references: dict[str, Reference]) -> None:
    frames = {0: frame_of("cam_a"), 1: frame_of("cam_b"), 2: frame_of("cam_c")}
    copies = {device: image.copy() for device, image in frames.items()}

    identify(frames, references)

    for device, image in frames.items():
        np.testing.assert_array_equal(image, copies[device])


def test_three_perspectives_of_one_scene_are_separated() -> None:
    """Echter Aufbau (EVT-16): Alle Kameras sehen dieselbe Szene aus verschiedenen Richtungen."""
    seed = SCENE_SEEDS["cam_a"]
    right, bottom = MARGIN + WIDTH, MARGIN + HEIGHT
    quads = {
        "cam_a": np.float32([[14, 14], [right + 80, MARGIN + 80],
                             [right + 80, bottom - 80], [14, bottom + 80]]),
        "cam_b": np.float32([[MARGIN + 90, 14], [right - 90, 14],
                             [right + 80, bottom + 80], [14, bottom + 80]]),
        "cam_c": np.float32([[14, MARGIN + 80], [right + 80, 14],
                             [right + 80, bottom + 80], [14, bottom - 80]]),
    }
    references = {cid: reference(cid, view(seed, quad=quad)) for cid, quad in quads.items()}
    frames = {0: view(seed, quad=quads["cam_c"], jitter_seed=31),
              1: view(seed, quad=quads["cam_a"], jitter_seed=32),
              2: view(seed, quad=quads["cam_b"], jitter_seed=33)}

    result = identify(frames, references)

    assert result.status is IdentityStatus.EINDEUTIG
    assert result.assignment == {"cam_c": 0, "cam_a": 1, "cam_b": 2}


# --- Mehrdeutig ---------------------------------------------------------------------------------


def test_two_devices_with_same_reference_are_ambiguous(references: dict[str, Reference]) -> None:
    frames = {0: frame_of("cam_a", jitter_seed=41), 1: frame_of("cam_a", jitter_seed=42),
              2: frame_of("cam_b")}

    result = identify(frames, references)

    assert result.status is IdentityStatus.MEHRDEUTIG
    assert result.assignment == {}


def test_identical_frames_on_all_devices_are_ambiguous(references: dict[str, Reference]) -> None:
    image = frame_of("cam_c")

    result = identify({0: image, 1: image.copy(), 2: image.copy()}, references)

    assert result.status is IdentityStatus.MEHRDEUTIG
    assert result.assignment == {}


def test_low_ratio_blocks_unique_status_for_identical_references() -> None:
    """Zwei gleiche Referenzen trennen nichts: Eine Bijektion darf hier nicht geraten werden."""
    twin = view(SCENE_SEEDS["cam_a"])
    references = {"cam_a": reference("cam_a", twin), "cam_b": reference("cam_b", twin.copy()),
                  "cam_c": reference("cam_c", view(SCENE_SEEDS["cam_c"]))}
    frames = {0: frame_of("cam_a", jitter_seed=45), 1: frame_of("cam_a", jitter_seed=46),
              2: frame_of("cam_c")}

    result = identify(frames, references)

    assert result.status is not IdentityStatus.EINDEUTIG


def test_low_ratio_blocks_unique_status_for_mixed_scene(references: dict[str, Reference]) -> None:
    """Ein Bild aus zwei Szenen hat genug Treffer für beide, aber keinen klaren Abstand."""
    frames = {0: mixed_frame("cam_a", "cam_c"), 1: frame_of("cam_b"), 2: frame_of("cam_c")}
    # Geändert: niedrigeres min_inliers, damit der Abstand (nicht die Trefferzahl) entscheidet.
    config = IdentityConfig(min_inliers=50)

    result = identify(frames, references, config)

    assert result.status is not IdentityStatus.EINDEUTIG
    mixed = next(match for match in result.matches if match.device == 0)
    assert mixed.camera_id == "cam_a"
    assert mixed.inliers < config.min_ratio * mixed.runner_up


def test_min_ratio_of_config_is_used(references: dict[str, Reference]) -> None:
    """Das Mischbild hat zwei echte Kandidaten; ihr Abstand erreicht den Grenzwert nie."""
    frames = {0: mixed_frame("cam_a", "cam_b"), 1: frame_of("cam_b"), 2: frame_of("cam_c")}

    result = identify(frames, references, IdentityConfig(min_inliers=10, min_ratio=50.0))

    assert result.status is not IdentityStatus.EINDEUTIG


# --- Unbekannt ----------------------------------------------------------------------------------


def test_foreign_scene_is_unknown(references: dict[str, Reference]) -> None:
    frames = {0: frame_of("cam_a"), 1: view(FOREIGN_SEED, jitter_seed=51), 2: frame_of("cam_c")}

    result = identify(frames, references)

    assert result.status is IdentityStatus.UNBEKANNT
    assert_no_wrong_assignment(result, {"cam_a": 0, "cam_c": 2})
    foreign = next(match for match in result.matches if match.device == 1)
    assert foreign.camera_id is None
    assert foreign.inliers < IdentityConfig().min_inliers


def test_black_frame_is_unknown(references: dict[str, Reference]) -> None:
    black = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    frames = {0: frame_of("cam_a"), 1: frame_of("cam_b"), 2: black}

    result = identify(frames, references)

    assert result.status is IdentityStatus.UNBEKANNT
    assert_no_wrong_assignment(result, {"cam_a": 0, "cam_b": 1})
    blank = next(match for match in result.matches if match.device == 2)
    assert blank.camera_id is None
    assert blank.inliers < IdentityConfig().min_inliers
    assert blank.drift_px is None


def test_all_black_frames_are_unknown(references: dict[str, Reference]) -> None:
    frames = {device: np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8) for device in range(3)}

    result = identify(frames, references)

    assert result.status is IdentityStatus.UNBEKANNT
    assert result.assignment == {}


def test_missing_camera_is_unknown(references: dict[str, Reference]) -> None:
    frames = {0: frame_of("cam_b"), 1: frame_of("cam_c")}

    result = identify(frames, references)

    assert result.status is IdentityStatus.UNBEKANNT
    assert "cam_a" not in result.assignment
    assert_no_wrong_assignment(result, {"cam_b": 0, "cam_c": 1})


def test_no_frames_are_unknown(references: dict[str, Reference]) -> None:
    result = identify({}, references)

    assert result.status is IdentityStatus.UNBEKANNT
    assert result.assignment == {}
    assert result.matches == ()


def test_no_references_is_never_unique() -> None:
    """„Jede Referenz zugeordnet“ darf bei null Referenzen nicht leer wahr werden."""
    assert identify({0: frame_of("cam_a")}, {}).status is not IdentityStatus.EINDEUTIG
    assert identify({}, {}).status is not IdentityStatus.EINDEUTIG


def test_one_camera_losing_structure_in_a_single_frame_is_unknown(
        references: dict[str, Reference]) -> None:
    """Gegenfall: Dasselbe Gerät war gerade eindeutig, ein strukturloses Bild hebt das auf."""
    frames = {0: frame_of("cam_a"), 1: frame_of("cam_b"), 2: frame_of("cam_c")}
    assert identify(frames, references).status is IdentityStatus.EINDEUTIG

    frames[1] = cv2.GaussianBlur(frames[1], (0, 0), sigmaX=30.0)
    result = identify(frames, references)

    assert result.status is IdentityStatus.UNBEKANNT
    assert_no_wrong_assignment(result, {"cam_a": 0, "cam_b": 1, "cam_c": 2})
    blurred = next(match for match in result.matches if match.device == 1)
    assert blurred.inliers < IdentityConfig().min_inliers


def test_min_inliers_of_config_is_used(references: dict[str, Reference]) -> None:
    frames = {0: frame_of("cam_a"), 1: frame_of("cam_b"), 2: frame_of("cam_c")}

    result = identify(frames, references, IdentityConfig(min_inliers=1_000_000))

    assert result.status is IdentityStatus.UNBEKANNT


# --- Drift --------------------------------------------------------------------------------------


def test_drift_over_limit_on_one_device_blocks_unique_status(
        references: dict[str, Reference]) -> None:
    frames = {0: frame_of("cam_a"), 1: view(SCENE_SEEDS["cam_b"], shift=(30.0, 0.0)),
              2: frame_of("cam_c")}

    result = identify(frames, references)

    assert result.status is not IdentityStatus.EINDEUTIG
    drifted = next(match for match in result.matches if match.device == 1)
    assert drifted.drift_px == pytest.approx(30.0, abs=4.0)


def test_drift_under_limit_stays_unique(references: dict[str, Reference]) -> None:
    frames = {0: view(SCENE_SEEDS["cam_a"], shift=(0.0, 6.0)), 1: frame_of("cam_b"),
              2: frame_of("cam_c")}

    result = identify(frames, references)

    assert result.status is IdentityStatus.EINDEUTIG
    assert result.assignment == {"cam_a": 0, "cam_b": 1, "cam_c": 2}
    moved = next(match for match in result.matches if match.device == 0)
    assert moved.drift_px == pytest.approx(6.0, abs=2.0)


def test_max_drift_of_config_is_used(references: dict[str, Reference]) -> None:
    frames = {0: view(SCENE_SEEDS["cam_a"], shift=(30.0, 0.0)),
              1: view(SCENE_SEEDS["cam_b"], shift=(30.0, 0.0)),
              2: view(SCENE_SEEDS["cam_c"], shift=(30.0, 0.0))}

    tolerant = identify(frames, references, IdentityConfig(max_drift_px=100.0))
    strict = identify(frames, references, IdentityConfig(max_drift_px=10.0))

    assert tolerant.status is IdentityStatus.EINDEUTIG
    assert tolerant.assignment == {"cam_a": 0, "cam_b": 1, "cam_c": 2}
    assert strict.status is not IdentityStatus.EINDEUTIG


# --- Referenzen laden ---------------------------------------------------------------------------


def write_reference(root: Path, camera_id: str, image: np.ndarray,
                    points: dict[str, list[float]]) -> None:
    directory = root / camera_id
    directory.mkdir(parents=True)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    (directory / "board_reference.png").write_bytes(encoded.tobytes())
    (directory / "board.json").write_text(json.dumps({"points": points}), encoding="utf-8")


def test_load_references_reads_image_and_points(tmp_path: Path) -> None:
    image_a, image_b = view(SCENE_SEEDS["cam_a"]), view(SCENE_SEEDS["cam_b"])
    write_reference(tmp_path, "cam_a", image_a, {"D20": [480.5, 40.25], "D3": [480.0, 500.0]})
    write_reference(tmp_path, "cam_b", image_b, {"D20": [100.0, 200.0], "D6": [800.0, 210.5],
                                                 "D11": [90.0, 215.0]})

    loaded = load_references(tmp_path)

    assert set(loaded) == {"cam_a", "cam_b"}
    assert loaded["cam_a"].camera_id == "cam_a"
    np.testing.assert_array_equal(loaded["cam_a"].image, image_a)
    assert loaded["cam_a"].points.shape == (2, 2)
    assert loaded["cam_b"].points.shape == (3, 2)
    assert {tuple(float(v) for v in row) for row in loaded["cam_a"].points} == {
        (480.5, 40.25), (480.0, 500.0)}


def test_load_references_supports_non_ascii_paths(tmp_path: Path) -> None:
    """`cv2.imread` scheitert unter Windows daran (`recording/format.py` meidet es deshalb)."""
    root = tmp_path / "Kalibrierung-äöü"
    write_reference(root, "cam_a", view(SCENE_SEEDS["cam_a"]), {"D20": [1.0, 2.0]})

    assert load_references(root)["cam_a"].image.shape == (HEIGHT, WIDTH, 3)


def test_loaded_references_identify_swapped_devices(tmp_path: Path) -> None:
    for camera_id in CAMERA_IDS:
        points = {f"p{i}": [float(x), float(y)] for i, (x, y) in enumerate(calibration_points())}
        write_reference(tmp_path, camera_id, view(SCENE_SEEDS[camera_id]), points)

    result = identify({0: frame_of("cam_c"), 1: frame_of("cam_a"), 2: frame_of("cam_b")},
                      load_references(tmp_path))

    assert result.status is IdentityStatus.EINDEUTIG
    assert result.assignment == {"cam_c": 0, "cam_a": 1, "cam_b": 2}


def test_load_references_never_returns_incomplete_reference(tmp_path: Path) -> None:
    """Ob abgelehnt oder ausgelassen ist nicht festgelegt, nur keine Referenz ohne Bild."""
    write_reference(tmp_path, "cam_a", view(SCENE_SEEDS["cam_a"]), {"D20": [1.0, 2.0]})
    write_reference(tmp_path, "cam_b", view(SCENE_SEEDS["cam_b"]), {"D20": [1.0, 2.0]})
    (tmp_path / "cam_b" / "board_reference.png").unlink()

    try:
        loaded = load_references(tmp_path)
    except Exception:  # noqa: BLE001 – Ablehnung ist zulässig
        return
    assert "cam_b" not in loaded


# --- Board-Bereich statt Gesamtbild (Review 1, Befund 1) ----------------------------------------


def board_disc_mask(radius: float = 175.0) -> np.ndarray:
    """Kreisscheibe um die Mitte der Kalibrierpunkte; deckt Punkte und erweiterte Hülle ab."""
    mask = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
    cv2.circle(mask, (WIDTH // 2, HEIGHT // 2), int(radius), 255, -1)
    return mask.astype(bool)


def frame_with_board_content(camera_id: str, board_content: np.ndarray) -> np.ndarray:
    """Hintergrund der Kamera unverändert, im Board-Bereich anderer Inhalt."""
    frame = frame_of(camera_id).copy()
    mask = board_disc_mask()
    frame[mask] = board_content[mask]
    return frame


def test_board_moved_alone_with_unchanged_background_is_not_unique(
        references: dict[str, Reference]) -> None:
    """Gegenfall aus dem Review: Board-Region einschließlich aller Kalibrierpunkte um 35 px
    verschoben, der Hintergrund bleibt. Das Gesamtbild-Verfahren meldete EINDEUTIG (2,5 px Drift)."""
    moved_board = view(SCENE_SEEDS["cam_b"], jitter_seed=1, shift=(35.0, 0.0))
    frames = {0: frame_of("cam_a"), 1: frame_with_board_content("cam_b", moved_board),
              2: frame_of("cam_c")}

    result = identify(frames, references)

    assert result.status is not IdentityStatus.EINDEUTIG
    assert_no_wrong_assignment(result, {"cam_a": 0, "cam_b": 1, "cam_c": 2})
    moved = next(match for match in result.matches if match.device == 1)
    assert moved.drift_px is None or moved.drift_px > IdentityConfig().max_drift_px


def test_background_alone_cannot_identify_a_camera(references: dict[str, Reference]) -> None:
    """Das Board fehlt (fremder Inhalt im Board-Bereich), der Hintergrund passt zur Referenz."""
    foreign_board = view(FOREIGN_SEED, jitter_seed=3)
    frames = {0: frame_of("cam_a"), 1: frame_with_board_content("cam_b", foreign_board),
              2: frame_of("cam_c")}

    result = identify(frames, references)

    assert result.status is IdentityStatus.UNBEKANNT
    blind = next(match for match in result.matches if match.device == 1)
    assert blind.camera_id is None
    assert blind.inliers < IdentityConfig().min_inliers


def test_inliers_in_only_one_part_of_the_board_are_not_enough(
        references: dict[str, Reference]) -> None:
    """Räumliche Abdeckung: Nur eine Hälfte des Board-Bereichs passt (zwei von vier Quadranten)."""
    half = frame_of("cam_b").copy()
    half[:, WIDTH // 2:] = view(FOREIGN_SEED, jitter_seed=4)[:, WIDTH // 2:]
    frames = {0: frame_of("cam_a"), 1: half, 2: frame_of("cam_c")}
    config = IdentityConfig(min_inliers=40)  # Die Trefferzahl allein soll nicht entscheiden.

    result = identify(frames, references, config)

    assert result.status is not IdentityStatus.EINDEUTIG
    partial = next(match for match in result.matches if match.device == 1)
    assert partial.camera_id is None


def test_board_region_without_area_never_identifies() -> None:
    """Kollineare Kalibrierpunkte spannen keinen Board-Bereich auf."""
    line = np.column_stack((np.linspace(100.0, 500.0, 6), np.full(6, 180.0)))
    references = {cid: Reference(cid, view(SCENE_SEEDS[cid]), line) for cid in CAMERA_IDS}
    frames = {device: frame_of(cid) for device, cid in enumerate(CAMERA_IDS)}

    result = identify(frames, references)

    assert result.status is not IdentityStatus.EINDEUTIG
    assert all(match.camera_id is None for match in result.matches)


def test_whole_board_region_still_identifies_after_small_camera_shift(
        references: dict[str, Reference]) -> None:
    """Gegenprobe: Verschiebt sich das ganze Bild (Board und Hintergrund), bleibt es erlaubt."""
    frames = {device: view(SCENE_SEEDS[cid], jitter_seed=60 + device, shift=(5.0, -4.0))
              for device, cid in enumerate(CAMERA_IDS)}

    result = identify(frames, references)

    assert result.status is IdentityStatus.EINDEUTIG


def test_zero_or_two_calibration_points_give_no_match(references: dict[str, Reference]) -> None:
    for count in (0, 2):
        broken = {cid: Reference(cid, ref.image, ref.points[:count]) for cid, ref in
                  references.items()}
        frames = {i: frame_of(cid) for i, cid in enumerate(broken)}

        result = identify(frames, broken)

        assert result.status is IdentityStatus.UNBEKANNT
        assert all(match.camera_id is None for match in result.matches)
