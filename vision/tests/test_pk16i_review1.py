"""Exact counterexamples from the independent PK-16i-1 review (R3)."""
import functools
import math
import os
import subprocess
import sys
import types
from pathlib import Path

import cv2
import numpy as np
import pytest

from localdarts_vision.calibration import CameraCalibration, load_calibration
from localdarts_vision.detection import DetectionMachine, DartDetected, DartQuality, observe_camera
from test_pk16i_segmente import pair


@functools.lru_cache
def baseline():
    module = types.ModuleType('localdarts_vision.detection.pk16i_review_baseline')
    sys.modules[module.__name__] = module
    source = subprocess.check_output(['git', 'show', '9184bc1:vision/src/localdarts_vision/detection/observe.py'])
    exec(source.decode('utf-8'), module.__dict__)
    return module


def double_dart():
    before, after, cal = pair([], flight=False)
    rng = np.random.default_rng(161)
    before = rng.integers(100, 201, before.shape, dtype=np.uint8)
    mask = np.zeros(before.shape[:2], np.uint8)
    for a, b in ((40, 110), (150, 245)):
        cv2.rectangle(mask, (a, 96), (b-20, 104), 1, -1)
        cv2.fillPoly(mask, [np.array([(b-30, 100), (b, 89), (b, 111)])], 1)
    after = before.copy()
    after[mask > 0] = rng.integers(25, 36, (int(mask.sum()), 3), dtype=np.uint8)
    return before, after, cal


def test_review_two_complete_collinear_darts_stay_separate():
    before, after, cal = double_dart()
    old = baseline().observe_camera(before, after, cal)
    assert old.ambiguous and old.tip_px == (150., 100.)
    result = observe_camera(before, after, cal)
    assert result.found and result.reason == 'mehrdeutig'
    assert result.merged_components == 1
    assert math.dist(result.tip_px, old.tip_px) < 1e-6


def test_smaller_second_flight_keeps_assignment_uncertain_below_area_cutoff():
    before, after, cal = pair([], flight=False)
    rng = np.random.default_rng(162)
    mask = np.zeros(before.shape[:2], np.uint8)
    for a, b, width in ((40, 110, 11), (150, 245, 35)):
        cv2.rectangle(mask, (a, 96), (b-20, 104), 1, -1)
        cv2.fillPoly(mask, [np.array([(b-30,100),(b,100-width),(b,100+width)])], 1)
    after[mask > 0] = rng.integers(25, 36, (int(mask.sum()), 3), dtype=np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    assert stats[1:,4].min() < .5*stats[1:,4].max()
    result = observe_camera(before, after, cal)
    assert result.found and (result.ambiguous or result.texture_unknown)


@pytest.mark.parametrize('scale', [.9, .5])
def test_rejected_short_group_keeps_piece_doubt_instead_of_returning_a_new_fit(scale):
    before, after, cal = pair([((100, 96), (210, 104)), ((70, 98), (90, 102))], scale=scale)
    if scale == .5:
        import dataclasses
        h = cal.homography.copy(); h[0, 2] = 160
        cal = dataclasses.replace(cal, homography=h)
    after[98:103, 70:91] = (30, 32, 28)
    old = baseline().observe_camera(before, after, cal)
    assert old.found and old.texture_unknown
    result = observe_camera(before, after, cal)
    assert not result.found and result.reason == 'mehrdeutig'
    assert result.texture_unknown and result.ambiguous


def test_short_normalization_cannot_hide_two_complete_darts_either():
    before, after, cal = pair([], flight=False)
    for a, b in ((40, 110), (116, 211)):
        cv2.rectangle(after, (a, 96), (b-20, 104), (30, 32, 28), -1)
        cv2.fillPoly(after, [np.array([(b-30, 100), (b, 89), (b, 111)])], (30, 32, 28))
    result = observe_camera(before, after, cal)
    assert result.found and result.reason == 'mehrdeutig'
    assert result.ambiguous and result.texture_unknown
    old = baseline().observe_camera(before, after, cal)
    np.testing.assert_allclose(result.axis_mm, old.axis_mm, atol=1e-6, rtol=0)
    np.testing.assert_allclose(result.tip_mm, old.tip_mm, atol=1e-6, rtol=0)


def review_calibrations(tip_x=70.):
    result = {}
    for cid, angle in zip(('S15', 'S16', 'S20'), (0, 60, 120)):
        t = math.radians(angle)
        rot = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])/1.5
        transform = np.eye(3)
        transform[:2, :2] = rot
        transform[:2, 2] = np.array([0., 70.])-rot @ np.array([tip_x, 100.])
        result[cid] = CameraCalibration(cid, np.linalg.inv(transform), (480, 240), '', None, 'synthetic')
    return result


def feed_pair(before, after, cals):
    machine = DetectionMachine(cals)
    machine.set_empty_reference({c: before for c in cals})
    for i in range(20):
        machine.feed({c: before for c in cals}, i*.1)
    events = []
    for i in range(20, 40):
        events.extend(machine.feed({c: after for c in cals}, i*.1))
    return [e.dart for e in events if isinstance(e, DartDetected)]


@pytest.mark.parametrize('kind', ['rest', 'two_darts'])
def test_review_detached_105_pixel_rest_never_upgrades_machine_to_safe(monkeypatch, kind):
    import localdarts_vision.detection.machine as machine_module
    before, after, _ = (pair([((150, 96), (210, 104)), ((70, 98), (90, 102))])
                        if kind == 'rest' else double_dart())
    cals = review_calibrations(70. if kind == 'rest' else 40.)
    with monkeypatch.context() as patch:
        patch.setattr(machine_module, 'observe_camera', baseline().observe_camera)
        old = feed_pair(before, after, cals)
    assert old and all(d.quality is DartQuality.UNSICHER for d in old)
    result = feed_pair(before, after, cals)
    assert result and all(d.quality is not DartQuality.SICHER for d in result)


def test_review_main_component_keeps_its_tip_texture_doubt(monkeypatch):
    import localdarts_vision.detection.observe as observation_module
    before, after, cal = pair([((150, 96), (210, 104)), ((70, 98), (90, 102))],
                              shadow=((150, 96), (165, 104)))
    assert baseline().observe_camera(before, after, cal).texture_unknown
    checks = []
    original = observation_module._tip_zone_keeps_board
    def checked(b, a, pts, *args):
        checks.append(float(pts[:, 0].min()))
        return original(b, a, pts, *args)
    monkeypatch.setattr(observation_module, '_tip_zone_keeps_board', checked)
    result = observe_camera(before, after, cal)
    assert result.found and result.merged_components == 2
    assert result.texture_unknown
    assert any(x >= 150 for x in checks), 'main component must get its own local check'


def test_rejected_group_is_fitted_once_even_with_several_seeds(monkeypatch):
    import localdarts_vision.detection.observe as observation_module
    before, after, cal = pair([((40+42*i, 96), (70+42*i, 104)) for i in range(6)], flight=False)
    calls = []
    original = observation_module._fit_axis
    def fitted(pts, config):
        calls.append(len(pts))
        return original(pts, config)
    monkeypatch.setattr(observation_module, '_fit_axis', fitted)
    monkeypatch.setattr(observation_module, '_single_flight_sequence', lambda *args: False)
    observe_camera(before, after, cal)
    assert calls.count(6*31*9) == 1


@pytest.mark.replay
def test_review_hb1_full_burst_single_component_preserves_baseline_axis(monkeypatch):
    from helpers import observe_with_raw_sources
    if not os.environ.get('LOCALDARTS_TEST_DATA') or not os.environ.get('LOCALDARTS_LIVE501_DATA'):
        pytest.skip('LOCALDARTS_TEST_DATA and LOCALDARTS_LIVE501_DATA required')
    from localdarts_vision.evaluation.automat import replay_scene
    from localdarts_vision.evaluation.lage import LageProvider
    from localdarts_vision.evaluation.truth import load_truth, read_frame, read_frames, state_dir
    import localdarts_vision.detection.machine as machine_module
    calroot = Path(os.environ['LOCALDARTS_TEST_DATA'])/'kalibrierung/2026-11-06_abend'
    root = Path(os.environ['LOCALDARTS_LIVE501_DATA']).parent/'datasets/haupt-teil1-2026-11-06'
    truth = load_truth(root, 'dev')
    placements = [p for p in truth.placements if p.scene_id == 'HB1']
    base = {c: load_calibration(calroot/c/'board.json') for c in ('S15', 'S16', 'S20')}
    refs = {c: cv2.imread(str(calroot/c/'board_reference.png')) for c in base}
    reader = lambda state, cid, index: read_frame(state_dir(root, state), cid, index)
    cals = LageProvider('szene', base, refs).calibrations_for(placements[0], reader).calibrations
    empty = placements[0].empty_state_id
    infos = truth.scenes['HB1']
    current = [None]
    remaining = [False]
    observations = []
    original = machine_module.DetectionMachine._observe_remaining
    def window(self, cid, cleaned):
        remaining[0] = True
        try:
            return original(self, cid, cleaned)
        finally:
            remaining[0] = False
    def observe(before, after, cal, config):
        if remaining[0] and current[0] == '0015_HB1-05' and cal.camera_id == 'S20':
            result, sources = observe_with_raw_sources(monkeypatch, before, after, cal, config)
            observations.append((result, baseline().observe_camera(before, after, cal, config), sources))
        else:
            result = observe_camera(before, after, cal, config)
        return result
    def loader(info):
        current[0] = info.state_id
        return {c: read_frames(state_dir(root, info.state_id), c) for c in base}
    monkeypatch.setattr(machine_module.DetectionMachine, '_observe_remaining', window)
    monkeypatch.setattr(machine_module, 'observe_camera', observe)
    replay_scene(cals, {c: reader(empty, c, 0) for c in base},
                 infos[[i.state_id for i in infos].index(empty)+1:], loader)
    assert observations, 'actual final S20 observation must be captured'
    for result, old, sources in observations:
        assert old.found and result.found
        assert result.merged_components == len(sources)
        if len(sources) > 1:
            assert result.texture_unknown
        np.testing.assert_allclose(result.axis_mm, old.axis_mm, atol=1e-6)
        np.testing.assert_allclose(result.tip_mm, old.tip_mm, atol=1e-6)
