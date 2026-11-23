"""P1.2b Objektveto: lehnt nur ab, gibt nie frei; Prüfraum ist das steckbare Board bis 170 mm."""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from calib_helpers import render_scene, tilted_homography, translation, write_board_json
from localdarts_vision.calibration import load_calibration, load_calibrations
from localdarts_vision.detection.object_veto import (
    VETO_MIN_COMPONENT_PX,
    VetoContext,
    check_camera,
    evaluate_object_veto,
    prepare_contexts,
)


def _to_px(h: np.ndarray, pts_mm) -> np.ndarray:
    pts = np.asarray(pts_mm, float).reshape(-1, 2)
    v = h @ np.vstack([pts.T, np.ones(len(pts))])
    return (v[:2] / v[2]).T


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    h = tilted_homography()
    cal = load_calibration(write_board_json(tmp_path_factory.mktemp("cal") / "board.json", h, "S20"))
    reference = render_scene(h, textured=True, with_background=True)
    return h, cal, reference, VetoContext(cal, reference)


def _shifted(h, dx=3.0, dy=-2.0, seed=3, sigma=3.0):
    frame = render_scene(translation(dx, dy) @ h, textured=True, with_background=True, bg_shift=(dx, dy))
    noise = np.random.default_rng(seed).normal(0, sigma, frame.shape)
    return np.clip(frame.astype(float) + noise, 0, 255).astype(np.uint8), translation(dx, dy) @ h


def _line(img, h, a_mm, b_mm, color=(20, 200, 240), width=4):
    a, b = _to_px(h, [a_mm, b_mm])
    cv2.line(img, tuple(np.round(a).astype(int)), tuple(np.round(b).astype(int)), color, width, cv2.LINE_AA)
    return img


def test_empty_board_with_small_shift_and_noise_is_ok(scene) -> None:
    h, _, _, ctx = scene
    frame, _ = _shifted(h)
    res = check_camera(ctx, frame)
    assert not res.veto and res.reason == "ok"
    assert res.zones["board"].l < VETO_MIN_COMPONENT_PX
    assert res.drift_px is not None and res.drift_px < 6


def test_global_colour_cast_is_ok(scene) -> None:
    h, _, _, ctx = scene
    frame, _ = _shifted(h)
    cast = frame.astype(float) * np.array([0.85, 1.05, 1.2]) + np.array([4.0, 0.0, 10.0])  # BGR, wärmer
    res = check_camera(ctx, np.clip(cast, 0, 255).astype(np.uint8))
    assert not res.veto, res
    assert res.color_bounds_ok


def test_dart_inside_board_is_vetoed(scene) -> None:
    h, _, _, ctx = scene
    frame, hf = _shifted(h)
    _line(frame, hf, (30.0, 60.0), (50.0, 110.0))
    res = check_camera(ctx, frame)
    assert res.veto and res.reason == "objekt_im_board"
    assert res.zones["board"].l >= VETO_MIN_COMPONENT_PX


def test_dart_in_double_ring_is_vetoed(scene) -> None:
    h, _, _, ctx = scene
    frame, hf = _shifted(h)
    _line(frame, hf, (0.0, 160.0), (0.0, 140.0), width=5)
    assert check_camera(ctx, frame).reason == "objekt_im_board"


def test_hand_over_board_is_vetoed(scene) -> None:
    h, _, _, ctx = scene
    frame, hf = _shifted(h)
    poly = np.round(_to_px(hf, [(-60, -20), (40, -40), (120, -150), (-10, -190), (-90, -120)])).astype(np.int32)
    cv2.fillPoly(frame, [poly], (120, 150, 215))  # hautfarben (BGR)
    res = check_camera(ctx, frame)
    assert res.veto and res.reason in ("objekt_im_board", "farbmodell_unplausibel")


def test_object_only_outside_170mm_does_not_decide(scene) -> None:
    """Außerhalb des Prüfraums entscheidet allein der Nutzer; das Band ist nur Kennzahl."""
    h, _, _, ctx = scene
    frame, hf = _shifted(h)
    _line(frame, hf, (0.0, -185.0), (0.0, -215.0), width=6)
    res = check_camera(ctx, frame)
    assert not res.veto
    assert res.zones["ring170_230"].l >= VETO_MIN_COMPONENT_PX


def test_missing_frame_and_failed_registration_veto(scene) -> None:
    _, _, _, ctx = scene
    assert check_camera(ctx, None).reason == "bild_fehlt"
    blank = np.full((720, 1280, 3), 90, np.uint8)
    res = check_camera(ctx, blank)
    assert res.veto and res.reason == "registrierung_fehlgeschlagen"


def test_implausible_colour_model_vetoes(scene) -> None:
    h, _, _, ctx = scene
    frame, _ = _shifted(h)
    dark = np.clip(frame.astype(float) * np.array([0.35, 1.0, 1.0]), 0, 255).astype(np.uint8)
    res = check_camera(ctx, dark)
    assert res.veto and res.reason == "farbmodell_unplausibel"


def test_one_contradicting_camera_vetoes_all(scene, tmp_path) -> None:
    h, cal, reference, ctx = scene
    cal2 = load_calibration(write_board_json(tmp_path / "S15" / "board.json", h, "S15"))
    contexts = {"S20": ctx, "S15": VetoContext(cal2, reference)}
    empty, _ = _shifted(h)
    dart, hf = _shifted(h, seed=5)
    _line(dart, hf, (-40.0, -20.0), (-90.0, -60.0))
    assert evaluate_object_veto({"S20": empty, "S15": empty.copy()}, contexts).decision == "ok"
    res = evaluate_object_veto({"S20": empty, "S15": dart}, contexts)
    assert res.decision == "veto" and res.vetoed_cameras == ["S15"]
    assert evaluate_object_veto({"S20": empty}, contexts).decision == "veto"  # fehlende Kamera
    assert evaluate_object_veto({}, {}).decision == "veto"


# --- reale Fälle (Live-Test 1, 21.11.2026), nur lesend ---------------------------------------------------------
RUN = "2026-11-21T173819-673872Z-9df2c982b8a3493b9f5c6859e18c001d"
REAL = {
    "farbstich_capture2": ("binding-1-seq-2", "before", "ok"),
    "leer_capture56": ("binding-13-seq-56", "after", "ok"),
    "hand_capture52": ("binding-12-seq-52", "after", "veto"),
    "dart_capture5": ("binding-2-seq-5", "after", "veto"),
}


@pytest.fixture(scope="module")
def real_contexts():
    test_data = os.environ.get("LOCALDARTS_TEST_DATA")
    live = os.environ.get("LOCALDARTS_LIVE501_DATA")
    if not test_data or not live:
        pytest.skip("LOCALDARTS_TEST_DATA/LOCALDARTS_LIVE501_DATA nicht gesetzt")
    cal_dir = Path(test_data) / "kalibrierung" / "2026-11-06_abend"
    captures = Path(live) / "captures" / RUN
    if not cal_dir.is_dir() or not captures.is_dir():
        pytest.skip("Kalibrierung 2026-11-06_abend oder Live-Captures 21.11. fehlen")
    cals = load_calibrations(cal_dir)
    refs = {cid: cv2.imread(str(cal_dir / cid / "board_reference.png"), cv2.IMREAD_COLOR) for cid in cals}
    return prepare_contexts(cals, refs), captures


@pytest.mark.replay
@pytest.mark.parametrize("name", sorted(REAL))
def test_real_cases(real_contexts, name) -> None:
    contexts, captures = real_contexts
    folder, phase, expected = REAL[name]
    frames = {cid: cv2.imread(str(captures / folder / f"{phase}-{cid}.png"), cv2.IMREAD_COLOR) for cid in contexts}
    res = evaluate_object_veto(frames, contexts)
    assert res.decision == expected, {k: (v.reason, v.zones.get("board")) for k, v in res.cameras.items()}
    if expected == "ok":  # Abstand zur Schwelle, nicht nur knapp darunter
        assert max(c.zones["board"].l for c in res.cameras.values()) * 5 < VETO_MIN_COMPONENT_PX
