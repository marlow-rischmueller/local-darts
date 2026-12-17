"""Start: python -m localdarts.server --data-dir <Pfad> [--port N] [--live] [--live-worker-arg ARG]..."""

import argparse
import json
import logging
import os
import sys
import traceback
from pathlib import Path

from localdarts.live import default_worker_command
from localdarts.storage import StorageError

from .app import run
from .backups import create_pre_update_backup
from .feedback import FeedbackStore
from .log_queue import start_server_logging
from .settings import Settings, worker_path
from .shutdown import Shutdown


def _live_worker(args: argparse.Namespace) -> list[str] | None:
    """`--live`: Standardbefehl plus Zusatzargumente. Ohne `--live` sind die Argumente der ganze Befehl."""
    if not args.live:
        return args.live_worker_arg or None
    return default_worker_command(args.live_python) + args.live_worker_arg


def _show_feedback(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="python -m localdarts.server feedback",
                                     description="Lokal gespeichertes Feedback lesen")
    parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    args = parser.parse_args(argv)
    root = Path(os.environ.get("LOCALDARTS_DATA_DIR") or Path.home() / "LocalDartsData")
    try:
        listing = FeedbackStore(root).listing()
    except OSError:
        parser.exit(1, "Feedback-Datei konnte nicht gelesen werden.\n")

    if args.json:
        print(json.dumps(listing, indent=2))
        return
    for entry in listing["entries"]:
        context = entry["context"]
        details = [context["page"]]
        if "match_id" in context:
            details.append(f"Spiel {context['match_id']}")
        if "app_version" in context:
            details.append(f"Version {context['app_version']}")
        print(f"{entry['created_at']} · {entry['kind'].capitalize()} · {entry['status']} · {entry['id']}")
        print("  " + " · ".join(details))
        for line in entry["text"].splitlines():
            print(f"  {line}")
        print()
    if not listing["entries"]:
        print("Keine Feedback-Einträge vorhanden.")
    if listing["skipped"]:
        print(f"Übersprungene Zeilen: {listing['skipped']}")


def main() -> None:
    if sys.argv[1:2] == ["feedback"]:
        _show_feedback(sys.argv[2:])
        return
    parser = argparse.ArgumentParser(prog="python -m localdarts.server",
                                     epilog="Feedback lesen: python -m localdarts.server feedback [--json]")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, help="Gemeinsamer Datenstamm für Kalibrierung und Konfiguration")
    parser.add_argument("--calibration-dir", type=Path, help="Aktive Kalibrierung für die Sicherung")
    parser.add_argument("--config-file", type=Path, help="Serverkonfiguration für die Sicherung")
    parser.add_argument("--pre-update-backup", action="store_true", help="Offline sichern und beenden")
    parser.add_argument("--port", type=int, default=Settings.port)
    parser.add_argument("--log-file", type=Path, help="Serverprotokoll zusätzlich in diese Datei schreiben")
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
    listener = (start_server_logging(log_file=args.log_file, capture_stderr=True)
                if args.log_file else start_server_logging())
    file_logging = args.log_file is not None and listener.file_listener is not None
    shutdown = Shutdown(listener.write_timeout) if file_logging else Shutdown()
    exit_code = 1
    with shutdown.handling_console():
        try:
            worker = None if args.pre_update_backup else _live_worker(args)
            worker_calibration = worker_path(worker, "--calibration-dir")
            if args.live and worker is not None and args.calibration_dir and worker_calibration is None:
                worker += ["--calibration-dir", str(args.calibration_dir)]
            settings = Settings(data_dir=args.data_dir, port=args.port, live_worker=worker,
                                data_root=args.data_root, calibration_dir=args.calibration_dir or worker_calibration,
                                config_file=args.config_file)
            if args.pre_update_backup:
                print(create_pre_update_backup(settings).path)
            else:
                run(settings, log_config=None, shutdown=shutdown)
            exit_code = 0
        except (ValueError, StorageError) as exc:
            logging.getLogger("localdarts.server").error("Start abgebrochen: %s", exc)
        except SystemExit as exc:
            exit_code = exc.code if isinstance(exc.code, int) else int(exc.code is not None)
            raise
        except Exception:
            if not file_logging:
                raise
            traceback.print_exc()
        finally:
            shutdown.close_worker_fallback()
            drained = listener.stop()
            if shutdown.started is not None:
                exit_code = 130
            if not drained:
                # logging.shutdown() könnte an der Sperre des Ziel-Handlers hängen.
                os._exit(exit_code)
    if exit_code:
        raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
