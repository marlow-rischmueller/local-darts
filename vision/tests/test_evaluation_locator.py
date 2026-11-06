"""PK-14 locator.py: gemeinsame Schnittstelle und Verfahren pk05."""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from detect_helpers import DartSpec, Sim, board_point, calibrations, expected_label, make_rig
from localdarts_vision.detection import DetectionConfig
from localdarts_vision.evaluation.locator import (
    REGISTRY,
    LocatorInput,
    LocatorResult,
    Pk05Locator,
    Verdict,
)


@pytest.fixture(scope="module")
def rig():
    return make_rig()


def test_verdict_values():
    assert {v.value for v in Verdict} == {"SICHER", "UNSICHER", "KEIN_TREFFER"}
    assert Verdict("SICHER") is Verdict.SICHER
    assert Verdict.SICHER == "SICHER"      # str-Enum


def test_locator_input_has_exactly_the_contract_fields_and_no_plan_or_truth():
    names = [f.name for f in dataclasses.fields(LocatorInput)]
    assert names == ["before", "after", "calibrations", "known_tips_mm"]
    assert LocatorInput.__dataclass_params__.frozen
    data = LocatorInput(before={}, after={}, calibrations={})
    assert data.known_tips_mm == ()
    with pytest.raises(dataclasses.FrozenInstanceError):
        data.before = {}  # type: ignore[misc]


def test_locator_result_fields():
    names = {f.name for f in dataclasses.fields(LocatorResult)}
    assert names == {"verdict", "x_mm", "y_mm", "field", "reason", "wire_distance_mm", "spread_mm",
                     "used_cameras", "cameras"}
    assert LocatorResult.__dataclass_params__.frozen


def test_registry_names_pk05_and_builds_a_fresh_locator():
    assert "pk05" in REGISTRY
    locator = REGISTRY["pk05"]()
    assert isinstance(locator, Pk05Locator)
    assert locator.name == "pk05"
    assert callable(locator.locate)


def test_pk05_finds_a_synthetic_dart_and_reports_per_camera_data(rig):
    sim = Sim(rig)
    cals = calibrations(rig)
    x, y = board_point(20, 130)
    spec = DartSpec(x, y, tilt_deg=20.0, azimuth_deg=180.0)
    result = Pk05Locator().locate(LocatorInput(sim.frames(()), sim.frames((spec,)), cals))
    assert result.verdict in (Verdict.SICHER, Verdict.UNSICHER)
    assert result.field == expected_label(x, y)
    assert np.hypot(result.x_mm - x, result.y_mm - y) < 6.0
    assert result.wire_distance_mm is not None and result.wire_distance_mm > 0
    assert set(result.used_cameras) <= set(rig)
    assert len(result.used_cameras) >= 2
    assert set(result.cameras) == set(rig)
    for entry in result.cameras.values():
        assert {"found", "reason", "area_px", "tip_mm", "axis_mm"} <= set(entry)
    assert any(entry["found"] for entry in result.cameras.values())


def test_pk05_reports_kein_treffer_when_nothing_changed(rig):
    sim = Sim(rig)
    frames = sim.frames(())
    result = Pk05Locator().locate(LocatorInput(frames, frames, calibrations(rig)))
    assert result.verdict is Verdict.KEIN_TREFFER
    assert result.field is None and result.x_mm is None and result.y_mm is None
    assert result.used_cameras == ()
    assert result.reason
    assert not any(entry["found"] for entry in result.cameras.values())


def test_pk05_ignores_known_tips(rig):
    sim = Sim(rig)
    cals = calibrations(rig)
    x, y = board_point(20, 130)
    spec = DartSpec(x, y, tilt_deg=20.0, azimuth_deg=180.0)
    before, after = sim.frames(()), sim.frames((spec,))
    plain = Pk05Locator().locate(LocatorInput(before, after, cals))
    with_tips = Pk05Locator().locate(LocatorInput(before, after, cals,
                                                  known_tips_mm=((x, y), (50.0, 50.0))))
    assert (plain.verdict, plain.field, plain.x_mm, plain.y_mm) == (
        with_tips.verdict, with_tips.field, with_tips.x_mm, with_tips.y_mm)


def test_pk05_takes_a_detection_config():
    strict = DetectionConfig(min_area_px=10 ** 9)
    assert isinstance(Pk05Locator(strict), Pk05Locator)
    assert isinstance(Pk05Locator(config=strict), Pk05Locator)


def test_pk05_config_is_really_used(rig):
    # Gegenfall zum Standardlauf: mit unerreichbarer Mindestflaeche wird nichts gefunden.
    sim = Sim(rig)
    cals = calibrations(rig)
    x, y = board_point(20, 130)
    spec = DartSpec(x, y, tilt_deg=20.0, azimuth_deg=180.0)
    data = LocatorInput(sim.frames(()), sim.frames((spec,)), cals)
    assert Pk05Locator().locate(data).verdict is not Verdict.KEIN_TREFFER
    assert Pk05Locator(DetectionConfig(min_area_px=10 ** 9)).locate(data).verdict is Verdict.KEIN_TREFFER

