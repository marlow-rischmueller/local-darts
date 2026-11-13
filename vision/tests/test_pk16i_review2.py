"""R4: narrow second flights and the H01 follow-up from independent review 2."""
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

import localdarts_vision.detection.observe as observation
from localdarts_vision.calibration import load_calibration
from localdarts_vision.detection import DetectionConfig, DartQuality, observe_camera
from test_pk16i_review1 import baseline, feed_pair, review_calibrations
from test_pk16i_segmente import pair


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
