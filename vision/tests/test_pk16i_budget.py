"""R2: bounded work and exact preservation of the shadow predicate."""
from dataclasses import replace

import cv2
import numpy as np
import pytest

import localdarts_vision.detection.observe as obs
from localdarts_vision.detection import DetectionConfig
from test_pk16i_segmente import pair


def test_component_overflow_keeps_largest_and_blocks_safe_result(monkeypatch):
    before, after, cal = pair([((100, 96), (210, 104))])
    for x in range(20, 470, 15):
        cv2.rectangle(after, (x, 180), (x+4, 184), (30, 32, 28), -1)
    config = replace(DetectionConfig(), max_group_pieces=4)
    calls = []
    fit = obs._fit_axis
    monkeypatch.setattr(obs, '_fit_axis', lambda *a: (calls.append(1), fit(*a))[1])
    result = obs.observe_camera(before, after, cal, config)
    assert result.found and result.grouping_limited
    assert result.ambiguous and result.texture_unknown
    assert result.merged_components == 1
    assert abs(result.tip_px[0]-100) < 4
    assert len(calls) == 1


def test_kept_components_do_not_get_axis_fits(monkeypatch):
    before, after, cal = pair([((100, 96), (210, 104))])
    for x in range(20, 470, 15):
        after[175:185, x:x+6] = before[175:185, x:x+6] // 2
    calls = []
    fit = obs._fit_axis
    monkeypatch.setattr(obs, '_fit_axis', lambda *a: (calls.append(1), fit(*a))[1])
    result = obs.observe_camera(before, after, cal)
    assert result.found and result.merged_components == 1
    assert len(calls) <= 2


def test_thin_zone_skips_photometric_search(monkeypatch):
    before, after, _ = pair([], flight=False)
    pts = np.array([(x, 80) for x in range(30, 120)], float)
    after[80, 30:120] = before[80, 30:120] // 2
    monkeypatch.setattr(obs.np, 'corrcoef', lambda *a, **k: pytest.fail('no 3x3 area exists'))
    assert not obs._tip_zone_keeps_board(before, after, pts, np.array([30.,80.]), np.array([1.,0.]), 0, 1, DetectionConfig())


def reference_shadow(before, after, pts, c, u, tip, sign, config):
    """R1 predicate: enumerate photometric groups, then erode their raster."""
    zone = ((pts-c) @ u-tip)*sign <= config.tip_zone_px
    rows, cols = pts[zone,1].astype(int), pts[zone,0].astype(int)
    b, a = before[rows,cols].astype(float), after[rows,cols].astype(float)
    if a.ndim == 2:
        b, a = b.mean(1), a.mean(1)
    for gain in config.shadow_gains:
        rest = a-gain*b
        for centre in np.unique(np.round(rest/config.shadow_band))*config.shadow_band:
            group = np.abs(rest-centre) <= config.shadow_band
            if (group.sum() < config.tip_piece_min_px or b[group].std() < config.light_min_texture
                    or a[group].std() < config.const_after_std or a[group].mean() >= b[group].mean()):
                continue
            if np.corrcoef(b[group],a[group])[0,1] < config.light_corr:
                continue
            patch = np.zeros((rows.max()-rows.min()+1,cols.max()-cols.min()+1),np.uint8)
            patch[rows[group]-rows.min(),cols[group]-cols.min()] = 1
            if cv2.erode(patch,np.ones((3,3),np.uint8),borderValue=0).any():
                return True
    return False


@pytest.mark.parametrize('seed', range(16))
@pytest.mark.parametrize('channels', [1,3])
def test_shadow_decision_matches_r1_including_holes_and_borders(seed, channels):
    rng = np.random.default_rng(seed)
    shape = (24,30) if channels == 1 else (24,30,channels)
    before = rng.integers(30,240,shape,dtype=np.uint8)
    after = np.clip(before.astype(float)*(0.2+0.05*seed)+rng.normal(0,seed%5,shape),0,255).astype(np.uint8)
    mask = rng.random((24,30)) > (seed%4)*0.2
    yy,xx = np.nonzero(mask)
    pts = np.column_stack([xx,yy]).astype(float)
    args = before,after,pts,np.array([0.,0.]),np.array([1.,0.]),0,1,DetectionConfig()
    assert obs._tip_zone_keeps_board(*args) == reference_shadow(*args)
