"""Start: python -m localdarts.server --data-dir <Pfad> [--port N] [--live] [--live-worker-arg ARG]..."""

import argparse
import logging
import os
from pathlib import Path

from localdarts.live import default_worker_command
from localdarts.storage import StorageError

from .app import run
from .log_queue import start_server_logging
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
    listener = start_server_logging()
    exit_code = 1
    try:
        run(Settings(data_dir=args.data_dir, port=args.port, live_worker=_live_worker(args)), log_config=None)
        exit_code = 0
    except (ValueError, StorageError) as exc:
        logging.getLogger("localdarts.server").error("Start abgebrochen: %s", exc)
    except SystemExit as exc:
        exit_code = exc.code if isinstance(exc.code, int) else int(exc.code is not None)
        raise
    except KeyboardInterrupt:
        exit_code = 130
        raise
    finally:
        if not listener.stop():
            # logging.shutdown() würde beim Interpreterende auf die Sperre des Ziel-Handlers warten.
            os._exit(exit_code)
    if exit_code:
        raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
