"""E-56/P-B1: eine zentrale Abstufung, Feld und vorhandene Zweifel bleiben erhalten."""
from dataclasses import replace

import numpy as np
import pytest

from localdarts_vision.detection import DartQuality, MachineConfig
from localdarts_vision.detection import machine as M
from localdarts_vision.detection.observe import CameraObservation
from pk16k_band_cases import avail_specs, safety_specs, droop_specs, full, spec
from pk16k_band_helpers import run_spec, paths
from test_pk16k_camera_outage import Harness, no_hardware


@pytest.mark.parametrize("field", ("assignment_band_px", "assignment_band_solo_px", "assignment_band_review_px"))
@pytest.mark.parametrize("value", (0., -1., float("nan"), float("inf")))
def test_band_width_must_be_finite_and_positive(field, value):
    with pytest.raises(ValueError, match=field):
        MachineConfig(**{field: value})


def test_band_defaults_and_optional_solo():
    config = MachineConfig()
    assert (config.assignment_band_px, config.assignment_band_solo_px, config.assignment_band_review_px) == (3., 6., 6.)
    assert MachineConfig(assignment_band_solo_px=None).assignment_band_solo_px is None
    for field in ("assignment_band_px", "assignment_band_review_px"):
        with pytest.raises(ValueError, match=field):
            MachineConfig(**{field: None})


@paths
@pytest.mark.parametrize("name,flag", (("solo-first", "einzelsicht"),
                                      ("far-25mm-nur-S15", "einzelsicht"),
                                      ("near-3mm-x-alle", "nahe_gebuchtem_dart"),
                                      ("far-40mm-alle", None)))
def test_review_invariant_reaches_worker_without_changing_field(monkeypatch, timed, name, flag):
    # Erzwingt den stärksten möglichen Eingang: P-B1 muss selbst SICHER
    # abfangen, auch wenn die synthetische Textur heute bereits UNSICHER ist.
    original_fuse = M.fuse
    fused = []
    def sure(*args):
        dart = original_fuse(*args)
        if dart.quality is not DartQuality.KEIN_TREFFER:
            fused.append(dart)
            dart = replace(dart, quality=DartQuality.SICHER, review_flags=("vorhandener_zweifel",))
        return dart
    monkeypatch.setattr(M, "fuse", sure)
    if name == "solo-first":
        sp = spec(name, "Review", full(("S15",)), full(("S15",)), 1)
    else:
        sp = next(s for s in avail_specs() if s["name"] == name)
    worker, _ = run_spec(monkeypatch, sp, timed, 7)
    row = worker.messages("dart")[-1]
    assert row["quality"] == ("UNSICHER" if flag else "SICHER")
    assert "vorhandener_zweifel" in row["debug"]["review_flags"]
    if flag:
        assert flag in row["debug"]["review_flags"]
    else:
        assert not {"einzelsicht", "nahe_gebuchtem_dart"} & set(row["debug"]["review_flags"])
    assert (row["x_mm"], row["y_mm"], row["segment"]) == (fused[-1].x_mm, fused[-1].y_mm, fused[-1].segment)
    assert "assignment" in row["debug"]


@pytest.mark.parametrize("axis,solo,expected", (
    (((128., 70.), (128., 170.)), False, True),
    (((131., 70.), (131., 170.)), False, True),
    (((131.01, 70.), (131.01, 170.)), False, False),
    (((134., 70.), (134., 170.)), True, True),
    (((134.01, 70.), (134.01, 170.)), True, False),
    (((128., 62.), (128., 170.)), False, True),
    (((128., 61.99), (128., 170.)), False, False),
    (((128., 70.), (128., 250.)), False, True),
    (((128., 70.), (128., 250.01)), False, False),
))
def test_pure_band_limits_and_orientation(axis, solo, expected):
    # R10: verankerte R9-Geometrie gilt für K mit ≥ 2 Sichten und sicherer Spitze;
    # die zweite Sicht (S15) ist für die S16-Prüfung ohne Einfluss.
    machine = Harness().worker._machine
    known_axis = ((128., 170.), (128., 70.))  # umgekehrte Enden
    known = M._KnownDart(0., 130., {"S16": known_axis, "S15": ((128., 70.), (48., 120.))}, {}, {}, {})
    obs = CameraObservation("S16", True, "ok", 200, axis[0], axis, None, None)
    before = dict(machine.__dict__)
    assert machine._band_explains(known, "S16", obs, solo) is expected
    assert machine.__dict__.keys() == before.keys()
    assert all(machine.__dict__[k] is v for k, v in before.items())


def test_length_scale_uses_booked_midpoint_and_never_extrapolated_tip(monkeypatch):
    machine = Harness().worker._machine
    known = M._KnownDart(0., 300., {"S16": ((128., 70.), (128., 170.))}, {}, {}, {})
    obs = CameraObservation("S16", True, "ok", 200, (128., 70.), ((128., 70.), (128., 170.)), None, None)
    centres = []
    def length(cal, centre, config):
        centres.append(tuple(centre))
        return 400.
    monkeypatch.setattr(M, "_dart_length_px", length, raising=False)
    machine._band_explains(known, "S16", obs, False)
    assert centres == [(128., 120.)]


def test_degenerate_and_missing_axes_are_not_independent():
    # R10 (Review 6 NIEDRIG 2): nicht berechenbares Band → erklärt (Sperre), nie Buchung.
    # Ohne gebuchte K-Sicht in der Kamera ist das Band nicht anwendbar (SPAET-Pfad).
    machine = Harness().worker._machine
    known = M._KnownDart(0., 130., {"S16": ((128., 70.), (128., 70.))}, {}, {}, {})
    obs = CameraObservation("S16", True, "ok", 200, (128., 70.), ((128., 70.), (128., 170.)), None, None)
    assert machine._band_explains(known, "S16", obs, False)
    assert machine._band_coordinates(known, "S16", obs) == {"error": "k_gerade_unbestimmt"}
    assert not machine._band_explains(known, "S15", obs, False)
    assert machine._band_coordinates(known, "S15", obs) is None
    assert machine._band_explains(known, "S16", replace(obs, axis_px=None), False)


@pytest.mark.parametrize("axis,tip_uncertain,two_views,expected", (
    # Einzelsicht-K: Vereinigung aus gebuchter (70..170) und neuer Achse ≤ L_max (180), beidseitig.
    (((128., 61.99), (128., 170.)), False, False, True),
    (((128., 20.), (128., 100.)), False, False, True),
    (((128., -10.), (128., 60.)), False, False, True),
    (((128., -10.01), (128., 60.)), False, False, False),
    (((128., 100.), (128., 250.)), False, False, True),
    (((128., 100.), (128., 250.01)), False, False, False),
    (((131.01, 20.), (131.01, 100.)), False, False, False),
    # Zwei Sichten, aber unsichere Spitze: ebenfalls nicht verankert.
    (((128., 20.), (128., 100.)), True, True, True),
    # Zwei Sichten, sichere Spitze: R9 verankert, vor der Spitze nicht erklärt.
    (((128., 20.), (128., 100.)), False, True, False),
))
def test_unanchored_band_for_single_view_or_uncertain_tip(axis, tip_uncertain, two_views, expected):
    machine = Harness().worker._machine
    axes = {"S16": ((128., 170.), (128., 70.))}
    if two_views:
        axes["S15"] = ((128., 70.), (48., 120.))
    known = M._KnownDart(0., 130., axes, {}, {}, {}, tip_uncertain=tip_uncertain)
    obs = CameraObservation("S16", True, "ok", 200, axis[0], axis, None, None)
    assert machine._band_explains(known, "S16", obs, False) is expected


@paths
@pytest.mark.parametrize("name,classes", (
    ("combo-late+widen-solo", {"SPAET", "BAND"}),
    ("complete-both-S15+S20", {"BAND"}),
    ("droop-3deg-S15", {"WACKELN"}),
    ("far-40mm-alle", {"UNABH"}),
))
def test_worker_diagnosis_contains_all_view_classes(monkeypatch, timed, name, classes):
    sp = next(s for s in safety_specs() + avail_specs() + droop_specs() if s["name"] == name)
    worker, machine = run_spec(monkeypatch, sp, timed, 7)
    if sp['expect'] == 1:
        row = next(r for r in reversed(worker.messages("board")) if r["evidence"] == "kamera_zuordnung_unklar")
        assignment = row["debug"]["assignment"]
        assert machine.state == "GESPERRT"
    else:
        assignment = worker.messages("dart")[-1]["debug"]["assignment"]
    assert {v["class"] for v in assignment["views"].values()} == classes
    for view in assignment["views"].values():
        assert view["comparisons"]
        for comparison in view["comparisons"]:
            assert {"known", "class", "across", "along"} <= comparison.keys()
            if comparison["class"] == "BAND":
                assert comparison["across"] is not None and len(comparison["along"]) == 2


def test_solo_none_uses_basic_band_and_review_width_is_independent():
    machine = Harness().worker._machine
    machine._config = replace(machine._config, assignment_band_solo_px=None)
    known = M._KnownDart(0., 130., {"S16": ((128., 70.), (128., 170.))}, {}, {}, {})
    axis = ((132., 70.), (132., 170.))
    obs = CameraObservation("S16", True, "ok", 200, axis[0], axis, None, None)
    assert not machine._band_explains(known, "S16", obs, True)
    assert machine._band_explains(known, "S16", obs, True, width=6.)
