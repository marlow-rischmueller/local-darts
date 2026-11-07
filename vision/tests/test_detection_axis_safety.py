"""PK-05c Review 1: falsche Freigaben und texturerhaltende Zusatzstücke.

Reproduktionen verwenden feste Rauschslots; keine Datensatz-/Holdout-Abhängigkeit.
"""
import math
from dataclasses import replace
import itertools

import numpy as np
import pytest

from detect_helpers import DartSpec, Sim, make_rig, expected_label, dart_line_px
from localdarts_vision.detection import (
    DartDetected, DartQuality, DetectionConfig, DetectionMachine, MachineConfig, fuse, observe_camera,
)
from test_detection_axis import GAP_DART, cut_gap


@pytest.fixture(scope="module")
def scene():
    rig = make_rig()
    return rig, {c: cam.calibration() for c, cam in rig.items()}


@pytest.fixture(params=list(itertools.product(("pca", "hough"), (False, True))))
def config(request):
    method, enhanced = request.param
    return DetectionConfig(axis_method=method, axis_close=enhanced,
                           position_method="supported_pair" if enhanced else "end_supported")


def frames(sim, darts, slot=0):
    sim._counter = slot
    return sim.frames(darts)


def observations(cals, before, after, config=DetectionConfig()):
    return tuple(observe_camera(before[c], after[c], cals[c], config) for c in cals)


def test_review_d17_must_not_be_safe_s17(scene, config):
    rig, cals = scene
    spec = DartSpec(66.693836529, -147.853887906, 61.429134949,
                    51.653264006, roll_deg=17.969377183)
    sim = Sim(rig)
    before, after = frames(sim, ()), frames(sim, (spec,))
    assert expected_label(spec.x, spec.y) == "D17"
    result = fuse(observations(cals, before, after, config), config)
    assert result.quality is not DartQuality.SICHER or result.segment == "D17"
    machine = DetectionMachine(cals, MachineConfig(detection=config))
    machine.set_empty_reference(before)
    events = machine.feed(after, 0.1) + machine.feed(after, 0.6)
    detected = [e.dart for e in events if isinstance(e, DartDetected)]
    assert detected
    assert all(d.quality is not DartQuality.SICHER or d.segment == "D17" for d in detected)


PAIR_CASES = [
    (DartSpec(-25.045, -18.891, 25.538, 128.663),
     DartSpec(-33.817, -23.631, 25.538, 128.663)),
    (DartSpec(48.06, 67.28, 8.72, 246.34, roll_deg=87.14),
     DartSpec(55.13, 69.66, 23.28, 180.98, roll_deg=81.37)),
]

# Rekonstruiert aus .local/pk05c/sweep_synth.py (seed 77, N=150,
# erst 150 Einzeldarts) und sweep_pairs.py (seed 78, N=500).
# Fünf SICHER im unveränderten Ausgangsstand, Indizes nullbasiert.
SWEEP_CASES = [
    ("77-128", 4, (
        DartSpec(88.51514555801067, 4.05030154853015, 33.990723445795, 282.4999632909566, roll_deg=102.17797143392293),
        DartSpec(65.92513914084037, 13.215452846149942, 18.351279491817156, 247.20207194696565, roll_deg=40.09780934887382))),
    ("77-147", 0, (
        DartSpec(-85.96331122115652, -119.35176327172185, 19.810411211305926, 182.299578882559, roll_deg=24.069260615045852),
        DartSpec(-90.67451843690715, -151.71772026229084, 8.491156179288406, 42.108238564996796, roll_deg=110.39769846489462))),
    ("78-216", 0, (
        DartSpec(-53.16566911417086, -155.62590126848954, 23.924304749381783, 183.3853928421654, roll_deg=84.81829102222298),
        DartSpec(-64.18168149224188, -201.17458484055163, 13.644223953346991, 25.44562842750858, roll_deg=72.08595210681463))),
    ("78-462", 0, (
        DartSpec(87.39355324122951, -126.87894652086173, 16.242107874067298, 269.00635128768556, roll_deg=74.67793227188758),
        DartSpec(78.99325757053046, -134.95212401674885, 10.78352884089428, 337.71366566850975, roll_deg=40.728420900350244))),
    ("78-487", 2, (
        DartSpec(-61.02898164062944, 74.10892504558825, 25.371642480776455, 8.409251570116592, roll_deg=145.70688819715235),
        DartSpec(-52.397759079932555, 73.54679532096965, 23.542690602718, 322.38646121910966, roll_deg=42.281746919097166))),
]


@pytest.mark.parametrize("name,slot,darts", SWEEP_CASES, ids=[c[0] for c in SWEEP_CASES])
def test_historical_sweep_pairs_never_safe(scene, config, name, slot, darts):
    rig, cals = scene
    sim = Sim(rig)
    result = fuse(observations(cals, frames(sim, (), slot), frames(sim, darts, slot + 1), config), config)
    assert result.quality is not DartQuality.SICHER, name


@pytest.mark.parametrize("darts", PAIR_CASES, ids=["review_c", "review_a"])
def test_review_pairs_never_safe(scene, config, darts):
    rig, cals = scene
    sim = Sim(rig)
    result = fuse(observations(cals, frames(sim, ()), frames(sim, darts), config), config)
    assert result.quality is not DartQuality.SICHER


@pytest.mark.parametrize("darts", PAIR_CASES, ids=["review_c", "review_a"])
def test_two_arrivals_in_one_settle_window_never_safe(scene, config, darts):
    rig, cals = scene
    sim = Sim(rig)
    machine = DetectionMachine(cals, MachineConfig(detection=config))
    machine.set_empty_reference(frames(sim, ()))
    events = machine.feed(frames(sim, (darts[0],)), 0.1)
    both = frames(sim, darts)
    events += machine.feed(both, 0.2)
    events += machine.feed(both, 0.6)
    detected = [e.dart for e in events if isinstance(e, DartDetected)]
    assert detected, "Mehrere Darts brauchen eine Rückfrage, kein stilles Verschlucken"
    assert all(d.quality is not DartQuality.SICHER for d in detected)


@pytest.mark.parametrize("cid", ["S15", "S16", "S20"])
def test_textured_shadow_cannot_extend_a_hidden_tip(scene, config, cid):
    rig, cals = scene
    sim = Sim(rig)
    before, after = frames(sim, ())[cid], frames(sim, (GAP_DART,))[cid]
    hidden = cut_gap(before, after, rig[cid], GAP_DART, -5, 30)
    clean = observe_camera(before, hidden, cals[cid], config)
    assert clean.found
    tip, far = np.asarray(clean.axis_px)
    outward = (tip - far) / np.linalg.norm(tip - far)
    dirty = hidden.copy()
    x, y = np.round(tip + 25 * outward).astype(int)
    sl = (slice(y - 2, y + 3), slice(x - 2, x + 3))
    # Eigene Textur mit sicher ungesättigtem -70-Offset, nur im 5x5-Stück.
    pattern = (110 + np.indices((5, 5)).sum(axis=0) * 15).astype(np.uint8)
    before = before.copy()
    before[sl] = pattern[..., None]
    hidden[sl] = before[sl]
    dirty[sl] = before[sl] - 70
    clean = observe_camera(before, hidden, cals[cid], config)
    result = observe_camera(before, dirty, cals[cid], config)
    assert result.found
    assert math.dist(clean.tip_px, result.tip_px) <= 1.0


def test_uncertain_detached_piece_propagates_unknown_texture(scene):
    rig, cals = scene
    sim = Sim(rig)
    before, after = frames(sim, (), 2)["S20"], frames(sim, (GAP_DART,), 3)["S20"]
    cut = cut_gap(before, after, rig["S20"], GAP_DART, 12, 22)
    result = observe_camera(before, cut, cals["S20"])
    assert result.found and result.texture_unknown
    assert math.dist(result.tip_px, dart_line_px(rig["S20"], GAP_DART)[0]) <= 5


@pytest.mark.parametrize("dirs", [(0., 60., 120.), (0., 12., 24.)])
def test_uncertainty_covers_bounded_line_errors(scene, dirs):
    from test_detection_axis import three
    rig, _ = scene
    q = np.array([0., 130.])
    exact = three(rig, q, dirs=dirs)
    measured = [replace(o, axis_endpoint_error_mm=(1., 1.)) for o in exact]
    result = fuse(measured)
    for offsets in itertools.product((-1., 1.), repeat=3):
        shifted = three(rig, q, dirs=dirs, laterals=offsets)
        moved = fuse(shifted)
        assert math.dist((moved.x_mm, moved.y_mm), q) <= result.position_uncertainty_mm + 1e-9
    if dirs[1] == 12:
        well_conditioned = [replace(o, axis_endpoint_error_mm=(1., 1.))
                            for o in three(rig, q, dirs=(0., 60., 120.))]
        assert result.position_uncertainty_mm > fuse(well_conditioned).position_uncertainty_mm


def test_wire_check_uses_uncertainty_even_with_zero_residual(scene):
    from test_detection_axis import three, at_wire_distance
    rig, _ = scene
    obs = [replace(o, axis_endpoint_error_mm=(4., 4.))
           for o in three(rig, at_wire_distance(4.5), dirs=(0., 60., 120.))]
    result = fuse(obs)
    assert result.axis_residual_mm < 1e-9
    assert result.position_uncertainty_mm > result.wire_distance_mm
    assert result.quality is DartQuality.UNSICHER and result.reason == "drahtnah"


def test_locator_registry_selects_real_axis_alternatives():
    from localdarts_vision.evaluation.locator import REGISTRY
    for name, method in [("pk05c", "pca"), ("pk05c_hough", "hough")]:
        locator = REGISTRY[name]()
        assert locator.name == name and locator.config.axis_method == method


@pytest.mark.parametrize("gaps", [(60., 70., 80.), (90., 100., 110.)])
def test_axis_proposal_recovers_position_without_endpoint_support(scene, gaps):
    from test_detection_axis import three
    rig, _ = scene
    q = np.array([0., 130.])
    obs = three(rig, q, gaps=gaps, dirs=(0., 60., 120.))
    config = DetectionConfig(position_method="supported_pair")
    result = fuse(obs, config)
    assert (result.x_mm, result.y_mm) == pytest.approx(q, abs=1e-8)
    assert result.quality is DartQuality.UNSICHER


def test_axis_proposal_uses_third_line_and_is_order_independent(scene):
    from test_detection_axis import three
    rig, _ = scene
    obs = three(rig, np.array([0., 130.]), gaps=(80.,) * 3,
                dirs=(0., 30., 110.), laterals=(0., 0., 8.))
    # Unabhängiges Orakel: Schnittpunkte, Abstand zur jeweils dritten Geraden.
    candidates = []
    for i, j in itertools.combinations(range(3), 2):
        normals, rhs = [], []
        for o in (obs[i], obs[j]):
            a, b = np.asarray(o.axis_mm)
            d = (b - a) / np.linalg.norm(b - a)
            normal = np.array([-d[1], d[0]])
            normals.append(normal)
            rhs.append(normal @ a)
        x = np.linalg.solve(normals, rhs)
        a, b = np.asarray(obs[3 - i - j].axis_mm)
        d = (b - a) / np.linalg.norm(b - a)
        error = abs(np.array([-d[1], d[0]]) @ (x - a))
        candidates.append((error, x))
    expected = min(candidates, key=lambda c: c[0])[1]
    for perm in itertools.permutations(obs):
        result = fuse(perm, DetectionConfig(position_method="supported_pair"))
        assert (result.x_mm, result.y_mm) == pytest.approx(expected, abs=1e-8)
        assert result.quality is DartQuality.UNSICHER


def test_axis_proposal_preserves_safe_solution_exactly(scene):
    from test_detection_axis import three
    rig, _ = scene
    obs = three(rig, np.array([0., 130.]), laterals=(0., 0., 1.))
    original = fuse(obs)
    assert original.quality is DartQuality.SICHER
    assert fuse(obs, DetectionConfig(position_method="supported_pair")) == original


def test_evaluation_rejects_foreign_locator_in_machine(tmp_path, monkeypatch):
    """Festlegung 4 hebt die Sperre für die eigenen Profile auf; der Automat läuft mit deren Konfiguration.
    Ein Verfahren ohne DetectionMachine bleibt ausgeschlossen."""
    from localdarts_vision.evaluation import locator
    from localdarts_vision.evaluation.runner import Options, EvaluationAbort, run
    monkeypatch.setitem(locator.REGISTRY, "fremd", object)
    with pytest.raises(EvaluationAbort, match="Modus einzeln"):
        run(Options([tmp_path / 'dataset'], tmp_path, tmp_path / 'out', locator="fremd", modus='automat'))
