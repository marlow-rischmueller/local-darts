"""PK-05 Teil a: Fusion der Kamerabeobachtungen zu einem Dart (Achsen in der Boardebene schneiden)."""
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
    spread_mm: float | None
    wire_distance_mm: float | None
    observations: tuple[CameraObservation, ...]
    reason: str = ""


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


def _intersect(obs_list, config: DetectionConfig):
    """Kleinste-Quadrate-Schnitt der Achsen; None, wenn keine zwei Achsen weit genug gegeneinander gedreht sind."""
    lines = [_axis(o) for o in obs_list]
    if any(d is None for _, d in lines):
        return None
    if not any(_angle_deg(a[1], b[1]) >= config.min_axis_angle_deg for a, b in itertools.combinations(lines, 2)):
        return None
    m = np.zeros((2, 2))
    r = np.zeros(2)
    for p, d in lines:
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
    if d is None:
        return float("inf")
    r = pos - p
    return float(abs(r[0] * d[1] - r[1] * d[0]))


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
        return _axis_dist(obs, pos)
    return min(float(np.linalg.norm(e - pos)) for e in ends)


def _end_gap(a: CameraObservation, b: CameraObservation) -> float | None:
    ea, eb = _ends(a), _ends(b)
    if not ea or not eb:
        return None
    return min(float(np.linalg.norm(x - y)) for x in ea for y in eb)


def _position(obs_list, config: DetectionConfig, cand: np.ndarray) -> np.ndarray:
    """Position aus dem gewählten Konsenskandidaten: Achsenschnitt, sonst Mittel der zum Kandidaten passenden Enden."""
    x = _intersect(obs_list, config)
    if x is not None and all(_tip_dist(o, x) <= config.agreement_mm for o in obs_list):
        return x
    pts = [min(ends, key=lambda e: np.linalg.norm(e - cand)) for ends in (_ends(o) for o in obs_list) if ends]
    return np.mean(pts, axis=0) if pts else cand


def _is_planar(used, config: DetectionConfig) -> bool:
    """Drei oder mehr Kameras mit fast gleicher Achsrichtung in der Boardebene: Muster liegt in der Ebene."""
    if len(used) < 3:
        return False
    lines = [_axis(o)[1] for o in used]
    if any(d is None for d in lines):
        return False
    return all(_angle_deg(a, b) < config.planar_angle_deg for a, b in itertools.combinations(lines, 2))


def _result(quality, pos, used, observations, config, reason="") -> FusedDart:
    x, y = float(pos[0]), float(pos[1])
    wire = wire_distance_mm(x, y)
    spread = max(_tip_dist(o, pos) for o in used)
    if quality is DartQuality.SICHER and wire < max(spread, config.min_wire_margin_mm):
        quality, reason = DartQuality.UNSICHER, "drahtnah"
    return FusedDart(quality, x, y, segment_at(x, y), tuple(o.camera_id for o in used), spread, wire,
                     observations, reason)


def fuse(observations, config: DetectionConfig = DetectionConfig()) -> FusedDart:
    observations = tuple(observations)
    ids = [o.camera_id for o in observations]
    if len(set(ids)) != len(ids):
        raise ValueError(f"Kamera-IDs müssen eindeutig sein: {sorted(ids)}")
    found = sorted((o for o in observations if o.found and o.tip_mm is not None and o.axis_mm is not None
                    and np.all(np.isfinite(o.tip_mm)) and np.all(np.isfinite(o.axis_mm))),
                   key=lambda o: o.camera_id)
    if not found:
        return FusedDart(DartQuality.KEIN_TREFFER, None, None, None, (), None, None, observations)
    if len(found) == 1:
        return _result(DartQuality.UNSICHER, np.array(found[0].tip_mm, float), found, observations, config,
                       "eine_kamera")

    best = None
    for a, b in itertools.combinations(found, 2):
        if not _ends(a) and not _ends(b):
            continue
        cand = _intersect([a, b], config)
        gap = _end_gap(a, b)
        if cand is None:
            if gap is None:
                continue
            ea, eb = _ends(a), _ends(b)
            cand = min(((x + y) / 2.0 for x in ea for y in eb),
                       key=lambda m: _tip_dist(a, m) + _tip_dist(b, m))
        if gap is not None and gap > config.agreement_mm:
            continue  # direkter Spitzenabstand, nicht nur Abstand zum Mittelpunkt
        da, db = _tip_dist(a, cand), _tip_dist(b, cand)
        if max(da, db) > config.agreement_mm:
            continue
        n_agree = sum(_tip_dist(o, cand) <= config.agreement_mm for o in found)
        key = (-n_agree, da + db, a.camera_id, b.camera_id)
        if best is None or key < best[0]:
            best = (key, a, b, cand)
    if best is None:
        pick = max(found, key=lambda o: (o.area_px, o.camera_id))
        return _result(DartQuality.UNSICHER, np.array(pick.tip_mm, float), [pick], observations, config, "uneinig")

    _, a, b, cand = best
    used = [o for o in found if o in (a, b) or _tip_dist(o, cand) <= config.agreement_mm]
    pos = _position(used, config, cand)
    if any(o.ambiguous for o in found):
        return _result(DartQuality.UNSICHER, pos, used, observations, config, "mehrdeutig")
    if len(used) < config.sicher_min_cameras:
        return _result(DartQuality.UNSICHER, pos, used, observations, config, "zu_wenig_kameras")
    if any(o.texture_unknown for o in used):
        return _result(DartQuality.UNSICHER, pos, used, observations, config, "textur_unbekannt")
    if _is_planar(used, config):
        return _result(DartQuality.UNSICHER, pos, used, observations, config, "planar")
    if max(_tip_dist(o, pos) for o in used) > config.sicher_spread_mm:
        return _result(DartQuality.UNSICHER, pos, used, observations, config, "streuung")
    return _result(DartQuality.SICHER, pos, used, observations, config)
