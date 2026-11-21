"""Fusion von Achsen und Spitzenmessungen; sichere Freigabe über den bisherigen Achsenschnitt."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field, replace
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
    review_flags: tuple[str, ...] = ()  # explizite Plausibilitätszweifel; Position bleibt vorläufig buchbar
    assignment: dict = field(default_factory=dict)  # additive Sichtdiagnose der Buchungsentscheidung (E-48)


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


def _result(quality, pos, used, valid, observations, config, reason="", measurement_uncertainty=None) -> FusedDart:
    x, y = float(pos[0]), float(pos[1])
    wire = wire_distance_mm(x, y)
    three_axes = len(used) >= config.sicher_min_cameras
    spread = _residual(used, pos) if three_axes else max(_tip_dist(o, pos) for o in used)
    uncertainty = (measurement_uncertainty if measurement_uncertainty is not None
                   else _position_uncertainty(used, pos) if three_axes else None)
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


def _fuse_supported_pair(observations, config: DetectionConfig) -> FusedDart:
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


def _measurement_doubt(obs: CameraObservation) -> bool:
    """E-40/E-40a zusätzlich aus der Herkunft prüfen, auch ohne abgeleitetes Texturflag."""
    sources = getattr(obs, "merged_components", None)
    return (obs.ambiguous or obs.texture_unknown or sources is None or sources > 1
            or getattr(obs, "grouping_limited", True))


def _axis_budget(obs: CameraObservation, pos, config: DetectionConfig) -> float:
    p, d = _axis(obs)
    length = math.dist(*obs.axis_mm)
    t = float((pos - p) @ d) / length
    e0, e1 = obs.axis_endpoint_error_mm
    # Nullbudget bezeichnet exakte synthetische Achsen: sie werden nicht durch
    # verrauschte Endpunkte verschoben. Reale Beobachtungen haben Pixelbudgets.
    return max(1e-9, abs(1 - t) * e0 + abs(t) * e1)


def _tip_budget(obs: CameraObservation, config: DetectionConfig) -> float:
    """Axialer Pixel→mm-Maßstab der gemessenen Achse (inklusive Blickverkürzung).

    Die Endbelegung umfasst end_min_px Pixel. Mindestens ein solches Intervall
    und agreement_mm modellieren die unaufgelöste Endlage/Parallaxe. Der
    Achsen-Formfehler ist kein Spitzenfehler und wird hier nicht wiederverwendet.
    Ohne Bildachse bleibt nur das konservative vorhandene Einigungsbudget.
    """
    pixel_length = math.dist(*obs.axis_px) if obs.axis_px is not None else 0.
    scale = math.dist(*obs.axis_mm) / pixel_length if pixel_length > 0 else 0.
    return max(config.agreement_mm, scale * max(config.axis_pixel_error_px, config.end_min_px))


def _axis_model(group, pos, config: DetectionConfig):
    """Informationsmaßstab des bisherigen ungewichteten LS-Schnitts.

    B ist dessen lineare Fehlerabbildung. C = B diag(e²) Bᵀ propagiert die
    geometrischen Budgets als RSS-Maßstab, ohne statistische Konfidenzaussage.
    Der harte Fehlerquader wird separat fortgepflanzt.
    """
    normals = np.array([[-d[1], d[0]] for _, d in map(_axis, group)])
    errors = np.array([_axis_budget(o, pos, config) + _residual(group, pos) for o in group])
    if not np.all(np.isfinite(errors)):
        raise np.linalg.LinAlgError("Nicht endliches Achsenfehlerbudget")
    inverse = np.linalg.solve(normals.T @ normals, normals.T)
    covariance = (inverse * errors ** 2) @ inverse.T
    if not np.all(np.isfinite(covariance)) or np.linalg.cond(covariance) * np.finfo(float).eps >= 1:
        raise np.linalg.LinAlgError("Achsenfehlerbudget numerisch nicht auflösbar")
    return normals, errors, inverse, covariance, np.linalg.inv(covariance)


def _tip_matches_model(obs, pos, model, config: DetectionConfig):
    """Widerspruch gegen den Achsschnitt, nicht gegen ein spitzengewähltes Paar.

    Je Richtung: exakter L1-Querfehlerquader des Schnitts plus Spitzenbudget.
    Eine grob widersprechende Einzelspitze darf die Referenz nicht ersetzen.
    """
    _, errors, inverse, _, _ = model
    _, direction = _axis(obs)
    normal = np.array([-direction[1], direction[0]])
    delta = np.array(obs.tip_mm) - pos
    for vector, budget in ((direction, _tip_budget(obs, config)),
                           (normal, _axis_budget(obs, obs.tip_mm, config))):
        axis_bound = float(np.abs(vector @ inverse) @ errors)
        if abs(float(delta @ vector)) > axis_bound + budget:
            return False
    return True


def _extend_reference(group, pos, model, credible, config: DetectionConfig):
    """Zusätzliche konsistente Querinformation vor der Spitzenmessung einbringen.

    Eine gröbere dritte Achse darf den Schnitt nicht neu zentrieren. Präzisere
    Querinformation wird als lineare Messung aktualisiert; bei exakt bestätigtem
    Schnitt ist auch eine schwächere Achse ohne Lageänderung verwendbar.
    """
    group = list(group)
    for obs in credible:
        if obs in group:
            continue
        normals, errors, inverse, covariance, _ = model
        point, direction = _axis(obs)
        normal = np.array([-direction[1], direction[0]])
        budget = _axis_budget(obs, pos, config)
        try:
            budget_squared = budget ** 2
        except OverflowError:
            continue
        if not math.isfinite(budget_squared):
            continue  # Nicht darstellbare Querinformation darf die Referenz nicht verändern.
        variance = float(normal @ covariance @ normal)
        delta = float(normal @ (point - pos))
        if abs(delta) > float(np.abs(normal @ inverse) @ errors) + budget:
            continue
        if budget_squared >= variance and abs(delta) > 1e-9:
            continue
        gain = covariance @ normal / (variance + budget_squared)
        shrink = np.eye(2) - np.outer(gain, normal)
        updated_covariance = shrink @ covariance @ shrink.T + np.outer(gain, gain) * budget_squared
        if np.linalg.cond(updated_covariance) * np.finfo(float).eps >= 1:
            continue
        pos = pos + gain * delta
        model = (np.vstack((normals, normal)), np.append(errors, budget),
                 np.column_stack((shrink @ inverse, gain)), updated_covariance,
                 np.linalg.inv(updated_covariance))
        group.append(obs)
    return group, pos, model


def _measurement_reference(valid, original, tips, config: DetectionConfig):
    """Ein konsistentes, strukturell brauchbares Achsenpaar hat Vorrang.

    Herkunft/Textur zweifeln die Spitze an; ihre Achse bleibt als unsichere
    Messung nutzbar. Eine strukturell mehrdeutige Achse darf ein solches Paar
    nicht durch ein breites Fehlerbudget verdrängen.
    """
    credible = [o for o in valid if not o.ambiguous and not getattr(o, "grouping_limited", True)]
    previous = [o for o in valid if o.camera_id in original.used_cameras]
    pos = np.array([original.x_mm, original.y_mm])

    def consistent(observations, point):
        return all(_axis_dist(o, point) <= max(config.axis_residual_mm, _axis_budget(o, point, config))
                   for o in observations)

    if len(previous) == len(original.used_cameras) and len(previous) >= 2:
        crossing = _intersect(previous, config)
        if crossing is not None and math.dist(crossing, pos) < 1e-9 and consistent(previous, pos):
            model = _axis_model(previous, pos, config)
            if all(o in credible for o in previous):
                return _extend_reference(previous, pos, model, credible, config)
            if all(_tip_matches_model(o, pos, model, config) for o in tips):
                # Zweifel allein sind keine zusätzliche Lageinformation. Ohne
                # Widerspruch kein Ersatz durch ein anderes plausibles Paar.
                return None
    candidates = []
    for size in range(2, len(credible) + 1):
        for subset in itertools.combinations(credible, size):
            point = _intersect(subset, config)
            if point is None or not consistent(subset, point):
                continue
            try:
                model = _axis_model(subset, point, config)
            except np.linalg.LinAlgError:
                continue
            support = [o for o in tips if o in subset and _tip_matches_model(o, point, model, config)]
            if support:
                candidates.append((-size, -len(support), float(np.trace(model[3])),
                                   tuple(o.camera_id for o in subset), list(subset), point, model))
    if not candidates:
        return None
    choice = min(candidates, key=lambda c: c[:4])
    return choice[4:]


def _weighted_measurement(valid, original, config: DetectionConfig):
    """Achsschnitt als Referenz, nur präzisere und kompatible Längsmessungen ergänzen."""
    tips = [o for o in valid if not _measurement_doubt(o) and not o.tip_ambiguous
            and not _tip_off_its_axis(o, config)]
    if not tips:
        return None
    try:
        reference = _measurement_reference(valid, original, tips, config)
    except np.linalg.LinAlgError:
        return None
    if reference is None:
        return None
    group, anchor, model = reference
    normals, axis_errors, axis_inverse, covariance, information = model
    matching = [o for o in tips if _tip_matches_model(o, anchor, model, config)]
    # Eine nicht verwendbare Längsmessung ist noch kein grober Sichtwiderspruch:
    # bekannte Parallaxe bis outlier_tip_mm darf alte Gründe nicht überdecken.
    conflict = any(o not in matching and math.dist(o.tip_mm, anchor) > config.outlier_tip_mm for o in tips)
    accepted = [o for o in matching if o in group
                and _tip_budget(o, config) ** 2 < float(_axis(o)[1] @ covariance @ _axis(o)[1])]
    if len(accepted) > 1:
        subsets = [subset for size in range(1, len(accepted) + 1)
                   for subset in itertools.combinations(accepted, size)
                   if all(math.dist(a.tip_mm, b.tip_mm) <= _tip_budget(a, config) + _tip_budget(b, config)
                          for a, b in itertools.combinations(subset, 2))]
        accepted = min(subsets, key=lambda subset: (
            -len(subset),
            sum((math.dist(o.tip_mm, anchor) / _tip_budget(o, config)) ** 2 for o in subset),
            tuple(o.camera_id for o in subset)))
    if len(accepted) == 1 and math.dist(accepted[0].tip_mm, anchor) > config.max_tip_gap_mm:
        accepted = []
        conflict = True
    if not accepted:
        starts = np.array([_axis(o)[0] for o in group])
        limits = axis_errors + np.abs(np.sum(normals * (anchor - starts), axis=1))
        corners = np.array(list(itertools.product((-1., 1.), repeat=len(limits)))) * limits
        uncertainty = float(np.linalg.norm(corners @ axis_inverse.T, axis=1).max())
        return group, anchor, conflict, uncertainty
    # Die Referenz bleibt der bisherige LS-Punkt. Andere Achsengewichte dürfen
    # ihn nicht allein, ohne präzisere Spitzeninformation, neu zentrieren.
    matrix, rhs = information.copy(), information @ anchor
    directions, budgets, measurements = [], [], []
    for obs in accepted:
        direction = _axis(obs)[1]
        budget = _tip_budget(obs, config)
        matrix += np.outer(direction, direction) / budget ** 2
        rhs += direction * float(direction @ np.array(obs.tip_mm)) / budget ** 2
        directions.append(direction)
        budgets.append(budget)
        measurements.append(float(direction @ np.array(obs.tip_mm)))
    try:
        pos = np.linalg.solve(matrix, rhs)
    except np.linalg.LinAlgError:
        return None
    if not np.all(np.isfinite(pos)):
        return None
    # Exakte lineare Abbildung: alte LS-Achsfehler plus neue Längsmessungen.
    design, budgets = np.array(directions), np.array(budgets)
    influence = np.linalg.solve(matrix, np.column_stack((information @ axis_inverse,
                                                        design.T / budgets ** 2)))
    limits = np.concatenate((axis_errors + np.abs(normals @ (pos - anchor)),
                             budgets + np.abs(design @ pos - measurements)))
    if np.all(np.isfinite(limits)):
        corners = np.array(list(itertools.product((-1., 1.), repeat=len(limits)))) * limits
        uncertainty = float(np.linalg.norm(corners @ influence.T, axis=1).max())
    else:
        uncertainty = float("inf")
    conflict |= any(_axis_dist(o, anchor) > max(config.outlier_tip_mm, _axis_budget(o, anchor, config))
                    for o in valid if o not in group)
    return group, pos, conflict, uncertainty


def fuse(observations, config: DetectionConfig = DetectionConfig()) -> FusedDart:
    """Gewichtete Messung nur für UNSICHER; SICHER behält die alte LS-Position und alle Vetos."""
    observations = tuple(observations)
    original = _fuse_supported_pair(observations, config)
    if original.quality is DartQuality.KEIN_TREFFER:
        return original
    valid = sorted((o for o in observations if o.found and o.tip_mm is not None and o.axis_mm is not None
                    and np.all(np.isfinite(o.tip_mm)) and np.all(np.isfinite(o.axis_mm))
                    and _axis(o)[1] is not None), key=lambda o: o.camera_id)
    flags = []
    result = original
    doubt = any(_measurement_doubt(o) for o in observations)
    if doubt and original.quality is DartQuality.SICHER:
        result = replace(original, quality=DartQuality.UNSICHER, reason="textur_unbekannt")
    if config.position_method == "supported_pair" and result.quality is DartQuality.UNSICHER and len(valid) >= 2:
        proposal = _weighted_measurement(valid, result, config)
        if proposal is not None:
            used, pos, conflict, uncertainty = proposal
            result = _result(DartQuality.UNSICHER, pos, used, valid, observations, config, result.reason, uncertainty)
            if conflict:
                flags.append("sicht_widerspruch")
    if len(valid) >= 2 and _residual(valid, np.array([result.x_mm, result.y_mm])) > config.outlier_tip_mm:
        if "sicht_widerspruch" not in flags:
            flags.append("sicht_widerspruch")
    if len(valid) == 1 and _measurement_doubt(valid[0]):
        flags.append("einzelsicht_zweifel")
    if math.hypot(result.x_mm, result.y_mm) > config.plausible_radius_mm:
        flags.append("lage_unplausibel")
    if flags:
        result = replace(result, quality=DartQuality.UNSICHER, reason=flags[-1], review_flags=tuple(flags))
    return result
