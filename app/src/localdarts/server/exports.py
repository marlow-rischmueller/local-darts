"""Abgeleitete Dateien aus bereits bestätigten SQLite-Ständen."""

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

from localdarts.storage import EventStore

from . import confirmation, report

_logger = logging.getLogger("localdarts.server")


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
        self._report_seqs: dict[str, int] = {}
        self._deadline: float | None = None
        self._thread = threading.Thread(target=self._run, name="localdarts-export", daemon=True)

    def start(self) -> None:
        try:
            # Auch ältere oder veraltete Dateien aus einer früheren Sitzung werden aus SQLite ersetzt.
            for match_id in self._store.match_ids():
                self.request(match_id)
            self._thread.start()
        except BaseException:
            self._store.close()
            raise

    def stop(self, timeout: float) -> None:
        with self._changed:
            self._deadline = time.monotonic() + timeout
            self._changed.notify()
        self._thread.join(timeout)
        with self._changed:
            remaining = len(self._pending.keys() | ({self._active_match} if self._active else set()))
        if remaining:
            _logger.warning("Exportfrist beim Stopp erreicht: %d Spiele beim nächsten Start neu exportieren", remaining)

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
            return {kind: self._status(match_id, kind) for kind in ("report", "confirmation")}

    def report_status(self, match_id: str) -> dict | None:
        with self._changed:
            status = self._status(match_id, "report")
            if status == "saved":
                return {"saved": True, "event_seq": self._report_seqs[match_id]}
            if status == "pending":
                return {"saved": False, "pending": True}
            if status == "not_saved":
                return {"saved": False, "error": "report_not_saved"}
            return None

    def _finished(self, match_id: str, kind: str, status: str | None, seq: int | None = None) -> None:
        with self._changed:
            self._results.setdefault(match_id, {})[kind] = status
            if seq is not None:
                self._report_seqs[match_id] = seq
            self._active.remove(kind)

    def _expired(self) -> bool:
        return self._deadline is not None and time.monotonic() >= self._deadline

    def _run(self) -> None:
        try:
            self._drain()
        finally:
            # Auch bei einem hängenden SQLite-Lesezugriff bleibt die Wartefrist des Servers begrenzt.
            self._store.close()

    def _drain(self) -> None:
        while True:
            with self._changed:
                self._changed.wait_for(lambda: self._pending or self._deadline is not None)
                if not self._pending or self._expired():
                    return
                match_id = next(iter(self._pending))
                jobs = self._pending.pop(match_id)
                self._active_match, self._active = match_id, jobs.copy()
            self._export(match_id, jobs)

    def _export(self, match_id: str, jobs: set[str]) -> None:
        try:
            if not self._store.lock.acquire(timeout=confirmation.READ_LOCK_TIMEOUT_S):
                raise TimeoutError("SQLite-Stand für Export konnte nicht rechtzeitig gelesen werden")
            try:
                if self._expired():
                    return
                events = self._store.load_events(match_id)
                annotations = self._store.load_annotations(match_id)
            finally:
                self._store.lock.release()
        except Exception:
            _logger.exception("Exportdaten nicht lesbar (Spiel %s)", match_id)
            for kind in jobs:
                self._finished(match_id, kind, "not_saved")
            return

        if "report" in jobs and not self._expired():
            try:
                document = report.build_report(events)
                if self._expired():
                    return
                report.save_report(self._report_dir, document)
            except Exception:
                _logger.exception("Berichtsexport fehlgeschlagen (Spiel %s)", match_id)
                self._finished(match_id, "report", "not_saved")
            else:
                self._finished(match_id, "report", "saved", events[-1].seq)

        if not self._expired():
            status = None
            if any(a.kind != "capture_link" for a in annotations):
                try:
                    document = confirmation.build_confirmation(events, annotations, generated_at=self._clock())
                    if self._expired():
                        return
                    confirmation.save_report(self._confirmation_dir, document)
                except Exception:
                    _logger.exception("Bestätigungsexport fehlgeschlagen (Spiel %s)", match_id)
                    status = "not_saved"
                else:
                    status = "saved"
            self._finished(match_id, "confirmation", status)
