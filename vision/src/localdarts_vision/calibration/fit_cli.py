"""Offline-Artefakte für calibrate-fit; ausschließlich neue Zielverzeichnisse."""
from __future__ import annotations

import hashlib
import json
import math
import tempfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .board import BoardGeometry
from .fit import FitStatus, fit_projection
from .geometry import make_baseline, save_baseline
from .model import CalibrationError, load_calibration, save_calibration


class FitRejected(CalibrationError):
    def __init__(self, details: str, report: dict):
        super().__init__(details)
        self.report = report


def _overlay(calibration, image, geometry):
    result = image.copy()
    angles = np.linspace(0., 2*math.pi, 721)
    for radius in (geometry.bull_r, geometry.outer_bull_r, geometry.triple_inner_r,
                   geometry.triple_outer_r, geometry.double_inner_r, geometry.double_outer_r):
        points = calibration.to_image(np.column_stack((radius*np.sin(angles), radius*np.cos(angles))))
        cv2.polylines(result, [np.rint(points).astype(np.int32)], True, (255, 0, 255), 1, cv2.LINE_AA)
    radii = np.linspace(geometry.outer_bull_r, geometry.double_outer_r, 100)
    for sector in range(20):
        a = math.radians(18*sector+9)
        points = calibration.to_image(np.column_stack((radii*np.sin(a), radii*np.cos(a))))
        cv2.polylines(result, [np.rint(points).astype(np.int32)], False, (255, 255, 0), 1, cv2.LINE_AA)
    return result


def calibrate_fit(*, camera, images, start, out, confirm_board_empty: bool = False) -> None:
    """Erzeugt neue Artefakte nach Nutzerbestätigung eines leeren Boards im Bildsatz."""
    if confirm_board_empty is not True:
        raise CalibrationError(
            "Leeres Board in allen Eingabebildern ausdrücklich mit --confirm-board-empty bestätigen; "
            "die Bildprüfung schließt dünne Darts nicht aus. Overlay-Sichtprüfung nötig."
        )
    board_empty = {
        "confirmed_by_user": True,
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
        "limitation": "Bildprüfung schließt dünne Darts nicht aus; Bestätigung und Overlay-Sichtprüfung nötig",
    }
    target = Path(out)
    if target.exists():
        raise CalibrationError(f"Ziel muss ein neuer Ordner sein; board.json wird nie überschrieben: {target}")
    calibration = load_calibration(start)
    if calibration.camera_id != camera:
        raise CalibrationError(f"Kamera {camera} passt nicht zu {calibration.camera_id}")
    folder = Path(images)
    if not folder.is_dir():
        raise CalibrationError(f"Leerbildordner fehlt: {folder}")
    frames = []
    for path in sorted(folder.iterdir()):
        if path.suffix.casefold() not in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}:
            continue
        frame = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise CalibrationError(f"Leerbild nicht lesbar: {path}")
        frames.append(frame)
    geometry = BoardGeometry()
    fitted = fit_projection(frames, calibration, geometry)
    if fitted.status is FitStatus.ABGELEHNT:
        raise FitRejected(fitted.details, fitted.report)
    # Der Fit misst Normalabstände auf dem Board in mm.
    cal = replace(fitted.calibration, rms_px=None)
    reference = min(frames, key=lambda f: hashlib.sha256(f.tobytes()).hexdigest())
    baseline = make_baseline(cal, reference)
    overlay = _overlay(cal, reference, geometry)
    # Encode and validate everything before creating the destination. mkdir is
    # exclusive, also protecting against a concurrent writer creating the path.
    encoded = {}
    for name, image in (("board_reference.png", reference), ("overlay.png", overlay)):
        ok, data = cv2.imencode(".png", image)
        if not ok:
            raise CalibrationError(f"PNG nicht kodierbar: {name}")
        encoded[name] = data.tobytes()
    report = {**fitted.report, "board_empty": board_empty}
    report_text = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Same filesystem: the complete directory becomes visible in one rename.
    # TemporaryDirectory also cleans up write errors and KeyboardInterrupt.
    with tempfile.TemporaryDirectory(prefix=f".{target.name}-", dir=target.parent) as staging:
        pending = Path(staging) / "artifacts"
        pending.mkdir()
        for name, data in encoded.items():
            (pending / name).write_bytes(data)
        save_baseline(pending / "baseline.json", baseline)
        (pending / "fit-report.json").write_text(report_text, encoding="utf-8")
        save_calibration(pending / "board.json", cal, fit=report)
        if target.exists():
            raise CalibrationError(f"Ziel wurde während des Fits angelegt: {target}")
        pending.rename(target)
