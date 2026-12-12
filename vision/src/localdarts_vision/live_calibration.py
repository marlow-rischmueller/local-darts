"""Leerbildsätze und Fit für die geführte Kalibrierung im Live-Worker."""
from __future__ import annotations

import json
import math
import multiprocessing
import os
import re
import shutil
import sys
import threading
import time
from concurrent.futures import Future
from datetime import datetime
from pathlib import Path

import cv2

from .calibration import CalibrationError, fit_cli
from .calibration.fit import MAX_CV_RMS_MM, MAX_IMAGE_RMS_MM, MAX_TRAIN_RMS_MM
from .dataset.calibrate import BOARD_FILE, IMAGES_DIR, SET_TIMEOUT_S, _check_stable, _crc, write_empty_set
from .dataset.session import CaptureConfig
from .recording.format import format_utc, utc_now

IMAGE_COUNT = 8
INTERVAL_S = 1.0
# HW3/H2: Live-Fit seriell im Worker-Prozess (Kamera für Kamera, HW2 ~22 s bewährt). Der V1-Parallelfit in eigenen
# spawn-Prozessen (REPLAY ~5-6 s statt ~13 s) blieb am Gerät hängen: Aus dem Live-Worker (Konsolen-Starter, Job-Objekt,
# stdout als JSON-Lines-Kanal) kamen die Kinder nie über den Interpreterstart hinaus. Pool bleibt abgeschaltet, bis ein
# Test über den echten Startpfad (Starter -> Worker -> Fit) grün ist; True schaltet ihn wieder ein.
FIT_IN_PROCESSES = False
FIT_POLL_S = 0.1
# Ein abgestürzter Pool-Prozess liefert nie ein Ergebnis (multiprocessing.Pool): Frist statt Hängen.
# Normal ~5 s je Satz (HW2), unter Last seriell bis ~20 s gemessen.
FIT_TIMEOUT_S = 120.0
JOB_DIR_FORMAT = "%Y-%m-%d_%H%M%S"
_JOB_STAGING = re.compile(r"\.([0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{6})\.tmp")


def cleanup_abandoned_jobs(pointer: Path, active: Path) -> None:
    root = pointer.parent.resolve()
    protected = {active.resolve()}
    # Auch ein konfigurierter alternativer Zeiger darf keine von active.json
    # referenzierte Kalibrierung zur Bereinigung freigeben.
    for path in {pointer, root / "active.json"}:
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            if path.is_symlink():
                return
            continue
        if not isinstance(data, dict) or not isinstance(data.get("dir"), str):
            return
        protected.add(root / data["dir"])
        protected.add((root / data["dir"]).resolve())
    cutoff = time.time() - 3600
    for folder in root.iterdir():
        match = _JOB_STAGING.fullmatch(folder.name)
        if not match or folder in protected:
            continue
        try:
            datetime.strptime(match[1], JOB_DIR_FORMAT)
        except ValueError:
            continue
        if (folder.is_symlink() or folder.is_junction() or not folder.is_dir()
                or folder.resolve() != folder or folder.stat().st_mtime >= cutoff):
            continue
        shutil.rmtree(folder)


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
        result = camera_fit_result(out)
        if (out / "overlay.png").is_file():
            result["overlay_dir"] = out.name
        return result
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


def _fit_serial(jobs: dict[str, tuple[Path, Path, Path]], stop: threading.Event, progress) -> dict:
    """Kamera für Kamera im Worker-Prozess (HW3/H2); Stopp und Frist beenden das Warten sofort.

    Ein laufender Fit lässt sich nicht unterbrechen: Er endet im Hintergrund, schreibt nur in seinen Staging-Ordner,
    und danach startet keine weitere Kamera.
    """
    results: dict = {}
    errors: dict = {}
    cancel, done = threading.Event(), threading.Event()

    def run():
        try:
            for cid, job in jobs.items():
                if cancel.is_set() or stop.is_set():
                    return
                try:
                    if progress is not None:
                        progress("fit", [cid])
                    results[cid] = fit_camera(cid, *job)
                except Exception as exc:  # noqa: BLE001 - wie beim Pool erst nach allen Fits weitergeben
                    errors[cid] = exc
        finally:
            done.set()

    threading.Thread(target=run, name="live-calibration-fit-serial", daemon=True).start()
    deadline = time.monotonic() + FIT_TIMEOUT_S
    try:
        while not done.wait(FIT_POLL_S):
            if stop.is_set():
                raise CalibrationError("Worker wird beendet.")
            if time.monotonic() >= deadline:
                raise CalibrationError(f"Kalibrier-Fit nicht innerhalb von {FIT_TIMEOUT_S:g} s beendet.")
    finally:
        cancel.set()
    if stop.is_set():
        raise CalibrationError("Worker wird beendet.")
    for cid in jobs:
        if cid in errors:
            raise errors[cid]
    return {cid: results[cid] for cid in jobs}


def fit_cameras(jobs: dict[str, tuple[Path, Path, Path]], stop: threading.Event, *, progress=None) -> dict:
    """Fittet alle Kameras; Ergebnis in Eingabereihenfolge wie beim seriellen Fit.

    Standard (HW3/H2): seriell im Worker-Prozess. Optional (`FIT_IN_PROCESSES`): V1-Prozesspool.
    Unerwartete Ausnahmen werden erst nach Ende aller Fits in Kamerareihenfolge weitergegeben.
    Bei `stop` werden laufende Prozesse beendet; ihre Teilausgaben liegen nur im Staging-Ordner.
    """
    if stop.is_set():
        raise CalibrationError("Worker wird beendet.")
    if not FIT_IN_PROCESSES:
        return _fit_serial(jobs, stop, progress)
    if progress is not None:
        progress("fit", list(jobs))
    pool = multiprocessing.get_context("spawn").Pool(len(jobs), initializer=_init_fit_process)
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

    def start_fit(self, stop: threading.Event, progress) -> None:
        result = Future()

        def run():
            try:
                result.set_result(self._fit(stop, progress))
            except Exception as exc:
                result.set_exception(exc)

        threading.Thread(target=run, name="live-calibration-fit", daemon=True).start()
        self.fit = result

    def _fit(self, stop: threading.Event, progress) -> dict:
        _check_stable(self.images, CaptureConfig())
        if stop.is_set():
            raise CalibrationError("Worker wird beendet.")
        self._pending.mkdir()
        folder = self._pending / IMAGES_DIR
        write_empty_set(folder, self.images)
        cameras = fit_cameras({cid: (folder / cid, self.start / cid / BOARD_FILE, self._pending / cid)
                               for cid in self.images}, stop, progress=progress)
        if stop.is_set():
            raise CalibrationError("Worker wird beendet.")
        progress("check", list(cameras))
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
