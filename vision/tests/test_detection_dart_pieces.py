"""Exact counterexamples from the independent PK-16i-1 review (R3)."""
# ==== aus test_pk16i_review1.py (R3, PK-16i; Datei umbenannt, Review 2 bis 4 darunter angefuegt) ====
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
import localdarts_vision.detection.observe as observation
from localdarts_vision.detection import DetectionConfig
from dataclasses import replace
from helpers import observe_with_raw_sources, raw_difference_labels
from localdarts_vision.detection import fuse
from localdarts_vision.detection.observe import _complete_dart_piece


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


# ==== aus test_pk16i_review2.py (R4, PK-16i) ====================
# R4: narrow second flights and the H01 follow-up from independent review 2.

def narrow_pair(silver=False, width=4, shift=0, angle=0, occluded=False):
    before, _, cal = pair([], flight=False)
    main = np.zeros(before.shape[:2], np.uint8)
    cv2.rectangle(main, (100, 96), (210, 104), 1, -1)
    cv2.fillPoly(main, [np.array([(200,100),(245,80),(245,120)])], 1)
    other = np.zeros_like(main)
    cv2.rectangle(other, (64,99), (89,101), 1, -1)
    cv2.fillPoly(other, [np.array([(84,100),(94,100-width),(94,100+width)])], 1)
    if occluded:
        other[:, :68] = 0  # partly hidden tip; a supported body and own flight remain
    transform = cv2.getRotationMatrix2D((64,100), angle, 1.)
    transform[0,2] += shift
    other = cv2.warpAffine(other, transform, (480,240), flags=cv2.INTER_NEAREST)
    mask = main | other
    rng = np.random.default_rng(161)
    rng.integers(100,201,before.shape,dtype=np.uint8)  # same RNG state as review
    after = before.copy()
    after[mask > 0] = rng.integers(220 if silver else 25, 241 if silver else 36,
                                  (int(mask.sum()),3),dtype=np.uint8)
    return before, after, cal, (main, other)


VARIANTS = [(4,0,0,False), (5,0,0,False), (6,0,0,False), (8,0,0,False),
            (4,-8,0,False), (4,-3,0,False), (4,0,-6,False), (4,0,6,False),
            (4,0,0,True), (6,-5,5,True)]


@pytest.mark.parametrize('silver', [False, True], ids=['black','silver'])
@pytest.mark.parametrize('width,shift,angle,occluded', VARIANTS)
def test_two_individually_complete_darts_cannot_become_a_clear_group(silver, width, shift, angle, occluded):
    before, after, cal, masks = narrow_pair(silver, width, shift, angle, occluded)
    for mask in masks:
        yy, xx = np.nonzero(mask)
        assert observation._complete_dart_piece(np.column_stack([xx,yy]).astype(float), DetectionConfig())
    result = observe_camera(before, after, cal)
    assert not result.found or result.ambiguous or result.texture_unknown
    darts = feed_pair(before, after, review_calibrations(64+shift))
    assert all(d.quality is not DartQuality.SICHER for d in darts)


@pytest.mark.parametrize('silver', [False, True], ids=['black','silver'])
def test_exact_review_short_second_dart_never_becomes_safe_through_feed(silver):
    before, after, _, masks = narrow_pair(silver)
    assert sorted(int(m.sum()) for m in masks) == [119,1906]
    darts = feed_pair(before, after, review_calibrations(64))
    assert darts, 'retain an explicitly uncertain result rather than swallowing the event'
    assert all(d.quality is DartQuality.UNSICHER for d in darts)


@pytest.mark.replay
def test_h01_original_burst_keeps_second_dart_with_both_doubts(monkeypatch):
    from helpers import observe_with_raw_sources
    if not os.environ.get('LOCALDARTS_TEST_DATA') or not os.environ.get('LOCALDARTS_LIVE501_DATA'):
        pytest.skip('both real-data environment variables required')
    from localdarts_vision.evaluation.automat import replay_scene
    from localdarts_vision.evaluation.lage import LageProvider
    from localdarts_vision.evaluation.truth import load_truth, read_frame, read_frames, state_dir
    import localdarts_vision.detection.machine as machine_module
    root = Path(os.environ['LOCALDARTS_LIVE501_DATA']).parent/'datasets/haupt-teil1-2026-11-06'
    calroot = Path(os.environ['LOCALDARTS_TEST_DATA'])/'kalibrierung/2026-11-06_abend'
    truth = load_truth(root, 'dev')
    placement = next(p for p in truth.placements if p.scene_id == 'H01A')
    base = {c: load_calibration(calroot/c/'board.json') for c in ('S15','S16','S20')}
    refs = {c: cv2.imread(str(calroot/c/'board_reference.png')) for c in base}
    reader = lambda state,c,index: read_frame(state_dir(root,state),c,index)
    cals = LageProvider('szene',base,refs).calibrations_for(placement,reader).calibrations
    state = [None]
    seen = []
    def checked(before,after,cal,config):
        result,sources = observe_with_raw_sources(monkeypatch,before,after,cal,config)
        if result.found:
            assert result.merged_components == len(sources)
        if state[0] == '0004_H01A-01' and result.found and result.ambiguous and result.texture_unknown:
            seen.append(result)
            old = baseline().observe_camera(before,after,cal,config)
            assert old.found
            np.testing.assert_allclose(result.axis_mm,old.axis_mm,atol=1e-6,rtol=0)
            np.testing.assert_allclose(result.tip_mm,old.tip_mm,atol=1e-6,rtol=0)
        return result
    def loader(info):
        state[0] = info.state_id
        return {c: read_frames(state_dir(root,info.state_id),c) for c in base}
    monkeypatch.setattr(machine_module,'observe_camera',checked)
    infos = truth.scenes['H01A']
    empty = placement.empty_state_id
    results = replay_scene(cals,{c: reader(empty,c,0) for c in base},
                           infos[[i.state_id for i in infos].index(empty)+1:],loader)
    second = next(r for r in results if r.state_id == '0005_H01A-02')
    assert second.darts, [(r.state_id, r.board_changes) for r in results]
    assert second.darts[-1].dart.segment == 'S1'
    assert second.darts[-1].dart.quality is DartQuality.UNSICHER
    assert seen, 'ambiguous primary observations must survive with both doubt flags'
    assert all(e.dart.quality is not DartQuality.SICHER for r in results for e in r.darts)


# ==== aus test_pk16i_review3.py (E-40, PK-16i) ====================
# E-40: every merged observation keeps assignment doubt, including incomplete darts.

def review_pair(kind, silver):
    if kind == 'narrow':
        return narrow_pair(silver, width=3)[:3]
    before, _, cal = pair([], flight=False)
    mask = np.zeros(before.shape[:2], np.uint8)
    cv2.rectangle(mask,(100,96),(210,104),1,-1)
    cv2.fillPoly(mask,[np.array([(200,100),(245,80),(245,120)])],1)
    cv2.rectangle(mask,(64,99),(76,101),1,-1)
    cv2.fillPoly(mask,[np.array([(84,100),(94,96),(94,104)])],1)
    rng=np.random.default_rng(161)
    rng.integers(100,201,before.shape,dtype=np.uint8)
    after=before.copy()
    after[mask>0]=rng.integers(220 if silver else 25,241 if silver else 36,
                              (int(mask.sum()),3),dtype=np.uint8)
    return before,after,cal


@pytest.mark.parametrize('kind,areas,count',[('narrow',[107],2),('split',[39,55],3)])
@pytest.mark.parametrize('silver',[False,True],ids=['black','silver'])
def test_review_incomplete_second_structure_keeps_assignment_doubt(monkeypatch,kind,areas,count,silver):
    before,after,cal=review_pair(kind,silver)
    # Exact review premise: no individual small component is a complete dart.
    labels=raw_difference_labels(before,after,DetectionConfig().diff_threshold)
    sizes=np.bincount(labels.ravel())
    small=[]
    pieces=[]
    for label in range(1,len(sizes)):
        if sizes[label]>=120:
            continue
        yy,xx=np.nonzero(labels==label)
        pts=np.column_stack([xx,yy]).astype(float)
        assert not _complete_dart_piece(pts,DetectionConfig())
        small.append(len(pts));pieces.append(pts)
    assert sorted(small)==areas
    if kind=='split':
        assert _complete_dart_piece(np.vstack(pieces),DetectionConfig())
    result,sources=observe_with_raw_sources(monkeypatch,before,after,cal)
    assert result.found and len(sources)==count
    assert result.merged_components==len(sources)
    assert result.texture_unknown, 'E-40 assignment doubt must not depend on complete pieces'


@pytest.mark.parametrize('kind',['narrow','split'])
@pytest.mark.parametrize('silver',[False,True],ids=['black','silver'])
def test_review_incomplete_second_structure_never_becomes_safe_through_feed(monkeypatch,kind,silver):
    import localdarts_vision.detection.machine as machine
    before,after,_=review_pair(kind,silver)
    calls=[]
    def checked(b,a,cal,config):
        result,sources=observe_with_raw_sources(monkeypatch,b,a,cal,config)
        if result.found:
            calls.append((result,sources))
        return result
    monkeypatch.setattr(machine,'observe_camera',checked)
    darts=feed_pair(before,after,review_calibrations(64))
    assert darts and any(len(s)>1 for _,s in calls)
    for dart in darts:
        assert dart.quality is DartQuality.UNSICHER
    for result,sources in calls:
        assert result.merged_components==len(sources)
        if len(sources)>1:
            assert result.texture_unknown


@pytest.mark.parametrize('kind',['barrel','shaft','both_ends','round_flight','short_tip','complete_second','narrow','split'])
@pytest.mark.parametrize('mirror',[False,True])
def test_every_grouped_observation_has_assignment_doubt(monkeypatch,kind,mirror):
    if kind=='barrel':
        before,after,cal=pair([((40,97),(85,103)),((140,96),(210,104))])
    elif kind=='shaft':
        before,after,cal=pair([((40,96),(110,104)),((170,97),(210,103))])
    elif kind=='both_ends':
        before,after,cal=pair([((40,98),(60,102)),((100,94),(180,106))])
    elif kind=='round_flight':
        before,after,cal=pair([((105,97),(160,103))],flight=False)
        cv2.ellipse(after,(225,100),(30,40),0,0,360,(30,32,28),-1)
    elif kind=='short_tip':
        before,after,cal=pair([((100,96),(210,104)),((70,98),(90,102))])
    elif kind=='complete_second':
        before,after,cal=narrow_pair()[:3]
    else:
        before,after,cal=review_pair(kind,False)
    if mirror:
        before,after=before[:,::-1].copy(),after[:,::-1].copy()
    result,sources=observe_with_raw_sources(monkeypatch,before,after,cal)
    assert result.found and len(sources)>1, 'fixture must combine actual source components'
    assert result.merged_components==len(sources)
    assert result.texture_unknown


@pytest.mark.parametrize('kind',['narrow','split'])
@pytest.mark.parametrize('silver',[False,True],ids=['black','silver'])
@pytest.mark.parametrize('flip_first',[False,True])
def test_assignment_doubt_survives_agreeing_tips_and_blocks_fuse_with_one_group(kind,silver,flip_first):
    before,after,_=review_pair(kind,silver)
    cals=review_calibrations(64)
    observations=tuple(observe_camera(before,after,cal) for cal in cals.values())
    # Two clean singleton views cannot make the one grouped view safe.
    observations=(observations[0],)+tuple(replace(o,merged_components=1,texture_unknown=False,ambiguous=False) for o in observations[1:])
    first=observations[0]
    if flip_first:
        observations=(replace(first,tip_px=first.axis_px[1],tip_mm=first.axis_mm[1],
                              axis_px=first.axis_px[::-1],axis_mm=first.axis_mm[::-1],
                              axis_endpoint_error_mm=first.axis_endpoint_error_mm[::-1]),)+observations[1:]
    aligned=DetectionMachine(cals)._agreeing_tips(observations)
    assert aligned[0].texture_unknown
    np.testing.assert_allclose(aligned[0].tip_mm,first.tip_mm,atol=1e-6)
    result=fuse(aligned)
    assert result.quality is DartQuality.UNSICHER
    assert result.observations[0].texture_unknown


# ==== aus test_pk16i_review4.py (Review 4 / R6, PK-16i) ====================
# Review 4 / R6: source evidence survives every normalization and fallback.

@functools.lru_cache
def before_r6():
    module = types.ModuleType('localdarts_vision.detection.review4_head')
    sys.modules[module.__name__] = module
    source = subprocess.check_output(['git','show','9705cad:vision/src/localdarts_vision/detection/observe.py'])
    exec(source.decode('utf-8'), module.__dict__)
    return module


def closing_pair(silver=False, half_width=2, shift=0, angle=0):
    before, _, cal = pair([], flight=False)
    main = np.zeros(before.shape[:2], np.uint8)
    cv2.rectangle(main,(100,96),(310,104),1,-1)
    cv2.fillPoly(main,[np.array([(300,100),(345,80),(345,120)])],1)
    piece = np.zeros_like(main)
    cv2.rectangle(piece,(74,100-half_width),(94,100+half_width),1,-1)
    transform = cv2.getRotationMatrix2D((84,100),angle,1.)
    transform[0,2] += shift
    piece = cv2.warpAffine(piece,transform,(480,240),flags=cv2.INTER_NEAREST)
    rng = np.random.default_rng(161)
    rng.integers(100,201,before.shape,dtype=np.uint8)
    after = before.copy();mask=main|piece
    after[mask>0] = rng.integers(220 if silver else 25,241 if silver else 36,(int(mask.sum()),3),dtype=np.uint8)
    return before,after,cal


@pytest.mark.parametrize('silver',[False,True],ids=['black','silver'])
def test_review_short_close_retains_exact_raw_origins_and_geometry(monkeypatch,silver):
    before,after,cal=closing_pair(silver)
    labels=raw_difference_labels(before,after,25)
    assert sorted(np.bincount(labels.ravel())[1:])==[105,2806]
    old=before_r6().observe_camera(before,after,cal)
    result,sources=observe_with_raw_sources(monkeypatch,before,after,cal)
    assert result.found and len(sources)==2
    np.testing.assert_array_equal(result.axis_px,old.axis_px)
    np.testing.assert_array_equal(result.tip_mm,old.tip_mm)
    assert result.texture_unknown, 'actual contributing sources, not normalized labels, require doubt'
    assert result.merged_components==len(sources)


@pytest.mark.parametrize('silver',[False,True],ids=['black','silver'])
def test_review_short_close_never_becomes_safe_through_feed(monkeypatch,silver):
    import localdarts_vision.detection.machine as machine
    before,after,_=closing_pair(silver)
    calls=[]
    def checked(b,a,cal,config):
        result,sources=observe_with_raw_sources(monkeypatch,b,a,cal,config)
        if result.found:
            calls.append((result,sources))
        return result
    monkeypatch.setattr(machine,'observe_camera',checked)
    darts=feed_pair(before,after,review_calibrations(74))
    assert darts and any(len(s)>1 for _,s in calls)
    assert all(d.quality is DartQuality.UNSICHER for d in darts)
    for result,sources in calls:
        assert result.merged_components==len(sources)
        if len(sources)>1:
            assert result.texture_unknown


@pytest.mark.parametrize('silver',[False,True],ids=['black','silver'])
@pytest.mark.parametrize('half_width,shift,angle',[(1,0,0),(3,0,0),(2,3,0),(2,-2,0),(2,0,-5),(2,0,5)])
def test_short_close_variants_use_source_evidence_without_changing_geometry(monkeypatch,silver,half_width,shift,angle):
    before,after,cal=closing_pair(silver,half_width,shift,angle)
    old=before_r6().observe_camera(before,after,cal)
    result,sources=observe_with_raw_sources(monkeypatch,before,after,cal)
    assert result.found and len(sources)==(1 if shift==3 else 2)
    np.testing.assert_array_equal(result.axis_mm,old.axis_mm)
    np.testing.assert_array_equal(result.tip_mm,old.tip_mm)
    if len(sources)>1:
        assert result.texture_unknown
    assert result.merged_components==len(sources)


@pytest.mark.parametrize('path',['square_close','square_close_axis_disabled','single_pixel',
                                'long_group','short_tip','normalized_then_tip','closing_conflict',
                                'budget_fallback','excluded_shadow','excluded_neighbor'])
def test_all_connection_paths_use_contributing_raw_labels(monkeypatch,path):
    config=DetectionConfig()
    if path in ('square_close','square_close_axis_disabled','single_pixel'):
        before,after,cal=closing_pair(shift=3)
        if path=='single_pixel':
            before,after,cal=pair([((100,96),(310,104))],flight=False)
            cv2.fillPoly(after,[np.array([(300,100),(345,80),(345,120)])],(30,32,28))
            after[100,98]=(30,32,28)
        if path=='square_close_axis_disabled':config=replace(config,axis_close=False)
    elif path=='long_group':
        before,after,cal=pair([((40,97),(85,103)),((140,96),(210,104))])
    elif path=='short_tip':
        before,after,cal=pair([((100,96),(210,104)),((70,98),(90,102))])
    elif path=='normalized_then_tip':
        before,after,cal=pair([((100,96),(210,104)),((74,98),(94,102)),((44,98),(60,102))])
        original=observation._group_pieces
        def only_normalized(labels,stats,best,*args,**kwargs):
            if not kwargs.get('short_only',False):
                yy,xx=np.nonzero(labels==best)
                return np.column_stack([xx,yy]).astype(float),{best},False,0.,False,None
            return original(labels,stats,best,*args,**kwargs)
        monkeypatch.setattr(observation,'_group_pieces',only_normalized)
    elif path=='closing_conflict':
        before,after,cal=pair([],flight=False)
        for a,b in ((40,110),(116,211)):
            cv2.rectangle(after,(a,96),(b-20,104),(30,32,28),-1)
            cv2.fillPoly(after,[np.array([(b-30,100),(b,89),(b,111)])],(30,32,28))
    elif path=='budget_fallback':
        before,after,cal=closing_pair();config=replace(config,max_group_pieces=1)
    elif path=='excluded_shadow':
        before,after,cal=pair([((100,96),(210,104))],shadow=((74,98),(94,102)))
    else:
        before,after,cal=pair([((100,96),(210,104)),((100,150),(210,158))])
    result,sources=observe_with_raw_sources(monkeypatch,before,after,cal,config)
    assert result.found
    if path in ('excluded_shadow','excluded_neighbor','square_close','square_close_axis_disabled','single_pixel'):
        assert len(sources)==1, 'noise-cleaned or unselected labels are not additional sources (E-40a)'
    else:
        assert len(sources)>1, 'path must actually combine independent source evidence'
        assert result.texture_unknown
    assert result.merged_components==len(sources)
