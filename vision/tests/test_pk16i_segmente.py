"""PK-16i-1: vorhandene Dartstücke vor Länglichkeit und Endpunktwahl gruppieren.

Das Orakel sind gezeichnete Maskenpixel, keine extrapolierte Spitze. Der Maßstab
ist 1.5 px/mm; der 205 px lange Dart entspricht damit rund 137 mm.
"""
import dataclasses
import json
import math
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from localdarts_vision.calibration import CameraCalibration, load_calibration
from localdarts_vision.detection import observe_camera


def pair(rects, *, flight=True, shadow=None, scale=1.5):
    rng = np.random.default_rng(161)
    before = rng.integers(100, 201, (240, 480, 3), dtype=np.uint8)
    after = before.copy()
    mask = np.zeros(before.shape[:2], np.uint8)
    for a, b in rects:
        cv2.rectangle(mask, a, b, 1, -1)
    if flight:
        cv2.fillPoly(mask, [np.array([(200, 100), (245, 80), (245, 120)])], 1)
    after[mask > 0] = rng.integers(25, 36, (int(mask.sum()), 3), dtype=np.uint8)
    if shadow:
        a, b = shadow
        after[a[1]:b[1]+1, a[0]:b[0]+1] = before[a[1]:b[1]+1, a[0]:b[0]+1] // 2
    cal = CameraCalibration("test", np.array([[scale, 0, 240], [0, scale, 120], [0, 0, 1.]]),
                            (480, 240), "", None, "synthetic")
    return before, after, cal


def assert_axis(obs, tip=(40, 100), far=(245, 100)):
    assert obs.found, obs.reason
    assert math.dist(obs.tip_px, tip) < 4
    a, b = np.array(obs.axis_px)
    d = b-a
    v = np.array(far)-a
    assert abs(d[0]*v[1] - d[1]*v[0]) / np.linalg.norm(d) < 4


@pytest.mark.parametrize("gap", ["barrel", "shaft"])
@pytest.mark.parametrize("mirror", [False, True])
def test_long_gap_is_joined_before_axis_and_tip(gap, mirror):
    rects = ([((40, 97), (85, 103)), ((140, 96), (210, 104))] if gap == "barrel" else
             [((40, 96), (110, 104)), ((170, 97), (210, 103))])
    before, after, cal = pair(rects)
    if mirror:
        before, after = before[:, ::-1].copy(), after[:, ::-1].copy()
    obs = observe_camera(before, after, cal)
    assert_axis(obs, (439, 100) if mirror else (40, 100), (234, 100) if mirror else (245, 100))
    assert obs.merged_components == 2
    assert obs.max_join_gap_px > 40


def test_large_round_flight_needs_narrow_piece_to_determine_axis():
    before, after, cal = pair([((105, 97), (160, 103))], flight=False)
    cv2.ellipse(after, (225, 100), (30, 40), 0, 0, 360, (30, 32, 28), -1)
    obs = observe_camera(before, after, cal)
    assert_axis(obs, (105, 100), (255, 100))
    assert obs.merged_components == 2


def test_round_flight_alone_has_no_invented_axis():
    before, after, cal = pair([], flight=False)
    cv2.circle(after, (225, 100), 35, (30, 32, 28), -1)
    obs = observe_camera(before, after, cal)
    assert not obs.found and obs.reason == "nicht_laenglich"


def test_short_speck_cannot_invent_axis_for_large_round_flight():
    before, after, cal = pair([((30, 99), (44, 101))], flight=False, scale=2)
    cv2.circle(after, (225, 100), 65, (30, 32, 28), -1)
    obs = observe_camera(before, after, cal)
    assert not obs.found and obs.reason == "nicht_laenglich"


def test_pieces_are_added_on_both_ends_of_the_largest_component():
    before, after, cal = pair([((40, 98), (60, 102)), ((100, 94), (180, 106))])
    obs = observe_camera(before, after, cal)
    assert_axis(obs)
    assert obs.merged_components == 3


def test_shadow_piece_preserving_board_texture_is_not_joined():
    before, after, cal = pair([((100, 96), (210, 104))], shadow=((40, 97), (75, 103)))
    obs = observe_camera(before, after, cal)
    assert_axis(obs, (100, 100))
    assert obs.merged_components == 1


def test_short_rest_cannot_bridge_a_long_gap_behind_a_complete_dart():
    before, after, cal = pair([((100, 96), (210, 104)), ((35, 99), (39, 101))])
    obs = observe_camera(before, after, cal)
    assert_axis(obs, (100, 100))
    assert obs.merged_components == 1


@pytest.mark.parametrize("other", [((80, 30), (170, 40)), ((100, 145), (215, 155))])
def test_noncollinear_structure_is_not_hidden_by_grouping(other):
    before, after, cal = pair([((100, 96), (210, 104)), other])
    obs = observe_camera(before, after, cal)
    assert_axis(obs, (100, 100))
    assert obs.merged_components == 1
    assert obs.ambiguous


def test_second_dart_stays_separate_and_ambiguous():
    before, after, cal = pair([((100, 96), (210, 104)), ((100, 150), (210, 158))])
    cv2.fillPoly(after, [np.array([(200, 154), (245, 134), (245, 174)])], (30, 32, 28))
    obs = observe_camera(before, after, cal)
    assert obs.found and obs.ambiguous
    assert obs.merged_components == 1


def test_gap_larger_than_plausible_dart_is_not_bridged():
    before, after, cal = pair([((10, 98), (30, 102)), ((200, 96), (310, 104))], flight=False, scale=1)
    cv2.fillPoly(after, [np.array([(300, 100), (345, 80), (345, 120)])], (30, 32, 28))
    obs = observe_camera(before, after, cal)
    assert_axis(obs, (200, 100), (345, 100))
    assert obs.merged_components == 1


@pytest.mark.replay
@pytest.mark.parametrize("session,visit,cid", [
    ("2026-11-12T235320", "v0004-d2", "S20"),
    ("2026-11-13T010023", "v0002-d2", "S16"),
])
def test_visible_live_barrel_and_flight_get_one_axis(session, visit, cid):
    root = os.environ.get("LOCALDARTS_LIVE501_DATA")
    if not root:
        pytest.skip("LOCALDARTS_LIVE501_DATA fehlt")
    runs = list((Path(root) / "captures").glob(session + "*"))
    assert len(runs) == 1
    run = runs[0]
    commands = set()
    for path in (Path(root) / "app" / "reports").glob("*.json"):
        report = json.loads(path.read_text(encoding="utf-8"))
        commands.update(e["command_id"] for e in report.get("events", [])
                        if e["type"] == "DART_RECORDED" and e.get("data", {}).get("dart_id") == visit)
    matches = []
    for path in run.glob("*/capture.json"):
        meta = json.loads(path.read_text(encoding="utf-8"))
        if meta.get("context", {}).get("command_prefix", "") + str(meta["seq"]) in commands:
            matches.append((path.parent, meta))
    assert len(matches) == 1, (visit, matches)
    cap, meta = matches[0]
    cal = dataclasses.replace(load_calibration(run / "calibration" / cid / "board.json"),
                              homography=np.asarray(meta["compensation"][cid]["homography"]))
    before = cv2.imread(str(cap / f"before-{cid}.png"))
    after = cv2.imread(str(cap / f"after-{cid}.png"))
    obs = observe_camera(before, after, cal)
    assert obs.found, obs.reason
    assert obs.merged_components >= 2
    # Zwei belegte Enden statt der Querrichtung innerhalb des Flight.
    assert math.dist(*obs.axis_px) > 110
