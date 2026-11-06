"""Orientierungsprüfung anhand der Rot/Grün-Abfolge der Doppel- und Triple-Ringe."""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np

from .board import SEGMENT_ORDER, BoardGeometry, sector_point
from .geometry import (
    MAX_ABSOLUTE_ERROR_MM,
    MAX_BASELINE_DELTA_MM,
    CalibrationBaseline,
    _brightness,
    _exposure_scale,
    baseline_matches,
    change_from_baseline,
    measure_geometry,
)
from .model import CameraCalibration

# Prüfpunkte je Sektor (Radien in mm, Winkel relativ zur Sektormitte).
# Ringproben liegen RING_MARGIN_MM innerhalb der Ringkanten (innere und äußere Grenze getrennt je Ring);
# Einzelfeldproben liegen SINGLE_MARGIN_MM außerhalb der Ringkanten und dürfen nicht ringfarben sein.
# Winkel +-7 Grad liegen 2 Grad vor den Sektorgrenzen: so wird auch der Farbwechsel an den Grenzen geprüft.
RING_MARGIN_MM = 3.0
SINGLE_MARGIN_MM = 7.0
RING_ARC_OFFSETS_DEG = (-7.0, 0.0, 7.0)
SINGLE_ARC_OFFSETS_DEG = (-4.0, 4.0)
REFERENCE_SINGLE_RADII_MM = (60.0, 135.0)  # Mitte der Einzelfelder als lokale Vergleichsfarbe
BLUR_SIGMA_PX = 1.0
# Die Schwelle für "Ring ist rot/grün" ist relativ zum gemessenen Ringkontrast (belichtungsunabhängig),
# mit absolutem Mindestkontrast, damit einfarbige oder leere Bilder nie bestehen.
RELATIVE_CONTRAST = 0.4  # Anteil des medianen Ring-gegen-Einzelfeld-Unterschieds
MIN_CONTRAST_FLOOR = 15.0  # absoluter Mindestunterschied (R-G, 8-Bit-Skala)
SINGLE_MAX_FRACTION = 0.5  # Einzelfeldproben dürfen höchstens so stark abweichen wie dieser Anteil der Schwelle
MIN_AGREEMENT = 0.85  # Anteil bestandener Prüfpunkte
# Kantenanpassung: scheinbare Ringkanten je Sektor gegen das Modell, daraus gemeinsame Verschiebung (dx, dy)
# und je Kante ein konstanter Versatz (Drahthöhe/Parallaxe). Gemessene echte Kalibrierungen (05.11.2026) zeigen
# Verschiebungen bis 3,6 mm und Kantenversätze bis 3,1 mm; die Grenzen liegen darüber.
EDGE_PROFILE_PAD_MM = 8.0
EDGE_PROFILE_STEP_MM = 0.1
EDGE_ARC_OFFSETS_DEG = (-4.0, 0.0, 4.0)
EDGE_BLUR_SIGMA_PX = 0.8
EDGE_MIN_CONTRAST = 30.0
EDGE_MIN_VALID_FRACTION = 0.7
MAX_TRANSLATION_MM = 4.5
MAX_EDGE_BIAS_MM = 4.5
MAX_EDGE_RMS_MM = 1.5
# Gemeinsamer Fehler am Doppelaußenrand (Radius 170 mm): schlimmste Abweichung über alle Winkel
# = |Verschiebung| + |Versatz der äußeren Doppelkante|. Gemessen: echte Kalibrierungen höchstens 4,4 mm,
# Gegenfall translation(3,0) + Skalierung 1,015: 5,4 mm.
MAX_COMBINED_ERROR_MM = 5.0


class CalibrationStatus(Enum):
    GUELTIG = "gueltig"
    GESPIEGELT = "gespiegelt"
    ORIENTIERUNG_UNKLAR = "orientierung_unklar"
    DRIFT = "drift"
    UNGUELTIG = "ungueltig"


@dataclass(frozen=True)
class ValidationResult:
    status: CalibrationStatus
    rotation_steps: int | None
    details: str
    geometry_error_mm: float | None = None
    baseline_used: bool = False


def is_mirrored(calibration: CameraCalibration) -> bool:
    """True, wenn 20 -> 6 -> 3 im Bild gegen den Uhrzeigersinn umläuft."""
    a, b, c = calibration.to_image(np.array([sector_point(n, 100.0) for n in (20, 6, 3)]))
    cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
    return bool(cross < 0.0)  # Bild-y zeigt nach unten: positiv = im Uhrzeigersinn


def _ring_edges(geometry: BoardGeometry) -> list[tuple[float, float]]:
    return [
        (geometry.triple_inner_r, geometry.triple_outer_r),
        (geometry.double_inner_r, geometry.double_outer_r),
    ]


def _probe_layout(geometry: BoardGeometry):
    """Liefert (Punkte_mm, Sektorposition, Art) mit Art 'ring', 'single' oder 'ref'."""
    pts, pos, kind = [], [], []
    for i in range(len(SEGMENT_ORDER)):
        def add(r: float, off: float, k: str) -> None:
            a = math.radians(18.0 * i + off)
            pts.append((r * math.sin(a), r * math.cos(a)))
            pos.append(i)
            kind.append(k)

        for inner, outer in _ring_edges(geometry):
            for r in (inner + RING_MARGIN_MM, (inner + outer) / 2.0, outer - RING_MARGIN_MM):
                for off in RING_ARC_OFFSETS_DEG:
                    add(r, off, "ring")
            for r in (inner - SINGLE_MARGIN_MM, outer + SINGLE_MARGIN_MM):
                if r < geometry.double_outer_r:
                    for off in SINGLE_ARC_OFFSETS_DEG:
                        add(r, off, "single")
        for r in REFERENCE_SINGLE_RADII_MM:
            for off in SINGLE_ARC_OFFSETS_DEG:
                add(r, off, "ref")
    return np.array(pts), np.array(pos), np.array(kind)


@dataclass(frozen=True)
class RingFit:
    translation_mm: tuple[float, float]
    edge_bias_mm: tuple[float, float, float, float]  # Triple innen/außen, Doppel innen/außen
    rms_mm: float
    valid_fraction: float


def fit_ring_edges(
    calibration: CameraCalibration, frame: np.ndarray, geometry: BoardGeometry = BoardGeometry()
) -> RingFit:
    """Passt die scheinbaren Kanten von Triple- und Doppelring je Sektor an Modell + Verschiebung an."""
    img = cv2.GaussianBlur(frame.astype(np.float32), (0, 0), EDGE_BLUR_SIGMA_PX)
    bright = _brightness(img)
    scale = _exposure_scale(calibration, bright)  # Belichtungsnormierung
    signals = ((img[..., 2] - img[..., 1]) * scale, bright * scale)  # Rot/Grün, ersatzweise Helligkeit (Sättigung)
    rows, ys, expected = [], [], 0
    for ring, (lo, hi) in enumerate(_ring_edges(geometry)):
        radii = np.arange(lo - EDGE_PROFILE_PAD_MM, hi + EDGE_PROFILE_PAD_MM, EDGE_PROFILE_STEP_MM)
        centre = (lo + hi) / 2.0
        pad = int(round(1.0 / EDGE_PROFILE_STEP_MM))
        for i in range(len(SEGMENT_ORDER)):
            for off in EDGE_ARC_OFFSETS_DEG:
                expected += 2
                phi = math.radians(18.0 * i + off)
                pts = calibration.to_image(np.stack([radii * math.sin(phi), radii * math.cos(phi)], axis=1))
                pts = pts.astype(np.float32)
                prof = mid = out = None
                for sig in signals:
                    cand = cv2.remap(
                        sig, pts[:, 0].reshape(-1, 1), pts[:, 1].reshape(-1, 1), cv2.INTER_LINEAR,
                        borderMode=cv2.BORDER_CONSTANT, borderValue=np.nan,
                    ).ravel()
                    if not np.all(np.isfinite(cand)):
                        continue
                    c_mid = cand[np.abs(radii - centre) < 1.5].mean()
                    c_out = np.r_[cand[:pad * 2], cand[-pad * 2:]].mean()
                    if abs(c_mid - c_out) >= EDGE_MIN_CONTRAST:
                        prof, mid, out = cand, c_mid, c_out
                        break
                if prof is None:
                    continue
                above = np.where((prof - (mid + out) / 2.0) * np.sign(mid - out) > 0)[0]
                if len(above) == 0:
                    continue
                for k, (edge, model) in enumerate(((radii[above[0]], lo), (radii[above[-1]], hi))):
                    row = np.zeros(6)
                    row[2 * ring + k] = 1.0
                    row[4], row[5] = math.sin(phi), math.cos(phi)
                    rows.append(row)
                    ys.append(edge - model)
    if len(ys) < 8:
        return RingFit((0.0, 0.0), (0.0,) * 4, float("inf"), len(ys) / expected)
    a, y = np.array(rows), np.array(ys)
    x, *_ = np.linalg.lstsq(a, y, rcond=None)
    rms = float(np.sqrt(np.mean((y - a @ x) ** 2)))
    return RingFit((float(x[4]), float(x[5])), tuple(float(v) for v in x[:4]), rms, len(ys) / expected)


def _fit_problem(fit: RingFit) -> str | None:
    if fit.valid_fraction < EDGE_MIN_VALID_FRACTION:
        return f"Ringkanten nur zu {fit.valid_fraction:.0%} erkennbar"
    shift = math.hypot(*fit.translation_mm)
    if shift > MAX_TRANSLATION_MM:
        return f"Ringe um {shift:.1f} mm gegen das Modell verschoben"
    if max(abs(b) for b in fit.edge_bias_mm) > MAX_EDGE_BIAS_MM:
        return "Ringradien weichen zu stark ab (Skalierung/Geometrie)"
    combined = shift + abs(fit.edge_bias_mm[3])
    if combined > MAX_COMBINED_ERROR_MM:
        return f"Gemeinsamer Fehler am Doppelaußenrand {combined:.1f} mm (Verschiebung + Skalierung)"
    if fit.rms_mm > MAX_EDGE_RMS_MM:
        return f"Ringkanten uneinheitlich (RMS {fit.rms_mm:.1f} mm)"
    return None


def _samples(calibration: CameraCalibration, frame: np.ndarray, pts_mm: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    img = cv2.GaussianBlur(frame.astype(np.float32), (0, 0), BLUR_SIGMA_PX)
    h, w = img.shape[:2]
    px = np.round(calibration.to_image(pts_mm)).astype(int)
    inside = (px[:, 0] >= 0) & (px[:, 0] < w) & (px[:, 1] >= 0) & (px[:, 1] < h)
    values = np.zeros(len(pts_mm))
    xs, ys = px[inside, 0], px[inside, 1]
    values[inside] = img[ys, xs, 2] - img[ys, xs, 1]  # BGR: R - G
    return values, inside


def probe_pass_fractions(
    calibration: CameraCalibration, frame: np.ndarray, geometry: BoardGeometry = BoardGeometry()
) -> tuple[float, float]:
    """Anteil bestandener Prüfpunkte für das Muster (gerade Position rot) und das invertierte Muster."""
    pts, pos, kind = _probe_layout(geometry)
    values, inside = _samples(calibration, frame, pts)
    n = len(SEGMENT_ORDER)
    ref = np.zeros(n)
    for i in range(n):
        m = (pos == i) & (kind == "ref") & inside
        ref[i] = float(np.median(values[m])) if m.any() else 0.0
    diff = values - ref[pos]
    sign = np.where(pos % 2 == 0, 1.0, -1.0)
    is_ring, is_single = kind == "ring", kind == "single"
    ring_diffs = np.abs(diff[inside & is_ring])
    threshold = max(MIN_CONTRAST_FLOOR, RELATIVE_CONTRAST * float(np.median(ring_diffs))) if len(ring_diffs) else np.inf
    single_ok = inside & is_single & (np.abs(diff) <= SINGLE_MAX_FRACTION * threshold)
    fractions = []
    for flip in (1.0, -1.0):
        ring_ok = inside & is_ring & (diff * sign * flip >= threshold)
        fractions.append(float((ring_ok.sum() + single_ok.sum()) / (is_ring.sum() + is_single.sum())))
    return fractions[0], fractions[1]


def validate_orientation(
    calibration: CameraCalibration,
    frame: np.ndarray,
    mirrored_input: bool = False,
    baseline: CalibrationBaseline | None = None,
) -> ValidationResult:
    """Prüft Spiegelung, Ringgeometrie und Rot/Grün-Abfolge.

    `mirrored_input=True` erklärt, dass das Bild nachweislich gespiegelt ist und die Homographie die
    Spiegelung umrechnet (SYS-10). Stimmen Homographie und Erklärung nicht überein, gilt GESPIEGELT.
    Grenze: Drehungen um gerade Sektorzahlen sind farblich nicht erkennbar. Die Geometriemessung erkennt
    Veränderung gegenüber dem Basiswert (`baseline`), sie beweist keine absolute Genauigkeit; ohne Basiswert
    gilt die absolute Grenze `MAX_ABSOLUTE_ERROR_MM`.
    """
    if frame is None or frame.ndim != 3 or frame.shape[2] < 3 or frame.size == 0:
        return ValidationResult(CalibrationStatus.UNGUELTIG, None, "Farbbild (BGR) erforderlich")
    if baseline is not None and not baseline_matches(baseline, calibration):
        return ValidationResult(CalibrationStatus.UNGUELTIG, None, "Basiswert gehört zu einer anderen Kalibrierung")
    if is_mirrored(calibration) != mirrored_input:
        return ValidationResult(
            CalibrationStatus.GESPIEGELT,
            None,
            f"Homographie gespiegelt={is_mirrored(calibration)}, Bild als gespiegelt erklärt={mirrored_input}",
        )
    normal, flipped = probe_pass_fractions(calibration, frame)
    if normal >= MIN_AGREEMENT:
        problem = _fit_problem(fit_ring_edges(calibration, frame))
        if problem is not None:
            return ValidationResult(CalibrationStatus.ORIENTIERUNG_UNKLAR, None, problem)
        m = measure_geometry(calibration, frame)
        if m.geometry_error_mm is None:
            return ValidationResult(
                CalibrationStatus.ORIENTIERUNG_UNKLAR,
                None,
                f"nur {m.sectors_used} Sektoren für die Geometriemessung auswertbar",
            )
        used = baseline is not None
        if baseline is not None:
            change = change_from_baseline(baseline, m)
            if change is None:
                return ValidationResult(
                    CalibrationStatus.ORIENTIERUNG_UNKLAR, None, "zu wenige Sektoren für den Vergleich mit dem Basiswert",
                    m.geometry_error_mm, used,
                )
            failed, what = change > MAX_BASELINE_DELTA_MM, (
                f"Geometrie weicht um {change:.1f} mm vom Basiswert ab (Grenze {MAX_BASELINE_DELTA_MM:.1f} mm)"
            )
        else:
            failed, what = m.geometry_error_mm > MAX_ABSOLUTE_ERROR_MM, (
                f"Geometriefehler {m.geometry_error_mm:.1f} mm über absoluter Grenze {MAX_ABSOLUTE_ERROR_MM:.1f} mm"
            )
        if failed:
            return ValidationResult(CalibrationStatus.ORIENTIERUNG_UNKLAR, None, what, m.geometry_error_mm, used)
        return ValidationResult(
            CalibrationStatus.GUELTIG,
            0,
            f"Ringe und Farbmuster passen ({normal:.0%}), Geometriefehler {m.geometry_error_mm:.1f} mm",
            m.geometry_error_mm,
            used,
        )
    if flipped >= MIN_AGREEMENT:
        return ValidationResult(
            CalibrationStatus.ORIENTIERUNG_UNKLAR,
            1,
            "Farbmuster um eine ungerade Sektorzahl verdreht (genaue Zahl farblich nicht bestimmbar)",
        )
    return ValidationResult(
        CalibrationStatus.ORIENTIERUNG_UNKLAR,
        None,
        f"Ringgeometrie/Farbmuster stimmt nicht (Übereinstimmung {normal:.0%}, invertiert {flipped:.0%})",
    )
