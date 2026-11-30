"""Leerbilder aufnehmen und je Kamera `calibrate_fit` aufrufen.

Die Kalibrierung landet in einem neuen Ordner und wird nie produktiv installiert. Geprüft wird vor
dem Fit nur, dass sich über den Satz nichts bewegt; ob das Board wirklich leer ist, bestätigt der
Nutzer ausdrücklich, die Geometrie prüft der Fit selbst.
"""
from __future__ import annotations

import json
import math
import time
import zlib
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..calibration import CalibrationError, CameraCalibration, fit_cli, load_calibration
from ..recording.format import encode_png, format_utc, utc_now, write_bytes_atomic
from .cameras import CameraError, FrameSource
from .session import CaptureConfig, reduce_frame

BOARD_FILE = "board.json"
IMAGES_DIR = "_leerbilder"
SET_TIMEOUT_S = 5.0
MASK_RADIUS_MM = 225.0
REDUCTION = 4


def board_masks(calibrations: Mapping[str, CameraCalibration]) -> dict[str, np.ndarray]:
    """Boardumkreis (r ≤ 225 mm) als Maske im reduzierten Bild."""
    masks = {}
    angles = np.linspace(0.0, 2.0 * math.pi, 180, endpoint=False)
    circle = np.column_stack((MASK_RADIUS_MM * np.sin(angles), MASK_RADIUS_MM * np.cos(angles)))
    for camera, calibration in calibrations.items():
        width, height = calibration.image_size
        points = calibration.to_image(circle) / REDUCTION
        mask = np.zeros((height // REDUCTION, width // REDUCTION), np.uint8)
        cv2.fillPoly(mask, [np.rint(points).astype(np.int32)], 1)
        masks[camera] = mask.astype(bool)
    return masks


def capture_empty_set(source: FrameSource, images: int, interval: float,
                      config: CaptureConfig = CaptureConfig()) -> dict[str, list[np.ndarray]]:
    """`images` Sätze mit Abstand `interval`: alle drei Kameras frisch, nur verschiedene Bilder."""
    result: dict[str, list[np.ndarray]] = {camera: [] for camera in source.cameras}
    last_t: dict[str, float] = {}
    seen: dict[str, set[int]] = {camera: set() for camera in source.cameras}
    for number in range(images):
        if number:
            time.sleep(interval)
        deadline = time.monotonic() + SET_TIMEOUT_S
        while True:
            frames, health = source.poll()
            usable = len(frames) == len(source.cameras) and all(
                h["status"] == "FRISCH" and h["identity"] for h in health.values())
            if usable and all(frames[c][1] > last_t.get(c, -math.inf)
                              and _crc(frames[c][0]) not in seen[c] for c in source.cameras):
                break
            if time.monotonic() > deadline:
                raise CameraError(f"Satz {number + 1}: keine drei frischen, neuen Bilder: {health}")
            time.sleep(0.02)
        for camera, (image, t) in frames.items():
            result[camera].append(image)
            last_t[camera] = t
            seen[camera].add(_crc(image))
        print(f"Leerbild {number + 1}/{images}")
    _check_stable(result, config)
    return result


def _crc(image: np.ndarray) -> int:
    return zlib.crc32(np.ascontiguousarray(image))


def _check_stable(images: Mapping[str, list[np.ndarray]], config: CaptureConfig) -> None:
    for camera, frames in images.items():
        reduced = [reduce_frame(frame) for frame in frames]
        for index, item in enumerate(reduced[1:], start=1):
            changed = np.count_nonzero(cv2.absdiff(item, reduced[0]) > config.pixel_threshold)
            fraction = changed / item.size
            if fraction > config.motion_fraction:
                raise CameraError(f"{camera}: Bewegung im Leerbildsatz (Bild {index + 1}, Anteil "
                                  f"{fraction:.4f}). Board und Kameras ruhig halten, neu starten.")


def _read_report(folder: Path) -> dict[str, Any]:
    file = folder / "fit-report.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def write_empty_set(folder: Path, captured: Mapping[str, list[np.ndarray]]) -> None:
    for camera, frames in captured.items():
        (folder / camera).mkdir(parents=True)
        for index, image in enumerate(frames):
            write_bytes_atomic(folder / camera / f"{index:02d}.png", encode_png(image), fsync=True)


def run_calibrate(*, source_factory: Callable[[], FrameSource], start: Path, out: Path,
                  confirm_board_empty: bool, images: int = 8, interval: float = 1.0,
                  light: str | None = None, cameras: tuple[str, ...]) -> int:
    if not confirm_board_empty:
        print("Abbruch: --confirm-board-empty fehlt. Erst bestätigen, dass das Board leer ist.")
        return 2
    if out.exists():
        print(f"Abbruch: {out} existiert bereits; eine Kalibrierung wird nie überschrieben.")
        return 2
    if images < 2:
        print("Abbruch: mindestens 2 Leerbilder nötig.")
        return 2
    for camera in cameras:
        load_calibration(start / camera / BOARD_FILE)  # früh scheitern, vor dem Kamerazugriff

    source = source_factory()
    source.start()
    try:
        captured = capture_empty_set(source, images, interval)
        identities = source.info()
    finally:
        source.stop()

    folder = out / IMAGES_DIR
    write_empty_set(folder, captured)

    results: dict[str, dict] = {}
    rejected = False
    for camera in cameras:
        target = out / camera
        print(f"Fit {camera} läuft ...")
        try:
            fit_cli.calibrate_fit(camera=camera, images=folder / camera,
                                  start=start / camera / BOARD_FILE, out=target,
                                  confirm_board_empty=True)
        except CalibrationError as exc:
            rejected = True
            results[camera] = {"status": "ABGELEHNT", "grund": str(exc), "cv_rms_mm": None,
                               "overlay": None}
            continue
        cv = _read_report(target).get("cross_validation") or {}
        results[camera] = {"status": "ANGENOMMEN", "cv_rms_mm": cv.get("rms_mm"),
                           "overlay": str(target / "overlay.png")}

    summary = {"created_at": format_utc(utc_now()), "light": light, "images": images,
               "start": str(start), "cameras": results, "identity": identities}
    (out / "kalibrierung.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                                           encoding="utf-8")
    for camera, entry in results.items():
        rms = entry["cv_rms_mm"]
        rms_text = "?" if rms is None else f"{rms:.2f} mm"
        print(f"{camera}: {entry['status']}, CV-RMS {rms_text}, "
              f"Overlay {entry.get('overlay') or entry.get('grund')}")
    print(f"Zusammenfassung: {out / 'kalibrierung.json'}")
    if rejected:
        print("Mindestens eine Kamera wurde abgelehnt; die anderen Ergebnisse bleiben erhalten.")
    return 1 if rejected else 0
