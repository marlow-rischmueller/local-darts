"""`python -m localdarts_vision.evaluation run ...` (PK-14)."""
from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from ..calibration import CalibrationError
from ..dataset.store import StoreError
from .lage import MODES
from .runner import MODI, EvaluationAbort, Options, parse_split_of, run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m localdarts_vision.evaluation",
                                     description="Auswertung der Erkennung gegen den Datensatz (nur dev/probe)")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("run", help="Einen Auswertungslauf ausführen")
    cmd.add_argument("--dataset", action="append", type=Path, required=True,
                     help="Datensatzordner (mehrfach möglich)")
    cmd.add_argument("--split-of", action="append", default=[], metavar="ID=SPLIT",
                     help="Split je Datensatz (dev oder probe), wenn der Plan nicht eindeutig ist")
    cmd.add_argument("--calibration", type=Path, required=True, help="Kalibrierordner mit <Kamera>/board.json")
    cmd.add_argument("--locator", default="pk05", help="Name des Verfahrens (Standard pk05)")
    cmd.add_argument("--lage", default="keine", choices=MODES)
    cmd.add_argument("--modus", default="einzeln", choices=MODI)
    cmd.add_argument("--frame", type=int, default=0, help="Bildnummer im Burst (Modus einzeln)")
    cmd.add_argument("--out", type=Path, required=True, help="Neuer Ausgabeordner")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        options = Options(datasets=args.dataset, calibration=args.calibration, out=args.out,
                          split_of=parse_split_of(args.split_of), locator=args.locator, lage=args.lage,
                          modus=args.modus, frame=args.frame)
        return run(options)
    except (EvaluationAbort, StoreError, CalibrationError, ValueError, OSError) as exc:
        print(f"Abbruch: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
