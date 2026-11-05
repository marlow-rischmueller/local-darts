"""PK-05 Teil a: observe_camera (Vorher-/Nachher-Bild -> Spitze und Schaftachse einer Kamera).

Das Orakel ist die synthetische Szene aus `detect_helpers` (3D-Dart, Lochkamera). Wahre Spitze und Achse im
Bild kommen aus der Projektion der Szenenbeschreibung, nicht aus der Implementierung.

Toleranzen (begründet):
- Spitze im Bild: 5 px. Die Dartspitze ist im Bild weniger als 1 px breit, Rauschen sigma 1.5 und
  Schwelle 25 verschieben die sichtbare Spitze um höchstens einige Pixel.
- Spitze in Millimetern: der Fehler, den 5 px in beliebiger Richtung an dieser Stelle verursachen (`mm_bound`);
  das Rig liefert 0.5 .. 1.5 mm/px, die Grenze ist also keine freie Zahl.
- Achsenrichtung im Bild: 10 Grad. Der Schaft ist 100 .. 215 px lang; die breite Flight (bis 28 mm) und
  Hintergrundrauschen verschieben eine Silhouettenachse um einige Grad (ein einfacher PCA-Fit über die ganze
  Silhouette erreicht 5 .. 8 Grad). Entscheidend ist ohnehin die Linie durch die wahre Spitze (siehe unten).
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from detect_helpers import (
    CAMERA_IDS,
    DartSpec,
    Sim,
    angle_between_lines_deg,
    board_point,
    dart_line_px,
    make_rig,
    mm_bound,
    point_line_distance,
)
from localdarts_vision.detection import CameraObservation, DetectionConfig, observe_camera

TIP_PX_TOL = 5.0
AXIS_DEG_TOL = 10.0

DARTS = {
    "t20": DartSpec(*board_point(20, 103), tilt_deg=20.0, azimuth_deg=180.0),
    "s11_aussen": DartSpec(*board_point(11, 130), tilt_deg=25.0, azimuth_deg=120.0),
    "s3_innen": DartSpec(*board_point(3, 60), tilt_deg=15.0, azimuth_deg=250.0),
    "d6": DartSpec(*board_point(6, 166), tilt_deg=25.0, azimuth_deg=300.0),
}


@pytest.fixture(scope="module")
def rig():
    return make_rig()


@pytest.fixture
def sim(rig):
    return Sim(rig)


@pytest.fixture(scope="module")
def cals(rig):
    return {cid: cam.calibration() for cid, cam in rig.items()}


def observe(sim: Sim, cals, cid: str, before_darts=(), after_darts=(), *, after_kwargs=None, before_kwargs=None):
    before = sim.frames(before_darts, **(before_kwargs or {}))[cid]
    after = sim.frames(after_darts, **(after_kwargs or {}))[cid]
    return observe_camera(before, after, cals[cid])


def assert_not_found(obs: CameraObservation, cid: str):
    assert isinstance(obs, CameraObservation)
    assert obs.camera_id == cid
    assert obs.found is False
    assert isinstance(obs.reason, str) and obs.reason
    assert obs.tip_px is None and obs.tip_mm is None
    assert obs.axis_px is None and obs.axis_mm is None


# ---------------------------------------------------------------------------------------------
# Treffer: Spitze und Achse
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cid", CAMERA_IDS)
@pytest.mark.parametrize("name", sorted(DARTS))
def test_tip_and_axis_match_the_oracle(sim, rig, cals, cid, name):
    spec = DARTS[name]
    obs = observe(sim, cals, cid, (), (spec,))
    assert obs.found, obs.reason
    assert obs.camera_id == cid
    assert obs.area_px >= DetectionConfig().min_area_px

    true_tip, true_far = dart_line_px(rig[cid], spec)
    assert math.dist(obs.tip_px, true_tip) <= TIP_PX_TOL

    # Achse: Richtung im Bild stimmt, die wahre Spitze liegt auf der Achse
    a0, a1 = obs.axis_px
    assert angle_between_lines_deg(a0, a1, true_tip, true_far) <= AXIS_DEG_TOL
    assert point_line_distance(true_tip, a0, a1) <= TIP_PX_TOL

    # Millimeter: Spitze und Achse in der Boardebene
    bound = mm_bound(rig[cid], spec, TIP_PX_TOL)
    truth = np.array([spec.x, spec.y])
    assert np.linalg.norm(np.array(obs.tip_mm) - truth) <= bound
    m0, m1 = obs.axis_mm
    assert point_line_distance(truth, m0, m1) <= bound
    # Konsistenz mit der Kalibrierung: tip_mm ist tip_px, in die Boardebene zurückgerechnet
    assert np.allclose(cals[cid].to_board([obs.tip_px])[0], obs.tip_mm, atol=0.05)


@pytest.mark.parametrize("cid", CAMERA_IDS)
def test_axis_mm_matches_the_oracle_line(sim, rig, cals, cid):
    """Die Boardachse ist die Projektion des Schafts auf die Boardebene; Richtung innerhalb 10 Grad."""
    spec = DARTS["t20"]
    obs = observe(sim, cals, cid, (), (spec,))
    assert obs.found
    tip_px, far_px = dart_line_px(rig[cid], spec)
    true_axis = cals[cid].to_board([tip_px, far_px])
    m0, m1 = obs.axis_mm
    assert angle_between_lines_deg(m0, m1, true_axis[0], true_axis[1]) <= 10.0


def test_tip_is_the_board_side_end_of_the_axis(sim, rig, cals):
    """Die Spitze ist das boardseitige Ende: sie liegt näher an der wahren Spitze als der schaftferne Punkt."""
    spec = DARTS["s11_aussen"]
    for cid in CAMERA_IDS:
        obs = observe(sim, cals, cid, (), (spec,))
        assert obs.found
        true_tip, true_far = dart_line_px(rig[cid], spec)
        assert math.dist(obs.tip_px, true_tip) < math.dist(obs.tip_px, true_far)


def test_dart_with_stronger_noise_is_still_found(rig, cals):
    sim = Sim(rig, noise_sigma=4.0, seed=3)
    spec = DARTS["t20"]
    for cid in CAMERA_IDS:
        obs = observe(sim, cals, cid, (), (spec,))
        assert obs.found, (cid, obs.reason)
        assert math.dist(obs.tip_px, dart_line_px(rig[cid], spec)[0]) <= TIP_PX_TOL


def test_inputs_are_not_modified(sim, cals):
    before = sim.frames(())["S20"].copy()
    after = sim.frames((DARTS["t20"],))["S20"].copy()
    b0, a0 = before.copy(), after.copy()
    observe_camera(before, after, cals["S20"])
    assert np.array_equal(before, b0) and np.array_equal(after, a0)


# ---------------------------------------------------------------------------------------------
# Nichts gefunden
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cid", CAMERA_IDS)
def test_unchanged_board_with_noise_finds_nothing(sim, cals, cid):
    assert_not_found(observe(sim, cals, cid), cid)


def test_identical_frames_find_nothing(sim, cals):
    frame = sim.frames(())["S16"]
    assert_not_found(observe_camera(frame, frame.copy(), cals["S16"]), "S16")


def test_stronger_noise_alone_is_not_a_dart(rig, cals):
    sim = Sim(rig, noise_sigma=4.0, seed=5)
    for cid in CAMERA_IDS:
        assert_not_found(observe(sim, cals, cid), cid)


def test_old_dart_in_before_image_is_not_reported(sim, cals):
    old = DARTS["t20"]
    for cid in CAMERA_IDS:
        assert_not_found(observe(sim, cals, cid, (old,), (old,)), cid)


@pytest.mark.parametrize("cid", CAMERA_IDS)
def test_only_the_new_dart_is_reported_when_an_old_one_is_present(sim, rig, cals, cid):
    old = DartSpec(-60.0, 80.0, 20.0, 180.0)
    new = DartSpec(70.0, -80.0, 20.0, 180.0)
    obs = observe(sim, cals, cid, (old,), (old, new))
    assert obs.found, obs.reason
    assert math.dist(obs.tip_px, dart_line_px(rig[cid], new)[0]) <= TIP_PX_TOL
    assert math.dist(obs.tip_px, dart_line_px(rig[cid], old)[0]) > 30.0


# ---------------------------------------------------------------------------------------------
# Hand und Beleuchtung
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cid", CAMERA_IDS)
def test_hand_is_too_large(sim, cals, cid):
    obs = observe(sim, cals, cid, (), (), after_kwargs={"hand": 1.0})
    assert_not_found(obs, cid)
    assert obs.reason == "zu_gross"
    assert obs.area_px > DetectionConfig().max_area_px


def test_hand_over_a_dart_is_never_reported_as_a_hit(sim, cals):
    obs = observe(sim, cals, "S20", (), (DARTS["t20"],), after_kwargs={"hand": 1.0})
    assert_not_found(obs, "S20")
    assert obs.reason == "zu_gross"


@pytest.mark.parametrize("offset", [40.0, -40.0])
def test_strong_lighting_jump_is_too_large(sim, cals, offset):
    for cid in CAMERA_IDS:
        obs = observe(sim, cals, cid, (), (), after_kwargs={"offset": offset})
        assert_not_found(obs, cid)
        assert obs.reason == "zu_gross"


def test_mild_lighting_change_alone_is_no_dart(sim, cals):
    # +10 Helligkeit und 4 % Verstärkung liegen unter der Differenzschwelle von 25
    for cid in CAMERA_IDS:
        assert_not_found(observe(sim, cals, cid, (), (), after_kwargs={"offset": 10.0, "gain": 1.04}), cid)


def test_dart_is_still_found_under_a_mild_lighting_change(sim, rig, cals):
    spec = DARTS["t20"]
    for cid in CAMERA_IDS:
        obs = observe(sim, cals, cid, (), (spec,), after_kwargs={"offset": 10.0, "gain": 1.04})
        assert obs.found, (cid, obs.reason)
        assert math.dist(obs.tip_px, dart_line_px(rig[cid], spec)[0]) <= TIP_PX_TOL


def test_thresholds_come_from_the_config(sim, cals):
    """Eine sehr große min_area_px unterdrückt den Dart; die Schwellen sind also wirklich Konfiguration."""
    before = sim.frames(())["S20"]
    after = sim.frames((DARTS["t20"],))["S20"]
    assert observe_camera(before, after, cals["S20"]).found
    strict = DetectionConfig(min_area_px=10 ** 6, max_area_px=10 ** 7)
    assert not observe_camera(before, after, cals["S20"], strict).found
