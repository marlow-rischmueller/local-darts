"""PK-08b: Live-Worker `python -m localdarts_vision.live` (docs/schnittstellen/PK-08-live.md).

Der Worker liest Bildsätze aus einer Bildquelle, füttert die `DetectionMachine` und schreibt Meldungen als
JSON Lines auf stdout (nur Protokoll; Hinweise gehen auf stderr). Er kennt weder Spieler noch Visits noch
Wertung: Spielkommandos entstehen allein in der Bridge (`localdarts.live`).

Bindung: Jede `dart`- und `board`-Zeile trägt die zuletzt empfangene Marke (`binding`). `reset_visit` setzt den
Automaten zurück und vergibt eine neue Marke, `bind` ändert nur die Marke. Ein Dart, der beim Eintreffen eines
`reset_visit` noch berechnet wird, wird verworfen, nie unter der neuen Marke gesendet.

Festlegungen aus den Abnahmetests (Abweichungen vom Wortlaut des Vertrags, in PK-08-live.md zu klären):
- Im eigenständigen Aufruf kann der Worker vor der ersten Marke bereit sein. Darts davor tragen `binding` 0.
  Im Serverbetrieb wartet der Worker mit laufender Bildquelle im Standby auf die erste Spielbindung.
- P1.2a (E-63/E-69): Die Leer-Referenz aus `_arm` gilt als unbestätigt. Bis zu einer erfolgreichen
  `reference_recapture` gehen weder `dart` noch irgendeine Board-Zeile des Automaten hinaus (auch kein `UNBEKANNT`
  wie `bilder_fehlen`, PK-19c-Mehrdeutigkeit oder `referenz_veraltet`), sondern nur je Marke einmal
  `board UNBEKANNT` mit `evidence: "leerbild_bestaetigen"`. Die Aufnahme ist frühestens `REFERENCE_SETTLE_S` nach dem
  ersten vollständigen Bildsatz möglich; ein Generationswechsel einer Kamera (Wiederverbindung) beginnt die
  Einregelzeit neu.
- K1 (E-136): Ist die Referenz unbestätigt, startet der Worker dieselbe Prüfung selbst (`request_id` `auto-<n>`,
  Frische, Identität, Ruhe, Lagekompensation, Objektveto) und übernimmt die Referenz bei Erfolg ohne Nutzerklick;
  nach einem Fehlschlag frühestens `AUTO_REFERENCE_BACKOFF_S` später erneut (K1b: 3 s → 6 s → 10 s, solange ein
  Objekt steckt; kurz nach neuer Marke, Bewegungsablehnung oder deutlicher Bildänderung). Der Zustand steht dauerhaft
  in jeder `status`-Zeile (`reference`). Ein verworfener Dart erzeugt immer `dart_discarded`. `--manual-reference`
  schaltet die Automatik ab (nur Nutzerbestätigung wie E-63).
- H1 (HW3-Nacharbeit): Bei bestätigter Referenz startet derselbe automatische Versuch (`trigger` "entnahme"), wenn
  nach einer Entnahme `RESIDUE_QUIET_S` lang eine ruhige Restabweichung ohne steckenden bekannten Dart bleibt
  (`DetectionMachine.removal_residue`). Nur ein Objektveto wird gemeldet (`status.reference.message`).
- Board-Zeilen gibt es erst ab der ersten Marke. `BELEGT` zusammen mit einem Dart wird nicht gesondert gemeldet.
- Nach Ausfall der Bilder oder der Quelle wertet der Worker erst nach dem nächsten `reset_visit` wieder
  (nur `UNBEKANNT` und `LEER` gehen vorher hinaus; `LEER` hebt die Sperre auf, siehe Nachtrag Runde 1).
- Die Marke wird vor `frames()` gelesen und gehört zum Bildsatz; ändert sich die Marke bis zum Ende des Schritts,
  wird ein Dart des Bildsatzes verworfen.
"""
from __future__ import annotations

import argparse
import base64
import dataclasses
import json
import math
import os
import queue
import sys
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

import cv2

from . import __version__
from .calibration import CalibrationError, compensate, load_calibrations
from .calibration.active import calibration_status, select_calibration, staged_pointer
from .calibration.session import ExcessiveDrift, InsufficientDriftEvidence
from .cameras.identity import REFERENCE_IMAGE, load_references
from .detection import BoardChanged, BoardObservation, DartDetected, DartQuality, DetectionMachine
from .detection import object_veto
from .recording.format import decode_png
from .live_calibration import JOB_DIR_FORMAT, CalibrationCapture, camera_fit_result, cleanup_abandoned_jobs
from .live_capture import CaptureError, CaptureStore, json_value
from .process_metrics import ProcessMetrics
from .reference_recapture import ReferenceRecapture, RecaptureRejected
from .reference_recapture_motion import MotionFrameSet

PROTOCOL = 1
DEFAULT_DEVICES = (0, 1, 2)
DEFAULT_FPS = 10.0
RETRY_ARM_S = 2.0        # frühester Abstand zweier Kompensationsversuche (Zeit der Quelle)
ERROR_BACKOFF_S = 1.0    # Pause nach einem Quellenfehler
WAIT_STATUS_S = 3.0      # so lange schweigt der Worker vor der ersten Bereitschaft, bevor er den Grund meldet
HEARTBEAT_S = 5.0        # Statuswiederholung, damit die Bildraten aktuell bleiben
SNAPSHOT_WIDTH = 320
SNAPSHOT_MAX_AGE_S = 1.0
_CAMERA_REASONS = {
    "AUSGEFALLEN": "Kamera ausgefallen",
    "NICHT_FRISCH": "Kein aktuelles Bild",
    "SCHWARZ": "Schwarzes Bild",
    "BESCHAEDIGT": "Bild beschädigt",
    "IDENTITAET_UNBESTAETIGT": "Kamerazuordnung nicht bestätigt",
}
STOP_GRACE_S = 0.75      # gemeinsame Frist für Vision und Quellenfreigabe
OUTPUT_DRAIN_S = 3.0     # eigene Frist für die JSONL-Ausgabe nach Quellenfreigabe
MAX_OUTPUT_LINES = 2000  # E-85: mehr Rückstand bedeutet Leserausfall
OUTPUT_LIMIT_EXIT = 4
# P1.2a: Bestätigung des Leerbilds frühestens so lange nach dem ersten vollständigen Bildsatz bzw. dem letzten
# Generationswechsel einer Kamera (Zeit von `clock`). `source.start()` kehrt vor dem Öffnen der Kameras zurück.
# Live-Test 1: Farbstich S15 nach ~6 s abgeklungen; eine früher übernommene Referenz sperrte dauerhaft.
REFERENCE_SETTLE_S = 8.0
RECAPTURE_LIGHT_CHANGED_FRACTION = 0.25
RECAPTURE_LIGHT_HINT = " Starke Helligkeitsänderung – Lichtring / Board-Licht prüfen."
CONFIRM_EVIDENCE = "leerbild_bestaetigen"  # board UNBEKANNT: Leer-Referenz noch nicht bestätigt
# K1 (E-136): Abstand automatischer Leerbildversuche nach einem Versuch (Zeit von `clock`); ein Versuch braucht selbst
# mindestens 1 s Ruhe plus Objektprüfung. Kein Dauerlauf, solange ein Objekt im Board steckt.
AUTO_REFERENCE_RETRY_S = 3.0
# K1b: Steckt ein Objekt dauerhaft, wächst der Abstand je Ablehnung (ein Versuch kostet Maske, Kandidat und
# Objektprüfung; mit festen 3 s lief das dauerhaft). Kurz (erste Stufe) nach neuer Marke, nach Bewegungs-/
# Lichtablehnung und sobald sich das Bild gegenüber dem Stand nach dem letzten Versuch deutlich ändert (Darts ziehen).
AUTO_REFERENCE_BACKOFF_S = (AUTO_REFERENCE_RETRY_S, 6.0, 10.0)
AUTO_REFERENCE_CHANGE_STRIDE = 8        # jedes 8. Pixel je Richtung (1280×720 → 160×90), ohne Umrechnung
AUTO_REFERENCE_CHANGE_LEVEL = 40        # Intensitätsstufen in einem Farbkanal
AUTO_REFERENCE_CHANGE_MIN_PX = 12       # so viele geänderte Stichprobenpixel in einer Kamera gelten als deutlich
AUTO_REFERENCE_PREFIX = "auto-"
# HW3-N H1: Bleibt nach einer Entnahme bei bestätigter Referenz eine ruhige Restabweichung ohne steckenden bekannten
# Dart (DetectionMachine.removal_residue, z. B. Loch/Abdruck im Surround), startet der Worker nach so langer Ruhe
# (Stichprobe wie K1b, Zeit von `clock`) denselben automatischen Versuch wie K1 (`trigger` = "entnahme").
RESIDUE_QUIET_S = 5.0
RESIDUE_TRIGGER = "entnahme"
# K1b: Erst ab diesem Alter gilt ein noch laufender Masken-/Objektprüf-Thread eines früheren Versuchs als hängend
# (Neustarthinweis). Jünger: Die Maske der neuen Aufnahme entsteht parallel; die Objektprüfung wartet auf die alte.
RECAPTURE_THREAD_HANG_S = 8.0
RECAPTURE_THREAD_HANG_TEXT = (
    "{what} und hängt offenbar. Live-Server beenden und mit Start-Live501.ps1 -Live erneut starten.")
REFERENCE_TEXTS = {
    "einregeln": "Kameras regeln ein – Leerbild folgt automatisch.",
    "pruefen": "Leerbild wird automatisch geprüft – Board frei lassen.",
    "licht": "Licht oder Bild hat sich geändert – bitte kurz warten.",
    "warten": "Leerbild noch nicht übernommen – neuer Versuch folgt automatisch.",
    "manuell": "Board leer? Darts entfernen, dann „Leerbild neu aufnehmen“.",
}
# Abbrüche, die nichts über das Board aussagen: bisherige Ursache bleibt sichtbar.
_NEUTRAL_RECAPTURE_ENDS = ("Spielbindung", "Automatische", "Bildquelle", "Capture", "Kamera während")
# PK-19c (E-51): Belege, mit denen detection/machine.py eine unklare Kamerazuordnung sperrt (_ambiguous_assignment →
# _lock). Bewusst NICHT: keine_referenz, zeitruecksprung, bilder_fehlen, kamera_zeit_ungueltig (Bereitschaft/
# Kameraausfall), referenz_veraltet (eigene Board-Capture), grosse_abdeckung, unklare_aenderung (Entnahme/Abdeckung).
AMBIGUITY_EVIDENCES = ("kamera_zuordnung_unklar",)
DEFAULT_MAX_AMBIGUITY_CAPTURES = 100
AMBIGUITY_CAPTURE_LIMIT = "ambiguity_capture_limit"

SourceFactory = Callable[[Sequence[int]], Any]


class _ReferenceOutputError(CaptureError):
    """Carry a terminal reply across a failed journal write without a stale request."""
    def __init__(self, cause, result):
        super().__init__(str(cause))
        self.reference_result = result


@dataclasses.dataclass
class _ReferenceCandidate:
    machine: DetectionMachine
    compensation: dict
    drift: float
    frames: MotionFrameSet
    at: float
    metadata: dict
    veto: Future[object_veto.ObjectVetoResult]


def _auto_reference_cause(message: str, objects: Sequence[str]) -> tuple[str, str]:
    """K1: Ursache und Klartext eines fehlgeschlagenen automatischen Leerbildversuchs."""
    if objects:
        return "objekt", f"Objekt erkannt (Kamera {', '.join(objects)}) – bitte entfernen."
    if "regeln noch ein" in message:
        return "einregeln", REFERENCE_TEXTS["einregeln"]
    if "Licht" in message or "verändert" in message:
        return "licht", REFERENCE_TEXTS["licht"]
    return "warten", REFERENCE_TEXTS["warten"]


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


def _non_negative_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Ganzzahl erwartet: {text!r}") from None
    if value < 0:
        raise argparse.ArgumentTypeError(f"Wert darf nicht negativ sein: {text!r}")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m localdarts_vision.live",
        description="Live-Worker: liest Kamerabilder, erkennt Darts und meldet sie als JSON Lines auf stdout.")
    parser.add_argument("--calibration-dir", required=True, type=Path,
                        help="Kalibrierverzeichnis mit <Kamera>/board.json und board_reference.png")
    parser.add_argument("--calibration-pointer", type=Path,
                        help="Optionaler active.json-Zeiger; fehlt er, gilt --calibration-dir")
    parser.add_argument("--devices", type=_parse_devices, default=list(DEFAULT_DEVICES),
                        help="Kameraindizes, kommagetrennt (Standard 0,1,2); sie werden per Bild zugeordnet")
    parser.add_argument("--fps", type=_positive, default=DEFAULT_FPS,
                        help="Erkennungstakt in Bildsätzen je Sekunde (Standard 10)")
    parser.add_argument("--test-data-dir", type=Path,
                        help="Optional: Originalbilder und Diagnose je Dart außerhalb Git speichern")
    parser.add_argument("--keep-captures", action="store_true",
                        help="Lauf unter --test-data-dir dauerhaft vor automatischer Löschung schützen")
    parser.add_argument("--max-ambiguity-captures", type=_non_negative_int, default=DEFAULT_MAX_AMBIGUITY_CAPTURES,
                        help="Höchstzahl Captures bei unklarer Kamerazuordnung je Worker-Lauf (Standard 100)")
    parser.add_argument("--manual-reference", action="store_true",
                        help="Leer-Referenz nur nach Nutzerbestätigung übernehmen (ohne automatische Aufnahme, E-63)")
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
        self._output: deque[tuple[str, threading.BoundedSemaphore | None]] = deque()
        self._output_ready = threading.Condition()
        self._output_limit_reached = False
        self._lock = threading.RLock()          # schützt Automat, Marke und Zähler
        self._rebind_lock = threading.Lock()
        self._rebinds = 0                       # zusammen mit der Marke unter _lock übernommen
        self._pending_rebinds = 0               # Eingaben, die noch auf den laufenden Schritt warten
        self._stop = threading.Event()
        self._shutting_down = threading.Event()
        # Standard-Taktpause: Event.wait, damit stop und stdin-EOF sie sofort beenden; Tests injizieren `sleep`
        self._sleep: Callable[[float], Any] = self._stop.wait if sleep is None else sleep
        self._source_lock = threading.Lock()
        self._source: Any = None
        self._source_halted = False
        captures = getattr(args, "test_data_dir", None)
        self._assignment_path = captures.parent / "camera_assignment.json" if captures is not None else None
        self._saved_assignment: dict | None = None
        self._assignment_retry_at = 0.0
        self._process_metrics = ProcessMetrics()
        self._commands: queue.Queue = queue.Queue()
        self._snapshot_slot = threading.BoundedSemaphore(1)
        self._snapshot_rejection_slot = threading.BoundedSemaphore(1)
        self._snapshot_requests: queue.Queue[str] = queue.Queue()
        self._latest_frames: dict = {}
        self._async_input = False
        self._run_done = threading.Event()
        self._exit_code = 0
        self.abandoned = False
        self._capture: CaptureStore | None = None
        self._capture_broken = False
        self._context: dict = {}
        self._ambiguity_captures = 0            # PK-19c: Mehrdeutigkeits-Captures dieses Worker-Laufs
        self._recapture_seen: set[str] = set()
        self._auto_reference_count = 0          # K1: eindeutige auto-<n> je Worker-Lauf
        self._reference_pending_input = False
        self._reference_pending_inputs = 0
        self._binding = 0
        self._seq = 0
        self._calibrations: dict = {}
        self._references: dict = {}
        self._veto_contexts: dict[str, object_veto.VetoContext] = {}
        self._veto_context_errors: dict[str, str] = {}
        self._veto_thread: threading.Thread | None = None
        self._recapture_mask_thread: threading.Thread | None = None
        self._settle_since: float | None = None  # erster vollständiger Bildsatz seit letztem Generationswechsel
        self._settle_generations: dict = {}     # Kamera -> Generation beim Beginn der Einregelzeit
        self._calibration_text = "nicht geladen"
        self._calibration: dict | None = None
        self._calibration_job: CalibrationCapture | None = None
        self._reset_session_state(standby=os.environ.get("LOCALDARTS_LIVE_MANAGED") == "1")

    def _reset_session_state(self, *, standby: bool = False) -> None:
        self._machine: DetectionMachine | None = None
        self._compensation: dict = {}
        self._capture_pair: dict = {}
        self._board_had_darts = False
        self._ambiguity_episode = False         # PK-19c: Capture dieser Sperrepisode schon erzeugt (bis LEER/Reset)
        self._base_at: float | None = None
        self._base_metadata: dict = {}
        self._reference_at = None
        self._reference_metadata = {}
        self._reference_version = 0
        self._active_reference = None
        self._leer_binding: int | None = None   # letzte Marke mit gesendetem, bestätigtem LEER
        self._untrusted = False                 # nach Ausfall: keine Wertung bis zum nächsten reset_visit
        self._next_arm: float | None = None
        self._last_error: str | None = None
        self._status_key: tuple | None = None
        self._status_sent = 0.0
        self._started = time.monotonic()
        self._standby = standby
        self._reference_confirmed = False       # nur eine Nutzerbestätigung kann die Referenz freigeben
        self._confirm_hint_binding: int | None = None
        self._recapture: dict | None = None
        self._auto_reference_at: float | None = None  # K1: frühester nächster automatischer Versuch
        self._auto_reference_failures = 0       # K1b: Ablehnungen in Folge (Stufe in AUTO_REFERENCE_BACKOFF_S)
        self._auto_reference_watch: dict | None = None  # K1b: Stichprobenbild nach dem letzten Versuch
        self._reference_cause = "einregeln"
        self._residue_since: float | None = None  # H1: Beginn der ruhigen Restabweichung nach Entnahme
        self._residue_watch: dict | None = None   # H1: Stichprobenbild zu Beginn dieser Ruhe
        self._residue_hint: str | None = None     # H1: Klartext nach Objektveto bei bestätigter Referenz

    # --- Ausgabe ----------------------------------------------------------------------------------

    def _note(self, text: str) -> None:
        try:
            self._stderr.write(f"[live] {text}\n")
            self._stderr.flush()
        except Exception:  # noqa: BLE001 - Hinweise dürfen nie stören
            pass

    def _emit(self, message: dict, *, release_slot: threading.BoundedSemaphore | None = None) -> None:
        if self._shutting_down.is_set():
            return  # abandoned native calls must never publish after shutdown
        line = json.dumps(message, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n"
        if message["type"] == "snapshot":
            self._enqueue_output([line], release_slot=release_slot)
            return
        with self._out_lock:
            if self._shutting_down.is_set():
                return
            if self._capture is not None:
                self._capture.journal("output", message)
            self._enqueue_output([line])

    def _enqueue_output(self, lines: list[str], *, release_slot: threading.BoundedSemaphore | None = None) -> None:
        with self._output_ready:
            if self._shutting_down.is_set():
                return
            remaining = MAX_OUTPUT_LINES - len(self._output)
            if len(lines) <= remaining:
                # The recapture result and its board evidence enter together.
                self._output.extend((line, None) for line in lines[:-1])
                self._output.append((lines[-1], release_slot))
                self._output_ready.notify()
            if len(lines) >= remaining:
                self._output_limit_reached = True
                self._request_stop()

    def _write_output(self) -> None:
        try:
            while True:
                with self._output_ready:
                    self._output_ready.wait_for(lambda: self._output or self._shutting_down.is_set())
                    if not self._output:
                        break
                    line, release_slot = self._output.popleft()
                self._stdout.write(line)
                self._stdout.flush()
                if release_slot is not None:
                    release_slot.release()
            self._stdout.flush()
        except Exception as exc:
            if self._capture is not None:
                self._capture_broken = True
            self._exit_code = 1
            self._request_stop()
            self._note(f"JSONL-Ausgabe fehlgeschlagen: {exc!r}")

    def _camera_status(self, *, dropouts: dict | None = None) -> dict:
        source = self._source
        if source is None:
            return {}
        try:
            raw = source.status()
            cameras = {str(name): {"status": str(info.get("status")), "fps": _finite(info.get("fps")) or 0.0}
                       for name, info in raw.items()}
            if dropouts is not None:
                for name, info in raw.items():
                    count = info.get("dropouts")
                    dropouts[str(name)] = {"dropouts": count if _is_int(count) and count >= 0 else None}
            return cameras
        except Exception:  # noqa: BLE001
            return {}

    def _status(self, ready: bool, reason: str, *, force: bool = False) -> None:
        dropouts = {}
        cameras = self._camera_status(dropouts=dropouts)
        reference = self._reference_status()
        drift_reason = (self._calibration or {}).get("drift_reason")
        key = (ready, reason, self._calibration_text, drift_reason, tuple(sorted((k, v["status"]) for k, v in cameras.items())),
               None if reference is None else tuple(sorted(reference.items())))
        now = time.monotonic()
        if not force and key == self._status_key and now - self._status_sent < HEARTBEAT_S:
            return
        self._status_key, self._status_sent = key, now
        calibration = self._calibration
        if calibration is None:
            calibration = self._calibration_text
        elif "error" not in calibration:
            calibration = {**calibration, "status": self._calibration_text}
        metrics = self._process_metrics.sample(now)
        message = {"type": "status", "binding": self._binding, "ready": ready, "reason": reason,
                   "cameras": cameras, "calibration": calibration}
        if reference is not None:
            message["reference"] = reference
        if metrics is not None:
            message["metrics"] = {**metrics, "cameras": dropouts}
        self._emit(message)

    def _auto_reference_enabled(self) -> bool:
        return (not getattr(self._args, "manual_reference", False) and self._capture is not None
                and not self._capture_broken)

    def _reference_status(self) -> dict | None:
        """K1: dauerhaft sichtbarer Zustand der Leer-Referenz (None ohne Automat oder im Standby)."""
        if self._machine is None or self._standby:
            return None
        if self._reference_confirmed:
            if self._residue_hint:  # H1: nur Fehlschläge melden; Erfolg bleibt still
                return {"confirmed": True, "cause": "objekt", "message": self._residue_hint}
            return {"confirmed": True}
        cause = self._reference_cause if self._auto_reference_enabled() else "manuell"
        text = getattr(self, "_reference_text", None) if cause == "objekt" else None
        return {"confirmed": False, "cause": cause, "message": text or REFERENCE_TEXTS[cause]}

    def _error(self, code: str, message: str) -> None:
        if message != self._last_error:
            self._last_error = message
            self._emit({"type": "error", "binding": self._binding, "code": code, "message": message})
        self._note(f"{code}: {message}")

    def _diagnostic_capture_enabled(self) -> bool:
        # Ein Bildsatz kann vor dem Wechsel der Bindung bereits angefordert worden sein.
        return (self._capture is not None and self._context.get("captures") is not False
                and getattr(self, "_frame_context", {}).get("captures") is not False)

    def _send_events(self, events: list, *, drop_darts: bool) -> None:
        capture = self._diagnostic_capture_enabled()
        with_dart = any(isinstance(e, DartDetected) for e in events)
        for event in events:
            if isinstance(event, DartDetected):
                self._board_had_darts = True
                if drop_darts or self._untrusted or not self._reference_confirmed:
                    if capture:
                        self._seq += 1
                        self._capture_dart(event, self._seq, disposition="discarded")
                    self._note("Dart verworfen (Rebinding, Ausfall oder Leerbild unbestätigt)")
                    if self._binding != 0:  # K1: nie still verwerfen; die Bridge zeigt einen Hinweis
                        reason = ("leerbild_unbestaetigt" if not self._reference_confirmed
                                  else "ausfall" if self._untrusted else "marke")
                        self._emit({"type": "dart_discarded", "binding": self._binding, "reason": reason})
                    continue
                self._send_dart(event, capture=capture)
            elif isinstance(event, BoardChanged):
                debug = getattr(self._machine, "board_debug", None)
                diagnosis = json_value(event)
                if debug is not None:
                    diagnosis["debug"] = json_value(debug)
                if event.board is BoardObservation.BELEGT:
                    self._board_had_darts = True
                capture_board = (event.board is BoardObservation.TEILENTNAHME
                                 or (event.board is BoardObservation.LEER and self._board_had_darts)
                                 or event.evidence == "referenz_veraltet")
                capture_skipped = None
                if event.board is not BoardObservation.UNBEKANNT:
                    self._ambiguity_episode = False  # LEER/BELEGT/TEILENTNAHME: Sperrepisode beendet
                elif (capture and event.evidence in AMBIGUITY_EVIDENCES
                      and not self._ambiguity_episode and self._reference_confirmed):
                    # P1.2a: unbestätigt geht die Sperre nicht hinaus; sie verbraucht weder Capture noch Kontingent.
                    self._ambiguity_episode = True   # höchstens eine Capture je Sperrepisode
                    limit = getattr(self._args, "max_ambiguity_captures", DEFAULT_MAX_AMBIGUITY_CAPTURES)
                    if self._ambiguity_captures < limit:
                        self._ambiguity_captures += 1
                        capture_board = True
                    else:
                        capture_skipped = AMBIGUITY_CAPTURE_LIMIT
                capture_ref = None
                if capture and capture_board:
                    self._seq += 1
                    discarded = ((self._untrusted and event.board not in
                                  (BoardObservation.LEER, BoardObservation.UNBEKANNT)) or self._binding == 0
                                 or not self._reference_confirmed)
                    capture_ref = self._capture_event(event, self._seq, diagnosis,
                                                      disposition="discarded" if discarded else "emitted")
                if not self._reference_confirmed:
                    if event.board is BoardObservation.LEER:
                        self._board_had_darts = False  # wie beim gesendeten LEER: nächste Entnahme-Capture neu
                    continue  # P1.2a: statt Board-Zeilen nur der Bestätigungshinweis (_resend_leer)
                if self._untrusted:
                    if event.board is BoardObservation.LEER:
                        self._untrusted = False  # LEER beruht nur auf der Leerreferenz, nicht auf bekannten Darts
                    elif event.board is not BoardObservation.UNBEKANNT:
                        continue
                if with_dart and event.board is BoardObservation.BELEGT:
                    continue  # die dart-Zeile besagt es schon; keine doppelte Meldung desselben Ereignisses
                if self._binding == 0:
                    continue  # vor der ersten Marke keine Board-Zeile (siehe Modulkopf)
                if capture_ref is None:
                    self._seq += 1
                message = {"type": "board", "seq": self._seq, "binding": self._binding,
                           "board": event.board.name, "evidence": str(event.evidence)}
                if debug is not None:
                    message["debug"] = json_value(debug)
                if capture_ref is not None:
                    message["capture_ref"] = capture_ref
                elif capture_skipped is not None:
                    message["capture_skipped"] = capture_skipped  # PK-19c: additiv, Grund der fehlenden Referenz
                    self._capture.journal("capture", {"type": AMBIGUITY_CAPTURE_LIMIT, "seq": self._seq,
                                                       "binding": self._binding, "evidence": str(event.evidence),
                                                       "limit": getattr(self._args, "max_ambiguity_captures",
                                                                        DEFAULT_MAX_AMBIGUITY_CAPTURES)})
                self._emit(message)
                if event.board is BoardObservation.LEER:
                    self._leer_binding = self._binding
                    self._board_had_darts = False

    def _send_dart(self, event: DartDetected, *, capture: bool) -> None:
        dart = event.dart
        quality = dart.quality
        if quality is not DartQuality.KEIN_TREFFER and dart.segment is None:
            quality = DartQuality.KEIN_TREFFER  # nie einen Treffer ohne Segment behaupten
        self._seq += 1
        message = {"type": "dart", "seq": self._seq, "binding": self._binding, "quality": quality.name,
                    "segment": dart.segment, "x_mm": _finite(dart.x_mm), "y_mm": _finite(dart.y_mm),
                    "spread_mm": _finite(dart.spread_mm), "wire_distance_mm": _finite(dart.wire_distance_mm),
                    "cameras": sorted(dart.used_cameras), "debug": json_value(dart)}
        if capture:
            message["capture_ref"] = self._capture_dart(event, self._seq)
        self._emit(message)

    def _capture_dart(self, event: DartDetected, seq: int, *, disposition="emitted") -> dict:
        return self._capture_event(event, seq, json_value(event.dart), disposition=disposition)

    def _capture_event(self, event, seq: int, detection: dict, *, disposition="emitted") -> dict:
        pair = self._capture_pair
        # _step übergibt die Empfangszeit dieses Bildsatzes aus self._clock an die Erkennung.
        worker_clock = self._clock if event.at == pair.get("after_at") else None
        ref = self._capture.publish(binding=pair.get("binding", self._binding), seq=seq,
                                    before=pair.get("before", {}), after=pair.get("after", {}),
                                    detection=detection, context=pair.get("context", self._context),
                                    before_at=pair.get("before_at"), after_at=event.at,
                                    before_metadata=pair.get("before_metadata"),
                                    after_metadata=pair.get("after_metadata"),
                                    cameras=pair.get("cameras", {}), compensation=self._compensation,
                                    cancelled=self._shutting_down.is_set, worker_clock=worker_clock)
        self._capture.journal("capture", {"type": "capture", "capture_ref": ref,
                                           "disposition": disposition, "detection": detection})
        return ref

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
                if self._stop.is_set():
                    break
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
        elif kind == "snapshot":
            request_id = message.get("request_id")
            if not isinstance(request_id, str) or not request_id:
                self._note("snapshot ungültig ignoriert")
                return
            if self._snapshot_slot.acquire(blocking=False):
                try:
                    self._snapshot_requests.put_nowait(request_id)
                except queue.ShutDown:
                    self._snapshot_slot.release()
            elif self._snapshot_rejection_slot.acquire(blocking=False):
                # Bei einer zweiten ausstehenden Ablehnung greift das Timeout der Bridge.
                self._emit({"type": "snapshot", "request_id": request_id, "available": False,
                            "reason": "Kamerabilder werden bereits abgerufen."},
                           release_slot=self._snapshot_rejection_slot)
        elif kind == "reference_recapture":
            if self._stop.is_set():
                return
            message = {k: v for k, v in message.items() if k != "automatic"}  # nur der Worker selbst setzt es
            with self._rebind_lock:
                self._reference_pending_inputs += 1
                self._reference_pending_input = True
            queued = False
            try:
                if self._async_input:
                    self._commands.put(("reference_recapture", message))
                    queued = True
                else:
                    self._start_recapture(message)
            except Exception as exc:
                self._control_failed(exc)
            finally:
                if not queued:
                    self._finish_reference_input()
        elif kind in ("calibrate", "activate_calibration"):
            request_id = message.get("request_id")
            if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
                self._note(f"{kind} ohne gültige request_id ignoriert")
            elif self._async_input:
                self._commands.put((kind, message))
            else:
                with self._lock:
                    self._calibration_command(message)
        elif kind == "captures":
            enabled = message.get("enabled")
            if not isinstance(enabled, bool):
                self._note("captures ohne boolesches enabled ignoriert")
            elif self._async_input:
                self._commands.put((kind, enabled))
            else:
                self._set_captures(enabled)
        elif kind == "reset_visit":
            binding, visit = message.get("binding"), message.get("visit_id")
            if not _is_int(binding) or not isinstance(visit, str):
                self._note("reset_visit ungültig ignoriert")
                return
            self._input_rebind(binding, reset=True, context=message.get("context"))
        elif kind in ("bind", "rearm", "standby"):
            binding = message.get("binding")
            if not _is_int(binding):
                self._note(f"{kind} ungültig ignoriert")
                return
            self._input_rebind(binding, reset=False, context=message.get("context"),
                               mode=kind if kind != "bind" else None)
        else:
            self._note(f"unbekannter Typ {kind!r} ignoriert")

    def _input_rebind(self, binding: int, *, reset: bool, context: Any = None, mode: str | None = None) -> None:
        raw = context if isinstance(context, dict) else {}
        context = {k: raw[k] for k in ("match_id", "visit_id", "command_prefix") if isinstance(raw.get(k), str)}
        if isinstance(raw.get("captures"), bool):
            context["captures"] = raw["captures"]
        if not self._async_input:
            try:
                self._rebind(binding, reset=reset, context=context, mode=mode)
            except Exception as exc:
                self._control_failed(exc)
            return
        # Reader only announces and enqueues. It must still read stop/EOF if feed,
        # compensate or reset_visit holds _lock indefinitely.
        if not self._announce_rebind(binding, mode):
            return
        try:
            self._commands.put((binding, reset, context, mode))
        except Exception as exc:
            with self._rebind_lock:
                self._pending_rebinds -= 1
            self._control_failed(exc)

    def _announce_rebind(self, binding: int, mode: str | None) -> bool:
        with self._rebind_lock:
            if mode is None or binding > self._binding:
                self._pending_rebinds += 1
                return True
        self._note(f"nicht steigende Marke {binding} ignoriert")
        return False

    def _control_input(self) -> None:
        while not self._stop.is_set():
            command = None
            reference_input = False
            try:
                try:
                    command = self._commands.get(timeout=0.05)
                except queue.Empty:
                    with self._lock:
                        self._recapture_timeout()
                        self._poll_calibration()
                    continue
                reference_input = command[0] == "reference_recapture"
                if reference_input:
                    with self._lock:
                        self._start_recapture(command[1])
                elif command[0] in ("calibrate", "activate_calibration"):
                    with self._lock:
                        self._calibration_command(command[1])
                elif command[0] == "captures":
                    self._set_captures(command[1])
                else:
                    binding, reset, context, mode = command
                    self._rebind(binding, reset=reset, context=context, mode=mode, announced=True)
            except Exception as exc:
                self._control_failed(exc)
            finally:
                if reference_input:
                    self._finish_reference_input()

    def _set_captures(self, enabled: bool) -> None:
        with self._lock:
            self._context["captures"] = enabled

    def _finish_reference_input(self) -> None:
        with self._rebind_lock:
            self._reference_pending_inputs = max(0, self._reference_pending_inputs - 1)
            self._reference_pending_input = self._reference_pending_inputs > 0

    def _control_failed(self, exc: Exception) -> None:
        """No request or even failure-reporting error may terminate the control loop."""
        with self._lock:
            try:
                if isinstance(exc, (CaptureError, OSError)):
                    self._capture_failed(exc)
                else:
                    self._internal_failed(exc, self._clock())
            except Exception as reporting_error:
                self._note(f"Steuerfehler konnte nicht vollständig gemeldet werden: {reporting_error!r}")
                self._capture_broken, self._capture = True, None
                self._untrusted = True
                try:
                    self._status(False, f"Steuerfehler: {exc}", force=True)
                except Exception as status_error:
                    self._note(f"Statusausgabe fehlgeschlagen: {status_error!r}")
            finally:
                self._recapture = None

    def _rebind(self, binding: int, *, reset: bool, context: dict | None = None,
                mode: str | None = None, announced=False) -> None:
        # Die Ankündigung unterbricht Darts auch dann, wenn feed noch _lock hält.
        # Sie ersetzt nicht den atomaren Zustand aus Marke und übernommenem Zähler.
        if not announced and not self._announce_rebind(binding, mode):
            return
        try:
            with self._lock:
                if self._stop.is_set():
                    return
                if binding <= self._binding:
                    self._note(f"nicht steigende Marke {binding} ignoriert")
                    return
                abort_error = None
                try:
                    self._end_recapture("failed", "Spielbindung geändert; Leerbild abgebrochen.")
                except Exception as exc:
                    if mode is None:
                        raise
                    abort_error = exc  # Ein Steuerfehler nach dem Wechsel gehört zur neuen Marke.
                if reset and self._binding == 0:
                    self._standby = False  # erste Spielbindung nach Serverstart
                with self._rebind_lock:
                    self._binding = binding
                self._rebinds += 1
                self._context = dict(context or {})
                # K1b: neue Marke (z. B. nächster Durchgang): automatischer Leerbildversuch wieder im kurzen Abstand.
                self._auto_reference_failures = 0
                if self._auto_reference_at is not None:
                    self._auto_reference_at = min(self._auto_reference_at, self._clock() + AUTO_REFERENCE_RETRY_S)
                if mode is not None:
                    self._reset_session_state(standby=mode == "standby")
                    if self._calibrations:
                        self._calibration_text = f"{len(self._calibrations)} Kameras geladen, Drift noch nicht geprüft"
                if not self._standby and self._calibration_job is not None and self._calibration_job.fit is None:
                    self._end_calibration(reason="Spiel gebunden; Leerbildaufnahme abgebrochen.")
                if abort_error is not None:
                    raise abort_error
                if self._capture is not None:
                    self._capture.journal("input", {"type": mode or ("reset_visit" if reset else "bind"),
                                                     "binding": binding, "context": self._context})
                if self._standby and mode == "standby":
                    self._status(False, "kein Spiel")
                if reset:
                    self._untrusted = False
                    self._ambiguity_episode = False  # PK-19c: reset_visit beendet die Sperrepisode
                    if self._machine is not None:
                        previous = dict(getattr(self._machine, "_base", {}))
                        self._machine.reset_visit()
                        self._track_base(self._clock(), self._source_metadata(), previous=previous)
        finally:
            with self._rebind_lock:
                self._pending_rebinds -= 1

    def _request_stop(self) -> None:
        self._shutting_down.set()
        self._stop.set()
        self._recapture = None
        self._reference_pending_inputs = 0
        self._reference_pending_input = False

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
        writer = threading.Thread(target=self._write_output, name="live-stdout", daemon=True)
        writer.start()
        self._emit({"type": "hello", "protocol": PROTOCOL, "worker": __version__})
        self._async_input = True
        control = threading.Thread(target=self._control_input, name="live-control", daemon=True)
        snapshot = threading.Thread(target=self._snapshot_loop, name="live-snapshot", daemon=True)
        control.start()
        snapshot.start()
        threading.Thread(target=self._read_input, name="live-stdin", daemon=True).start()
        work = threading.Thread(target=self._run_guarded, name="live-vision", daemon=True)
        work.start()
        while not self._stop.is_set() and not self._run_done.wait(0.01):
            pass
        self._request_stop()
        self._snapshot_requests.shutdown()
        with self._output_ready:
            self._output_ready.notify()
        cleanup = threading.Thread(target=self._cleanup, name="live-cleanup", daemon=True)
        cleanup.start()
        deadline = time.monotonic() + STOP_GRACE_S
        threads = (work, control, cleanup, snapshot)
        for thread in threads:
            thread.join(max(0, deadline - time.monotonic()))
        # Falls stop() selbst hängt, muss der Prozess die Kameras weiterhin zeitnah freigeben.
        if not cleanup.is_alive():
            writer.join(OUTPUT_DRAIN_S)
        self.abandoned = writer.is_alive() or any(t.is_alive() for t in threads)
        if self.abandoned:
            self._note("stopp_deadline: blockierter Aufruf; Prozessende gibt Kameras frei")
        if self._output_limit_reached:
            self._note(f"Ausgabewarteschlange: Grenze von {MAX_OUTPUT_LINES} JSONL-Zeilen; Leser ausgefallen")
            return OUTPUT_LIMIT_EXIT
        if self.abandoned:
            return 3
        return self._exit_code

    def _run_guarded(self) -> None:
        try:
            self._run()
        except CaptureError as exc:
            self._capture_failed(exc)
            self._stop.wait()
        except Exception as exc:  # noqa: BLE001
            if not self._stop.is_set():
                self._note(f"Worker abgebrochen: {exc!r}")
                self._exit_code = 1
        finally:
            self._run_done.set()

    def _cleanup(self) -> None:
        try:
            if self._capture is not None:
                self._capture.journal("input", {"type": "stop"})
        except CaptureError as exc:
            self._note(f"testdaten: {exc}")
            self._exit_code = 1
        finally:
            self._halt_source()

    def _capture_failed(self, exc: Exception, *, reference_result: dict | None = None) -> None:
        self._exit_code = 1
        self._capture_broken = True
        self._capture = None  # report I/O failure without recursively writing the broken journal
        reference_result = reference_result or getattr(exc, "reference_result", None)
        notifications = []
        if reference_result is not None:
            notifications.append(lambda: self._emit(reference_result))
        elif self._recapture is not None:
            notifications.append(lambda: self._end_recapture("failed", "Capture vor dem Austausch fehlgeschlagen; Leerbild nicht übernommen."))
        notifications.extend((lambda: self._error("testdaten", str(exc)),
                              lambda: self._status(False, f"Testdatenerfassung fehlgeschlagen: {exc}", force=True)))
        try:
            for notify in notifications:
                try:
                    notify()
                except Exception as reporting_error:
                    self._note(f"Capture-Fehlerausgabe fehlgeschlagen: {reporting_error!r}")
        finally:
            self._recapture = None

    def _run(self) -> None:
        if self._stop.is_set():
            return
        self._started = time.monotonic()
        try:
            self._load_calibration()
        except (CalibrationError, OSError, ValueError) as exc:
            reason = f"Kalibrierung nicht verwendbar: {exc}"
            self._calibration = {"error": reason}
            self._status(False, reason)
            self._stop.wait()
            return
        if len(self._calibrations) != len(self._args.devices):
            reason = f"Kalibrierung für {len(self._calibrations)} Kameras, aber {len(self._args.devices)} Geräte"
            self._calibration = {"error": reason}
            self._status(False, reason)
            self._stop.wait()
            return
        self._calibration_text = f"{len(self._calibrations)} Kameras geladen, Drift noch nicht geprüft"

        if getattr(self._args, "test_data_dir", None) is not None:
            try:
                self._capture = CaptureStore(self._args.test_data_dir, self._args.calibration_dir,
                                             self._calibrations,
                                             config={"devices": self._args.devices, "fps": self._args.fps},
                                             keep=getattr(self._args, "keep_captures", False),
                                             note=self._note)
                self._capture.journal("output", {"type": "hello", "protocol": PROTOCOL, "worker": __version__})
            except (CaptureError, OSError, ValueError) as exc:
                self._capture_failed(exc)
                self._stop.wait()
                return

        try:
            factory = self._source_factory
            if factory is None:
                factory = default_source_factory(self._args.calibration_dir)
            source = factory(self._args.devices)
            with self._source_lock:
                self._source = source
            if self._stop.is_set():
                self._halt_source()
                return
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
        directory, digest = select_calibration(Path(self._args.calibration_dir),
                                               getattr(self._args, "calibration_pointer", None))
        self._install_calibration(directory, self._read_calibration(directory, digest))

    def _read_calibration(self, directory: Path, digest: str) -> tuple:
        calibrations = load_calibrations(directory)
        if not calibrations:
            raise CalibrationError(f"keine Kalibrierung in {directory}")
        references = {}
        for cid, calibration in calibrations.items():
            folder = Path(calibration.source).parent
            if folder.name != cid:
                raise CalibrationError(f"Kamera-ID {cid} passt nicht zum Ordner {folder.name}")
            path = folder / REFERENCE_IMAGE
            try:
                image = decode_png(path.read_bytes())
            except OSError as exc:
                raise CalibrationError(f"Objektprüfung nicht möglich (Kamera {cid}: "
                                       f"Referenzbild nicht lesbar: {path}: {exc})") from exc
            if image is None:
                raise CalibrationError(f"Objektprüfung nicht möglich (Kamera {cid}: "
                                       f"Referenzbild nicht dekodierbar: {path})")
            references[cid] = image
        status = calibration_status(directory, digest, calibrations)
        # Ein fehlerhafter Kontext sperrt die Aufnahme. Andere Kamerakontexte
        # lassen sich trotzdem vorbereiten und bleiben über rearm/standby gültig.
        contexts, errors = {}, {}
        for cid, calibration in calibrations.items():
            try:
                contexts.update(object_veto.prepare_contexts({cid: calibration}, references))
            except Exception as exc:
                errors[cid] = str(exc)
        return status, calibrations, references, contexts, errors

    def _install_calibration(self, directory: Path, prepared: tuple) -> None:
        (self._calibration, self._calibrations, self._references,
         self._veto_contexts, self._veto_context_errors) = prepared
        self._args.calibration_dir = directory

    def _calibration_command(self, message: dict) -> None:
        if self._stop.is_set():
            return
        activate = message["type"] == "activate_calibration"
        request_id = message["request_id"]
        job = self._calibration_job
        seen = self.__dict__.setdefault("_calibration_request_ids", set())
        if not activate and (request_id in seen or (job is not None and request_id == job.request_id)):
            self._note(f"Doppelte calibrate-Anfrage {request_id!r} ignoriert.")
            return
        name = message.get("dir")
        answer = {"type": "calibration_activated" if activate else "calibration_result",
                  "request_id": request_id, "ok": False, "dir": None, "reason": None}
        if activate:
            answer["dir"] = name if isinstance(name, str) else None
        else:
            answer["cameras"] = {}
        pointer = getattr(self._args, "calibration_pointer", None)
        if not self._standby:
            answer["reason"] = "Nur im Standby ohne gebundenes Spiel verfügbar."
        elif job is not None:
            answer["reason"] = "Neukalibrierung läuft bereits."
        elif not activate and message.get("confirm_board_empty") is not True:
            answer["reason"] = "Leeres Board ausdrücklich bestätigen."
        elif pointer is None:
            answer["reason"] = "Kein active.json-Zeiger konfiguriert."
        elif not self._calibrations or self._source is None:
            answer["reason"] = "Kalibrierung oder Live-Bildquelle noch nicht verfügbar."
        else:
            try:
                if activate:
                    self._activate_calibration(Path(pointer), name)
                else:
                    start = Path(self._args.calibration_dir)
                    out = Path(pointer).parent.resolve() / datetime.now().strftime(JOB_DIR_FORMAT)
                    if out.exists():
                        raise CalibrationError(f"Kalibrierordner existiert bereits: {out.name}")
                    try:
                        cleanup_abandoned_jobs(Path(pointer), start)
                    except (OSError, ValueError, RuntimeError) as exc:
                        self._note(f"Kalibrierreste nicht bereinigt: {exc}")
                    seen.add(request_id)  # Wiederholung derselben ID nach Abschluss löst keine zweite Aufnahme aus
                    self._calibration_job = CalibrationCapture(
                        request_id, start, out, tuple(self._calibrations))
                    self._calibration_progress(request_id, "capture", list(self._calibrations))
                    return
            except (CalibrationError, OSError, ValueError, RuntimeError, cv2.error) as exc:
                answer["reason"] = str(exc)
            else:
                answer["ok"] = True
                self._status(False, "kein Spiel", force=True)
        self._emit(answer)

    def _calibration_progress(self, request_id: str, phase: str, cameras: list[str]) -> None:
        self._emit({"type": "calibration_progress", "request_id": request_id, "phase": phase, "cameras": cameras})

    def _activate_calibration(self, pointer: Path, name: str) -> None:
        with staged_pointer(pointer, name) as pending:
            directory, digest = select_calibration(Path(self._args.calibration_dir), pending)
            prepared = self._read_calibration(directory, digest)
            _, calibrations, _, contexts, errors = prepared
            if calibrations.keys() != self._calibrations.keys():
                raise CalibrationError("Kalibrierordner enthält nicht genau die laufenden Kameras.")
            if missing := calibrations.keys() - contexts.keys():
                cid = min(missing)
                raise CalibrationError(f"{cid}: Prüfkontext nicht verfügbar ({errors.get(cid, 'Kontext fehlt')}).")
            for cid in calibrations:
                result = camera_fit_result(directory / cid)
                if not result["ok"]:
                    raise CalibrationError(f"{cid}: {result['reason']}")
            update_identity = getattr(self._source, "identity_reference_update", None)
            if not callable(update_identity):
                raise CalibrationError("Live-Bildquelle kann ihre Identitätsreferenzen nicht aktualisieren.")
            identity_references = load_references(directory)
            with update_identity(identity_references):
                if self._stop.is_set():
                    raise CalibrationError("Worker wird beendet.")
                os.replace(pending, pointer)
            self._install_calibration(directory, prepared)
        self._calibration_text = f"{len(self._calibrations)} Kameras geladen, Drift noch nicht geprüft"

    def _poll_calibration(self) -> None:
        job = self._calibration_job
        if job is None or self._stop.is_set():
            return
        if job.fit is None:
            if time.monotonic() >= job.deadline:
                self._end_calibration(reason="Zeitüberschreitung: keine frischen, neuen Bilder aller Kameras.")
        elif job.fit.done() and not self._stop.is_set():
            try:
                cameras = job.fit.result()
                reason = None if all(camera["ok"] for camera in cameras.values()) else "Mindestens ein Fit abgelehnt."
                self._calibration_progress(job.request_id, "save", list(cameras))
                job.publish()
            except Exception as exc:
                self._end_calibration(reason=str(exc))
            else:
                self._end_calibration(cameras=cameras, reason=reason)

    def _end_calibration(self, *, reason: str | None, cameras: dict | None = None) -> None:
        job, self._calibration_job = self._calibration_job, None
        self._emit({"type": "calibration_result", "request_id": job.request_id, "ok": reason is None,
                    "dir": job.out.name if job.created else None, "cameras": cameras or {}, "reason": reason})
        if self._standby:
            self._status(False, "kein Spiel")

    def _loop(self, source: Any) -> None:
        while not self._stop.is_set():
            with self._lock:
                gen = self._rebinds  # atomarer Stand der Marke vor `frames()`
                self._frame_binding = self._binding
                self._frame_context = dict(self._context)
                self._frame_recapture = self._recapture
                self._frame_calibration = self._calibration_job
            try:
                frames = source.frames()
            except Exception as exc:  # noqa: BLE001
                if self._stop.is_set():
                    break
                self._latest_frames = {}
                self._source_failed(exc)
                self._sleep(ERROR_BACKOFF_S)
                continue
            if self._stop.is_set():
                break
            at = self._clock()
            self._publish_camera_assignment()
            started = time.monotonic()
            try:
                with self._lock:
                    self._step(frames, at, gen)
            except Exception as exc:  # noqa: BLE001 - ein Fehler darf den Prozess nicht beenden
                if isinstance(exc, CaptureError):
                    raise
                self._internal_failed(exc, at)
                self._sleep(ERROR_BACKOFF_S)
                continue
            delay = self._period - (time.monotonic() - started)
            if delay > 0:
                self._sleep(delay)

    def _publish_camera_assignment(self) -> None:
        path = self._assignment_path
        if path is None:
            return
        # Auch Quellen mit fester Zuordnung können hier einen bestätigten Stand bereitstellen.
        assignment = getattr(self._source, "camera_assignment", None)
        if not assignment or assignment is self._saved_assignment or time.monotonic() < self._assignment_retry_at:
            return
        try:
            stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                                 prefix=f".{path.name}-", suffix=".tmp", delete=False)
            pending = Path(stream.name)
            try:
                with stream:
                    json.dump({"cameras": assignment}, stream, ensure_ascii=False, indent=2)
                    stream.write("\n")
                os.replace(pending, path)
            finally:
                pending.unlink(missing_ok=True)
        except OSError as exc:
            self._assignment_retry_at = time.monotonic() + 1.0
            self._note(f"Kamerazuordnung nicht gespeichert: {exc}")
        else:
            self._saved_assignment = assignment

    def _complete(self, frames: Any) -> bool:
        return bool(frames) and all(frames.get(cid) is not None for cid in self._calibrations)

    def _remember_snapshot_frames(self, frames, at: float, metadata: dict | None) -> None:
        source = self._source
        buffered = getattr(source, "preview_frames", None)
        frames = frames or {}
        try:
            if metadata is None and callable(buffered):
                pictures = buffered()
            else:
                stamps = self._source_metadata() if metadata is None and frames else metadata or {}
                timed = callable(getattr(source, "frame_metadata", None))
                pictures = {cid: (frame, stamps.get(cid, {}).get("source_t") if timed else at)
                            for cid, frame in frames.items()}
        except Exception:  # Die Vorschau hat einen eigenen Fehlerpfad.
            pictures = {}
        # Die Quelle ersetzt Bildpuffer, der Detektor kopiert vor Änderungen.
        # Bildreferenzen und Zeitstempel werden gemeinsam veröffentlicht.
        self._latest_frames = pictures

    def _snapshot_loop(self) -> None:
        while not self._stop.is_set():
            try:
                request_id = self._snapshot_requests.get()
            except queue.ShutDown:
                return
            if not self._stop.is_set():
                self._send_snapshot(request_id)

    def _send_snapshot(self, request_id: str) -> None:
        pictures = self._latest_frames
        cameras = self._camera_status()
        now, wall_time = self._clock(), time.time()
        result = {}
        for cid in self._calibrations:
            status = cameras.get(cid, {}).get("status", "NICHT_FRISCH")
            frame, stamp = pictures.get(cid, (None, None))
            entry = {"status": status, "at": None, "jpeg": None, "reason": None}
            result[cid] = entry
            if status not in ("FRISCH", "OK"):
                entry["reason"] = _CAMERA_REASONS.get(status, "Kamerastatus unbekannt")
                continue
            try:
                stamp = _finite(stamp)
                if frame is None or stamp is None or not 0 <= now - stamp <= SNAPSHOT_MAX_AGE_S:
                    entry["reason"] = "Kein aktuelles Bild"
                    continue
                height, width = frame.shape[:2]
                if width > SNAPSHOT_WIDTH:
                    size = (SNAPSHOT_WIDTH, max(1, round(height * SNAPSHOT_WIDTH / width)))
                    frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
                ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
                if ok:
                    entry["jpeg"] = base64.b64encode(jpeg).decode("ascii")
                    entry["at"] = wall_time - (now - stamp)
                else:
                    entry["reason"] = "Kamerabild konnte nicht kodiert werden"
            except Exception:
                entry["reason"] = "Kamerabild konnte nicht kodiert werden"
        self._emit({"type": "snapshot", "request_id": request_id, "cameras": result},
                   release_slot=self._snapshot_slot)

    def _step(self, frames: Any, at: float, gen: int) -> None:
        if self._shutting_down.is_set() or self._capture_broken:
            return
        complete = self._complete(frames)
        metadata = self._track_settle(at) if complete else None
        self._remember_snapshot_frames(frames, at, metadata)
        job = self._calibration_job
        if job is not None:
            self._poll_calibration()
            if self._calibration_job is job:
                self._status(False, "Neukalibrierung läuft")
                if complete and job.fit is None and getattr(self, "_frame_calibration", None) is job:
                    try:
                        if job.add_frames(frames, at, metadata, self._camera_status()):
                            job.start_fit(self._stop, lambda phase, ids: self._calibration_progress(job.request_id, phase, ids))
                    except (CalibrationError, RuntimeError) as exc:
                        self._end_calibration(reason=str(exc))
            return
        if getattr(self, "_frame_calibration", None) is not None:
            return  # Dieser Abruf begann noch während der Kalibrierung.
        if self._standby:
            self._status(False, "kein Spiel")
            return
        if (self._recapture is not None or self._reference_pending_input) and not complete:
            # Loss is safety relevant even before the control thread starts
            # checking, and for sets already in flight at request time.
            self._lose(at)
            self._status(False, self._missing_reason())
            return
        if self._recapture is not None:
            # Never accept a frame already in flight when the user requested recapture.
            if getattr(self, "_frame_recapture", None) is self._recapture:
                self._recapture_step(frames, at)
            return
        if self._reference_pending_input:
            return
        if self._machine is None:
            if not complete:
                if time.monotonic() - self._started >= WAIT_STATUS_S:  # vorher genügt der Grundzustand "nicht bereit"
                    self._status(False, "Warte auf Bildsätze: " + self._missing_reason())
                return
            if self._next_arm is not None and at < self._next_arm:
                return
            with self._rebind_lock:
                if self._rebinds != gen or self._pending_rebinds:
                    return
            self._arm(frames, at)
            return
        if complete:
            self._last_error = None
            metadata = self._source_metadata()
            old_base = getattr(self._machine, "_base", {})
            if self._diagnostic_capture_enabled():
                self._capture_pair = {"before": dict(old_base),
                                      "after": {cid: frames[cid] for cid in self._calibrations},
                                      "before_at": self._base_at, "before_metadata": self._base_metadata,
                                      "after_at": at, "after_metadata": metadata,
                                      "binding": getattr(self, "_frame_binding", self._binding),
                                      "context": getattr(self, "_frame_context", dict(self._context)),
                                      "cameras": self._camera_status()}
            current = {cid: frames[cid] for cid in self._calibrations}
            if callable(getattr(self._source, "frame_metadata", None)):
                events = self._machine.feed_timed(
                    current, at, {cid: metadata.get(cid, {}).get("source_t") for cid in self._calibrations})
            else:
                events = self._machine.feed(current, at)
            self._track_reference(at, metadata)
            if self._shutting_down.is_set():
                return
            self._track_base(at, metadata, previous=old_base)
            self._status(True, "")
            with self._rebind_lock:
                drop_darts = self._rebinds != gen or self._pending_rebinds > 0
            self._send_events(events, drop_darts=drop_darts)
            self._resend_leer()
            self._maybe_auto_reference(gen, current)
        else:
            events = self._machine.feed(None, at)
            self._track_reference(at, {})  # no renewal without a complete image set
            self._send_events(events, drop_darts=True)
            self._untrusted = True
            self._confirm_hint_binding = None  # Bridge verwirft board_evidence bei Ausfall: Hinweis erneut senden
            self._status(False, self._missing_reason())

    def _track_settle(self, at: float) -> dict:
        """P1.2a: Einregelzeit ab dem ersten vollständigen Bildsatz; neue Generation einer Kamera beginnt sie neu."""
        try:
            metadata = self._source_metadata()
            generations = {str(cid): info.get("generation") for cid, info in metadata.items()
                           if isinstance(info, dict)}
        except Exception:  # noqa: BLE001 - ohne lesbare Generationen konservativ: Einregelzeit beginnt neu
            metadata = {}
            generations = None
        if self._settle_since is None or generations is None or generations != self._settle_generations:
            self._settle_since, self._settle_generations = at, generations
        return metadata

    def _source_metadata(self) -> dict:
        provider = getattr(self._source, "frame_metadata", None)
        return json_value(provider()) if callable(provider) else {}

    def _reference_event(self, request_id, binding, state, message, **extra):
        event = {"type": "reference_recapture", "request_id": request_id, "binding": binding,
                 "state": state, "message": message, "at": self._clock(), **extra}
        self._note(f"Leerbild {state}: {message}; {json.dumps(event, ensure_ascii=True)}")
        self._emit(event)

    def _maybe_auto_reference(self, gen: int, frames: dict) -> None:
        """K1 (E-136): unbestätigte Referenz selbst prüfen und übernehmen, sobald die Bedingungen erfüllt sind.

        H1: Bei bestätigter Referenz nur nach einer Entnahme mit ruhiger Restabweichung (`_residue_due`)."""
        if (self._recapture is not None or self._reference_pending_input
                or self._binding == 0 or self._standby or self._machine is None
                or not self._auto_reference_enabled() or self._stop.is_set() or self._shutting_down.is_set()):
            return
        now = self._clock()
        if self._reference_confirmed:
            if not self._residue_due(frames, now):
                return
        elif self._settle_since is None or now - self._settle_since < REFERENCE_SETTLE_S:
            return
        elif self._auto_reference_at is not None and now < self._auto_reference_at:
            self._watch_auto_reference(frames, now)
            if now < self._auto_reference_at:
                return
        if self._settle_since is None or now - self._settle_since < REFERENCE_SETTLE_S:
            return
        if any(thread is not None and thread.is_alive()
               for thread in (self._recapture_mask_thread, self._veto_thread)):
            return
        with self._rebind_lock:
            if self._rebinds != gen or self._pending_rebinds:
                return
        self._auto_reference_count += 1
        self._auto_reference_at = now + AUTO_REFERENCE_RETRY_S
        self._auto_reference_watch = None
        message = {"type": "reference_recapture", "request_id": f"{AUTO_REFERENCE_PREFIX}{self._auto_reference_count}",
                   "binding": self._binding, "confirmed": True, "automatic": True}
        if self._reference_confirmed:
            message["trigger"] = RESIDUE_TRIGGER
        elif self._reference_cause == "einregeln":
            self._reference_cause = "pruefen"
        self._start_recapture(message)

    def _residue_due(self, frames: dict, now: float) -> bool:
        """H1: Restabweichung nach Entnahme seit RESIDUE_QUIET_S unverändert (Stichprobe wie K1b) und Backoff um.

        Nur Planung: Der Versuch durchläuft alle Prüfungen der Nutzeraufnahme einschließlich Objektveto."""
        machine = self._machine
        residue = getattr(machine, "removal_residue", None)
        due = not self._untrusted and callable(residue) and residue()
        if not due and (self._untrusted or self._residue_watch is None or getattr(machine, "state", None) == "RUHE"):
            # Ruhig ohne Restanlass (LEER, neuer Dart, Sperre): Beobachtung und Hinweis enden.
            self._residue_since = self._residue_watch = self._residue_hint = None
            return False
        # Bewegung des Automaten allein (auch die Bildlücke während eines Versuchs) beendet die Ruhe nicht; das tut
        # die Stichprobe (K1b). Ein Versuch verlangt zusätzlich removal_residue() und selbst >= 1 s Ruhe.
        sample = self._sample(frames)
        if self._residue_watch is None or self._sample_changed(self._residue_watch, sample):
            if self._residue_watch is not None:
                self._auto_reference_failures = 0  # K1b: deutliche Bildänderung, wieder kurze Stufe
            self._residue_since, self._residue_watch = now, sample
            return False
        if not due or now - self._residue_since < RESIDUE_QUIET_S:
            return False
        return self._auto_reference_at is None or now >= self._auto_reference_at

    def _sample(self, frames: dict) -> dict:
        step = AUTO_REFERENCE_CHANGE_STRIDE
        return {cid: frames[cid][::step, ::step].copy() for cid in self._calibrations if cid in frames}

    @staticmethod
    def _sample_changed(previous: dict, sample: dict) -> bool:
        for cid, image in sample.items():
            before = previous.get(cid)
            if before is None or before.shape != image.shape:
                return True
            diff = cv2.absdiff(before, image)
            if diff.ndim == 3:
                diff = diff.max(axis=2)
            if int((diff > AUTO_REFERENCE_CHANGE_LEVEL).sum()) >= AUTO_REFERENCE_CHANGE_MIN_PX:
                return True
        return False

    def _watch_auto_reference(self, frames: dict, now: float) -> None:
        """K1b: Deutliche Bildänderung seit dem letzten Versuch (z. B. Darts gezogen) setzt den Abstand auf kurz.

        Nur Planung: Jede Übernahme durchläuft weiter alle Prüfungen. Stichprobe ohne Umrechnung, daher billig."""
        sample = self._sample(frames)
        previous = self._auto_reference_watch
        if previous is None:
            self._auto_reference_watch = sample
            return
        if self._sample_changed(previous, sample):
            self._auto_reference_watch = sample
            self._auto_reference_failures = 0
            self._auto_reference_at = min(self._auto_reference_at, now + AUTO_REFERENCE_RETRY_S)

    @staticmethod
    def _thread_hung(thread: threading.Thread | None) -> bool:
        """K1b: Thread eines früheren Versuchs läuft noch und ist älter als RECAPTURE_THREAD_HANG_S."""
        return (thread is not None and thread.is_alive()
                and time.monotonic() - getattr(thread, "started_monotonic", 0.0) >= RECAPTURE_THREAD_HANG_S)

    def _start_recapture(self, message):
        if self._stop.is_set() or self._shutting_down.is_set():
            return
        request_id, binding = message.get("request_id"), message.get("binding")
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
            self._note("reference_recapture ohne gültige request_id ignoriert")
            return
        automatic = message.get("automatic") is True
        if not automatic:
            # K1b: Solange die Nutzeraufnahme läuft, verwirft die Bridge Board-Zeilen; ein LEER aus der Zeit zwischen
            # ihrer neuen Marke und diesem Auftrag ging dort verloren. Scheitert die Aufnahme, sendet `_resend_leer`
            # das bestätigte LEER unter der aktuellen Marke erneut (bei Erfolg folgt ohnehin `leerbild_neu`).
            self._leer_binding = None
        if self._recapture is not None and self._recapture.get("automatic") and not automatic:
            # Die Nutzeraufnahme hat Vorrang vor einem laufenden automatischen Versuch.
            self._end_recapture("failed", "Automatische Leerbildprüfung zugunsten der Nutzeraufnahme beendet.")
        if self._recapture is not None and request_id == self._recapture["request_id"]:
            self._reference_event(request_id, self._recapture["binding"], "checking", "Leerbildaufnahme läuft bereits.")
            return
        reason = None
        if self._recapture is not None:
            reason = "Leerbildaufnahme läuft bereits."
        elif request_id in self._recapture_seen:
            reason = "Anfrage wurde bereits verarbeitet; keine erneute Übernahme."
        elif message.get("confirmed") is not True:
            reason = "Ausdrückliche Bestätigung des leeren Boards erforderlich."
        elif type(binding) is not int or binding != self._binding or binding == 0:
            reason = "Spielbindung veraltet; Leerbild abgebrochen."
        elif (self._machine is None or self._capture_broken
              or (self._untrusted and self._reference_confirmed)):
            # P1.2a: Unbestätigt hebt kein LEER die Ausfallsperre auf; die Bestätigung selbst prüft drei frische
            # Kameras und Ruhe. Sonst bliebe nach einem Aussetzer beim Start nur „Weiter“ als Ausweg.
            reason = "Live-Erkennung nicht bereit; Leerbild abgebrochen."
        elif self._capture is None:
            reason = "Capture-Archiv nicht aktiviert; Leerbild kann nicht sicher gesichert werden."
        elif self._thread_hung(self._recapture_mask_thread):
            # Jünger: Die neue Maske entsteht parallel; der alte Thread veröffentlicht nur für seinen Versuch.
            reason = RECAPTURE_THREAD_HANG_TEXT.format(what="Vorherige Bewegungsmaske wird noch aufgebaut")
        elif self._settle_since is None or self._clock() - self._settle_since < REFERENCE_SETTLE_S:
            reason = (f"Kameras regeln noch ein; Leerbild frühestens {REFERENCE_SETTLE_S:g} s nach dem "
                      "Kamerastart übernehmen.")
        self._recapture_seen.add(request_id)
        if reason is not None:
            self._reference_event(request_id, binding, "failed", reason)
            return
        try:
            check = ReferenceRecapture(self._machine, self._source_metadata(), self._clock(),
                                       base_calibrations=self._calibrations)
        except CaptureError as exc:
            self._capture_failed(exc, reference_result={
                "type": "reference_recapture", "request_id": request_id, "binding": binding,
                "state": "failed", "at": self._clock(), "message": f"Leerbild nicht übernommen: {exc}"})
            return
        except Exception as exc:  # invalid metadata/codecs must remain a control-operation failure
            self._reference_event(request_id, binding, "failed", str(exc))
            return
        if self._stop.is_set() or self._shutting_down.is_set():
            return
        pending = self._recapture = {"request_id": request_id, "binding": binding, "check": check,
                                     "automatic": automatic}
        if automatic and message.get("trigger") == RESIDUE_TRIGGER:
            pending["trigger"] = RESIDUE_TRIGGER  # H1: Anlass für die Bridge (Entnahme statt Neustart)
        self._capture.journal("input", {**message, "context": self._context})
        self._prepare_recapture_masks(pending)

    def _prepare_recapture_masks(self, pending):
        check = pending["check"]
        check.preparing_masks = True

        def build():
            error = None
            try:
                check.motion.prepare()
            except Exception as exc:
                error = exc
            # Publish only to this still-active request, in order with any
            # candidate event. All expensive geometry above runs off-lock.
            with self._lock:
                if self._recapture is not pending or self._stop.is_set() or self._shutting_down.is_set():
                    return
                try:
                    self._recapture_timeout()
                    if self._recapture is not pending:
                        return
                    if error is not None:
                        self._end_recapture("failed", f"Bewegungsmaske konnte nicht vorbereitet werden: {error}")
                        return
                    self._reference_event(pending["request_id"], pending["binding"], "checking",
                                          "Prüfe drei frische Kameras, Ruhe und Lagekompensation.")
                    check.preparing_masks = False
                except Exception as exc:
                    self._control_failed(exc)

        thread = threading.Thread(target=build, name="live-recapture-mask", daemon=True)
        thread.started_monotonic = time.monotonic()
        thread.start()
        self._recapture_mask_thread = thread

    def _end_recapture(self, state, message, **extra):
        pending = self._recapture
        if pending is None:
            return
        if pending.get("automatic"):
            escalate = False
            if state == "failed" and not message.startswith(_NEUTRAL_RECAPTURE_ENDS):
                self._reference_cause, self._reference_text = _auto_reference_cause(
                    message, pending.get("objects") or ())
                if pending.get("trigger") and self._reference_cause == "objekt":
                    self._residue_hint = self._reference_text  # H1: Objekt sichtbar melden
                # K1b: Bewegung/Licht heißt, das Bild ändert sich gerade (z. B. Darts werden gezogen): kurz bleiben.
                escalate = self._reference_cause != "licht"
            if escalate:
                stage = min(self._auto_reference_failures, len(AUTO_REFERENCE_BACKOFF_S) - 1)
                self._auto_reference_failures += 1
            else:
                stage = self._auto_reference_failures = 0
            self._auto_reference_at = self._clock() + AUTO_REFERENCE_BACKOFF_S[stage]
            self._auto_reference_watch = None
        try:
            if state == "failed":
                message += " Laufenden Durchgang bei Bedarf manuell bestätigen."
            event = {"type": "reference_recapture", "request_id": pending["request_id"],
                     "binding": pending["binding"], "state": state, "message": message,
                     "at": self._clock(), "measurements": pending["check"].measurements, **extra}
            if pending.get("trigger"):
                event["trigger"] = pending["trigger"]
            self._note(f"Leerbild {state}: {message}")
            try:
                self._emit(event)
            except CaptureError as exc:
                raise _ReferenceOutputError(exc, event) from exc
        finally:
            if self._recapture is pending:
                self._recapture = None

    def _recapture_timeout(self):
        pending = self._recapture
        if pending and time.monotonic() - pending["check"].started >= ReferenceRecapture.TIMEOUT_S:
            if "archive" in pending:
                message = "Zeitüberschreitung nach Archivierung. Kein frischer Bildsatz zur abschließenden Leerbildprüfung."
            elif "candidate" in pending:
                message = "Zeitüberschreitung während Objektprüfung. Leerbild abgebrochen."
            elif pending["check"].cumulative_blocked:
                message = "Zeitüberschreitung: Board/Licht verändert sich während der Aufnahme – vom Board wegtreten."
            else:
                message = "Zeitüberschreitung: Bewegung oder keine frischen Bilder aller Kameras; mindestens 1 s Ruhe erforderlich."
            self._end_recapture("failed", message)

    def _start_object_veto(self, frames: dict) -> Future[object_veto.ObjectVetoResult]:
        for cid in self._calibrations:
            if cid not in self._veto_contexts:
                detail = self._veto_context_errors.get(cid, "Prüfkontext fehlt")
                raise RecaptureRejected(f"Objektprüfung nicht möglich (Kamera {cid}: {detail}).")
        if self._previous_veto_running():
            raise RecaptureRejected("Vorherige Objektprüfung läuft noch – bitte gleich erneut versuchen.")
        contexts = self._veto_contexts
        result = Future()

        def evaluate():
            try:
                result.set_result(object_veto.evaluate_object_veto(frames, contexts))
            except Exception as exc:
                result.set_exception(exc)

        thread = threading.Thread(target=evaluate, name="live-object-veto", daemon=True)
        thread.started_monotonic = time.monotonic()
        thread.start()
        self._veto_thread = thread
        return result

    def _previous_veto_running(self) -> bool:
        """K1b: Nie zwei Objektprüfungen gleichzeitig. Die eines beendeten Versuchs (automatisch oder Nutzer) wird
        kurz abgewartet; erst ein hängender Thread lehnt mit Neustarthinweis ab."""
        if self._thread_hung(self._veto_thread):
            raise RecaptureRejected(RECAPTURE_THREAD_HANG_TEXT.format(what="Vorherige Objektprüfung läuft noch"))
        return self._veto_thread is not None and self._veto_thread.is_alive()

    def _object_veto_rejection(self, result: object_veto.ObjectVetoResult) -> str | None:
        # Fail closed even if an incomplete result would otherwise say ok.
        missing = self._calibrations.keys() - result.cameras.keys()
        if result.decision == "ok" and not missing and not result.vetoed_cameras:
            return None
        rejected = [result.cameras[cid] for cid in result.vetoed_cameras]
        objects = [camera.camera_id for camera in rejected if camera.reason == "objekt_im_board"]
        if objects:
            return f"Objekt im Board erkannt (Kamera {', '.join(objects)}): Darts/Hand entfernen und erneut aufnehmen."
        details = [f"Kamera {camera.camera_id}: {camera.detail or camera.reason}" for camera in rejected]
        details.extend(f"Kamera {cid}: Prüfergebnis fehlt" for cid in sorted(missing))
        return f"Objektprüfung nicht möglich ({'; '.join(details) or 'ungültiges Prüfergebnis'})."

    @staticmethod
    def _recapture_motion_message(check, stage, counts, first=None):
        cameras = {}
        for cid in check.probe._calibrations:
            measured = counts.get(cid)
            if measured is None or not measured.comparable:
                cameras[cid] = {"changed_px": None, "roi_px": None, "structured_outside_px": None}
            else:
                cameras[cid] = {"changed_px": measured.changed_px, "roi_px": measured.roi_px,
                                "structured_outside_px": measured.structured_outside_px}
        check.measurements = {**check.measurements, "motion": {"stage": stage, "cameras": cameras}}
        if first is not None:
            check.measurements["motion"]["first_quiet_changed_px"] = {
                cid: measured.changed_px if measured.comparable else None for cid, measured in first.items()
            }
        message = "Board während Leerbildaufnahme verändert. Bitte erneut aufnehmen."
        if counts and all(m.comparable and m.changed_px >= RECAPTURE_LIGHT_CHANGED_FRACTION * m.roi_px
                          for m in counts.values()):
            message += RECAPTURE_LIGHT_HINT
        return message

    def _recapture_step(self, frames, at):
        self._recapture_timeout()
        pending = self._recapture
        if pending is None:
            return
        check = pending["check"]
        try:
            metadata = self._source_metadata()
            prepared = pending.get("candidate")
            if "archive" in pending:
                stamps = check.observe_freshness(metadata, at, processing_s=pending["processing_s"])
                oldest_source_t = min(stamp for _, stamp in stamps.values())
                self._install_recapture(pending, prepared, frames, at, oldest_source_t)
                return
            if prepared is None:
                if not check.feed(frames, metadata, at):
                    return
                if self._previous_veto_running():
                    return  # K1b: Ruhe weiter prüfen; Kandidat erst, wenn die Prüfung des Vorversuchs endet
                # Use one snapshot for the candidate, object veto and original images in the archive.
                snapshot = check.current
                candidate_frames = snapshot.images
                candidate, compensation, drift = self._prepare_machine(candidate_frames)
                # Prime the new machine so its confirmed LEER can also be repeated after Weiter.
                for quiet_at in check.quiet_times:
                    candidate.feed(candidate_frames, quiet_at)
                if not candidate.confirmed_empty:
                    raise RecaptureRejected("Keine bestätigte Ruhe über mindestens 1 s.")
                with self._rebind_lock:
                    if self._pending_rebinds:
                        raise RecaptureRejected("Spielbindung geändert; Leerbild abgebrochen.")
                if self._stop.is_set() or self._shutting_down.is_set():
                    return
                prepared = _ReferenceCandidate(candidate, compensation, drift, snapshot, at, metadata,
                                               self._start_object_veto(candidate_frames))
                pending["candidate"] = prepared
                self._reference_event(pending["request_id"], pending["binding"], "checking", "Objektprüfung läuft")
                pending["processing_s"] = max(0.0, self._clock() - at)
            else:
                check.observe_freshness(metadata, at, processing_s=pending.pop("processing_s", 0.0))
                snapshot = MotionFrameSet(frames)
                counts, first = check.motion_comparisons(check.current, snapshot)
                if check.motion.moving_cameras(counts) or check.motion.moving_cameras(first):
                    raise RecaptureRejected(self._recapture_motion_message(check, "during_object_veto", counts, first))
                check.current = snapshot
            if not prepared.veto.done():
                return
            try:
                veto = prepared.veto.result()
            except Exception as exc:
                raise RecaptureRejected(f"Objektprüfung nicht möglich ({exc}).") from exc
            with self._rebind_lock:
                if self._pending_rebinds:
                    raise RecaptureRejected("Spielbindung geändert; Leerbild abgebrochen.")
            if self._stop.is_set() or self._shutting_down.is_set():
                return
            self._recapture_timeout()
            if self._recapture is not pending:
                return
            veto_measurements = dataclasses.asdict(veto)
            pending["objects"] = [cid for cid in veto.vetoed_cameras
                                  if getattr(veto.cameras.get(cid), "reason", None) == "objekt_im_board"]
            rejection = self._object_veto_rejection(veto)
            if rejection is not None and any(camera.insufficient_drift_evidence for camera in veto.cameras.values()):
                rejection += RECAPTURE_LIGHT_HINT
            if rejection is None and not prepared.machine.refresh_confirmed_empty(frames, at):
                counts = check.motion.measure(prepared.frames, snapshot)
                rejection = "Leerbild nicht übernommen: " + self._recapture_motion_message(check, "before_archive", counts)
            if rejection is not None:
                self._end_recapture("failed", rejection,
                                    measurements={**check.measurements, "object_veto": veto_measurements})
                return
            self._archive_recapture(pending, prepared, at, veto_measurements)
        except CaptureError as exc:
            self._capture_failed(exc)  # includes rejection; old complete state remains installed
            return
        except Exception as exc:  # preparation never mutates the installed machine
            hint = RECAPTURE_LIGHT_HINT if isinstance(exc, InsufficientDriftEvidence) else ""
            self._end_recapture("failed", f"Leerbild nicht übernommen: {exc}{hint}")
            return

    def _archive_recapture(self, pending, prepared, received_at, veto_measurements):
        check = pending["check"]
        candidate, compensation = prepared.machine, prepared.compensation
        at, metadata = prepared.at, prepared.metadata
        self._seq += 1
        ref = self._capture.publish(
            binding=self._binding, seq=self._seq, before=self._machine._empty, after=prepared.frames.images,
            detection={"kind": "reference_recapture", "request_id": pending["request_id"],
                       "previous_reference": self._active_reference,
                       "measurements": check.measurements, "object_veto": veto_measurements},
            context=dict(self._context), before_at=self._reference_at, after_at=at,
            before_metadata=self._reference_metadata, after_metadata=metadata,
            cameras=self._camera_status(), compensation=compensation,
            cancelled=self._shutting_down.is_set, worker_clock=self._clock)
        if self._stop.is_set() or self._shutting_down.is_set():
            return
        success = {"type": "reference_recapture", "request_id": pending["request_id"],
                   "binding": pending["binding"], "state": "succeeded", "at": at,
                   "message": "Leerbild übernommen und gesichert. Vorhandene Treffer bleiben offen; mit Weiter bestätigen.",
                   "measurements": check.measurements, "capture_ref": ref}
        if pending.get("trigger"):
            success["trigger"] = pending["trigger"]
        board_seq = self._seq + 1
        board = {"type": "board", "seq": board_seq, "binding": self._binding,
                 "board": "LEER", "evidence": "leerbild_neu", "debug": json_value(candidate.board_debug)}
        # Complete blocking I/O before reading the frame that will authorize LEER.
        lines = []
        with self._out_lock:
            for message in (success, board):
                lines.append(json.dumps(message, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n")
                self._capture.journal("prepared_output", message)
        if not self._recapture_cameras_unchanged(check):
            return
        with self._rebind_lock:
            if not self._recapture_install_allowed(check):
                return
        calibration_text = f"3 Kameras, Drift höchstens {prepared.drift:.1f} px"
        replacement = (candidate, compensation, calibration_text, at, metadata, at, metadata,
                       ref, candidate.reference_version, None, False, board_seq, self._binding)
        pending["archive"] = (replacement, success, lines)
        pending["processing_s"] = max(0.0, self._clock() - received_at)

    def _recapture_cameras_unchanged(self, check):
        if self._stop.is_set() or self._shutting_down.is_set():
            return False
        metadata = self._source_metadata()
        cameras = self._camera_status()
        if any(cameras.get(cid, {}).get("status") not in ("OK", "FRISCH") for cid in self._calibrations):
            self._end_recapture("failed", "Kamera während Archivierung nicht mehr frisch. Leerbild abgebrochen.")
            self._lose(self._clock())
            self._status(False, self._missing_reason())
            return False
        check.ensure_unchanged(metadata)
        return True

    def _recapture_install_allowed(self, check):
        """Validate the exchange while holding _rebind_lock, after all callbacks."""
        if self._stop.is_set() or self._shutting_down.is_set():
            return False
        if self._pending_rebinds:
            raise RecaptureRejected("Spielbindung während Archivierung geändert. Leerbild abgebrochen.")
        if self._capture_broken:
            raise RecaptureRejected("Capture vor dem Austausch ausgefallen. Leerbild abgebrochen.")
        if time.monotonic() - check.started >= ReferenceRecapture.TIMEOUT_S:
            raise RecaptureRejected("Zeitüberschreitung während Archivierung. Leerbild abgebrochen.")
        return True

    def _install_recapture(self, pending, prepared, frames, at, oldest_source_t):
        check = pending["check"]
        counts, first = check.motion_comparisons(prepared.frames, MotionFrameSet(frames))
        if (not prepared.machine.refresh_confirmed_empty(frames, at) or check.motion.moving_cameras(counts)
                or check.motion.moving_cameras(first)):
            raise RecaptureRejected(self._recapture_motion_message(check, "before_install", counts, first))
        replacement, success, lines = pending["archive"]
        if not self._recapture_cameras_unchanged(check):
            return
        with self._rebind_lock:
            # E-83: The archive stage records the all-camera veto and completes
            # the journal before _loop reads this set. _lock keeps that set and
            # its checked camera metadata paired through the final decision.
            age = self._clock() - oldest_source_t  # E-84: age of the actual camera images
            if age > prepared.machine._config.max_frame_gap_s:
                raise RecaptureRejected(f"Bildsatz zu alt ({age:.2f} s). Bitte erneut aufnehmen.")
            if not self._recapture_install_allowed(check):
                return
            # Readers hold _lock. The rebind announcement is excluded as well.
            (self._machine, self._compensation, self._calibration_text,
             self._base_at, self._base_metadata, self._reference_at,
             self._reference_metadata, self._active_reference,
             self._reference_version, self._recapture, self._board_had_darts, self._seq, self._leer_binding) = replacement
            self._ambiguity_episode = False
            self._reference_confirmed, self._untrusted, self._confirm_hint_binding = True, False, None
            self._residue_since = self._residue_watch = self._residue_hint = None

        # A delivery failure cannot turn an installed reference into a rejection.
        try:
            self._write_reference_result(lines)
        except Exception as exc:
            self._capture_failed(CaptureError(f"Leerbild bereits übernommen; Abschlussausgabe fehlgeschlagen: {exc}"),
                                 reference_result=success)

    def _write_reference_result(self, lines: list[str]) -> None:
        with self._out_lock:
            self._enqueue_output(lines)

    def _track_base(self, at: float, metadata: dict, previous: dict | None = None) -> None:
        # DetectionMachine keeps full-resolution originals in _base; copying the
        # mapping before feed preserves the actual comparison input when it rebases.
        base = getattr(self._machine, "_base", {})
        if previous is None or any(base.get(cid) is not previous.get(cid) for cid in base):
            self._base_at, self._base_metadata = at, metadata

    def _track_reference(self, at: float, metadata: dict) -> None:
        version = getattr(self._machine, "reference_version", 0)
        if version != self._reference_version:
            self._reference_at, self._reference_metadata, self._reference_version = at, metadata, version

    def _resend_leer(self) -> None:
        """Bestätigtes, seitdem ungestörtes LEER einmal je Bindung wiederholen.

        P1.2a: Solange die Leer-Referenz unbestätigt ist, stattdessen einmal je Marke den Hinweis
        `board UNBEKANNT`/`leerbild_bestaetigen`. Die frühere Erstbindungsausnahme entfällt: Bestätigt ist die
        Referenz nur durch den Nutzer, also wird ein ungestörtes LEER unter jeder neuen Marke gemeldet.
        """
        machine = self._machine
        if machine is None:
            return
        if not self._reference_confirmed:
            if self._binding != 0 and self._confirm_hint_binding != self._binding:
                self._seq += 1
                self._emit({"type": "board", "seq": self._seq, "binding": self._binding,
                            "board": BoardObservation.UNBEKANNT.name, "evidence": CONFIRM_EVIDENCE})
                self._confirm_hint_binding = self._binding
            return
        if not machine.confirmed_empty:
            return
        self._untrusted = False
        if self._binding != 0 and self._leer_binding != self._binding:
            self._seq += 1
            message = {"type": "board", "seq": self._seq, "binding": self._binding,
                       "board": BoardObservation.LEER.name, "evidence": "referenz_bestaetigt"}
            debug = machine.empty_debug()
            if debug is not None:
                message["debug"] = json_value(debug)
            self._emit(message)
            self._leer_binding = self._binding

    def _missing_reason(self) -> str:
        bad = {name: info["status"] for name, info in self._camera_status().items() if info["status"] != "OK"
               and info["status"] != "FRISCH"}
        detail = ", ".join(f"{name}: {state}" for name, state in sorted(bad.items()))
        return "Bildsatz unvollständig" + (f" ({detail})" if detail else "")

    def _prepare_machine(self, frames: dict):
        """Build all three compensated calibrations and the machine before installation."""
        used = {}
        compensation = {}
        drift = 0.0
        for cid, base in self._calibrations.items():
            try:
                session = compensate(base, self._references[cid], frames[cid])
            except ExcessiveDrift as exc:
                if self._calibration is not None:
                    self._calibration["drift_reason"] = f"{cid} · {exc}"
                raise
            used[cid] = dataclasses.replace(base, homography=session.homography)
            compensation[cid] = {"drift_px": float(session.drift_px),
                                 "homography": session.homography.tolist()}
            drift = max(drift, float(session.drift_px))
        if self._calibration is not None:
            self._calibration.pop("drift_reason", None)
        machine = DetectionMachine(used)
        machine.set_empty_reference({cid: frames[cid] for cid in used})
        return machine, compensation, drift

    def _arm(self, frames: dict, at: float) -> None:
        """Drift prüfen und den Automaten mit unbestätigter Leer-Referenz aufbauen."""
        try:
            machine, compensation, drift = self._prepare_machine(frames)
            metadata = self._source_metadata()
        except Exception as exc:  # noqa: BLE001 - CalibrationError, cv2.error, ValueError
            self._next_arm = at + RETRY_ARM_S
            self._calibration_text = "Kompensation fehlgeschlagen"
            self._status(False, f"Kompensation fehlgeschlagen: {exc}")
            self._note(f"Kompensation fehlgeschlagen: {exc!r}")
            return
        self._machine = machine
        self._compensation = compensation
        if self._shutting_down.is_set():
            return
        self._track_base(at, metadata)
        self._reference_at, self._reference_metadata = at, metadata
        self._reference_version = getattr(machine, "reference_version", 0)
        self._calibration_text = f"{len(self._calibrations)} Kameras, Drift höchstens {drift:.1f} px"
        self._status(True, "", force=True)

    def _source_failed(self, exc: Exception) -> None:
        with self._lock:
            self._error("quelle", repr(exc))
            self._lose(self._clock())
            self._status(False, "kein Spiel" if self._standby else f"Bildquelle fehlgeschlagen: {exc}", force=True)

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
        try:
            self._end_recapture("failed", "Bildquelle ausgefallen; Leerbild abgebrochen.")
            if self._machine is not None:
                events = self._machine.feed(None, at)
                self._track_reference(at, {})
                self._send_events(events, drop_darts=True)
        finally:
            if self._machine is not None:
                self._untrusted = True
                self._confirm_hint_binding = None  # nach Wiederkehr Hinweis erneut (Bridge verwirft ihn bei Ausfall)


def default_source_factory(calibration_dir: str | Path) -> SourceFactory:
    """Echte Quelle: CameraRig (DSHOW) mit Identitätsprüfung gegen die Referenzen der Kalibrierung (E-03)."""
    def factory(devices: Sequence[int]) -> Any:
        from .cameras.source import IdentifiedRigSource

        class LiveSource(IdentifiedRigSource):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self._identity_evidence = None
                identify = self._identify

                def with_evidence(images, references):
                    result = identify(images, references)
                    self._identity_evidence = result
                    return result

                self._identify = with_evidence

            def frame_metadata(self):
                # _last_stamp and _assignment describe the exact frames returned
                # by frames(), rather than a newer independently sampled rig frame.
                stamps = dict(zip(sorted(self._devices), self._last_stamp or ()))
                generations = self._seen_generations or {}
                evidence = {m.device: json_value(m) for m in self._identity_evidence.matches} \
                    if self._identity_evidence is not None else {}
                return {cid: {"device": device, "source_t": stamps.get(device),
                               "generation": generations.get(device), "identity_method": "bildinhalt",
                               "identity_valid": True, "identity_evidence": evidence.get(device)}
                        for cid, device in self._assignment.items()}

            def preview_frames(self):
                # Für die Vorschau genügen bereits gepufferte Einzelbilder.
                # Gemeinsamer Speicherstand von Bild und bestätigter Gerätegeneration.
                buffered = self._rig.read_consistent()
                return {cid: entry["frame"] for cid, device in self._assignment.items()
                        if (entry := buffered.get(device)) and entry["frame"] is not None
                        and entry["confirmed_generation"] == entry["generation"]}

        return LiveSource(devices, load_references(calibration_dir))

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
    worker = _Worker(args, stdin, stdout, stderr, source_factory, clock, sleep)
    code = worker.run()
    if own_streams and worker.abandoned:
        # Native OpenCV/driver calls cannot be cancelled in Python. This is the
        # camera-owning CLI process, never the embedding app/test process.
        os._exit(code)
    return code


if __name__ == "__main__":
    sys.exit(main())
