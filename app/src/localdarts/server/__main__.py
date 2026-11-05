"""Start: python -m localdarts.server --data-dir <Pfad> [--port N]"""

import argparse
from pathlib import Path

from localdarts.storage import StorageError

from .app import run
from .settings import Settings


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m localdarts.server")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=Settings.port)
    args = parser.parse_args()
    try:
        run(Settings(data_dir=args.data_dir, port=args.port))
    except (ValueError, StorageError) as exc:
        parser.exit(1, f"Start abgebrochen: {exc}\n")


if __name__ == "__main__":
    main()
