"""PK-08b: Live-Worker `python -m localdarts_vision.live` (docs/schnittstellen/PK-08-live.md).

Der Worker liest Bildsätze aus einer Bildquelle, füttert die `DetectionMachine` und schreibt Meldungen als
JSON Lines auf stdout (nur Protokoll; Hinweise gehen auf stderr). Er kennt weder Spieler noch Visits noch
Wertung: Spielkommandos entstehen allein in der Bridge (`localdarts.live`).

Bindung: Jede `dart`- und `board`-Zeile trägt die zuletzt empfangene Marke (`binding`). `reset_visit` setzt den
Automaten zurück und vergibt eine neue Marke, `bind` ändert nur die Marke. Ein Dart, der beim Eintreffen eines
`reset_visit` noch berechnet wird, wird verworfen, nie unter der neuen Marke gesendet.

Festlegungen aus den Abnahmetests (Abweichungen vom Wortlaut des Vertrags, in PK-08-live.md zu klären):
- Der Worker ist bereit, sobald Kompensation und Leer-Referenz stehen, auch ohne Marke (Marke 0). Darts vor der
  ersten Marke tragen `binding` 0; die Bridge vergibt ab 1 und verwirft sie als `stale`.
- Board-Zeilen gibt es erst ab der ersten Marke. `BELEGT` zusammen mit einem Dart wird nicht gesondert gemeldet.
- Nach Ausfall der Bilder oder der Quelle wertet der Worker erst nach dem nächsten `reset_visit` wieder
  (nur `UNBEKANNT` und `LEER` gehen vorher hinaus; `LEER` hebt die Sperre auf, siehe Nachtrag Runde 1).
- Die Marke wird vor `frames()` gelesen und gehört zum Bildsatz; ändert sich die Marke bis zum Ende des Schritts,
  wird ein Dart des Bildsatzes verworfen.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, TextIO

from . import __version__
from .calibration import CalibrationError, compensate, load_calibrations
from .detection import BoardChanged, BoardObservation, DartDetected, DartQuality, DetectionMachine
from .recording.format import decode_png

PROTOCOL = 1
DEFAULT_DEVICES = (0, 1, 2)
DEFAULT_FPS = 10.0
REFERENCE_IMAGE = "board_reference.png"
RETRY_ARM_S = 2.0        # frühester Abstand zweier Kompensationsversuche (Zeit der Quelle)
ERROR_BACKOFF_S = 1.0    # Pause nach einem Quellenfehler
WAIT_STATUS_S = 3.0      # so lange schweigt der Worker vor der ersten Bereitschaft, bevor er den Grund meldet
HEARTBEAT_S = 5.0        # Statuswiederholung, damit die Bildraten aktuell bleiben

SourceFactory = Callable[[Sequence[int]], Any]


def _parse_devices(text: str) -> list[int]:
    try:
        devices = [int(part) for part in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(f"Geräteliste ungültig: {text!r}") from None
    if not devices or len(set(devices)) != len(devices) or any(d < 0 for d in devices):
        raise argparse.ArgumentTypeError(f"Geräteliste ungültig: {text!r}")
    return devices


def _positive(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Zahl erwartet: {text!r}") from None
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"Wert muss größer 0 sein: {text!r}")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m localdarts_vision.live",
        description="Live-Worker: liest Kamerabilder, erkennt Darts und meldet sie als JSON Lines auf stdout.")
    parser.add_argument("--calibration-dir", required=True, type=Path,
                        help="Kalibrierverzeichnis mit <Kamera>/board.json und board_reference.png")
    parser.add_argument("--devices", type=_parse_devices, default=list(DEFAULT_DEVICES),
                        help="Kameraindizes, kommagetrennt (Standard 0,1,2); sie werden per Bild zugeordnet")
    parser.add_argument("--fps", type=_positive, default=DEFAULT_FPS,
                        help="Erkennungstakt in Bildsätzen je Sekunde (Standard 10)")
    return parser


def _finite(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _is_int(value: Any) -> bool:
    return type(value) is int


class _Worker:
    def __init__(self, args: argparse.Namespace, stdin: TextIO, stdout: TextIO, stderr: TextIO,
                 source_factory: SourceFactory | None, clock: Callable[[], float],
                 sleep: Callable[[float], None]) -> None:
        self._args = args
        self._stdin, self._stdout, self._stderr = stdin, stdout, stderr
        self._source_factory = source_factory
        self._clock = clock
        self._period = 1.0 / args.fps

        self._out_lock = threading.Lock()
        self._lock = threading.RLock()          # schützt Automat, Marke und Zähler
        self._rebind_lock = threading.Lock()
        self._rebinds = 0                       # zusammen mit der Marke unter _lock übernommen
        self._pending_rebinds = 0               # Eingaben, die noch auf den laufenden Schritt warten
        self._stop = threading.Event()
        # Standard-Taktpause: Event.wait, damit stop und stdin-EOF sie sofort beenden; Tests injizieren `sleep`
        self._sleep: Callable[[float], Any] = self._stop.wait if sleep is None else sleep
        self._source_lock = threading.Lock()
        self._source: Any = None
        self._source_halted = False

        self._binding = 0
        self._seq = 0
        self._leer_binding: int | None = None   # letzte Marke mit gesendetem, bestätigtem LEER
        self._machine: DetectionMachine | None = None
        self._calibrations: dict = {}
        self._references: dict = {}
        self._untrusted = False                 # nach Ausfall: keine Wertung bis zum nächsten reset_visit
        self._calibration_text = "nicht geladen"
        self._next_arm: float | None = None
        self._last_error: str | None = None
        self._status_key: tuple | None = None
        self._status_sent = 0.0
        self._started = time.monotonic()

    # --- Ausgabe ----------------------------------------------------------------------------------

    def _note(self, text: str) -> None:
        try:
            self._stderr.write(f"[live] {text}\n")
            self._stderr.flush()
        except Exception:  # noqa: BLE001 - Hinweise dürfen nie stören
            pass

    def _emit(self, message: dict) -> None:
        line = json.dumps(message, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        with self._out_lock:
            self._stdout.write(line + "\n")
            self._stdout.flush()

    def _camera_status(self) -> dict:
        source = self._source
        if source is None:
            return {}
        try:
            raw = source.status()
            return {str(name): {"status": str(info.get("status")), "fps": _finite(info.get("fps")) or 0.0}
                    for name, info in raw.items()}
        except Exception:  # noqa: BLE001
            return {}

    def _status(self, ready: bool, reason: str, *, force: bool = False) -> None:
        cameras = self._camera_status()
        key = (ready, reason, self._calibration_text, tuple(sorted((k, v["status"]) for k, v in cameras.items())))
        now = time.monotonic()
        if not force and key == self._status_key and now - self._status_sent < HEARTBEAT_S:
            return
        self._status_key, self._status_sent = key, now
        self._emit({"type": "status", "ready": ready, "reason": reason, "cameras": cameras,
                    "calibration": self._calibration_text})

    def _error(self, code: str, message: str) -> None:
        if message != self._last_error:
            self._last_error = message
            self._emit({"type": "error", "code": code, "message": message})
        self._note(f"{code}: {message}")

    def _send_events(self, events: list, *, drop_darts: bool) -> None:
        with_dart = any(isinstance(e, DartDetected) for e in events)
        for event in events:
            if isinstance(event, DartDetected):
                if drop_darts or self._untrusted:
                    self._note("Dart verworfen (Rebinding oder Ausfall)")
                    continue
                self._send_dart(event)
            elif isinstance(event, BoardChanged):
                if self._untrusted:
                    if event.board is BoardObservation.LEER:
                        self._untrusted = False  # LEER beruht nur auf der Leerreferenz, nicht auf bekannten Darts
                    elif event.board is not BoardObservation.UNBEKANNT:
                        continue
                if with_dart and event.board is BoardObservation.BELEGT:
                    continue  # die dart-Zeile besagt es schon; keine doppelte Meldung desselben Ereignisses
                if self._binding == 0:
                    continue  # vor der ersten Marke keine Board-Zeile (siehe Modulkopf)
                self._seq += 1
                self._emit({"type": "board", "seq": self._seq, "binding": self._binding,
                            "board": event.board.name, "evidence": str(event.evidence)})
                if event.board is BoardObservation.LEER:
                    self._leer_binding = self._binding

    def _send_dart(self, event: DartDetected) -> None:
        dart = event.dart
        quality = dart.quality
        if quality is not DartQuality.KEIN_TREFFER and dart.segment is None:
            quality = DartQuality.KEIN_TREFFER  # nie einen Treffer ohne Segment behaupten
        self._seq += 1
        self._emit({"type": "dart", "seq": self._seq, "binding": self._binding, "quality": quality.name,
                    "segment": dart.segment, "x_mm": _finite(dart.x_mm), "y_mm": _finite(dart.y_mm),
                    "spread_mm": _finite(dart.spread_mm), "wire_distance_mm": _finite(dart.wire_distance_mm),
                    "cameras": sorted(dart.used_cameras)})

    # --- Eingabe ----------------------------------------------------------------------------------

    def _read_input(self) -> None:
        try:
            while True:
                line = self._stdin.readline()
                if line == "":
                    break
                if not line.endswith("\n"):
                    self._note("unvollständige letzte Zeile ignoriert")
                    break
                self._handle_line(line)
        except Exception as exc:  # noqa: BLE001
            self._note(f"Eingabe beendet: {exc!r}")
        finally:
            self._request_stop()

    def _handle_line(self, line: str) -> None:
        text = line.strip()
        if not text:
            return
        try:
            message = json.loads(text)
        except ValueError:
            self._note("ungültige Zeile ignoriert (kein JSON)")
            return
        if not isinstance(message, dict) or not isinstance(message.get("type"), str):
            self._note("ungültige Zeile ignoriert (kein Objekt mit type)")
            return
        kind = message["type"]
        if kind == "stop":
            self._request_stop()
        elif kind == "reset_visit":
            binding, visit = message.get("binding"), message.get("visit_id")
            if not _is_int(binding) or not isinstance(visit, str):
                self._note("reset_visit ungültig ignoriert")
                return
            self._rebind(binding, reset=True)
        elif kind == "bind":
            binding = message.get("binding")
            if not _is_int(binding):
                self._note("bind ungültig ignoriert")
                return
            self._rebind(binding, reset=False)
        else:
            self._note(f"unbekannter Typ {kind!r} ignoriert")

    def _rebind(self, binding: int, *, reset: bool) -> None:
        # Die Ankündigung unterbricht Darts auch dann, wenn feed noch _lock hält.
        # Sie ersetzt nicht den atomaren Zustand aus Marke und übernommenem Zähler.
        with self._rebind_lock:
            self._pending_rebinds += 1
        try:
            with self._lock:
                if binding <= self._binding:
                    self._note(f"nicht steigende Marke {binding} ignoriert")
                    return
                self._binding = binding
                self._rebinds += 1
                if reset:
                    self._untrusted = False
                    if self._machine is not None:
                        self._machine.reset_visit()
        finally:
            with self._rebind_lock:
                self._pending_rebinds -= 1

    def _request_stop(self) -> None:
        self._stop.set()
        self._halt_source()

    def _halt_source(self) -> None:
        with self._source_lock:
            source = self._source
            if source is None or self._source_halted:
                return
            self._source_halted = True
        try:
            source.stop()
        except Exception as exc:  # noqa: BLE001
            self._note(f"Quelle ließ sich nicht sauber stoppen: {exc!r}")

    # --- Ablauf -----------------------------------------------------------------------------------

    def run(self) -> int:
        self._emit({"type": "hello", "protocol": PROTOCOL, "worker": __version__})
        threading.Thread(target=self._read_input, name="live-stdin", daemon=True).start()
        try:
            self._run()
        finally:
            self._halt_source()
        return 0

    def _run(self) -> None:
        self._started = time.monotonic()
        try:
            self._load_calibration()
        except (CalibrationError, OSError, ValueError) as exc:
            self._calibration_text = f"nicht geladen: {exc}"
            self._status(False, f"Kalibrierung nicht verwendbar: {exc}")
            self._stop.wait()
            return
        if len(self._calibrations) != len(self._args.devices):
            reason = f"Kalibrierung für {len(self._calibrations)} Kameras, aber {len(self._args.devices)} Geräte"
            self._calibration_text = f"nicht verwendbar: {reason}"
            self._status(False, reason)
            self._stop.wait()
            return
        self._calibration_text = f"{len(self._calibrations)} Kameras geladen, Drift noch nicht geprüft"

        try:
            factory = self._source_factory
            if factory is None:
                factory = default_source_factory(self._args.calibration_dir)
            source = factory(self._args.devices)
            with self._source_lock:
                self._source = source
            source.start()
        except Exception as exc:  # noqa: BLE001
            self._error("quelle_start", repr(exc))
            self._status(False, f"Bildquelle nicht startbar: {exc}")
            self._stop.wait()
            return
        if self._stop.is_set():
            return
        self._loop(source)

    def _load_calibration(self) -> None:
        calibrations = load_calibrations(self._args.calibration_dir)
        if not calibrations:
            raise CalibrationError(f"keine Kalibrierung in {self._args.calibration_dir}")
        references = {}
        for cid in calibrations:
            path = Path(self._args.calibration_dir) / cid / REFERENCE_IMAGE
            try:
                image = decode_png(path.read_bytes())
            except OSError as exc:
                raise CalibrationError(f"Referenzbild nicht lesbar: {path}: {exc}") from exc
            if image is None:
                raise CalibrationError(f"Referenzbild nicht dekodierbar: {path}")
            references[cid] = image
        self._calibrations, self._references = calibrations, references

    def _loop(self, source: Any) -> None:
        while not self._stop.is_set():
            with self._lock:
                gen = self._rebinds  # atomarer Stand der Marke vor `frames()`
            try:
                frames = source.frames()
            except Exception as exc:  # noqa: BLE001
                if self._stop.is_set():
                    break
                self._source_failed(exc)
                self._sleep(ERROR_BACKOFF_S)
                continue
            if self._stop.is_set():
                break
            at = self._clock()
            started = time.monotonic()
            try:
                with self._lock:
                    self._step(frames, at, gen)
            except Exception as exc:  # noqa: BLE001 - ein Fehler darf den Prozess nicht beenden
                self._internal_failed(exc, at)
                self._sleep(ERROR_BACKOFF_S)
                continue
            delay = self._period - (time.monotonic() - started)
            if delay > 0:
                self._sleep(delay)

    def _complete(self, frames: Any) -> bool:
        return bool(frames) and all(frames.get(cid) is not None for cid in self._calibrations)

    def _step(self, frames: Any, at: float, gen: int) -> None:
        complete = self._complete(frames)
        if self._machine is None:
            if not complete:
                if time.monotonic() - self._started >= WAIT_STATUS_S:  # vorher genügt der Grundzustand "nicht bereit"
                    self._status(False, "Warte auf Bildsätze: " + self._missing_reason())
                return
            if self._next_arm is not None and at < self._next_arm:
                return
            self._arm(frames, at)
            return
        if complete:
            self._last_error = None
            events = self._machine.feed({cid: frames[cid] for cid in self._calibrations}, at)
            self._status(True, "")
            with self._rebind_lock:
                drop_darts = self._rebinds != gen or self._pending_rebinds > 0
            self._send_events(events, drop_darts=drop_darts)
            self._resend_leer()
        else:
            events = self._machine.feed(None, at)
            self._send_events(events, drop_darts=True)
            self._untrusted = True
            self._status(False, self._missing_reason())

    def _resend_leer(self) -> None:
        """Bestätigtes, seitdem ungestörtes LEER einmal je Bindung wiederholen."""
        machine = self._machine
        if machine is None or not machine.confirmed_empty:
            return
        # Vor der ersten Marke unterdrücktes LEER wird beim ersten Binden nicht
        # nachgeliefert. Nach Ausfall gilt auch hier die Wiederanlaufregel.
        if not self._untrusted and self._leer_binding is None and self._rebinds <= 1:
            return
        self._untrusted = False
        if self._binding != 0 and self._leer_binding != self._binding:
            self._seq += 1
            self._emit({"type": "board", "seq": self._seq, "binding": self._binding,
                        "board": BoardObservation.LEER.name, "evidence": "referenz_bestaetigt"})
            self._leer_binding = self._binding

    def _missing_reason(self) -> str:
        bad = {name: info["status"] for name, info in self._camera_status().items() if info["status"] != "OK"
               and info["status"] != "FRISCH"}
        detail = ", ".join(f"{name}: {state}" for name, state in sorted(bad.items()))
        return "Bildsatz unvollständig" + (f" ({detail})" if detail else "")

    def _arm(self, frames: dict, at: float) -> None:
        """Drift gegen die Referenz prüfen (nur im Speicher), Automaten bauen, Leer-Referenz setzen."""
        used = {}
        drift = 0.0
        try:
            for cid, base in self._calibrations.items():
                session = compensate(base, self._references[cid], frames[cid])
                used[cid] = dataclasses.replace(base, homography=session.homography)
                drift = max(drift, float(session.drift_px))
            machine = DetectionMachine(used)
            machine.set_empty_reference({cid: frames[cid] for cid in used})
        except Exception as exc:  # noqa: BLE001 - CalibrationError, cv2.error, ValueError
            self._next_arm = at + RETRY_ARM_S
            self._calibration_text = "Kompensation fehlgeschlagen"
            self._status(False, f"Kompensation fehlgeschlagen: {exc}")
            self._note(f"Kompensation fehlgeschlagen: {exc!r}")
            return
        self._machine = machine
        self._calibration_text = f"{len(used)} Kameras, Drift höchstens {drift:.1f} px"
        self._status(True, "", force=True)

    def _source_failed(self, exc: Exception) -> None:
        with self._lock:
            self._error("quelle", repr(exc))
            self._lose(self._clock())
            self._status(False, f"Bildquelle fehlgeschlagen: {exc}", force=True)

    def _internal_failed(self, exc: Exception, at: float) -> None:
        with self._lock:
            self._error("intern", repr(exc))
            try:
                self._lose(at)
            except Exception:  # noqa: BLE001
                pass
            self._status(False, f"Interner Fehler: {exc}", force=True)

    def _lose(self, at: float) -> None:
        """Bereitschaft verloren: Automat sperren (UNBEKANNT) und bis zur nächsten Marke nichts werten."""
        if self._machine is not None:
            self._send_events(self._machine.feed(None, at), drop_darts=True)
            self._untrusted = True


def default_source_factory(calibration_dir: str | Path) -> SourceFactory:
    """Echte Quelle: CameraRig (DSHOW) mit Identitätsprüfung gegen die Referenzen der Kalibrierung (E-03)."""
    def factory(devices: Sequence[int]) -> Any:
        from .cameras.identity import load_references
        from .cameras.source import IdentifiedRigSource

        return IdentifiedRigSource(devices, load_references(calibration_dir))

    return factory


def main(argv: Sequence[str] | None = None, *, stdin: TextIO | None = None, stdout: TextIO | None = None,
         stderr: TextIO | None = None, source_factory: SourceFactory | None = None,
         clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] | None = None) -> int:
    own_streams = stdin is None and stdout is None and stderr is None
    if own_streams:
        for stream, errors in ((sys.stdin, "replace"), (sys.stderr, "replace")):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors=errors)
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    return _Worker(args, stdin, stdout, stderr, source_factory, clock, sleep).run()


if __name__ == "__main__":
    sys.exit(main())
