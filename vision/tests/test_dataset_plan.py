from __future__ import annotations

import copy
import re

import pytest

from dataset_fakes import D20, S20, T20, make_plan_dict, make_scene, write_plan
from localdarts_vision.dataset.plan import PlanError, load_plan


def _load(tmp_path, d):
    return load_plan(write_plan(tmp_path / "p.json", d))


def test_valid_plan(tmp_path):
    plan = _load(tmp_path, make_plan_dict([make_scene("P01", "F01"), make_scene("P02", "F02", "probe")]))
    assert plan.plan_id == "test-v1"
    assert len(plan.scenes) == 2
    assert re.fullmatch(r"[0-9a-f]{64}", plan.sha256)


def test_valid_boundary(tmp_path):
    tgt = dict(D20, y_mm=164.0, boundary={"kind": "ring", "name": "double_innen", "distance_mm": 2.0, "side": "D20"})
    spec = [("place", 1, tgt), ("remove", [1])]
    _load(tmp_path, make_plan_dict([make_scene(spec=spec)]))


def _bad(tmp_path, mutate):
    d = make_plan_dict()
    mutate(d)
    with pytest.raises(PlanError):
        _load(tmp_path, d)


def test_wrong_field(tmp_path):
    _bad(tmp_path, lambda d: d["scenes"][0]["steps"][0]["target"].update(field="D20"))


def test_scene_not_empty_at_end(tmp_path):
    _bad(tmp_path, lambda d: d["scenes"][0]["steps"][-1].update(darts=[1, 2]))


def test_four_darts(tmp_path):
    spec = [("place", 1, T20), ("place", 2, S20), ("place", 3, D20), ("place", 4, T20), ("remove", [1, 2, 3, 4])]
    with pytest.raises(PlanError):
        _load(tmp_path, make_plan_dict([make_scene(spec=spec)]))


def test_duplicate_dart_number(tmp_path):
    spec = [("place", 1, T20), ("place", 1, S20), ("remove", [1])]
    with pytest.raises(PlanError):
        _load(tmp_path, make_plan_dict([make_scene(spec=spec)]))


def test_duplicate_step_id(tmp_path):
    _bad(tmp_path, lambda d: d["scenes"][0]["steps"][1].update(step_id=d["scenes"][0]["steps"][0]["step_id"]))


def test_wrong_boundary_distance(tmp_path):
    tgt = dict(D20, y_mm=164.0, boundary={"kind": "ring", "name": "double_innen", "distance_mm": 4.0, "side": "D20"})
    spec = [("place", 1, tgt), ("remove", [1])]
    with pytest.raises(PlanError):
        _load(tmp_path, make_plan_dict([make_scene(spec=spec)]))


def test_family_in_two_splits(tmp_path):
    d = make_plan_dict([make_scene("P01", "F01", "dev"), make_scene("P02", "F01", "holdout")])
    with pytest.raises(PlanError):
        _load(tmp_path, d)


def test_miss_outside_surround(tmp_path):
    far = {"x_mm": 0.0, "y_mm": 300.0, "field": "MISS", "ring_zone": "ausserhalb", "boundary": None}
    with pytest.raises(PlanError):
        _load(tmp_path, make_plan_dict([make_scene(spec=[("place", 1, far), ("remove", [1])])]))


def test_unknown_schema(tmp_path):
    d = copy.deepcopy(make_plan_dict())
    d["schema"] = "foo/9"
    with pytest.raises(PlanError):
        _load(tmp_path, d)
