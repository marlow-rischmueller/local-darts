"""PNG-Schreibtest (M1a, offene Frage O-20): Kodier- und Schreibdurchsatz, Dateigrößen, CPU.

Misst denselben Weg wie der Recorder (cv2.imencode → atomares Schreiben) für synthetische
Bildinhalte und optional für echte Kamerabilder aus einer Aufnahme. Ergebnisse gelten nur für
den Rechner, auf dem gemessen wird; synthetische Inhalte sind für die Kompression echter
Kamerabilder nicht repräsentativ.

Aufruf (aus vision/):
    PYTHONPATH=src .venv/bin/python tools/bench_png.py
    PYTHONPATH=src .venv/bin/python tools/bench_png.py --session <sitzungsverzeichnis>
Windows (PowerShell):
    $env:PYTHONPATH="src"; .venv\\Scripts\\python.exe tools\\bench_png.py
"""

from __future__ import annotations

import argparse
import json
import platform
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from localdarts_vision.recording import ReplaySource, SequenceDigest
from localdarts_vision.recording.format import encode_png, host_info, write_bytes_atomic
from localdarts_vision.recording.model import Frame

UNIQUE_FRAMES = 10  # verschiedene Bilder je Inhalt, zyklisch wiederverwendet


def synthetic_frames(kind: str, width: int, height: int, count: int) -> list[np.ndarray]:
    rng = np.random.default_rng(42)
    frames = []
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    for i in range(count):
        if kind == "noise":  # ungünstigster Fall: nicht komprimierbar
            img = rng.integers(0, 256, (height, width, 3), dtype=np.uint8)
        elif kind == "flat":  # günstigster Fall
            img = np.full((height, width, 3), 90 + i, dtype=np.uint8)
        elif kind == "gradient":  # glatte Flächen + leichtes Rauschen (σ ≈ 2)
            base = np.stack([xx / width * 200 + i, yy / height * 180, (xx + yy) / (width + height) * 160],
                            axis=-1)
            img = np.clip(base + rng.normal(0, 2, base.shape), 0, 255).astype(np.uint8)
        else:
            raise ValueError(kind)
        frames.append(img)
    return frames


def session_frames(session_dir: Path, count: int) -> list[np.ndarray]:
    with ReplaySource(session_dir) as replay:
        images = [f.image for f in replay if f.ok]
    if not images:
        raise SystemExit(f"Keine gültigen Bilder in {session_dir}")
    return images[:count]


def run(images: list[np.ndarray], frames: int, level: int, threads: int, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    sizes: list[int] = []

    def job(i: int) -> int:
        data = encode_png(images[i % len(images)], level)
        write_bytes_atomic(out_dir / f"{i:08d}.png", data)
        return len(data)

    wall0, cpu0 = time.perf_counter(), time.process_time()
    if threads == 1:
        sizes = [job(i) for i in range(frames)]
    else:
        with ThreadPoolExecutor(threads) as pool:
            sizes = list(pool.map(job, range(frames)))
    wall, cpu = time.perf_counter() - wall0, time.process_time() - cpu0
    for p in out_dir.iterdir():
        p.unlink()
    return {
        "level": level, "threads": threads, "frames": frames,
        "wall_s": round(wall, 3),
        "fps": round(frames / wall, 1),
        "ms_per_frame": round(wall / frames * 1e3, 2),
        "cpu_cores": round(cpu / wall, 2),
        "size_mb_mean": round(sum(sizes) / len(sizes) / 1e6, 3),
        "mb_per_s": round(sum(sizes) / wall / 1e6, 1),
    }


def digest_cost(images: list[np.ndarray], frames: int) -> float:
    digest = SequenceDigest(["x"])
    t0 = time.perf_counter()
    for i in range(frames):
        digest.update(Frame("x", i, i, images[i % len(images)]))
    return (time.perf_counter() - t0) / frames * 1e3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--frames", type=int, default=60, help="Bilder je Messung (Standard 60)")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--content", default="noise,gradient,flat",
                        help="synthetische Inhalte: noise, gradient, flat (Standard: alle)")
    parser.add_argument("--session", type=Path, help="zusätzlich echte Bilder aus dieser Aufnahme")
    parser.add_argument("--levels", default="1,3", help="PNG-Kompressionsstufen (Standard 1,3)")
    parser.add_argument("--threads", default="1,2", help="Anzahl Kodier-Threads (Standard 1,2)")
    parser.add_argument("--out-dir", type=Path, help="Zielverzeichnis (Standard: temporär)")
    parser.add_argument("--json", type=Path, help="Ergebnisse zusätzlich als JSON speichern")
    args = parser.parse_args()

    levels = [int(v) for v in args.levels.split(",")]
    threads = [int(v) for v in args.threads.split(",")]
    sources: dict[str, list[np.ndarray]] = {}
    for kind in filter(None, args.content.split(",")):
        sources[f"synthetisch:{kind}"] = synthetic_frames(kind, args.width, args.height,
                                                          min(UNIQUE_FRAMES, args.frames))
    if args.session:
        sources[f"kamera:{args.session.name}"] = session_frames(args.session, args.frames)

    host = host_info()
    print(f"Host: {host['os']} {host['os_release']} {host['machine']}, Python {host['python']}, "
          f"OpenCV {host['opencv']}, CPU-Threads OpenCV {cv2.getNumThreads()}, "
          f"Prozessor {platform.processor() or '?'}")
    results = []
    with tempfile.TemporaryDirectory(prefix="localdarts-bench-") as tmp:
        out = args.out_dir or Path(tmp)
        for name, images in sources.items():
            h, w = images[0].shape[:2]
            print(f"\n{name}  ({w}×{h}, {len(images)} verschiedene Bilder, {args.frames} je Messung)")
            print(f"  sha256-Prüfsumme je Bild: {digest_cost(images, args.frames):.2f} ms")
            print("  Stufe Threads   Bilder/s  ms/Bild  CPU-Kerne  MB/Bild   MB/s")
            for level in levels:
                for n in threads:
                    r = run(images, args.frames, level, n, out / "bench")
                    r["content"] = name
                    results.append(r)
                    print(f"  {level:>5} {n:>7} {r['fps']:>10} {r['ms_per_frame']:>8} "
                          f"{r['cpu_cores']:>10} {r['size_mb_mean']:>8} {r['mb_per_s']:>6}")
    if args.json:
        args.json.write_text(json.dumps({"host": host, "results": results}, indent=2),
                             encoding="utf-8")


if __name__ == "__main__":
    main()
