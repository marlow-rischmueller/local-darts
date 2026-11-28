"""PK-05 Teil b: Zustandsautomat über Bildsätze. Deterministisch; Zeiten kommen vom Aufrufer.

`feed` vergleicht Bildsätze wie die Aufnahmesitzung (PK-11, PK-05f): Kantenlänge geviertelt (Flächenmittel), Gaußfilter
5×5, dann zählen Pixel, deren stärkster Farbkanal über `motion_threshold` abweicht. Außerhalb der Board-Umgebung
muss die Änderung in demselben Kanal auch einen gleichgerichteten Hochpassrest haben. Das mittelt das Sensorrauschen
echter Kameras weg; Max-Pooling hätte es verstärkt und nie Ruhe zugelassen. Die Leerprüfung läuft in voller Auflösung bei jedem Bildsatz.
Sie begrenzt Summe und größte zusammenhängende Fläche der Pixel um das Board, die außerhalb des Wertebereichs der Referenz in ihrer direkten
Umgebung liegen: So bleibt eine Lageverschiebung der Kanten um bis zu `empty_tolerance_px` folgenlos, ein Dart oder
eine Lichtänderung nicht. Die teure Auswertung läuft nur einmal nach `settle_s` Ruhe. Sie darf 150 ms dauern, wenn der
Aufrufer den nächsten Bildsatz überspringt; der Automat puffert nichts.
"""
from __future__ import annotations

import dataclasses
import itertools
import math
from dataclasses import dataclass, field
from enum import Enum

import cv2
import numpy as np

from ..calibration import CalibrationError, CameraCalibration, SessionCalibration, segment_at, wire_distance_mm
from .config import DetectionConfig
from .fuse import DartQuality, FusedDart, fuse
from .observe import CameraObservation, _dart_length_px, observe_camera

Frames = dict[str, np.ndarray]
Axis = tuple[tuple[float, float], tuple[float, float]]


MOTION_MIN_PX = 40
STRUCTURED_MOTION_THRESHOLD_RATIO = 5 / 6  # Der Hochpass dämpft auch schmale, kontrastarme Objektkanten.


class BoardObservation(Enum):
    LEER = "leer"
    BELEGT = "belegt"
    TEILENTNAHME = "teilentnahme"
    UNBEKANNT = "unbekannt"


@dataclass(frozen=True)
class _MotionCount:
    changed_px: int
    roi_px: int
    structured_outside_px: int = 0
    comparable: bool = True

    def moved(self, minimum: int) -> bool:
        return not self.comparable or self.changed_px + self.structured_outside_px >= minimum


@dataclass(frozen=True)
class MachineConfig:
    settle_s: float = 0.3                # so lange ohne Bewegung, bevor ausgewertet wird
    empty_confirm_s: float = 1.0         # so lange ununterbrochen ruhig und vollständig geprüft leer für LEER
    max_frame_gap_s: float = 1.0         # größere Lücke zwischen Bildsätzen unterbricht Ruhe und Bestätigung
    scale_divisor: int = 4               # Kantenlänge, um die das Graubild der Bewegungsprüfung verkleinert wird
    motion_threshold: int = 12           # Differenz im geglätteten, verkleinerten Bild, ab der ein Pixel als geändert gilt
    motion_min_px: int = MOTION_MIN_PX   # so viele geänderte Pixel im verkleinerten Bild je Kamera gelten als Bewegung
    empty_max_full_px: int = 60          # strenge Summengrenze bei unerklärter Struktur
    empty_max_blob_px: int = 48          # Messung PK-16c: leer max. 14, belegt min. 198; beidseitig Faktor 3
    empty_max_total_px: int = 600        # zusätzliche Summensicherung; Messlücke zum belegten Minimum siehe PK-05e
    empty_tolerance_px: int = 2          # so weit dürfen Kanten gegenüber der Referenz wandern (gemessen bis 1,1 px, Vertrag 1,5 px)
    empty_radius_mm: float = 350.0       # Zahlenring und Surround gehören zur sicherheitsrelevanten Prüffläche
    stale_after_s: float = 5.0           # ruhige Abweichung ohne bekannte Dartprojektion: Referenz veraltet
    removal_min_px: int = 150            # so viel Dart-Fläche muss je Kamera verschwinden
    removal_min_cameras: int = 2         # in so vielen Kameras muss sie verschwinden
    multi_structure_cameras: int = 1     # ab so vielen Kameras mit mehreren Strukturen: UNSICHER
    tip_window_px: int = 8               # halbe Fensterbreite um eine bekannte Spitze im Bild
    presence_min: float = 0.6            # Anteil der gespeicherten Dart-Projektion, der noch belegt sein muss
    mix_width_ratio: float = 1.2         # Struktur an der Spitze so viel breiter als zuvor: Wackeln und neuer Dart
    mix_min_cameras: int = 1             # in so vielen Kameras
    crop_margin_px: int = 32             # Rand der lokalen Auswertungsausschnitte
    wobble_tip_mm: float = 8.0           # Achse der Änderung läuft so nah an einer bekannten Spitze vorbei
    wobble_axis_deg: float = 25.0        # höchstens so viel weicht ihre Achse von der des Darts ab
    wobble_corridor_px: int = 15         # Breite des Bandes um einen bekannten Dart im Bild
    wobble_min_vanished_px: int = 30     # so viele Pixel müssen im Band verschwinden, sonst steht der Altdart unverändert
    wobble_min_cameras: int = 2          # in so vielen Kameras
    close_dart_mm: float = 15.0          # neuer Dart so nah an einem alten: höchstens UNSICHER
    assignment_band_px: float = 3.0     # empty_tolerance_px 2 + axis_pixel_error_px 1 (G2)
    assignment_band_solo_px: float | None = 6.0  # E-56: breiter bei genau einer Kandidatensicht; None = Grundband
    assignment_band_review_px: float = 6.0      # P-B1: nahe Band-Sichten immer prüfbedürftig
    detection: DetectionConfig = field(default_factory=DetectionConfig)

    def __post_init__(self) -> None:
        for name in ("assignment_band_px", "assignment_band_solo_px", "assignment_band_review_px"):
            value = getattr(self, name)
            if value is None and name == "assignment_band_solo_px":
                continue
            if value is None or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} muss endlich und > 0 sein")


@dataclass(frozen=True)
class DartDetected:
    at: float
    dart: FusedDart


@dataclass(frozen=True)
class BoardChanged:
    at: float
    board: BoardObservation
    evidence: str


@dataclass(eq=False)
class _KnownDart:
    """Gemeldeter Dart: Die Spitze steht fest, Achsen und Projektion je Kamera folgen dem Wackeln."""
    x_mm: float
    y_mm: float
    axes_px: dict[str, Axis]
    axes_mm: dict[str, Axis]
    masks: dict[str, np.ndarray]
    areas_px: dict[str, int]
    # R10: Spitze nicht gesichert, wenn bei der Buchung nur eine Sicht vorlag oder
    # eine gebuchte Sicht `tip_ambiguous` war (Spitzenende unklar, observe/fuse).
    tip_uncertain: bool = False


@dataclass(eq=False)
class _Change:
    """Zusammenhängende neue Struktur einer Kamera, lokal ausgewertet."""
    camera_id: str
    window: tuple[slice, slice]
    selected: np.ndarray               # Maske innerhalb von `window`
    area_px: int
    observation: CameraObservation | None
    dart: _KnownDart | None = None     # wackelnder Altdart, zu dem sie passt


def _line_distance(point: tuple[float, float], axis: Axis) -> float:
    (ax, ay), (bx, by) = axis
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return math.dist(point, axis[0])
    return abs((point[0] - ax) * dy - (point[1] - ay) * dx) / length


def _axis_angle_deg(a: Axis, b: Axis) -> float:
    first = math.atan2(a[1][1] - a[0][1], a[1][0] - a[0][0])
    second = math.atan2(b[1][1] - b[0][1], b[1][0] - b[0][0])
    delta = abs(math.degrees(first - second)) % 180.0
    return min(delta, 180.0 - delta)


class DetectionMachine:
    def __init__(self, calibrations, config: MachineConfig = MachineConfig(), *,
                 motion_calibrations: dict[str, CameraCalibration] | None = None) -> None:
        self._calibrations = dict(sorted(calibrations.items()))
        self._config = config
        self._state = "GESPERRT"
        self._board: BoardObservation | None = None
        self._board_evidence: str | None = None
        self._board_debug: dict | None = None
        self._confirmed_empty = False
        self._empty: Frames | None = None
        self._reference_version = 0
        self._detection_empty: Frames | None = None  # feste Referenz für die eingefrorene Treffer-Vorverarbeitung
        self._empty_bounds: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        self._base: Frames = {}
        self._base_bounds: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        self._current: Frames | None = None    # letzter gültiger Bildsatz
        self._reduced: tuple[Frames, dict[str, np.ndarray]] | None = None   # verkleinerte Bilder von `_current`
        self._motion_calibrations = motion_calibrations or {}
        self._motion_regions: dict[str, tuple[tuple, np.ndarray, int]] = {}
        self._known: list[_KnownDart] = []
        self._empty_masks: dict[int, np.ndarray] = {}   # nur innerhalb eines Aufrufs gültig
        self._empty_checks: dict[str, tuple[np.ndarray, int, int | None]] = {}
        self._last_motion = float("-inf")
        self._last_at: float | None = None
        self._confirm_since: float | None = None
        self._disturbed = False                # seit dem letzten Stand war eine Hand oder Entnahme im Spiel
        self._rebase_pending = False
        self._stale_since: float | None = None
        self._unexplained = False
        self._unexplained_bounds: dict = {}
        self._unexplained_excluded: dict[str, np.ndarray] = {}
        self._removal_pending = False
        self._fresh_debug: dict[str, int] = {}
        self._input_times: dict[str, float] | None = None
        self._previous_times: dict[str, float] = {}
        self._timing_clear = False
        self._assignment_debug: dict = {}

    @property
    def state(self) -> str:
        return self._state

    @property
    def board(self) -> BoardObservation | None:
        return self._board

    @property
    def board_debug(self) -> dict | None:
        """Diagnose des letzten Boardwechsels, vor einer etwaigen Referenzerneuerung."""
        return self._board_debug

    @property
    def reference_version(self) -> int:
        """Monotonic identity of the installed empty reference, including renewals."""
        return self._reference_version

    @property
    def confirmed_empty(self) -> bool:
        """LEER wurde bestätigt und seither durch keine Bewegung oder Bildlücke entwertet."""
        return self._board is BoardObservation.LEER and self._confirmed_empty

    def set_empty_reference(self, frames: Frames) -> None:
        self._empty = None
        if not self._complete(frames):
            raise ValueError("Leer-Referenz braucht ein Bild je kalibrierter Kamera")
        self._empty = {cid: frames[cid].copy() for cid in self._calibrations}
        self._detection_empty = dict(self._empty)
        self._empty_bounds = {cid: self._bounds(cid, image) for cid, image in self._empty.items()}
        self._base = dict(self._empty)
        self._base_bounds = dict(self._empty_bounds)
        self._current = dict(self._empty)
        reduced = self._reduced_of(self._current)
        self._reduced = (self._current, reduced)
        for cid, image in self._current.items():
            self._motion_region(cid, image.shape[:2], reduced[cid].shape[:2])
        self._known = []
        self._state = "RUHE"
        self._board = None
        self._board_evidence = None
        self._board_debug = None
        self._confirmed_empty = False
        self._last_motion = float("-inf")
        self._last_at = None
        self._confirm_since = None
        self._disturbed = False
        self._rebase_pending = False
        self._stale_since = None
        self._empty_checks = {}
        self._unexplained = False
        self._unexplained_bounds = {}
        self._unexplained_excluded = {}
        self._removal_pending = False
        self._fresh_debug = {}
        self._previous_times = {}
        self._timing_clear = False
        self._reference_version += 1

    def reset_visit(self) -> None:
        """Aktuelles ruhiges Bild übernehmen; ohne Bild bis zum nächsten ruhigen Satz merken."""
        if self._empty is None or self._current is None:
            self._rebase_pending = True
            return
        self._empty_masks = {}
        quiet = (self._timing_clear if self._previous_times else
                 self._last_at is None or self._last_at - self._last_motion >= self._config.settle_s)
        if quiet:
            self._rebase()
        else:
            self._rebase_pending = True

    def replace_empty_reference(self, prepared: tuple[Frames, dict]) -> None:
        """Replace a validated reference atomically; keep base, known darts and visit state.

        The caller must validate multiple fresh frames against the previous reference,
        prepare_empty_reference and archive both sets first. Unlike set_empty_reference
        this never resets a visit; installation only assigns preallocated objects.
        """
        images, bounds = prepared
        self._empty, self._empty_bounds, self._empty_masks = images, bounds, {}
        self._reference_version += 1

    def prepare_empty_reference(self, frames: Frames) -> tuple[Frames, dict]:
        """Allocate replacement before the caller's short commit section."""
        if not self._complete(frames):
            raise ValueError("Leer-Referenz braucht ein passendes Bild je Kamera")
        images = {cid: frames[cid].copy() for cid in self._calibrations}
        bounds = {cid: self._bounds(cid, image) for cid, image in images.items()}
        return images, bounds

    def feed_timed(self, frames: Frames | None, at: float, frame_times: dict) -> list[DartDetected | BoardChanged]:
        """Live-Aufnahmezeiten im selben monotonen Zeitmaß wie `at`.

        Der Aufruf über feed erhält bestehende Instrumentierung/Subklassen.
        Replay ohne Einzelzeiten verwendet weiterhin feed(frames, at).
        """
        self._input_times = frame_times
        try:
            return self.feed(frames, at)
        finally:
            self._input_times = None

    def feed(self, frames: Frames | None, at: float) -> list[DartDetected | BoardChanged]:
        """Bildsatz zur gemeinsamen Quell-/Replayzeit `at`; Einzelzeiten via feed_timed.

        Ohne Einzelzeiten bezeichnet der Aufrufer den gesamten Satz mit `at`.
        Die Livequelle liefert dagegen ihre tatsächlichen Einzelzeiten separat.
        """
        self._timing_clear = False
        if self._empty is None:
            return self._lock(at, "keine_referenz")
        if self._last_at is not None and at < self._last_at:
            return self._lock(at, "zeitruecksprung")
        if not self._complete(frames):
            return self._lock(at, "bilder_fehlen")

        times = self._input_times
        if times is not None:
            if any(type(times.get(cid)) not in (int, float) or not math.isfinite(times[cid])
                   or not 0 <= at - times[cid] <= self._config.max_frame_gap_s
                   or (cid in self._previous_times and times[cid] <= self._previous_times[cid])
                   for cid in self._calibrations):
                return self._lock(at, "kamera_zeit_ungueltig")
            self._previous_times = dict(times)

        self._empty_masks = {}
        self._empty_checks = {}
        events: list[DartDetected | BoardChanged] = []
        current = {cid: frames[cid].copy() for cid in self._calibrations}
        gap = self._last_at is not None and at - self._last_at > self._config.max_frame_gap_s
        changed = self._moving_cameras(self._current, current) if self._current is not None else set()
        moved = gap or self._current is None or bool(changed)
        self._current = current
        self._last_at = at
        if moved:
            motion_at = max(times[cid] for cid in (changed or times.keys())) if times is not None else at
            self._last_motion = max(self._last_motion, motion_at) if times is not None else at
            self._confirmed_empty = False
        if self._unexplained:
            remaining = self._tolerant_blobs(self._unexplained_bounds, self._unexplained_excluded)
            self._fresh_debug = remaining
            if max(remaining.values(), default=0) < self._config.detection.noise_area_px:
                self._clear_unexplained()
        near_empty = self._near_empty()
        if gap or moved or self.confirmed_empty or not near_empty:
            self._confirm_since = None
        elif self._confirm_since is None:
            self._confirm_since = at

        quiet = at - self._last_motion >= self._config.settle_s
        if times is not None:
            quiet = min(times.values()) - self._last_motion >= self._config.settle_s - 1e-9
        self._timing_clear = quiet
        if moved and self._state != "GESPERRT":
            self._state = "BEWEGUNG"
        if quiet and self._rebase_pending:
            self._rebase()
        elif quiet and self._state == "BEWEGUNG":
            self._state = "BEREIT_ZUR_AUSWERTUNG"
            self._evaluate(at, events)
            if self._current is None:  # Auswertung hat den unklaren Bildsatz gesperrt.
                return events
        if quiet and self._state != "BEWEGUNG":
            self._confirm_empty(at, events)
        self._check_stale(at, quiet and not moved, self._near_empty(), events)
        return events

    # --- Bildvergleiche ---------------------------------------------------------------------------

    def _complete(self, frames: Frames | None) -> bool:
        if not frames or any(frames.get(cid) is None for cid in self._calibrations):
            return False
        if self._empty is None:
            return True
        return all(frames[cid].shape == self._empty[cid].shape for cid in self._calibrations)

    @staticmethod
    def _strongest_channel(diff: np.ndarray) -> np.ndarray:
        if diff.ndim == 3:
            first, second, third = cv2.split(diff)
            diff = cv2.max(cv2.max(first, second), third)
        return diff

    def _difference(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return self._strongest_channel(cv2.absdiff(a, b))

    def _reduce(self, image: np.ndarray) -> np.ndarray:
        """Kantenlänge durch `scale_divisor` (Flächenmittel), Gaußfilter 5×5. Die Farbkanäle bleiben getrennt, damit
        eine Farbänderung gleicher Grauhelligkeit sichtbar bleibt."""
        step = max(1, self._config.scale_divisor)
        height, width = image.shape[:2]
        small = cv2.resize(image, (max(1, width // step), max(1, height // step)), interpolation=cv2.INTER_AREA)
        return cv2.GaussianBlur(small, (5, 5), 0)

    def _reduced_of(self, frames: Frames) -> dict[str, np.ndarray]:
        cached = self._reduced
        if cached is not None and cached[0] is frames:
            return cached[1]
        return {cid: self._reduce(frames[cid]) for cid in self._calibrations}

    def _moved(self, previous: Frames, current: Frames) -> bool:
        return bool(self._moving_cameras(previous, current))

    def _moving_cameras(self, previous: Frames, current: Frames) -> set[str]:
        """Normales Bewegungsmaß für die Ruhebarriere je Kamera."""
        return {cid for cid, counts in self._motion_counts(previous, current).items()
                if counts.moved(self._config.motion_min_px)}

    def _motion_counts(self, previous: Frames, current: Frames) -> dict[str, _MotionCount]:
        """Rohänderungen innen und strukturierte Änderungen außen im verkleinerten Bild."""
        before, after = self._reduced_of(previous), self._reduced_of(current)
        self._reduced = (current, after)
        threshold = self._config.motion_threshold
        counts = {}
        for cid in self._calibrations:
            if previous[cid].shape != current[cid].shape:
                counts[cid] = _MotionCount(0, 0, comparable=False)
                continue
            region, pixels = self._motion_region(cid, current[cid].shape[:2], after[cid].shape[:2])
            changed = self._difference(before[cid], after[cid]) > threshold
            if region is None:
                counts[cid] = _MotionCount(int(np.count_nonzero(changed)), pixels)
                continue
            outside = changed & ~region
            structured = self._structured_motion(before[cid], after[cid], outside) if outside.any() else 0
            counts[cid] = _MotionCount(int(np.count_nonzero(changed & region)), pixels, structured)
        return counts

    def _structured_motion(self, before: np.ndarray, after: np.ndarray, outside: np.ndarray) -> int:
        signed = cv2.subtract(after, before, dtype=cv2.CV_32F)
        smooth = cv2.GaussianBlur(signed, (0, 0), self._config.detection.motion_background_sigma_px)
        raw = signed[outside]
        residual = raw - smooth[outside]
        threshold = self._config.motion_threshold
        structured = ((np.abs(raw) > threshold) & (raw * residual > 0)
                      & (np.abs(residual) > threshold * STRUCTURED_MOTION_THRESHOLD_RATIO))
        if structured.ndim == 2:
            structured = structured.any(axis=1)
        return int(np.count_nonzero(structured))

    def _motion_region(self, cid: str, shape: tuple[int, int],
                       reduced_shape: tuple[int, int]) -> tuple[np.ndarray | None, int]:
        calibration = self._motion_calibrations.get(cid, self._calibrations[cid])
        if calibration is None or calibration.image_size != shape[::-1]:
            # Ohne passende Bildgeometrie bleibt das ganze Bild maßgeblich.
            return None, math.prod(reduced_shape)
        if isinstance(calibration, SessionCalibration):
            calibration = calibration.calibration
        h = calibration.mapping_homography
        projection = calibration.projection
        radial = (tuple(projection.center_px), projection.scale_px, projection.k1, projection.k2,
                  calibration.image_size) if projection is not None else None
        # Im Replay kann die Kalibrierung zwischen Bildsätzen wechseln oder als gleiche Kopie vorliegen.
        key = (shape, h.tobytes(), radial)
        cached = self._motion_regions.get(cid)
        if cached is not None and cached[0] == key:
            return cached[1], cached[2]

        height, width = shape
        y, x = np.ogrid[:height, :width]
        inverse = calibration._inverse_homography
        if projection is not None:
            # Radial pixels at the same distance share one inverse fit, regardless of direction.
            cx, cy = projection.center_px
            dx, dy = x - cx, y - cy
            squared_radii, indices = np.unique(dx**2 + dy**2, return_inverse=True)
            radii = np.sqrt(squared_radii)
            radial_points = np.column_stack((cx + radii, np.full_like(radii, cy)))
            undistorted_radii = calibration.undistort(radial_points)[:, 0] - cx
            factors = np.divide(undistorted_radii, radii, out=np.ones_like(radii), where=radii > 0)
            factor = factors[indices].reshape(shape)
            x, y = cx + dx * factor, cy + dy * factor
        bx = inverse[0, 0] * x + inverse[0, 1] * y + inverse[0, 2]
        by = inverse[1, 0] * x + inverse[1, 1] * y + inverse[1, 2]
        scale = inverse[2, 0] * x + inverse[2, 1] * y + inverse[2, 2]
        # Der inverse homogene Faktor hat auf der Board-Seite das Vorzeichen des Bull-Projektionsfaktors.
        config = self._config.detection
        inside = (scale * h[2, 2] > 0) & (np.hypot(bx, by) <= config.motion_roi_radius_mm * np.abs(scale))
        full = inside.astype(np.uint8) * 255
        if config.motion_roi_dilate_px:
            size = 2 * config.motion_roi_dilate_px + 1
            full = cv2.dilate(full, np.ones((size, size), np.uint8))
        region = cv2.resize(full, reduced_shape[::-1], interpolation=cv2.INTER_AREA) > 0
        pixels = int(np.count_nonzero(region))
        if pixels < max(1, self._config.motion_min_px):
            # Eine zu kleine oder fehlende Board-Projektion darf Bewegung nicht unmöglich machen.
            region.fill(True)
            pixels = region.size
        self._motion_regions[cid] = (key, region, pixels)
        return region, pixels

    def _change_mask(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return (self._difference(a, b) >= self._config.detection.diff_threshold).astype(np.uint8)

    def _empty_mask(self, images: Frames, cid: str) -> np.ndarray:
        image = images[cid]
        key = id(image)
        if key not in self._empty_masks:
            self._empty_masks[key] = self._change_mask(self._empty[cid], image)
        return self._empty_masks[key]

    def _bounds(self, cid: str, image: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Hellster und dunkelster Wert der Referenz in der Umgebung jedes Pixels, dazu die Prüffläche im Bild."""
        size = 2 * self._config.empty_tolerance_px + 1
        kernel = np.ones((size, size), np.uint8)
        return cv2.dilate(image, kernel), cv2.erode(image, kernel), self._check_region(cid, image.shape[:2])

    def _check_region(self, cid: str, shape: tuple[int, int]) -> np.ndarray:
        """Kreis um das Board im Bild. Reicht er über den Horizont der Kamera, zählt das ganze Bild: Das meldet nie zu früh."""
        calibration = self._calibrations[cid]
        angles = np.linspace(0.0, 2.0 * math.pi, 180, endpoint=False)
        ring = self._config.empty_radius_mm * np.column_stack((np.sin(angles), np.cos(angles)))
        scale = calibration.homography[2]
        if np.any((ring @ scale[:2] + scale[2]) * scale[2] <= 0):
            return np.full(shape, 255, np.uint8)
        region = np.zeros(shape, np.uint8)
        cv2.fillPoly(region, [np.round(calibration.to_image(ring)).astype(np.int32)], 255)
        return region

    def _deviating_mask(self, cid: str) -> np.ndarray:
        if cid in self._empty_checks:
            return self._empty_checks[cid][0]
        high, low, region = self._empty_bounds[cid]
        image = self._current[cid]
        outside = self._strongest_channel(cv2.max(cv2.subtract(image, high), cv2.subtract(low, image)))
        mask = cv2.inRange(outside, self._config.detection.diff_threshold, 255) & region
        self._empty_checks[cid] = (mask, cv2.countNonZero(mask), None)
        return mask

    def _empty_check(self, cid: str, *, full: bool = False) -> tuple[int, int | None]:
        mask = self._deviating_mask(cid)
        _, total, largest = self._empty_checks[cid]
        if largest is None and (full or self._config.empty_max_blob_px < total <= self._config.empty_max_total_px):
            n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
            largest = int(stats[1:, cv2.CC_STAT_AREA].max()) if n > 1 else 0
            self._empty_checks[cid] = (mask, total, largest)
        return total, largest

    def _deviating_px(self, cid: str) -> int:
        return cv2.countNonZero(self._deviating_mask(cid))

    def refresh_confirmed_empty(self, frames: Frames, at: float) -> bool:
        """Check a prepared reference against a fresh set without running detection."""
        if not self.confirmed_empty or not self._complete(frames):
            return False
        self._current = {cid: frames[cid].copy() for cid in self._calibrations}
        self._empty_checks = {}
        self._empty_masks = {}
        self._last_at = at
        return self._near_empty(strict=True)

    def _near_empty(self, *, strict: bool = False) -> bool:
        strict_pixels = all(self._deviating_px(cid) <= self._config.empty_max_full_px
                            for cid in self._calibrations)
        if not strict_pixels:
            if strict or self._unexplained:
                return False
            for cid in self._calibrations:
                total, largest = self._empty_check(cid)
                if total == self._config.empty_max_blob_px and largest is None:
                    total, largest = self._empty_check(cid, full=True)
                if (total > self._config.empty_max_total_px
                        or (largest is not None and largest >= self._config.empty_max_blob_px)):
                    return False
        # Die Kantentoleranz darf eine gespeicherte Dart-Projektion nicht verschlucken.
        # Jede Kamera mit erhaltener Projektion sperrt LEER, unabhängig von der
        # Kameramehrheit, die für eine Teilentnahme ausreicht.
        return not any(self._present(dart) for dart in self._known)

    def _present(self, dart: _KnownDart) -> bool:
        for cid, mask in dart.masks.items():
            total = dart.areas_px[cid]
            kept = cv2.countNonZero(cv2.bitwise_and(mask, self._empty_mask(self._current, cid)))
            if total and kept / total >= self._config.presence_min:
                return True
        return False

    # --- Übergänge --------------------------------------------------------------------------------

    def _report(self, at: float, board: BoardObservation, evidence: str, events: list) -> None:
        if board is not self._board or (evidence == "referenz_veraltet" and evidence != self._board_evidence):
            self._board = board
            self._board_evidence = evidence
            self._board_debug = self.empty_debug()
            events.append(BoardChanged(at, board, evidence))

    def empty_debug(self) -> dict | None:
        """Momentaufnahme vor einer Referenzerneuerung; Bildausfall liefert keine Leerprüfwerte."""
        if self._current is None or self._empty is None:
            return None
        cameras = {}
        for cid in self._calibrations:
            total_px, max_blob_px = self._empty_check(cid, full=True)
            present = 0
            for dart in self._known:
                total = dart.areas_px.get(cid, 0)
                kept = cv2.countNonZero(cv2.bitwise_and(dart.masks[cid], self._empty_mask(self._current, cid)))
                present += bool(total and kept / total >= self._config.presence_min)
            cameras[cid] = {"total_px": total_px, "max_blob_px": max_blob_px,
                            "known_present": present}
        return {"empty": cameras, "unexplained": self._unexplained,
                "fresh_max_blob_px": dict(self._fresh_debug)}

    def _check_stale(self, at: float, quiet: bool, near_empty: bool, events: list) -> None:
        if not quiet or self.confirmed_empty or near_empty or any(self._present(d) for d in self._known):
            self._stale_since = None
        elif self._stale_since is None:
            self._stale_since = at
        elif at - self._stale_since >= self._config.stale_after_s:
            self._report(at, BoardObservation.UNBEKANNT, "referenz_veraltet", events)

    def _lock(self, at: float, evidence: str) -> list[BoardChanged]:
        self._state = "GESPERRT"
        self._confirmed_empty = False
        self._current = None
        self._last_at = at
        self._last_motion = float("-inf")
        self._confirm_since = None
        self._previous_times = {}
        self._disturbed = False
        self._stale_since = None
        events: list[BoardChanged] = []
        self._report(at, BoardObservation.UNBEKANNT, evidence, events)
        return events

    def _settle_on_current(self) -> None:
        self._base = dict(self._current)
        self._base_bounds = {cid: self._bounds(cid, image) for cid, image in self._base.items()}
        self._state = "RUHE"
        self._disturbed = False

    def _rebase(self) -> None:
        was_empty = self._board is BoardObservation.LEER
        self._settle_on_current()
        self._rebase_pending = False
        if self._near_empty():
            self._removal_pending |= bool(self._known)
            self._known = []
            self._board = self._board if was_empty else None  # LEER meldet nur die Bestätigung
        else:
            occupied = {cid: self._empty_mask(self._current, cid) for cid in self._calibrations}
            self._known = [dart for dart in self._known
                           if self._missing_cameras(dart, occupied) < self._config.removal_min_cameras
                           or self._present(dart)]
            self._shrink_masks(occupied)
            self._board = BoardObservation.BELEGT

    def _covered(self, at: float, evidence: str, events: list) -> None:
        self._state = "ENTNAHME"
        self._disturbed = True
        self._report(at, BoardObservation.UNBEKANNT, evidence, events)

    def _confirm_empty(self, at: float, events: list) -> None:
        since = self._confirm_since
        if not self._near_empty():
            self._confirm_since = None
            return
        if self.confirmed_empty or since is None or at - since < self._config.empty_confirm_s:
            return

        renew = (self._removal_pending or bool(self._known)) and not self._unexplained
        self._settle_on_current()
        self._known = []
        self._confirmed_empty = True
        self._report(at, BoardObservation.LEER, "referenz_bestaetigt", events)
        if renew:
            self._empty = {cid: image.copy() for cid, image in self._current.items()}
            self._empty_bounds = {cid: self._bounds(cid, image) for cid, image in self._empty.items()}
            self._reference_version += 1
        self._clear_unexplained()
        self._removal_pending = False
        self._empty_masks = {}
        self._empty_checks = {}
        self._stale_since = None

    # --- Auswertung -------------------------------------------------------------------------------

    def _evaluate(self, at: float, events: list) -> None:
        config = self._config
        self._assignment_debug = {}
        detection = config.detection
        # Nur Diagnose und Zustand "unerklärt" (§6 L). Kein Schalter vor der Trefferauswertung: Die tolerante Maske
        # sieht dünne Folgedarts neben einem Altdart nicht (§8, K′ nach Review Runde 2 verworfen).
        self._fresh_debug = self._tolerant_blobs(self._base_bounds)
        changes_px = {cid: self._change_mask(self._base[cid], self._current[cid]) for cid in self._calibrations}
        if any(cv2.countNonZero(mask) > detection.max_area_px for mask in changes_px.values()):
            self._covered(at, "grosse_abdeckung", events)
            return
        if self._near_empty(strict=True):
            self._removal_pending |= bool(self._known)
            if self._board is BoardObservation.LEER:
                self._state = "RUHE"
            else:
                self._state = "ENTNAHME"
                self._disturbed = True
            return

        occupied = {cid: self._empty_mask(self._current, cid) for cid in self._calibrations}
        vanished: dict[str, np.ndarray] = {}
        added: dict[str, np.ndarray] = {}
        cleaned: Frames = {}
        removed_cameras = 0
        k = max(1, detection.close_kernel_px)
        for cid in self._calibrations:
            changed = changes_px[cid]
            # Die mitlaufende Leerreferenz darf die Eingabe der bisherigen
            # Trefferanalyse nicht ändern (P08-05: sonst bleiben Restkanten stehen).
            detection_occupied = self._change_mask(self._detection_empty[cid], self._current[cid])
            vanished[cid] = cv2.bitwise_and(changed, cv2.bitwise_not(detection_occupied * 255))
            added[cid] = cv2.morphologyEx(cv2.bitwise_and(changed, detection_occupied), cv2.MORPH_CLOSE,
                                          np.ones((k, k), np.uint8))
            cleaned[cid] = self._current[cid].copy()
            drop = (vanished[cid] > 0) & (added[cid] == 0)
            cleaned[cid][drop] = self._base[cid][drop]
            before_px = cv2.countNonZero(self._empty_mask(self._base, cid))
            removed_cameras += before_px - cv2.countNonZero(occupied[cid]) >= config.removal_min_px

        disappearing = [dart for dart in self._known
                        if self._missing_cameras(dart, occupied) >= config.removal_min_cameras]
        excluded = self._silhouettes(disappearing)
        if removed_cameras >= config.removal_min_cameras and not self._new_structure(added, excluded):
            self._known = [dart for dart in self._known if dart not in disappearing or self._present(dart)]
            self._shrink_masks(occupied)
            self._removal_pending = True
            self._settle_on_current()
            if not self._near_empty():
                self._report(at, BoardObservation.TEILENTNAHME, "teilweise_rueckkehr", events)
            return
        # Werden gleichzeitig alte Darts entfernt und neue Strukturen sichtbar,
        # dürfen Reste der entfernten Silhouetten nicht in die Fusion gelangen.
        for cid, silhouette in excluded.items():
            added[cid][silhouette > 0] = 0
            cleaned[cid][silhouette > 0] = self._base[cid][silhouette > 0]

        wobbling = [dart for dart in self._known if self._vanished_cameras(dart, vanished) >= config.wobble_min_cameras]
        changes = [c for cid in self._calibrations for c in self._changes(cid, added[cid], wobbling)]
        self._apply_majority(changes, wobbling)
        moved = {c.dart for c in changes if c.dart is not None}
        confirmed = {dart for dart in moved if len({c.camera_id for c in changes if c.dart is dart
                                                    and c.observation is not None and c.observation.found})
                     >= config.wobble_min_cameras}
        gone = [dart for dart in self._known if dart not in confirmed
                and self._missing_cameras(dart, occupied) >= config.removal_min_cameras]
        removal = bool(gone) or (removed_cameras >= config.removal_min_cameras and not confirmed)
        fresh_cameras = {c.camera_id for c in changes if c.dart is None and c.area_px >= detection.min_area_px
                         and c.observation is not None and c.observation.found}
        # Auch eine Entnahme kann durch freigelegte und verschobene Restdarts
        # neue Strukturen liefern (HB1-04). Netto verschwundene Fläche in der
        # Kameramehrheit hat Vorrang vor diesen vermeintlichen Treffern.
        unclear_removal = (removal and removed_cameras < config.removal_min_cameras
                           and not self._disturbed and len(fresh_cameras) >= config.removal_min_cameras)
        if removal and not unclear_removal:
            self._known = [dart for dart in self._known if dart not in gone or self._present(dart)]
            self._shrink_masks(occupied)
            self._removal_pending = True
            self._settle_on_current()
            if not self._near_empty():
                self._report(at, BoardObservation.TEILENTNAHME, "teilweise_rueckkehr", events)
            return
        self._shrink_masks(occupied)
        if self._disturbed:
            self._note_unexplained(excluded)
            self._settle_on_current()
            self._report(at, BoardObservation.BELEGT, "stand_nach_abdeckung", events)
            return

        mixed = [dart for dart in self._known if dart in moved
                 and self._widened_cameras(dart, occupied) >= config.mix_min_cameras]
        if unclear_removal:                # verschwunden und neu zugleich: Rückfrage, der Altdart bleibt bekannt
            mixed.extend(gone)
        forced_unsure = bool(mixed) or unclear_removal
        structures = dict.fromkeys(self._calibrations, 0)
        for change in changes:
            if change.dart is not None and change.dart not in mixed:
                self._accept_wobble(change, cleaned)
            elif change.area_px >= detection.min_area_px:
                structures[change.camera_id] += 1
        multi_cameras = sum(count >= 2 for count in structures.values())

        observations = tuple(self._observe_remaining(cid, cleaned[cid]) for cid in self._calibrations)
        dart = fuse(self._agreeing_tips(observations), detection)
        if dart.quality is DartQuality.KEIN_TREFFER and mixed:
            dart = self._mixed_dart(mixed[0], dart)
        if dart.quality is not DartQuality.KEIN_TREFFER:
            if self._assignment_ambiguous(dart, vanished, added):
                events.extend(self._ambiguous_assignment(at))
                return
            review_flags = self._assignment_review_flags(dart)
            unsure = (forced_unsure or multi_cameras >= config.multi_structure_cameras
                      or self._close_to_known(dart) or bool(review_flags))
            # Einzige P-B1-Abstufung: nach Fusion/Zuordnung, vor Meldung und
            # Speicherung. Feld/Position und bestehende E-40a-Zweifel bleiben.
            dart = dataclasses.replace(dart, quality=DartQuality.UNSICHER if unsure else dart.quality,
                                       review_flags=tuple(dict.fromkeys((*dart.review_flags, *review_flags))),
                                       assignment=self._assignment_debug)
            events.append(DartDetected(at, dart))
            self._known.append(self._remember(dart, cleaned))
            self._settle_on_current()
            self._report(at, BoardObservation.BELEGT, "neuer_dart", events)
        elif any(o.reason in ("nicht_laenglich", "zu_gross") for o in observations):
            self._note_unexplained(excluded)
            self._covered(at, "unklare_aenderung", events)
        else:
            self._note_unexplained(excluded)
            self._settle_on_current()

    @staticmethod
    def _mixed_dart(anchor: _KnownDart, empty_result: FusedDart) -> FusedDart:
        """Nicht trennbar: Rückfrage an der bekannten Spitze statt eines unterdrückten Darts."""
        x, y = anchor.x_mm, anchor.y_mm
        return dataclasses.replace(empty_result, quality=DartQuality.UNSICHER, x_mm=x, y_mm=y,
                                   segment=segment_at(x, y), wire_distance_mm=wire_distance_mm(x, y))

    def _silhouettes(self, darts: list[_KnownDart]) -> dict[str, np.ndarray]:
        size = self._config.wobble_corridor_px
        kernel = np.ones((size, size), np.uint8)
        result = {}
        for cid in self._calibrations:
            mask = np.zeros(self._base[cid].shape[:2], np.uint8)
            for dart in darts:
                mask |= dart.masks[cid]
            result[cid] = cv2.dilate(mask, kernel)
        return result

    def _tolerant_blobs(self, bounds: dict, excluded: dict | None = None) -> dict[str, int]:
        """Exakte größte Abweichungsfläche gegenüber einem gespeicherten Stand."""
        result = {}
        for cid in self._calibrations:
            high, low, region = bounds[cid]
            image = self._current[cid]
            delta = self._strongest_channel(cv2.max(cv2.subtract(image, high), cv2.subtract(low, image)))
            mask = cv2.inRange(delta, self._config.detection.diff_threshold, 255) & region
            if excluded:
                mask[excluded[cid] > 0] = 0
            n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
            result[cid] = int(stats[1:, cv2.CC_STAT_AREA].max()) if n > 1 else 0
        return result

    def _new_structure(self, added: dict, excluded: dict) -> bool:
        for cid, mask in added.items():
            outside = mask & (excluded[cid] == 0).astype(np.uint8)
            n, _, stats, _ = cv2.connectedComponentsWithStats(outside, connectivity=8)
            if n > 1 and stats[1:, cv2.CC_STAT_AREA].max() >= self._config.detection.noise_area_px:
                return True
        return False

    def _note_unexplained(self, excluded: dict) -> None:
        blobs = self._tolerant_blobs(self._base_bounds, excluded)
        self._fresh_debug = blobs
        if not self._unexplained and max(blobs.values(), default=0) >= self._config.detection.noise_area_px:
            self._unexplained = True
            self._unexplained_bounds = dict(self._base_bounds)
            self._unexplained_excluded = excluded

    def _clear_unexplained(self) -> None:
        self._unexplained = False
        self._unexplained_bounds = {}
        self._unexplained_excluded = {}

    def _remember(self, dart: FusedDart, cleaned: Frames) -> _KnownDart:
        found = [o for o in dart.observations if o.found and o.axis_px is not None and o.axis_mm is not None]
        # Verschobene Boardkanten sind keine Dart-Projektion. Sonst könnte ein
        # Board-Versatz als bekannter Dart selbst nach der Entnahme LEER sperren.
        masks = {cid: cv2.bitwise_and(self._change_mask(self._base[cid], cleaned[cid]),
                                     self._deviating_mask(cid)) for cid in self._calibrations}
        return _KnownDart(dart.x_mm, dart.y_mm, {o.camera_id: o.axis_px for o in found},
                          {o.camera_id: o.axis_mm for o in found}, masks,
                          {cid: cv2.countNonZero(mask) for cid, mask in masks.items()},
                          tip_uncertain=len(found) < 2 or any(o.tip_ambiguous for o in found))

    def _close_to_known(self, dart: FusedDart) -> bool:
        return any(math.hypot(dart.x_mm - k.x_mm, dart.y_mm - k.y_mm) <= self._config.close_dart_mm for k in self._known)

    def _band_coordinates(self, known: _KnownDart, cid: str, observation: CameraObservation) -> dict | None:
        """G6: reine Geometrie relativ zur projizierten K-Spitze, ohne Zustandseffekt.

        None: K hat in dieser Kamera keine gebuchte Sicht (Band nicht anwendbar).
        {"error": …}: Band nicht berechenbar (Kalibrier-/Projektionsfehler); R10:
        der Aufrufer wertet das als „nicht unabhängig“ (Sperre), nie als Buchung.
        """
        axis = known.axes_px.get(cid)
        if axis is None:
            return None
        if observation.axis_px is None:
            return {"error": "kandidatenachse_fehlt"}
        cal = self._calibrations[cid]
        p, q = np.asarray(axis, float)
        try:
            tip = np.asarray(cal.to_image([(known.x_mm, known.y_mm)])[0], float)
            far = q if np.linalg.norm(q - tip) >= np.linalg.norm(p - tip) else p
            vector = far - tip
            length = float(np.linalg.norm(vector))
            if not math.isfinite(length) or length < 1e-6:
                return {"error": "k_gerade_unbestimmt"}
            # Nur die Mitte der gebuchten Sicht invers projizieren. Die
            # extrapolierte Spitze kann außerhalb der inversen Radialdomäne
            # liegen (G4); die Kalibrierung prüft die Domäne der lokalen Punkte.
            limit = _dart_length_px(cal, (p + q) / 2, self._config.detection)
        except CalibrationError:
            return {"error": "kalibrierung"}
        unit = vector / length
        delta = np.asarray(observation.axis_px, float) - tip
        along = delta @ unit
        across = np.abs(unit[0] * delta[:, 1] - unit[1] * delta[:, 0])
        booked = (np.stack([p, q]) - tip) @ unit
        if not np.isfinite([*along, *across, *booked, limit]).all():
            return {"error": "nicht_endlich"}
        return {"across": float(across.max()), "along": [float(along.min()), float(along.max())],
                "booked": [float(booked.min()), float(booked.max())], "limit": float(limit),
                "anchored": not known.tip_uncertain and len(known.axes_px) >= 2}

    def _band_explains(self, known: _KnownDart, cid: str, observation: CameraObservation,
                       single_view: bool, *, width: float | None = None) -> bool:
        """Regel B (pur): Kandidatensicht liegt im endlichen K-Band.

        K mit ≥ 2 Sichten und sicherer Spitze: Band an der projizierten Spitze `t`
        verankert (R9-Geometrie unverändert). Einzelsicht-K oder unsichere Spitze
        (R10, Review 6 HOCH 1): `t` kann das sichtbare Ende eines Teilstücks oder das
        falsche Ende sein. Dann erklärt K die Sicht auch, wenn gebuchte und neue Achse
        zusammen längs in ein Intervall der Länge L_max passen, in beide Richtungen.
        Die verankerte Prüfung bleibt dabei hinreichend (nur zusätzliche Sperren).
        Nicht berechenbares Band → erklärt (Sperre statt Buchung).
        """
        band = self._band_coordinates(known, cid, observation)
        if band is None:
            return False
        if "error" in band:
            return True
        if width is None:
            width = (self._config.assignment_band_solo_px if single_view else None)
            if width is None:
                width = self._config.assignment_band_px
        if band["across"] > width:
            return False
        anchored = band["along"][0] >= -self._config.tip_window_px and band["along"][1] <= band["limit"]
        if anchored or band["anchored"]:
            return anchored
        start = min(band["along"][0], band["booked"][0])
        end = max(band["along"][1], band["booked"][1])
        return end - start <= band["limit"]

    def _assignment_review_flags(self, dart: FusedDart) -> tuple[str, ...]:
        observations = [o for o in dart.observations if o.found and o.axis_px is not None]
        single_view = len(observations) == 1
        flags = ["einzelsicht"] if single_view else []
        if any(self._band_explains(known, o.camera_id, o, single_view,
                                   width=self._config.assignment_band_review_px)
               for o in observations for known in self._known):
            flags.append("nahe_gebuchtem_dart")
        return tuple(flags)

    def _assignment_ambiguous(self, dart: FusedDart, vanished: dict, added: dict) -> bool:
        """Regel B: jede Kandidatensicht muss durch einen gebuchten Dart erklärbar sein.

        SPÄTE_SICHT: geometrisch kompatibel, aber bei K noch nicht gebucht.
        SPÄTES_EINZELWACKELN: passt zu K und nur diese Kamera verliert K-Fläche.
        BAND: beide Achsenenden innerhalb des endlichen Bildbands (G2/G6).
        Sonst UNABHÄNGIG: schon eine solche Sicht öffnet den normalen Buchungspfad.
        Ausschließlich Basis-/Endbild und gebuchte Darts, keine Bewegungshistorie.
        """
        config = self._config
        observations = {o.camera_id: o for o in dart.observations if o.found and o.axis_mm is not None}
        single_view = sum(o.found and o.axis_px is not None for o in dart.observations) == 1
        self._assignment_debug = {"views": {}, "single_view": single_view}
        if not observations or not self._known:
            self._assignment_debug["views"] = {cid: {"class": "UNABH", "comparisons": []}
                                                for cid in observations}
            return False
        point = (dart.x_mm, dart.y_mm)
        lost_in = {}
        for known in self._known:
            lost_in[known] = set()
            for cid, mask in vanished.items():
                corridor = self._corridor(known, cid)
                if (corridor is not None and cv2.countNonZero(cv2.bitwise_and(mask, corridor))
                        >= config.wobble_min_vanished_px):
                    lost_in[known].add(cid)
        ambiguous = True
        for cid, observation in observations.items():
            explained = False
            comparisons = []
            classification = "UNABH"
            for index, known in enumerate(self._known):
                band = self._band_coordinates(known, cid, observation)
                comparison = {"known": index, "class": "UNABH", "across": None, "along": None}
                if band is not None:
                    comparison.update(band)
                old_point = (known.x_mm, known.y_mm)
                if cid not in known.axes_mm:
                    # Bei einer Einzelsicht sind beide Enden mögliche Spitzen.
                    anchors = [old_point]
                    if len(known.axes_mm) == 1:
                        anchors.extend(p for axis in known.axes_mm.values() for p in axis)
                    explained = (
                        any(math.dist(p, a) <= config.close_dart_mm
                            for p in (point, *observation.axis_mm) for a in anchors)
                        or _line_distance(old_point, observation.axis_mm) <= config.wobble_tip_mm
                        or (bool(known.axes_mm) and all(_line_distance(point, axis) <= config.wobble_tip_mm
                                                       for axis in known.axes_mm.values())))
                    if explained:
                        comparison["class"] = "SPAET"
                else:
                    if lost_in[known] == {cid} and self._matches(known, cid, observation):
                        explained = True
                        comparison["class"] = "WACKELN"
                    elif self._band_explains(known, cid, observation, single_view):
                        explained = True
                        comparison["class"] = "BAND"
                comparisons.append(comparison)
                if explained:
                    classification = comparison["class"]
                    break
            self._assignment_debug["views"][cid] = {"class": classification, "comparisons": comparisons}
            if not explained:
                ambiguous = False
        return ambiguous

    def _ambiguous_assignment(self, at: float) -> list[BoardChanged]:
        """MEHRDEUTIG → P1: sichtbare Sperre bis LEER/Reset (P2 separat zu entscheiden)."""
        events = self._lock(at, "kamera_zuordnung_unklar")
        self._board_debug = {**(self._board_debug or {}), "assignment": self._assignment_debug}
        return events

    def _missing_cameras(self, dart: _KnownDart, occupied: dict[str, np.ndarray]) -> int:
        """Kameras, in denen die gespeicherte Projektion dieses Darts weitgehend verschwunden ist."""
        config = self._config
        count = 0
        for cid, mask in dart.masks.items():
            total = dart.areas_px[cid]
            kept = cv2.countNonZero(cv2.bitwise_and(mask, occupied[cid]))
            count += total > 0 and kept / total < config.presence_min and total - kept >= config.removal_min_px
        return count

    def _shrink_masks(self, occupied: dict[str, np.ndarray]) -> None:
        for dart in self._known:
            dart.masks = {cid: cv2.bitwise_and(mask, occupied[cid]) for cid, mask in dart.masks.items()}

    def _width_at_tip(self, dart: _KnownDart, cid: str, occupied: np.ndarray) -> float:
        """Fläche je Länge der Struktur, die an der Spitze dieses Darts hängt."""
        x, y = self._calibrations[cid].to_image([(dart.x_mm, dart.y_mm)])[0]
        window = self._config.tip_window_px
        y0, x0 = max(0, int(y) - window), max(0, int(x) - window)
        _, labels = cv2.connectedComponents(occupied, connectivity=8)
        touching = np.unique(labels[y0:int(y) + window + 1, x0:int(x) + window + 1])
        touching = touching[touching > 0]
        if touching.size == 0:
            return 0.0
        ys, xs = np.nonzero(np.isin(labels, touching))
        return ys.size / max(float(np.hypot(xs - x, ys - y).max()), 1.0)

    def _widened_cameras(self, dart: _KnownDart, occupied: dict[str, np.ndarray]) -> int:
        count = 0
        for cid in self._calibrations:
            before = self._width_at_tip(dart, cid, self._empty_mask(self._base, cid))
            after = self._width_at_tip(dart, cid, occupied[cid])
            count += before > 0 and after / before >= self._config.mix_width_ratio
        return count

    def _corridor(self, dart: _KnownDart, cid: str) -> np.ndarray | None:
        axis = dart.axes_px.get(cid)
        if axis is None:
            return None
        corridor = np.zeros(self._base[cid].shape[:2], np.uint8)
        start, end = (tuple(int(round(v)) for v in point) for point in axis)
        cv2.line(corridor, start, end, 1, self._config.wobble_corridor_px)
        return corridor

    def _vanished_cameras(self, dart: _KnownDart, vanished: dict[str, np.ndarray]) -> int:
        """Kameras, in denen Pixel des Darts verschwunden sind. Ohne das steht er unverändert und alles Neue ist neu."""
        count = 0
        for cid, mask in vanished.items():
            corridor = self._corridor(dart, cid)
            if corridor is not None:
                count += cv2.countNonZero(cv2.bitwise_and(mask, corridor)) >= self._config.wobble_min_vanished_px
        return count

    def _window(self, cid: str, rect: tuple[int, int, int, int]) -> tuple[slice, slice]:
        height, width = self._base[cid].shape[:2]
        margin = self._config.crop_margin_px
        x, y, w, h = rect
        return (slice(max(0, y - margin), min(height, y + h + margin)),
                slice(max(0, x - margin), min(width, x + w + margin)))

    def _observe_window(self, cid: str, window: tuple[slice, slice], after: np.ndarray) -> CameraObservation:
        """`observe_camera` auf einem Ausschnitt; `after` ist bereits zugeschnitten. Pixel zurück ins Vollbild."""
        rows, cols = window
        dx, dy = float(cols.start), float(rows.start)
        calibration = self._calibrations[cid]
        local = calibration.cropped((dx, dy), (cols.stop - cols.start, rows.stop - rows.start))
        observation = observe_camera(self._base[cid][window], after, local, self._config.detection)
        if observation.tip_px is None or observation.axis_px is None:
            return observation
        move = lambda point: (point[0] + dx, point[1] + dy)
        return dataclasses.replace(observation, tip_px=move(observation.tip_px),
                                   axis_px=(move(observation.axis_px[0]), move(observation.axis_px[1])))

    def _observe_remaining(self, cid: str, cleaned: np.ndarray) -> CameraObservation:
        rect = cv2.boundingRect(self._change_mask(self._base[cid], cleaned))
        window = self._window(cid, rect)
        return self._observe_window(cid, window, cleaned[window])

    def _changes(self, cid: str, added: np.ndarray, wobbling: list[_KnownDart]) -> list[_Change]:
        detection = self._config.detection
        count, labels, stats, _ = cv2.connectedComponentsWithStats(added, connectivity=8)
        changes = []
        for label in range(1, count):
            area = int(stats[label, cv2.CC_STAT_AREA])
            if area < detection.noise_area_px:
                continue
            window = self._window(cid, tuple(int(stats[label, i]) for i in (cv2.CC_STAT_LEFT, cv2.CC_STAT_TOP,
                                                                            cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT)))
            selected = labels[window] == label
            observation = None
            owner = None
            if wobbling:
                only = self._base[cid][window].copy()
                only[selected] = self._current[cid][window][selected]
                observation = self._observe_window(cid, window, only)
                owner = self._owner(cid, window, selected, observation, wobbling)
            changes.append(_Change(cid, window, selected, area, observation, owner))
        return changes

    def _owner(self, cid, window, selected, observation, wobbling) -> _KnownDart | None:
        for dart in wobbling:
            if observation.found and observation.axis_mm is not None:
                if self._matches(dart, cid, observation):
                    return dart
            else:
                corridor = self._corridor(dart, cid)
                if corridor is not None and np.any(corridor[window][selected]):
                    return dart
        return None

    def _apply_majority(self, changes: list[_Change], wobbling: list[_KnownDart]) -> None:
        """Stimmen genug Kameras einem Altdart zu, gehört auch die widersprechende Projektion einer anderen Kamera zu
        ihm, sofern ihre Achse durch seine Spitze läuft oder sie sein Band berührt. Sonst ist sie eigenständig."""
        config = self._config
        for dart in wobbling:
            voters = {c.camera_id for c in changes if c.dart is dart}
            if len(voters) < config.wobble_min_cameras:
                continue
            for change in changes:
                if change.dart is None and change.camera_id not in voters and self._on_axis(dart, change):
                    change.dart = dart

    def _on_axis(self, dart: _KnownDart, change: _Change) -> bool:
        observation = change.observation
        if observation is not None and observation.found and observation.axis_mm is not None:
            return _line_distance((dart.x_mm, dart.y_mm), observation.axis_mm) <= self._config.wobble_tip_mm
        corridor = self._corridor(dart, change.camera_id)
        return corridor is not None and bool(np.any(corridor[change.window][change.selected]))

    def _accept_wobble(self, change: _Change, cleaned: Frames) -> None:
        cid, window, selected = change.camera_id, change.window, change.selected
        cleaned[cid][window][selected] = self._base[cid][window][selected]
        change.dart.masks[cid][window][selected] = 1
        if change.observation is not None and change.observation.found and change.observation.axis_mm is not None:
            self._follow(change.dart, cid, change.observation)

    def _matches(self, dart: _KnownDart, cid: str, observation: CameraObservation) -> bool:
        config = self._config
        if _line_distance((dart.x_mm, dart.y_mm), observation.axis_mm) > config.wobble_tip_mm:
            return False
        known = dart.axes_mm.get(cid)
        return known is None or _axis_angle_deg(known, observation.axis_mm) <= config.wobble_axis_deg

    @staticmethod
    def _follow(dart: _KnownDart, cid: str, observation: CameraObservation) -> None:
        tip = (dart.x_mm, dart.y_mm)
        near, far = observation.axis_mm
        flip = math.dist(tip, far) < math.dist(tip, near)
        dart.axes_mm[cid] = observation.axis_mm[::-1] if flip else observation.axis_mm
        dart.axes_px[cid] = observation.axis_px[::-1] if flip else observation.axis_px

    def _agreeing_tips(self, observations: tuple) -> tuple:
        """Die Breite allein entscheidet nicht sicher, welches Achsenende die Spitze ist: Wähle je Kamera das Ende so,
        dass möglichst viele Kamerapaare in der Boardebene übereinstimmen, danach die Enden am dichtesten liegen.
        Die Qualität entscheidet weiter `fuse`."""
        found = [i for i, o in enumerate(observations) if o.found and o.axis_mm is not None]
        limit = self._config.detection.agreement_mm
        best_key, best_flips = None, ()
        for flips in itertools.product((False, True), repeat=len(found)):
            tips = [observations[i].axis_mm[1 if flip else 0] for i, flip in zip(found, flips)]
            distances = [math.dist(a, b) for a, b in itertools.combinations(tips, 2)]
            key = (-sum(d <= limit for d in distances), sum(distances), sum(flips))
            if best_key is None or key < best_key:
                best_key, best_flips = key, flips
        result = list(observations)
        for i, flip in zip(found, best_flips):
            if flip:
                o = result[i]
                result[i] = dataclasses.replace(o, tip_px=o.axis_px[1], tip_mm=o.axis_mm[1],
                                                axis_px=o.axis_px[::-1], axis_mm=o.axis_mm[::-1],
                                                axis_endpoint_error_mm=o.axis_endpoint_error_mm[::-1])
        return tuple(result)
