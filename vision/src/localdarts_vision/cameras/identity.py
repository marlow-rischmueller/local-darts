"""Kameraidentität per Bildinhalt (E-03, CAM-002, CAM-006, EVT-16).

DSHOW-Indizes wechseln beim Umstecken und haben keine eigene Bedeutung. Deshalb wird jedes Bild
per SIFT (Ratio-Test, Homographie mit USAC_MAGSAC) gegen alle Referenzen geprüft. `identify` ist
zustandslos und rät nie: Eine Zuordnung gibt es nur, wenn alle Kriterien für alle Kameras gelten.

Die Homographie wird nur aus Merkmalen im Board-Bereich bestimmt (konvexe Hülle der Referenz-
Kalibrierpunkte, vergrößert), nicht aus dem ganzen Bild: Ein unveränderter Hintergrund darf ein
verschobenes Board nicht überstimmen. Die Inlier müssen den Bereich zudem räumlich abdecken.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import cv2
import numpy as np

from ..recording.format import decode_png

REFERENCE_IMAGE = "board_reference.png"
REFERENCE_POINTS = "board.json"

RATIO_TEST = 0.7
MIN_HOMOGRAPHY_MATCHES = 4
REPROJECTION_LIMIT_PX = 3.0
# Begrenzt die Rechenzeit je Kamerapaar (OV9732: 1280×720 wird auf 960×540 verkleinert).
MAX_FEATURE_SIDE_PX = 960
MAX_FEATURES = 4000
# Board-Bereich: konvexe Hülle der Referenzpunkte, vom Schwerpunkt aus um 15 % vergrößert.
BOARD_REGION_SCALE = 1.15
# Räumliche Abdeckung: Die Inlier müssen in mindestens so vielen der vier Quadranten um den
# Schwerpunkt liegen, in jedem mit mindestens so vielen Inliern.
MIN_COVERED_QUADRANTS = 3
MIN_INLIERS_PER_QUADRANT = 8


@dataclass(frozen=True, eq=False)
class Reference:
    camera_id: str
    image: np.ndarray
    points: np.ndarray  # Nx2 Kalibrierpunkte im Bild


@dataclass(frozen=True)
class IdentityConfig:
    min_inliers: int = 150
    min_ratio: float = 3.0
    max_drift_px: float = 12.0


class IdentityStatus(Enum):
    EINDEUTIG = "EINDEUTIG"
    MEHRDEUTIG = "MEHRDEUTIG"
    UNBEKANNT = "UNBEKANNT"


@dataclass(frozen=True)
class CameraMatch:
    """Beste Referenz eines Geräts; `camera_id` und `drift_px` nur ab `min_inliers`."""

    device: int
    camera_id: str | None
    inliers: int
    runner_up: int
    drift_px: float | None


@dataclass(frozen=True)
class IdentityResult:
    status: IdentityStatus
    assignment: dict[str, int]  # nur bei EINDEUTIG gefüllt
    matches: tuple[CameraMatch, ...]


@dataclass(frozen=True, eq=False)
class _Board:
    """Board-Bereich einer Referenz in Koordinaten des Referenzbilds."""

    hull: np.ndarray  # Nx1x2, float32, vergrößert
    center: np.ndarray  # Schwerpunkt (x, y)
    points: np.ndarray  # Kalibrierpunkte, deren Verschiebung geprüft wird


@dataclass(frozen=True, eq=False)
class _Features:
    points: np.ndarray  # Nx2 in Koordinaten des Originalbilds
    descriptors: np.ndarray | None


def load_references(directory: str | Path) -> dict[str, Reference]:
    """Lädt `<directory>/<camera_id>/` mit Referenzbild und Punkten.

    Eine unvollständige Referenz löst eine Ausnahme aus: Stillschweigend ausgelassen würde die
    Kamera nur als fehlende Zuordnung auffallen. Ordner mit führendem `_` (z. B. `_leerbilder` aus
    `calibrate`) sind keine Kameras.
    """
    folders = sorted(path for path in Path(directory).iterdir()
                     if path.is_dir() and not path.name.startswith("_"))
    return {folder.name: _load_reference(folder) for folder in folders}


def _load_reference(folder: Path) -> Reference:
    # Über Bytes statt cv2.imread: Das scheitert unter Windows an Nicht-ASCII-Pfaden.
    image = decode_png((folder / REFERENCE_IMAGE).read_bytes())
    if image is None:
        raise ValueError(f"{folder / REFERENCE_IMAGE}: Bild nicht lesbar")
    data = json.loads((folder / REFERENCE_POINTS).read_text(encoding="utf-8"))
    points = np.array(list(data["points"].values()), dtype=np.float64).reshape(-1, 2)
    if not len(points):
        raise ValueError(f"{folder / REFERENCE_POINTS}: keine Kalibrierpunkte")
    return Reference(folder.name, image, points)


def identify(frames: dict[int, np.ndarray], references: dict[str, Reference],
             config: IdentityConfig = IdentityConfig()) -> IdentityResult:
    reference_features = {cid: _features(ref.image) for cid, ref in references.items()}
    boards = {cid: _board(ref.points) for cid, ref in references.items()}
    matches = tuple(
        _best_match(device, _features(frames[device]), reference_features, boards, config)
        for device in sorted(frames))

    claimed = [match.camera_id for match in matches if match.camera_id is not None]
    if len(claimed) != len(set(claimed)):
        return IdentityResult(IdentityStatus.MEHRDEUTIG, {}, matches)
    bijective = (bool(references) and len(matches) == len(references)
                 and set(claimed) == set(references))
    if bijective and all(_is_certain(match, config) for match in matches):
        assignment = {match.camera_id: match.device for match in matches}
        return IdentityResult(IdentityStatus.EINDEUTIG, assignment, matches)
    return IdentityResult(IdentityStatus.UNBEKANNT, {}, matches)


def _is_certain(match: CameraMatch, config: IdentityConfig) -> bool:
    return (match.drift_px is not None and match.drift_px <= config.max_drift_px
            and match.inliers >= config.min_ratio * match.runner_up)


def _best_match(device: int, frame: _Features, reference_features: dict[str, _Features],
                boards: dict[str, _Board | None], config: IdentityConfig) -> CameraMatch:
    results = sorted(
        ((*_compare(reference_features[cid], frame, boards[cid]), cid) for cid in boards),
        key=lambda result: result[0], reverse=True)
    best_inliers, best_drift, best_id = results[0] if results else (0, None, None)
    runner_up = results[1][0] if len(results) > 1 else 0
    if best_inliers < config.min_inliers:
        return CameraMatch(device, None, best_inliers, runner_up, None)
    return CameraMatch(device, best_id, best_inliers, runner_up, best_drift)


def _features(image: np.ndarray) -> _Features:
    no_features = _Features(np.empty((0, 2), dtype=np.float32), None)
    if image.size == 0:
        return no_features
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    scale = min(1.0, MAX_FEATURE_SIDE_PX / max(gray.shape))
    if scale < 1.0:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    keypoints, descriptors = cv2.SIFT_create(nfeatures=MAX_FEATURES).detectAndCompute(gray, None)
    if descriptors is None:
        return no_features
    return _Features(cv2.KeyPoint_convert(keypoints) / scale, descriptors)


def _board(points: np.ndarray) -> _Board | None:
    """Board-Bereich aus den Referenzpunkten; `None`, wenn die Punkte keine Fläche aufspannen."""
    if len(points) < 3:
        return None
    hull = cv2.convexHull(points.astype(np.float32))
    if hull is None or len(hull) < 3 or cv2.contourArea(hull) <= 0.0:
        return None
    center = hull.reshape(-1, 2).mean(axis=0)
    return _Board((center + (hull - center) * BOARD_REGION_SCALE).astype(np.float32), center,
                  points)


def _in_board(board: _Board, points: np.ndarray) -> np.ndarray:
    return np.array([cv2.pointPolygonTest(board.hull, (float(x), float(y)), False) >= 0
                     for x, y in points], dtype=bool)


def _covers_board(board: _Board, inliers: np.ndarray) -> bool:
    """Inlier (Referenzkoordinaten) in genug Quadranten um den Schwerpunkt."""
    right = inliers[:, 0] >= board.center[0]
    below = inliers[:, 1] >= board.center[1]
    counts = [int(np.count_nonzero(mask)) for mask in
              (right & below, right & ~below, ~right & below, ~right & ~below)]
    return sum(count >= MIN_INLIERS_PER_QUADRANT for count in counts) >= MIN_COVERED_QUADRANTS


def _compare(reference: _Features, frame: _Features,
             board: _Board | None) -> tuple[int, float | None]:
    """Inlier der Homographie Referenz → Bild (nur Board-Bereich) und größte Verschiebung der
    Kalibrierpunkte. Ohne Board-Bereich oder bei zu geringer Abdeckung: kein Treffer."""
    if board is None or len(reference.points) < 2 or len(frame.points) < 2:
        return 0, None
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(reference.descriptors, frame.descriptors, k=2)
    good = [first for first, second in pairs if first.distance < RATIO_TEST * second.distance]
    source = reference.points[[match.queryIdx for match in good]]
    target = frame.points[[match.trainIdx for match in good]]
    inside = _in_board(board, source) if len(good) else np.empty(0, dtype=bool)
    source, target = source[inside], target[inside]
    if len(source) < MIN_HOMOGRAPHY_MATCHES:
        return 0, None
    homography, mask = cv2.findHomography(source, target, cv2.USAC_MAGSAC, REPROJECTION_LIMIT_PX)
    if homography is None:
        return 0, None
    keep = mask.ravel().astype(bool)
    if not _covers_board(board, source[keep]):
        return 0, None
    return int(keep.sum()), _drift(homography, board.points)


def _drift(homography: np.ndarray, points: np.ndarray) -> float | None:
    if not len(points):
        return None
    original = points.reshape(-1, 1, 2).astype(np.float64)
    moved = cv2.perspectiveTransform(original, homography)
    return float(np.linalg.norm(moved - original, axis=2).max())
