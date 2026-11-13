"""Review 4 / R6: source evidence survives every normalization and fallback."""
from dataclasses import replace
import functools
import subprocess
import sys
import types

import cv2
import numpy as np
import pytest

from helpers import observe_with_raw_sources, raw_difference_labels
from localdarts_vision.detection import DetectionConfig, DartQuality
import localdarts_vision.detection.observe as observation
from test_pk16i_review1 import feed_pair, review_calibrations
from test_pk16i_segmente import pair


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
