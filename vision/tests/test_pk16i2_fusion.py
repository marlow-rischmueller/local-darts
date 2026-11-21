"""PK-16i-2: unabhängige synthetische Messgeometrie, keine Echtdatenabstimmung."""
from dataclasses import replace
import itertools
import math

import numpy as np
import pytest

from localdarts_vision.detection import CameraObservation, DartQuality, DetectionConfig, fuse


def sight(cid, tip, angle, *, lateral=0., **flags):
    d = np.array([math.sin(math.radians(angle)), math.cos(math.radians(angle))])
    n = np.array([-d[1], d[0]])
    p = np.asarray(tip, float) + lateral * n
    far = p + 200 * d
    return CameraObservation(cid, True, "ok", 2000, tuple(p), (tuple(p), tuple(far)),
                             tuple(p), (tuple(p), tuple(far)),
                             axis_endpoint_error_mm=(3., 3.), elongation=15., **flags)


def xy(dart):
    return dart.x_mm, dart.y_mm


def test_review_extreme_finite_third_axis_budget_keeps_reference_and_doubt():
    # PK-16i-2 Review 1: Richtungen (1,0), (1/2,sqrt(3)/2), (0,1).
    observations = []
    for cid, tip, direction, budget, doubt in (
            ("S15", (0., 130.), (1., 0.), 3., False),
            ("S16", (0., 130.), (.5, math.sqrt(3) / 2), 3., True),
            ("S20", (0., 230.), (0., 1.), 1e200, True)):
        far = tuple(p + 200 * d for p, d in zip(tip, direction))
        axis = (tip, far)
        observations.append(CameraObservation(cid, True, "ok", 2000, tip, axis, tip, axis,
                                              axis_endpoint_error_mm=(budget, budget),
                                              texture_unknown=doubt))
    result = fuse(observations)
    assert xy(result) == pytest.approx((0., 130.), abs=1e-7)
    assert result.quality is DartQuality.UNSICHER
    assert result.reason == "endpunkt"
    assert result.observations == tuple(observations)


@pytest.mark.parametrize("pair", list(itertools.combinations(("S15", "S16", "S20"), 2)))
@pytest.mark.parametrize("angle", (20., 25., 35.))
def test_flat_intersection_is_bounded_by_good_tip_measurements(pair, angle):
    # Zwei fehlerhafte Achsen schneiden 15 mm zu weit außen; ihre gemessenen
    # Spitzen sind die Projektionen der wahren Lage und liegen <4.6 mm daneben.
    target, crossing = np.array([0., 130.]), np.array([0., 145.])
    observations = []
    for cid, a in zip(pair, (-angle / 2, angle / 2)):
        d = np.array([math.sin(math.radians(a)), math.cos(math.radians(a))])
        tip = crossing + d * ((target - crossing) @ d)
        observations.append(sight(cid, tip, a))
    result = fuse(observations)
    assert math.dist(xy(result), target) < 8., xy(result)
    assert result.quality is DartQuality.UNSICHER
    assert set(result.used_cameras) == set(pair)


@pytest.mark.parametrize("short", (0, 1, 2))
def test_short_tip_does_not_pull_correct_axes(short):
    q = np.array([0., 130.])
    observations = []
    for i, a in enumerate((0., 60., 120.)):
        o = sight(("S15", "S16", "S20")[i], q, a)
        if i == short:
            d = (np.array(o.axis_mm[1]) - q) / 200
            o = sight(o.camera_id, q + 100 * d, a)
        observations.append(o)
    result = fuse(observations)
    assert xy(result) == pytest.approx(q, abs=1e-7)
    assert result.quality is DartQuality.UNSICHER


def test_gross_wrong_view_is_excluded_and_explicitly_flagged():
    q = np.array([50., 185.])
    observations = [sight("S15", q, -30., texture_unknown=True, merged_components=3),
                    sight("S16", q, 40.),
                    sight("S20", (135., 150.), 45., ambiguous=True, tip_ambiguous=True)]
    result = fuse(observations)
    assert math.dist(xy(result), q) < 1e-6
    assert "S20" not in result.used_cameras
    assert result.quality is DartQuality.UNSICHER
    assert "sicht_widerspruch" in result.review_flags
    assert result.reason == "sicht_widerspruch"
    assert result.observations == tuple(observations)


def test_consistent_third_camera_contributes_to_uncertain_position():
    pair = [sight("S15", (-1., 130.), -40., texture_unknown=True),
            sight("S16", (1., 130.), 40., texture_unknown=True)]
    third = sight("S20", (0., 132.), 0.)
    result = fuse(pair + [third])
    assert set(result.used_cameras) == {"S15", "S16", "S20"}
    assert math.dist(xy(result), (0., 130.)) < 3.
    assert result.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("flag", ({"texture_unknown": True}, {"ambiguous": True},
                                 {"merged_components": 2}, {"grouping_limited": True}))
@pytest.mark.parametrize("idx", (0, 1, 2))
def test_any_camera_doubt_remains_a_quality_veto(flag, idx):
    observations = [sight(cid, (0., 130.), angle)
                    for cid, angle in zip(("S15", "S16", "S20"), (0., 60., 120.))]
    observations[idx] = replace(observations[idx], **flag)
    result = fuse(observations)
    assert result.quality is DartQuality.UNSICHER
    assert result.observations[idx] == observations[idx]


@pytest.mark.parametrize("flag", ({"texture_unknown": True}, {"ambiguous": True},
                                 {"merged_components": 2}, {"tip_ambiguous": True}))
def test_doubtful_tip_cannot_move_correct_intersection(flag):
    # Gut konditionierter Schnitt, dritte Spitze ist entlang ihrer Achse falsch.
    observations = [sight("S15", (0., 130.), -60.), sight("S16", (0., 130.), 60.),
                    sight("S20", (0., 165.), 0., **flag)]
    assert xy(fuse(observations)) == pytest.approx((0., 130.), abs=1e-7)


def test_outlier_tip_on_good_axis_does_not_move_intersection():
    observations = [sight("S15", (0., 130.), -60.), sight("S16", (0., 130.), 60.),
                    sight("S20", (0., 220.), 0.)]
    assert xy(fuse(observations)) == pytest.approx((0., 130.), abs=1e-7)


def test_implausible_intersection_stays_provisional_with_explicit_flag():
    observations = [sight("S15", (0., 1800.), -10., texture_unknown=True),
                    sight("S16", (0., 1800.), 10., texture_unknown=True)]
    result = fuse(observations)
    assert result.x_mm is not None
    assert result.quality is DartQuality.UNSICHER
    assert "lage_unplausibel" in result.review_flags
    assert result.reason == "lage_unplausibel"


@pytest.mark.parametrize("cid", ("S15", "S16", "S20"))
def test_single_doubtful_camera_is_explicitly_reviewable(cid):
    result = fuse([sight(cid, (125., 210.), 90., texture_unknown=True)])
    assert result.quality is DartQuality.UNSICHER
    assert result.reason == "einzelsicht_zweifel"
    assert "einzelsicht_zweifel" in result.review_flags


def test_safe_results_keep_legacy_position_and_no_new_safe_path():
    legacy = DetectionConfig(position_method="end_supported")
    for shift in (0., 1., 3., 10., 45., 100.):
        obs = [sight("S15", (0., 130.), -60.), sight("S16", (0., 130.), 60.),
               sight("S20", (0., 130.), 0., lateral=shift)]
        old, new = fuse(obs, legacy), fuse(obs)
        if new.quality is DartQuality.SICHER:
            assert old.quality is DartQuality.SICHER
            assert xy(new) == xy(old)


def test_measurement_solution_is_order_independent():
    obs = [sight("S15", (1., 130.), -12., texture_unknown=True),
           sight("S16", (-1., 130.), 12.), sight("S20", (0., 131.), 0.)]
    result = fuse(obs)
    for perm in itertools.permutations(obs):
        other = fuse(perm)
        assert xy(other) == pytest.approx(xy(result), abs=1e-9)
        assert other.used_cameras == result.used_cameras
        assert other.quality is result.quality


def test_foreshortened_pixel_scale_reduces_longitudinal_tip_weight():
    obs = [sight("S15", (-3., 130.), -12.), sight("S20", (3., 130.), 12.)]
    normal = fuse(obs)
    compressed = [replace(o, axis_px=(o.axis_px[0], tuple(
        np.array(o.axis_px[0]) + (np.array(o.axis_px[1]) - o.axis_px[0]) / 10))) for o in obs]
    weak = fuse(compressed)
    # Dieselben Boardmessungen, zehnfach schlechtere Längsauflösung im Bild.
    # Der Vorschlag muss näher am reinen Achsenschnitt liegen.
    crossing_y = 130. - 3. / math.tan(math.radians(12.))
    assert abs(weak.y_mm - crossing_y) < abs(normal.y_mm - crossing_y)


def test_doubt_on_rejected_camera_cannot_be_cleared_by_selection():
    clean = [sight("S15", (0., 130.), -60.), sight("S16", (0., 130.), 60.),
             sight("S20", (0., 130.), 0.)]
    failed = replace(sight("lost", (0., 130.), 0., merged_components=2), found=False,
                     tip_mm=None, axis_mm=None)
    assert fuse(clean).quality is DartQuality.SICHER
    assert fuse(clean + [failed]).quality is DartQuality.UNSICHER


def test_weighted_position_reports_its_own_propagated_error_budget():
    observations = [sight("S15", (-2., 130.), -12.), sight("S20", (2., 130.), 12.)]
    result = fuse(observations)
    assert result.position_uncertainty_mm is not None
    # Unabhängiges lineares Orakel: je Kamera Querbudget 3 mm und
    # Längsbudget 6 mm. Alle Ecken des begrenzten Messfehlerquaders.
    rows, budgets = [], []
    for o in observations:
        a, b = np.array(o.axis_mm)
        direction = (b-a)/np.linalg.norm(b-a)
        rows.extend(([-direction[1],direction[0]], direction))
        budgets.extend((3.,6.))
    design = np.array(rows)
    weights = np.diag(1/np.square(budgets))
    influence = np.linalg.inv(design.T @ weights @ design) @ design.T @ weights
    maximum = max(np.linalg.norm(influence @ (np.array(signs)*budgets))
                  for signs in itertools.product((-1.,1.),repeat=4))
    assert math.isfinite(result.position_uncertainty_mm)
    assert result.position_uncertainty_mm >= maximum - 1e-8


@pytest.mark.parametrize("angle", (20.,25.,35.))
@pytest.mark.parametrize("gap", (25.,40.))
@pytest.mark.parametrize("pair", list(itertools.combinations(("S15","S16","S20"),2)))
def test_flat_correct_intersection_is_not_pulled_by_isolated_short_tip(angle, gap, pair):
    q=np.array([0.,130.])
    a=sight(pair[0],q,-angle/2)
    direction=np.array([math.sin(math.radians(angle/2)),math.cos(math.radians(angle/2))])
    b=sight(pair[1],q+gap*direction,angle/2)
    # Die fehlerhafte Spitze kann quer noch ins breite geometrische Budget
    # passen. Die beiden Längsmessungen widersprechen einander trotzdem grob.
    result=fuse([a,b])
    assert xy(result)==pytest.approx(q,abs=1e-7)
    assert result.quality is DartQuality.UNSICHER


def test_gross_axis_residual_is_flagged_with_only_two_views_too():
    # Spitzen je 30 mm vom Schnitt: noch innerhalb des vorhandenen 40-mm-
    # Endbudgets, sodass tatsächlich der gewichtete Zweikamerapfad geprüft wird.
    observations=[replace(sight("S15",(70.,130.),90.),axis_endpoint_error_mm=(100.,100.)),
                  replace(sight("S20",(100.,160.),0.),axis_endpoint_error_mm=(100.,100.))]
    result=fuse(observations)
    assert result.axis_residual_mm>20.
    assert result.quality is DartQuality.UNSICHER
    assert "sicht_widerspruch" in result.review_flags


def test_isolated_tip_far_beyond_supported_cut_has_no_longitudinal_weight():
    q=np.array([0.,130.])
    d=np.array([math.sin(math.radians(4.5)),math.cos(math.radians(4.5))])
    observations=[sight("S15",q, -4.5, texture_unknown=True),
                  sight("S20",q+50*d,4.5)]
    # Flacher Blick: 50 mm entlang der Achse passen noch ins Querbudget.
    # Ohne zweite einige Spitze darf diese Fernmessung den guten Schnitt nicht ziehen.
    result=fuse(observations)
    assert xy(result)==pytest.approx(q,abs=1e-7)
    assert result.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("pair", list(itertools.combinations(("S15", "S16", "S20"), 2)))
@pytest.mark.parametrize("angle", (60., 90.))
@pytest.mark.parametrize("gap", (25., 30.))
def test_single_clean_tip_cannot_replace_consistent_pair_with_weak_third(pair, angle, gap):
    q = np.array([-120., -70.])
    spike = q + np.array([0., gap])
    remaining = next(cid for cid in ("S15", "S16", "S20") if cid not in pair)
    weak_direction = np.array([math.sin(math.radians(angle / 2)),
                               math.cos(math.radians(angle / 2))])
    observations = [sight(pair[0], q, angle, texture_unknown=True, merged_components=2),
                    sight(pair[1], spike, 0.),
                    replace(sight(remaining, spike + 100 * weak_direction, angle / 2,
                                  ambiguous=True, texture_unknown=True),
                            axis_endpoint_error_mm=(20., 20.))]
    # Unabhängige Wahrheit: die beiden präzisen, nicht strukturell mehrdeutigen
    # Geraden schneiden exakt Q. Nur die Längsmessung der zweiten ist falsch.
    result = fuse(observations)
    assert xy(result) == pytest.approx(q, abs=1e-7)
    assert set(result.used_cameras) == set(pair)
    assert result.quality is DartQuality.UNSICHER
    assert "sicht_widerspruch" in result.review_flags


@pytest.mark.parametrize("n", (2, 3))
@pytest.mark.parametrize("radius,offset", ((99.6, -8.), (107.2, 8.)))
@pytest.mark.parametrize("rotation", (0., 18., 36.))
def test_weaker_tip_measurement_does_not_move_axis_solution_across_ring(n, radius, offset, rotation):
    direction = np.array([math.sin(math.radians(rotation)), math.cos(math.radians(rotation))])
    q = radius * direction
    observations = [replace(sight("S15", q, rotation + 90., texture_unknown=True),
                            axis_endpoint_error_mm=(2., 2.)),
                    replace(sight("S20", q + offset * direction, rotation),
                            axis_endpoint_error_mm=(2., 2.))]
    if n == 3:
        observations.append(replace(sight("S16", q, rotation - 45., texture_unknown=True),
                                    axis_endpoint_error_mm=(2., 2.)))
    # Pixelmaßstab 1 mm/px, bestehendes Längsbudget mindestens 6 mm.
    # Unabhängige Normalenmatrix: Achsenschnitt radial höchstens 2 mm RSS,
    # mit drei Kameras sqrt(3) mm. Die gröbere Spitze darf ihn nicht ersetzen.
    normals = np.array([[-math.cos(math.radians(a)), math.sin(math.radians(a))]
                        for a in (rotation + 90., rotation, rotation - 45.)[:n]])
    covariance = np.linalg.inv(normals.T @ normals / 4.)
    assert direction @ covariance @ direction < 6. ** 2
    result = fuse(observations)
    reference = fuse(observations, DetectionConfig(position_method="end_supported"))
    assert xy(reference) == pytest.approx(q, abs=1e-7)
    assert xy(result) == pytest.approx(q, abs=1e-7)
    assert result.segment == reference.segment
    assert result.quality is DartQuality.UNSICHER


def test_numerically_singular_error_model_keeps_uncertain_axis_reference():
    observations = [replace(sight("S15", (0., 130.), 60., texture_unknown=True),
                            axis_endpoint_error_mm=(0., 0.)),
                    replace(sight("S20", (0., 130.), 0.),
                            axis_endpoint_error_mm=(1e12, 1e12))]
    result = fuse(observations)
    assert xy(result) == pytest.approx((0., 130.), abs=1e-7)
    assert result.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("n", (1, 2, 3))
def test_historical_observation_without_provenance_stays_uncertain(n):
    from dataclasses import asdict
    from types import SimpleNamespace
    observations = []
    for cid, angle in list(zip(("S15", "S16", "S20"), (0., 60., 120.)))[:n]:
        values = asdict(sight(cid, (0., 130.), angle))
        values.pop("merged_components")
        values.pop("grouping_limited")
        observations.append(SimpleNamespace(**values))
    result = fuse(observations)
    assert result.quality is DartQuality.UNSICHER
    assert xy(result) == pytest.approx((0., 130.), abs=1e-7)


@pytest.mark.parametrize("pair", list(itertools.combinations(("S15", "S16", "S20"), 2)))
def test_precise_consistent_third_axis_precedes_single_tip(pair):
    q = np.array([0., 130.])
    other = next(cid for cid in ("S15", "S16", "S20") if cid not in pair)
    observations = [sight(pair[0], q + (0., 2.), 0.),
                    sight(pair[1], q, 25., texture_unknown=True),
                    replace(sight(other, q + (100., .5), 90., texture_unknown=True),
                            axis_endpoint_error_mm=(1.5, 1.5))]
    normals, errors = [], []
    for o in observations[:2]:
        a, b = np.array(o.axis_mm)
        direction = (b-a)/np.linalg.norm(b-a)
        parameter = (q-a)@direction/np.linalg.norm(b-a)
        errors.append(abs(1-parameter)*3.+abs(parameter)*3.)
        normals.append([-direction[1],direction[0]])
    inverse = np.linalg.inv(np.array(normals))
    prior = inverse @ np.diag(np.square(errors)) @ inverse.T
    # Die dritte Achse misst y=130.5 mit auf 3 mm extrapoliertem Querbudget.
    normal = np.array([0., 1.])
    updated = prior - np.outer(prior@normal, prior@normal)/(9.+normal@prior@normal)
    assert normal@updated@normal < 6.**2
    expected = q + prior@normal*.5/(9.+normal@prior@normal)
    result = fuse(observations)
    assert xy(result) == pytest.approx(expected, abs=1e-7)
    assert set(result.used_cameras) == {"S15", "S16", "S20"}
    assert result.quality is DartQuality.UNSICHER


@pytest.mark.parametrize("pair", list(itertools.combinations(("S15", "S16", "S20"), 2)))
@pytest.mark.parametrize("lateral", (1., 2.))
def test_unclear_reference_is_not_reselected_without_incompatible_measurement(pair, lateral):
    q = np.array([130., 0.])
    other = next(cid for cid in ("S15", "S16", "S20") if cid not in pair)
    direction = np.array([1., 1.])/math.sqrt(2.)
    normal = np.array([-1., 1.])/math.sqrt(2.)
    observations = [sight(pair[0], q + (1., 0.), 90.),
                    sight(pair[1], q, 0., ambiguous=True, texture_unknown=True),
                    sight(other, q + lateral*normal + 100*direction, 45., texture_unknown=True)]
    result = fuse(observations)
    # Die einzige saubere Spitze passt zum bisherigen Schnitt. Ihre Präzision
    # rechtfertigt keinen Sprung zum anderen, ebenfalls plausiblen Kamerapaar.
    assert xy(result) == pytest.approx(q, abs=1e-7)
    assert result.quality is DartQuality.UNSICHER
