"""Kommandozeile `python -m localdarts_vision.dataset` (docs/schnittstellen/PK-11-datensatz.md)."""
from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..calibration import CalibrationError, load_calibration
from ..cameras import load_references
from ..cli import ENV_DATA_DIR, robust_output_streams
from ..recording.format import format_utc, utc_now
from .calibrate import board_masks, run_calibrate
from .cameras import CameraError, FrameSource, LiveCameras, Previews, TickLoop, parse_assign, run_check
from .plan import PlanError, load_plan
from .report import build_report
from .server import make_server
from .session import CaptureConfig, CaptureError, CaptureSession, config_dict
from .sim import SimCameras
from .store import (
    PLAN_FILE,
    DatasetStore,
    StoreError,
    check_mode,
    dataset_path,
    describe_calibration,
    ensure_free_space,
    resolve_root,
    correct_dataset,
)
from .verify import format_report, verify_dataset

DEFAULT_DATA_DIR = "LocalDartsData"
DEFAULT_PORT = 8765


def data_root(value: str | None) -> Path:
    """`--data-dir` vor `LOCALDARTS_DATA_DIR` vor `<Benutzer>/LocalDartsData`; nie im Repository."""
    chosen = value or os.environ.get(ENV_DATA_DIR, "").strip()
    return resolve_root(chosen or Path.home() / DEFAULT_DATA_DIR)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m localdarts_vision.dataset",
                                     description="Aufnahmewerkzeug für den Ground-Truth-Datensatz")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="Kameras, Identität und Bildqualität prüfen")
    check.add_argument("--references", required=True)
    check.add_argument("--assign", help="nur bei unsicherem Bildinhalt: 0=S16,1=S20,2=S15")
    check.add_argument("--seconds", type=float, default=5.0)
    check.add_argument("--out")
    check.add_argument("--data-dir")

    cal = sub.add_parser("calibrate", help="Leerbilder aufnehmen und Kalibrierung neu anpassen")
    cal.add_argument("--references", required=True)
    cal.add_argument("--start", required=True, help="Ordner mit S15|S16|S20/board.json")
    cal.add_argument("--out", required=True, help="neuer Ordner")
    cal.add_argument("--confirm-board-empty", action="store_true")
    cal.add_argument("--images", type=int, default=8)
    cal.add_argument("--interval", type=float, default=1.0)
    cal.add_argument("--light")
    cal.add_argument("--assign")

    for name, text in (("run", "Aufnahme mit echten Kameras"),
                       ("simulate", "Aufnahme mit synthetischen Kameras")):
        cmd = sub.add_parser(name, help=text)
        cmd.add_argument("--plan")
        cmd.add_argument("--dataset-id")
        cmd.add_argument("--resume", metavar="ID")
        cmd.add_argument("--calibration")
        cmd.add_argument("--no-calibration", action="store_true")
        cmd.add_argument("--light", default="simuliert" if name == "simulate" else None)
        cmd.add_argument("--annotator", default="nutzer")
        cmd.add_argument("--scene")
        cmd.add_argument("--port", type=int, default=DEFAULT_PORT)
        cmd.add_argument("--data-dir")
        if name == "run":
            cmd.add_argument("--references", required=True)
            cmd.add_argument("--assign")

    verify = sub.add_parser("verify", help="Datensatz vollständig prüfen")
    verify.add_argument("folder")
    verify.add_argument("--json", action="store_true")

    report = sub.add_parser("report", help="report.html erzeugen")
    report.add_argument("folder")
    report.add_argument("--include-holdout", action="store_true")
    correct = sub.add_parser("correct", help="Belegung append-only nachträglich korrigieren")
    correct.add_argument("folder")
    target = correct.add_mutually_exclusive_group(required=True)
    target.add_argument("--state")
    target.add_argument("--scene")
    correct.add_argument("--dart-set", type=int, choices=(1, 2))
    correct.add_argument("--occlusion", choices=("keine", "teilweise", "stark"))
    correct.add_argument("--darts-on-board", help="Nummern durch Komma getrennt; leer erlaubt")
    correct.add_argument("--reason", required=True)
    correct.add_argument("--by", required=True)
    coverage = sub.add_parser("coverage", help="Bewertete Platzierungen nach Set, Sektor, Ring und Tag")
    coverage.add_argument("folders", nargs="+")
    coverage.add_argument("--json", action="store_true")
    return parser


def _load_calibration(args: argparse.Namespace, cameras: Sequence[str],
                      simulate: bool) -> tuple[Path | None, dict | None, dict]:
    if args.calibration:
        if args.no_calibration:
            raise CaptureError("--calibration und --no-calibration schließen sich aus")
        folder = Path(args.calibration)
        calibrations = {camera: load_calibration(folder / camera / "board.json")
                        for camera in cameras}
        info = {camera: describe_calibration(folder / camera) for camera in cameras}
        return folder, info, board_masks(calibrations)
    if not args.no_calibration and not simulate:
        raise CaptureError("Kalibrierung fehlt: --calibration angeben oder --no-calibration setzen")
    return None, None, {}


def _request_stop(stop: threading.Event) -> None:
    def handler(signum: int, frame: Any) -> None:
        stop.set()
    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, handler)


def _cmd_run(args: argparse.Namespace, simulate: bool) -> int:
    if bool(args.dataset_id) == bool(args.resume):
        raise CaptureError("Genau eines von --dataset-id und --resume angeben")
    if not args.resume and not args.plan:
        raise CaptureError("--plan fehlt")
    if not args.light:
        raise CaptureError("--light fehlt, z. B. lichtring_an")
    root = data_root(args.data_dir)
    dataset_id = args.resume or args.dataset_id
    target = dataset_path(root, dataset_id)
    if args.resume:
        check_mode(root, dataset_id, simulate)
        plan = load_plan(Path(args.plan) if args.plan else target / PLAN_FILE)
    else:
        if target.exists():
            raise StoreError(f"Datensatz existiert bereits: {target}. Fortsetzen mit --resume.")
        plan = load_plan(args.plan)
    config = CaptureConfig()
    source: FrameSource
    if simulate:
        source = SimCameras()
    else:
        source = LiveCameras(load_references(args.references), parse_assign(args.assign))
    calibration_dir, calibration, masks = _load_calibration(args, source.cameras, simulate)
    ensure_free_space(root, plan, config.burst, len(source.cameras))

    print("Kameras werden geöffnet ...")
    source.start()
    store = None
    try:
        info = source.info()
        if args.resume:
            store = DatasetStore.resume(root, dataset_id, plan, calibration)
            store.event("kameras", cameras=info)
        else:
            meta = {"light": args.light, "annotator": args.annotator, "cameras": info,
                    "config": config_dict(config), "no_calibration": calibration is None,
                    "simuliert": simulate}
            store = DatasetStore.create(root, dataset_id, plan, meta)
            if calibration_dir is not None:
                store.update_meta(calibration=store.install_calibration(calibration_dir,
                                                                        source.cameras))
        session = CaptureSession(plan, store, config, cameras=source.cameras, masks=masks,
                                 devices=source.devices(), annotator=args.annotator,
                                 only_scene=args.scene)
        return _serve(args, session, store, source, simulate)
    finally:
        source.stop()
        if store is not None:
            store.close()


def _serve(args: argparse.Namespace, session: CaptureSession, store: DatasetStore,
           source: FrameSource, simulate: bool) -> int:
    lock = threading.RLock()
    server = make_server(session, args.port, simulate=simulate, lock=lock,
                         preview=Previews(source, store, lock, session),
                         sim=source if simulate else None)
    tick = TickLoop(source, session, lock)
    stop = threading.Event()
    _request_stop(stop)
    server_thread = threading.Thread(target=server.serve_forever, name="localdarts-dataset-http",
                                     daemon=True)
    tick.start()
    server_thread.start()
    print(f"Datensatz: {store.path}")
    print(f"Oberfläche: http://127.0.0.1:{server.server_address[1]}/ (beenden mit Strg+C)")
    sys.stdout.flush()
    try:
        while not stop.wait(0.25):
            pass
    finally:
        tick.stop()
        server.shutdown()
        server.server_close()
        with lock:
            session.close("strg_c")
    print("Sitzung beendet.")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    references = load_references(args.references)
    if args.out:
        out = Path(args.out)
    else:
        out = data_root(args.data_dir) / "checks" / format_utc(utc_now()).replace(":", "-")
    return run_check(references, parse_assign(args.assign), args.seconds, out)


def _cmd_calibrate(args: argparse.Namespace) -> int:
    def source() -> FrameSource:
        return LiveCameras(references, parse_assign(args.assign))

    if not args.confirm_board_empty:
        print("Abbruch: --confirm-board-empty fehlt. Erst bestätigen, dass das Board leer ist.")
        return 2
    references = load_references(args.references)
    return run_calibrate(source_factory=source, start=Path(args.start), out=Path(args.out),
                         confirm_board_empty=True, images=args.images,
                         interval=args.interval, light=args.light,
                         cameras=tuple(sorted(references)))


def _cmd_verify(args: argparse.Namespace) -> int:
    report = verify_dataset(args.folder)
    if args.json:
        print(json.dumps(report.as_dict(), indent=2, ensure_ascii=False))
    else:
        print(format_report(report))
    return 0 if report.ok else 1


def _cmd_report(args: argparse.Namespace) -> int:
    print(f"Bericht: {build_report(args.folder, args.include_holdout)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    robust_output_streams()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "check":
            return _cmd_check(args)
        if args.command == "calibrate":
            return _cmd_calibrate(args)
        if args.command in ("run", "simulate"):
            return _cmd_run(args, args.command == "simulate")
        if args.command == "verify":
            return _cmd_verify(args)
        if args.command == "coverage":
            from .coverage import coverage
            result = coverage(args.folders)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                for name, counts in result["datasets"].items():
                    print(f"{name}: {counts}")
                print(f"Gesamt: {result['gesamt']}")
                print(f"Nur Holdout-Sektoren: {result['nur_holdout_sektoren']}")
            return 0
        if args.command == "correct":
            parts = args.darts_on_board.replace(",", " ").split() if args.darts_on_board is not None else []
            if any(p not in ("1", "2", "3") for p in parts):
                raise StoreError("--darts-on-board: nur Dartnummern 1 bis 3")
            result = correct_dataset(args.folder, args.state,
                                     [int(p) for p in parts] if args.darts_on_board is not None else None,
                                     args.reason, args.by, scene_id=args.scene,
                                     dart_set=args.dart_set, occlusion=args.occlusion)
            print(f"Korrektur {result['seq']}: {args.state or args.scene}")
            return 0
        return _cmd_report(args)
    except (StoreError, PlanError, CameraError, CalibrationError, CaptureError, OSError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
