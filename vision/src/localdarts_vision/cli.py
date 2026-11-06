"""Minimale Kommandozeile der Vision-Werkzeuge (M1a): record, info, verify, replay.

Aufruf (aus `vision/`, siehe vision/README.md):
    python -m localdarts_vision record --camera cam_a=0 --duration 5
    python -m localdarts_vision info    <sitzung>
    python -m localdarts_vision verify  <sitzung>
    python -m localdarts_vision replay  <sitzung> [--show]

Datenstamm für Aufnahmen: `--data-dir` hat Vorrang vor der Umgebungsvariable
`LOCALDARTS_DATA_DIR`. Ist beides nicht gesetzt, bricht `record` mit einer Meldung ab; es gibt
bewusst keinen voreingestellten Speicherort. Datenstämme innerhalb eines Git-Repositorys werden
abgelehnt (Schutz davor, Kamerabilder versehentlich zu versionieren).

Exit-Codes: 0 Erfolg, 1 Fehler (Kamera, Aufnahme, Prüfung), 2 Bedien- oder Konfigurationsfehler,
130 sofortiger Abbruch durch zweimaliges Strg+C.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import platform
import signal
import sys
import threading
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from . import TOOL_NAME, __version__
from .recording.format import SESSION_COMPLETE, SESSION_FILE, RecordingFormatError, SequenceDigest
from .recording.live import (
    BACKENDS,
    STOP_INTERRUPTED,
    CameraSpec,
    CaptureFactory,
    LiveSource,
    LiveSourceError,
    opencv_capture,
)
from .recording.model import STATUS_OK, validate_camera_id
from .recording.recorder import Recorder
from .recording.replay import ReplaySource, SessionInfo
from .recording.sync import group_by_time
from .recording.verify import verify_session

ENV_DATA_DIR = "LOCALDARTS_DATA_DIR"

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130


class ConfigError(Exception):
    """Bedien- oder Konfigurationsfehler (Exit-Code 2)."""


# --- Datenstamm und Sitzungen -------------------------------------------------------------

def resolve_data_dir(cli_value: str | None, environ: Mapping[str, str]) -> Path:
    """Datenstamm: `--data-dir` vor `LOCALDARTS_DATA_DIR`; sonst Fehler (kein Standardpfad)."""
    value = cli_value if cli_value else environ.get(ENV_DATA_DIR, "").strip()
    if not value:
        raise ConfigError(
            "Kein Datenverzeichnis angegeben. Bitte --data-dir PFAD verwenden oder die "
            f"Umgebungsvariable {ENV_DATA_DIR} setzen (Verzeichnis außerhalb des Git-Repositorys)."
        )
    return Path(value).expanduser().resolve()


def find_git_root(path: Path) -> Path | None:
    """Nächstes übergeordnetes Verzeichnis mit `.git` (auch wenn `path` noch nicht existiert)."""
    for candidate in (path, *path.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def resolve_session(value: str, cli_data_dir: str | None, environ: Mapping[str, str]) -> Path:
    """Sitzung als Pfad oder als Sitzungs-ID im Datenstamm."""
    path = Path(value).expanduser()
    if path.is_dir():
        return path
    if "/" not in value and "\\" not in value:
        root = cli_data_dir or environ.get(ENV_DATA_DIR, "").strip()
        if root and (Path(root).expanduser() / value).is_dir():
            return Path(root).expanduser() / value
    raise ConfigError(f"Sitzung nicht gefunden: {value}")


def parse_camera_arg(value: str, position: int) -> tuple[str, int]:
    """`cam_a=0` → ("cam_a", 0); `0` → ("cam_<a|b|c…>", 0) nach Reihenfolge."""
    if "=" in value:
        cam_id, _, device = value.partition("=")
    else:
        cam_id, device = f"cam_{chr(ord('a') + position)}", value
    try:
        validate_camera_id(cam_id)
        index = int(device)
    except ValueError as exc:
        raise ConfigError(f"Ungültige Kameraangabe {value!r} (erwartet z. B. cam_a=0): {exc}"
                          ) from None
    if index < 0:
        raise ConfigError(f"Ungültiger Geräteindex in {value!r}")
    return cam_id, index


# --- Parser -------------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m localdarts_vision",
        description="Local Darts – Aufnahme und Replay von Kamerabildern (M1a).",
    )
    parser.add_argument("--version", action="version", version=f"{TOOL_NAME} {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="BEFEHL")

    rec = sub.add_parser("record", help="Live-Aufnahme von 1–3 Kameras",
                         description="Nimmt von einer oder mehreren Kameras auf. Strg+C beendet "
                                     "die Aufnahme geordnet, ein zweites Strg+C bricht sofort ab.")
    rec.add_argument("--camera", "-c", action="append", metavar="ID=INDEX",
                     help="logische Kamera-ID und OpenCV-Geräteindex, z. B. cam_a=0 "
                          "(mehrfach angebbar; Standard: cam_a=0)")
    rec.add_argument("--width", type=int, default=1280, help="angeforderte Breite (0 = nicht "
                     "anfordern; Standard 1280)")
    rec.add_argument("--height", type=int, default=720, help="angeforderte Höhe (0 = nicht "
                     "anfordern; Standard 720)")
    rec.add_argument("--fps", type=float, default=30.0, help="angeforderte Bildrate (0 = nicht "
                     "anfordern; Standard 30)")
    rec.add_argument("--fourcc", default="MJPG", help="bevorzugtes Pixelformat als FourCC "
                     "(Standard MJPG; 'none' = nicht anfordern)")
    rec.add_argument("--backend", choices=sorted(BACKENDS), default="auto",
                     help="OpenCV-Kamera-Backend (Standard auto)")
    limit = rec.add_mutually_exclusive_group(required=True)
    limit.add_argument("--duration", type=float, metavar="SEK", help="Aufnahmedauer in Sekunden")
    limit.add_argument("--frames", type=int, metavar="N",
                       help="Leseversuche je Kamera (auch fehlgeschlagene zählen)")
    rec.add_argument("--data-dir", help=f"Datenstamm (Vorrang vor ${ENV_DATA_DIR})")
    rec.add_argument("--session-id", help="Sitzungs-ID (Standard: UTC-Zeit + Zufall)")
    rec.add_argument("--purpose", choices=("reference", "diagnostic"), default="reference")
    rec.add_argument("--notes", default="", help="freier Kommentar in session.json")
    rec.add_argument("--png-compression", type=int, default=3, choices=range(10),
                     metavar="0-9", help="PNG-Kompressionsstufe (Standard 3; verlustfrei)")
    rec.add_argument("--buffer-frames", type=int, default=60, metavar="N",
                     help="max. gepufferte Bilder zwischen Kamera und Speicherung (Standard 60)")
    rec.add_argument("--no-digest", action="store_true",
                     help="keine Prüfsumme je Kamera berechnen (spart CPU)")
    rec.add_argument("--allow-inside-git", action="store_true",
                     help="Datenstamm innerhalb eines Git-Repositorys zulassen")
    rec.add_argument("--quiet", "-q", action="store_true", help="keine Fortschrittsanzeige")

    for name, text in (("info", "Sitzungsmetadaten anzeigen"),
                       ("verify", "Aufnahme vollständig prüfen"),
                       ("replay", "Aufnahme wiedergeben")):
        cmd = sub.add_parser(name, help=text, description=text)
        cmd.add_argument("session", help="Sitzungsverzeichnis oder Sitzungs-ID im Datenstamm")
        cmd.add_argument("--data-dir", help=f"Datenstamm für Sitzungs-IDs (sonst ${ENV_DATA_DIR})")
        if name == "info":
            cmd.add_argument("--json", action="store_true", help="session.json unverändert ausgeben")
        else:
            cmd.add_argument("--allow-incomplete", action="store_true",
                             help="auch nicht abgeschlossene (abgestürzte) Sitzungen lesen")
        if name == "replay":
            cmd.add_argument("--show", action="store_true", help="Bilder in einem Fenster zeigen "
                             "(Taste q beendet); ohne diese Option kein Fenster")
            cmd.add_argument("--realtime", action="store_true",
                             help="im Takt der Zeitstempel wiedergeben")
            cmd.add_argument("--speed", type=float, default=1.0, help="Faktor für --realtime")
            cmd.add_argument("--list", action="store_true", help="jeden Frame einzeln ausgeben")
            cmd.add_argument("--tolerance-ms", type=float, metavar="MS",
                             help="zusätzlich zeitbasierte Frame-Sätze mit dieser Toleranz bilden")
    fit = sub.add_parser("calibrate-fit", help="Linsenmodell offline aus Leerbildern fitten")
    fit.add_argument("--camera", required=True, help="Kamera-ID der Startkalibrierung")
    fit.add_argument("--images", required=True, help="Ordner mit BGR-Leerbildern")
    fit.add_argument("--start", required=True, help="Startdatei board.json (nur lesen)")
    fit.add_argument("--out", required=True, help="Neuer Ausgabeordner")
    fit.add_argument("--confirm-board-empty", action="store_true",
                     help="bestätigen, dass das Board in allen Eingabebildern leer ist; "
                          "Bildprüfung schließt dünne Darts nicht aus, Overlay-Sichtprüfung nötig")
    return parser


def robust_output_streams() -> None:
    """Nicht darstellbare Zeichen ersetzen statt abbrechen (W-3, `docs/m1a/README.md` §15).

    Unter Windows kodiert Python umgeleitete Ausgaben (Datei, Pipe) mit der ANSI-Codepage,
    z. B. cp1252. Zeichen außerhalb davon (`≈`, `Ω` in Notizen oder Pfaden) führten auf stdout
    zu `UnicodeEncodeError`. stderr ersetzt solche Zeichen bereits (`backslashreplace`); stdout
    wird gleich eingestellt. Kodierung und Konsolen-Codepage bleiben unverändert.
    """
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper) and stream.errors in ("strict", "surrogateescape"):
            stream.reconfigure(errors="backslashreplace")


def main(argv: Sequence[str] | None = None, *,
         capture_factory: CaptureFactory = opencv_capture) -> int:
    robust_output_streams()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "calibrate-fit":
            from .calibration.fit_cli import calibrate_fit
            from .calibration.model import CalibrationError

            try:
                calibrate_fit(camera=args.camera, images=args.images, start=args.start, out=args.out,
                              confirm_board_empty=args.confirm_board_empty)
            except (CalibrationError, OSError, ValueError) as exc:
                print(f"Fehler: {exc}", file=sys.stderr)
                return EXIT_FAILED
            print(f"Kalibrierung geschrieben: {Path(args.out) / 'board.json'}")
            print(f"Overlay zur Sichtprüfung: {Path(args.out) / 'overlay.png'}")
            print("Sichtprüfung nötig: Overlay und Leerreferenz auf Darts und andere Fremdobjekte prüfen.")
            return EXIT_OK
        if args.command == "record":
            return _cmd_record(args, os.environ, capture_factory)
        if args.command == "info":
            return _cmd_info(args, os.environ)
        if args.command == "verify":
            return _cmd_verify(args, os.environ)
        return _cmd_replay(args, os.environ)
    except ConfigError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("\nAbgebrochen durch Benutzer.", file=sys.stderr)
        return EXIT_INTERRUPTED


# --- record -------------------------------------------------------------------------------

def _camera_specs(args: argparse.Namespace) -> list[CameraSpec]:
    values = args.camera or ["cam_a=0"]
    if args.width < 0 or args.height < 0 or args.fps < 0:
        raise ConfigError("--width, --height und --fps dürfen nicht negativ sein")
    if (args.width == 0) != (args.height == 0):
        raise ConfigError("--width und --height nur gemeinsam auf 0 setzen")
    fourcc = None if args.fourcc.lower() in ("none", "") else args.fourcc
    specs = []
    for n, value in enumerate(values):
        cam_id, device = parse_camera_arg(value, n)
        try:
            specs.append(CameraSpec(cam_id, device, width=args.width or None,
                                    height=args.height or None, fps=args.fps or None,
                                    fourcc=fourcc, backend=args.backend))
        except ValueError as exc:
            raise ConfigError(str(exc)) from None
    return specs


def _cmd_record(args: argparse.Namespace, environ: Mapping[str, str],
                capture_factory: CaptureFactory) -> int:
    data_root = resolve_data_dir(args.data_dir, environ)
    git_root = find_git_root(data_root)
    if git_root is not None and not args.allow_inside_git:
        raise ConfigError(f"Datenstamm {data_root} liegt im Git-Repository {git_root}. "
                          "Bitte ein Verzeichnis außerhalb wählen (oder --allow-inside-git).")
    if args.duration is not None and not args.duration > 0:
        raise ConfigError("--duration muss > 0 sein")
    if args.frames is not None and args.frames <= 0:
        raise ConfigError("--frames muss > 0 sein")
    if args.buffer_frames <= 0:
        raise ConfigError("--buffer-frames muss > 0 sein")
    specs = _camera_specs(args)
    try:
        source = LiveSource(specs, frames_per_camera=args.frames,
                            duration_s=args.duration, buffer_frames=args.buffer_frames,
                            capture_factory=capture_factory)
    except ValueError as exc:
        raise ConfigError(str(exc)) from None

    print(f"Öffne {len(specs)} Kamera(s) …", file=sys.stderr)
    try:
        source.open()
    except LiveSourceError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        print(_permission_hint(), file=sys.stderr)
        return EXIT_FAILED

    try:
        for info in source.cameras:
            _print_camera_open(info)
        bytes_per_image = max(c.width * c.height * c.channels for c in source.cameras)
        print(f"Puffer: höchstens {args.buffer_frames} Bilder "
              f"(ca. {args.buffer_frames * bytes_per_image / 1e6:.0f} MB)", file=sys.stderr)
        recorder = Recorder(data_root, source.cameras, source.clock,
                            session_id=args.session_id, purpose=args.purpose, notes=args.notes,
                            png_compression=args.png_compression,
                            sequence_digest=not args.no_digest)
    except (ValueError, OSError) as exc:
        source.close()
        raise ConfigError(str(exc)) from None
    except BaseException:
        source.close()
        raise

    stats = _WriteStats()
    interrupted = threading.Event()
    previous_handler = _install_sigint(interrupted)
    try:
        with recorder:
            print(f"Aufnahme läuft: {recorder.session_dir}", file=sys.stderr)
            try:
                for frame in source:
                    t0 = time.perf_counter()
                    recorder.write(frame)
                    stats.add(frame, time.perf_counter() - t0)
                    if interrupted.is_set() and source.stop_reason is None:
                        source.stop(STOP_INTERRUPTED)
                        print("\nStrg+C: Aufnahme wird beendet (erneut Strg+C = sofortiger "
                              "Abbruch) …", file=sys.stderr)
                    if not args.quiet:
                        stats.progress(source)
            finally:
                source.close()
                recorder.set_capture(source.capture_summary())
    except LiveSourceError as exc:
        print(f"\nFehler: {exc}", file=sys.stderr)
        _print_record_summary(recorder.session_dir, source.capture_summary(), stats, "aborted")
        return EXIT_FAILED
    except KeyboardInterrupt:
        print("\nSofortiger Abbruch durch Benutzer; Sitzung als 'aborted' geschlossen.",
              file=sys.stderr)
        _print_record_summary(recorder.session_dir, source.capture_summary(), stats, "aborted")
        return EXIT_INTERRUPTED
    finally:
        _restore_sigint(previous_handler)
        source.close()
    _print_record_summary(recorder.session_dir, source.capture_summary(), stats, SESSION_COMPLETE)
    return EXIT_OK


def _install_sigint(flag: threading.Event) -> Any:
    """Erstes Strg+C setzt nur `flag` (geordnetes Ende), das zweite löst KeyboardInterrupt aus."""
    if threading.current_thread() is not threading.main_thread():
        return None

    def handler(signum: int, frame: Any) -> None:
        flag.set()
        signal.signal(signal.SIGINT, signal.default_int_handler)

    return signal.signal(signal.SIGINT, handler)


def _restore_sigint(previous: Any) -> None:
    if previous is not None:
        signal.signal(signal.SIGINT, previous)


def _permission_hint() -> str:
    system = platform.system()
    if system == "Darwin":
        return ("Hinweis (macOS): Kamerazugriff für das Terminal-Programm unter Systemeinstellungen "
                "> Datenschutz & Sicherheit > Kamera erlauben; Geräteindex prüfen.")
    if system == "Windows":
        return ("Hinweis (Windows): Einstellungen > Datenschutz und Sicherheit > Kamera > Zugriff "
                "für Desktop-Apps erlauben; andere Programme schließen, die die Kamera nutzen; "
                "Geräteindex und Backend (--backend msmf|dshow) prüfen.")
    return "Hinweis: Geräteindex, Berechtigungen und Backend prüfen."


class _WriteStats:
    def __init__(self) -> None:
        self.frames: Counter[str] = Counter()
        self.missing: Counter[str] = Counter()
        self.images = 0
        self.write_s = 0.0
        self.write_max_s = 0.0
        self.started = time.perf_counter()
        self._last_progress = self.started

    def add(self, frame: Any, seconds: float) -> None:
        self.frames[frame.camera_id] += 1
        if frame.status == STATUS_OK:
            self.images += 1
            self.write_s += seconds
            self.write_max_s = max(self.write_max_s, seconds)
        else:
            self.missing[frame.camera_id] += 1

    def progress(self, source: LiveSource) -> None:
        now = time.perf_counter()
        if now - self._last_progress < 1.0:
            return
        self._last_progress = now
        images, _ = source.buffer_fill()
        cams = "  ".join(f"{cam}: {n} ({self.missing[cam]} fehlend)"
                         for cam, n in sorted(self.frames.items()))
        print(f"  {now - self.started:6.1f} s  {cams}  Puffer {images}", file=sys.stderr)


def _print_camera_open(info: Any) -> None:
    req = info.requested
    rep = info.parameters.get("reported", {})
    print(f"{info.camera_id}: Gerät {info.device.get('index')}, Backend "
          f"{info.device.get('backend')} (angefordert: {info.device.get('backend_requested')})",
          file=sys.stderr)
    print(f"  angefordert: {_mode(req.get('width'), req.get('height'), req.get('fps'), req.get('fourcc'))}",
          file=sys.stderr)
    print(f"  gemeldet:    {_mode(rep.get('width'), rep.get('height'), rep.get('fps'), rep.get('fourcc'))}"
          f"  (set() akzeptiert: {info.parameters.get('set_accepted')})", file=sys.stderr)
    print(f"  erstes Bild: {info.width}×{info.height}, {info.channels} Kanal/Kanäle "
          f"({info.pixel_format})", file=sys.stderr)


def _mode(width: Any, height: Any, fps: Any, fourcc: Any) -> str:
    size = f"{width}×{height}" if width and height else "Größe –"
    rate = f"{fps:g} fps" if isinstance(fps, (int, float)) and fps else "fps –"
    return f"{size}, {rate}, FourCC {fourcc or '–'}"


def _print_record_summary(session_dir: Path, capture: Mapping[str, Any], stats: _WriteStats,
                          status: str) -> None:
    print("", file=sys.stderr)
    print(f"Sitzung: {session_dir}", flush=True)
    print(f"Status: {status}; Stopgrund: {capture.get('stop_reason')}")
    if capture.get("error"):
        print(f"Fehler der Erfassung: {capture['error']}")
    for cam_id, cam in capture.get("cameras", {}).items():
        print(f"{cam_id}: {_capture_counts(cam)}")
        timing = cam.get("pickup_timing")
        if timing:
            print(f"  Übernahme-Takt (gemessen): {timing['fps_measured']} fps; Abstand "
                  f"min/Mittel/max {timing['interval_ms_min']}/{timing['interval_ms_mean']}/"
                  f"{timing['interval_ms_max']} ms")
    if stats.images:
        print(f"Speichern: {stats.images} Bilder, je Bild Mittel "
              f"{stats.write_s / stats.images * 1e3:.1f} ms, max {stats.write_max_s * 1e3:.1f} ms")
    buf = capture.get("buffer", {})
    print(f"Puffer: Spitze {buf.get('peak_images')}/{buf.get('max_images')} Bilder")
    print(f"Prüfen: python -m localdarts_vision verify \"{session_dir}\"")


def _capture_counts(cam: Mapping[str, Any]) -> str:
    d = cam.get("delivered", {})
    missing = sum(v for k, v in d.items() if k != "ok")
    text = (f"{cam.get('delivered_total')} Frames ({d.get('ok', 0)} ok, {missing} fehlend: "
            f"Lesefehler {d.get('read_failed', 0)}, Puffer voll {d.get('buffer_full', 0)}, "
            f"ungültig {d.get('invalid_frame', 0)})")
    extra = []
    if cam.get("discarded_on_close"):
        extra.append(f"beim Beenden verworfen {cam['discarded_on_close']}")
    if cam.get("lost_overrun"):
        extra.append(f"Überlauf verloren {cam['lost_overrun']}")
    if cam.get("reader_stuck"):
        extra.append("Lesethread hing beim Beenden")
    return text + (f"; {', '.join(extra)}" if extra else "")


# --- info ---------------------------------------------------------------------------------

def _cmd_info(args: argparse.Namespace, environ: Mapping[str, str]) -> int:
    session_dir = resolve_session(args.session, args.data_dir, environ)
    if args.json:
        try:
            data = (session_dir / SESSION_FILE).read_bytes()
            data.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"Fehler: {exc}", file=sys.stderr)
            return EXIT_FAILED
        # Bytegenau (UTF-8) statt über die Textkodierung von stdout: umgeleitet sonst cp1252.
        sys.stdout.flush()
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        return EXIT_OK
    try:
        replay = ReplaySource(session_dir, allow_incomplete=True)
    except RecordingFormatError as exc:
        print(f"Fehler: Sitzung nicht lesbar: {exc}", file=sys.stderr)
        return EXIT_FAILED
    _print_info(session_dir, replay)
    return EXIT_OK


def _print_info(session_dir: Path, replay: ReplaySource) -> None:
    s = replay.session
    print(f"Sitzung:      {s.session_id}")
    print(f"Verzeichnis:  {session_dir}")
    print(f"Status:       {s.status}    Zweck: {s.purpose}    Format v{s.format_version}")
    print(f"Beginn (UTC): {s.created_utc.isoformat()}")
    print(f"Ende (UTC):   {s.closed_utc.isoformat() if s.closed_utc else '–'}")
    last = [e.t_rel_ns for e in replay.entries()]
    if last:
        print(f"Dauer:        {max(last) / 1e9:.3f} s (letzter Zeitstempel, Sitzungsuhr)")
    print(f"Uhr:          {s.clock_source}  (Zeitstempel = Übernahmezeitpunkt, nicht Belichtung)")
    git = s.tool.get("git") or {}
    git_text = f", git {str(git.get('commit', ''))[:10]}{' (dirty)' if git.get('dirty') else ''}" \
        if git else ""
    print(f"Werkzeug:     {s.tool.get('name')} {s.tool.get('version')}{git_text}")
    h = s.host
    print(f"System:       {h.get('os')} {h.get('os_release')} {h.get('machine')}, Python "
          f"{h.get('python')}, numpy {h.get('numpy')}, OpenCV {h.get('opencv')}")
    print(f"Prüfsumme:    {'vorhanden' if s.sequence_digest else 'nicht gespeichert'}")
    capture = s.capture or {}
    if capture:
        buf = capture.get("buffer", {})
        print(f"Erfassung:    Stopgrund {capture.get('stop_reason')}; Puffer-Spitze "
              f"{buf.get('peak_images')}/{buf.get('max_images')} Bilder")
        if capture.get("error"):
            print(f"              Fehler: {capture['error']}")
    for cam in s.cameras:
        _print_camera_info(cam, replay, capture.get("cameras", {}).get(cam.info.camera_id))
    if s.notes:
        print(f"Notiz:        {s.notes}")


def _print_camera_info(cam: Any, replay: ReplaySource, cap: Mapping[str, Any] | None) -> None:
    info = cam.info
    print(f"\nKamera {info.camera_id}" + (f" (Position {info.position})" if info.position else ""))
    dev = info.device
    if dev.get("kind") == "opencv":
        print(f"  Gerät:        Index {dev.get('index')}, Backend {dev.get('backend')} "
              f"(angefordert {dev.get('backend_requested')})")
    else:
        print(f"  Gerät:        {json.dumps(dict(dev), ensure_ascii=False)}")
    req = info.requested
    print(f"  Angefordert:  {_mode(req.get('width'), req.get('height'), req.get('fps'), req.get('fourcc'))}")
    rep = info.parameters.get("reported")
    if isinstance(rep, dict):
        print(f"  Gemeldet:     {_mode(rep.get('width'), rep.get('height'), rep.get('fps'), rep.get('fourcc'))}"
              "  (Backend-Angabe, kein Nachweis)")
    storage = cam.storage
    print(f"  Gespeichert:  {info.width}×{info.height} {info.pixel_format}, "
          f"{storage.get('format')} (Kompression {storage.get('png_compression')}, "
          f"verlustfrei: {storage.get('lossless')})")
    entries = replay.entries(info.camera_id)
    ok_times = [e.t_mono_ns for e in entries if e.status == STATUS_OK]
    print(f"  Frames:       {len(entries)} ({len(ok_times)} ok, {len(entries) - len(ok_times)} fehlend)")
    if entries:
        print(f"  Zeitbereich:  {entries[0].t_rel_ns / 1e9:.3f} … {entries[-1].t_rel_ns / 1e9:.3f} s")
    if len(ok_times) > 1:
        gaps = [b - a for a, b in zip(ok_times, ok_times[1:])]
        mean = (ok_times[-1] - ok_times[0]) / (len(ok_times) - 1)
        print(f"  Abstand ok:   Mittel {mean / 1e6:.2f} ms (ca. {1e9 / mean:.2f} fps), min "
              f"{min(gaps) / 1e6:.2f} ms, max {max(gaps) / 1e6:.2f} ms")
    if cap:
        print(f"  Erfassung:    {_capture_counts(cap)}")


# --- verify -------------------------------------------------------------------------------

def _cmd_verify(args: argparse.Namespace, environ: Mapping[str, str]) -> int:
    session_dir = resolve_session(args.session, args.data_dir, environ)
    report = verify_session(session_dir, allow_incomplete=args.allow_incomplete)
    for warning in report.warnings:
        print(f"Warnung: {warning}")
    for cam_id, check in report.cameras.items():
        digest = {None: "keine Prüfsumme", True: "Prüfsumme stimmt",
                  False: "Prüfsumme FALSCH"}[check.digest_match]
        print(f"{cam_id}: {check.total} Frames ({check.ok} ok, {check.missing} fehlend), "
              f"{check.images_checked} Bilder dekodiert, {digest}")
    if report.ok:
        print(f"OK: {session_dir} entspricht dem Format v1 und ist vollständig lesbar.")
        return EXIT_OK
    for error in report.errors:
        print(f"FEHLER: {error}")
    print(f"Prüfung fehlgeschlagen: {len(report.errors)} Fehler in {session_dir}")
    return EXIT_FAILED


# --- replay -------------------------------------------------------------------------------

def _cmd_replay(args: argparse.Namespace, environ: Mapping[str, str]) -> int:
    session_dir = resolve_session(args.session, args.data_dir, environ)
    if args.speed <= 0:
        raise ConfigError("--speed muss > 0 sein")
    if args.tolerance_ms is not None and args.tolerance_ms < 0:
        raise ConfigError("--tolerance-ms muss >= 0 sein")
    try:
        replay = ReplaySource(session_dir, allow_incomplete=args.allow_incomplete)
        result = _replay(replay, args)
    except RecordingFormatError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return EXIT_FAILED
    return result


def _replay(replay: ReplaySource, args: argparse.Namespace) -> int:
    session: SessionInfo = replay.session
    cams = session.camera_ids
    digest = SequenceDigest(cams)
    ok: Counter[str] = Counter()
    missing: Counter[str] = Counter()
    next_index = dict.fromkeys(cams, 0)
    order_errors: list[str] = []
    last_t: int | None = None
    shown_windows: set[str] = set()
    started = time.perf_counter()
    stopped_early = False
    cv2 = None
    if args.show:
        import cv2  # noqa: PLC0415 – nur für das optionale Fenster

    with replay:
        for frame in replay:
            if last_t is not None and frame.t_mono_ns < last_t:
                order_errors.append(f"{frame.camera_id}#{frame.index}: Zeit läuft rückwärts")
            if frame.index != next_index[frame.camera_id]:
                order_errors.append(f"{frame.camera_id}#{frame.index}: Bildnummer "
                                    f"{next_index[frame.camera_id]} erwartet")
            next_index[frame.camera_id] = frame.index + 1
            last_t = frame.t_mono_ns
            digest.update(frame)
            (ok if frame.ok else missing)[frame.camera_id] += 1
            t_rel = session.t_rel_ns(frame.t_mono_ns)
            if args.list:
                print(f"{t_rel / 1e6:12.3f} ms  {frame.camera_id:<8} #{frame.index:<7} "
                      f"{frame.status}")
            if args.realtime:
                delay = t_rel / 1e9 / args.speed - (time.perf_counter() - started)
                if delay > 0:
                    time.sleep(delay)
            if cv2 is not None and frame.ok:
                title = f"{session.session_id} {frame.camera_id}"
                cv2.imshow(title, frame.image)
                shown_windows.add(title)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    stopped_early = True
                    break
    if cv2 is not None and shown_windows:
        cv2.destroyAllWindows()

    print(f"Sitzung {session.session_id} ({session.status})"
          + (" – vorzeitig beendet (q)" if stopped_early else ""))
    for cam in cams:
        print(f"{cam}: {ok[cam] + missing[cam]} Frames wiedergegeben ({ok[cam]} ok, "
              f"{missing[cam]} fehlend)")
    if order_errors:
        for err in order_errors[:20]:
            print(f"FEHLER Reihenfolge: {err}")
        return EXIT_FAILED
    print("Reihenfolge: Zeitstempel nicht fallend, Bildnummern je Kamera lückenlos")
    if not stopped_early:
        if session.sequence_digest is None:
            print("Prüfsumme: nicht gespeichert (kein Vergleich mit der Aufnahme möglich)")
        elif digest.hexdigests() == dict(session.sequence_digest):
            print("Prüfsumme: identisch zur Aufnahme (Reihenfolge, Zeitstempel und Bilddaten "
                  "je Kamera)")
        else:
            bad = [c for c, v in digest.hexdigests().items() if session.sequence_digest.get(c) != v]
            print(f"FEHLER: Prüfsumme weicht ab für {', '.join(bad)}")
            return EXIT_FAILED
    if args.tolerance_ms is not None:
        _print_frame_sets(replay, args.tolerance_ms)
    return EXIT_OK


def _print_frame_sets(replay: ReplaySource, tolerance_ms: float) -> None:
    cams = replay.session.camera_ids
    total = complete = 0
    max_skew = 0
    for group in group_by_time(replay.entries(), cams, int(tolerance_ms * 1e6)):
        total += 1
        valid = [e.t_mono_ns for e in group.values() if e.status == STATUS_OK]
        if len(valid) == len(cams):
            complete += 1
        if len(valid) >= 2:
            max_skew = max(max_skew, max(valid) - min(valid))
    print(f"Frame-Sätze (Toleranz {tolerance_ms:g} ms): {total}, davon vollständig {complete}, "
          f"größte Streuung {max_skew / 1e6:.3f} ms")
