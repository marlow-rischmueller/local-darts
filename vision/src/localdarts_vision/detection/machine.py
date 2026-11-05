"""PK-05 Teil b: Zustandsautomat über Bildsätze. Deterministisch; Zeiten kommen vom Aufrufer.

`feed` prüft Bewegung und Leer-Nähe auf verkleinerten Graubildern. Die Auswertung in voller Auflösung läuft nur
einmal nach `settle_s` Ruhe sowie zur Bestätigung von LEER und in `reset_visit`.
"""
from __future__ import annotations

import dataclasses
import itertools
import math
from dataclasses import dataclass, field
from enum import Enum

import cv2
import numpy as np

from .config import DetectionConfig
from .fuse import DartQuality, FusedDart, fuse
from .observe import observe_camera

Frames = dict[str, np.ndarray]


class BoardObservation(Enum):
    LEER = "leer"
    BELEGT = "belegt"
    TEILENTNAHME = "teilentnahme"
    UNBEKANNT = "unbekannt"


@dataclass(frozen=True)
class MachineConfig:
    settle_s: float = 0.3                # so lange ohne Bewegung, bevor ausgewertet wird
    empty_confirm_s: float = 1.0         # so lange ununterbrochen nahe der Leer-Referenz für LEER
    max_frame_gap_s: float = 1.0         # größere Lücke zwischen Bildsätzen unterbricht Ruhe und Bestätigung
    scale_divisor: int = 4               # Verkleinerung für Bewegungs- und Leer-Prüfung
    motion_threshold: int = 10           # Graudifferenz im kleinen Bild, ab der ein Pixel als geändert gilt
    motion_min_px: int = 3               # so viele geänderte kleine Pixel je Kamera gelten als Bewegung
    empty_max_small_px: int = 8          # höchstens so viele kleine Pixel dürfen je Kamera von der Referenz abweichen
    empty_max_full_px: int = 60          # dasselbe in voller Auflösung, verbindlich für LEER
    occupied_dilate_px: int = 9          # Sicherheitsrand um steckende Darts
    known_dart_overlap: float = 0.25     # Änderung mit diesem Anteil auf einem steckenden Dart gehört zu ihm
    removal_min_px: int = 150            # so viel Dart-Fläche muss je Kamera verschwinden
    removal_min_cameras: int = 2         # in so vielen Kameras muss sie verschwinden
    multi_structure_cameras: int = 1     # ab so vielen Kameras mit mehreren Strukturen: UNSICHER
    detection: DetectionConfig = field(default_factory=DetectionConfig)


@dataclass(frozen=True)
class DartDetected:
    at: float
    dart: FusedDart


@dataclass(frozen=True)
class BoardChanged:
    at: float
    board: BoardObservation
    evidence: str


class DetectionMachine:
    def __init__(self, calibrations, config: MachineConfig = MachineConfig()) -> None:
        self._calibrations = dict(sorted(calibrations.items()))
        self._config = config
        self._state = "GESPERRT"
        self._board: BoardObservation | None = None
        self._empty: Frames | None = None
        self._empty_small: Frames = {}
        self._base: Frames = {}
        self._previous: Frames | None = None   # kleine Bilder des letzten gültigen Bildsatzes
        self._current: Frames | None = None    # letzter gültiger Bildsatz
        self._last_motion = float("-inf")
        self._last_at: float | None = None
        self._confirm_since: float | None = None
        self._disturbed = False                # seit dem letzten Stand war eine Hand oder Entnahme im Spiel
        self._rebase_pending = False

    @property
    def state(self) -> str:
        return self._state

    def set_empty_reference(self, frames: Frames) -> None:
        self._empty = None
        if not self._complete(frames):
            raise ValueError("Leer-Referenz braucht ein Bild je kalibrierter Kamera")
        self._empty = {cid: frames[cid].copy() for cid in self._calibrations}
        self._empty_small = {cid: self._shrink(img) for cid, img in self._empty.items()}
        self._base = dict(self._empty)
        self._current = dict(self._empty)
        self._previous = dict(self._empty_small)
        self._state = "RUHE"
        self._board = None
        self._last_motion = float("-inf")
        self._last_at = None
        self._confirm_since = None
        self._disturbed = False
        self._rebase_pending = False

    def reset_visit(self) -> None:
        """Macht das aktuelle ruhige Bild zur Basis. Ohne gültige Bilder bleibt alles, wie es ist."""
        if self._empty is None or self._current is None:
            return
        if self._last_at is None or self._last_at - self._last_motion >= self._config.settle_s:
            self._rebase()
        else:
            self._rebase_pending = True

    def feed(self, frames: Frames | None, at: float) -> list[DartDetected | BoardChanged]:
        if self._empty is None:
            return self._lock(at, "keine_referenz")
        if not self._complete(frames):
            return self._lock(at, "bilder_fehlen")

        events: list[DartDetected | BoardChanged] = []
        small = {cid: self._shrink(frames[cid]) for cid in self._calibrations}
        gap = self._last_at is not None and at - self._last_at > self._config.max_frame_gap_s
        moved = gap or self._previous is None or self._moved(self._previous, small)
        near_empty = all(self._near_empty_small(cid, img) for cid, img in small.items())
        self._previous = small
        self._current = {cid: frames[cid].copy() for cid in self._calibrations}
        self._last_at = at
        if moved:
            self._last_motion = at
        if gap or not near_empty:
            self._confirm_since = None
        if near_empty and self._confirm_since is None:
            self._confirm_since = at

        quiet = at - self._last_motion >= self._config.settle_s
        if moved and self._state != "GESPERRT":
            self._state = "BEWEGUNG"
        if quiet and self._rebase_pending:
            self._rebase()
        elif quiet and self._state == "BEWEGUNG":
            self._state = "BEREIT_ZUR_AUSWERTUNG"
            self._evaluate(at, events)
        if quiet and self._state != "BEWEGUNG":
            self._confirm_empty(at, events)
        return events

    # --- Bildvergleiche ---------------------------------------------------------------------------

    def _complete(self, frames: Frames | None) -> bool:
        if not frames or any(frames.get(cid) is None for cid in self._calibrations):
            return False
        if self._empty is None:
            return True
        return all(frames[cid].shape == self._empty[cid].shape for cid in self._calibrations)

    def _shrink(self, image: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        divisor = max(1, self._config.scale_divisor)
        size = (max(1, gray.shape[1] // divisor), max(1, gray.shape[0] // divisor))
        return cv2.resize(gray, size, interpolation=cv2.INTER_AREA)

    def _small_changes(self, a: np.ndarray, b: np.ndarray) -> int:
        diff = cv2.absdiff(a, b)
        return cv2.countNonZero(cv2.threshold(diff, self._config.motion_threshold - 1, 255, cv2.THRESH_BINARY)[1])

    def _moved(self, previous: Frames, small: Frames) -> bool:
        return any(self._small_changes(previous[cid], small[cid]) >= self._config.motion_min_px for cid in small)

    def _near_empty_small(self, cid: str, small: np.ndarray) -> bool:
        return self._small_changes(self._empty_small[cid], small) <= self._config.empty_max_small_px

    def _change_mask(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        diff = cv2.absdiff(a, b)
        if diff.ndim == 3:
            diff = cv2.max(cv2.max(diff[..., 0], diff[..., 1]), diff[..., 2])
        return (diff >= self._config.detection.diff_threshold).astype(np.uint8)

    def _empty_mask(self, images: Frames, cid: str) -> np.ndarray:
        return self._change_mask(self._empty[cid], images[cid])

    def _near_empty_full(self) -> bool:
        return all(cv2.countNonZero(self._empty_mask(self._current, cid)) <= self._config.empty_max_full_px
                   for cid in self._calibrations)

    # --- Übergänge --------------------------------------------------------------------------------

    def _report(self, at: float, board: BoardObservation, evidence: str, events: list) -> None:
        if board is not self._board:
            self._board = board
            events.append(BoardChanged(at, board, evidence))

    def _lock(self, at: float, evidence: str) -> list[BoardChanged]:
        self._state = "GESPERRT"
        self._previous = None
        self._current = None
        self._confirm_since = None
        self._rebase_pending = False
        self._disturbed = False
        events: list[BoardChanged] = []
        self._report(at, BoardObservation.UNBEKANNT, evidence, events)
        return events

    def _settle_on_current(self) -> None:
        self._base = dict(self._current)
        self._state = "RUHE"
        self._disturbed = False

    def _rebase(self) -> None:
        was_empty = self._board is BoardObservation.LEER
        self._settle_on_current()
        self._rebase_pending = False
        if self._near_empty_full():
            self._board = self._board if was_empty else None  # LEER meldet nur die Bestätigung
        else:
            self._board = BoardObservation.BELEGT

    def _covered(self, at: float, evidence: str, events: list) -> None:
        self._state = "ENTNAHME"
        self._disturbed = True
        self._report(at, BoardObservation.UNBEKANNT, evidence, events)

    def _confirm_empty(self, at: float, events: list) -> None:
        since = self._confirm_since
        if self._board is BoardObservation.LEER or since is None or at - since < self._config.empty_confirm_s:
            return
        if not self._near_empty_full():
            self._confirm_since = at
            return
        self._settle_on_current()
        self._report(at, BoardObservation.LEER, "referenz_bestaetigt", events)

    def _evaluate(self, at: float, events: list) -> None:
        config = self._config
        detection = config.detection
        if any(cv2.countNonZero(self._change_mask(self._base[cid], self._current[cid])) > detection.max_area_px
               for cid in self._calibrations):
            self._covered(at, "grosse_abdeckung", events)
            return
        if self._near_empty_full():
            if self._board is BoardObservation.LEER:
                self._state = "RUHE"
            else:
                self._state = "ENTNAHME"
                self._disturbed = True
            return

        cleaned: Frames = {}
        removed_cameras = 0
        multi_cameras = 0
        for cid in self._calibrations:
            cleaned[cid], structures = self._without_known_darts(cid)
            multi_cameras += structures >= 2
            area_before = cv2.countNonZero(self._empty_mask(self._base, cid))
            area_after = cv2.countNonZero(self._empty_mask(self._current, cid))
            removed_cameras += area_before - area_after >= config.removal_min_px

        if removed_cameras >= config.removal_min_cameras:
            self._settle_on_current()
            self._report(at, BoardObservation.TEILENTNAHME, "teilweise_rueckkehr", events)
            return
        if self._disturbed:
            self._settle_on_current()
            self._report(at, BoardObservation.BELEGT, "stand_nach_abdeckung", events)
            return

        observations = tuple(observe_camera(self._base[cid], cleaned[cid], calibration, detection)
                             for cid, calibration in self._calibrations.items())
        dart = fuse(self._agreeing_tips(observations), detection)
        if dart.quality is not DartQuality.KEIN_TREFFER:
            if multi_cameras >= config.multi_structure_cameras:
                dart = dataclasses.replace(dart, quality=DartQuality.UNSICHER)
            events.append(DartDetected(at, dart))
            self._settle_on_current()
            self._report(at, BoardObservation.BELEGT, "neuer_dart", events)
        elif any(o.reason in ("nicht_laenglich", "zu_gross") for o in observations):
            self._covered(at, "unklare_aenderung", events)
        else:
            self._settle_on_current()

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
                                                axis_px=o.axis_px[::-1], axis_mm=o.axis_mm[::-1])
        return tuple(result)

    def _without_known_darts(self, cid: str) -> tuple[np.ndarray, int]:
        """Setzt Änderungen an steckenden Darts auf die Basis zurück; zählt die übrigen Strukturen."""
        config = self._config
        detection = config.detection
        base, current = self._base[cid], self._current[cid]
        mask = self._change_mask(base, current)
        k = max(1, detection.close_kernel_px)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
        count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if count <= 1:
            return current, 0
        d = max(1, config.occupied_dilate_px)
        occupied = cv2.dilate(self._empty_mask(self._base, cid), np.ones((d, d), np.uint8))
        overlap = np.bincount(labels[occupied > 0], minlength=count)
        areas = stats[:, cv2.CC_STAT_AREA]
        known = overlap >= config.known_dart_overlap * areas
        known[0] = False
        structures = int(np.count_nonzero(~known[1:] & (areas[1:] >= detection.min_area_px)))
        if not known.any():
            return current, structures
        cleaned = current.copy()
        selected = known[labels]
        cleaned[selected] = base[selected]
        return cleaned, structures
