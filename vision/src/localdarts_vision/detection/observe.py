"""PK-05 Teil a und c: Dart aus Vorher-/Nachher-Bild einer Kamera."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..calibration import CameraCalibration
from .config import DetectionConfig

Point = tuple[float, float]


@dataclass(frozen=True)
class CameraObservation:
    camera_id: str
    found: bool
    reason: str
    area_px: int
    tip_px: Point | None
    axis_px: tuple[Point, Point] | None
    tip_mm: Point | None
    axis_mm: tuple[Point, Point] | None
    ambiguous: bool = False       # mehrere überlagerte Strukturen: nie SICHER
    tip_ambiguous: bool = False   # Spitzenende unklar: Spitze nur über Achsenschnitt anderer Kameras
    texture_unknown: bool = False  # Texturprüfung nicht aussagekräftig (Sättigung, konstante Werte): nie SICHER
    end_a_mm: Point | None = None  # beide Achsenenden in der Boardebene; die Fusion wählt das Ende per Konsens
    end_b_mm: Point | None = None
    end_a_width_px: float = 0.0
    end_b_width_px: float = 0.0


def _fail(cid: str, reason: str, area: int = 0) -> CameraObservation:
    return CameraObservation(cid, False, reason, int(area), None, None, None, None)


def _foreground(before: np.ndarray, after: np.ndarray, config: DetectionConfig) -> np.ndarray:
    diff = cv2.absdiff(after, before)
    if diff.ndim == 3:
        diff = cv2.max(cv2.max(diff[..., 0], diff[..., 1]), diff[..., 2])
    mask = (diff >= config.diff_threshold).astype(np.uint8)
    k = max(1, int(config.close_kernel_px))
    if k > 1:
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    return mask


def _fit_axis(pts: np.ndarray, config: DetectionConfig):
    """Liefert (Mittelpunkt, Richtung, tmin, tmax, Länge, mittlere Breite, Spitzenende +1/-1) oder None.
    (Letzter Wert: Spitze am kleinen t = +1, sonst -1.)"""
    c = pts.mean(axis=0)
    q = pts - c
    _, vecs = np.linalg.eigh(np.cov(q.T))
    u = vecs[:, 1]
    for _ in range(2):
        v = np.array([-u[1], u[0]])
        t, n = q @ u, q @ v
        tmin, tmax = float(t.min()), float(t.max())
        length = tmax - tmin
        if length < 3.0:
            return None
        nb = max(3, int(length / config.slice_px))
        idx = np.minimum(((t - tmin) / length * nb).astype(int), nb - 1)
        cnt = np.bincount(idx, minlength=nb)
        sum_n = np.bincount(idx, weights=n, minlength=nb)
        mn = np.full(nb, np.inf)
        mx = np.full(nb, -np.inf)
        np.minimum.at(mn, idx, n)
        np.maximum.at(mx, idx, n)
        ok = cnt > 0
        centers = np.zeros(nb)
        centers[ok] = (mn[ok] + mx[ok]) / 2.0
        widths = np.zeros(nb)
        widths[ok] = mx[ok] - mn[ok] + 1.0
        tc = tmin + (np.arange(nb) + 0.5) * length / nb
        e = max(1, int(round(nb * config.end_fraction)))
        w_lo = widths[:e][ok[:e]].mean() if ok[:e].any() else np.inf
        w_hi = widths[-e:][ok[-e:]].mean() if ok[-e:].any() else np.inf
        sign = 1 if w_lo <= w_hi else -1      # +1: Spitze am kleinen t
        tip_w = min(w_lo, w_hi)
        order = np.arange(nb) if sign == 1 else np.arange(nb)[::-1]
        frac = (np.arange(nb) + 0.5) / nb if sign == 1 else 1.0 - (np.arange(nb) + 0.5) / nb
        use = ok & ((frac <= config.shaft_min_fraction) | (widths <= config.shaft_width_factor * max(tip_w, 1.0)))
        if use.sum() < 2:
            use = ok
        if use.sum() < 2:
            return None
        # Gerade n = a + b t durch die Abschnittsmitten
        b, a = np.polyfit(tc[use], centers[use], 1)
        u_new = u + b * v
        u_new /= np.linalg.norm(u_new)
        c = c + a * v
        q = pts - c
        u = u_new
    t = q @ u
    v = np.array([-u[1], u[0]])
    n = q @ v
    tmin, tmax = _robust_ends(t, config)
    length = tmax - tmin
    return c, u, tmin, tmax, length, float(len(pts)) / max(length, 1.0), widths_sign(t, n, tmin, tmax, config)


def _robust_ends(t: np.ndarray, config: DetectionConfig) -> tuple[float, float]:
    """Ende der Struktur nach Mindestbelegung: Ein einzelnes Rest- oder Schattenpixel verschiebt es nicht."""
    start = float(t.min())
    counts = np.bincount((t - start).astype(int))
    window = min(3, len(counts))
    occupied = np.nonzero(np.convolve(counts, np.ones(window, int), "valid") >= config.end_min_px)[0]
    if len(occupied) == 0:
        return start, float(t.max())
    return start + float(occupied[0]), min(float(t.max()), start + float(occupied[-1] + window))


def widths_sign(t, n, tmin, tmax, config) -> int:
    """Spitzenende nach dem endgültigen Fit: schmaleres Ende (+1: kleines t)."""
    length = tmax - tmin
    e = config.end_fraction * length
    lo, hi = t <= tmin + e, t >= tmax - e
    w_lo = np.ptp(n[lo]) if lo.any() else np.inf
    w_hi = np.ptp(n[hi]) if hi.any() else np.inf
    return 1 if w_lo <= w_hi else -1


def _structure_residual(pts, c, u, tmin, tmax, sign, config) -> float:
    """Anteil der Pixel im Schaftbereich, die weit außerhalb eines Dart-Bandes liegen (zweite Struktur)."""
    v = np.array([-u[1], u[0]])
    q = pts - c
    t, n = q @ u, q @ v
    length = tmax - tmin
    s = (t - tmin) if sign == 1 else (tmax - t)
    nb = max(3, int(length / config.slice_px))
    idx = np.clip((s / length * nb).astype(int), 0, nb - 1)
    mn = np.full(nb, np.inf)
    mx = np.full(nb, -np.inf)
    np.minimum.at(mn, idx, n)
    np.maximum.at(mx, idx, n)
    widths = np.where(np.isfinite(mn), mx - mn + 1.0, 0.0)
    e = max(1, int(nb * config.end_fraction))
    tip_w = max(float(widths[:e][widths[:e] > 0].mean()) if (widths[:e] > 0).any() else 1.0, 1.0)
    over = np.nonzero(widths > config.shaft_width_factor * tip_w)[0]
    flight = int(over[0]) if len(over) else nb
    zone = idx < flight
    if not zone.any():
        return 0.0
    out = zone & (np.abs(n) > config.shaft_width_factor * tip_w / 2.0)
    return float(out.sum()) / float(zone.sum())


def _forked(pts, c, u, tmin, config) -> bool:
    """Zwei Darts nebeneinander: Ihre Struktur läuft nur stellenweise zusammen, über große Teile der Länge bleibt quer
    zur Achse eine Lücke, die ein einzelner Dart nicht hat."""
    v = np.array([-u[1], u[0]])
    q = pts - c
    idx = np.maximum(((q @ u - tmin) / config.slice_px).astype(int), 0)
    nn = q @ v
    order = np.lexsort((nn, idx))
    idx, nn = idx[order], nn[order]
    same = idx[1:] == idx[:-1]
    hollow = np.unique(idx[1:][same & (np.diff(nn) >= config.fork_gap_px)])
    return len(hollow) >= config.fork_fraction * len(np.unique(idx))


def _detached_tip(labels, stats, count, best, tip, outward, config) -> list[np.ndarray]:
    """Abgetrennte Stücke im schmalen Band um die verlängerte Achse hinter dem Spitzenende. Zu kleine Stücke sind Rest-
    oder Schattenpixel."""
    side = np.array([-outward[1], outward[0]])
    pieces = []
    for label in range(1, count):
        area = int(stats[label, cv2.CC_STAT_AREA])
        if label == best or area < config.tip_piece_min_px:
            continue
        x0, y0, w, h = (int(stats[label, k]) for k in (cv2.CC_STAT_LEFT, cv2.CC_STAT_TOP,
                                                       cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT))
        ys, xs = np.nonzero(labels[y0:y0 + h, x0:x0 + w] == label)
        piece = np.column_stack([xs + x0, ys + y0]).astype(float)
        along, across = (piece - tip) @ outward, (piece - tip) @ side
        inside = (along >= 0.0) & (along <= config.tip_band_len_px) & (np.abs(across) <= config.tip_band_px)
        if inside.mean() >= config.tip_piece_inside:
            pieces.append(piece)
    return pieces


def _choose_tip_end(pts, c, u, tmin, tmax, sign, calibration, config):
    """Beide Enden prüfen: Das Ende, dessen Boardprojektion auf der Scheibe liegt, gewinnt. Liefert (Spitzenseite,
    Ende unklar, Boardpunkte beider Enden, Breiten beider Enden) oder None."""
    mm = calibration.to_board([c + tmin * u, c + tmax * u])
    if not np.all(np.isfinite(mm)):
        return None
    plausible = [float(np.hypot(*m)) <= config.plausible_radius_mm for m in mm]
    if not any(plausible):
        return None
    v = np.array([-u[1], u[0]])
    q = pts - c
    t, nn = q @ u, q @ v
    e = config.end_fraction * (tmax - tmin)
    w_lo = float(np.ptp(nn[t <= tmin + e])) + 1.0
    w_hi = float(np.ptp(nn[t >= tmax - e])) + 1.0
    tip_ambiguous = False
    if plausible[0] != plausible[1]:
        sign = 1 if plausible[0] else -1
    else:
        # beide plausibel: Breitenvergleich nur bei deutlichem Unterschied entscheidend
        tip_ambiguous = max(w_lo, w_hi) / min(w_lo, w_hi) < config.end_width_ratio
    return sign, tip_ambiguous, mm, w_lo, w_hi


def _texture_state(before, after, sel_rows, sel_cols, config) -> str:
    """"kept": Boardtextur bleibt erhalten (Beleuchtung); "unknown": Prüfung nicht aussagekräftig; sonst "lost"."""
    b = before[sel_rows, sel_cols].astype(float)
    a = after[sel_rows, sel_cols].astype(float)
    if a.ndim == 1:
        a, b = a[:, None], b[:, None]
    sat = np.all(a >= config.sat_high, axis=1) | np.all(a <= config.sat_low, axis=1)
    bg, ag = b.mean(axis=1), a.mean(axis=1)
    if sat.mean() > config.sat_fraction or ag.std() < config.const_after_std:
        return "unknown"
    if bg.std() < config.light_min_texture:
        return "unknown"  # flaches Board: Korrelation sagt nichts über Licht oder Dart
    corr = float(np.corrcoef(bg, ag)[0, 1])
    if corr >= config.light_corr:
        return "kept"
    return "lost" if corr < config.light_lost_corr else "unknown"  # Zwischenbereich: teilweise Textur, unklar


def observe_camera(before: np.ndarray, after: np.ndarray, calibration: CameraCalibration,
                   config: DetectionConfig = DetectionConfig()) -> CameraObservation:
    cid = calibration.camera_id
    if before.shape != after.shape:
        return _fail(cid, "keine_aenderung")
    mask = _foreground(before, after, config)
    total = cv2.countNonZero(mask)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        return _fail(cid, "keine_aenderung")
    areas = stats[1:, cv2.CC_STAT_AREA]
    best = int(np.argmax(areas)) + 1
    area = int(areas[best - 1])
    if total > config.max_area_px or area > config.max_area_px:
        return _fail(cid, "zu_gross", max(total, area))
    if area < config.noise_area_px:
        return _fail(cid, "keine_aenderung", area)
    if area < config.min_area_px:
        return _fail(cid, "zu_klein", area)
    x0, y0, w, h = (int(stats[best, k]) for k in (cv2.CC_STAT_LEFT, cv2.CC_STAT_TOP,
                                                  cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT))
    ys, xs = np.nonzero(labels[y0:y0 + h, x0:x0 + w] == best)
    texture = _texture_state(before, after, ys + y0, xs + x0, config)
    if texture == "kept":
        return _fail(cid, "lichtaenderung", area)
    pts = np.column_stack([xs + x0, ys + y0]).astype(float)
    fit = _fit_axis(pts, config)
    if fit is None:
        return _fail(cid, "nicht_laenglich", area)
    c, u, tmin, tmax, length, width, sign = fit
    if width <= 0 or length / width < config.min_elongation:
        return _fail(cid, "nicht_laenglich", area)

    ends = _choose_tip_end(pts, c, u, tmin, tmax, sign, calibration, config)
    if ends is None:
        return _fail(cid, "nicht_laenglich", area)
    sign = ends[0]
    pieces = _detached_tip(labels, stats, n, best, c + (tmin if sign == 1 else tmax) * u, -sign * u, config)
    if pieces:
        joined = np.vstack([pts, *pieces])
        refit = _fit_axis(joined, config)
        refined = None if refit is None else _choose_tip_end(joined, *refit[:4], refit[6], calibration, config)
        if refined is not None:
            pts, ends = joined, refined
            c, u, tmin, tmax, length = refit[:5]
    sign, tip_ambiguous, ends_mm, w_lo, w_hi = ends
    lo_mm, hi_mm = ends_mm
    t_tip, t_far = (tmin, tmax) if sign == 1 else (tmax, tmin)
    tip = c + t_tip * u
    far = c + t_far * u
    tip_px = (float(tip[0]), float(tip[1]))
    far_px = (float(far[0]), float(far[1]))
    mm = calibration.to_board([tip_px, far_px])
    ambiguous = (_structure_residual(pts, c, u, tmin, tmax, sign, config) > config.structure_residual
                 or _forked(pts, c, u, tmin, config)
                 or any(int(a) >= max(config.min_second_area_px, config.second_area_fraction * area) for i, a in enumerate(areas, 1) if i != best))
    return CameraObservation(cid, True, "mehrdeutig" if ambiguous else "ok", len(pts), tip_px, (tip_px, far_px),
                             (float(mm[0][0]), float(mm[0][1])),
                             ((float(mm[0][0]), float(mm[0][1])), (float(mm[1][0]), float(mm[1][1]))),
                             ambiguous, tip_ambiguous, texture == "unknown",
                             (float(lo_mm[0]), float(lo_mm[1])), (float(hi_mm[0]), float(hi_mm[1])), w_lo, w_hi)
