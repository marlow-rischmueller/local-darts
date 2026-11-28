"""Abgeleitete Dateien aus bereits bestätigten SQLite-Ständen."""

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

from localdarts.storage import EventStore

from . import confirmation, report

_logger = logging.getLogger("localdarts.server")
_CASE_CONFLICT = "match_id_case_conflict"


class Exports:
    """Ein Schreiber für beide Dateien mit höchstens einem wartenden Auftrag je Spiel."""

    def __init__(self, store: EventStore, clock: Callable[[], float], report_dir: Path, confirmation_dir: Path) -> None:
        self._store = store
        self._clock = clock
        self._report_dir = report_dir
        self._confirmation_dir = confirmation_dir
        # Die Condition schützt nur Aufträge und Status. SQLite und Datei-I/O laufen außerhalb.
        self._changed = threading.Condition()
        self._pending: dict[str, set[str]] = {}
        self._active_match: str | None = None
        self._active: set[str] = set()
        self._results: dict[str, dict[str, str | None]] = {}
        self._case_conflicts: set[str] = set()
        self._report_seqs: dict[str, int] = {}
        self._deadline: float | None = None
        self._stop_timed_out = False
        self._thread = threading.Thread(target=self._drain, name="localdarts-export", daemon=True)

    def start(self) -> None:
        # Auch ältere oder veraltete Dateien aus einer früheren Sitzung werden aus SQLite ersetzt.
        for match_id in self._store.match_ids():
            self.request(match_id)
        self._thread.start()

    def stop(self, timeout: float) -> None:
        with self._changed:
            self._deadline = time.monotonic() + timeout
            self._changed.notify()
        self._thread.join(timeout)
        with self._changed:
            # Ein Logger kann auf denselben Handler warten, in dem der Exporter festhängt.
            self._stop_timed_out = bool(self._thread.is_alive() or self._pending or self._active)

    def after_exit(self, release: Callable[[], None]) -> None:
        """Gibt die Datenstamm-Sperre erst nach Ende des Exportthreads frei."""
        if not self._thread.is_alive():
            release()
            return

        def release_after_join() -> None:
            self._thread.join()
            release()

        threading.Thread(target=release_after_join, name="localdarts-export-cleanup", daemon=True).start()

    def request(self, match_id: str, *, report_changed: bool = True) -> None:
        with self._changed:
            if self._deadline is not None:
                return
            jobs = self._pending.setdefault(match_id, set())
            jobs.add("confirmation")
            if report_changed:
                jobs.add("report")
            self._changed.notify()

    def _status(self, match_id: str, kind: str) -> str | None:
        if kind in self._pending.get(match_id, ()) or (match_id == self._active_match and kind in self._active):
            return "pending"
        return self._results.get(match_id, {}).get(kind)

    def status(self, match_id: str) -> dict:
        with self._changed:
            status = {kind: self._status(match_id, kind) for kind in ("report", "confirmation")}
            if match_id in self._case_conflicts:
                status["reason"] = _CASE_CONFLICT
            if self._stop_timed_out:
                status["stop_timed_out"] = True
            return status

    def report_status(self, match_id: str) -> dict | None:
        with self._changed:
            status = self._status(match_id, "report")
            if status == "saved":
                return {"saved": True, "event_seq": self._report_seqs[match_id]}
            if status == "pending":
                return {"saved": False, "pending": True}
            if status == "not_saved":
                reason = _CASE_CONFLICT if match_id in self._case_conflicts else "report_not_saved"
                return {"saved": False, "error": reason}
            return None

    def _finished(self, match_id: str, kind: str, status: str | None, seq: int | None = None) -> None:
        with self._changed:
            self._results.setdefault(match_id, {})[kind] = status
            if seq is not None:
                self._report_seqs[match_id] = seq
            self._active.remove(kind)

    def _expired(self) -> bool:
        return self._deadline is not None and time.monotonic() >= self._deadline

    def _drain(self) -> None:
        while True:
            with self._changed:
                self._changed.wait_for(lambda: self._pending or self._deadline is not None)
                if not self._pending or self._expired():
                    return
                match_id = next(iter(self._pending))
                jobs = self._pending.pop(match_id)
                self._active_match, self._active = match_id, jobs.copy()
            if self._skip_case_conflict(match_id, jobs) or self._expired():
                continue
            if "report" in jobs:
                self._export_report(match_id)
            if not self._expired():
                self._export_confirmation(match_id)

    def _skip_case_conflict(self, match_id: str, jobs: set[str]) -> bool:
        # Auch eine reine Bestätigungsanmeldung muss alle beteiligten Dateien schützen.
        folded = match_id.casefold()
        try:
            with self._store.read_snapshot() as snapshot:
                matches = [mid for mid in snapshot.match_ids() if mid.casefold() == folded]
        except Exception:
            _logger.exception("Match-IDs für Export nicht lesbar (Spiel %s)", match_id)
            for kind in jobs:
                self._finished(match_id, kind, "not_saved")
            return True

        with self._changed:
            if len(matches) < 2:
                self._case_conflicts.discard(match_id)
                return False
            self._case_conflicts.update(matches)
            for mid in matches:
                self._pending.pop(mid, None)
                self._results[mid] = {"report": "not_saved", "confirmation": "not_saved"}
            self._active.clear()
        return True

    def _export_report(self, match_id: str) -> None:
        try:
            with self._store.read_snapshot() as snapshot:
                events = snapshot.load_events(match_id)
            if self._expired():
                return
            document = report.build_report(events)
            if report.save_report(self._report_dir, document, cancelled=self._expired):
                self._finished(match_id, "report", "saved", events[-1].seq)
        except Exception:
            _logger.exception("Berichtsexport fehlgeschlagen (Spiel %s)", match_id)
            self._finished(match_id, "report", "not_saved")

    def _export_confirmation(self, match_id: str) -> None:
        try:
            with self._store.read_snapshot() as snapshot:
                annotations = snapshot.load_annotations(match_id)
                events = snapshot.load_events(match_id) if any(a.kind != "capture_link" for a in annotations) else None
            if self._expired():
                return
            if events is None:
                self._finished(match_id, "confirmation", None)
                return
            document = confirmation.build_confirmation(events, annotations, generated_at=self._clock())
            if confirmation.save_report(self._confirmation_dir, document, cancelled=self._expired):
                self._finished(match_id, "confirmation", "saved")
        except Exception:
            _logger.exception("Bestätigungsexport fehlgeschlagen (Spiel %s)", match_id)
            self._finished(match_id, "confirmation", "not_saved")
