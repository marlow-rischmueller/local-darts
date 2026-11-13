"""E-40: every merged observation keeps assignment doubt, including incomplete darts."""
from dataclasses import replace

import cv2
import numpy as np
import pytest

from localdarts_vision.detection import DetectionConfig, DetectionMachine, DartQuality, fuse, observe_camera
from localdarts_vision.detection.observe import _complete_dart_piece
from test_pk16i_review1 import feed_pair, review_calibrations
from test_pk16i_review2 import narrow_pair
from test_pk16i_segmente import pair
from helpers import observe_with_raw_sources, raw_difference_labels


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
