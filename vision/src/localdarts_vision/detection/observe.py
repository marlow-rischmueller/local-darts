"""PK-05 Teil a: Dart aus Vorher-/Nachher-Bild einer Kamera."""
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
        centers = np.where(ok, (mn + mx) / 2.0, 0.0)
        widths = np.where(ok, mx - mn + 1.0, 0.0)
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
    tmin, tmax = float(t.min()), float(t.max())
    length = tmax - tmin
    return c, u, tmin, tmax, length, float(len(pts)) / max(length, 1.0), widths_sign(t, n, tmin, tmax, config)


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
    idx = np.minimum((s / length * nb).astype(int), nb - 1)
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

    # Beide Enden prüfen: Das Ende, dessen Boardprojektion auf der Scheibe liegt, gewinnt.
    lo, hi = c + tmin * u, c + tmax * u
    mm = calibration.to_board([lo, hi])
    lo_mm, hi_mm = mm[0], mm[1]
    if not np.all(np.isfinite(mm)):
        return _fail(cid, "nicht_laenglich", area)
    plausible = [float(np.hypot(*m)) <= config.plausible_radius_mm for m in mm]
    tip_ambiguous = False
    v = np.array([-u[1], u[0]])
    q = pts - c
    t, nn = q @ u, q @ v
    e = config.end_fraction * length
    w_lo = float(np.ptp(nn[t <= tmin + e])) + 1.0
    w_hi = float(np.ptp(nn[t >= tmax - e])) + 1.0
    if not any(plausible):
        return _fail(cid, "nicht_laenglich", area)
    if plausible[0] != plausible[1]:
        sign = 1 if plausible[0] else -1
    else:
        # beide plausibel: Breitenvergleich nur bei deutlichem Unterschied entscheidend
        tip_ambiguous = max(w_lo, w_hi) / min(w_lo, w_hi) < config.end_width_ratio
    t_tip, t_far = (tmin, tmax) if sign == 1 else (tmax, tmin)
    tip = c + t_tip * u
    far = c + t_far * u
    tip_px = (float(tip[0]), float(tip[1]))
    far_px = (float(far[0]), float(far[1]))
    mm = calibration.to_board([tip_px, far_px])
    ambiguous = (_structure_residual(pts, c, u, tmin, tmax, sign, config) > config.structure_residual
                 or any(int(a) >= max(config.min_second_area_px, config.second_area_fraction * area) for i, a in enumerate(areas, 1) if i != best))
    return CameraObservation(cid, True, "mehrdeutig" if ambiguous else "ok", area, tip_px, (tip_px, far_px),
                             (float(mm[0][0]), float(mm[0][1])),
                             ((float(mm[0][0]), float(mm[0][1])), (float(mm[1][0]), float(mm[1][1]))),
                             ambiguous, tip_ambiguous, texture == "unknown",
                             (float(lo_mm[0]), float(lo_mm[1])), (float(hi_mm[0]), float(hi_mm[1])), w_lo, w_hi)
