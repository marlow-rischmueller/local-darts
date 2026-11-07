"""PK-05 Teil a und c: Fusion der Kamerabeobachtungen zu einem Dart (Kleinste-Quadrate-Schnitt der Achsen)."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from enum import Enum

import numpy as np

from ..calibration import segment_at, wire_distance_mm
from .config import DetectionConfig
from .observe import CameraObservation


class DartQuality(Enum):
    SICHER = "sicher"
    UNSICHER = "unsicher"
    KEIN_TREFFER = "kein_treffer"


@dataclass(frozen=True)
class FusedDart:
    quality: DartQuality
    x_mm: float | None
    y_mm: float | None
    segment: str | None
    used_cameras: tuple[str, ...]
    spread_mm: float | None        # drei Achsen: Achsen-Restfehler; sonst größter Endpunktabstand zur Position
    wire_distance_mm: float | None
    observations: tuple[CameraObservation, ...]
    reason: str = ""
    axis_residual_mm: float | None = None   # größter Querabstand aller gültigen Achsen zur Position
    position_uncertainty_mm: float | None = None  # geometrisch fortgepflanztes Fehlerbudget, kein Konfidenzintervall


def _axis(obs: CameraObservation):
    p = np.array(obs.axis_mm[0], float)
    d = np.array(obs.axis_mm[1], float) - p
    n = np.linalg.norm(d)
    if not np.isfinite(n) or n < 1e-9:
        return p, None
    return p, d / n


def _angle_deg(d1: np.ndarray, d2: np.ndarray) -> float:
    s = abs(d1[0] * d2[1] - d1[1] * d2[0])
    return math.degrees(math.asin(min(1.0, s)))


def _pair_angles(group) -> list[float]:
    lines = [_axis(o)[1] for o in group]
    return [_angle_deg(a, b) for a, b in itertools.combinations(lines, 2)]


def _intersect(group, config: DetectionConfig):
    """Kleinste-Quadrate-Schnitt der Achsen; None, wenn keine zwei Achsen weit genug gegeneinander gedreht sind."""
    if not any(angle >= config.min_axis_angle_deg for angle in _pair_angles(group)):
        return None
    m = np.zeros((2, 2))
    r = np.zeros(2)
    for p, d in (_axis(o) for o in group):
        proj = np.eye(2) - np.outer(d, d)
        m += proj
        r += proj @ p
    try:
        x = np.linalg.solve(m, r)
    except np.linalg.LinAlgError:
        return None
    return x if np.all(np.isfinite(x)) else None


def _axis_dist(obs: CameraObservation, pos: np.ndarray) -> float:
    p, d = _axis(obs)
    r = pos - p
    return float(abs(r[0] * d[1] - r[1] * d[0]))


def _residual(group, pos: np.ndarray) -> float:
    return max(_axis_dist(o, pos) for o in group)


def _ends(obs: CameraObservation) -> list[np.ndarray]:
    """Mögliche Spitzen dieser Kamera: beide Achsenenden, sonst die gemeldete Spitze, bei unklarem Ende keine."""
    if obs.end_a_mm is not None and obs.end_b_mm is not None:
        return [np.array(obs.end_a_mm, float), np.array(obs.end_b_mm, float)]
    if obs.tip_ambiguous:
        return []
    return [np.array(obs.tip_mm, float)]


def _tip_dist(obs: CameraObservation, pos: np.ndarray) -> float:
    """Abstand der Kamera zur Position: nächstes mögliches Spitzenende, ohne Ende nur die Achse."""
    ends = _ends(obs)
    if not ends:
        return _axis_dist(obs, pos) if _axis(obs)[1] is not None else 0.0
    return min(float(np.linalg.norm(e - pos)) for e in ends)


def _end_gap(a: CameraObservation, b: CameraObservation) -> float | None:
    ea, eb = _ends(a), _ends(b)
    if not ea or not eb:
        return None
    return min(float(np.linalg.norm(x - y)) for x in ea for y in eb)


def _tip_consensus(group, config: DetectionConfig):
    """Fast parallele Achsen schneiden sich nicht brauchbar: Mitte der einigsten Enden, wenn sie übereinstimmen."""
    options = [ends for ends in map(_ends, group) if ends]
    if len(options) < 2:
        return None

    def worst(points) -> float:
        return max(float(np.linalg.norm(x - y)) for x, y in itertools.combinations(points, 2))

    points = min(itertools.product(*options), key=worst)
    return None if worst(points) > config.agreement_mm else np.mean(points, axis=0)


def _meeting_point(group, config: DetectionConfig):
    x = _intersect(group, config)
    return x if x is not None else _tip_consensus(group, config)


def _orientations(obs: CameraObservation) -> list[tuple[np.ndarray, np.ndarray]]:
    """(Spitze, Flight-Ende) der Kamera. `axis_mm[1]` ist das Flight-Ende. Bei unklarem Ende zählen beide Richtungen,
    ohne bekannte Enden ist der Endpunkt nicht prüfbar."""
    if not obs.tip_ambiguous:
        return [(np.array(obs.tip_mm, float), np.array(obs.axis_mm[1], float))]
    if obs.end_a_mm is None or obs.end_b_mm is None:
        return []
    a, b = np.array(obs.end_a_mm, float), np.array(obs.end_b_mm, float)
    return [(a, b), (b, a)]


def _end_supports(obs: CameraObservation, pos: np.ndarray, config: DetectionConfig) -> bool:
    """Die Position liegt höchstens `max_tip_gap_mm` vom Endpunkt und in Spitzenrichtung vor dem Flight-Ende."""
    options = _orientations(obs)
    for tip, far in options:
        shaft = far - tip
        if np.linalg.norm(pos - tip) <= config.max_tip_gap_mm and (pos - tip) @ shaft < shaft @ shaft:
            return True
    return not options


def _agreeing_pair(valid, config: DetectionConfig):
    """Zwei einige Kameras und ein Rest, dessen Endpunkte weiter abliegen, als Parallaxe erklärt: Ausreißer."""
    best = None
    for a, b in itertools.combinations(valid, 2):
        gap = _end_gap(a, b)
        x = _meeting_point([a, b], config)
        if gap is None or gap > config.agreement_mm or x is None:
            continue
        rest = [o for o in valid if o is not a and o is not b]
        if all(_tip_dist(o, x) > config.outlier_tip_mm for o in rest) and (best is None or gap < best[0]):
            best = (gap, [a, b], x)
    return best


def _select(valid, config: DetectionConfig):
    """Kameras und Schnitt: alle gültigen Achsen, sofern kein Endpunkt widerspricht; sonst die größte passende Gruppe."""
    pos = _meeting_point(valid, config)
    if pos is not None and all(_end_supports(o, pos, config) for o in valid):
        if len(valid) >= 3 and _residual(valid, pos) > config.axis_residual_mm:
            pair = _agreeing_pair(valid, config)
            if pair is not None:
                return pair[1], pair[2]
        return list(valid), pos
    for size in range(len(valid) - 1, 1, -1):
        best = None
        for group in itertools.combinations(valid, size):
            x = _meeting_point(group, config)
            if x is None or not all(_end_supports(o, x, config) for o in group):
                continue
            key = sum(_tip_dist(o, x) for o in group)
            if best is None or key < best[0]:
                best = (key, list(group), x)
        if best is not None:
            return best[1], best[2]
    return None


def _is_planar(used, config: DetectionConfig) -> bool:
    """Drei oder mehr Kameras mit fast gleicher Achsrichtung in der Boardebene: Muster liegt in der Ebene."""
    return len(used) >= 3 and all(angle < config.planar_angle_deg for angle in _pair_angles(used))


def _tip_off_its_axis(obs: CameraObservation, config: DetectionConfig) -> bool:
    """Eine Beobachtung, deren Spitze nicht das Ende ihrer eigenen Achse ist, widerspricht sich selbst."""
    return not obs.tip_ambiguous and math.dist(obs.tip_mm, obs.axis_mm[0]) > config.sicher_spread_mm


def _blocker(found, valid, used, pos, config: DetectionConfig) -> str:
    """Grund gegen SICHER; leer, wenn keine Sperre greift."""
    if any(o.ambiguous for o in found):
        return "mehrdeutig"
    if len(used) < config.sicher_min_cameras:
        return "endpunkt" if len(valid) >= config.sicher_min_cameras else "zu_wenig_kameras"
    if any(o.texture_unknown for o in used):
        return "textur_unbekannt"
    if _is_planar(used, config):
        return "planar"
    if any(angle < config.min_axis_angle_deg for angle in _pair_angles(used)):
        return "winkel"
    if _residual(used, pos) > config.axis_residual_mm:
        return "achsen_restfehler"
    if any(_tip_off_its_axis(o, config) for o in used):
        return "streuung"
    if sum(bool(_orientations(o)) for o in used) < 2:
        return "spitze_unklar"
    return ""


def _result(quality, pos, used, valid, observations, config, reason="") -> FusedDart:
    x, y = float(pos[0]), float(pos[1])
    wire = wire_distance_mm(x, y)
    three_axes = len(used) >= config.sicher_min_cameras
    spread = _residual(used, pos) if three_axes else max(_tip_dist(o, pos) for o in used)
    uncertainty = _position_uncertainty(used, pos) if three_axes else None
    if quality is DartQuality.SICHER and wire < max(spread, uncertainty, config.min_wire_margin_mm):
        quality, reason = DartQuality.UNSICHER, "drahtnah"
    return FusedDart(quality, x, y, segment_at(x, y), tuple(o.camera_id for o in used), spread, wire,
                     observations, reason, _residual(valid, pos) if valid else None, uncertainty)


def _position_uncertainty(group, pos) -> float:
    """Fortpflanzung beschränkter Querfehler durch den LS-Schnitt N^+ b.

    Je Achse: beobachteter maximaler Restfehler plus Pixelbudget, am Schnitt
    zwischen den Enden interpoliert bzw. außerhalb konservativ extrapoliert.
    Das Maximum der Norm über die Ecken des Fehlerquaders ist exakt für dieses
    linearisierte Modell; kleine Schnittwinkel vergrößern es automatisch.
    Gemeinsame Kalibrier-/Modellfehler sind damit nicht statistisch begrenzt.
    """
    normals, budgets = [], []
    residual = _residual(group, pos)
    for obs in group:
        p, d = _axis(obs)
        normals.append([-d[1], d[0]])
        length = np.linalg.norm(np.array(obs.axis_mm[1]) - p)
        t = float((pos - p) @ d / length)
        e0, e1 = obs.axis_endpoint_error_mm
        budgets.append(residual + abs(1 - t) * e0 + abs(t) * e1)
    normal_matrix = np.array(normals)
    if np.linalg.matrix_rank(normal_matrix) < 2:
        return float("inf")
    inverse = np.linalg.pinv(normal_matrix)
    corners = np.array(list(itertools.product((-1., 1.), repeat=len(group)))) * budgets
    return float(np.linalg.norm(corners @ inverse.T, axis=1).max())


def _fuse_end_supported(observations, config: DetectionConfig) -> FusedDart:
    observations = tuple(observations)
    ids = [o.camera_id for o in observations]
    if len(set(ids)) != len(ids):
        raise ValueError(f"Kamera-IDs müssen eindeutig sein: {sorted(ids)}")
    found = sorted((o for o in observations if o.found and o.tip_mm is not None and o.axis_mm is not None
                    and np.all(np.isfinite(o.tip_mm)) and np.all(np.isfinite(o.axis_mm))),
                   key=lambda o: o.camera_id)
    if not found:
        return FusedDart(DartQuality.KEIN_TREFFER, None, None, None, (), None, None, observations)
    valid = [o for o in found if _axis(o)[1] is not None]  # entartete Achsen (Länge 0) zählen nicht
    if len(found) == 1:
        return _result(DartQuality.UNSICHER, np.array(found[0].tip_mm, float), found, valid, observations, config,
                       "eine_kamera")
    choice = _select(valid, config) if len(valid) >= 2 else None
    if choice is None:
        pick = max(valid or found, key=lambda o: (o.area_px, o.camera_id))
        reason = "uneinig" if len(valid) >= 2 else "zu_wenig_kameras"
        return _result(DartQuality.UNSICHER, np.array(pick.tip_mm, float), [pick], valid, observations, config, reason)
    used, pos = choice
    reason = _blocker(found, valid, used, pos, config)
    quality = DartQuality.UNSICHER if reason else DartQuality.SICHER
    return _result(quality, pos, used, valid, observations, config, reason)


# Nur hier ist die Position selbst fraglich: keine durch Endpunkte gestützte Gruppe oder eine überlagerte Struktur.
PROPOSAL_REASONS = ("uneinig", "mehrdeutig")


def fuse(observations, config: DetectionConfig = DetectionConfig()) -> FusedDart:
    """Freigabe und Positionsvorschlag getrennt: supported_pair ändert nur unsichere Fälle aus `PROPOSAL_REASONS`.

    Kurze Masken dürfen den Achsenschnitt als Vorschlag nicht verhindern. SICHER
    behält sämtliche Endpunkt-, Struktur- und Unsicherheitsprüfungen sowie seine
    LS-Position. Die dritte Gerade wählt einen Paarschnitt, qualifiziert ihn aber
    nicht als sicheren Treffer; mit drei Geraden ist kein Ausreißer bewiesen.
    """
    if config.position_method not in ("end_supported", "supported_pair"):
        raise ValueError(f"Unbekanntes Positionsverfahren: {config.position_method}")
    observations = tuple(observations)
    original = _fuse_end_supported(observations, config)
    if config.position_method == "end_supported" or original.reason not in PROPOSAL_REASONS:
        return original
    valid = sorted((o for o in observations if o.found and o.axis_mm is not None
                    and np.all(np.isfinite(o.axis_mm)) and o.tip_mm is not None
                    and np.all(np.isfinite(o.tip_mm)) and _axis(o)[1] is not None),
                   key=lambda o: o.camera_id)
    if len(valid) < 2:
        return original
    used, pos = valid, _intersect(valid, config)
    if len(valid) >= 3:
        candidates = []
        for pair in itertools.combinations(valid, 2):
            x = _intersect(pair, config)
            if x is not None:
                support = max(_axis_dist(o, x) for o in valid if o not in pair)
                candidates.append((support, tuple(o.camera_id for o in pair), pair, x))
        if candidates:
            _, _, used, pos = min(candidates, key=lambda a: a[:2])
    if pos is None:
        return original
    return _result(DartQuality.UNSICHER, pos, used, valid, observations, config, original.reason)
