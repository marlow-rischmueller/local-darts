"""Deterministischer Offline-Fit aus Ringmittellinien und Sektorübergängen.

Beobachtungen liefern ausschließlich Normalbedingungen, keine künstlichen
zweidimensionalen Korrespondenzen. Die CV hält zusammenhängende Sektoren zurück.
Die Messung betrifft sichtbare Farbkanten, keine unabhängig vermessenen Drähte.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, replace
from enum import Enum

import cv2
import numpy as np

from .board import BoardGeometry
from .model import CalibrationError, CameraCalibration, RadialProjection

CENTER_PX = (640.0, 360.0)
SCALE_PX = 640.0
HUBER_MM = 1.5


class FitStatus(Enum):
    ANGENOMMEN = "angenommen"
    ABGELEHNT = "abgelehnt"


@dataclass(frozen=True)
class FitResult:
    status: FitStatus
    calibration: CameraCalibration | None
    details: str
    report: dict


def _sample(signal, points):
    p = np.asarray(points, np.float32)
    return cv2.remap(signal, p[:, 0].reshape(1, -1), p[:, 1].reshape(1, -1),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                     borderValue=float("nan")).ravel()


def _crossing(x, y, i, level):
    return float(x[i] + (x[i+1] - x[i])*(level - y[i])/(y[i+1] - y[i]))


def _extract(frame, start, geometry):
    """Half-height ring pairs, midpoint in the start chart; wire half-height."""
    img = cv2.GaussianBlur(frame.astype(np.float32), (0, 0), .65)
    rg, gray = img[:, :, 2] - img[:, :, 1], img.mean(axis=2)
    rows = []
    rings = ((geometry.triple_inner_r, geometry.triple_outer_r),
             (geometry.double_inner_r, geometry.double_outer_r))
    for sector in range(20):
        for lo, hi in rings:
            # A wide window makes the start-shift guard observable, rather than
            # silently hiding a displaced board behind a narrow search window.
            radii = np.arange(lo - 40., hi + 40., .08)
            for off in (-6., -3., 0., 3., 6.):
                angle = np.deg2rad(18*sector + off)
                ray = np.column_stack((radii*np.sin(angle), radii*np.cos(angle)))
                y = _sample(rg, start.to_image(ray))*(1 if sector % 2 == 0 else -1)
                if not np.isfinite(y).all():
                    continue
                base = float(np.median(np.r_[y[:25], y[-25:]]))
                peak = float(np.quantile(y, .97))
                if peak - base < 18:
                    continue
                level = (base + peak)/2
                inside = y > level
                starts = np.flatnonzero(~inside[:-1] & inside[1:])
                ends = np.flatnonzero(inside[:-1] & ~inside[1:])
                candidates = [(i, j) for i in starts for j in ends
                              if j > i and 3 < radii[j] - radii[i] < 17]
                if not candidates:
                    continue
                i, j = min(candidates, key=lambda ij: abs((radii[ij[0]] + radii[ij[1]])/2 - (lo+hi)/2))
                midpoint = (_crossing(radii, y, i, level) + _crossing(radii, y, j, level))/2
                pixel = start.to_image([[midpoint*np.sin(angle), midpoint*np.cos(angle)]])[0]
                rows.append((pixel, True, (lo+hi)/2, angle, sector))
        for radius in (40., 65., 85., 125., 145., 155.):
            offsets = np.arange(-7., 7.001, .04)
            angles = np.deg2rad(18*sector + 9 + offsets)
            pixel = start.to_image(np.column_stack((radius*np.sin(angles), radius*np.cos(angles))))
            y = _sample(gray, pixel)
            left, right = float(np.median(y[:60])), float(np.median(y[-60:]))
            if not np.isfinite(y).all() or abs(right-left) < 35:
                continue
            profile = (y-left)/(right-left)
            state, transitions = 0, 0
            for value in profile:
                if state == 0 and value > .75:
                    state, transitions = 1, transitions+1
                elif state == 1 and value < .25:
                    state, transitions = 0, transitions+1
            if transitions != 1 or state != 1:
                continue
            ks = np.flatnonzero((profile[:-1] <= .5) & (profile[1:] > .5))
            if not len(ks):
                continue
            k = min(ks, key=lambda k: abs(offsets[k]))
            a = np.deg2rad(18*sector + 9 + _crossing(offsets, profile, k, .5))
            px = start.to_image([[radius*np.sin(a), radius*np.cos(a)]])[0]
            rows.append((px, False, radius, np.deg2rad(18*sector+9), sector))
    return rows


def _arrays(rows):
    return (np.array([r[0] for r in rows]), np.array([r[1] for r in rows]),
            np.array([r[2] for r in rows]), np.array([r[3] for r in rows]))


def _residual(calibration, data):
    pixels, ring, radius, angle = data
    b = calibration.to_board(pixels)
    return np.where(ring, np.linalg.norm(b, axis=1)-radius,
                    b[:, 0]*np.cos(angle)-b[:, 1]*np.sin(angle))


def _optimize(start, data):
    # Board units /170 and image units /640 keep numerical derivatives scaled.
    base = np.diag([1/640, 1/640, 1]) @ start.mapping_homography @ np.diag([170., 170., 1])
    base = base/base[2, 2]
    p = np.zeros(9)
    p[8] = 0.0 if start.projection is None else start.projection.k1

    def candidate(params):
        matrix = base.copy()
        matrix.flat[:8] += params[:8]
        h = np.diag([640., 640., 1]) @ matrix @ np.diag([1/170, 1/170, 1])
        return replace(start, projection=RadialProjection(h, CENTER_PX, SCALE_PX, float(params[8])))

    def loss(r):
        return np.sum(np.where(abs(r) <= HUBER_MM, r*r, 2*HUBER_MM*abs(r)-HUBER_MM**2))

    damping = .003
    for _ in range(55):
        r = _residual(candidate(p), data)
        w = 1/np.maximum(1, abs(r)/HUBER_MM)
        jac = []
        for j in range(len(p)):
            pp = p.copy()
            pp[j] += 1e-5
            jac.append((_residual(candidate(pp), data)-r)/1e-5)
        a = np.array(jac).T
        normal = a.T @ (w[:, None]*a)
        step = np.linalg.solve(normal + damping*np.diag(np.maximum(np.diag(normal), 1)), a.T @ (w*r))
        trial = p-step
        try:
            rr = _residual(candidate(trial), data)
        except CalibrationError:
            rr = np.full_like(r, np.inf)
        if np.isfinite(rr).all() and loss(rr) < loss(r):
            p = trial
            damping = max(1e-8, damping/3)
            if np.linalg.norm(step) < 1e-7:
                break
        else:
            damping *= 8
            if damping > 1e12:
                break
    return candidate(p)


def fit_projection(images, start: CameraCalibration, geometry: BoardGeometry, *,
                   max_start_shift_mm=10.0, min_sectors=14) -> FitResult:
    """Fit H_u und k1, feste c/s, k2=0; kein Dateizugriff und keine Kameras."""
    report = {"image_hashes": [], "parameters": {"center_px": list(CENTER_PX), "scale_px": SCALE_PX,
              "k2": 0.0, "huber_mm": HUBER_MM, "max_start_shift_mm": max_start_shift_mm,
              "min_sectors": min_sectors}, "geometry": {**asdict(geometry),
              "convention": "ring_midlines_and_sector_transitions_v1"}}

    def reject(reason):
        return FitResult(FitStatus.ABGELEHNT, None, reason, report)

    if not np.isfinite(max_start_shift_mm) or max_start_shift_mm <= 0 or not 1 <= min_sectors <= 20:
        return reject("Ungültige Fitgrenzen für Startversatz oder Sektorabdeckung")
    ordered = []
    for image in images:
        if (not isinstance(image, np.ndarray) or image.dtype != np.uint8
                or image.shape != (start.image_size[1], start.image_size[0], 3)):
            return reject("Leerbilder müssen BGR-uint8 mit der kalibrierten Bildgröße sein")
        ordered.append((hashlib.sha256(image.tobytes()).hexdigest(), image))
    ordered.sort(key=lambda item: item[0])
    report["image_hashes"] = [key for key, _ in ordered]
    if not ordered:
        return reject("Keine Leerbilder für die Sektorabdeckung")
    per_image = [_extract(image, start, geometry) for _, image in ordered]
    rows = [row for observations in per_image for row in observations]
    # Require radial AND tangential observations per sector, not a few pixels
    # with many repeated frames masquerading as spatial coverage.
    covered = [s for s in range(20) if sum(r[4] == s and r[1] for r in rows) >= 3
               and any(r[4] == s and not r[1] for r in rows)]
    report["sectors_used"] = covered
    radial_coverage = [s for s in range(20) if sum(r[4] == s and r[1] for r in rows) >= 3]
    if len(radial_coverage) < min_sectors:
        return reject(f"Sektorabdeckung zu gering: {len(covered)}/20")
    try:
        cal = _optimize(start, _arrays(rows))
        angles = np.deg2rad(np.arange(0., 360., 3.))
        support = np.vstack(([[0., 0.]], *[np.column_stack((r*np.sin(angles), r*np.cos(angles)))
                                          for r in (35., 80., 125., geometry.double_outer_r)]))
        shift = float(np.linalg.norm(start.to_board(cal.to_image(support))-support, axis=1).max())
        report["max_start_shift_mm"] = shift
        if shift > max_start_shift_mm:
            return reject(f"Startversatz {shift:.3f} mm überschreitet {max_start_shift_mm:.3f} mm")
        if len(covered) < min_sectors:
            return reject(f"Sektorabdeckung mit radialen und tangentialen Kanten zu gering: {len(covered)}/20")
        folds = []
        # Each image gets its own training fit: repeated images never enter
        # another image's training fold. Aggregate errors with equal point weight.
        for first in range(0, 20, 4):
            held = list(range(first, first+4))
            radial_errors, old_errors = [], []
            for observations in per_image:
                train = _arrays([r for r in observations if r[4] not in held])
                test_rows = [r for r in observations if r[4] in held]
                if not len(train[0]) or not test_rows:
                    return reject("Sektorabdeckung für räumliche Kreuzvalidierung zu gering")
                test = _arrays(test_rows)
                fitted = _optimize(start, train)
                radial_errors.extend(_residual(fitted, test))
                # Contract: unchanged legacy H, evaluated on identical held-out edges.
                old_errors.extend(_residual(replace(start, projection=None), test))
            folds.append({"held_out_sectors": held,
                          "rms_mm": float(np.sqrt(np.mean(np.square(radial_errors)))),
                          "homography_rms_mm": float(np.sqrt(np.mean(np.square(old_errors))))})
        report["cross_validation"] = {"folds": folds,
            "rms_mm": float(np.sqrt(np.mean([f["rms_mm"]**2 for f in folds]))),
            "homography_rms_mm": float(np.sqrt(np.mean([f["homography_rms_mm"]**2 for f in folds])))}
        report["parameters"].update(k1=cal.projection.k1, model=cal.projection.model)
        report["normal_rms_mm"] = float(np.sqrt(np.mean(_residual(cal, _arrays(rows))**2)))
        return FitResult(FitStatus.ANGENOMMEN, cal, "Fit angenommen; sichtbare Kanten, keine absolute Treffergüte", report)
    except (CalibrationError, np.linalg.LinAlgError, ValueError) as exc:
        return reject(f"Startmodell/Fit nicht belastbar: {exc}")
