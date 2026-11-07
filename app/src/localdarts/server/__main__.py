"""Start: python -m localdarts.server --data-dir <Pfad> [--port N] [--live] [--live-worker-arg ARG]..."""

import argparse
import os
from pathlib import Path

from localdarts.live import default_worker_command
from localdarts.storage import StorageError

from .app import run
from .settings import Settings


def _live_worker(args: argparse.Namespace) -> list[str] | None:
    """`--live`: Standardbefehl plus Zusatzargumente. Ohne `--live` sind die Argumente der ganze Befehl."""
    if not args.live:
        return args.live_worker_arg or None
    return default_worker_command(args.live_python) + args.live_worker_arg


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m localdarts.server")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=Settings.port)
    parser.add_argument("--live", action="store_true", help="Live-Worker mit Standardbefehl starten")
    parser.add_argument(
        "--live-python",
        default=os.environ.get("LOCALDARTS_VISION_PYTHON"),
        help="Python des Vision-Workers (Standard: LOCALDARTS_VISION_PYTHON, sonst vision/.venv)",
    )
    parser.add_argument(
        "--live-worker-arg",
        action="append",
        default=[],
        metavar="ARG",
        help="wiederholbar; Werte mit Bindestrich als --live-worker-arg=--wert angeben",
    )
    args = parser.parse_args()
    try:
        run(Settings(data_dir=args.data_dir, port=args.port, live_worker=_live_worker(args)))
    except (ValueError, StorageError) as exc:
        parser.exit(1, f"Start abgebrochen: {exc}\n")


if __name__ == "__main__":
    main()
