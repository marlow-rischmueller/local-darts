"""PK-14 lage.py: Lagekorrektur je Szene oder Zustand, Fehlerpfade (echte Bilder, SIFT)."""
from __future__ import annotations

import math
from functools import lru_cache

import cv2
import numpy as np
import pytest

from calib_helpers import render_scene, tilted_homography, translation
from evaluation_fakes import (
    S20_POS,
    T20_POS,
    FakeLocator,
    Place,
    Scene,
    build_dataset,
    make_result,
    read_rows,
    register,
    run_cli,
)
from localdarts_vision.calibration import CameraCalibration
from localdarts_vision.calibration.session import SessionCalibration

SHAPE = (720, 1280)
EMPTY_SHIFT = (4.0, 0.0)
AFTER_SHIFT = (0.0, 6.0)


@lru_cache(maxsize=None)
def board_image(shift: tuple[float, float] | None) -> np.ndarray:
    """None: Referenz; sonst Scheibe und Hintergrund um `shift` Pixel verschoben."""
    h = tilted_homography()
    if shift is None:
        return render_scene(h, textured=True, with_background=True)
    return render_scene(translation(*shift) @ h, textured=True, with_background=True, bg_shift=shift)


def stamped(image: np.ndarray, marker: int, frame: int) -> np.ndarray:
    out = image.copy()
    out[0, 0, :] = marker
    out[0, 1, :] = frame
    return out


def shifted_images(role, scene, place, cam, frame):
    marker = {"empty": 250, "removed": 251, "before": 100 + (place.marker if place else 0),
              "after": place.marker if place else 0}[role]
    shift = {"empty": EMPTY_SHIFT, "removed": EMPTY_SHIFT, "before": EMPTY_SHIFT,
             "after": AFTER_SHIFT}[role]
    return stamped(board_image(shift), marker, frame)


def flat_images(role, scene, place, cam, frame):
    marker = {"empty": 250, "removed": 251, "before": 100 + (place.marker if place else 0),
              "after": place.marker if place else 0}[role]
    img = np.full((*SHAPE, 3), 100, np.uint8)
    img[0, 0, :] = marker
    img[0, 1, :] = frame
    return img


def dataset(tmp_path, images):
    scene = Scene("P01", [Place(1, S20_POS), Place(2, T20_POS)])
    references = {cam: board_image(None) for cam in ("S15", "S16", "S20")}
    return build_dataset(tmp_path, [scene], burst=1, images=images, references=references)


def fake():
    return FakeLocator({1: make_result("SICHER", "S20", *S20_POS), 2: make_result("SICHER", "T20", *T20_POS)})


@pytest.fixture
def sift_calls(monkeypatch):
    calls = []
    real = cv2.SIFT_create
    monkeypatch.setattr(cv2, "SIFT_create", lambda *a, **k: calls.append(1) or real(*a, **k))
    return calls


def test_keine_uses_the_dataset_calibration_and_never_compensates(tmp_path, monkeypatch, sift_calls):
    built = dataset(tmp_path, shifted_images)
    locator = fake()
    register(monkeypatch, locator)
    assert run_cli(built, tmp_path / "out", lage="keine") == 0
    assert sift_calls == []
    for data in locator.calls:
        assert all(type(c) is CameraCalibration for c in data.calibrations.values())
    for row in read_rows(tmp_path / "out"):
        assert not row.get("lage_fehler")


def test_szene_compensates_with_the_empty_image_once_per_scene_and_camera(tmp_path, monkeypatch, sift_calls):
    built = dataset(tmp_path, shifted_images)
    locator = fake()
    register(monkeypatch, locator)
    assert run_cli(built, tmp_path / "out", lage="szene") == 0
    assert len(sift_calls) == 3          # 3 Kameras, 2 Platzierungen derselben Szene: zwischengespeichert
    for data in locator.calls:
        assert set(data.calibrations) == {"S15", "S16", "S20"}
        for cal in data.calibrations.values():
            assert type(cal) is SessionCalibration
            assert cal.drift_px == pytest.approx(math.hypot(*EMPTY_SHIFT), abs=2.0)
    rows = read_rows(tmp_path / "out")
    assert len(rows) == 2
    for row in rows:
        assert not row.get("lage_fehler")
        assert set(row["drift_px"]) == {"S15", "S16", "S20"}
        assert all(v == pytest.approx(math.hypot(*EMPTY_SHIFT), abs=2.0) for v in row["drift_px"].values())
        assert row["lage_versatz_mm"]          # gegenueber `keine` an der bestaetigten Position


def test_zustand_uses_the_image_of_the_after_state_each_time(tmp_path, monkeypatch, sift_calls):
    built = dataset(tmp_path, shifted_images)
    locator = fake()
    register(monkeypatch, locator)
    assert run_cli(built, tmp_path / "out", lage="zustand") == 0
    assert len(sift_calls) == 6          # je Platzierung und Kamera
    for data in locator.calls:
        for cal in data.calibrations.values():
            # Gegenfall zu `szene`: gemessen wird die Bewegung des after-Bilds (0, 6), nicht die des leeren (4, 0).
            assert cal.drift_px == pytest.approx(math.hypot(*AFTER_SHIFT), abs=2.0)
            assert abs(cal.drift_px - math.hypot(*EMPTY_SHIFT)) > 1.0


def test_failed_compensation_falls_back_to_the_uncorrected_calibration(tmp_path, monkeypatch):
    built = dataset(tmp_path, flat_images)         # keine Merkmale: CalibrationError
    locator = fake()
    register(monkeypatch, locator)
    out = tmp_path / "out"
    assert run_cli(built, out, lage="szene") == 0
    rows = read_rows(out)
    assert len(rows) == 2                          # die Platzierungen werden trotzdem gerechnet
    for row in rows:
        assert row["lage_fehler"]
        assert row["outcome"] == "korrekt_sicher"
    for data in locator.calls:
        assert all(type(c) is CameraCalibration for c in data.calibrations.values())
    summary = (out / "summary.json").read_text(encoding="utf-8")
    assert "lage_fehler" in summary                 # getrennt gezaehlt


def test_one_failed_state_does_not_taint_the_others(tmp_path, monkeypatch):
    # `zustand`: nur das after-Bild der ersten Platzierung ist merkmalslos.
    def mixed(role, scene, place, cam, frame):
        if role == "after" and place.marker == 1:
            return flat_images(role, scene, place, cam, frame)
        return shifted_images(role, scene, place, cam, frame)

    built = dataset(tmp_path, mixed)
    locator = fake()
    register(monkeypatch, locator)
    assert run_cli(built, tmp_path / "out", lage="zustand") == 0
    first, second = read_rows(tmp_path / "out")
    assert first["lage_fehler"] and not second.get("lage_fehler")
    assert type(locator.calls[0].calibrations["S16"]) is CameraCalibration
    assert type(locator.calls[1].calibrations["S16"]) is SessionCalibration


def test_missing_reference_image_is_a_clear_abort_or_a_counted_lage_fehler(tmp_path, monkeypatch):
    built = dataset(tmp_path, shifted_images)
    for cam in ("S15", "S16", "S20"):
        (built.calib_dir / cam / "board_reference.png").unlink()
    locator = fake()
    register(monkeypatch, locator)
    code = run_cli(built, tmp_path / "out", lage="szene")
    if code == 0:
        assert all(r["lage_fehler"] for r in read_rows(tmp_path / "out"))
    else:
        assert locator.calls == []
