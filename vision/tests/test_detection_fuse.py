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
import cv2
import dataclasses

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


# ==== aus test_detection_review1.py (Review 1, PK-05 Teil a) ====================
# PK-05 Teil a: Regressionstests zum Codex-Review 1 (Gegenfälle aus dem Review).

def _pipeline_r1(rig, before, after, modify=None):
    sim = Sim(rig)
    fb, fa = sim.frames(before), sim.frames(after)
    obs = []
    for cid, cam in rig.items():
        img = fa[cid]
        if modify is not None:
            img = modify(cam, img.copy())
        obs.append(observe_camera(fb[cid], img, cam.calibration()))
    return tuple(obs), fuse(obs)


# 1. Direkter Spitzenabstand -------------------------------------------------------------------
@pytest.mark.parametrize("gap", [8.0, 10.0, 12.0])
def test_parallel_axes_with_tips_further_apart_than_agreement_are_never_sure(rig, gap):
    p = np.array([0.0, 130.0])
    a = line_observation(rig["S16"], p + [0.0, gap / 2], 180.0)
    b = line_observation(rig["S20"], p - [0.0, gap / 2], 180.0)
    result = fuse((a, b))
    assert result.quality is DartQuality.UNSICHER


def test_tips_just_inside_agreement_are_still_sure(rig):
    cfg = DetectionConfig()
    p = np.array([0.0, 130.0])

    def through_p(cam, direction, shift):  # Achse geht durch P, die Spitze liegt `shift` mm daneben auf der Achse
        d = np.array([math.sin(math.radians(direction)), math.cos(math.radians(direction))])
        return line_observation(cam, p + shift * d, direction)

    a, b, c = through_p(rig["S16"], 40.0, -2.5), through_p(rig["S20"], 120.0, 2.5), through_p(rig["S15"], 300.0, 1.0)
    assert math.dist(a.tip_mm, b.tip_mm) < cfg.agreement_mm
    assert fuse((a, b)).quality is DartQuality.UNSICHER  # zwei Kameras: nie SICHER
    # Verschärft (Teil c, E-10): Achsen 120 und 300 Grad sind parallel; alle drei Paare müssen 8 Grad auseinanderliegen.
    assert fuse((a, b, c)).quality is DartQuality.UNSICHER


# 2. Planare Lichtänderung ---------------------------------------------------------------------
LIGHT_POLY = np.array([(0, 130), (-2, 120), (-4, 80), (4, 80), (2, 120)], float)


def _light(factor=None, add=None):
    def modify(cam, img):
        pts = np.round(cam.project(np.column_stack([LIGHT_POLY, np.zeros(len(LIGHT_POLY))]))).astype(np.int32)
        m = np.zeros(img.shape[:2], np.uint8)
        cv2.fillPoly(m, [pts], 1)
        sel = m.astype(bool)
        f = img.astype(np.float32)
        if factor is not None:
            f[sel] *= factor
        if add is not None:
            f[sel] += add
        return np.clip(f, 0, 255).astype(np.uint8)
    return modify


@pytest.mark.parametrize("name,mod", [("aufhellen", _light(add=90.0)), ("abdunkeln", _light(factor=0.3)),
                                      ("schatten", _light(factor=0.55)), ("reflexion", _light(add=140.0))])
def test_planar_lighting_change_is_never_a_sure_hit(rig, name, mod):
    obs, result = _pipeline_r1(rig, (), (), mod)
    assert result.quality is not DartQuality.SICHER, (name, result)


def test_planar_pattern_in_three_cameras_is_capped_uncertain(rig):
    obs = tuple(line_observation(cam, (0.0, 100.0), 180.0 + 0.5 * i) for i, cam in enumerate(rig.values()))
    result = fuse(obs)
    assert result.quality is DartQuality.UNSICHER and result.reason == "planar"


# 3. Zwei überlagerte neue Darts ---------------------------------------------------------------
def test_two_overlapping_new_darts_are_never_a_wrong_sure_hit(rig):
    d1 = DartSpec(13.56, -76.39, 21.32, 265.97, roll_deg=129.42)
    d2 = DartSpec(-6.25, -39.30, 10.54, 282.82, roll_deg=160.72)
    obs, result = _pipeline_r1(rig, (), (d1, d2))
    if result.quality is DartQuality.SICHER:
        assert min(mm_dist(result.x_mm, result.y_mm, d) for d in (d1, d2)) <= 6.0
        assert result.segment in (expected_label(d1.x, d1.y), expected_label(d2.x, d2.y))
    assert result.quality is DartQuality.UNSICHER


def test_ambiguous_observation_caps_quality(rig):
    spec = DartSpec(*board_point(20, 130), 20.0, 180.0)
    obs = [exact_observation(cam, spec) for cam in rig.values()]
    assert fuse(obs).quality is DartQuality.SICHER
    obs[0] = dataclasses.replace(obs[0], ambiguous=True)
    assert fuse(obs).quality is DartQuality.UNSICHER


# 4. Spitzenende -------------------------------------------------------------------------------
@pytest.mark.parametrize("roll", [0.0, 40.0, 77.0, 120.0, 160.0])
def test_rotated_flight_never_gives_a_confident_wrong_tip(rig, roll):
    spec = DartSpec(-97.0, 21.0, 11.0, 173.0, roll_deg=roll)
    obs, result = _pipeline_r1(rig, (), (spec,))
    for o in obs:
        if o.found and not o.tip_ambiguous:
            true_tip, _ = dart_line_px(rig[o.camera_id], spec)
            assert math.dist(o.tip_px, true_tip) <= 8.0, (o.camera_id, roll)
            assert math.hypot(*o.tip_mm) < 260.0
    if result.quality is DartQuality.SICHER:
        assert mm_dist(result.x_mm, result.y_mm, spec) <= 6.0


def test_ambiguous_tip_end_is_resolved_by_the_other_cameras(rig):
    spec = DartSpec(*board_point(20, 130), 20.0, 180.0)
    obs = [exact_observation(cam, spec) for cam in rig.values()]
    wrong = dataclasses.replace(obs[0], tip_mm=(0.0, -101.0), tip_ambiguous=True)  # falsches Ende, aber markiert
    result = fuse([wrong] + obs[1:])
    assert result.quality is DartQuality.SICHER
    assert mm_dist(result.x_mm, result.y_mm, spec) <= 0.1
    assert result.segment == expected_label(spec.x, spec.y)


def test_only_ambiguous_tips_are_never_sure(rig):
    spec = DartSpec(*board_point(20, 130), 20.0, 180.0)
    obs = [dataclasses.replace(exact_observation(cam, spec), tip_ambiguous=True) for cam in rig.values()]
    assert fuse(obs).quality is DartQuality.UNSICHER


# 5. Eindeutige Kamera-IDs ---------------------------------------------------------------------
def test_duplicate_camera_ids_are_rejected(rig):
    o = exact_observation(rig["S16"], DartSpec(*board_point(20, 130), 20.0, 180.0))
    with pytest.raises(ValueError):
        fuse([o, o])


# ---------------------------------------------------------------------------------------------
# Review 2
# ---------------------------------------------------------------------------------------------
def _poly_mod(poly, mode):
    def modify(cam, img):
        pts = np.round(cam.project(np.column_stack([poly, np.zeros(len(poly))]))).astype(np.int32)
        m = np.zeros(img.shape[:2], np.uint8)
        cv2.fillPoly(m, [pts], 1)
        sel = m.astype(bool)
        if mode == "weiss":
            img[sel] = 255
        elif mode == "schwarz":
            img[sel] = 0
        else:
            img[sel] = np.clip(img[sel].astype(np.int16) + mode, 0, 255).astype(np.uint8)
        return img
    return modify


SHORT_POLYS = [LIGHT_POLY, np.array([(0, 130), (-2, 120), (-3, 100), (3, 100), (2, 120)], float),
               np.array([(0, 128), (-2, 118), (-4, 90), (4, 90), (2, 118)], float)]


@pytest.mark.parametrize("poly", range(len(SHORT_POLYS)))
@pytest.mark.parametrize("mode", [200, 255, "weiss", "schwarz", -255])
def test_saturated_lighting_change_is_never_a_sure_hit(rig, poly, mode):
    obs, result = _pipeline_r1(rig, (), (), _poly_mod(SHORT_POLYS[poly], mode))
    assert result.quality is not DartQuality.SICHER, (poly, mode, result.reason)
    for o in obs:
        if o.found:
            assert o.texture_unknown, (poly, mode, o.camera_id)


def test_two_cameras_never_give_a_sure_hit_even_with_exact_data(rig):
    spec = DartSpec(*board_point(20, 130), 20.0, 180.0)
    for pair in (("S16", "S20"), ("S20", "S15"), ("S16", "S15")):
        result = fuse(tuple(exact_observation(rig[c], spec) for c in pair))
        assert result.quality is DartQuality.UNSICHER and result.reason == "zu_wenig_kameras"


def test_texture_unknown_prevents_sure(rig):
    spec = DartSpec(*board_point(20, 130), 20.0, 180.0)
    obs = [exact_observation(cam, spec) for cam in rig.values()]
    obs[1] = dataclasses.replace(obs[1], texture_unknown=True)
    assert fuse(obs).quality is DartQuality.UNSICHER


def test_three_cameras_with_too_large_spread_are_not_sure(rig):
    cfg = DetectionConfig()
    spec = DartSpec(*board_point(20, 130), 20.0, 180.0)
    obs = [exact_observation(rig["S16"], spec), exact_observation(rig["S20"], spec),
           exact_observation(rig["S15"], spec, hidden_px=0.0)]
    # S15: Spitze 4.5 mm daneben (innerhalb agreement 6, über sicher_spread 3), Achse bleibt
    shifted = dataclasses.replace(obs[2], tip_mm=(obs[2].tip_mm[0] + 4.5, obs[2].tip_mm[1]))
    result = fuse([obs[0], obs[1], shifted])
    assert 3.0 < 4.5 and cfg.sicher_spread_mm == 3.0
    assert result.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("dx,dy", [(0.0, 0.0), (-1.0, 0.0), (0.0, -1.0), (1.0, 1.0), (-1.0, 1.0)])
def test_two_darts_are_never_merged_into_a_sure_hit_between_them(rig, dx, dy):
    d1 = DartSpec(49.06 + dx, 67.28 + dy, 2.49, 223.45, roll_deg=36.15)
    d2 = DartSpec(63.51 + dx, 72.14 + dy, 25.56, 209.25, roll_deg=105.18)
    obs, result = _pipeline_r1(rig, (), (d1, d2))
    if result.quality is DartQuality.SICHER:
        assert min(mm_dist(result.x_mm, result.y_mm, d) for d in (d1, d2)) <= 3.0
    assert result.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("roll", [0.0, 30.0, 60.0, 94.0, 130.0, 170.0])
@pytest.mark.parametrize("tilt,azi", [(34.0, 62.0), (30.0, 100.0), (25.0, 20.0)])
def test_rotated_flight_does_not_move_the_fused_position(rig, roll, tilt, azi):
    spec = DartSpec(94.0, 87.0, tilt, azi, roll_deg=roll)
    obs, result = _pipeline_r1(rig, (), (spec,))
    for o in obs:
        if o.found:
            true_tip, _ = dart_line_px(rig[o.camera_id], spec)
            ends = [np.array(e) for e in (o.end_a_mm, o.end_b_mm)]
            assert min(np.linalg.norm(e - [spec.x, spec.y]) for e in ends) <= 8.0, (o.camera_id, roll)
    assert result.quality is not DartQuality.KEIN_TREFFER
    assert mm_dist(result.x_mm, result.y_mm, spec) <= 6.0, (roll, result.reason)


@pytest.mark.replay
@pytest.mark.xfail(strict=True, reason="E-33: bekanntes Qualitätsdefizit, 20 von 130 Sichten mehrdeutig (Grenze 10 %). "
                   "Ursache überwiegend Gabel-/Rest-/Zweitflächenregeln bei Schatten und Überlagerung, nicht die "
                   "10-mm-Breite (docs/m3/PK-16e-mehrdeutige-sichten.md). Grenze und Regeln unverändert; "
                   "strict meldet jede Verbesserung.")
def test_real_single_throws_are_not_flagged_wholesale_as_ambiguous():
    """Review 2, Befund 4: Auf den echten Aufnahmen (je Einzelwurf ein neuer Dart) darf die Mehrdeutigkeit nicht pauschal greifen."""
    import os
    from pathlib import Path

    from test_detection_replay import RELATIVE, _load, _recording_dirs

    value = os.environ.get("LOCALDARTS_TEST_DATA")
    if not value:
        pytest.skip("LOCALDARTS_TEST_DATA nicht gesetzt")
    root = Path(value) / RELATIVE
    if not root.is_dir():
        pytest.skip(f"Aufnahmeverzeichnis fehlt: {root}")
    views = flagged = 0
    for rec in _recording_dirs(root):
        _, cams = _load(rec)
        for b, a, cal in cams.values():
            o = observe_camera(b, a, cal)
            if o.found:
                views += 1
                flagged += o.ambiguous
    assert views > 0
    assert flagged / views <= 0.10, (flagged, views)


@pytest.mark.parametrize("cams", [("S16", "S20", "S15"), ("S16", "S20"), ("S20", "S15")])
def test_consensus_candidate_is_kept_when_axes_are_nearly_parallel(rig, cams):
    """Review 3, Befund 2: gemeinsame Spitze (0, 130), Achsen 90/91/92 Grad, Längen 300/300/80 mm, beide Enden."""
    p = np.array([0.0, 130.0])
    spec = {"S16": (90.0, 300.0), "S20": (91.0, 300.0), "S15": (92.0, 80.0)}
    obs = []
    for cid in cams:
        direction, length = spec[cid]
        o = line_observation(rig[cid], p, direction, length)
        far = o.axis_mm[1]
        obs.append(dataclasses.replace(o, end_a_mm=o.tip_mm, end_b_mm=far))
    result = fuse(obs)
    assert math.hypot(result.x_mm - p[0], result.y_mm - p[1]) <= 0.5
    assert result.segment == "S20"


@pytest.mark.parametrize("x", [40.47, 40.97])
@pytest.mark.parametrize("sigma", [0.0, 1.5])
def test_single_dart_near_a_wire_is_never_a_wrong_sure_segment(rig, x, sigma):
    """Review 4: Drahtabstand 1.6 mm, gemeinsamer Bildfitfehler ~1.7 mm; SICHER nur mit Drahtabstand >= 4 mm."""
    spec = DartSpec(x, 20.50, 33.08, 45.31, roll_deg=133.64)
    sim = Sim(rig, noise_sigma=sigma)
    fb, fa = sim.frames(()), sim.frames((spec,))
    result = fuse(tuple(observe_camera(fb[c], fa[c], cam.calibration()) for c, cam in rig.items()))
    assert DetectionConfig().min_wire_margin_mm == 4.0
    if result.quality is DartQuality.SICHER:
        assert result.segment == expected_label(spec.x, spec.y)
        assert result.wire_distance_mm >= 4.0
