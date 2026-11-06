"""PK-10b RED-Vertrag; ausschließlich synthetische Tests, kein Kamerazugriff.

Verbindlich: docs/schnittstellen/PK-10-linsenmodell.md und der konkrete Vorschlag
in docs/m3/PK-10-linsenmodell-analyse.md. Orakel/Renderer benutzen keine Produkt-
Projektion. Die Rasterbilder erben die PK-04-Ringkonvention aus calib_helpers.

Präzisierungen der noch nicht vorhandenen Python-Schnittstelle für die Umsetzung:
* model.save_calibration(path, calibration, *, fit=None): Schema 2 bei projection;
  fit ist ein JSON-kompatibles Provenienz-Dict und wird unverändert gespeichert.
* fit.fit_projection(images, start, geometry, *, max_start_shift_mm=10.0,
  min_sectors=14): images ist eine Sequenz von BGR-uint8-Arrays; keine Dateipfade.
* fit.FitStatus.ANGENOMMEN / ABGELEHNT; FitResult hat status, calibration
  (CameraCalibration bei Annahme, None bei Ablehnung), details (str), report (dict).
* report['cross_validation'] hat folds: Liste von fünf Dicts mit held_out_sectors
  (Indizes 0..19), rms_mm und homography_rms_mm (unverändertes start.homography,
  beide auf denselben Testkanten; kein neu gefitteter H-Vergleich).
  report enthält image_hashes, parameters, geometry; keine Treffergüte.
* SessionCalibration trägt to_image/to_board/mm_per_px mit derselben Semantik.
* CLI-Artefakte direkt im --out: board.json, baseline.json, board_reference.png,
  overlay.png, fit-report.json. Verweigerung liefert einen Exitcode != 0.

Diese Namen/Reportstruktur sind Testpräzisierungen, keine bereits dokumentierte
API. Die Schnittstelle legt weder Fit-Toleranzen noch die exakte Außendomäne fest.
Hier: weit außerhalb des Bildes -> CalibrationError; keine Grenzpixelpolitik.
"""
from __future__ import annotations

import copy
import importlib
import json
import math
import os
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pytest

from calib_helpers import IMAGE_SIZE, TEX_MATRIX, board_texture, tilted_homography, translation, write_board_json
from localdarts_vision.calibration import (
    BoardGeometry, CalibrationError, CalibrationStatus, DriftConfig, compensate,
    load_baseline, load_calibration, make_baseline, measure_geometry, save_baseline,
    validate_orientation,
)
from localdarts_vision.calibration.geometry import baseline_matches
from localdarts_vision.detection import fuse, observe_camera

CENTER = np.array([640.0, 360.0])
SCALE = 640.0
KNOWN_K1 = 0.12  # Größenordnung der PK-10a-Fits bei derselben Normierung.
ROUNDTRIP_MM = 1e-7  # Kontrollnumerik aus PK-10a, keine reale Genauigkeitszusage.
FORWARD_PX = 1e-9
JACOBIAN_REL = 2e-7  # zentrale Differenzen, Schritt 1e-3 mm, float64.
RASTER_GEOMETRY_MM = 0.75  # < 1,5-mm-Baseline-Grenze; etwa ein Rasterpixel.
SESSION_PX = 1.0  # PK-04: unabhängige SIFT-Kontrollpunkte innerhalb eines Pixels.
FIT_MAX_ERROR_MM = 1.0  # Rasterfit: unter 1,5-mm-Driftgrenze, keine 1e-5-Fitbehauptung.
FIT_K1_ABS = 0.03  # Raster-/Kantenkonvention statt exakter Punktkorrespondenzen.
MAX_START_SHIFT_MM = 10.0  # explizite Testkonfiguration, kein produktiver Defaultbeweis.
MIN_SECTORS = 14  # PK-04: mindestens 14/20 geometrisch auswertbare Sektoren.
DETECTION_TIP_PX = 5.0  # unveränderte Silhouetten-Toleranz aus test_detection_camera.


def _project(h, points):
    points = np.asarray(points, dtype=float).reshape(-1, 2)
    homogeneous = np.column_stack((points, np.ones(len(points)))) @ np.asarray(h).T
    return homogeneous[:, :2] / homogeneous[:, 2:3]


def _distort(points, k1=KNOWN_K1, k2=0.0, center=CENTER, scale=SCALE):
    v = np.asarray(points, dtype=float) - center
    r2 = np.sum(v * v, axis=-1, keepdims=True) / scale**2
    return center + v * (1 + k1 * r2 + k2 * r2**2)


def _undistort(points, k1=KNOWN_K1):
    """Unabhängiges Orakel: skalare monotone Radiusgleichung per Bisektion."""
    v = np.asarray(points, dtype=float) - CENTER
    radius = np.linalg.norm(v, axis=-1, keepdims=True)
    lo, hi = np.zeros_like(radius), radius.copy()
    for _ in range(48):
        mid = (lo + hi) / 2
        below = mid * (1 + k1 * (mid / SCALE)**2) < radius
        lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
    factor = np.divide((lo + hi) / 2, radius, out=np.ones_like(radius), where=radius > 0)
    return CENTER + factor * v


def _truth(h, points, k1=KNOWN_K1):
    return _distort(_project(h, points), k1)


def _support():
    # Unabhängige Kontrollpunkte zwischen den Messradien und Sektormitten.
    angles = np.deg2rad(np.arange(0.0, 360.0, 7.0) + 2.3)
    return np.vstack(([[0.0, 0.0]], *[
        np.column_stack((r * np.sin(angles), r * np.cos(angles)))
        for r in (35.0, 80.0, 125.0, 168.0)
    ]))


def _payload(h=None, k1=KNOWN_K1):
    h = tilted_homography() if h is None else np.asarray(h)
    return {
        'schema_version': 2, 'camera_id': 'S15', 'image_size': list(IMAGE_SIZE),
        'created_at': '2026-11-05T12:00:00+00:00', 'rms_px': 0.0,
        'undistorted': False, 'points': {'bull': [640.0, 360.0]},
        # Absichtlich andere Legacy-Näherung: direkte H-Verwendung muss auffallen.
        'homography': (translation(-9.0, 6.0) @ h).tolist(),
        'projection': {
            'model': 'homography_radial_v1', 'homography_undistorted': h.tolist(),
            'center_px': CENTER.tolist(), 'scale_px': SCALE, 'k1': k1, 'k2': 0.0,
        },
    }


def _load(tmp_path, data=None, name='board.json'):
    path = tmp_path / name
    path.write_text(json.dumps(_payload() if data is None else data), encoding='utf-8')
    return load_calibration(path)


@lru_cache(maxsize=1)
def _raw_to_undistorted_map():
    x, y = np.meshgrid(np.arange(IMAGE_SIZE[0]), np.arange(IMAGE_SIZE[1]))
    return _undistort(np.stack((x, y), axis=-1))


def _render(h=None, *, textured=False, visible_sectors=None):
    h = tilted_homography() if h is None else h
    uv = _raw_to_undistorted_map()
    mm = _project(np.linalg.inv(h), uv.reshape(-1, 2))
    tex_px = _project(TEX_MATRIX, mm).reshape(*uv.shape)
    image = cv2.remap(board_texture(textured=textured), tex_px[..., 0].astype('float32'),
                      tex_px[..., 1].astype('float32'), cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_CONSTANT, borderValue=(60, 60, 60))
    if visible_sectors is not None:
        angle = np.degrees(np.arctan2(mm[:, 0], mm[:, 1])) % 360
        sector = np.floor(((angle + 9) % 360) / 18).astype(int).reshape(image.shape[:2])
        image[~np.isin(sector, visible_sectors)] = (60, 60, 60)
    return image


def _fit(images, start, **kwargs):
    # Import im Test: fehlendes Modul erzeugt einzelne REDs, keinen Collection-Abbruch.
    module = importlib.import_module('localdarts_vision.calibration.fit')
    return module.fit_projection(images, start, BoardGeometry(),
                                 max_start_shift_mm=MAX_START_SHIFT_MM,
                                 min_sectors=MIN_SECTORS, **kwargs)


def _accepted(result):
    module = importlib.import_module('localdarts_vision.calibration.fit')
    assert result.status is module.FitStatus.ANGENOMMEN, result.details
    assert result.calibration is not None
    return result.calibration


@pytest.fixture(autouse=True)
def _deterministic_opencv():
    previous = cv2.getNumThreads()
    cv2.setNumThreads(1)
    cv2.setRNGSeed(10)
    yield
    cv2.setNumThreads(previous)


@pytest.mark.parametrize('k1', [0.0, 0.08, KNOWN_K1, -0.05])
def test_forward_and_roundtrip_over_board(tmp_path, k1):
    cal = _load(tmp_path, _payload(k1=k1))
    points = _support()
    pixels = cal.to_image(points)
    assert pixels.shape == points.shape
    assert np.isfinite(pixels).all()
    assert ((pixels >= 0) & (pixels < IMAGE_SIZE)).all()
    np.testing.assert_allclose(pixels, _truth(tilted_homography(), points, k1), atol=FORWARD_PX, rtol=0)
    np.testing.assert_allclose(cal.to_board(pixels), points, atol=ROUNDTRIP_MM, rtol=0)


def test_inverse_on_image_corners_and_center(tmp_path):
    cal = _load(tmp_path)
    pixels = np.array([[0, 0], [1279, 0], [0, 719], [1279, 719], CENTER])
    expected = _project(np.linalg.inv(tilted_homography()), _undistort(pixels))
    np.testing.assert_allclose(cal.to_board(pixels), expected, atol=ROUNDTRIP_MM, rtol=0)
    np.testing.assert_allclose(cal.to_image(expected), pixels, atol=ROUNDTRIP_MM, rtol=0)


@pytest.mark.parametrize('point', [[1e12, 1e12], [-1e12, 0]])
def test_inverse_rejects_points_far_outside_image(tmp_path, point):
    with pytest.raises(CalibrationError):
        _load(tmp_path).to_board([point])


def test_nonmonotonic_k1_is_rejected(tmp_path):
    # d(rd)/d(ru) = 1 + 3*k1*(ru/s)^2; k1=-2 faltet schon im Bild.
    with pytest.raises(CalibrationError):
        _load(tmp_path, _payload(k1=-2.0)).to_board([[1100, 650]])


@pytest.mark.parametrize('method', ['to_image', 'to_board', 'mm_per_px'])
@pytest.mark.parametrize('bad', [float('nan'), float('inf'), -float('inf')])
def test_nonfinite_input_points_raise(tmp_path, method, bad):
    cal = _load(tmp_path)
    with pytest.raises(CalibrationError):
        getattr(cal, method)([bad, 0.0] if method == 'mm_per_px' else [[bad, 0.0]])


@pytest.mark.parametrize('point', [[0, 0], [130, 60], [-120, -100]])
def test_mm_per_px_uses_full_numerical_jacobian(tmp_path, point):
    cal = _load(tmp_path)
    p = np.asarray(point, float)
    eps = 1e-3
    jac = np.column_stack([
        (_truth(tilted_homography(), [p + d])[0] - _truth(tilted_homography(), [p - d])[0]) / (2 * eps)
        for d in np.eye(2) * eps
    ])
    expected = 1 / math.sqrt(abs(np.linalg.det(jac)))
    assert cal.mm_per_px(p) == pytest.approx(expected, rel=JACOBIAN_REL)


def test_legacy_file_is_bit_identical_to_previous_math(tmp_path):
    h = tilted_homography()
    cal = load_calibration(write_board_json(tmp_path / 'old.json', h))
    points = _support()
    # Dieselbe Operationsreihenfolge wie model.py vor PK-10, keine allclose-Abschwächung.
    def old_project(matrix, pts):
        v = matrix @ np.vstack([pts.T, np.ones(len(pts))])
        return (v[:2] / v[2]).T
    pixels = old_project(h, points)
    assert cal.to_image(points).tobytes() == pixels.tobytes()
    assert cal.to_board(pixels).tobytes() == old_project(np.linalg.inv(h), pixels).tobytes()
    for p in points[::17]:
        v = h @ np.array([*p, 1.0])
        x, y = v[:2] / v[2]
        jac = np.array([[h[0, 0] - x*h[2, 0], h[0, 1] - x*h[2, 1]],
                        [h[1, 0] - y*h[2, 0], h[1, 1] - y*h[2, 1]]]) / v[2]
        assert cal.mm_per_px(p) == 1.0 / math.sqrt(abs(float(np.linalg.det(jac))))


def test_schema2_save_and_reload_preserves_model_and_provenance(tmp_path):
    model = importlib.import_module('localdarts_vision.calibration.model')
    data = _payload()
    cal = _load(tmp_path, data)
    fit = {'image_hashes': ['a' * 64], 'parameters': {'k2': 0.0},
           'geometry': {'convention': 'ring_midlines'},
           'cross_validation': {'rms_mm': 0.4}}
    out = tmp_path / 'saved.json'
    model.save_calibration(out, cal, fit=fit)
    saved = json.loads(out.read_text(encoding='utf-8'))
    assert saved['schema_version'] == 2
    assert saved['projection'] == data['projection']
    assert saved['homography'] == data['homography']
    assert saved['fit'] == fit
    assert saved['undistorted'] is False
    for field in ('camera_id', 'image_size', 'created_at', 'points'):
        assert saved[field] == data[field]
    again = load_calibration(out)
    np.testing.assert_array_equal(again.to_image(_support()), cal.to_image(_support()))


@pytest.mark.parametrize('field', list(_payload()['projection']))
def test_projection_missing_required_fields_rejected(tmp_path, field):
    data = _payload()
    del data['projection'][field]
    with pytest.raises(CalibrationError):
        _load(tmp_path, data)


def test_unknown_projection_model_is_never_silently_ignored(tmp_path):
    data = _payload()
    data['projection']['model'] = 'future_unknown_model'
    with pytest.raises(CalibrationError):
        _load(tmp_path, data)


@pytest.mark.parametrize('field', ['k1', 'k2', 'scale_px', 'center_px', 'homography_undistorted'])
@pytest.mark.parametrize('bad', [float('nan'), float('inf'), -float('inf')])
def test_nonfinite_projection_fields_rejected(tmp_path, field, bad):
    data = _payload()
    value = data['projection'][field]
    if field == 'center_px':
        value[0] = bad
    elif field == 'homography_undistorted':
        value[0][0] = bad
    else:
        data['projection'][field] = bad
    with pytest.raises(CalibrationError):
        _load(tmp_path, data)


@pytest.mark.parametrize('field,value', [
    ('scale_px', 0), ('scale_px', -1), ('center_px', [640]),
    ('homography_undistorted', [[1, 0], [0, 1]]),
    ('homography_undistorted', [[0, 0, 0], [0, 0, 0], [0, 0, 1]]),
])
def test_invalid_projection_domain_and_matrix_rejected(tmp_path, field, value):
    data = _payload()
    data['projection'][field] = value
    with pytest.raises(CalibrationError):
        _load(tmp_path, data)


def test_validate_and_measure_geometry_use_projection(tmp_path):
    cal = _load(tmp_path)
    frame = _render()
    measurement = measure_geometry(cal, frame)
    assert measurement.sectors_used >= MIN_SECTORS
    assert measurement.geometry_error_mm is not None
    assert measurement.geometry_error_mm < RASTER_GEOMETRY_MM
    result = validate_orientation(cal, frame)
    assert result.status is CalibrationStatus.GUELTIG, result.details
    assert result.geometry_error_mm == pytest.approx(measurement.geometry_error_mm)


@pytest.mark.parametrize('field', ['k1', 'k2', 'center_px', 'scale_px', 'homography_undistorted', 'image_size', 'remove'])
def test_baseline_is_bound_to_every_projection_parameter(tmp_path, field):
    data = _payload()
    cal = _load(tmp_path, data)
    frame = _render()
    baseline = make_baseline(cal, frame)
    path = tmp_path / 'baseline.json'
    save_baseline(path, baseline)
    baseline = load_baseline(path)
    assert baseline_matches(baseline, cal)
    own = validate_orientation(cal, frame, baseline=baseline)
    assert own.status is CalibrationStatus.GUELTIG, own.details
    assert own.baseline_used
    changed = copy.deepcopy(data)
    if field == 'remove':
        del changed['projection']
    elif field == 'image_size':
        changed[field][0] += 1
    elif field == 'center_px':
        changed['projection'][field][0] += 0.5
    elif field == 'homography_undistorted':
        changed['projection'][field][0][2] += 0.5
    else:
        changed['projection'][field] += 0.001
    other = _load(tmp_path, changed, 'changed.json')
    assert not baseline_matches(baseline, other)
    assert validate_orientation(other, frame, baseline=baseline).status is CalibrationStatus.UNGUELTIG


def test_legacy_baseline_binding_survives_roundtrip(tmp_path):
    from calib_helpers import render_scene
    cal = load_calibration(write_board_json(tmp_path / 'old.json', tilted_homography()))
    frame = render_scene(tilted_homography())
    baseline = make_baseline(cal, frame)
    save_baseline(tmp_path / 'baseline.json', baseline)
    loaded = load_baseline(tmp_path / 'baseline.json')
    assert loaded == baseline
    assert baseline_matches(loaded, cal)
    assert validate_orientation(cal, frame, baseline=loaded).status is CalibrationStatus.GUELTIG


def test_compensate_undistorted_shift_and_session_methods(tmp_path):
    cal = _load(tmp_path)
    before_file = Path(cal.source).read_bytes()
    h = tilted_homography()
    correction = translation(7.0, -5.0)
    session = compensate(cal, _render(h, textured=True), _render(correction @ h, textured=True),
                         DriftConfig(max_drift_px=12.0))
    points = _support()
    expected = _truth(correction @ h, points)
    errors = np.linalg.norm(session.to_image(points) - expected, axis=1)
    assert errors.max() <= SESSION_PX
    np.testing.assert_allclose(session.to_board(session.to_image(points)), points, atol=ROUNDTRIP_MM, rtol=0)
    mm_error = np.linalg.norm(session.to_board(expected) - points, axis=1)
    assert mm_error.max() < SESSION_PX * max(session.mm_per_px(p) for p in points)
    expected_drift = np.linalg.norm(expected - _truth(h, points), axis=1).max()
    assert session.drift_px == pytest.approx(expected_drift, abs=SESSION_PX)
    assert session.base is cal
    assert Path(cal.source).read_bytes() == before_file
    # Der Jacobian muss ebenfalls die Session-Korrektur und Radialabbildung tragen.
    p, eps = np.array([130., 60.]), 1e-3
    jac = np.column_stack([(session.to_image([p+d])[0] - session.to_image([p-d])[0])/(2*eps)
                           for d in np.eye(2)*eps])
    assert session.mm_per_px(p) == pytest.approx(1/math.sqrt(abs(np.linalg.det(jac))), rel=JACOBIAN_REL)


def test_observe_camera_and_fuse_on_distorted_images(tmp_path):
    from detect_helpers import DartSpec, make_rig, render_view
    spec = DartSpec(0.0, 130.0, tilt_deg=20.0, azimuth_deg=180.0)
    uv = _raw_to_undistorted_map().astype('float32')
    observations, bounds = [], []
    for cid, cam in make_rig().items():
        data = _payload(cam.homography)
        data['camera_id'] = cid
        cal = _load(tmp_path, data, f'{cid}.json')
        def warp(image):
            return cv2.remap(image, uv[..., 0], uv[..., 1], cv2.INTER_LINEAR)
        observation = observe_camera(warp(render_view(cam)), warp(render_view(cam, [spec])), cal)
        assert observation.found, (cid, observation.reason)
        truth_px = _truth(cam.homography, [[spec.x, spec.y]])[0]
        assert math.dist(observation.tip_px, truth_px) <= DETECTION_TIP_PX
        expected_mm = _project(np.linalg.inv(cam.homography), _undistort([observation.tip_px]))[0]
        np.testing.assert_allclose(observation.tip_mm, expected_mm, atol=ROUNDTRIP_MM, rtol=0)
        expected_axis = _project(np.linalg.inv(cam.homography), _undistort(observation.axis_px))
        np.testing.assert_allclose(observation.axis_mm, expected_axis, atol=ROUNDTRIP_MM, rtol=0)
        offsets = DETECTION_TIP_PX * np.column_stack((np.sin(np.arange(360)*np.pi/180),
                                                     np.cos(np.arange(360)*np.pi/180)))
        edge_mm = _project(np.linalg.inv(cam.homography), _undistort(truth_px + offsets))
        bounds.append(np.linalg.norm(edge_mm - [spec.x, spec.y], axis=1).max())
        observations.append(observation)
    result = fuse(observations)
    assert result.x_mm is not None and result.y_mm is not None
    assert math.dist((result.x_mm, result.y_mm), (spec.x, spec.y)) <= max(bounds)
    assert result.segment == 'S20'


def _assert_cv(report):
    for key in ('image_hashes', 'parameters', 'geometry'):
        assert report[key]
    folds = report['cross_validation']['folds']
    assert len(folds) == 5
    held_out = []
    for fold in folds:
        sectors = fold['held_out_sectors']
        assert len(sectors) == 4 and len(set(sectors)) == 4
        ordered = sorted(sectors)
        assert sum((ordered[(i+1) % 4] - ordered[i]) % 20 == 1 for i in range(4)) == 3
        held_out.extend(sectors)
        for key in ('rms_mm', 'homography_rms_mm'):
            assert math.isfinite(fold[key]) and fold[key] >= 0
    assert sorted(held_out) == list(range(20))
    return folds


def test_fit_projection_recovers_known_mapping_and_k1(tmp_path):
    start = load_calibration(write_board_json(tmp_path / 'start.json', tilted_homography()))
    result = _fit([_render()], start)
    cal = _accepted(result)
    error = np.linalg.norm(cal.to_board(_truth(tilted_homography(), _support())) - _support(), axis=1)
    assert error.max() < FIT_MAX_ERROR_MM
    # Über den öffentlichen Writer prüfen, unabhängig vom internen projection-Typ.
    model = importlib.import_module('localdarts_vision.calibration.model')
    model.save_calibration(tmp_path / 'fit.json', cal, fit=result.report)
    data = json.loads((tmp_path / 'fit.json').read_text(encoding='utf-8'))
    assert data['projection']['k1'] == pytest.approx(KNOWN_K1, abs=FIT_K1_ABS)
    assert data['projection']['k2'] == 0.0
    assert data['projection']['center_px'] == CENTER.tolist()
    assert data['projection']['scale_px'] == SCALE
    folds = _assert_cv(result.report)
    assert np.mean([f['rms_mm'] for f in folds]) < FIT_MAX_ERROR_MM


@pytest.mark.parametrize('case', ['coverage', 'start_shift'])
def test_fit_projection_rejects_unsafe_inputs_with_reason(tmp_path, case):
    h = tilted_homography()
    if case == 'coverage':
        image = _render(visible_sectors=range(4))  # deutlich unter konfigurierten 14.
    else:
        # Modellverschiebung 3x über der expliziten Startgrenze, unter dem Suchfenster nicht verstecken.
        h = h @ translation(3 * MAX_START_SHIFT_MM, 0)
        image = _render(h)
    start = load_calibration(write_board_json(tmp_path / 'start.json', tilted_homography()))
    result = _fit([image], start)
    module = importlib.import_module('localdarts_vision.calibration.fit')
    assert result.status is module.FitStatus.ABGELEHNT
    assert result.calibration is None
    assert result.details.strip()
    words = ('sektor', 'sector', 'abdeckung', 'coverage') if case == 'coverage' else ('start', 'versatz', 'shift')
    assert any(word in result.details.casefold() for word in words), result.details


def _without_timestamps(value):
    if isinstance(value, dict):
        return {k: _without_timestamps(v) for k, v in value.items()
                if k not in {'created_at', 'measured_at', 'fitted_at', 'timestamp'}}
    if isinstance(value, list):
        return [_without_timestamps(v) for v in value]
    return value


def test_fit_projection_is_deterministic_and_order_independent(tmp_path):
    start = load_calibration(write_board_json(tmp_path / 'start.json', tilted_homography()))
    images = [_render(), _render(textured=True)]
    results = [_fit(images, start), _fit(images, start), _fit(images[::-1], start)]
    cals = [_accepted(r) for r in results]
    for cal, result in zip(cals[1:], results[1:]):
        np.testing.assert_array_equal(cal.to_image(_support()), cals[0].to_image(_support()))
        assert _without_timestamps(result.report) == _without_timestamps(results[0].report)


def _cli(args):
    from localdarts_vision.cli import main
    def forbidden_capture(*args, **kwargs):
        pytest.fail('calibrate-fit darf keine Kamera öffnen')
    try:
        return main(['calibrate-fit', *args], capture_factory=forbidden_capture)
    except SystemExit as exc:
        return exc.code


def _cli_input(tmp_path):
    images = tmp_path / 'images'
    images.mkdir()
    assert cv2.imwrite(str(images / 'a.png'), _render())
    assert cv2.imwrite(str(images / 'b.png'), _render(textured=True))
    start = write_board_json(tmp_path / 'start.json', tilted_homography(), 'S15')
    return images, start


def _cli_args(images, start, out):
    return ['--camera', 'S15', '--images', str(images), '--start', str(start), '--out', str(out)]


def test_calibrate_fit_writes_new_directory_and_loadable_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *a, **k: pytest.fail('kein Kamerazugriff'))
    images, start = _cli_input(tmp_path)
    original = {p: p.read_bytes() for p in [start, *images.iterdir()]}
    out = tmp_path / 'new-calibration'
    assert not out.exists()
    assert _cli(_cli_args(images, start, out)) == 0
    for name in ('board.json', 'baseline.json', 'board_reference.png', 'overlay.png', 'fit-report.json'):
        assert (out / name).is_file(), name
    cal = load_calibration(out / 'board.json')
    data = json.loads((out / 'board.json').read_text(encoding='utf-8'))
    assert data['schema_version'] == 2 and data['projection']['model'] == 'homography_radial_v1'
    assert cal.camera_id == 'S15'
    report = json.loads((out / 'fit-report.json').read_text(encoding='utf-8'))
    _assert_cv(report)
    assert data['fit'] == report
    assert baseline_matches(load_baseline(out / 'baseline.json'), cal)
    reference = cv2.imread(str(out / 'board_reference.png'))
    overlay = cv2.imread(str(out / 'overlay.png'))
    assert reference is not None and overlay is not None
    assert reference.shape == overlay.shape == (720, 1280, 3)
    assert np.count_nonzero(reference != overlay) > 0
    assert validate_orientation(cal, reference, baseline=load_baseline(out / 'baseline.json')).status is CalibrationStatus.GUELTIG
    assert all(p.read_bytes() == content for p, content in original.items())


def test_calibrate_fit_refuses_overwriting_and_preserves_every_byte(tmp_path, capsys):
    images, start = _cli_input(tmp_path)
    out = tmp_path / 'existing'
    out.mkdir()
    (out / 'board.json').write_bytes(b'PROTECTED EXISTING CALIBRATION')
    (out / 'overlay.png').write_bytes(b'PROTECTED OVERLAY')
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    assert _cli(_cli_args(images, start, out)) != 0
    captured = capsys.readouterr()
    assert 'board.json' in captured.out + captured.err
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


def test_calibrate_fit_file_order_does_not_change_outputs(tmp_path):
    images, start = _cli_input(tmp_path)
    out1, out2 = tmp_path / 'out1', tmp_path / 'out2'
    assert _cli(_cli_args(images, start, out1)) == 0
    # Gleiche Bildnamen und -bytes, aber umgekehrte Verzeichnis-/Erstellreihenfolge.
    reversed_images = tmp_path / 'reversed-images'
    reversed_images.mkdir()
    for path in sorted(images.iterdir(), reverse=True):
        (reversed_images / path.name).write_bytes(path.read_bytes())
    assert _cli(_cli_args(reversed_images, start, out2)) == 0
    for name in ('board.json', 'baseline.json', 'fit-report.json'):
        a = json.loads((out1 / name).read_text(encoding='utf-8'))
        b = json.loads((out2 / name).read_text(encoding='utf-8'))
        assert _without_timestamps(a) == _without_timestamps(b), name
    for name in ('overlay.png', 'board_reference.png'):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()


def test_calibrate_fit_rejected_coverage_never_writes_board(tmp_path, capsys):
    images = tmp_path / 'insufficient-images'
    images.mkdir()
    assert cv2.imwrite(str(images / 'partial.png'), _render(visible_sectors=range(4)))
    start = write_board_json(tmp_path / 'start.json', tilted_homography(), 'S15')
    out = tmp_path / 'rejected-fit'
    assert _cli(_cli_args(images, start, out)) != 0
    captured = capsys.readouterr()
    message = (captured.out + captured.err).casefold()
    assert any(word in message for word in ('sektor', 'sector', 'abdeckung', 'coverage'))
    assert not (out / 'board.json').exists()


@pytest.mark.replay
@pytest.mark.parametrize('device,camera', [(0, 'S16'), (1, 'S20'), (2, 'S15')])
def test_optional_real_fit_improves_spatial_cv_over_old_homography(tmp_path, device, camera):
    value = os.environ.get('LOCALDARTS_TEST_DATA')
    if not value:
        pytest.skip('LOCALDARTS_TEST_DATA nicht gesetzt')
    root = Path(value)
    start_path = root / 'oss_sandbox/dartscore_home/data/calibration' / camera / 'board.json'
    paths = sorted((root / 'start_2026-11-05/leerbilder').glob(f'd{device}_*.jpg'))
    if not start_path.is_file() or len(paths) < 19:
        pytest.skip(f'Kalibrierung oder 19 Leerbilder für {camera} fehlen unter {root}')
    start = load_calibration(start_path)
    original = start_path.read_bytes()
    # Wie PK-10a: 00/09/18; CV hält Sektoren samt Radien statt Wiederholbilder zurück.
    images = [cv2.imdecode(np.fromfile(str(paths[i]), np.uint8), cv2.IMREAD_COLOR) for i in (0, 9, 18)]
    assert all(image is not None for image in images)
    result = _fit(images, start)
    _accepted(result)
    folds = _assert_cv(result.report)
    radial = np.mean([f['rms_mm']**2 for f in folds])**0.5
    old = np.mean([f['homography_rms_mm']**2 for f in folds])**0.5
    assert radial < old, (camera, radial, old)
    assert start_path.read_bytes() == original
    # Dies vergleicht ausschließlich Geometriekanten; keine Labels/Trefferquote.
