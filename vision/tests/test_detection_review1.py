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
    a = line_observation(rig["S16"], (-2.0, 130.0), 40.0)
    b = line_observation(rig["S20"], (2.0, 130.0), 120.0)
    assert math.dist(a.tip_mm, b.tip_mm) < cfg.agreement_mm
    assert fuse((a, b)).quality is DartQuality.SICHER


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
