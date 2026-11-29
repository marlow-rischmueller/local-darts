"""P1.2b Objektveto: zusätzlicher Ablehnungsgrund für eine vom Nutzer ausgelöste Leerbildaufnahme.

Das Veto kann eine Aufnahme nur ablehnen, nie freigeben: ``ok`` heißt ausschließlich „kein Objekt im steckbaren
Board gefunden“, die Leerbestätigung bleibt beim Nutzer (E-63, E-73). Verfahren aus der PK-18e-Vorqualifizierung:
Registrierung gegen die Kalibrierreferenz K mit derselben SIFT-Driftbestimmung wie die Sitzungskompensation,
robustes globales Farbmodell K→aktuell, Restmaske mit Kantentoleranz; entschieden wird nur im Board bis
``VETO_MAX_RADIUS_MM``. Außerhalb (Zahlenring, Surround) zeigen reale Leerbilder große Reste (Parallaxe, Konturen),
dort entscheidet allein die Nutzerbestätigung; das Band 170–230 mm wird nur als Kennzahl ausgegeben.

Unprüfbare Fälle (Bild fehlt, Registrierung scheitert, Farbmodell außerhalb der Grenzen, Prüfraum nicht vollständig
im Bild) führen zum Veto: eine Bestätigung ohne Prüfung darf nicht als geprüft gelten.
Messgrundlage und Schwellenwahl: ``vision/tools/veto_measure.py`` und Bericht P1.2b.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

import cv2
import numpy as np

from ..calibration import CalibrationError, CameraCalibration, compensate
from ..calibration.board import BoardGeometry
from ..calibration.session import InsufficientDriftEvidence

# Prüfraum: gesamte steckbare Fläche (Doppelring außen 170 mm).
VETO_MAX_RADIUS_MM = BoardGeometry().double_outer_r
# Kennzahlenzonen (Boardebenen-Radius in mm); nur VETO-Zonen entscheiden.
INNER_RADIUS_MM = 0.98 * VETO_MAX_RADIUS_MM  # Schätzfläche des Farbmodells (wie Sitzungskompensation)
DIAG_MAX_RADIUS_MM = 230.0
ROI_MARGIN_PX = 8
# Restmaske (Vorqualifizierung PK-18e, unverändert übernommen).
RESIDUAL_THRESHOLD = 25  # Intensitätsstufen in einem Kanal außerhalb des 5×5-Min/Max der Vorhersage
EDGE_TOLERANCE_PX = 2
VALID_BORDER_PX = 2  # Abstand der Abbildung zum Rand des aktuellen Bildes
# Farbmodell.
FIT_ERODE_PX = 7
FIT_MIN_VALUE = 5
FIT_MAX_VALUE = 248
FIT_SAMPLES = 16000
FIT_ITERATIONS = 10
FIT_RESIDUAL_SCALE = 4.0
COLOR_DIAG_RANGE = (0.6, 1.4)
COLOR_OFFDIAG_MAX = 0.35
COLOR_OFFSET_MAX = 64.0
# Entscheidungsschwelle: größte zusammenhängende Restkomponente im Prüfraum (Pixel, 8er-Nachbarschaft).
# Gewählt aus einem Zwischenstand auf Live 21.11. (leer max. L=4, belegt min. L=578; sqrt(4*578)~48 -> 50). Abschluss-
# lauf run1 (alle Fälle inkl. Farbstich Capture 2): Live leer max. L=6 (Capture 2), belegt min. L=576; Datensätze
# 06.11. leer max. L=6, belegt min. L=595 -> Abstand ~8x/~11x (Messbericht `.local/p12b-veto/BERICHT.md`).
VETO_MIN_COMPONENT_PX = 50

ZONES = ("inner", "rim", "board", "ring170_230")  # board = inner ∪ rim = Prüfraum


@dataclass(frozen=True)
class ZoneMetric:
    n: int  # Restpixel gesamt
    l: int  # größte zusammenhängende Restkomponente


@dataclass(frozen=True)
class CameraVeto:
    camera_id: str
    veto: bool
    reason: str  # ok | objekt_im_board | bild_fehlt | registrierung_fehlgeschlagen | farbmodell_unplausibel | pruefraum_unvollstaendig
    detail: str = ""
    zones: dict[str, ZoneMetric] = field(default_factory=dict)
    drift_px: float | None = None
    color_bounds_ok: bool | None = None
    invalid_board_px: int = 0
    insufficient_drift_evidence: bool = False


@dataclass(frozen=True)
class ObjectVetoResult:
    decision: str  # "ok" | "veto"
    cameras: dict[str, CameraVeto]

    @property
    def vetoed_cameras(self) -> list[str]:
        return [cid for cid, c in self.cameras.items() if c.veto]


class VetoContext:
    """Vorbereitete Daten je Kamera (einmal je Kalibrierung): Referenz, Radiuskarte und Zonen im ROI."""

    def __init__(self, calibration: CameraCalibration, reference: np.ndarray):
        if reference is None or reference.ndim != 3 or reference.shape[2] != 3:
            raise CalibrationError("Referenzbild muss BGR sein")
        self.calibration = calibration
        self.reference = reference
        h, w = reference.shape[:2]
        ang = np.linspace(0.0, 2 * np.pi, 180, endpoint=False)
        ring = calibration.to_image(DIAG_MAX_RADIUS_MM * np.column_stack([np.sin(ang), np.cos(ang)]))
        x0 = int(max(0, np.floor(ring[:, 0].min()) - ROI_MARGIN_PX))
        y0 = int(max(0, np.floor(ring[:, 1].min()) - ROI_MARGIN_PX))
        x1 = int(min(w, np.ceil(ring[:, 0].max()) + ROI_MARGIN_PX + 1))
        y1 = int(min(h, np.ceil(ring[:, 1].max()) + ROI_MARGIN_PX + 1))
        if x1 - x0 < 16 or y1 - y0 < 16:
            raise CalibrationError("Prüfraum liegt nicht im Bild")
        self.roi = (x0, y0, x1, y1)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        pts = np.column_stack([xx.ravel(), yy.ravel()]).astype(float)
        self._undistorted = calibration.undistort(pts)
        v = calibration._inverse_homography @ np.vstack([self._undistorted.T, np.ones(len(pts))])
        with np.errstate(divide="ignore", invalid="ignore"):
            radius = np.hypot(v[0] / v[2], v[1] / v[2])
        # Punkte hinter der Projektionsebene (Vorzeichenwechsel) nie als Board werten.
        behind = v[2] * calibration._inverse_homography[2, 2] <= 0
        radius[~np.isfinite(radius) | behind] = np.inf
        self.radius = radius.reshape(y1 - y0, x1 - x0)
        self.zones = {
            "inner": self.radius <= INNER_RADIUS_MM,
            "rim": (self.radius > INNER_RADIUS_MM) & (self.radius <= VETO_MAX_RADIUS_MM),
            "board": self.radius <= VETO_MAX_RADIUS_MM,
            "ring170_230": (self.radius > VETO_MAX_RADIUS_MM) & (self.radius <= DIAG_MAX_RADIUS_MM),
        }
        # Prüfraum ganz im Referenzbild? Sonst wäre ein Teil der steckbaren Fläche nie prüfbar.
        board_ring = calibration.to_image(VETO_MAX_RADIUS_MM * np.column_stack([np.sin(ang), np.cos(ang)]))
        if (board_ring[:, 0].min() < 0 or board_ring[:, 1].min() < 0
                or board_ring[:, 0].max() > w - 1 or board_ring[:, 1].max() > h - 1):
            raise CalibrationError("steckbares Board liegt nicht vollständig im Bild")
        self.ref_roi = reference[y0:y1, x0:x1]
        self.fit_zone = cv2.erode(self.zones["inner"].astype(np.uint8),
                                  np.ones((FIT_ERODE_PX, FIT_ERODE_PX), np.uint8)) > 0

    @property
    def camera_id(self) -> str:
        return self.calibration.camera_id

    def align(self, frame: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
        """Aktuelles Bild in Referenzgeometrie (ROI); wirft CalibrationError bei unbelastbarer Registrierung."""
        session = compensate(self.calibration, self.reference, frame)
        v = session.correction @ np.vstack([self._undistorted.T, np.ones(len(self._undistorted))])
        mapped = (v[:2] / v[2]).T
        if self.calibration.projection is not None:
            mapped = self.calibration.projection.distort(mapped)
        x0, y0, x1, y1 = self.roi
        m = mapped.reshape(y1 - y0, x1 - x0, 2).astype(np.float32)
        h, w = frame.shape[:2]
        b = VALID_BORDER_PX
        valid = (m[..., 0] >= b) & (m[..., 0] < w - b) & (m[..., 1] >= b) & (m[..., 1] < h - b)
        aligned = cv2.remap(frame, m[..., 0], m[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        return aligned, valid, float(session.drift_px)


def _color_fit(ref: np.ndarray, cur: np.ndarray, fit_mask: np.ndarray) -> tuple[np.ndarray, bool, str]:
    mask = fit_mask & (ref.min(axis=2) > FIT_MIN_VALUE) & (ref.max(axis=2) < FIT_MAX_VALUE)
    mask &= (cur.min(axis=2) > FIT_MIN_VALUE) & (cur.max(axis=2) < FIT_MAX_VALUE)
    yy, xx = np.nonzero(mask)
    if len(xx) < 1000:
        return ref, False, f"zu wenige ungesättigte Farbstützpunkte ({len(xx)})"
    sel = np.arange(0, len(xx), max(1, len(xx) // FIT_SAMPLES))
    yy, xx = yy[sel], xx[sel]
    x = np.column_stack([ref[yy, xx].astype(float), np.ones(len(xx))])
    y = cur[yy, xx].astype(float)
    w = np.ones(len(x))
    coef = np.zeros((4, 3))
    for _ in range(FIT_ITERATIONS):
        sw = np.sqrt(w)[:, None]
        coef = np.linalg.lstsq(x * sw, y * sw, rcond=None)[0]
        err = np.max(np.abs(y - x @ coef), axis=1)
        w = np.minimum(1.0, FIT_RESIDUAL_SCALE / np.maximum(err, 1e-9))
    pred = np.clip(ref.astype(np.float32) @ coef[:3].astype(np.float32) + coef[3].astype(np.float32), 0, 255)
    diag = np.diag(coef[:3])
    off = coef[:3] - np.diag(diag)
    ok = bool(np.all((diag >= COLOR_DIAG_RANGE[0]) & (diag <= COLOR_DIAG_RANGE[1]))
              and np.all(np.abs(off) <= COLOR_OFFDIAG_MAX) and np.all(np.abs(coef[3]) <= COLOR_OFFSET_MAX))
    detail = "" if ok else "Farbmodell außerhalb der Grenzen: " + np.array2string(coef, precision=2)
    return pred.astype(np.uint8), ok, detail


def _residual(pred: np.ndarray, cur: np.ndarray) -> np.ndarray:
    k = np.ones((2 * EDGE_TOLERANCE_PX + 1, 2 * EDGE_TOLERANCE_PX + 1), np.uint8)
    high = cv2.dilate(pred, k).astype(np.int16)
    low = cv2.erode(pred, k).astype(np.int16)
    c = cur.astype(np.int16)
    return np.maximum(c - high, low - c).max(axis=2) >= RESIDUAL_THRESHOLD


def _metric(mask: np.ndarray) -> ZoneMetric:
    n = int(np.count_nonzero(mask))
    if n == 0:
        return ZoneMetric(0, 0)
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    return ZoneMetric(n, int(stats[1:, cv2.CC_STAT_AREA].max()))


def check_camera(ctx: VetoContext, frame: np.ndarray | None) -> CameraVeto:
    cid = ctx.camera_id
    if frame is None or frame.ndim != 3 or frame.shape[2] != 3:
        return CameraVeto(cid, True, "bild_fehlt", "kein BGR-Bild")
    try:
        aligned, valid, drift = ctx.align(frame)
    except CalibrationError as exc:
        return CameraVeto(cid, True, "registrierung_fehlgeschlagen", str(exc),
                          insufficient_drift_evidence=isinstance(exc, InsufficientDriftEvidence))
    pred, bounds_ok, detail = _color_fit(ctx.ref_roi, aligned, ctx.fit_zone & valid)
    residual = _residual(pred, aligned) & valid
    zones = {name: _metric(residual & ctx.zones[name]) for name in ZONES}
    invalid_board = int(np.count_nonzero(ctx.zones["board"] & ~valid))
    common = dict(zones=zones, drift_px=drift, color_bounds_ok=bounds_ok, invalid_board_px=invalid_board)
    if invalid_board:
        return CameraVeto(cid, True, "pruefraum_unvollstaendig",
                          f"{invalid_board} Boardpixel ohne Abbildung im aktuellen Bild", **common)
    if not bounds_ok:
        return CameraVeto(cid, True, "farbmodell_unplausibel", detail, **common)
    if zones["board"].l >= VETO_MIN_COMPONENT_PX:
        return CameraVeto(cid, True, "objekt_im_board",
                          f"Restkomponente {zones['board'].l} px ≥ {VETO_MIN_COMPONENT_PX} px", **common)
    return CameraVeto(cid, False, "ok", "", **common)


def evaluate_object_veto(frames: Mapping[str, np.ndarray | None],
                         contexts: Mapping[str, VetoContext]) -> ObjectVetoResult:
    """Prüft alle kalibrierten Kameras; eine widersprechende Kamera genügt für ``veto``. Nie eine Freigabe."""
    if not contexts:
        return ObjectVetoResult("veto", {})
    cameras = {cid: check_camera(ctx, frames.get(cid)) for cid, ctx in sorted(contexts.items())}
    return ObjectVetoResult("veto" if any(c.veto for c in cameras.values()) else "ok", cameras)


def prepare_contexts(calibrations: Mapping[str, CameraCalibration],
                     references: Mapping[str, np.ndarray]) -> dict[str, VetoContext]:
    return {cid: VetoContext(cal, references[cid]) for cid, cal in sorted(calibrations.items())}
