"""E-40a: cleanup defines a source; every later union must remain uncertain."""
from dataclasses import replace
import cv2
import numpy as np
import pytest

from helpers import raw_difference_labels, observe_with_raw_sources
from localdarts_vision.detection import DetectionConfig, DartQuality
from test_detection_dart_pieces import baseline, double_dart, feed_pair, review_calibrations
from test_detection_dart_pieces import narrow_pair
from test_detection_dart_pieces import review_pair
from test_detection_dart_pieces import closing_pair
from test_pk16i_segmente import pair


@pytest.mark.parametrize('silver',[False,True],ids=['black','silver'])
def test_noise_only_connection_keeps_baseline_safe_result(monkeypatch,silver):
    before,after,cal=closing_pair(silver,shift=3)  # two empty pixels: within 5x5 cleanup
    labels=raw_difference_labels(before,after,25)
    assert labels.max()==1
    result,sources=observe_with_raw_sources(monkeypatch,before,after,cal)
    old=baseline().observe_camera(before,after,cal)
    assert result.found and len(sources)==1
    assert result.merged_components==1
    assert result.texture_unknown==old.texture_unknown==False
    np.testing.assert_array_equal(result.axis_mm,old.axis_mm)
    np.testing.assert_array_equal(result.tip_mm,old.tip_mm)
    darts=feed_pair(before,after,review_calibrations(77))
    assert darts and all(d.quality is DartQuality.SICHER for d in darts)


@pytest.mark.parametrize('kernel',[1,3,5])
@pytest.mark.parametrize('gap',range(1,11))
def test_disabled_axis_close_has_no_join_beyond_baseline_cleanup(monkeypatch,kernel,gap):
    before,after,cal=closing_pair(shift=5-gap)
    config=replace(DetectionConfig(),axis_close=False,close_kernel_px=kernel)
    labels=raw_difference_labels(before,after,config.diff_threshold,kernel)
    base_mask=baseline()._foreground(before,after,config)[0]
    np.testing.assert_array_equal(labels>0,base_mask>0)
    assert labels.max()==(1 if gap<=kernel-1 else 2)
    result,sources=observe_with_raw_sources(monkeypatch,before,after,cal,config)
    assert result.found and len(sources)==1  # distant unselected fragment must not count
    assert result.merged_components==1


@pytest.mark.parametrize('name,components,tip_x',[
    ('review1_double',2,40),('review1_rest',2,70),('review2_narrow',2,64),
    ('review3_narrow',2,64),('review3_split',3,64),('review4_close',2,74)])
@pytest.mark.parametrize('silver',[False,True],ids=['black','silver'])
def test_all_review_counterexamples_remain_multiple_after_noise_and_unsafe(monkeypatch,name,components,tip_x,silver):
    if name=='review1_double':before,after,cal=double_dart()
    elif name=='review1_rest':before,after,cal=pair([((150,96),(210,104)),((70,98),(90,102))])
    elif name=='review2_narrow':before,after,cal=narrow_pair(silver)[:3]
    elif name=='review3_narrow':before,after,cal=review_pair('narrow',silver)
    elif name=='review3_split':before,after,cal=review_pair('split',silver)
    else:before,after,cal=closing_pair(silver)
    if silver and name.startswith('review1_'):
        changed=np.any(before!=after,axis=2)
        after=after.copy()
        after[changed]=np.random.default_rng(162).integers(220,241,(int(changed.sum()),3),dtype=np.uint8)
    labels=raw_difference_labels(before,after,25)
    assert labels.max()==components, 'explicit premise after baseline noise morphology'
    result,sources=observe_with_raw_sources(monkeypatch,before,after,cal)
    assert result.found and (result.ambiguous or result.texture_unknown)
    assert result.merged_components==len(sources)
    if len(sources)>1:assert result.texture_unknown
    darts=feed_pair(before,after,review_calibrations(tip_x))
    assert darts and all(d.quality is DartQuality.UNSICHER for d in darts)
