"""Bridge zwischen Vision-Worker und `GameSession` (docs/schnittstellen/PK-08-live.md).

Threads: Ein Lese-Thread überwacht den Worker und ruft die Sitzung, je Lauf schreibt ein eigener
Thread nach stdin, damit ein hängender Worker den Spielablauf nie blockiert. `self._lock` schützt nur
den eigenen Zustand und wird nie während Sitzungs- oder Rückrufaufrufen gehalten.
"""

from __future__ import annotations

import codecs
import copy
import json
import logging
import math
import os
import re
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from localdarts.game import BoardState, MatchStatus, ObserveBoard, Outcome, RecordDart, Source, parse_segment
from localdarts.game.commands import BindCalibration
from localdarts.process_metrics import ProcessMetrics

log = logging.getLogger(__name__)

PROTOCOL = 1
_BACKOFF = (1, 2, 5, 10, 30)
_STABLE_SECONDS = 60.0
_REFERENCE_ID_LIMIT = 256
_DETECTOR = "pk05"
_QUALITIES = ("SICHER", "UNSICHER", "KEIN_TREFFER")
_BOARDS = {
    "LEER": BoardState.LEER_VERIFIZIERT,
    "BELEGT": BoardState.BELEGT_VERIFIZIERT,
    "TEILENTNAHME": BoardState.TEILENTNAHME,
    "UNBEKANNT": BoardState.UNBEKANNT,
}
_OUTBOX_SIZE = 8
CAPTURE_SKIPPED_LIMIT = "ambiguity_capture_limit"  # PK-19c: Worker-Zeile `capture_skipped` (additiv)
_STOP_DELIVERY_SECONDS = 1.0
_WORKER_STOP_GRACE_SECONDS = 4.0  # 0.75 s Kamerafreigabe + 3 s Schreibfrist (E-85)
_TERMINATE_SECONDS = 2.0
_TASKKILL_SECONDS = 0.60
_POLL_SECONDS = 0.01
_SNAPSHOT_TIMEOUT = 2.0
_SNAPSHOT_EXPIRED = "Zeitüberschreitung beim Abrufen der Kamerabilder."
_SNAPSHOT_OFFLINE = "Kein Live-Worker verfügbar."
_CALIBRATION_TIMEOUT = 600.0  # Acht Bildsätze im Sekundentakt plus Zeit für den Fit.
_MAX_TEXT = 500
_STDERR_BYTES = 65_536
_COUNTERS = (
    "lines", "forwarded", "duplicates", "rejected", "conflicts", "not_saved", "discarded",
    "ignored_unknown", "protocol_errors", "no_hit", "not_ready", "stale", "restarts",
)


class _ProtocolError(ValueError):
    pass


def default_worker_command(python: str | os.PathLike[str] | None = None) -> list[str]:
    """Standardbefehl: Python aus `vision/.venv` dieses Checkouts, falls keiner angegeben ist."""
    if python is None:
        root = Path(__file__).resolve().parents[4]
        relative = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
        python = root.joinpath("vision", ".venv", *relative)
    return [str(python), "-m", "localdarts_vision.live"]


def _popen(command: list[str]) -> subprocess.Popen:
    options = dict(
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace", bufsize=1, env={**os.environ, "LOCALDARTS_LIVE_MANAGED": "1"},
    )
    if os.name != "nt":
        return subprocess.Popen(command, **options)

    from .windows_job import CREATE_SUSPENDED, WindowsWorkerJob, resume_process

    job = None
    proc = None
    try:
        # Assign before the venv redirector can create the real worker. The console only
        # signals the server, so the worker receives its JSONL stop even on CTRL_BREAK.
        proc = subprocess.Popen(
            command,
            creationflags=subprocess.CREATE_NO_WINDOW | CREATE_SUSPENDED, **options,
        )
        try:
            job = WindowsWorkerJob()
            job.attach_and_resume(proc)
        except OSError as exc:
            if job is not None:
                job.close()
            log.warning("Live-Worker startet ohne Job-Objekt (%s). Beenden per taskkill. Enkel können verbleiben.", exc)
            proc._localdarts_job_failed = True
            resume_process(proc)
        else:
            proc._localdarts_job = job
        return proc
    except BaseException:
        if job is not None:
            job.close()
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                stream.close()
        raise


def _kill_without_job(proc, timeout: float = _TASKKILL_SECONDS) -> None:
    if proc.poll() is not None:
        return
    taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
    try:
        result = subprocess.run(
            [str(taskkill), "/T", "/F", "/PID", str(proc.pid)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout,
        )
        if result.returncode == 0:
            return
    except (OSError, subprocess.TimeoutExpired):
        pass
    if proc.poll() is None:
        proc.kill()


def _close_worker_tree(proc, taskkill_timeout: float = _TASKKILL_SECONDS) -> bool:
    if job := getattr(proc, "_localdarts_job", None):
        job.close()
        return True
    if getattr(proc, "_localdarts_job_failed", False):
        _kill_without_job(proc, taskkill_timeout)
        return True
    return False


def _sequence(message: dict) -> int:
    seq = message.get("seq")
    if type(seq) is not int or seq < 1:
        raise _ProtocolError("seq")
    return seq


def _millimetres(message: dict, key: str) -> float:
    value = message.get(key)
    if type(value) not in (int, float) or not math.isfinite(value):
        raise _ProtocolError(key)
    return float(value)


def _text(message: dict, key: str) -> str:
    value = message.get(key, "")
    if not isinstance(value, str):
        raise _ProtocolError(key)
    return value[:_MAX_TEXT]


def _worker_metrics(raw: dict) -> dict:
    metrics = {}
    for key in ("cpu_percent", "rss_mb"):
        value = raw.get(key)
        metrics[key] = value if type(value) in (int, float) and 0 <= value < math.inf else None
    cameras = raw.get("cameras")
    metrics["cameras"] = {}
    if isinstance(cameras, dict):
        for camera, info in cameras.items():
            count = info.get("dropouts") if isinstance(info, dict) else None
            metrics["cameras"][camera] = {"dropouts": count if type(count) is int and count >= 0 else None}
    return metrics


# E-78: one visible text for every protected (manual-only) visit.
_VISIT_GUARD_NOTICE = ("Automatik für diesen Durchgang pausiert: Treffer bleiben erhalten. "
                       "Weitere Darts manuell eintragen, dann „Nächster Spieler · manuell bestätigen“.")
# K1 (E-136): automatische Leerbildversuche des Workers; unbestätigte Referenz im geschützten Durchgang.
_AUTO_REFERENCE_PREFIX = "auto-"
# HW3-N H1: automatischer Versuch nach Entnahme bei bestätigter Referenz (Restabdruck); kein Neustartfall.
_RESIDUE_TRIGGER = "entnahme"
_RESTART_HINT = "Erkennung neu gestartet – bitte Darts ziehen; bisherige Darts bleiben gezählt."


def _worker_reference(message: dict) -> dict | None:
    """K1: Zustand der Leer-Referenz aus einer status-Zeile (fehlt bei älteren Workern)."""
    reference = message.get("reference")
    if reference is None:
        return None
    if not isinstance(reference, dict) or not isinstance(reference.get("confirmed"), bool):
        raise _ProtocolError("status.reference")
    if reference["confirmed"]:
        if reference.get("message") is not None:  # H1: Hinweis nach Objektveto trotz bestätigter Referenz
            return {"confirmed": True, "cause": _text(reference, "cause"), "message": _text(reference, "message")}
        return {"confirmed": True}
    return {"confirmed": False, "cause": _text(reference, "cause"), "message": _text(reference, "message")}


class _Run:
    """Ein Worker-Lauf: Prozess, Ausgangspuffer und Zustand der Zeilen."""

    def __init__(self, number: int, proc, match_id: str | None) -> None:
        self.number = number
        self.proc = proc
        self.match_id = match_id  # Letzte Spielbindung, auch im Standby.
        self.seen: set[int] = set()
        self.max_seq = 0
        self.ready = False
        self.ready_since: float | None = None
        self.stable = False
        self.blocked = False
        self.source_start_failed = False
        self.calibration_match: str | None = None
        self.calibration_dir: str | None = None
        self.calibration_refresh_needed = False
        self.retiring = False
        self.standby = False
        self.mode_binding = 0
        self.wait_for_empty = False
        self.sent_visit: str | None = None
        self.capture_mode: str | None = None
        self.binding = 0
        self.revision: int | None = None
        self.lost = 0
        self.stop_written = threading.Event()
        self.stderr_thread: threading.Thread | None = None
        self._outbox: deque[dict] = deque(maxlen=_OUTBOX_SIZE)
        self._snapshot_to_send: str | None = None
        self._changed = threading.Condition()
        self._closed = False
        self._stop_posted = False
        threading.Thread(target=self._write, name=f"live-write-{number}", daemon=True).start()

    def post(self, message: dict) -> None:
        """Blockiert nie."""
        with self._changed:
            if not self._closed and not self._stop_posted:
                if message["type"] in ("rearm", "standby"):
                    self._outbox.clear()
                elif message["type"] == "reset_visit":
                    # Ein Durchgangswechsel verdrängt ältere Durchgangsaufträge,
                    # aber keinen noch ausstehenden Automatenneubau.
                    self._outbox = deque(
                        (m for m in self._outbox if m["type"] == "rearm"), maxlen=_OUTBOX_SIZE)
                elif message["type"] == "bind":
                    # Eine neue Marke darf einen noch ausstehenden Automatenreset nicht verdrängen.
                    self._outbox = deque(
                        (m for m in self._outbox if m["type"] != "bind"), maxlen=_OUTBOX_SIZE)
                self._outbox.append(message)
                self._changed.notify()

    def post_snapshot(self, request_id: str) -> None:
        with self._changed:
            if not self._closed and not self._stop_posted:
                self._snapshot_to_send = request_id
                self._changed.notify()

    def post_stop(self) -> None:
        with self._changed:
            if self._stop_posted:
                return
            self._stop_posted = True
            self._outbox.clear()
            self._snapshot_to_send = None
            self._outbox.append({"type": "stop"})
            self._changed.notify()

    def close(self) -> None:
        with self._changed:
            self._closed = True
            self._snapshot_to_send = None
            self._changed.notify()

    def _next(self) -> dict | None:
        with self._changed:
            while not self._outbox and self._snapshot_to_send is None and not self._closed:
                self._changed.wait()
            if self._outbox:
                return self._outbox.popleft()
            if self._snapshot_to_send is not None:
                request_id, self._snapshot_to_send = self._snapshot_to_send, None
                return {"type": "snapshot", "request_id": request_id}
            return None

    def _write(self) -> None:
        stdin = self.proc.stdin
        try:
            while (message := self._next()) is not None:
                stdin.write(json.dumps(message) + "\n")
                stdin.flush()
                if message["type"] == "stop":
                    break
        except (OSError, ValueError):
            pass  # Worker weg: Das Ende meldet der Lese-Thread.
        finally:
            self.stop_written.set()
            try:
                stdin.close()
            except (OSError, ValueError):
                pass

    def note_ready(self, ready: bool) -> None:
        now = time.monotonic()
        if self.ready_since is not None and now - self.ready_since >= _STABLE_SECONDS:
            self.stable = True
        self.ready = ready
        if not ready:
            self.ready_since = None
        elif self.ready_since is None:
            self.ready_since = now


def _await_exit(proc, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while proc.poll() is None:
        if time.monotonic() >= end:
            return False
        time.sleep(_POLL_SECONDS)
    return True


def _shut_down(run: _Run, grace: float, deadline: float | None = None) -> None:
    """`stop`, Frist, dann hart beenden: Es bleibt kein Prozess zurück."""
    proc = run.proc
    run.post_stop()

    def remaining(timeout: float) -> float:
        return timeout if deadline is None else max(0, min(timeout, deadline - time.monotonic()))

    run.stop_written.wait(remaining(_STOP_DELIVERY_SECONDS))
    try:
        if deadline is not None and getattr(proc, "_localdarts_job_failed", False):
            grace = min(grace, max(0, deadline - time.monotonic() - _TASKKILL_SECONDS))
        exited = _await_exit(proc, remaining(grace))
        if not exited:
            log.warning("Stoppfrist für Live-Worker erreicht; Prozessbaum wird beendet.")
        if _close_worker_tree(proc, remaining(_TASKKILL_SECONDS)):
            _await_exit(proc, remaining(_TERMINATE_SECONDS))
            return
        if exited:
            return
        proc.terminate()
        if not _await_exit(proc, remaining(_TERMINATE_SECONDS)):
            proc.kill()
            proc.wait(remaining(_TERMINATE_SECONDS))
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("Worker ließ sich nicht beenden: %s", exc)


@dataclass
class _Snapshot:
    run: _Run
    request_id: str
    deadline: float
    response: Future[dict] = field(default_factory=Future)


@dataclass
class _CalibrationRequest:
    reply_type: str
    timer: threading.Timer
    previous_dir: str | None


class LiveBridge:
    def __init__(
        self,
        command: list[str] | None,
        session_lookup: Callable,
        clock: Callable[[], float],
        spawn: Callable | None = None,
        on_change: Callable[[str, str | None], None] | None = None,
        wait: Callable[[float, threading.Event], bool] | None = None,
        boot_id: str | None = None,
        on_capture: Callable[[str, str, dict], None] | None = None,
        capture_mode: Callable[[str, str, str | None], str] | None = None,
    ) -> None:
        self._command = list(command) if command else None  # None: abgeschaltet
        self._boot_id = uuid4().hex if boot_id is None else boot_id
        self._lookup = session_lookup
        self._clock = clock
        self._spawn = spawn or _popen
        self._on_change = on_change or (lambda _kind, _match_id: None)
        self._on_capture = on_capture  # PK-19a: (match_id, command_id, capture_ref) nach angenommenem Kommando
        self._capture_mode = capture_mode or (lambda _match_id, _visit_id, _previous: "on")
        self._wait = wait or (lambda seconds, stopped: stopped.wait(seconds))
        self._lock = threading.RLock()
        self._sync_lock = threading.RLock()  # Nach dem Sitzungslock: Bindung und Kommando atomar.
        self._stopped = threading.Event()
        self._thread: threading.Thread | None = None
        self._grace = _WORKER_STOP_GRACE_SECONDS
        self._stop_deadline: float | None = None
        self._run: _Run | None = None
        self._finishing_run: _Run | None = None
        self._run_number = 0
        self._attached: str | None = None
        self._standby = False  # explizites detach gilt auch für einen Ersatzprozess
        self._automation = "aktiv"
        self._counters = dict.fromkeys(_COUNTERS, 0)
        self._reason = ""
        self._cameras: dict = {}
        self._metrics: dict | None = None
        self._server_sampler = ProcessMetrics()
        self._server_metrics: dict = {}
        self._calibration = ""
        self._calibration_job: dict | None = None
        self._calibration_request: _CalibrationRequest | None = None
        self._last_successful_fit_dir: str | None = None
        self._previous_calibration_dir: str | None = None
        self._notice: str | None = None
        self._stderr = ""
        self._last_detection: dict | None = None
        self._reference_recapture: dict | None = None
        self._reference_ids: dict[str, None] = {}  # FIFO, survives worker restarts
        self._reference_number = 0
        self._reference_timer: threading.Timer | None = None
        self._snapshot: _Snapshot | None = None
        self._board_evidence: str | None = None
        self._worker_reference: dict | None = None  # K1: letzter Referenzzustand des laufenden Workers
        # match -> visit, independent of worker runs. E-78: that visit is manual only.
        self._reference_visit_guards: dict[str, str] = {}

    # ------------------------------------------------------------ öffentlich

    def status(self) -> dict:
        with self._lock:
            run = self._run
            sample = self._server_sampler.sample(time.monotonic())
            if sample is not None:
                self._server_metrics = sample
            return {
                "enabled": self._command is not None,
                "running": run is not None,
                "ready": run is not None and run.ready,
                "standby": self._command is not None and self._attached is None,
                "reason": self._reason,
                "cameras": dict(self._cameras),
                "metrics": copy.deepcopy(self._metrics),
                "server_metrics": dict(self._server_metrics),
                "calibration": copy.deepcopy(self._calibration),
                "calibration_job": copy.deepcopy(self._calibration_job),
                "previous_calibration_dir": self._previous_calibration_dir,
                "attached_match": self._attached,
                "counters": dict(self._counters),
                "run": self._run_number,
                "automation": self._automation,
                "notice": self._notice,
                "stderr": self._stderr,
                "last_detection": copy.deepcopy(self._last_detection),
                "reference_recapture": copy.deepcopy(self._reference_recapture),
                "reference_context_id": self._reference_context_id(run),
                "board_evidence": self._board_evidence,
                "visit_guard": _VISIT_GUARD_NOTICE if self._attached in self._reference_visit_guards else None,
                "reference": copy.deepcopy(self._worker_reference),
                "reference_hint": self._reference_hint(run),
            }

    def _reference_hint(self, run: _Run | None) -> str | None:
        """K1: Klartext, solange die Leer-Referenz unbestätigt ist (unter _lock)."""
        reference = self._worker_reference
        if run is None or not run.ready or self._attached is None or not isinstance(reference, dict):
            return None
        if reference.get("confirmed") is True:
            return reference.get("message") or None  # H1: nur Fehlschläge (Objekt) melden
        if reference.get("confirmed") is not False:
            return None
        message = reference.get("message") or None
        if self._attached in self._reference_visit_guards:
            # Neustart/Fortsetzen mit Darts im Durchgang: Darts ziehen, die Übernahme folgt automatisch.
            return _RESTART_HINT + (f" {message}" if reference.get("cause") == "licht" and message else "")
        return message

    def snapshot(self) -> dict:
        with self._lock:
            run = self._run
            if run is None or self._stopped.is_set():
                return {"available": False, "reason": _SNAPSHOT_OFFLINE}
            now = time.monotonic()
            if self._snapshot is not None and now >= self._snapshot.deadline:
                self._finish_snapshot({"available": False, "reason": _SNAPSHOT_EXPIRED})
            pending = self._snapshot
            if pending is None:
                pending = self._snapshot = _Snapshot(run, uuid4().hex, now + _SNAPSHOT_TIMEOUT)
                run.post_snapshot(pending.request_id)
        try:
            return pending.response.result(timeout=max(0.0, pending.deadline - time.monotonic()))
        except TimeoutError:
            with self._lock:
                if self._snapshot is pending:
                    self._finish_snapshot({"available": False, "reason": _SNAPSHOT_EXPIRED})
            return pending.response.result()

    def _finish_snapshot(self, result: dict) -> None:
        # Aufrufer halten _lock. Kein Bild bleibt im Live-Status oder am Worker-Lauf hängen.
        pending, self._snapshot = self._snapshot, None
        if pending is not None:
            pending.response.set_result(result)

    def calibrate(self) -> dict:
        return self._start_calibration("calibrate", "calibration_result", confirm_board_empty=True)

    def activate_calibration(self, dir: str) -> dict:
        return self._start_calibration("activate_calibration", "calibration_activated", dir=dir)

    def calibration_in_progress(self) -> bool:
        with self._lock:
            return self._calibration_request is not None

    def _start_calibration(self, kind: str, reply_type: str, **fields) -> dict:
        with self._lock:
            if self._attached is not None:
                raise ValueError("Kalibrierung ist nur ohne gebundenes Spiel möglich.")
            if self._calibration_request is not None or self._reference_in_progress():
                raise ValueError("Eine Kalibrierung oder Leerbildaufnahme läuft bereits.")
            if kind == "activate_calibration" and (
                    not fields["dir"] or fields["dir"] not in (self._last_successful_fit_dir,
                                                               self._previous_calibration_dir)):
                raise ValueError("Nur die letzte erfolgreiche Neukalibrierung oder der bisherige Ordner ist freigegeben.")
            run = self._run
            if run is None or run.retiring or self._stopped.is_set():
                raise ValueError("Kein Live-Worker verfügbar.")
            if not run.standby:
                self._set_worker_mode(run, "standby")
            request_id = uuid4().hex
            timer = threading.Timer(_CALIBRATION_TIMEOUT, self._calibration_timeout, args=(request_id,))
            timer.daemon = True
            self._calibration_request = _CalibrationRequest(reply_type, timer, run.calibration_dir)
            self._calibration_job = {"request_id": request_id, "state": "running",
                                     "dir": fields.get("dir"), "ok": None, "cameras": {}, "reason": None}
            calibration = self._calibration if isinstance(self._calibration, dict) else {}
            cameras = calibration.get("cameras")
            self._calibration_job["progress"] = {
                "phase": "activate" if kind == "activate_calibration" else "capture",
                "cameras": sorted(cameras) if isinstance(cameras, dict) else [],
            }
            try:
                timer.start()
                if kind == "activate_calibration":
                    run.calibration_refresh_needed = True
                run.post({"type": kind, "request_id": request_id, **fields})
            except Exception:
                log.exception("Kalibrierauftrag nicht gesendet")
                self._finish_calibration(ok=False, reason="Kalibrierauftrag konnte nicht gesendet werden.")
            result = copy.deepcopy(self._calibration_job)
        self._emit("live", None)
        return result

    def _finish_calibration(self, *, ok: bool, reason: str | None, **fields) -> bool:
        # Aufrufer halten _lock.
        pending, self._calibration_request = self._calibration_request, None
        if pending is None:
            return False
        pending.timer.cancel()
        self._calibration_job.pop("progress", None)
        self._calibration_job = {**self._calibration_job, **fields, "state": "done" if ok else "failed",
                                 "ok": ok, "reason": reason}
        return True

    def _calibration_timeout(self, request_id: str) -> None:
        with self._lock:
            if not self._calibration_job or self._calibration_job["request_id"] != request_id:
                return
            changed = self._finish_calibration(ok=False, reason="Zeitüberschreitung beim Kalibrierauftrag.")
            attached = self._attached
        if changed:
            self._emit("live", attached)

    def reference_recapture(self, match_id: str, *, confirmed: bool, base_revision: int,
                           request_id: str | None = None, reference_context_id: str | None = None) -> dict:
        if request_id is None:
            request_id = uuid4().hex
        if not isinstance(request_id, str) or re.fullmatch(r"[0-9a-f]{32}", request_id) is None:
            raise ValueError("Anfragekennung muss aus 32 kleinen Hex-Zeichen bestehen.")
        session = self._session(match_id)
        delivery_error = None
        if session is None or confirmed is not True or type(base_revision) is not int:
            raise ValueError("Leeres Board ausdrücklich bestätigen und aktuellen Spielstand laden.")
        with getattr(session, "_lock", self._sync_lock), self._sync_lock:
            view = session.state()
            with self._lock:
                run = self._run
                if self._calibration_request is not None:
                    raise ValueError("Ein Kalibrierauftrag läuft bereits.")
                if reference_context_id is None or reference_context_id != self._reference_context_id(run):
                    raise ValueError("Ansicht veraltet – bitte Leerbild erneut bestätigen.")
                if (self._attached != match_id or run is None or run.match_id != match_id
                        or not run.ready or run.retiring or self._stopped.is_set() or self._automation != "aktiv"
                        or view.revision != base_revision or getattr(view.status, "name", "") != "LAEUFT"):
                    raise ValueError("Live-Erkennung nicht bereit oder Spielstand geändert. Bitte neu laden.")
                if request_id in self._reference_ids:
                    raise ValueError("Anfragekennung bereits verwendet.")
                if self._reference_recapture and self._reference_recapture["state"] == "checking":
                    raise ValueError("Leerbildaufnahme läuft bereits.")
                self._sync_binding(run, view)
                self._cancel_reference_timer()
                self._reference_number += 1
                self._reference_ids[request_id] = None
                if len(self._reference_ids) > _REFERENCE_ID_LIMIT:
                    self._reference_ids.pop(next(iter(self._reference_ids)))
                # A fresh binding also isolates replies after an ID leaves the bounded history.
                run.binding += 1
                self._reference_recapture = {"request_id": request_id, "request_number": self._reference_number,
                    "binding": run.binding,
                    "reference_context_id": reference_context_id,
                    "state": "checking", "message": "Leerbildaufnahme angefordert; prüfe drei Kameras.",
                    "run": run.number, "at": self._clock(), "match_id": match_id,
                    "visit_id": view.current_visit_id,
                    "protect_visit": any(d.visit_id == view.current_visit_id and not d.removed for d in view.darts)}
                try:
                    run.post({"type": "bind", "binding": run.binding,
                              "context": self._worker_context(run, run.sent_visit)})
                    run.post({"type": "reference_recapture", "request_id": request_id,
                              "binding": run.binding, "confirmed": True})
                except Exception as exc:
                    delivery_error = exc
                result = copy.deepcopy(self._reference_recapture)
        if delivery_error is not None:
            return self._reference_dispatch_failed(result, delivery_error)
        # Also bounds a lost command or a worker blocked inside frames()/native code.
        try:
            timer = threading.Timer(15.0, self._reference_timeout, args=(result["request_number"],))
            timer.daemon = True
            with self._lock:
                current = self._reference_recapture
                if (current and current["request_number"] == result["request_number"]
                        and current["state"] == "checking" and not self._stopped.is_set()):
                    self._reference_timer = timer
                    timer.start()
                else:
                    timer.cancel()
        except Exception as exc:
            return self._reference_dispatch_failed(result, exc)
        self._emit("live", match_id)
        return result

    def _reference_dispatch_failed(self, request: dict, exc: Exception) -> dict:
        """Delivery/deadline setup may fail after posting: cancel under the same binding rules."""
        request_number = request["request_number"]
        message = f"Leerbild-Steuerauftrag fehlgeschlagen: {exc}. Übernahme unklar; Board prüfen."
        log.warning("%s", message)
        try:
            self._reference_timeout(request_number)
        except Exception as cancel_error:
            log.warning("Leerbild-Abbruch nicht vollständig übermittelt: %s", cancel_error)
        with self._lock:
            current = self._reference_recapture
            if current and current["request_number"] == request_number:
                if current["state"] == "checking":
                    self._cancel_reference(message)
                return copy.deepcopy(self._reference_recapture)
        # A different request may already be current. Never cancel or return its identity.
        return {**request, "state": "failed", "outcome": "unknown", "message": message}

    def _reference_timeout(self, request_number):
        with self._lock:
            current = self._reference_recapture
            if not current or current["request_number"] != request_number or current["state"] != "checking":
                return
            match_id = self._attached
        session = self._session(match_id) if match_id else None
        if session is None:
            self._cancel_reference("Keine Antwort auf Leerbildaufnahme; Live-Worker prüfen.",
                                   request_number=request_number)
            return
        with getattr(session, "_lock", self._sync_lock), self._sync_lock, self._lock:
            current = self._reference_recapture
            if not current or current["request_number"] != request_number or current["state"] != "checking":
                return
            self._cancel_reference("Keine Antwort auf Leerbildaufnahme; Zustand unbekannt. Live-Worker prüfen.")
            latest = self._reference_recapture
            if not latest or latest["request_number"] != request_number:
                return  # A notification may already have started another request.
            run = self._run
            if run is not None and run.number == current["run"] and not run.retiring:
                # Cancel even a control request that is still waiting behind native work.
                # A bind changes no game state and never resets the known darts.
                run.binding += 1
                run.post({"type": "bind", "binding": run.binding,
                          "context": self._worker_context(run, run.sent_visit)})

    def _cancel_reference_timer(self):
        """Called under the bridge lock; cancel() also handles a not-yet-started timer."""
        timer, self._reference_timer = self._reference_timer, None
        if timer is not None:
            timer.cancel()

    def _cancel_reference(self, message, *, request_number=None):
        with self._lock:
            current = self._reference_recapture
            if request_number is not None and (not current or current["request_number"] != request_number):
                return
            self._cancel_reference_timer()
            if not current or current["state"] != "checking":
                return
            # Losing the reply cannot prove whether the worker exchanged the
            # reference. Protect the bound visit until the user resolves it.
            if current.get("protect_visit"):
                self._reference_visit_guards[current["match_id"]] = current["visit_id"]
                message += " Übernahme unklar; vorhandene Treffer bleiben bis „Nächster Spieler · manuell bestätigen“ geschützt."
            self._reference_recapture = {**current, "state": "failed", "message": message, "outcome": "unknown"}
        self._emit("live", self._attached)

    def start(self) -> None:
        with self._lock:
            if self._command is None or self._thread is not None or self._stopped.is_set():
                return
            self._thread = threading.Thread(target=self._supervise, name="live-read", daemon=True)
            self._thread.start()

    def stop(self, grace: float = _WORKER_STOP_GRACE_SECONDS, *, deadline: float | None = None) -> None:
        with self._lock:
            self._grace = grace
            self._stop_deadline = deadline
            self._stopped.set()
            run, thread = self._run or self._finishing_run, self._thread
            self._thread = None
            self._finish_snapshot({"available": False, "reason": _SNAPSHOT_OFFLINE})
            changed = self._finish_calibration(ok=False, reason="Live-Worker wird beendet.")
        if changed:
            self._emit("live", self._attached)
        self._cancel_reference("Live-Bridge beendet; Leerbildaufnahme abgebrochen.")
        if run is not None:
            _shut_down(run, grace, deadline)
        if thread is not None:
            timeout = (grace + _STOP_DELIVERY_SECONDS + 2 * _TERMINATE_SECONDS + 1
                       if deadline is None else max(0, deadline - time.monotonic()))
            thread.join(timeout)
            if thread.is_alive():
                log.error("Stoppfrist erreicht; Lese-Thread der Live-Bridge endet nicht.")

    def kill_worker_without_job(self) -> None:
        # Der CLI-Wächter darf auch bei blockierter Bridge auf den aktuellen Lauf zugreifen.
        run = self._run or self._finishing_run
        if run is not None and getattr(run.proc, "_localdarts_job_failed", False):
            _kill_without_job(run.proc)

    def attach(self, match_id: str) -> bool:
        session = self._session(match_id) if self._command is not None else None
        if session is None:
            return False
        with getattr(session, "_lock", self._sync_lock), self._sync_lock:
            view = session.state()
            if view.status in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN):
                return False
            with self._lock:
                if self._calibration_request is not None:
                    return False
                previous = self._attached
                if previous != match_id:
                    self._cancel_reference("Spielbindung geändert; Leerbildaufnahme abgebrochen.")
                    self._reference_recapture = None
                    self._last_detection = None
                    self._board_evidence = None
                    if self._notice in ("dart_verworfen", "dart_ignoriert", "kein_treffer", "abgelehnt"):
                        self._notice = None
                self._attached = match_id
                self._standby = False
                self._automation = "aktiv"
                if self._notice == "automatik_gestoppt":
                    self._notice = None
                run = self._run
                rearm = run is not None and (run.standby or run.match_id not in (None, match_id))
                if run is not None:
                    run.match_id = match_id
                if rearm:
                    run.sent_visit, run.revision = None, None
                    run.capture_mode = self._capture_mode(match_id, view.current_visit_id, None)
                    if not run.source_start_failed and not run.blocked:
                        self._reason = ""
                    self._set_worker_mode(run, "rearm", context=self._worker_context(run, view.current_visit_id))
                elif self._reason == "kein Spiel" and (run is None or not run.blocked):
                    self._reason = ""
            if run is not None:
                self._sync_binding(run, view)
                if not self._record_calibration(run, match_id, session):
                    self._set_ready(run, False)
                if rearm and view.armed and not self._reference_guarded(match_id, view):
                    self._mark_unknown(match_id, self._command_id(run, f"rearm:{run.mode_binding}"))
            if previous is None:
                self._emit("live_standby_ended", match_id)
            elif previous != match_id:
                self._emit("live", previous)
            self._emit("live", match_id)
        return True

    def detach(self, match_id: str | None = None) -> bool:
        with self._sync_lock, self._lock:
            attached = self._attached
            if match_id is not None and attached not in (None, match_id):
                return False
            self._cancel_reference("Spiel getrennt; Leerbildaufnahme abgebrochen.")
            self._attached = None
            run = self._run
            if self._command is not None:
                self._standby = True
                if run is None or not (run.source_start_failed or run.blocked):
                    self._reason = "kein Spiel"
            self._board_evidence = None
            if run is not None and not run.standby:
                self._set_worker_mode(run, "standby")
        self._emit("live", attached)
        return True

    def notify_changed(self, match_id: str, *, refresh_captures: bool = False) -> None:
        self._sync_visit(match_id, refresh_captures=refresh_captures)

    # ------------------------------------------------------------ Hilfen

    def _count(self, name: str) -> None:
        with self._lock:
            self._counters[name] += 1

    def _emit(self, kind: str, match_id: str | None) -> None:
        try:
            if kind in ("live", "live_standby_ended"):
                # Der Server liest status() und stellt ihn den Abonnenten zu.
                # Dazwischen darf keine jüngere Bindungsmeldung vorbeiziehen.
                with self._lock:
                    self._on_change(kind, match_id)
            else:
                self._on_change(kind, match_id)
        except Exception:
            log.exception("Benachrichtigung fehlgeschlagen")

    def _publish_status(self, **fields) -> None:
        """Übernimmt Statusfelder und sendet `live` bei Änderungen außerhalb der Messwerte."""
        with self._lock:
            if "reference_recapture" in fields:
                reference = fields["reference_recapture"]
                current = self._reference_recapture
                if (not reference or reference["state"] != "checking" or not current
                        or reference["request_number"] != current["request_number"]):
                    self._cancel_reference_timer()
            changed = any(getattr(self, f"_{key}") != value for key, value in fields.items() if key != "metrics")
            for key, value in fields.items():
                setattr(self, f"_{key}", value)
            match_id = self._attached
        if changed:
            self._emit("live", match_id)

    def _session(self, match_id: str):
        try:
            return self._lookup(match_id)
        except Exception:
            log.exception("Sitzung %s nicht lesbar", match_id)
            return None

    def _set_worker_mode(self, run: _Run, kind: str, **fields) -> None:
        run.standby = kind == "standby"
        run.wait_for_empty = kind == "rearm"
        run.note_ready(False)
        run.binding += 1
        run.mode_binding = run.binding
        run.post({"type": kind, "binding": run.binding, **fields})

    def _reference_context_id(self, run: _Run | None) -> str | None:
        if run is None:
            return None
        return f"{self._boot_id}:{run.number}:{run.mode_binding}"

    def _sync_visit(self, match_id: str | None = None, *, refresh_captures: bool = False) -> None:
        with self._lock:
            if match_id is None:
                match_id = self._attached
            if match_id is None or (self._attached != match_id and match_id not in self._reference_visit_guards):
                return
        session = self._session(match_id)
        if session is None:
            return
        with getattr(session, "_lock", self._sync_lock), self._sync_lock:
            with self._lock:
                run = self._run if self._attached == match_id else None
            view = session.state()
            if refresh_captures:
                # Ein zuvor entstandener Revisionswechsel gehört zum normalen Bindungspfad.
                if (run is not None and not run.retiring and run.sent_visit == view.current_visit_id
                        and view.status not in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN)):
                    previous = run.capture_mode
                    run.capture_mode = self._capture_mode(match_id, run.sent_visit, previous)
                    if previous == "off" and run.capture_mode == "forced_by_test_mode":
                        run.post({"type": "captures", "enabled": True})
            elif run is not None and not run.retiring:
                self._sync_binding(run, view)
            else:
                self._reference_guarded(match_id, view)
            ended = view.status in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN)
            if ended:
                with self._lock:
                    ended = self._attached == match_id
            if ended:
                # HW3/H4: ein beendetes/abgebrochenes Spiel gibt die Kameras frei (Standby), damit Kalibrierung
                # ohne „Test beenden“ möglich ist. Korrektur nach Spielende bindet beim Wiederöffnen neu (attach).
                self.detach(match_id)

    def _worker_context(self, run: _Run, visit_id: str | None) -> dict:
        return {"match_id": run.match_id, "visit_id": visit_id, "command_prefix": self._command_id(run, ""),
                "captures": run.capture_mode in ("on", "forced_by_test_mode")}

    def _sync_binding(self, run: _Run, view) -> bool:
        """Unter Sitzungs- und Sync-Lock; eigene Revisionen werden in _forward übernommen."""
        self._reference_guarded(run.match_id, view)
        changed_visit = run.sent_visit != view.current_visit_id
        changed = changed_visit or run.revision != view.revision
        if changed:
            if changed_visit:
                self._publish_status(board_evidence=None)
            self._cancel_reference("Spielbindung geändert; Leerbildaufnahme abgebrochen.")
            if run.sent_visit is None and any(
                    d.visit_id == view.current_visit_id and not d.removed for d in view.darts):
                # P1.4: A newly bound run formed its empty reference without user
                # confirmation (start, crash restart, resume). Its events must not
                # decide a visit that already had darts; same guard as recapture.
                with self._lock:
                    added = self._reference_visit_guards.get(run.match_id) != view.current_visit_id
                    self._reference_visit_guards[run.match_id] = view.current_visit_id
                if added:
                    self._emit("live", run.match_id)
            self._reference_guarded(run.match_id, view)
            run.binding += 1
            run.revision = view.revision
            run.sent_visit = view.current_visit_id
            message = {"type": "reset_visit" if changed_visit else "bind", "binding": run.binding}
            if changed_visit:
                run.capture_mode = self._capture_mode(run.match_id, run.sent_visit, None)
                message["visit_id"] = run.sent_visit
            message["context"] = self._worker_context(run, run.sent_visit)
            run.post(message)
        return changed

    def _reference_guarded(self, match_id: str, view) -> bool:
        """E-78: True while the protected visit is current. Only a visit change
        or game end releases protection; the number of darts plays no role."""
        with self._lock:
            visit_id = self._reference_visit_guards.get(match_id)
            if visit_id is None:
                return False
            if view.current_visit_id == visit_id and getattr(view.status, "name", "") not in ("BEENDET", "ABGEBROCHEN"):
                return True
            self._reference_visit_guards.pop(match_id, None)
        self._emit("live", match_id)
        return False

    def _valid_binding(self, run: _Run, session, message: dict) -> bool:
        with self._lock:
            if self._run is not run or self._attached != run.match_id or run.retiring:
                self._count("discarded")
                return False
        view = session.state()
        changed = self._sync_binding(run, view)
        binding = message.get("binding")
        if changed or type(binding) is not int or binding != run.binding:
            self._count("stale")
            if message["type"] == "dart":
                self._publish_status(notice="dart_verworfen")
            return False
        if message["type"] != "reference_recapture" and self._reference_guarded(run.match_id, view):
            # E-78: a protected visit is manual only. No automatic board or dart
            # event may arm, book or close it until Weiter or game end.
            # HW3/H3: after a restart the reported dart is usually the one already booked and still in the
            # board; never ask to add it manually (double booking). visit_guard names the manual mode.
            self._count("discarded")
            if message["type"] == "dart":
                self._publish_status(notice="dart_ignoriert")
            return False
        return True

    # ------------------------------------------------------------ Überwachung

    def _supervise(self) -> None:
        failures = 0
        restart = False
        while not self._stopped.is_set():
            if restart:
                self._count("restarts")
            run = self._launch()
            switched = False
            if run is not None:
                self._read(run)
                switched = self._finish(run)
                if run.stable:
                    failures = 0
            if self._stopped.is_set():
                break
            restart = not switched
            if switched:
                continue
            delay = _BACKOFF[min(failures, len(_BACKOFF) - 1)]
            failures += 1
            if self._wait(delay, self._stopped):
                break

    def _launch(self) -> _Run | None:
        with self._lock:
            if self._stopped.is_set():
                return None
            self._run_number += 1
            number = self._run_number
        try:
            proc = self._spawn(self._command)
        except Exception as exc:
            log.warning("Worker nicht gestartet: %s", exc)
            self._publish_status(reason="Worker nicht gestartet", notice="worker_ausfall")
            return None
        with self._lock:
            run = _Run(number, proc, self._attached)
            run.wait_for_empty = number > 1
            self._run = run
            self._reason, self._cameras, self._calibration = "", {}, ""
            self._worker_reference = None
            attached = self._attached
            if attached is None and self._notice in ("worker_ausfall", "worker_fehler"):
                self._notice = None
            if self._standby:
                self._reason = "kein Spiel"
                self._set_worker_mode(run, "standby")
        self._emit("live", attached)
        if getattr(proc, "stderr", None) is not None:
            run.stderr_thread = threading.Thread(
                target=self._read_stderr, args=(run,), name=f"live-stderr-{number}", daemon=True)
            run.stderr_thread.start()
        if self._stopped.is_set():  # stop() lief vor der Anmeldung und kennt diesen Lauf nicht.
            _shut_down(run, self._grace, self._stop_deadline)
        self._sync_visit()
        return run

    def _read(self, run: _Run) -> None:
        try:
            for text in run.proc.stdout:
                self._line(run, text)
        except (OSError, ValueError) as exc:
            log.warning("Lesen vom Worker abgebrochen: %s", exc)

    def _read_stderr(self, run: _Run) -> None:
        """Unabhängig von stdout leeren, auch ohne Zeilenumbruch und bei UTF-8-Teilzeichen."""
        stream = run.proc.stderr
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            while True:
                chunk = stream.buffer.read1(4096)
                text = decoder.decode(chunk, final=not chunk)
                if text:
                    with self._lock:
                        tail = (self._stderr + text).encode("utf-8")[-_STDERR_BYTES:]
                        self._stderr = tail.decode("utf-8", errors="ignore")
                        attached = self._attached
                    self._emit("live", attached)
                if not chunk:
                    break
        except (OSError, ValueError):
            pass
        finally:
            stream.close()

    def _finish(self, run: _Run) -> bool:
        """Räumt den Lauf ab. True bei geplantem Match-Wechsel."""
        with self._lock:
            # Anfragen sehen den Worker sofort als offline. Der Shutdown behält ihn bis zur Bereinigung.
            self._finishing_run = run
            self._run = None
            self._metrics = None
            run.note_ready(False)
            retiring = run.retiring
            self._finish_snapshot({"available": False, "reason": _SNAPSHOT_OFFLINE})
            changed = self._finish_calibration(ok=False, reason="Live-Worker beendet; Kalibrierauftrag abgebrochen.")
            target = self._attached if run.match_id == self._attached else None
        if changed:
            self._emit("live", target)
        self._cancel_reference("Worker beendet; Leerbildaufnahme abgebrochen.")
        if run.proc.poll() is None:  # stdout zu, Prozess lebt noch
            _shut_down(run, self._grace, self._stop_deadline)
        else:
            _close_worker_tree(run.proc)
        if run.stderr_thread is not None:
            run.stderr_thread.join(_TERMINATE_SECONDS)
        run.close()
        with self._lock:
            self._finishing_run = None
        if retiring:
            return True
        self._publish_status(reason="Worker beendet", cameras={}, calibration="", notice="worker_ausfall")
        if target is not None:
            self._mark_unknown(target, self._command_id(run, "end"))
        return False

    def _mark_unknown(self, match_id: str, command_id: str) -> None:
        """Ausfall heißt UNBEKANNT, nie LEER. Ein bereits unbekanntes Board bleibt ohne neues Event."""
        session = self._session(match_id)
        with self._lock:
            active = self._automation == "aktiv"
        if session is None or not active:
            return
        with getattr(session, "_lock", self._sync_lock), self._sync_lock:
            view = session.state()
            with self._lock:
                run = self._run
            if run is not None and run.match_id == match_id:
                self._sync_binding(run, view)
            if view.board is BoardState.UNBEKANNT:
                return
            self._forward(match_id, session, ObserveBoard(
                command_id, self._clock(), BoardState.UNBEKANNT, visit_id=view.current_visit_id))

    # ------------------------------------------------------------ Zeilen

    def _line(self, run: _Run, text: str) -> None:
        """Keine Zeile darf den Lese-Thread beenden. `lines` steigt erst nach vollständiger Verarbeitung."""
        try:
            self._dispatch(run, text)
        except _ProtocolError as exc:
            self._protocol_error(str(exc))
        except (ValueError, TypeError, OverflowError, RecursionError) as exc:
            self._protocol_error(type(exc).__name__)
        except Exception:
            log.exception("Zeile nicht verarbeitet")
        finally:
            self._count("lines")

    def _protocol_error(self, detail: str) -> None:
        log.warning("Protokollfehler: %s", detail)
        self._count("protocol_errors")
        self._publish_status(notice="protokollfehler")

    def _dispatch(self, run: _Run, text: str) -> None:
        message = json.loads(text)
        if not isinstance(message, dict):
            raise _ProtocolError("kein Objekt")
        kind = message.get("type")
        if not isinstance(kind, str):
            raise _ProtocolError("type")
        handler = {
            "hello": self._on_hello,
            "status": self._on_status,
            "dart": self._on_dart,
            "board": self._on_board,
            "error": self._on_error,
            "reference_recapture": self._on_reference_recapture,
            "dart_discarded": self._on_dart_discarded,
            "snapshot": self._on_snapshot,
            "calibration_progress": self._on_calibration,
            "calibration_result": self._on_calibration,
            "calibration_activated": self._on_calibration,
        }.get(kind)
        if handler is None:
            self._count("ignored_unknown")
            return
        handler(run, message)

    def _on_calibration(self, run: _Run, message: dict) -> None:
        with self._lock:
            pending = self._calibration_request
            if (pending is None or run is not self._run
                    or message.get("request_id") != self._calibration_job["request_id"]):
                return
            if message["type"] == "calibration_progress" and pending.reply_type == "calibration_result":
                phase, cameras = message.get("phase"), message.get("cameras")
                if (phase not in ("capture", "fit", "check", "save") or not isinstance(cameras, list)
                        or any(not isinstance(cid, str) or not cid for cid in cameras)):
                    raise _ProtocolError("calibration_progress")
                self._calibration_job["progress"] = {"phase": phase, "cameras": cameras}
                return
            if message["type"] != pending.reply_type:
                return
            ok, directory, reason = (message.get(key) for key in ("ok", "dir", "reason"))
            if (type(ok) is not bool or (directory is not None and not isinstance(directory, str))
                    or (ok and not directory) or (reason is not None and not isinstance(reason, str))):
                raise _ProtocolError("calibration_result")
            cameras = {}
            if pending.reply_type == "calibration_result":
                fit = message.get("cameras")
                if not isinstance(fit, dict):
                    raise _ProtocolError("calibration_result.cameras")
                for name, quality in fit.items():
                    if not isinstance(quality, dict) or type(quality.get("ok")) is not bool:
                        raise _ProtocolError("calibration_result.cameras.ok")
                    camera = {"ok": quality["ok"], "reason": None}
                    if quality.get("reason") is not None:
                        camera["reason"] = _text(quality, "reason")
                    for key in ("normal_rms_mm", "cv_rms_mm"):
                        camera[key] = None if quality.get(key) is None else _millimetres(quality, key)
                    if "overlay_dir" in quality:
                        camera["overlay_dir"] = _text(quality, "overlay_dir")
                    cameras[name] = camera
                if ok:
                    self._last_successful_fit_dir = directory
            elif ok:
                if directory != self._calibration_job["dir"]:
                    raise _ProtocolError("calibration_activated.dir")
                if directory != pending.previous_dir:
                    self._previous_calibration_dir = pending.previous_dir
                run.calibration_dir = directory
            self._finish_calibration(ok=ok, dir=directory, cameras=cameras,
                                     reason=reason[:_MAX_TEXT] if reason else None)
            attached = self._attached
        self._emit("live", attached)

    def _on_snapshot(self, run: _Run, message: dict) -> None:
        with self._lock:
            pending = self._snapshot
            if (pending is None or pending.run is not run or message.get("request_id") != pending.request_id
                    or time.monotonic() >= pending.deadline):
                return
            cameras = message.get("cameras")
            if message.get("available") is False:
                reason = _text(message, "reason") or "Kamerabilder gerade nicht verfügbar."
                self._finish_snapshot({"available": False, "reason": reason})
            elif isinstance(cameras, dict):
                self._finish_snapshot({"available": True, "cameras": cameras})

    def _target(self, run: _Run) -> tuple[str, object] | None:
        """Match und Sitzung dieser Zeile; None, wenn sie verworfen wird."""
        with self._lock:
            match_id = self._attached if self._run is run and not run.retiring else None
        session = self._session(match_id) if match_id else None
        if session is None:
            self._count("discarded")
            return None
        return match_id, session

    def _accepts_seq(self, run: _Run, seq: int) -> bool:
        if seq in run.seen:
            self._count("duplicates")
            return False
        run.seen.add(seq)
        if seq < run.max_seq:
            self._count("stale")
            return False
        run.max_seq = seq
        return True

    def _automation_active(self) -> bool:
        with self._lock:
            active = self._automation == "aktiv"
        if not active:
            self._count("discarded")
        return active

    def _on_hello(self, run: _Run, message: dict) -> None:
        protocol = message.get("protocol")
        if type(protocol) is int and protocol == PROTOCOL:
            return
        run.blocked = True
        self._set_ready(run, False)
        self._publish_status(reason=f"Protokollversion {protocol!r} nicht unterstützt")
        raise _ProtocolError("protocol")

    def _on_status(self, run: _Run, message: dict) -> None:
        ready = message.get("ready")
        cameras = message.get("cameras", {})
        if not isinstance(ready, bool) or not isinstance(cameras, dict):
            raise _ProtocolError("status")
        metrics = message.get("metrics")
        metrics_fields = {"metrics": _worker_metrics(metrics)} if isinstance(metrics, dict) else {}
        reason = _text(message, "reason")
        reference = _worker_reference(message)
        calibration = message.get("calibration", "")
        loaded = isinstance(calibration, dict) and "error" not in calibration
        failed = isinstance(calibration, dict) and "error" in calibration
        if loaded:
            if (not isinstance(calibration.get("dir"), str) or not calibration["dir"]
                    or not isinstance(calibration.get("sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", calibration["sha256"])):
                raise _ProtocolError("calibration")
        elif failed:
            reason = _text(calibration, "error")
            calibration = {"error": reason}
        else:
            calibration = _text(message, "calibration")
        with self._lock:
            current_mode = self._status_matches_mode(run, message)
            mode_binding = run.mode_binding
            match_id = self._attached
            if failed:
                # Auswahl und Prüfung gehören zum Prozess, auch wenn die Spielmarke inzwischen weiter ist.
                run.blocked = True
                self._publish_status(reason=reason, cameras={}, calibration=calibration, **metrics_fields)
            elif not current_mode:
                if not loaded or isinstance(self._calibration, dict):
                    return
                self._publish_status(calibration=calibration)
            else:
                if run.blocked:
                    reason, calibration = self._reason, self._calibration
                elif run.standby and reason in ("", "kein Spiel"):
                    reason = self._reason if run.source_start_failed else "kein Spiel"
                if loaded and not run.blocked:
                    run.calibration_dir = calibration["dir"]
                    if match_id is not None:
                        run.calibration_refresh_needed = False
                ready = ready and not run.calibration_refresh_needed
                fields = dict(reason=reason, cameras=cameras, calibration=calibration,
                              worker_reference=reference, **metrics_fields)
                if ready and not (run.blocked or run.standby) and self._notice in ("worker_ausfall", "worker_fehler"):
                    fields["notice"] = None
                self._publish_status(**fields)
        if failed:
            self._set_ready(run, False)
            return
        if loaded and match_id is not None:
            session = self._session(match_id)
            if session is not None:
                with getattr(session, "_lock", self._sync_lock), self._sync_lock:
                    ready = self._record_calibration(run, match_id, session) and ready
        if current_mode:
            self._set_ready(run, ready and not (run.blocked or run.standby), mode_binding=mode_binding)

    def _record_calibration(self, run: _Run, match_id: str, session) -> bool:
        """Unter Sitzungs- und Sync-Lock, bevor Kameraereignisse zur Wertung kommen."""
        with self._lock:
            if (self._run is not run or run.blocked or self._attached != match_id
                    or run.calibration_match == match_id or run.calibration_refresh_needed):
                return True
            calibration = self._calibration
        if not isinstance(calibration, dict) or "dir" not in calibration:
            return True
        if session.state().status in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN):
            return True
        command = BindCalibration(self._command_id(run, "calibration"), self._clock(),
                                  calibration["dir"], calibration["sha256"])
        if self._forward(match_id, session, command).status in ("ACCEPTED", "DUPLICATE"):
            run.calibration_match = match_id
            return True
        return False

    def _status_matches_mode(self, run: _Run, message: dict) -> bool:
        binding = message.get("binding")
        return not run.mode_binding or (type(binding) is int and binding >= run.mode_binding)

    def _set_ready(self, run: _Run, ready: bool, *, mode_binding: int | None = None) -> None:
        with self._lock:
            if mode_binding is not None and mode_binding != run.mode_binding:
                return
            before = run.ready
            run.note_ready(ready)
            match_id = self._attached if self._run is run and not run.retiring else None
            if before and not ready:
                run.lost += 1
            lost = run.lost
            if not ready:
                self._publish_status(board_evidence=None)
                self._cancel_reference("Live-Erkennung ausgefallen; Leerbildaufnahme abgebrochen.")
        if before != ready:
            self._emit("live", match_id)
        if before and not ready and match_id is not None:
            self._mark_unknown(match_id, self._command_id(run, f"lost:{lost}"))

    def _on_error(self, run: _Run, message: dict) -> None:
        code, text = message.get("code"), message.get("message")
        if not isinstance(code, str) or not isinstance(text, str):
            raise _ProtocolError("error")
        with self._lock:
            if code == "quelle_start":
                # Die Quelle gehört zum Prozess und kann schon vor dem Moduswechsel scheitern.
                run.source_start_failed = True
                text = f"Bildquelle nicht startbar: {text}"
            elif not self._status_matches_mode(run, message):
                return
            mode_binding = run.mode_binding
            self._publish_status(reason=text[:_MAX_TEXT], notice="worker_fehler")
        self._set_ready(run, False, mode_binding=mode_binding)

    def _reference_in_progress(self):
        with self._lock:
            return self._reference_recapture is not None and self._reference_recapture["state"] == "checking"

    def _on_dart_discarded(self, run: _Run, message: dict) -> None:
        """K1: Der Worker hat einen Dart verworfen (z. B. Leer-Referenz unbestätigt). Nie still: Hinweis setzen."""
        reason = _text(message, "reason")
        with self._lock:
            if (self._run is not run or run.retiring or self._attached is None
                    or not self._status_matches_mode(run, message)):
                self._count("stale")
                return
        log.info("Worker verwarf einen Dart (%s)", reason)
        self._count("discarded")
        self._publish_status(notice="dart_verworfen")

    def _on_auto_reference(self, run: _Run, message: dict) -> None:
        """K1: automatische Leerbildübernahme des Workers. Nur der Erfolg zählt; Fortschritt steht im status.

        Bei aktiven Darts im Durchgang wird dieser geschützt (E-78, wie bei der Nutzeraufnahme), auch wenn die
        Meldung selbst wegen einer neueren Marke verworfen wird: Das folgende LEER schließt ihn nie als Entnahme."""
        state = message.get("state")
        if state not in ("checking", "succeeded", "failed"):
            raise _ProtocolError("reference_recapture.state")
        if state != "succeeded":
            return
        target = self._target(run)
        if target is None:
            return
        match_id, session = target
        # H1: Nach einer vom Worker verfolgten Entnahme (bestätigte Referenz) schließt das folgende LEER den
        # Durchgang wie eine normale Entnahme; der E-78-Schutz gilt nur für unbestätigte Referenzen (Neustart).
        residue = message.get("trigger") == _RESIDUE_TRIGGER
        with getattr(session, "_lock", self._sync_lock), self._sync_lock:
            with self._lock:
                if self._run is not run or run.retiring or self._attached != match_id:
                    self._count("discarded")
                    return
            view = session.state()
            if not residue and any(d.visit_id == view.current_visit_id and not d.removed for d in view.darts):
                with self._lock:
                    added = self._reference_visit_guards.get(match_id) != view.current_visit_id
                    self._reference_visit_guards[match_id] = view.current_visit_id
                if added:
                    self._emit("live", match_id)
            if self._valid_binding(run, session, message):
                self._publish_status(board_evidence=None)

    def _on_reference_recapture(self, run: _Run, message: dict) -> None:
        request_id = message.get("request_id")
        if isinstance(request_id, str) and request_id.startswith(_AUTO_REFERENCE_PREFIX):
            self._on_auto_reference(run, message)
            return
        with self._lock:
            current = self._reference_recapture
            if (not current or current["state"] != "checking" or self._run is not run or run.retiring
                    or current["run"] != run.number or message.get("request_id") != current["request_id"]
                    or message.get("binding") != current["binding"]):
                self._count("stale")
                return
        target = self._target(run)
        if target is None:
            return
        match_id, session = target
        with getattr(session, "_lock", self._sync_lock), self._sync_lock, self._lock:
            latest = self._reference_recapture
            if (not latest or latest["request_number"] != current["request_number"]
                    or latest["state"] != "checking"):
                self._count("stale")
                return
            if not self._valid_binding(run, session, message):
                return
            state = message.get("state")
            if state not in ("checking", "succeeded", "failed"):
                raise _ProtocolError("reference_recapture.state")
            result = {**current, "state": state, "message": _text(message, "message")}
            for key in ("at", "measurements", "capture_ref"):
                if key in message:
                    result[key] = copy.deepcopy(message[key])
            if state == "succeeded":
                view = session.state()
                active_darts = any(d.visit_id == view.current_visit_id and not d.removed for d in view.darts)
                if active_darts:  # E-78: an existing guard ends only at visit change or game end.
                    self._reference_visit_guards[match_id] = view.current_visit_id
                self._publish_status(reference_recapture=result, board_evidence=None)
            else:
                self._publish_status(reference_recapture=result)

    def _on_board(self, run: _Run, message: dict) -> None:
        if self._reference_in_progress():
            self._count("discarded")
            return
        seq = _sequence(message)
        name = message.get("board")
        if not isinstance(name, str) or name not in _BOARDS:
            raise _ProtocolError("board")
        state = _BOARDS[name]
        evidence = _text(message, "evidence")
        target = self._target(run)
        if target is None or not self._accepts_seq(run, seq):
            return
        if not run.ready:
            self._count("not_ready")
            return
        if self._automation_active():
            match_id, session = target
            with getattr(session, "_lock", self._sync_lock), self._sync_lock:
                if match_id != run.match_id or self._reference_in_progress():
                    self._count("discarded")
                    return
                if not self._valid_binding(run, session, message):
                    return
                if run.wait_for_empty and state is BoardState.BELEGT_VERIFIZIERT:
                    # BELEGT könnte einen bereits früher geschärften Durchgang
                    # nach einer manuellen Ergänzung automatisch wieder freigeben.
                    self._count("discarded")
                    return
                self._publish_status(board_evidence=evidence)
                command = ObserveBoard(self._command_id(run, seq), self._clock(), state,
                                       evidence=evidence, visit_id=run.sent_visit)
                if self._forward(match_id, session, command).status == "ACCEPTED":
                    if state is BoardState.LEER_VERIFIZIERT:
                        run.wait_for_empty = False
                        with self._lock:
                            cleared = self._notice == "dart_ignoriert"
                        if cleared:  # H3: Darts gezogen, Hinweis erledigt
                            self._publish_status(notice=None)
                    capture_ref = message.get("capture_ref")
                    if capture_ref is None and message.get("capture_skipped") == CAPTURE_SKIPPED_LIMIT:
                        # PK-19c (additiv): Worker-Grenze erreicht; die Bestätigung nennt den Grund statt „Altdaten“.
                        capture_ref = {"capture_skipped": CAPTURE_SKIPPED_LIMIT}
                    self._report_capture(match_id, command.command_id, capture_ref)

    def _on_dart(self, run: _Run, message: dict) -> None:
        if self._reference_in_progress():
            self._count("discarded")
            return
        seq = _sequence(message)
        quality = message.get("quality")
        if not isinstance(quality, str) or quality not in _QUALITIES:
            raise _ProtocolError("quality")
        hit = quality != "KEIN_TREFFER"
        code = message.get("segment")
        if (code is None and hit) or (code is not None and not isinstance(code, str)):
            raise _ProtocolError("segment")
        segment = None if code is None else parse_segment(code)
        position = (_millimetres(message, "x_mm"), _millimetres(message, "y_mm")) if hit else None
        # Keep the original diagnosis before stale/not-ready/no-hit filtering.
        # Match history remains the accepted game events; this is test evidence.
        diagnosis = {key: message[key] for key in (
            "seq", "binding", "quality", "segment", "x_mm", "y_mm", "spread_mm", "wire_distance_mm", "cameras"
        ) if key in message}
        for key in ("debug", "capture_ref"):
            value = message.get(key)
            if isinstance(value, dict):
                try:
                    encoded = json.dumps(value, allow_nan=False)
                except (ValueError, TypeError):
                    continue
                diagnosis[key] = value if len(encoded.encode("utf8")) <= 65_536 else {"truncated": True}
        with self._lock:
            binding = message.get("binding")
            if self._run is run and self._status_matches_mode(run, message):
                diagnosis.update(command_id=self._command_id(run, seq), run=run.number, match_id=run.match_id,
                                 visit_id=run.sent_visit if type(binding) is int and binding == run.binding else None)
                self._publish_status(last_detection=diagnosis)
        target = self._target(run)
        if target is None or not self._accepts_seq(run, seq):
            return
        if not run.ready:
            self._count("not_ready")
            return
        match_id, session = target
        if not self._automation_active():
            return
        with getattr(session, "_lock", self._sync_lock), self._sync_lock:
            if match_id != run.match_id or self._reference_in_progress():
                self._count("discarded")
                return
            if not self._valid_binding(run, session, message):
                return
            if run.wait_for_empty:
                # HW3/H3: the board has not been empty since restart/rearm: a dart still in the board, no new throw.
                self._count("discarded")
                self._publish_status(notice="dart_ignoriert")
                return
            if not hit:
                self._count("no_hit")
                self._publish_status(notice="kein_treffer")
                return
            self._record_dart(run, match_id, session, seq, segment, position, quality, message.get("capture_ref"))

    def _report_capture(self, match_id: str, command_id: str, capture_ref) -> None:
        """Aufnahme-Referenz an die Bestätigungsablage melden. Fehler dort dürfen das Spiel nie stören."""
        if self._on_capture is None or not isinstance(capture_ref, dict):
            return
        try:
            self._on_capture(match_id, command_id, copy.deepcopy(capture_ref))
        except Exception:  # noqa: BLE001
            log.exception("Aufnahme-Referenz %s nicht gemeldet", command_id)

    def _record_dart(self, run, match_id, session, seq, segment, position, quality, capture_ref=None) -> None:
        command = RecordDart(
            command_id=self._command_id(run, seq),
            at=self._clock(),
            visit_id=run.sent_visit,
            segment=segment,
            source=Source.AUTOMATISCH,
            position=position,
            uncertain=quality != "SICHER",
            detector=_DETECTOR,
        )
        if self._forward(match_id, session, command).status == "ACCEPTED":
            self._publish_status(notice=None, board_evidence=None)
            self._report_capture(match_id, command.command_id, capture_ref)

    def _command_id(self, run: _Run, seq: int | str) -> str:
        return f"live:{self._boot_id}:{run.number}:{seq}"

    def _forward(self, match_id: str, session, command) -> Outcome:
        try:
            outcome = session.handle(command)
        except Exception as exc:  # Unerwartet: lieber sichtbar anhalten als weiter automatisch zählen.
            log.exception("Kommando %s fehlgeschlagen", command.command_id)
            outcome = Outcome("NOT_SAVED", type(exc).__name__)
        status = outcome.status
        if status == "ACCEPTED":
            run = self._run
            if run is not None and run.match_id == match_id:
                run.revision = session.state().revision
            self._count("forwarded")
            self._emit("state", match_id)
            self._sync_visit()
        elif status == "DUPLICATE":
            self._count("duplicates")
        elif status == "CONFLICT":
            self._count("conflicts")
            self._publish_status(notice="abgelehnt")
        elif status == "REJECTED":
            self._count("rejected")
            if not (isinstance(command, RecordDart) and outcome.reason == "visit_locked"):
                self._publish_status(notice="abgelehnt")
        else:
            self._count("not_saved")
            self._publish_status(automation="gestoppt", notice="automatik_gestoppt")
        return outcome
