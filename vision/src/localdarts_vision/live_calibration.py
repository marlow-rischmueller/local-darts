"""Leerbildsätze und Fit für die geführte Kalibrierung im Live-Worker."""
from __future__ import annotations

import json
import math
import multiprocessing
import os
import sys
import threading
import time
from concurrent.futures import Future
from multiprocessing.pool import ThreadPool
from pathlib import Path

import cv2

from .calibration import CalibrationError, fit_cli
from .calibration.fit import MAX_CV_RMS_MM, MAX_IMAGE_RMS_MM, MAX_TRAIN_RMS_MM
from .dataset.calibrate import BOARD_FILE, IMAGES_DIR, SET_TIMEOUT_S, _check_stable, _crc, write_empty_set
from .dataset.session import CaptureConfig
from .recording.format import format_utc, utc_now

IMAGE_COUNT = 8
INTERVAL_S = 1.0
# V1: Der Fit ist überwiegend Python-/numpy-Code unter der GIL; Threads bremsen sich aus (REPLAY: seriell
# ~13 s, drei Threads ~17 s, drei Prozesse ~5-6 s). Eigene Prozesse (spawn) je Kamera, im Worker-Job-Objekt.
# False: Threads im selben Prozess, nur für Tests mit ersetztem fit_cli.calibrate_fit.
FIT_IN_PROCESSES = True
FIT_POLL_S = 0.1
# Ein abgestürzter Pool-Prozess liefert nie ein Ergebnis (multiprocessing.Pool): Frist statt Hängen.
# Normal ~5 s je Satz (HW2), unter Last seriell bis ~20 s gemessen.
FIT_TIMEOUT_S = 120.0


def _rms(value):
    return value if type(value) in (int, float) and 0 <= value < math.inf else None


def _camera_result(report: dict, reason: str | None = None) -> dict:
    normal = _rms(report.get("normal_rms_mm"))
    validation = report.get("cross_validation")
    cv = _rms(validation.get("rms_mm")) if isinstance(validation, dict) else None
    images = report.get("image_rms_mm")
    if reason is None:
        if (report.get("error") or report.get("errors") or report.get("ok") is False
                or str(report.get("status", "")).lower() in ("abgelehnt", "failed", "error")):
            reason = "Fit-Bericht meldet einen Fehler."
        elif normal is None or normal > MAX_TRAIN_RMS_MM:
            reason = f"Normal-RMS fehlt oder überschreitet {MAX_TRAIN_RMS_MM:g} mm."
        elif cv is None or cv > MAX_CV_RMS_MM:
            reason = f"CV-RMS fehlt oder überschreitet {MAX_CV_RMS_MM:g} mm."
        elif not isinstance(images, dict) or not images or any(
                (rms := _rms(value)) is None or rms > MAX_IMAGE_RMS_MM for value in images.values()):
            reason = f"Bild-RMS fehlt oder überschreitet {MAX_IMAGE_RMS_MM:g} mm."
    return {"ok": reason is None, "normal_rms_mm": normal, "cv_rms_mm": cv, "reason": reason}


def camera_fit_result(folder: Path) -> dict:
    report = json.loads((folder / "fit-report.json").read_text(encoding="utf-8-sig"))
    if not isinstance(report, dict):
        raise CalibrationError(f"{folder.name}: Fit-Bericht muss ein JSON-Objekt sein.")
    return _camera_result(report)


def fit_camera(camera: str, images: Path, start: Path, out: Path) -> dict:
    """Fit einer Kamera; Ablehnungen und erwartete Fehler werden zum Kameraergebnis."""
    try:
        fit_cli.calibrate_fit(camera=camera, images=images, start=start, out=out, confirm_board_empty=True)
        return camera_fit_result(out)
    except fit_cli.FitRejected as exc:
        return _camera_result(exc.report, str(exc))
    except (CalibrationError, OSError, ValueError, cv2.error) as exc:
        return _camera_result({}, str(exc))


_BELOW_NORMAL_PRIORITY_CLASS = 0x4000


def _init_fit_process() -> None:
    # stdout des Workers ist der JSON-Lines-Kanal zur App: im Kind auf stderr umlenken (V1-Review Auflage 1).
    sys.stdout.flush()
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    # Fit neben laufender Erkennung: niedrigere Priorität (V1-Review Empfehlung).
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), _BELOW_NORMAL_PRIORITY_CLASS)
    # Drei Fits auf vier Kernen: keine zusätzlichen OpenCV-Threads je Prozess. Numerisch gleich (V1-Nachweis).
    cv2.setNumThreads(1)


def fit_cameras(jobs: dict[str, tuple[Path, Path, Path]], stop: threading.Event) -> dict:
    """Fittet alle Kameras gleichzeitig; Ergebnis in Eingabereihenfolge wie beim seriellen Fit.

    Unerwartete Ausnahmen werden erst nach Ende aller Fits in Kamerareihenfolge weitergegeben.
    Bei `stop` werden laufende Prozesse beendet; ihre Teilausgaben liegen nur im Staging-Ordner.
    """
    if stop.is_set():
        raise CalibrationError("Worker wird beendet.")
    if FIT_IN_PROCESSES:
        pool = multiprocessing.get_context("spawn").Pool(len(jobs), initializer=_init_fit_process)
    else:
        pool = ThreadPool(len(jobs))
    with pool:  # __exit__ beendet die Prozesse (terminate), auch bei Abbruch
        pending = {cid: pool.apply_async(fit_camera, (cid, *job)) for cid, job in jobs.items()}
        deadline = time.monotonic() + FIT_TIMEOUT_S
        while not all(result.ready() for result in pending.values()):
            if stop.wait(FIT_POLL_S):
                raise CalibrationError("Worker wird beendet.")
            if time.monotonic() >= deadline:
                raise CalibrationError(f"Kalibrier-Fit nicht innerhalb von {FIT_TIMEOUT_S:g} s beendet.")
        return {cid: result.get() for cid, result in pending.items()}


class CalibrationCapture:
    def __init__(self, request_id: str, start: Path, out: Path, cameras: tuple[str, ...]):
        self.request_id, self.start, self.out = request_id, start, out
        self._pending = out.with_name(f".{out.name}.tmp")
        self.images = {cid: [] for cid in cameras}
        self._seen = {cid: set() for cid in cameras}
        self._last_stamps: dict[str, float] = {}
        self._generations: dict | None = None
        self._next_at = -math.inf
        self._count = 0
        self.deadline = time.monotonic() + SET_TIMEOUT_S
        self.fit: Future | None = None
        self.created = False

    def add_frames(self, frames: dict, at: float, metadata: dict, health: dict) -> bool:
        stamps = {}
        generations = {}
        for cid in self.images:
            info = metadata.get(cid, {})
            if not isinstance(info, dict):
                return False
            stamp = info.get("source_t")
            generation = info.get("generation")
            if (info.get("identity_valid") is not True or type(stamp) not in (int, float)
                    or not -math.inf < stamp < math.inf or type(generation) is not int
                    or health.get(cid, {}).get("status") not in ("OK", "FRISCH")):
                return False
            stamps[cid] = stamp
            generations[cid] = generation
        if self._generations is not None and self._generations != generations:
            raise CalibrationError("Kamerageneration während der Leerbildaufnahme gewechselt.")
        if at < self._next_at or any(stamps[cid] <= self._last_stamps[cid] for cid in self._last_stamps):
            return False
        hashes = {cid: _crc(frames[cid]) for cid in self.images}
        if any(hashes[cid] in self._seen[cid] for cid in self.images):
            return False
        for cid, images in self.images.items():
            images.append(frames[cid].copy())
            self._seen[cid].add(hashes[cid])
        self._generations, self._last_stamps = generations, stamps
        self._next_at = at + INTERVAL_S
        self.deadline = time.monotonic() + INTERVAL_S + SET_TIMEOUT_S
        self._count += 1
        return self._count == IMAGE_COUNT

    def start_fit(self, stop: threading.Event) -> None:
        result = Future()

        def run():
            try:
                result.set_result(self._fit(stop))
            except Exception as exc:
                result.set_exception(exc)

        threading.Thread(target=run, name="live-calibration-fit", daemon=True).start()
        self.fit = result

    def _fit(self, stop: threading.Event) -> dict:
        _check_stable(self.images, CaptureConfig())
        if stop.is_set():
            raise CalibrationError("Worker wird beendet.")
        self._pending.mkdir()
        folder = self._pending / IMAGES_DIR
        write_empty_set(folder, self.images)
        cameras = fit_cameras({cid: (folder / cid, self.start / cid / BOARD_FILE, self._pending / cid)
                               for cid in self.images}, stop)
        if stop.is_set():
            raise CalibrationError("Worker wird beendet.")
        summary = {"created_at": format_utc(utc_now()), "images": IMAGE_COUNT, "start": str(self.start),
                   "cameras": cameras}
        (self._pending / "kalibrierung.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                                                       encoding="utf-8")
        return cameras

    def publish(self) -> None:
        if self.out.exists() or self.out.is_symlink():
            raise CalibrationError(f"Kalibrierordner existiert bereits: {self.out.name}")
        self._pending.rename(self.out)
        self.created = True
