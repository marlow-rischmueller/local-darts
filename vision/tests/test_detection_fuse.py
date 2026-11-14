"""PK-05 Teil a: fuse (Beobachtungen mehrerer Kameras -> ein Dart).

Zwei Ebenen:
- Exakte Beobachtungen (`exact_observation`, `line_observation`): Geometrie ohne Bildverarbeitung. Da
  die Eingabe exakt ist, bleibt nur Rechenfehler; die Grenze 0.05 mm ist weit unter jeder
  physikalischen Bedeutung und lässt Rundung/Regularisierung zu.
- Rauschen: Bildfehler sigma 0.5 px an Spitze und Achsenende. Das Orakel (unabhängige Monte-Carlo-Rechnung
  über 400 zufällige Darts mit Mittelung der Spitzen bzw. Kleinste-Quadrate-Schnitt der Achsen) liefert als
  größten Fehler 1.8 mm bzw. 1.1 mm; die Grenze 2.5 mm liegt darüber, aber klar unter agreement_mm = 6.
- Tolerierter Fehler bei Bildern (enge Gruppe): halber Abstand der Darts (6 mm bei 12 mm Abstand), sonst
  ließe sich ein Dart nicht mehr von seinem Nachbarn unterscheiden.
"""
from __future__ import annotations

import itertools
import math

import numpy as np
import pytest

from detect_helpers import (
    CAMERA_IDS,
    DartSpec,
    Sim,
    board_point,
    dart_line_px,
    exact_observation,
    expected_label,
    line_observation,
    make_rig,
    mm_dist,
    not_found,
    oracle_wire_distance,
)
from localdarts_vision.detection import DartQuality, DetectionConfig, FusedDart, fuse, observe_camera

EXACT_TOL_MM = 0.05
NOISE_TOL_MM = 2.5
PIXEL_SIGMA = 0.5
CFG = DetectionConfig()


@pytest.fixture(scope="module")
def rig():
    return make_rig()


MID_FIELD_DARTS = [
    DartSpec(*board_point(20, 130), tilt_deg=20.0, azimuth_deg=180.0),
    DartSpec(*board_point(14, 134), tilt_deg=25.0, azimuth_deg=60.0),
    DartSpec(*board_point(3, 60), tilt_deg=15.0, azimuth_deg=250.0),
    DartSpec(*board_point(6, 135), tilt_deg=30.0, azimuth_deg=20.0),
]


def exact_all(rig, spec, **kw):
    return tuple(exact_observation(cam, spec, **kw) for cam in rig.values())


def assert_position(result: FusedDart, spec: DartSpec, tol: float):
    assert result.x_mm is not None and result.y_mm is not None
    assert mm_dist(result.x_mm, result.y_mm, spec) <= tol, (result.x_mm, result.y_mm, spec.x, spec.y)


# ---------------------------------------------------------------------------------------------
# Linienschnitt / Kameraanzahl
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("spec", MID_FIELD_DARTS)
def test_three_cameras_return_the_true_position(rig, spec):
    result = fuse(exact_all(rig, spec))
    assert isinstance(result, FusedDart)
    assert result.quality is DartQuality.SICHER
    assert_position(result, spec, EXACT_TOL_MM)
    assert result.segment == expected_label(spec.x, spec.y)
    assert set(result.used_cameras) == set(CAMERA_IDS)
    assert result.spread_mm is not None and result.spread_mm <= EXACT_TOL_MM * 2
    assert result.wire_distance_mm == pytest.approx(oracle_wire_distance(spec.x, spec.y), abs=0.1)


@pytest.mark.parametrize("pair", list(itertools.combinations(CAMERA_IDS, 2)))
@pytest.mark.parametrize("spec", MID_FIELD_DARTS[:2])
def test_two_cameras_are_enough_for_a_sure_hit(rig, spec, pair):
    # Review 2 / Manager-Nachtrag: zwei Kameras ergeben höchstens UNSICHER (Position bleibt exakt)
    obs = tuple(exact_observation(rig[cid], spec) for cid in pair)
    result = fuse(obs)
    assert result.quality is DartQuality.UNSICHER
    assert_position(result, spec, EXACT_TOL_MM)
    assert result.segment == expected_label(spec.x, spec.y)
    assert set(result.used_cameras) == set(pair)


@pytest.mark.parametrize("cid", CAMERA_IDS)
def test_one_camera_is_only_uncertain(rig, cid):
    spec = MID_FIELD_DARTS[0]
    others = tuple(not_found(rig[o]) for o in CAMERA_IDS if o != cid)
    result = fuse((exact_observation(rig[cid], spec),) + others)
    assert result.quality is DartQuality.UNSICHER
    assert result.used_cameras == (cid,)
    # Die einzige Messung bleibt als wahrscheinlichster Wert erhalten (nichts erfunden: es ist ihre Spitze)
    assert_position(result, spec, EXACT_TOL_MM)
    assert result.segment == expected_label(spec.x, spec.y)


@pytest.mark.parametrize("n", [0, 1, 3])
def test_no_camera_found_means_no_hit_and_no_segment(rig, n):
    obs = tuple(not_found(cam) for cam in list(rig.values())[:n])
    result = fuse(obs)
    assert result.quality is DartQuality.KEIN_TREFFER
    assert result.segment is None
    assert result.x_mm is None and result.y_mm is None
    assert result.used_cameras == ()


def test_result_keeps_the_observations(rig):
    obs = exact_all(rig, MID_FIELD_DARTS[0])
    assert fuse(obs).observations == obs
    obs0 = tuple(not_found(c) for c in rig.values())
    assert fuse(obs0).observations == obs0


def test_order_of_observations_does_not_matter(rig):
    spec = MID_FIELD_DARTS[1]
    obs = exact_all(rig, spec, sigma_px=PIXEL_SIGMA, seed=4)
    ref = fuse(obs)
    for perm in itertools.permutations(obs):
        r = fuse(perm)
        assert r.quality is ref.quality and r.segment == ref.segment
        assert (r.x_mm, r.y_mm) == pytest.approx((ref.x_mm, ref.y_mm), abs=1e-6)
        assert set(r.used_cameras) == set(ref.used_cameras)


# ---------------------------------------------------------------------------------------------
# Rauschen
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed", range(12))
def test_pixel_noise_keeps_the_position_close(rig, seed):
    rng = np.random.default_rng(seed)
    r, a = rng.uniform(20.0, 150.0), rng.uniform(0.0, 360.0)
    spec = DartSpec(r * math.sin(math.radians(a)), r * math.cos(math.radians(a)),
                    tilt_deg=float(rng.uniform(10, 30)), azimuth_deg=float(rng.uniform(0, 360)))
    result = fuse(exact_all(rig, spec, sigma_px=PIXEL_SIGMA, seed=seed))
    assert result.quality is not DartQuality.KEIN_TREFFER
    assert_position(result, spec, NOISE_TOL_MM)
    if oracle_wire_distance(spec.x, spec.y) > 5.0 and math.hypot(spec.x, spec.y) > 18.0:
        # weit genug vom Draht (Streuung ~1 mm): drei übereinstimmende Kameras müssen SICHER sein
        assert result.quality is DartQuality.SICHER


# ---------------------------------------------------------------------------------------------
# Verdeckte Spitze, Ausreißer
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("hidden", CAMERA_IDS)
def test_tip_hidden_in_one_camera_is_recovered_from_its_axis(rig, hidden):
    """Die verdeckte Kamera sieht die Spitze 40 px zu weit oben am Schaft; ihre Achse stimmt weiter."""
    spec = MID_FIELD_DARTS[0]
    obs = tuple(exact_observation(rig[c], spec, hidden_px=40.0 if c == hidden else 0.0) for c in CAMERA_IDS)
    bad = next(o for o in obs if o.camera_id == hidden)
    assert mm_dist(bad.tip_mm[0], bad.tip_mm[1], spec) > CFG.agreement_mm  # Szenarienprüfung
    result = fuse(obs)
    assert_position(result, spec, EXACT_TOL_MM)
    if mm_dist(bad.tip_mm[0], bad.tip_mm[1], spec) <= CFG.max_tip_gap_mm:
        # Teil c (E-18) überholt die frühere Erwartung UNSICHER: Die Achse enthält den Eintrittspunkt, das Maß ist der
        # Achsen-Restfehler, der Endpunkt nur noch Plausibilität bis max_tip_gap_mm (hier S20: 32,8 mm).
        assert result.quality is DartQuality.SICHER
        assert len(result.used_cameras) == 3
    else:
        # PK-16i-2: die geometrisch richtige dritte Achse trägt zur unsicheren
        # Messung bei; ihre kurze Spitze erhält kein Gewicht. Kein neues SICHER.
        assert result.quality is DartQuality.UNSICHER
        assert set(result.used_cameras) == set(CAMERA_IDS)


@pytest.mark.parametrize("outlier", CAMERA_IDS)
def test_outlier_camera_is_ignored(rig, outlier):
    spec = MID_FIELD_DARTS[1]
    other = DartSpec(*board_point(9, 120), tilt_deg=20.0, azimuth_deg=100.0)  # eine ganz andere Position
    obs = tuple(exact_observation(rig[c], other if c == outlier else spec) for c in CAMERA_IDS)
    result = fuse(obs)
    assert result.quality is DartQuality.UNSICHER  # nur zwei Kameras stimmen überein (Nachtrag Review 2)
    assert_position(result, spec, EXACT_TOL_MM)
    assert outlier not in result.used_cameras


def test_two_cameras_that_disagree_are_never_sure(rig):
    a = exact_observation(rig["S16"], MID_FIELD_DARTS[0])
    b = exact_observation(rig["S15"], DartSpec(*board_point(9, 120), tilt_deg=20.0, azimuth_deg=100.0))
    result = fuse((a, b))
    assert result.quality is not DartQuality.SICHER
    assert result.quality is not DartQuality.KEIN_TREFFER  # es gibt Messungen; nur eben keine Einigung


# ---------------------------------------------------------------------------------------------
# Fast parallele Achsen
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("delta_deg", [0.0, 0.2])
def test_nearly_parallel_axes_fall_back_to_the_middle_of_the_tips(rig, delta_deg):
    """Zwei Achsen, 0 bzw. 0.2 Grad verschieden und 1 mm versetzt: ihr Schnittpunkt läge 286 mm entfernt (oder gar
    nicht). Erwartet wird die Mitte der beiden Spitzen, hier exakt der Punkt P."""
    p = np.array([-20.0, 100.0])
    direction = 40.0
    perp = np.array([math.cos(math.radians(direction)), -math.sin(math.radians(direction))])
    a = line_observation(rig["S16"], p + 0.5 * perp, direction)
    b = line_observation(rig["S20"], p - 0.5 * perp, direction + delta_deg)
    result = fuse((a, b))
    assert result.quality is DartQuality.UNSICHER  # zwei Kameras: höchstens UNSICHER (Nachtrag Review 2)
    assert math.hypot(result.x_mm - p[0], result.y_mm - p[1]) <= EXACT_TOL_MM
    assert set(result.used_cameras) == {"S16", "S20"}


def test_nearly_parallel_pair_does_not_spoil_a_third_good_camera(rig):
    spec = MID_FIELD_DARTS[2]
    p = np.array([spec.x, spec.y])
    good = exact_observation(rig["S15"], spec)
    direction = 110.0  # 61 Grad zur Achse der dritten Kamera: 0.5 mm Versatz verschieben deren Schnitt um < 1 mm
    perp = np.array([math.cos(math.radians(direction)), -math.sin(math.radians(direction))])
    a = line_observation(rig["S16"], p + 0.5 * perp, direction)
    b = line_observation(rig["S20"], p - 0.5 * perp, direction + 0.2)
    result = fuse((a, b, good))
    # Verschärft (Teil c, E-10): Bei einem fast parallelen Paar bestimmt nur eine Kamera die Lage entlang dieser Linie.
    assert result.quality is DartQuality.UNSICHER
    assert math.hypot(result.x_mm - p[0], result.y_mm - p[1]) <= 1.0


# ---------------------------------------------------------------------------------------------
# Draht
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("radius,offset_deg", [(130.0, 9.0), (130.0, -9.0), (130.0, 27.0)])
def test_position_on_a_wire_is_uncertain_but_keeps_a_segment(rig, radius, offset_deg):
    x, y = board_point(20, radius, offset_deg)
    spec = DartSpec(x, y, tilt_deg=20.0, azimuth_deg=180.0)
    assert oracle_wire_distance(x, y) < 0.01  # Szenarienprüfung: wirklich auf dem Draht
    result = fuse(exact_all(rig, spec))
    assert result.quality is DartQuality.UNSICHER
    assert_position(result, spec, EXACT_TOL_MM)
    assert result.segment is not None and result.segment != "MISS"
    assert result.wire_distance_mm is not None and result.wire_distance_mm <= 0.1


@pytest.mark.parametrize("radius", [107.4, 162.0])  # Radien aus BoardGeometry (PK-04)
def test_position_on_a_ring_wire_is_uncertain(rig, radius):
    x, y = board_point(11, radius)
    result = fuse(exact_all(rig, DartSpec(x, y, tilt_deg=20.0, azimuth_deg=180.0)))
    assert result.quality is DartQuality.UNSICHER
    assert result.wire_distance_mm <= 0.1


def test_position_clearly_inside_a_field_is_sure(rig):
    x, y = board_point(20, 130.0)  # Mitte des Einzelfeldes, >= 20 mm von jedem Draht
    result = fuse(exact_all(rig, DartSpec(x, y, tilt_deg=20.0, azimuth_deg=180.0)))
    assert oracle_wire_distance(x, y) > 15.0
    assert result.quality is DartQuality.SICHER
    assert result.segment == "S20"


# ---------------------------------------------------------------------------------------------
# Zusicherungen über zufällige Szenarien (Strukturgarantien, nie ein erfundener Treffer)
# ---------------------------------------------------------------------------------------------
def _random_scenario(rig, seed):
    rng = np.random.default_rng(1000 + seed)
    r, a = rng.uniform(5.0, 165.0), rng.uniform(0.0, 360.0)
    spec = DartSpec(r * math.sin(math.radians(a)), r * math.cos(math.radians(a)),
                    tilt_deg=float(rng.uniform(10, 30)), azimuth_deg=float(rng.uniform(0, 360)))
    obs = []
    for i, cam in enumerate(rig.values()):
        kind = rng.choice(["ok", "ok", "hidden", "missing", "outlier"])
        if kind == "missing":
            obs.append(not_found(cam))
        elif kind == "outlier":
            ro, ao = rng.uniform(5.0, 165.0), rng.uniform(0.0, 360.0)
            obs.append(exact_observation(cam, DartSpec(ro * math.sin(math.radians(ao)), ro * math.cos(math.radians(ao)),
                                                       20.0, 180.0), sigma_px=0.5, seed=seed * 7 + i))
        else:
            obs.append(exact_observation(cam, spec, sigma_px=0.5, seed=seed * 7 + i,
                                         hidden_px=30.0 if kind == "hidden" else 0.0))
    return spec, tuple(obs)


@pytest.mark.parametrize("seed", range(40))
def test_invariants_over_random_scenarios(rig, seed):
    spec, obs = _random_scenario(rig, seed)
    found = {o.camera_id for o in obs if o.found}
    result = fuse(obs)
    assert isinstance(result.quality, DartQuality)
    assert set(result.used_cameras) <= found
    if result.quality is DartQuality.KEIN_TREFFER:
        assert not found
        assert result.segment is None and result.x_mm is None and result.y_mm is None
        return
    assert found, "ohne gefundene Kamera darf nie ein Treffer entstehen"
    assert result.x_mm is not None and result.y_mm is not None and result.segment is not None
    assert math.isfinite(result.x_mm) and math.isfinite(result.y_mm)
    if result.quality is DartQuality.SICHER:
        assert len(result.used_cameras) >= 2
        assert result.spread_mm is not None and result.spread_mm <= CFG.agreement_mm
        assert result.wire_distance_mm is not None and result.wire_distance_mm >= result.spread_mm
    # Wurden alle gefundenen Kameras richtig beobachtet (kein Ausreißer, nicht verdeckt), muss das Ergebnis stimmen
    clean = all(
        (not o.found) or math.dist(o.tip_mm, (spec.x, spec.y)) <= 3.0 for o in obs
    )
    if clean and len(found) == 2 and oracle_wire_distance(spec.x, spec.y) > 8.0 and math.hypot(spec.x, spec.y) > 18.0:
        assert result.quality is DartQuality.UNSICHER  # zwei Kameras: höchstens UNSICHER (Nachtrag Review 2)
        assert result.segment == expected_label(spec.x, spec.y)
        assert mm_dist(result.x_mm, result.y_mm, spec) <= NOISE_TOL_MM
    if clean and len(found) >= 3 and oracle_wire_distance(spec.x, spec.y) > 8.0 and math.hypot(spec.x, spec.y) > 18.0:
        assert result.quality is DartQuality.SICHER
        assert result.segment == expected_label(spec.x, spec.y)
        assert mm_dist(result.x_mm, result.y_mm, spec) <= NOISE_TOL_MM


# ---------------------------------------------------------------------------------------------
# Bildpipeline: observe_camera + fuse, enge Gruppe und verdeckte Spitze
# ---------------------------------------------------------------------------------------------
GROUP = [
    DartSpec(-6.0, 126.0, tilt_deg=20.0, azimuth_deg=180.0),
    DartSpec(6.0, 126.0, tilt_deg=25.0, azimuth_deg=90.0),
    DartSpec(0.0, 116.0, tilt_deg=15.0, azimuth_deg=270.0),
]


def _pipeline(sim: Sim, cals, before, after):
    fb, fa = sim.frames(before), sim.frames(after)
    return fuse(tuple(observe_camera(fb[c], fa[c], cals[c]) for c in cals))


def test_three_tightly_grouped_darts_are_found_one_after_another(rig):
    """Spitzen 10.8 .. 12 mm auseinander. Jeder neue Dart ist im Nachher-Bild neu, die alten stehen im Vorher-Bild.

    Der erste Dart steht frei und muss SICHER und genau sein. Bei den folgenden verdecken sich Darts im Bild
    teilweise; dort ist ehrliche Unsicherheit erlaubt, aber nie eine SICHERE falsche Aussage:
    SICHER heißt innerhalb 6 mm (halbe Gruppenweite), im richtigen Feld und dem eigenen Dart näher als jedem Nachbarn.
    Ein Treffer (nicht KEIN_TREFFER) muss in jedem Fall gemeldet werden."""
    sim = Sim(rig)
    cals = {cid: cam.calibration() for cid, cam in rig.items()}
    for i, spec in enumerate(GROUP):
        result = _pipeline(sim, cals, GROUP[:i], GROUP[: i + 1])
        assert result.quality is not DartQuality.KEIN_TREFFER, f"Dart {i} nicht gefunden"
        if i == 0:
            assert result.quality is DartQuality.SICHER
        if i == 0 or result.quality is DartQuality.SICHER:
            assert_position(result, spec, 6.0)
            assert result.segment == expected_label(spec.x, spec.y)
            others = [g for g in GROUP if g is not spec]
            assert all(mm_dist(result.x_mm, result.y_mm, o) > mm_dist(result.x_mm, result.y_mm, spec) for o in others),                 "Dart wurde mit einem Nachbarn verwechselt"


def test_single_dart_through_the_whole_pipeline(rig):
    sim = Sim(rig)
    cals = {cid: cam.calibration() for cid, cam in rig.items()}
    spec = MID_FIELD_DARTS[0]
    result = _pipeline(sim, cals, (), (spec,))
    assert result.quality is DartQuality.SICHER
    assert result.segment == expected_label(spec.x, spec.y)
    assert_position(result, spec, NOISE_TOL_MM + 1.5)  # Bildverarbeitung statt exakter Eingabe: bis ~3 px mehr
    assert len(result.used_cameras) >= 2


def test_empty_board_through_the_whole_pipeline_is_no_hit(rig):
    sim = Sim(rig)
    cals = {cid: cam.calibration() for cid, cam in rig.items()}
    result = _pipeline(sim, cals, (), ())
    assert result.quality is DartQuality.KEIN_TREFFER
    assert result.segment is None


@pytest.mark.parametrize("hidden", CAMERA_IDS)
def test_dart_with_a_foreign_object_over_its_tip_in_one_camera(rig, hidden):
    """Ein undurchsichtiges Rechteck liegt über der Spitze einer Kamera. Eine sichere Aussage darf nie falsch sein."""
    from detect_helpers import tip_occluder

    sim = Sim(rig)
    cals = {cid: cam.calibration() for cid, cam in rig.items()}
    spec = MID_FIELD_DARTS[0]
    occ = (tip_occluder(rig[hidden], spec),)
    fb = sim.frames(())
    fa = sim.frames((spec,), occluders=occ)
    result = fuse(tuple(observe_camera(fb[c], fa[c], cals[c]) for c in cals))
    assert result.quality is not DartQuality.KEIN_TREFFER
    if result.quality is DartQuality.SICHER:
        assert_position(result, spec, CFG.agreement_mm)
        assert result.segment == expected_label(spec.x, spec.y)
