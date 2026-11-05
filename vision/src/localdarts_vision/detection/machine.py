"""PK-05 Teil b: Zustandsautomat über Bildsätze. Deterministisch; Zeiten kommen vom Aufrufer.

`feed` vergleicht Bildsätze per Maximalaggregation der Farbdifferenzen, damit dünne Linien und gleich helle
Farbänderungen erhalten bleiben. Die Leerprüfung läuft in voller Auflösung bei jedem Bildsatz, solange das Board
nicht als leer gilt. Die teure Auswertung läuft nur einmal nach `settle_s` Ruhe. Sie darf 150 ms dauern, wenn der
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

from .config import DetectionConfig
from .fuse import DartQuality, FusedDart, fuse
from .observe import CameraObservation, observe_camera

Frames = dict[str, np.ndarray]
Axis = tuple[tuple[float, float], tuple[float, float]]


class BoardObservation(Enum):
    LEER = "leer"
    BELEGT = "belegt"
    TEILENTNAHME = "teilentnahme"
    UNBEKANNT = "unbekannt"


@dataclass(frozen=True)
class MachineConfig:
    settle_s: float = 0.3                # so lange ohne Bewegung, bevor ausgewertet wird
    empty_confirm_s: float = 1.0         # so lange ununterbrochen vollständig geprüft leer für LEER
    max_frame_gap_s: float = 1.0         # größere Lücke zwischen Bildsätzen unterbricht Ruhe und Bestätigung
    scale_divisor: int = 4               # Kantenlänge des Max-Poolings der Bewegungsprüfung
    motion_threshold: int = 20           # Farbdifferenz, ab der ein gepoolter Wert als geändert gilt
    motion_min_px: int = 3               # so viele geänderte gepoolte Werte je Kamera gelten als Bewegung
    empty_max_full_px: int = 60          # höchstens so viele Pixel dürfen je Kamera von der Referenz abweichen
    removal_min_px: int = 150            # so viel Dart-Fläche muss je Kamera verschwinden
    removal_min_cameras: int = 2         # in so vielen Kameras muss sie verschwinden
    multi_structure_cameras: int = 1     # ab so vielen Kameras mit mehreren Strukturen: UNSICHER
    tip_window_px: int = 8               # halbe Fensterbreite um eine bekannte Spitze im Bild
    tip_present_px: int = 3              # so viele Pixel im Fenster: der Dart steckt noch
    wobble_tip_mm: float = 8.0           # Achse der Änderung läuft so nah an einer bekannten Spitze vorbei
    wobble_axis_deg: float = 25.0        # höchstens so viel weicht ihre Achse von der des Darts ab
    wobble_corridor_px: int = 15         # Breite des Bandes um einen bekannten Dart im Bild
    wobble_min_vanished_px: int = 30     # so viele Pixel müssen im Band verschwinden, sonst steht der Altdart unverändert
    wobble_min_cameras: int = 2          # in so vielen Kameras
    close_dart_mm: float = 15.0          # neuer Dart so nah an einem alten: höchstens UNSICHER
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


@dataclass
class _KnownDart:
    """Gemeldeter Dart: Die Spitze steht fest, die Achsen je Kamera folgen dem Wackeln."""
    x_mm: float
    y_mm: float
    axes_px: dict[str, Axis]
    axes_mm: dict[str, Axis]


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
    def __init__(self, calibrations, config: MachineConfig = MachineConfig()) -> None:
        self._calibrations = dict(sorted(calibrations.items()))
        self._config = config
        self._state = "GESPERRT"
        self._board: BoardObservation | None = None
        self._empty: Frames | None = None
        self._base: Frames = {}
        self._current: Frames | None = None    # letzter gültiger Bildsatz
        self._known: list[_KnownDart] = []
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
        self._base = dict(self._empty)
        self._current = dict(self._empty)
        self._known = []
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
        if self._last_at is not None and at < self._last_at:
            return self._lock(at, "zeitruecksprung")
        if not self._complete(frames):
            return self._lock(at, "bilder_fehlen")

        events: list[DartDetected | BoardChanged] = []
        current = {cid: frames[cid].copy() for cid in self._calibrations}
        gap = self._last_at is not None and at - self._last_at > self._config.max_frame_gap_s
        moved = gap or self._current is None or self._moved(self._current, current)
        self._current = current
        self._last_at = at
        if moved:
            self._last_motion = at
        if gap or self._board is BoardObservation.LEER or not self._near_empty():
            self._confirm_since = None
        elif self._confirm_since is None:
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

    @staticmethod
    def _difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        diff = cv2.absdiff(a, b)
        if diff.ndim == 3:
            diff = cv2.max(cv2.max(diff[..., 0], diff[..., 1]), diff[..., 2])
        return diff

    def _moved(self, previous: Frames, current: Frames) -> bool:
        step = max(1, self._config.scale_divisor)
        kernel = np.ones((step, step), np.uint8)
        threshold = self._config.motion_threshold
        for cid, image in current.items():
            pooled = cv2.dilate(self._difference(previous[cid], image), kernel)[::step, ::step]
            if np.count_nonzero(pooled >= threshold) >= self._config.motion_min_px:
                return True
        return False

    def _change_mask(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return (self._difference(a, b) >= self._config.detection.diff_threshold).astype(np.uint8)

    def _empty_mask(self, images: Frames, cid: str) -> np.ndarray:
        return self._change_mask(self._empty[cid], images[cid])

    def _near_empty(self) -> bool:
        return all(cv2.countNonZero(self._empty_mask(self._current, cid)) <= self._config.empty_max_full_px
                   for cid in self._calibrations)

    # --- Übergänge --------------------------------------------------------------------------------

    def _report(self, at: float, board: BoardObservation, evidence: str, events: list) -> None:
        if board is not self._board:
            self._board = board
            events.append(BoardChanged(at, board, evidence))

    def _lock(self, at: float, evidence: str) -> list[BoardChanged]:
        self._state = "GESPERRT"
        self._current = None
        self._last_at = at
        self._last_motion = float("-inf")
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
        self._known = []
        if self._near_empty():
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
        self._settle_on_current()
        self._known = []
        self._report(at, BoardObservation.LEER, "referenz_bestaetigt", events)

    # --- Auswertung -------------------------------------------------------------------------------

    def _evaluate(self, at: float, events: list) -> None:
        config = self._config
        detection = config.detection
        if any(cv2.countNonZero(self._change_mask(self._base[cid], self._current[cid])) > detection.max_area_px
               for cid in self._calibrations):
            self._covered(at, "grosse_abdeckung", events)
            return
        if self._near_empty():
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
            changed = self._change_mask(self._base[cid], self._current[cid])
            vanished[cid] = cv2.bitwise_and(changed, cv2.bitwise_not(occupied[cid] * 255))
            added[cid] = cv2.morphologyEx(cv2.bitwise_and(changed, occupied[cid]), cv2.MORPH_CLOSE,
                                          np.ones((k, k), np.uint8))
            cleaned[cid] = self._current[cid].copy()
            drop = (vanished[cid] > 0) & (added[cid] == 0)
            cleaned[cid][drop] = self._base[cid][drop]
            before_px = cv2.countNonZero(self._empty_mask(self._base, cid))
            removed_cameras += before_px - cv2.countNonZero(occupied[cid]) >= config.removal_min_px

        gone = [dart for dart in self._known if not self._still_there(dart, occupied)]
        if removed_cameras >= config.removal_min_cameras and (gone or not self._known):
            self._known = [dart for dart in self._known if dart not in gone]
            self._settle_on_current()
            self._report(at, BoardObservation.TEILENTNAHME, "teilweise_rueckkehr", events)
            return
        if self._disturbed:
            self._settle_on_current()
            self._report(at, BoardObservation.BELEGT, "stand_nach_abdeckung", events)
            return

        wobbling = [dart for dart in self._known if self._vanished_cameras(dart, vanished) >= config.wobble_min_cameras]
        multi_cameras = 0
        for cid in self._calibrations:
            multi_cameras += self._drop_wobble(cid, wobbling, added[cid], cleaned) >= 2

        observations = tuple(observe_camera(self._base[cid], cleaned[cid], calibration, detection)
                             for cid, calibration in self._calibrations.items())
        dart = fuse(self._agreeing_tips(observations), detection)
        if dart.quality is not DartQuality.KEIN_TREFFER:
            if multi_cameras >= config.multi_structure_cameras or self._close_to_known(dart):
                dart = dataclasses.replace(dart, quality=DartQuality.UNSICHER)
            events.append(DartDetected(at, dart))
            self._known.append(self._remember(dart))
            self._settle_on_current()
            self._report(at, BoardObservation.BELEGT, "neuer_dart", events)
        elif any(o.reason in ("nicht_laenglich", "zu_gross") for o in observations):
            self._covered(at, "unklare_aenderung", events)
        else:
            self._settle_on_current()

    def _remember(self, dart: FusedDart) -> _KnownDart:
        found = [o for o in dart.observations if o.found and o.axis_px is not None and o.axis_mm is not None]
        return _KnownDart(dart.x_mm, dart.y_mm, {o.camera_id: o.axis_px for o in found},
                          {o.camera_id: o.axis_mm for o in found})

    def _close_to_known(self, dart: FusedDart) -> bool:
        return any(math.hypot(dart.x_mm - k.x_mm, dart.y_mm - k.y_mm) <= self._config.close_dart_mm for k in self._known)

    def _still_there(self, dart: _KnownDart, occupied: dict[str, np.ndarray]) -> bool:
        config = self._config
        window = config.tip_window_px
        empty_cameras = 0
        for cid, calibration in self._calibrations.items():
            x, y = calibration.to_image([(dart.x_mm, dart.y_mm)])[0]
            x0, y0 = max(0, int(x) - window), max(0, int(y) - window)
            patch = occupied[cid][y0:int(y) + window + 1, x0:int(x) + window + 1]
            empty_cameras += cv2.countNonZero(patch) < config.tip_present_px
        return empty_cameras < config.removal_min_cameras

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

    def _drop_wobble(self, cid: str, wobbling: list[_KnownDart], added: np.ndarray, cleaned: Frames) -> int:
        """Setzt Strukturen wackelnder Altdarts auf die Basis zurück und zählt die übrigen."""
        detection = self._config.detection
        count, labels, stats, _ = cv2.connectedComponentsWithStats(added, connectivity=8)
        structures = 0
        base = self._base[cid]
        for label in range(1, count):
            area = int(stats[label, cv2.CC_STAT_AREA])
            if area < detection.noise_area_px:
                continue
            selected = labels == label
            if wobbling and self._belongs_to_wobble(cid, selected, wobbling, cleaned[cid]):
                cleaned[cid][selected] = base[selected]
            elif area >= detection.min_area_px:
                structures += 1
        return structures

    def _belongs_to_wobble(self, cid: str, selected: np.ndarray, wobbling: list[_KnownDart], image: np.ndarray) -> bool:
        config = self._config
        base = self._base[cid]
        only = base.copy()
        only[selected] = image[selected]
        observation = observe_camera(base, only, self._calibrations[cid], config.detection)
        for dart in wobbling:
            if observation.found and observation.axis_mm is not None:
                if self._matches(dart, cid, observation):
                    self._follow(dart, cid, observation)
                    return True
            else:
                corridor = self._corridor(dart, cid)
                if corridor is not None and np.any(corridor[selected]):
                    return True
        return False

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
                                                axis_px=o.axis_px[::-1], axis_mm=o.axis_mm[::-1])
        return tuple(result)
