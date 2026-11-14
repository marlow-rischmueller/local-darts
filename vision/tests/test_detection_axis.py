"""PK-05 Teil c: achsenbasierte Fusion (Maske mit abgetrennter Spitze, Achsenschnitt, neue SICHER-Bedingungen).

Verbindlich: `docs/schnittstellen/PK-05-erkennung.md`, Abschnitt "Teil c" (E-18). Hintergrund:
`docs/m3/PK-10-linsenmodell-analyse.md` (Replay: Achsen stimmen auf ~1 mm, Endpunkte streuen ~15 mm).

Erwartete neue Schnittstelle (aus dem Text von Teil c abgeleitet, vom Implementierer zu bestätigen):
- `DetectionConfig.axis_residual_mm = 3.0` und `DetectionConfig.max_tip_gap_mm = 40.0`.
- `FusedDart.axis_residual_mm: float | None` = größter Querabstand der gültigen Achsen zur gewählten Position
  (`None` bei KEIN_TREFFER).
- Bei SICHER gelten die Alt-Invarianten weiter: `spread_mm <= agreement_mm` und `wire_distance_mm >= spread_mm`.
  (Bei Parallaxe liegen die Endpunkte 10..20 mm auseinander; `spread_mm` darf dort also nicht mehr der größte
  Endpunktabstand sein, sondern muss z. B. dem Achsen-Restfehler entsprechen.)

Orakel (unabhängig von `fuse`): Kleinste-Quadrate-Schnitt und Querabstände werden hier selbst aus den Achsen der
Beobachtungen gerechnet. Alle Grenzwerttests bauen die Szene so, dass das Orakel den Wert kennt, und prüfen
beidseitig der Schwelle (relative Spanne 1e-6 für "genau auf der Schwelle", sonst +-0,2 .. 0,3 Einheiten).

Aufbau der synthetischen Achsenbeobachtungen (`axis_obs`): Alle Achsen laufen durch den wahren Eintrittspunkt Q.
Der boardseitige Endpunkt T liegt `gap` mm von Q entfernt auf der Achse (Parallaxe: der sichtbare Endpunkt liegt
über der Ebene und bildet sich entlang der Achse versetzt ab), das schaftferne Ende (Flight) `length` mm weiter.
`gap` < 0: Q liegt zwischen T und dem Flight-Ende (`gap = -length`: Q genau am Flight-Ende).
"""
from __future__ import annotations

import csv
import dataclasses
import itertools
import math
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from detect_helpers import (
    CAMERA_IDS,
    DartSpec,
    Sim,
    angle_between_lines_deg,
    board_point,
    dart_line_px,
    expected_label,
    line_observation,
    make_rig,
    mm_bound,
    mm_dist,
    not_found,
    oracle_wire_distance,
    point_line_distance,
)
from localdarts_vision.detection import DartQuality, DetectionConfig, FusedDart, fuse, observe_camera

CFG = DetectionConfig()
EPS = 1e-6           # relative Spanne für "genau auf der Schwelle"
EXACT_TOL_MM = 0.05  # exakte Eingabe: nur Rechenfehler
TIP_PX_TOL = 5.0     # wie test_detection_camera.py
FLIGHT_LEN = 30.0    # Länge T -> Flight-Ende in mm für die synthetischen Achsen


@pytest.fixture(scope="module")
def rig():
    return make_rig()


@pytest.fixture(scope="module")
def cals(rig):
    return {cid: cam.calibration() for cid, cam in rig.items()}


@pytest.fixture(scope="module")
def sim(rig):
    return Sim(rig)


# ---------------------------------------------------------------------------------------------
# Orakel und Bausteine
# ---------------------------------------------------------------------------------------------
def unit(dir_deg: float) -> np.ndarray:
    return np.array([math.sin(math.radians(dir_deg)), math.cos(math.radians(dir_deg))])


def cam_dir_deg(cam, q) -> float:
    """Richtung Kamera -> Q in der Boardebene (Grad im Uhrzeigersinn ab +y)."""
    d = np.asarray(q, float) - cam.center[:2]
    return math.degrees(math.atan2(d[0], d[1])) % 360.0


def axis_obs(cam, q, dir_deg, *, gap=0.0, length=FLIGHT_LEN, lateral=0.0, ends=False):
    """Beobachtung mit Achse durch Q (+ `lateral` mm Querversatz); boardseitiger Endpunkt `gap` mm vor Q."""
    q = np.asarray(q, float)
    perp = np.array([math.cos(math.radians(dir_deg)), -math.sin(math.radians(dir_deg))])
    tip = q + gap * unit(dir_deg) + lateral * perp
    o = line_observation(cam, tip, dir_deg, length)
    if ends:  # wie observe_camera: beide Enden + Breiten (Spitze schmal)
        o = dataclasses.replace(o, end_a_mm=o.tip_mm, end_b_mm=o.axis_mm[1], end_a_width_px=2.0, end_b_width_px=20.0)
    return o


def lines_of(obs) -> list[tuple[np.ndarray, np.ndarray]]:
    out = []
    for o in obs:
        if o.found and o.axis_mm is not None:
            p = np.array(o.axis_mm[0], float)
            d = np.array(o.axis_mm[1], float) - p
            n = np.linalg.norm(d)
            if n > 1e-9:
                out.append((p, d / n))
    return out


def ls_point(lines) -> np.ndarray:
    m, r = np.zeros((2, 2)), np.zeros(2)
    for p, d in lines:
        proj = np.eye(2) - np.outer(d, d)
        m += proj
        r += proj @ p
    return np.linalg.solve(m, r)


def residual_at(lines, x) -> float:
    return max(abs((x - p)[0] * d[1] - (x - p)[1] * d[0]) for p, d in lines)


def oracle_residual(obs) -> float:
    lines = lines_of(obs)
    return residual_at(lines, ls_point(lines))


def min_pair_angle(lines) -> float:
    return min(angle_between_lines_deg(a[0], a[0] + a[1], b[0], b[0] + b[1]) for a, b in itertools.combinations(lines, 2))


def max_pair_tip_distance(obs) -> float:
    tips = [np.array(o.tip_mm) for o in obs]
    return max(float(np.linalg.norm(a - b)) for a, b in itertools.combinations(tips, 2))


def sure_invariants(res: FusedDart):
    """Alt-Invarianten von SICHER (test_detection_fuse, test_detection_replay) bleiben gültig."""
    assert res.quality is DartQuality.SICHER
    assert res.spread_mm is not None and res.wire_distance_mm is not None
    assert res.spread_mm <= CFG.agreement_mm
    assert res.wire_distance_mm >= res.spread_mm
    assert res.wire_distance_mm >= CFG.min_wire_margin_mm
    assert res.axis_residual_mm is not None and 0.0 <= res.axis_residual_mm <= CFG.axis_residual_mm


def three(rig, q, *, gaps=(0.0, 0.0, 0.0), laterals=(0.0, 0.0, 0.0), length=FLIGHT_LEN, ends=False, dirs=None):
    """Drei Kameras; Achsrichtung je Kamera von der Kamera zu Q (oder `dirs`)."""
    out = []
    for i, (cid, cam) in enumerate(rig.items()):
        dd = dirs[i] if dirs is not None else cam_dir_deg(cam, q)
        out.append(axis_obs(cam, q, dd, gap=gaps[i], length=length, lateral=laterals[i], ends=ends))
    return tuple(out)


Q_MAIN = board_point(20, 130)        # Mitte des Einzelfeldes S20, > 20 mm von jedem Draht
Q_FIELDS = [board_point(20, 130), board_point(3, 60), board_point(6, 135), board_point(11, 120)]


def at_wire_distance(wire_mm: float) -> np.ndarray:
    """Punkt bei r = 130 mm im Feld 20, `wire_mm` neben dem Sektordraht bei 9 Grad (r*sin(delta) = wire)."""
    delta = math.degrees(math.asin(wire_mm / 130.0))
    x, y = board_point(20, 130.0, offset_deg=9.0 - delta)
    assert oracle_wire_distance(x, y) == pytest.approx(wire_mm, abs=1e-6)  # Szenarienprüfung
    return np.array([x, y])


# ---------------------------------------------------------------------------------------------
# Konfiguration und Schnittstelle
# ---------------------------------------------------------------------------------------------
def test_config_has_the_new_thresholds():
    assert DetectionConfig().axis_residual_mm == 3.0
    assert DetectionConfig().max_tip_gap_mm == 40.0
    assert DetectionConfig(axis_residual_mm=1.5, max_tip_gap_mm=20.0).axis_residual_mm == 1.5


def test_fused_dart_has_the_axis_residual_field():
    assert "axis_residual_mm" in {f.name for f in dataclasses.fields(FusedDart)}
    res = fuse(())
    assert res.quality is DartQuality.KEIN_TREFFER and res.axis_residual_mm is None


# ---------------------------------------------------------------------------------------------
# Parallaxe: Endpunkte weichen 10 .. 20 mm ab, die Achsen schneiden sich im wahren Eintrittspunkt
# ---------------------------------------------------------------------------------------------
PARALLAX_GAPS = [(10.0, 10.0, 10.0), (9.0, 12.0, 10.0), (6.0, 10.0, 12.0)]


@pytest.mark.parametrize("ends", [False, True])
@pytest.mark.parametrize("gaps", PARALLAX_GAPS)
@pytest.mark.parametrize("q", Q_FIELDS, ids=["S20", "S3", "S6", "S11"])
def test_parallax_endpoints_far_apart_but_axes_meet_is_sure(rig, q, gaps, ends):
    obs = three(rig, q, gaps=gaps, ends=ends)
    # Szenarienprüfung: Endpunkte weichen 10..20 mm ab (mehr als agreement_mm), Achsen deutlich verschieden
    assert 10.0 <= max_pair_tip_distance(obs) <= 20.0
    assert min_pair_angle(lines_of(obs)) >= 12.0
    assert oracle_wire_distance(*q) > 8.0
    assert oracle_residual(obs) < 1e-6

    res = fuse(obs)
    assert res.quality is DartQuality.SICHER, res.reason
    # Position = Kleinste-Quadrate-Schnitt der Achsen = wahrer Eintrittspunkt (Eingabe exakt: nur Rechenfehler)
    assert math.hypot(res.x_mm - q[0], res.y_mm - q[1]) <= EXACT_TOL_MM
    assert res.segment == expected_label(*q)
    assert set(res.used_cameras) == set(CAMERA_IDS)
    assert res.axis_residual_mm == pytest.approx(0.0, abs=EXACT_TOL_MM)
    sure_invariants(res)
    # Kein Endpunktmittel: das läge weit neben Q
    mean_tip = np.mean([o.tip_mm for o in obs], axis=0)
    assert np.linalg.norm(mean_tip - q) > 4.0


@pytest.mark.parametrize("laterals", [(1.0, -1.0, 0.5), (-0.8, 0.9, 1.0), (0.0, 1.5, -1.5)])
def test_parallax_with_small_axis_noise_returns_the_least_squares_intersection(rig, laterals):
    """Querversatz je Achse <= 1,5 mm (Bildrauschen). Erwartet: Position = Orakel-Kleinste-Quadrate-Schnitt
    (Toleranz 0,05 mm), diese liegt höchstens 2 mm neben Q, SICHER, Restfehler wie im Orakel."""
    q = np.array(Q_MAIN)
    obs = three(rig, q, gaps=PARALLAX_GAPS[1], laterals=laterals)
    lines = lines_of(obs)
    x = ls_point(lines)
    assert np.linalg.norm(x - q) <= 2.0 and residual_at(lines, x) <= 2.0  # Szenarienprüfung
    res = fuse(obs)
    assert res.quality is DartQuality.SICHER, res.reason
    assert math.hypot(res.x_mm - x[0], res.y_mm - x[1]) <= EXACT_TOL_MM
    assert res.axis_residual_mm == pytest.approx(residual_at(lines, x), abs=EXACT_TOL_MM)
    sure_invariants(res)


def test_parallax_result_does_not_depend_on_the_order_of_observations(rig):
    obs = three(rig, np.array(Q_MAIN), gaps=PARALLAX_GAPS[1], laterals=(0.7, -0.4, 0.2), ends=True)
    ref = fuse(obs)
    for perm in itertools.permutations(obs):
        r = fuse(perm)
        assert r.quality is ref.quality and r.segment == ref.segment
        assert (r.x_mm, r.y_mm) == pytest.approx((ref.x_mm, ref.y_mm), abs=1e-6)
        assert r.axis_residual_mm == pytest.approx(ref.axis_residual_mm, abs=1e-6)


# Bildpipeline: ein Dart im Flug (Spitze `lift_mm` über der Ebene) hat reale Parallaxe. Alle drei Boardachsen laufen
# durch den Punkt, an dem die verlängerte Dartachse die Ebene trifft (Orakel E).
PARALLAX_DARTS = [
    DartSpec(*board_point(20, 130), 25.0, 150.0),
    DartSpec(*board_point(14, 80), 20.0, 240.0),
    DartSpec(*board_point(11, 120), 30.0, 60.0),
]


def entry_point(spec: DartSpec) -> np.ndarray:
    e = spec.tip3 - (spec.lift_mm / math.cos(math.radians(spec.tilt_deg))) * spec.axis
    return e[:2]


@pytest.mark.parametrize("lift", [4.0, 5.0])
@pytest.mark.parametrize("base", range(len(PARALLAX_DARTS)))
def test_lifted_dart_through_the_image_pipeline_is_sure_at_the_entry_point(rig, cals, sim, base, lift):
    """Gemessen im Entwurf (Rig wie detect_helpers): Spitzenpaare weichen 8 .. 21 mm ab, der Kleinste-Quadrate-Schnitt
    der drei Achsen liegt höchstens 0,7 mm neben E, Restabstände < 0,3 mm. Grenze für die Position daher 1,5 mm."""
    spec = PARALLAX_DARTS[base].moved(lift_mm=lift)
    e = entry_point(spec)
    assert oracle_wire_distance(*e) > 8.0  # Szenarienprüfung
    fb, fa = sim.frames(()), sim.frames((spec,))
    obs = tuple(observe_camera(fb[c], fa[c], cals[c]) for c in cals)
    assert all(o.found for o in obs)
    assert max_pair_tip_distance(obs) > CFG.agreement_mm  # Endpunkte stimmen nicht überein ...
    lines = lines_of(obs)
    assert np.linalg.norm(ls_point(lines) - e) <= 1.5  # ... die Achsen schon
    res = fuse(obs)
    assert res.quality is DartQuality.SICHER, res.reason
    assert math.hypot(res.x_mm - e[0], res.y_mm - e[1]) <= 1.5
    assert res.segment == expected_label(*e)
    assert len(res.used_cameras) == 3
    sure_invariants(res)


# ---------------------------------------------------------------------------------------------
# Querabstand der Achsen (axis_residual_mm), Schwelle 3,0 mm
# ---------------------------------------------------------------------------------------------
LATERAL_PATTERNS = {"eine": (0.0, 0.0, 1.0), "alle_gleich": (1.0, 1.0, 1.0), "wechselnd": (1.0, -1.0, 1.0)}


def laterals_for(rig, q, pattern, target_residual):
    """Querversätze (mm), bei denen das Orakel genau `target_residual` als größten Querabstand meldet (linear in delta)."""
    unit_obs = three(rig, q, gaps=(5.0, 5.0, 5.0), laterals=pattern)
    k = oracle_residual(unit_obs)
    assert k > 0.1
    return tuple(v * target_residual / k for v in pattern)


@pytest.mark.parametrize("name", sorted(LATERAL_PATTERNS))
def test_axes_without_a_common_intersection_are_not_sure(rig, name):
    """Querabstand 3,3 mm (über der Schwelle 3,0): nie SICHER, auch wenn alle Endpunkte plausibel sind."""
    q = np.array(Q_MAIN)
    laterals = laterals_for(rig, q, LATERAL_PATTERNS[name], 3.3)
    obs = three(rig, q, gaps=(5.0, 5.0, 5.0), laterals=laterals)
    assert oracle_residual(obs) == pytest.approx(3.3, abs=1e-6)
    res = fuse(obs)
    assert res.quality is not DartQuality.SICHER
    assert res.quality is not DartQuality.KEIN_TREFFER  # es gibt Messungen, nur keine sichere Aussage
    assert res.x_mm is not None and res.segment is not None


@pytest.mark.parametrize("name", sorted(LATERAL_PATTERNS))
def test_axes_just_inside_the_residual_limit_are_sure(rig, name):
    q = np.array(Q_MAIN)
    laterals = laterals_for(rig, q, LATERAL_PATTERNS[name], 2.8)
    obs = three(rig, q, gaps=(5.0, 5.0, 5.0), laterals=laterals)
    res = fuse(obs)
    assert res.quality is DartQuality.SICHER, res.reason
    x = ls_point(lines_of(obs))
    assert math.hypot(res.x_mm - x[0], res.y_mm - x[1]) <= EXACT_TOL_MM
    assert res.axis_residual_mm == pytest.approx(2.8, abs=EXACT_TOL_MM)
    sure_invariants(res)


@pytest.mark.parametrize("name", sorted(LATERAL_PATTERNS))
def test_residual_limit_is_exactly_the_configured_threshold(rig, name):
    """Schwelle aus der Konfiguration: Restfehler r SICHER bei Grenze r*(1+1e-6), nicht SICHER bei r*(1-1e-6)."""
    q = np.array(Q_MAIN)
    obs = three(rig, q, gaps=(5.0, 5.0, 5.0), laterals=laterals_for(rig, q, LATERAL_PATTERNS[name], 2.0))
    r = oracle_residual(obs)
    assert fuse(obs, DetectionConfig(axis_residual_mm=r * (1 + EPS))).quality is DartQuality.SICHER
    assert fuse(obs, DetectionConfig(axis_residual_mm=r * (1 - EPS))).quality is not DartQuality.SICHER


def test_axis_residual_is_reported_on_the_result(rig):
    q = np.array(Q_MAIN)
    obs = three(rig, q, gaps=(5.0, 5.0, 5.0), laterals=laterals_for(rig, q, LATERAL_PATTERNS["wechselnd"], 2.0))
    res = fuse(obs)
    assert res.axis_residual_mm == pytest.approx(oracle_residual(obs), abs=EXACT_TOL_MM)
    # auch nicht SICHERE Ergebnisse melden den Restfehler (Diagnose im Replay)
    bad = three(rig, q, gaps=(5.0, 5.0, 5.0), laterals=laterals_for(rig, q, LATERAL_PATTERNS["wechselnd"], 6.0))
    # PK-16i-2: UNSICHER kann jetzt eine gewichtete Position haben. Der
    # Diagnosewert muss deren Querfehler melden, nicht den des alten LS-Punkts.
    weighted = fuse(bad)
    point = np.array([weighted.x_mm, weighted.y_mm])
    distances = []
    for observation in bad:
        a, b = np.array(observation.axis_mm)
        direction = (b - a) / np.linalg.norm(b - a)
        distances.append(abs((point - a) @ np.array([-direction[1], direction[0]])))
    assert weighted.axis_residual_mm == pytest.approx(max(distances), abs=EXACT_TOL_MM)
    assert weighted.quality is DartQuality.UNSICHER


# ---------------------------------------------------------------------------------------------
# Kameraanzahl: nur zwei Achsen, 0 oder 1 gültige Achse
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("pair", list(itertools.combinations(range(3), 2)))
def test_two_axes_are_never_sure_even_with_a_perfect_intersection(rig, pair):
    q = np.array(Q_MAIN)
    full = three(rig, q, gaps=(5.0, 5.0, 5.0))
    obs = tuple(full[i] for i in pair)
    res = fuse(obs)
    assert res.quality is DartQuality.UNSICHER
    assert math.hypot(res.x_mm - q[0], res.y_mm - q[1]) <= EXACT_TOL_MM  # Position bleibt der Schnitt
    assert set(res.used_cameras) == {full[i].camera_id for i in pair}


@pytest.mark.parametrize("pair", list(itertools.combinations(range(3), 2)))
def test_two_axes_with_parallax_give_the_intersection_not_an_endpoint(rig, pair):
    """Zwei Kameras, Endpunkte 10..20 mm auseinander: UNSICHER, aber Position = Schnitt der beiden Achsen (Teil c)."""
    q = np.array(Q_MAIN)
    full = three(rig, q, gaps=PARALLAX_GAPS[1])
    obs = tuple(full[i] for i in pair)
    res = fuse(obs)
    assert res.quality is DartQuality.UNSICHER
    assert math.hypot(res.x_mm - q[0], res.y_mm - q[1]) <= 0.1
    assert res.segment == expected_label(*q)


def test_third_camera_with_a_degenerate_axis_does_not_count_as_an_axis(rig):
    """Gefunden, aber Achse ohne Richtung (beide Punkte gleich): zählt nicht. Zwei gültige Achsen -> UNSICHER."""
    q = np.array(Q_MAIN)
    obs = list(three(rig, q, gaps=(0.0, 0.0, 0.0)))
    bad = obs[2]
    obs[2] = dataclasses.replace(bad, axis_mm=(bad.tip_mm, bad.tip_mm), axis_px=(bad.tip_px, bad.tip_px))
    res = fuse(obs)
    assert res.quality is DartQuality.UNSICHER


def test_only_one_valid_axis_among_three_found_cameras_is_never_sure(rig):
    """Alle drei sehen den Dart mit gleicher Spitze, aber nur eine Kamera hat eine gültige Achse: kein SICHER."""
    q = np.array(Q_MAIN)
    obs = list(three(rig, q, gaps=(0.0, 0.0, 0.0)))
    for i in (1, 2):
        o = obs[i]
        obs[i] = dataclasses.replace(o, axis_mm=(o.tip_mm, o.tip_mm), axis_px=(o.tip_px, o.tip_px))
    res = fuse(obs)
    assert res.quality is not DartQuality.SICHER
    assert res.quality is not DartQuality.KEIN_TREFFER  # die Spitzen sind da; nur keine sichere Aussage


@pytest.mark.parametrize("n_valid", [0, 1])
def test_zero_or_one_valid_axis_invents_no_position(rig, n_valid):
    """Nie ein Treffer aus dem Nichts: ohne Achse gibt es keinen Achsenschnitt. Eine Achse bleibt UNSICHER mit der
    Spitze der Kamera (Alt-Verhalten); null gefundene Kameras bleiben KEIN_TREFFER."""
    q = np.array(Q_MAIN)
    full = three(rig, q, gaps=(7.0, 7.0, 7.0))
    obs = tuple(full[:n_valid]) + tuple(not_found(cam) for cam in list(rig.values())[n_valid:])
    res = fuse(obs)
    if n_valid == 0:
        assert res.quality is DartQuality.KEIN_TREFFER
        assert res.x_mm is None and res.y_mm is None and res.segment is None and res.used_cameras == ()
        assert res.axis_residual_mm is None
    else:
        assert res.quality is DartQuality.UNSICHER
        assert res.used_cameras == (full[0].camera_id,)
        assert (res.x_mm, res.y_mm) == pytest.approx(tuple(full[0].tip_mm), abs=1e-6)  # nur ihre eigene Messung


def test_found_observations_without_any_axis_are_never_sure(rig):
    q = np.array(Q_MAIN)
    obs = tuple(dataclasses.replace(o, axis_mm=None, axis_px=None) for o in three(rig, q))
    res = fuse(obs)
    assert res.quality is not DartQuality.SICHER


# ---------------------------------------------------------------------------------------------
# Mindestwinkel (min_axis_angle_deg = 8)
# ---------------------------------------------------------------------------------------------
def dirs_with_pair_angle(delta):
    return (100.0, 100.0 + delta, 160.0)


@pytest.mark.parametrize("delta", [0.0, 0.2, 4.0, 7.9])
def test_one_nearly_parallel_pair_among_three_axes_is_not_sure(rig, delta):
    """Teil c: "Die drei Achsen müssen paarweise ausreichend verschieden sein." Zwei Achsen unter 8 Grad -> höchstens
    UNSICHER. (WIDERSPRICHT test_nearly_parallel_pair_does_not_spoil_a_third_good_camera und
    test_tips_just_inside_agreement_are_still_sure in den Alt-Tests; siehe Bericht.)"""
    obs = three(rig, np.array(Q_MAIN), gaps=(5.0, 5.0, 5.0), dirs=dirs_with_pair_angle(delta))
    assert oracle_residual(obs) < 1e-6  # Szenarienprüfung: nur der Winkel ist das Problem
    res = fuse(obs)
    assert res.quality is DartQuality.UNSICHER
    assert res.quality is not DartQuality.KEIN_TREFFER


@pytest.mark.parametrize("delta", [8.1, 9.0, 20.0])
def test_all_pairs_above_the_minimum_angle_are_sure(rig, delta):
    obs = three(rig, np.array(Q_MAIN), gaps=(5.0, 5.0, 5.0), dirs=dirs_with_pair_angle(delta))
    res = fuse(obs)
    assert res.quality is DartQuality.SICHER, res.reason
    sure_invariants(res)


def test_antiparallel_axes_count_as_parallel(rig):
    """Eine Gerade, zwei Richtungen: 100 und 280 Grad sind dieselbe Achse (Winkel 0)."""
    obs = three(rig, np.array(Q_MAIN), gaps=(5.0, 5.0, 5.0), dirs=(100.0, 280.0, 160.0))
    assert fuse(obs).quality is not DartQuality.SICHER


def test_minimum_angle_is_exactly_the_configured_threshold(rig):
    delta = 12.0
    obs = three(rig, np.array(Q_MAIN), gaps=(5.0, 5.0, 5.0), dirs=dirs_with_pair_angle(delta))
    ang = min_pair_angle(lines_of(obs))
    assert ang == pytest.approx(delta, abs=1e-6)
    assert fuse(obs, DetectionConfig(min_axis_angle_deg=ang * (1 - EPS))).quality is DartQuality.SICHER
    assert fuse(obs, DetectionConfig(min_axis_angle_deg=ang * (1 + EPS))).quality is not DartQuality.SICHER


@pytest.mark.parametrize("spread", [(0.0, 4.0, 8.5), (0.0, 3.0, 6.0), (0.0, 0.5, 1.0)])
def test_three_nearly_parallel_axes_are_a_planar_pattern_or_at_least_not_sure(rig, spread):
    dirs = tuple(100.0 + s for s in spread)
    res = fuse(three(rig, np.array(Q_MAIN), gaps=(5.0, 5.0, 5.0), dirs=dirs))
    assert res.quality is DartQuality.UNSICHER
    if max(spread) - min(spread) < CFG.planar_angle_deg:
        assert res.reason == "planar"


# ---------------------------------------------------------------------------------------------
# Spitzenrichtung, Flight-Ende und Lücke zwischen Endpunkt und Schnitt
# ---------------------------------------------------------------------------------------------
def test_intersection_just_before_the_flight_end_is_sure(rig):
    """gap = -(L-1): Q liegt 1 mm vor dem Flight-Ende (Abstand zum Endpunkt 29 mm <= 40)."""
    obs = three(rig, np.array(Q_MAIN), gaps=(-(FLIGHT_LEN - 1.0),) * 3)
    res = fuse(obs)
    assert res.quality is DartQuality.SICHER, res.reason
    sure_invariants(res)


@pytest.mark.parametrize("beyond", [1.0, 5.0, 8.0])
def test_intersection_behind_the_flight_end_is_not_sure(rig, beyond):
    """gap = -(L+beyond): Q liegt hinter dem Flight-Ende. Abstand zum Endpunkt <= 40 mm: nur diese Regel greift."""
    gap = -(FLIGHT_LEN + beyond)
    assert abs(gap) < CFG.max_tip_gap_mm  # Szenarienprüfung
    obs = three(rig, np.array(Q_MAIN), gaps=(gap,) * 3)
    assert oracle_residual(obs) < 1e-6
    res = fuse(obs)
    assert res.quality is not DartQuality.SICHER


@pytest.mark.parametrize("cam_index", range(3))
def test_one_camera_with_the_intersection_behind_its_flight_end_is_not_sure(rig, cam_index):
    gaps = [5.0, 5.0, 5.0]
    gaps[cam_index] = -(FLIGHT_LEN + 2.0)
    res = fuse(three(rig, np.array(Q_MAIN), gaps=tuple(gaps)))
    assert res.quality is not DartQuality.SICHER


@pytest.mark.parametrize("gap", [10.0, 25.0, 39.0])
def test_gap_between_endpoint_and_intersection_within_the_limit_is_sure(rig, gap):
    res = fuse(three(rig, np.array(Q_MAIN), gaps=(gap,) * 3))
    assert res.quality is DartQuality.SICHER, res.reason
    sure_invariants(res)


@pytest.mark.parametrize("gap", [41.0, 50.0, 80.0])
def test_gap_between_endpoint_and_intersection_over_the_limit_is_not_sure(rig, gap):
    obs = three(rig, np.array(Q_MAIN), gaps=(gap,) * 3, length=120.0)  # lang genug: Flight-Regel greift nicht
    assert oracle_residual(obs) < 1e-6
    assert fuse(obs).quality is not DartQuality.SICHER


@pytest.mark.parametrize("cam_index", range(3))
def test_one_camera_with_a_gap_over_the_limit_is_not_sure(rig, cam_index):
    gaps = [5.0, 5.0, 5.0]
    gaps[cam_index] = 41.0
    res = fuse(three(rig, np.array(Q_MAIN), gaps=tuple(gaps), length=120.0))
    assert res.quality is not DartQuality.SICHER


def test_gap_limit_is_exactly_the_configured_threshold(rig):
    gap = 25.0
    obs = three(rig, np.array(Q_MAIN), gaps=(gap,) * 3)
    assert fuse(obs, DetectionConfig(max_tip_gap_mm=gap * (1 + EPS))).quality is DartQuality.SICHER
    assert fuse(obs, DetectionConfig(max_tip_gap_mm=gap * (1 - EPS))).quality is not DartQuality.SICHER


def test_gap_limit_has_the_documented_default(rig):
    assert DetectionConfig().max_tip_gap_mm == 40.0
    obs = three(rig, np.array(Q_MAIN), gaps=(40.0 * (1 - EPS),) * 3)
    assert fuse(obs).quality is DartQuality.SICHER
    obs = three(rig, np.array(Q_MAIN), gaps=(40.0 * (1 + EPS),) * 3, length=120.0)
    assert fuse(obs).quality is not DartQuality.SICHER


# ---------------------------------------------------------------------------------------------
# Drahtabstand (min_wire_margin_mm = 4)
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wire", [0.5, 2.0, 3.5, 3.9])
def test_wire_distance_below_four_mm_is_not_sure(rig, wire):
    q = at_wire_distance(wire)
    res = fuse(three(rig, q, gaps=PARALLAX_GAPS[1]))
    assert res.quality is DartQuality.UNSICHER and res.reason == "drahtnah"
    assert math.hypot(res.x_mm - q[0], res.y_mm - q[1]) <= EXACT_TOL_MM  # wahrscheinlichster Wert bleibt
    assert res.segment is not None and res.segment != "MISS"
    assert res.wire_distance_mm == pytest.approx(wire, abs=0.1)


@pytest.mark.parametrize("wire", [4.1, 4.5, 8.0])
def test_wire_distance_above_four_mm_is_sure(rig, wire):
    q = at_wire_distance(wire)
    res = fuse(three(rig, q, gaps=PARALLAX_GAPS[1]))
    assert res.quality is DartQuality.SICHER, res.reason
    sure_invariants(res)


def test_wire_margin_is_exactly_the_configured_threshold(rig):
    q = at_wire_distance(6.0)
    obs = three(rig, q, gaps=PARALLAX_GAPS[1])
    w = fuse(obs).wire_distance_mm
    assert w == pytest.approx(6.0, abs=0.1)
    assert fuse(obs, DetectionConfig(min_wire_margin_mm=w * (1 - EPS))).quality is DartQuality.SICHER
    assert fuse(obs, DetectionConfig(min_wire_margin_mm=w * (1 + EPS))).quality is not DartQuality.SICHER


# ---------------------------------------------------------------------------------------------
# Bestehende Sperren: Mehrdeutigkeit, Textur, Muster in der Ebene
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cam_index", range(3))
def test_ambiguous_structure_in_one_camera_blocks_sure_with_parallax(rig, cam_index):
    obs = list(three(rig, np.array(Q_MAIN), gaps=PARALLAX_GAPS[1]))
    assert fuse(obs).quality is DartQuality.SICHER  # Gegenprobe
    obs[cam_index] = dataclasses.replace(obs[cam_index], ambiguous=True)
    res = fuse(obs)
    assert res.quality is DartQuality.UNSICHER and res.reason == "mehrdeutig"


@pytest.mark.parametrize("cam_index", range(3))
def test_unknown_texture_blocks_sure_with_parallax(rig, cam_index):
    obs = list(three(rig, np.array(Q_MAIN), gaps=PARALLAX_GAPS[1]))
    obs[cam_index] = dataclasses.replace(obs[cam_index], texture_unknown=True)
    assert fuse(obs).quality is not DartQuality.SICHER


def test_planar_pattern_stays_blocked_with_parallax_endpoints(rig):
    obs = three(rig, np.array(Q_MAIN), gaps=PARALLAX_GAPS[1], dirs=(100.0, 100.5, 101.0))
    res = fuse(obs)
    assert res.quality is DartQuality.UNSICHER


# ---------------------------------------------------------------------------------------------
# Bildebene: Maske schließt abgetrennte Spitze ein; Rest-/Schattenpixel verschieben den Endpunkt nicht
# ---------------------------------------------------------------------------------------------
GAP_DART = DartSpec(*board_point(20, 130), 20.0, 180.0)


def cut_gap(before, after, cam, spec, start_px, end_px, half_width=40.0):
    """Stellt den Bereich start..end (Pixel ab der wahren Spitze entlang der Achse) auf den Vorher-Zustand zurück:
    Die Spitze bleibt als abgetrenntes Stück zurück (Lücke in der Differenzmaske)."""
    tip, far = dart_line_px(cam, spec)
    u = (far - tip) / np.linalg.norm(far - tip)
    v = np.array([-u[1], u[0]])
    out = after.copy()
    h, w = out.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    rel = np.stack([xx - tip[0], yy - tip[1]], axis=-1)
    t, n = rel @ u, rel @ v
    m = (t >= start_px) & (t < end_px) & (np.abs(n) <= half_width)
    out[m] = before[m]
    return out


def put_pixels(before, after, pts, size=1):
    """Setzt isolierte Pixel(blöcke), deren Differenz sicher über der Schwelle liegt."""
    out = after.copy()
    for x, y in pts:
        x, y = int(round(x)), int(round(y))
        sl = (slice(y, y + size), slice(x, x + size))
        gray = before[sl].mean()
        out[sl] = 255 if gray < 128 else 0
    return out


@pytest.mark.parametrize("window", [(12, 22), (20, 30)], ids=["luecke10px_stueck12", "luecke10px_stueck20"])
@pytest.mark.parametrize("cid", CAMERA_IDS)
def test_detached_thin_tip_is_part_of_the_structure(rig, cals, sim, cid, window):
    """Zwischen Spitze und Schaft fehlen 10 Pixel in der Differenzmaske (kein Schließen von 5x5 überbrückt das).
    Die Spitze muss trotzdem das Ende der Struktur sein; Achse und Spitze bleiben wie ohne Lücke."""
    spec = GAP_DART
    fb, fa = sim.frames(())[cid], sim.frames((spec,))[cid]
    cut = cut_gap(fb, fa, rig[cid], spec, *window)
    assert np.count_nonzero(cv2.absdiff(cut, fa).max(axis=2) > 25) > 60  # Szenarienprüfung: die Lücke ist real
    obs = observe_camera(fb, cut, cals[cid])
    assert obs.found, obs.reason
    true_tip, true_far = dart_line_px(rig[cid], spec)
    assert math.dist(obs.tip_px, true_tip) <= TIP_PX_TOL
    a0, a1 = obs.axis_px
    assert angle_between_lines_deg(a0, a1, true_tip, true_far) <= 10.0
    assert point_line_distance(true_tip, a0, a1) <= TIP_PX_TOL
    bound = mm_bound(rig[cid], spec, TIP_PX_TOL)
    truth = np.array([spec.x, spec.y])
    assert np.linalg.norm(np.array(obs.tip_mm) - truth) <= bound
    assert point_line_distance(truth, *obs.axis_mm) <= bound


def test_detached_tips_in_all_cameras_keep_true_position_but_are_uncertain(rig, cals, sim, monkeypatch):
    """Die 10-px-Lücke überlebt die 5x5-Rauschbereinigung: genaue Position, aber UNSICHER nach E-40a."""
    from helpers import observe_with_raw_sources

    spec = GAP_DART
    fb, fa = sim.frames(()), sim.frames((spec,))
    observations = []
    for c in cals:
        cut = cut_gap(fb[c], fa[c], rig[c], spec, 12, 22)
        observation, sources = observe_with_raw_sources(monkeypatch, fb[c], cut, cals[c])
        assert observation.found and len(sources) == 2  # unabhängig aus bereinigten Labels und verwendeten Pixeln
        assert observation.merged_components == len(sources)
        assert observation.texture_unknown  # Zuordnungszweifel bleiben bis zur Fusion erhalten
        observations.append(observation)
    obs = tuple(observations)
    res = fuse(obs)
    assert res.quality is DartQuality.UNSICHER and res.reason == "textur_unbekannt"
    assert all(o.texture_unknown for o in res.observations)
    assert mm_dist(res.x_mm, res.y_mm, spec) <= 4.0  # Toleranz wie die Bildpipeline in test_detection_fuse
    assert res.segment == expected_label(spec.x, spec.y)
    assert len(res.used_cameras) == 3
    # Alle geometrischen Alt-Invarianten aus sure_invariants bleiben unverändert gefordert.
    assert res.spread_mm is not None and res.wire_distance_mm is not None
    assert res.spread_mm <= CFG.agreement_mm
    assert res.wire_distance_mm >= res.spread_mm
    assert res.wire_distance_mm >= CFG.min_wire_margin_mm
    assert res.axis_residual_mm is not None and 0.0 <= res.axis_residual_mm <= CFG.axis_residual_mm


@pytest.mark.parametrize("distance", [8.0, 20.0, 50.0])
@pytest.mark.parametrize("size", [1, 2])
@pytest.mark.parametrize("cid", CAMERA_IDS)
def test_isolated_pixels_behind_the_tip_do_not_move_the_endpoint(rig, cals, sim, cid, size, distance):
    """Einzelpixel (1x1) bzw. 2x2-Fleck auf der Achsenverlängerung boardseitig der Spitze (8, 20, 50 px dahinter)
    ändert die Spitze um höchstens 1 px gegenüber dem sauberen Bild; sie bleibt innerhalb der 5-px-Toleranz."""
    spec = GAP_DART
    fb, fa = sim.frames(())[cid], sim.frames((spec,))[cid]
    tip, far = dart_line_px(rig[cid], spec)
    u = (tip - far) / np.linalg.norm(far - tip)  # Spitzenrichtung
    dirty = put_pixels(fb, fa, [tip + distance * u], size)
    clean = observe_camera(fb, fa, cals[cid])
    obs = observe_camera(fb, dirty, cals[cid])
    assert obs.found, obs.reason
    assert math.dist(obs.tip_px, clean.tip_px) <= 1.0
    assert math.dist(obs.tip_px, tip) <= TIP_PX_TOL


@pytest.mark.parametrize("cid", CAMERA_IDS)
def test_several_scattered_pixels_behind_the_tip_do_not_move_the_endpoint(rig, cals, sim, cid):
    spec = GAP_DART
    fb, fa = sim.frames(())[cid], sim.frames((spec,))[cid]
    tip, far = dart_line_px(rig[cid], spec)
    u = (tip - far) / np.linalg.norm(far - tip)
    v = np.array([-u[1], u[0]])
    pts = [tip + 12 * u + 2 * v, tip + 25 * u - 3 * v, tip + 40 * u + 1 * v, tip + 60 * u]
    obs = observe_camera(fb, put_pixels(fb, fa, pts), cals[cid])
    clean = observe_camera(fb, fa, cals[cid])
    assert obs.found, obs.reason
    assert math.dist(obs.tip_px, clean.tip_px) <= 1.0


def test_detached_tip_and_a_stray_pixel_together(rig, cals, sim):
    """Beides in einem Bild (S20): die abgetrennte Spitze zählt, das Streupixel dahinter nicht."""
    cid, spec = "S20", GAP_DART
    fb, fa = sim.frames(())[cid], sim.frames((spec,))[cid]
    tip, far = dart_line_px(rig[cid], spec)
    u = (tip - far) / np.linalg.norm(far - tip)
    img = put_pixels(fb, cut_gap(fb, fa, rig[cid], spec, 12, 22), [tip + 30 * u])
    obs = observe_camera(fb, img, cals[cid])
    assert obs.found and math.dist(obs.tip_px, tip) <= TIP_PX_TOL


# ---------------------------------------------------------------------------------------------
# Zwei Darts: mehrdeutige Struktur (Band um die Achse darf keinen zweiten Dart verschlucken)
# ---------------------------------------------------------------------------------------------
TWO_DART_OFFSETS = [(ang, dist) for ang in (0, 45, 90, 135, 180, 225, 270, 315) for dist in (15, 25, 40, 70)]


@pytest.mark.parametrize("ang,dist", TWO_DART_OFFSETS)
def test_two_new_darts_are_never_a_sure_hit(rig, cals, sim, ang, dist):
    """Regressionswächter: Heute fangen die auseinanderliegenden Endpunkte diese Fälle ab (`uneinig`). Mit Achsenschnitt
    (Referenzrechnung des Testautors) würden die seitlich nebeneinander steckenden Paare (90/270 Grad, 15/25 mm) zu
    einem SICHEREN Mittelpunkt verschmelzen, weil die verschmolzene Struktur nicht als `ambiguous` markiert ist.
    Die Implementierung muss das über eine Strukturprüfung (Breite, Restpixel) verhindern."""
    d1 = DartSpec(*board_point(20, 130), 20.0, 180.0)
    d2 = DartSpec(d1.x + dist * math.sin(math.radians(ang)), d1.y + dist * math.cos(math.radians(ang)), 20.0, 180.0)
    fb, fa = sim.frames(()), sim.frames((d1, d2))
    res = fuse(tuple(observe_camera(fb[c], fa[c], cals[c]) for c in cals))
    assert res.quality is not DartQuality.SICHER, (ang, dist, res.reason)
    assert res.quality is not DartQuality.KEIN_TREFFER


# ---------------------------------------------------------------------------------------------
# Lichtwechsel und Muster in der Ebene als Bild
# ---------------------------------------------------------------------------------------------
STRIP = np.array([(-40, 60), (30, 115), (30.5, 118), (-39.5, 63)], float)  # dünner Streifen quer über das Board


def _patch(poly, mode):
    def modify(cam, img):
        pts = np.round(cam.project(np.column_stack([poly, np.zeros(len(poly))]))).astype(np.int32)
        m = np.zeros(img.shape[:2], np.uint8)
        cv2.fillPoly(m, [pts], 1)
        sel = m.astype(bool)
        if mode == "weiss":
            img[sel] = 255
        elif mode == "schwarz":
            img[sel] = 0
        elif isinstance(mode, tuple):  # ("faktor", f)
            img[sel] = np.clip(img[sel].astype(np.float32) * mode[1], 0, 255).astype(np.uint8)
        else:
            img[sel] = np.clip(img[sel].astype(np.int16) + mode, 0, 255).astype(np.uint8)
        return img
    return modify


@pytest.mark.parametrize("mode", [90, 140, ("faktor", 0.3), ("faktor", 0.55), "weiss", "schwarz"])
@pytest.mark.parametrize("poly", [STRIP, STRIP[:, ::-1] * [1, -1]], ids=["diagonal", "gespiegelt"])
def test_planar_lighting_patch_is_never_a_sure_hit(rig, cals, sim, poly, mode):
    fb, fa = sim.frames(()), sim.frames(())
    modify = _patch(poly, mode)
    obs = tuple(observe_camera(fb[c], modify(rig[c], fa[c].copy()), cals[c]) for c in cals)
    res = fuse(obs)
    assert res.quality is not DartQuality.SICHER, (mode, res.reason)


# ---------------------------------------------------------------------------------------------
# Zufällige Szenarien: nie ein erfundener Treffer, SICHER nur mit Orakel-Bedingungen
# ---------------------------------------------------------------------------------------------
def _scenario(rig, seed):
    rng = np.random.default_rng(5000 + seed)
    r, a = rng.uniform(25.0, 160.0), rng.uniform(0.0, 360.0)
    q = np.array([r * math.sin(math.radians(a)), r * math.cos(math.radians(a))])
    dirs = rng.uniform(0.0, 360.0, 3)
    obs, kinds = [], []
    for i, (cid, cam) in enumerate(rig.items()):
        kind = str(rng.choice(["ok", "ok", "ok", "ok", "missing", "outlier", "degenerate"]))
        gap = float(rng.uniform(-5.0, 30.0))
        lateral = float(rng.uniform(-1.0, 1.0)) if kind != "outlier" else float(rng.choice([-1, 1]) * rng.uniform(8.0, 30.0))
        if kind == "missing":
            obs.append(not_found(cam))
        else:
            o = axis_obs(cam, q, float(dirs[i]), gap=gap, length=60.0, lateral=lateral)
            if kind == "degenerate":
                o = dataclasses.replace(o, axis_mm=(o.tip_mm, o.tip_mm), axis_px=(o.tip_px, o.tip_px))
            obs.append(o)
        kinds.append(kind)
    return q, tuple(obs), kinds


@pytest.mark.parametrize("seed", range(60))
def test_invariants_over_random_axis_scenarios(rig, seed):
    q, obs, kinds = _scenario(rig, seed)
    found = {o.camera_id for o in obs if o.found}
    res = fuse(obs)
    assert isinstance(res.quality, DartQuality)
    assert set(res.used_cameras) <= found
    if res.quality is DartQuality.KEIN_TREFFER:
        assert not found
        assert res.x_mm is None and res.segment is None and res.axis_residual_mm is None
        return
    assert found, "ohne gefundene Kamera darf nie ein Treffer entstehen"
    assert math.isfinite(res.x_mm) and math.isfinite(res.y_mm) and res.segment is not None
    valid = [o for o in obs if o.found and lines_of([o])]
    lines = lines_of(valid)
    if res.quality is DartQuality.SICHER:
        sure_invariants(res)
        assert len(valid) == 3 and len(res.used_cameras) == 3, "SICHER braucht drei gültige Achsen"
        x = ls_point(lines)
        assert math.hypot(res.x_mm - x[0], res.y_mm - x[1]) <= EXACT_TOL_MM
        assert residual_at(lines, x) <= CFG.axis_residual_mm + 1e-9
        assert min_pair_angle(lines) >= CFG.min_axis_angle_deg
    # Saubere Szenarien müssen SICHER werden, wenn das Orakel nichts dagegen hat
    clean = kinds.count("ok") == 3
    if clean:
        x = ls_point(lines)
        gaps_ok = all(math.hypot(*(np.array(o.tip_mm) - x)) <= CFG.max_tip_gap_mm - 1.0 for o in obs)
        flight_ok = all(np.dot(np.array(o.axis_mm[1]) - np.array(o.tip_mm), x - np.array(o.tip_mm)) <
                        0.9 * np.linalg.norm(np.array(o.axis_mm[1]) - np.array(o.tip_mm)) ** 2 for o in obs)
        if (min_pair_angle(lines) >= CFG.min_axis_angle_deg + 4.0 and residual_at(lines, x) <= CFG.axis_residual_mm - 1.0
                and oracle_wire_distance(*x) >= 8.0 and gaps_ok and flight_ok):
            assert res.quality is DartQuality.SICHER, (seed, res.reason)
            assert math.hypot(res.x_mm - q[0], res.y_mm - q[1]) <= 2.0
    else:
        if "outlier" in kinds or "degenerate" in kinds or "missing" in kinds:
            if kinds.count("ok") < 3 and not (len(valid) == 3 and residual_at(lines, ls_point(lines)) <= CFG.axis_residual_mm
                                               and min_pair_angle(lines) >= CFG.min_axis_angle_deg):
                assert res.quality is not DartQuality.SICHER


# ---------------------------------------------------------------------------------------------
# Replay mit echten Aufnahmen (optional): Strukturgarantien und Tabelle, keine Mindestquote
# ---------------------------------------------------------------------------------------------
@pytest.mark.replay
def test_replay_axis_fusion_table():
    """Kein Absturz, Strukturgarantien. `detection.label` ist KEINE Wahrheit und zählt nicht. Schreibt je Aufnahme
    Qualität, Kameras, Restfehler und Querabstand jeder Achse zur Position nach `.local/pk05c/replay_axis.csv`."""
    from test_detection_replay import _check_structure, _load, _recording_dirs, _recordings_root

    root = _recordings_root()
    rows, failures = [], []
    for rec in _recording_dirs(root):
        name = f"{rec.parent.name}/{rec.name}"
        _, cams = _load(rec)
        assert cams, f"{name}: keine vollständige Kamera"
        obs = tuple(observe_camera(b, a, cal) for _, (b, a, cal) in sorted(cams.items()))
        res = fuse(obs)  # darf keine Ausnahme werfen
        cross = {}
        if res.x_mm is not None:
            for o in obs:
                if o.found and lines_of([o]):
                    (p, d), = lines_of([o])
                    cross[o.camera_id] = abs((res.x_mm - p[0]) * d[1] - (res.y_mm - p[1]) * d[0])
        residual = getattr(res, "axis_residual_mm", None)
        rows.append({
            "aufnahme": name, "qualitaet": res.quality.name, "grund": res.reason,
            "kameras": "+".join(res.used_cameras), "segment": res.segment or "",
            "achsen_restfehler_mm": "" if residual is None else f"{residual:.2f}",
            "querabstaende_mm": " ".join(f"{k}:{v:.2f}" for k, v in sorted(cross.items())),
            "max_querabstand_oracle_mm": f"{max(cross.values()):.2f}" if cross else "",
            "gefunden": "+".join(f"{o.camera_id}:{'ok' if o.found else o.reason}" for o in obs),
        })
        try:
            _check_structure(name, cams, obs, res)
            assert hasattr(res, "axis_residual_mm"), "FusedDart.axis_residual_mm fehlt"
            if res.quality is DartQuality.SICHER:
                assert len(res.used_cameras) == 3, name
                assert res.axis_residual_mm is not None and res.axis_residual_mm <= CFG.axis_residual_mm, name
                assert res.wire_distance_mm >= CFG.min_wire_margin_mm, name
                assert cross and max(cross.values()) <= CFG.axis_residual_mm + 0.05, (name, cross)
        except AssertionError as exc:
            failures.append(f"{name}: {exc}")

    out = Path(__file__).resolve().parents[2] / ".local" / "pk05c"
    out.mkdir(parents=True, exist_ok=True)
    table = out / "replay_axis.csv"
    with table.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    counts = {q.name: sum(r["qualitaet"] == q.name for r in rows) for q in DartQuality}
    print(f"\nPK-05c Replay: {len(rows)} Aufnahmen, " + ", ".join(f"{k}={v}" for k, v in counts.items()) + f", Tabelle: {table}")
    assert not failures, "\n".join(failures)
    assert os.path.getsize(table) > 0


@pytest.mark.replay
def test_replay_axis_fusion_is_deterministic():
    from test_detection_replay import _load, _recording_dirs, _recordings_root

    _, cams = _load(_recording_dirs(_recordings_root())[0])
    obs = tuple(observe_camera(b, a, cal) for _, (b, a, cal) in sorted(cams.items()))
    r1, r2 = fuse(obs), fuse(obs)
    assert (r1.quality, r1.segment, r1.x_mm, r1.y_mm, r1.used_cameras) == (r2.quality, r2.segment, r2.x_mm, r2.y_mm, r2.used_cameras)
