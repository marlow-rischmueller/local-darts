"""Vollständige Prüfung einer Aufnahme (Grundlage für `localdarts_vision verify`).

Geprüft wird zusätzlich zu den Leseprüfungen von `ReplaySource` (Metadaten, Indexdateien):
- jedes Bild (vorhanden, dekodierbar, richtige Größe), alle Fehler werden gesammelt,
- die Prüfsumme je Kamera (`sequence_digest`), sofern gespeichert,
- die Erfassungszähler (`capture`) gegen die Indexdateien, sofern gespeichert,
- keine unerwarteten Dateien im Sitzungsverzeichnis.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .format import (
    SESSION_ABORTED,
    SESSION_COMPLETE,
    SESSION_FILE,
    RecordingFormatError,
    SequenceDigest,
)
from .model import STATUS_OK
from .replay import ReplaySource, SessionInfo

# Von Betriebssystemen angelegte Dateien: nur Warnung, kein Fehler.
_OS_CLUTTER = frozenset({".DS_Store", "Thumbs.db", "desktop.ini", "Desktop.ini"})


@dataclass(slots=True)
class CameraCheck:
    total: int = 0
    ok: int = 0
    missing: int = 0
    images_checked: int = 0
    digest_match: bool | None = None  # None: keine Prüfsumme gespeichert


@dataclass(slots=True)
class VerifyReport:
    session_dir: Path
    session: SessionInfo | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cameras: dict[str, CameraCheck] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


def verify_session(session_dir: Path | str, *, allow_incomplete: bool = False,
                   max_errors: int = 50) -> VerifyReport:
    report = VerifyReport(Path(session_dir))
    try:
        replay = ReplaySource(report.session_dir, allow_incomplete=allow_incomplete)
    except RecordingFormatError as exc:
        report.errors.append(str(exc))
        return report
    session = report.session = replay.session

    if session.status == SESSION_ABORTED:
        report.warnings.append("Sitzung wurde nach einem Fehler beendet (status = aborted); "
                               "die gespeicherten Daten sind konsistent, aber ggf. kürzer")
    elif session.status != SESSION_COMPLETE:
        report.warnings.append(f"Sitzung nicht regulär abgeschlossen (status = {session.status})")
    capture_error = (session.capture or {}).get("error")
    if capture_error:
        report.warnings.append(f"Erfassung meldete einen Fehler: {capture_error}")

    digest = SequenceDigest(session.camera_ids)
    image_errors = 0
    for cam_id in session.camera_ids:
        check = report.cameras[cam_id] = CameraCheck()
        for entry in replay.entries(cam_id):
            check.total += 1
            if entry.status == STATUS_OK:
                check.ok += 1
            else:
                check.missing += 1
            try:
                frame = replay.load(entry)
            except RecordingFormatError as exc:
                image_errors += 1
                if image_errors <= max_errors:
                    report.errors.append(str(exc))
                continue
            if entry.status == STATUS_OK:
                check.images_checked += 1
            digest.update(frame)
    if image_errors > max_errors:
        report.errors.append(f"… {image_errors - max_errors} weitere Bildfehler")

    _check_digest(report, digest)
    _check_capture(report)
    _check_files(report, replay)
    return report


def _check_digest(report: VerifyReport, digest: SequenceDigest) -> None:
    stored = report.session.sequence_digest if report.session else None
    if stored is None:
        report.warnings.append("keine Prüfsumme gespeichert; Bildinhalte nur über die "
                               "PNG-Prüfsummen (CRC) geprüft")
        return
    for cam_id, value in digest.hexdigests().items():
        match = stored.get(cam_id) == value
        report.cameras[cam_id].digest_match = match
        if not match:
            report.errors.append(f"{cam_id}: Prüfsumme stimmt nicht – Reihenfolge, Zeitstempel "
                                 "oder Bilddaten weichen von der Aufnahme ab")


def _check_capture(report: VerifyReport) -> None:
    session = report.session
    if session is None or session.capture is None or session.status != SESSION_COMPLETE:
        return
    cams = session.capture.get("cameras")
    if not isinstance(cams, dict):
        report.errors.append(f"{SESSION_FILE}/capture: Kamerazähler fehlen")
        return
    for cam_id, check in report.cameras.items():
        stats = cams.get(cam_id)
        delivered = stats.get("delivered") if isinstance(stats, dict) else None
        if not isinstance(delivered, dict):
            report.errors.append(f"{SESSION_FILE}/capture: Zähler für {cam_id} fehlen")
            continue
        total = sum(v for v in delivered.values() if isinstance(v, int))
        if (total, delivered.get("ok")) != (check.total, check.ok):
            report.errors.append(
                f"{cam_id}: Erfassung meldet {total} Frames ({delivered.get('ok')} ok), "
                f"Index enthält {check.total} ({check.ok} ok)"
            )


def _check_files(report: VerifyReport, replay: ReplaySource) -> None:
    session = report.session
    assert session is not None
    expected = {SESSION_FILE}
    camera_dirs = set()
    for cam in session.cameras:
        camera_dirs.add(cam.storage["dir"])
        expected.add(cam.storage["index"])
    expected.update(e.file for e in replay.entries() if e.file)
    # Bei Absturz oder Fehlerabbruch kann ein unterbrochener Schreibvorgang eine nicht
    # referenzierte PNG-/Temporärdatei hinterlassen (Format §8); das ist kein Datenfehler.
    complete = session.status == SESSION_COMPLETE
    for path in sorted(report.session_dir.rglob("*")):
        rel = path.relative_to(report.session_dir).as_posix()
        if path.is_dir():
            if rel not in camera_dirs:
                report.errors.append(f"unerwartetes Verzeichnis: {rel}")
            continue
        if rel in expected:
            continue
        if path.name in _OS_CLUTTER:
            report.warnings.append(f"vom Betriebssystem angelegte Datei: {rel}")
        elif not complete:
            report.warnings.append(f"nicht referenzierte Datei (Rest eines Abbruchs): {rel}")
        else:
            report.errors.append(f"unerwartete Datei: {rel}")
