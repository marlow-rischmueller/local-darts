"""`record` mit simulierten Kameras (ohne echte Kamera), z. B. für die manuelle Strg+C-Prüfung.

Führt exakt den Code der Kommandozeile aus (`cli.main`, Signalbehandlung, Recorder), ersetzt
aber OpenCV `VideoCapture` durch die Testattrappe aus `tests/fake_camera.py`. Geräteindizes
0, 1 und 2 sind simulierte Kameras mit Zufallsbildern; andere Indizes gelten als nicht vorhanden.
Alle Optionen außer `--sim-*` gehen unverändert an `record`.

Aufruf (aus vision/):
    PYTHONPATH=src .venv/bin/python tools/fake_record.py --duration 10 --data-dir <pfad>
Windows (PowerShell):
    $env:PYTHONPATH="src"; .venv\\Scripts\\python.exe tools\\fake_record.py --duration 10
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

from fake_camera import FakeCapture, FakeFactory  # noqa: E402

from localdarts_vision.cli import main  # noqa: E402


def _size(value: str) -> tuple[int, int]:
    width, _, height = value.lower().partition("x")
    return int(width), int(height)


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], add_help=False)
    parser.add_argument("--sim-size", type=_size, default=(320, 240), metavar="BxH",
                        help="Bildgröße der simulierten Kameras (Standard 320x240)")
    parser.add_argument("--sim-fps", type=float, default=30.0,
                        help="Lesetakt der simulierten Kameras (Standard 30)")
    sim, record_args = parser.parse_known_args(argv)
    if sim.sim_fps <= 0:
        parser.error("--sim-fps muss > 0 sein")
    factory = FakeFactory({index: FakeCapture(frame_size=sim.sim_size,
                                              read_delay_s=1 / sim.sim_fps,
                                              backend_name="SIMULIERT")
                           for index in range(3)})
    return main(["record", *record_args], capture_factory=factory)


if __name__ == "__main__":
    sys.exit(run())
