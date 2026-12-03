"""V1-Gleichheitsnachweis: Kalibrier-Fit seriell gegen parallel (REPLAY, nur lesend).

Liest einen vorhandenen Kalibrierordner mit `_leerbilder/<Kamera>/*.png` und `kalibrierung.json` (Startordner),
führt den Fit des Live-Workers (`CalibrationCapture._fit` + `publish`) einmal seriell (alter Ablauf: Kamera für
Kamera im selben Prozess) und einmal parallel (`fit_cameras`) aus und vergleicht alle Ausgabedateien
byteweise; in JSON-Dateien werden nur Zeitstempel ausgeblendet. Optional zusätzlich gegen den Quellordner.

    cd vision
    $env:PYTHONPATH = "src"
    .venv\\Scripts\\python.exe tools\\calibration_fit_compare.py --source <Kalibrierordner> --out <neuer Temp-Ordner>

Der Quellordner wird nie verändert; Ausgaben nur unter --out (muss neu sein). Exitcode 0 = gleich.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from localdarts_vision import live_calibration
from localdarts_vision.dataset.calibrate import IMAGES_DIR

TIMESTAMP_KEYS = frozenset({"confirmed_at", "measured_at"})  # Uhrzeit des Laufs, nicht Fit-Ergebnis
MASK = "<zeitstempel>"


def _mask(value):
    if isinstance(value, dict):
        return {key: MASK if key in TIMESTAMP_KEYS else _mask(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_mask(item) for item in value]
    return value


def normalized(directory: Path) -> dict[str, object]:
    """Relativer Pfad -> Bytes bzw. JSON mit ausgeblendeten Zeitstempeln (Schlüsselreihenfolge bleibt)."""
    result = {}
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        key = path.relative_to(directory).as_posix()
        if path.suffix == ".json":
            data = _mask(json.loads(path.read_text(encoding="utf-8-sig")))
            if key == "kalibrierung.json" and isinstance(data, dict) and "created_at" in data:
                data["created_at"] = MASK
            result[key] = json.dumps(data, ensure_ascii=False)  # Reihenfolge und Zahlen exakt (repr)
        else:
            result[key] = path.read_bytes()
    return result


def differences(left: Path, right: Path) -> list[str]:
    a, b = normalized(left), normalized(right)
    problems = [f"nur links: {key}" for key in sorted(a.keys() - b.keys())]
    problems += [f"nur rechts: {key}" for key in sorted(b.keys() - a.keys())]
    problems += [f"verschieden: {key}" for key in sorted(a.keys() & b.keys()) if a[key] != b[key]]
    return problems


def _frames(source: Path) -> dict[str, list[np.ndarray]]:
    frames = {}
    for folder in sorted(p for p in (source / IMAGES_DIR).iterdir() if p.is_dir()):
        frames[folder.name] = [cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
                               for path in sorted(folder.glob("*.png"))]
    return frames


def _serial(jobs, stop):
    """Ablauf vor V1: Kamera für Kamera im selben Prozess."""
    cameras = {}
    for cid, job in jobs.items():
        if stop.is_set():
            raise live_calibration.CalibrationError("Worker wird beendet.")
        cameras[cid] = live_calibration.fit_camera(cid, *job)
    return cameras


def run(source: Path, start: Path, out: Path, mode: str) -> tuple[Path, float, float, dict]:
    target = out / mode / source.name
    target.parent.mkdir(parents=True)
    capture = live_calibration.CalibrationCapture(f"v1-{mode}", start, target, tuple(_frames(source)))
    capture.images = _frames(source)
    original = live_calibration.fit_cameras
    fit_only = []
    chosen = _serial if mode == "seriell" else original

    def timed(jobs, stop):
        began = time.perf_counter()
        try:
            return chosen(jobs, stop)
        finally:
            fit_only.append(time.perf_counter() - began)

    live_calibration.fit_cameras = timed
    try:
        began = time.perf_counter()
        cameras = capture._fit(threading.Event())
        elapsed = time.perf_counter() - began
    finally:
        live_calibration.fit_cameras = original
    capture.publish()
    return target, elapsed, fit_only[0], cameras


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, required=True, help="Kalibrierordner mit _leerbilder (nur lesen)")
    parser.add_argument("--start", type=Path, help="Startkalibrierung; Standard: 'start' aus kalibrierung.json")
    parser.add_argument("--out", type=Path, required=True, help="neuer Ausgabeordner")
    parser.add_argument("--repeat", type=int, default=1, help="Läufe je Modus für die Zeitmessung")
    args = parser.parse_args(argv)
    summary = json.loads((args.source / "kalibrierung.json").read_text(encoding="utf-8-sig"))
    start = args.start or Path(summary["start"])
    args.out.mkdir(parents=True)
    failed = False
    for index in range(args.repeat):
        runs = {}
        for mode in ("seriell", "parallel") if index % 2 == 0 else ("parallel", "seriell"):
            target, elapsed, fit_only, cameras = run(args.source, start, args.out / f"lauf{index + 1}", mode)
            runs[mode] = target
            print(f"lauf{index + 1} {mode}: _fit gesamt {elapsed:.2f} s, davon Kamera-Fits {fit_only:.2f} s, "
                  + ", ".join(f"{cid} ok={c['ok']} cv={c['cv_rms_mm']}" for cid, c in cameras.items()), flush=True)
        for label, left, right in (("seriell/parallel", runs["seriell"], runs["parallel"]),
                                   ("quelle/parallel", args.source, runs["parallel"])):
            problems = differences(left, right)
            print(f"lauf{index + 1} {label}: {len(normalized(left))} Dateien, "
                  + ("GLEICH" if not problems else "UNGLEICH " + "; ".join(problems)), flush=True)
            failed |= label == "seriell/parallel" and bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
