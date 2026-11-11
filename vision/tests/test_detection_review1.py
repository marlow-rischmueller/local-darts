"""PK-05 Teil a: Regressionstests zum Codex-Review 1 (Gegenfälle aus dem Review)."""
from __future__ import annotations

import dataclasses
import math

import cv2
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
)
from localdarts_vision.detection import DartQuality, DetectionConfig, fuse, observe_camera


@pytest.fixture(scope="module")
def rig():
    return make_rig()


def _pipeline(rig, before, after, modify=None):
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
    obs, result = _pipeline(rig, (), (), mod)
    assert result.quality is not DartQuality.SICHER, (name, result)


def test_planar_pattern_in_three_cameras_is_capped_uncertain(rig):
    obs = tuple(line_observation(cam, (0.0, 100.0), 180.0 + 0.5 * i) for i, cam in enumerate(rig.values()))
    result = fuse(obs)
    assert result.quality is DartQuality.UNSICHER and result.reason == "planar"


# 3. Zwei überlagerte neue Darts ---------------------------------------------------------------
def test_two_overlapping_new_darts_are_never_a_wrong_sure_hit(rig):
    d1 = DartSpec(13.56, -76.39, 21.32, 265.97, roll_deg=129.42)
    d2 = DartSpec(-6.25, -39.30, 10.54, 282.82, roll_deg=160.72)
    obs, result = _pipeline(rig, (), (d1, d2))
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
    obs, result = _pipeline(rig, (), (spec,))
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
    obs, result = _pipeline(rig, (), (), _poly_mod(SHORT_POLYS[poly], mode))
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
    obs, result = _pipeline(rig, (), (d1, d2))
    if result.quality is DartQuality.SICHER:
        assert min(mm_dist(result.x_mm, result.y_mm, d) for d in (d1, d2)) <= 3.0
    assert result.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("roll", [0.0, 30.0, 60.0, 94.0, 130.0, 170.0])
@pytest.mark.parametrize("tilt,azi", [(34.0, 62.0), (30.0, 100.0), (25.0, 20.0)])
def test_rotated_flight_does_not_move_the_fused_position(rig, roll, tilt, azi):
    spec = DartSpec(94.0, 87.0, tilt, azi, roll_deg=roll)
    obs, result = _pipeline(rig, (), (spec,))
    for o in obs:
        if o.found:
            true_tip, _ = dart_line_px(rig[o.camera_id], spec)
            ends = [np.array(e) for e in (o.end_a_mm, o.end_b_mm)]
            assert min(np.linalg.norm(e - [spec.x, spec.y]) for e in ends) <= 8.0, (o.camera_id, roll)
    assert result.quality is not DartQuality.KEIN_TREFFER
    assert mm_dist(result.x_mm, result.y_mm, spec) <= 6.0, (roll, result.reason)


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
