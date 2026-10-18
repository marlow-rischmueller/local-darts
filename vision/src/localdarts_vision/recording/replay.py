"""Replay: liest Aufnahmen im Format v1 und stellt sie als `FrameSource` bereit.

Metadaten und alle Indexdateien werden beim Erzeugen vollständig geprüft; Bilder werden erst
beim Lesen geladen. Jede Abweichung vom Format führt zu einer `RecordingFormatError` mit
genauer Ortsangabe – es wird nichts repariert, übersprungen oder ersetzt. Einzige Ausnahme:
Mit `allow_incomplete=True` lassen sich Sitzungen mit `status = "recording"` (Absturz)
lesen; dabei wird eine unvollständige letzte Indexzeile ignoriert.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from .format import (
    DIGEST_ALGORITHM,
    FORMAT_NAME,
    FORMAT_VERSION,
    INDEX_COLUMNS,
    PURPOSE_REFERENCE,
    PURPOSES,
    SESSION_FILE,
    SESSION_RECORDING,
    SESSION_STATUSES,
    STORAGE_PNG,
    IncompleteRecordingError,
    RecordingFormatError,
    check_relative_path,
    decode_png,
    parse_utc,
    resolve_relative_path,
)
from .model import (
    FRAME_STATUSES,
    PIXEL_FORMAT_TO_CHANNELS,
    STATUS_OK,
    CameraInfo,
    Frame,
    FrameSource,
    validate_session_id,
)
from .sync import FrameSet, group_by_time


@dataclass(frozen=True, slots=True)
class IndexEntry:
    """Eine Zeile aus `<kamera>/frames.csv` (ohne Bilddaten)."""

    camera_id: str
    index: int
    status: str
    t_mono_ns: int
    t_rel_ns: int
    file: str  # relativ zum Sitzungsverzeichnis; leer bei fehlendem Frame


@dataclass(frozen=True, slots=True)
class RecordedCamera:
    info: CameraInfo
    storage: Mapping[str, Any]
    frame_counts: Mapping[str, Any] | None  # None, solange die Sitzung nicht geschlossen ist


@dataclass(frozen=True, slots=True)
class SessionInfo:
    """Geprüfte Metadaten einer Sitzung (Inhalt von `session.json`)."""

    format_version: int
    session_id: str
    status: str
    purpose: str
    created_utc: datetime
    closed_utc: datetime | None
    clock_source: str
    t0_mono_ns: int
    cameras: tuple[RecordedCamera, ...]
    tool: Mapping[str, Any]
    host: Mapping[str, Any]
    notes: str
    # Optionale Felder (Format §3a); fehlen bei älteren v1-Aufnahmen und bei Abstürzen.
    sequence_digest: Mapping[str, str] | None = None  # camera_id -> SHA-256 (hex)
    capture: Mapping[str, Any] | None = None

    @property
    def camera_ids(self) -> tuple[str, ...]:
        return tuple(c.info.camera_id for c in self.cameras)

    def t_rel_ns(self, t_mono_ns: int) -> int:
        """Zeit seit Sitzungsbeginn für einen Zeitstempel der Sitzungsuhr."""
        return t_mono_ns - self.t0_mono_ns


class ReplayClock:
    """Uhr beim Replay: steht auf dem Zeitstempel des zuletzt gelieferten Frames."""

    def __init__(self, recorded_source: str, t0_ns: int) -> None:
        self.name = recorded_source
        self._now = t0_ns

    def now_ns(self) -> int:
        return self._now

    def describe(self) -> dict[str, Any]:
        return {"replay": True}


class ReplaySource(FrameSource):
    """Gibt eine aufgezeichnete Sitzung wieder.

    `read()` liefert alle Frames aller Kameras in Zeitreihenfolge (bei gleichem Zeitstempel
    in Kamerareihenfolge), fehlende Frames als `status == "missing"`. `frame_sets()` liefert
    zeitbasiert zugeordnete Frame-Sätze (siehe `sync.py`).
    """

    def __init__(self, session_dir: Path | str, *, allow_incomplete: bool = False) -> None:
        self._dir = Path(session_dir)
        self._session = _load_session(self._dir, allow_incomplete)
        incomplete = self._session.status == SESSION_RECORDING
        self._entries = {
            cam.info.camera_id: _load_index(self._dir, cam, self._session.t0_mono_ns, incomplete)
            for cam in self._session.cameras
        }
        order = {cam_id: n for n, cam_id in enumerate(self._session.camera_ids)}
        self._merged = sorted(
            (e for entries in self._entries.values() for e in entries),
            key=lambda e: (e.t_mono_ns, order[e.camera_id], e.index),
        )
        self._infos = {c.info.camera_id: c.info for c in self._session.cameras}
        self._clock = ReplayClock(self._session.clock_source, self._session.t0_mono_ns)
        self._pos = 0

    @property
    def session(self) -> SessionInfo:
        return self._session

    @property
    def cameras(self) -> tuple[CameraInfo, ...]:
        return tuple(self._infos.values())

    @property
    def clock(self) -> ReplayClock:
        return self._clock

    def entries(self, camera_id: str | None = None) -> tuple[IndexEntry, ...]:
        """Indexeinträge einer Kamera bzw. aller Kameras in Zeitreihenfolge."""
        if camera_id is None:
            return tuple(self._merged)
        return self._entries[camera_id]

    def load(self, entry: IndexEntry) -> Frame:
        """Lädt das Bild zu einem Indexeintrag und prüft es gegen die Metadaten."""
        if entry.status != STATUS_OK:
            return Frame(entry.camera_id, entry.index, entry.t_mono_ns, None, entry.status)
        info = self._infos[entry.camera_id]
        try:
            data = resolve_relative_path(self._dir, entry.file).read_bytes()
        except FileNotFoundError:
            raise RecordingFormatError(f"Bilddatei fehlt: {entry.file}") from None
        image = decode_png(data)
        if image is None:
            raise RecordingFormatError(f"Bilddatei beschädigt oder nicht lesbar: {entry.file}")
        if image.dtype != np.uint8 or image.shape != info.shape:
            raise RecordingFormatError(
                f"Bilddatei {entry.file}: {image.shape}/{image.dtype} statt {info.shape}/uint8"
            )
        return Frame(entry.camera_id, entry.index, entry.t_mono_ns, image, STATUS_OK)

    def open(self) -> None:
        """Setzt die Wiedergabe auf den Anfang zurück."""
        self._pos = 0
        self._clock._now = self._session.t0_mono_ns

    def read(self) -> Frame | None:
        if self._pos >= len(self._merged):
            return None
        entry = self._merged[self._pos]
        self._pos += 1
        self._clock._now = entry.t_mono_ns
        return self.load(entry)

    def frame_sets(self, tolerance_ns: int) -> Iterator[FrameSet]:
        """Zeitbasiert zugeordnete Frame-Sätze über alle Kameras (unabhängig von `read()`)."""
        cams = self._session.camera_ids
        for group in group_by_time(self._merged, cams, tolerance_ns):
            yield FrameSet(cams, {cam: self.load(e) for cam, e in group.items()}, tolerance_ns)


# --- session.json -------------------------------------------------------------------------

def _field(obj: Mapping[str, Any], key: str, types: type | tuple[type, ...], where: str,
           *, nullable: bool = False) -> Any:
    if key not in obj:
        raise RecordingFormatError(f"{where}: Feld {key!r} fehlt")
    value = obj[key]
    if value is None and nullable:
        return None
    # bool ist in Python eine Unterklasse von int und wird hier nicht als Zahl akzeptiert.
    if not isinstance(value, types) or (isinstance(value, bool) and bool not in _as_tuple(types)):
        raise RecordingFormatError(f"{where}: Feld {key!r} hat ungültigen Wert {value!r}")
    return value


def _as_tuple(types: type | tuple[type, ...]) -> tuple[type, ...]:
    return types if isinstance(types, tuple) else (types,)


def _load_session(session_dir: Path, allow_incomplete: bool) -> SessionInfo:
    path = session_dir / SESSION_FILE
    try:
        meta = json.loads(path.read_bytes().decode("utf-8"))
    except FileNotFoundError:
        raise RecordingFormatError(f"{SESSION_FILE} fehlt in {session_dir}") from None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RecordingFormatError(f"{SESSION_FILE} ist kein gültiges UTF-8-JSON: {exc}") from exc
    if not isinstance(meta, dict):
        raise RecordingFormatError(f"{SESSION_FILE}: JSON-Objekt erwartet")

    where = SESSION_FILE
    if meta.get("format") != FORMAT_NAME:
        raise RecordingFormatError(f"{where}: kein {FORMAT_NAME!r}-Format")
    version = _field(meta, "format_version", int, where)
    if version != FORMAT_VERSION:
        raise RecordingFormatError(
            f"{where}: Formatversion {version} wird nicht unterstützt (unterstützt: {FORMAT_VERSION})"
        )
    status = _field(meta, "status", str, where)
    if status not in SESSION_STATUSES:
        raise RecordingFormatError(f"{where}: unbekannter Status {status!r}")
    if status == SESSION_RECORDING and not allow_incomplete:
        raise IncompleteRecordingError(
            f"Sitzung wurde nicht abgeschlossen (status={status!r}); "
            "Lesen nur mit allow_incomplete=True"
        )
    purpose = _field(meta, "purpose", str, where)
    if purpose not in PURPOSES:
        raise RecordingFormatError(f"{where}: unbekannter Zweck {purpose!r}")
    try:
        session_id = validate_session_id(_field(meta, "session_id", str, where))
    except ValueError as exc:
        raise RecordingFormatError(f"{where}: {exc}") from exc
    created = parse_utc(_field(meta, "created_utc", str, where))
    closed_raw = _field(meta, "closed_utc", str, where, nullable=True)
    if closed_raw is None and status != SESSION_RECORDING:
        raise RecordingFormatError(f"{where}: closed_utc fehlt bei abgeschlossener Sitzung")
    closed = None if closed_raw is None else parse_utc(closed_raw)

    clock = _field(meta, "clock", dict, where)
    if _field(clock, "unit", str, f"{where}/clock") != "ns":
        raise RecordingFormatError(f"{where}/clock: Einheit 'ns' erwartet")

    cameras_raw = _field(meta, "cameras", list, where)
    if not cameras_raw:
        raise RecordingFormatError(f"{where}: keine Kameras")
    cameras = tuple(
        _parse_camera(raw, f"{where}/cameras[{n}]", status) for n, raw in enumerate(cameras_raw)
    )
    ids = [c.info.camera_id for c in cameras]
    if len(set(ids)) != len(ids):
        raise RecordingFormatError(f"{where}: doppelte Kamera-IDs {ids}")
    if purpose == PURPOSE_REFERENCE and not all(c.storage["lossless"] for c in cameras):
        raise RecordingFormatError(f"{where}: Referenzaufnahme mit verlustbehafteter Speicherung")
    digest = _parse_digest(meta.get("sequence_digest"), ids, f"{where}/sequence_digest")
    capture = meta.get("capture")
    if capture is not None and not isinstance(capture, dict):
        raise RecordingFormatError(f"{where}: Feld 'capture' muss ein JSON-Objekt sein")

    return SessionInfo(
        format_version=version,
        session_id=session_id,
        status=status,
        purpose=purpose,
        created_utc=created,
        closed_utc=closed,
        clock_source=_field(clock, "source", str, f"{where}/clock"),
        t0_mono_ns=_field(clock, "t0_mono_ns", int, f"{where}/clock"),
        cameras=cameras,
        tool=_field(meta, "tool", dict, where),
        host=_field(meta, "host", dict, where),
        notes=_field(meta, "notes", str, where),
        sequence_digest=digest,
        capture=capture,
    )


def _parse_digest(raw: Any, camera_ids: list[str], where: str) -> dict[str, str] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise RecordingFormatError(f"{where}: JSON-Objekt erwartet")
    if raw.get("algorithm") != DIGEST_ALGORITHM:
        raise RecordingFormatError(f"{where}: unbekannter Algorithmus {raw.get('algorithm')!r}")
    cams = _field(raw, "cameras", dict, where)
    if sorted(cams) != sorted(camera_ids) or not all(
        isinstance(v, str) and len(v) == 64 for v in cams.values()
    ):
        raise RecordingFormatError(f"{where}: Prüfsummen passen nicht zu den Kameras")
    return dict(cams)


def _parse_camera(raw: Any, where: str, session_status: str) -> RecordedCamera:
    if not isinstance(raw, dict):
        raise RecordingFormatError(f"{where}: JSON-Objekt erwartet")
    pixel_format = _field(raw, "pixel_format", str, where)
    if pixel_format not in PIXEL_FORMAT_TO_CHANNELS:
        raise RecordingFormatError(f"{where}: unbekanntes pixel_format {pixel_format!r}")
    try:
        info = CameraInfo(
            camera_id=_field(raw, "id", str, where),
            width=_field(raw, "width", int, where),
            height=_field(raw, "height", int, where),
            channels=PIXEL_FORMAT_TO_CHANNELS[pixel_format],
            fps_nominal=_field(raw, "fps_nominal", (int, float), where, nullable=True),
            position=_field(raw, "position", str, where, nullable=True),
            device=_field(raw, "device", dict, where),
            requested=_field(raw, "requested", dict, where),
            parameters=_field(raw, "parameters", dict, where),
        )
    except ValueError as exc:
        raise RecordingFormatError(f"{where}: {exc}") from exc

    storage = _field(raw, "storage", dict, where)
    swhere = f"{where}/storage"
    if _field(storage, "format", str, swhere) != STORAGE_PNG:
        raise RecordingFormatError(f"{swhere}: Speicherformat {storage['format']!r} nicht unterstützt")
    _field(storage, "lossless", bool, swhere)
    dir_path = check_relative_path(_field(storage, "dir", str, swhere))
    index_path = check_relative_path(_field(storage, "index", str, swhere))
    if len(dir_path.parts) != 1 or index_path.parent != dir_path:
        raise RecordingFormatError(f"{swhere}: dir/index passen nicht zusammen")

    counts = _field(raw, "frames", dict, where, nullable=True)
    if counts is None and session_status != SESSION_RECORDING:
        raise RecordingFormatError(f"{where}: Bildzähler fehlen bei abgeschlossener Sitzung")
    if counts is not None:
        _field(counts, "total", int, f"{where}/frames")
        _field(counts, "missing", int, f"{where}/frames")
    return RecordedCamera(info, storage, counts)


# --- frames.csv ---------------------------------------------------------------------------

def _load_index(session_dir: Path, cam: RecordedCamera, t0_ns: int,
                incomplete: bool) -> tuple[IndexEntry, ...]:
    cam_id = cam.info.camera_id
    index_rel = cam.storage["index"]
    try:
        text = resolve_relative_path(session_dir, index_rel).read_bytes().decode("utf-8")
    except FileNotFoundError:
        raise RecordingFormatError(f"Indexdatei fehlt: {index_rel}") from None
    except UnicodeDecodeError as exc:
        raise RecordingFormatError(f"{index_rel}: kein gültiges UTF-8") from exc

    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    elif incomplete:
        lines.pop()  # beim Absturz halb geschriebene letzte Zeile verwerfen
    else:
        raise RecordingFormatError(f"{index_rel}: letzte Zeile ist unvollständig")
    if not lines or lines[0] != ",".join(INDEX_COLUMNS):
        raise RecordingFormatError(f"{index_rel}: Kopfzeile fehlt oder ist ungültig")

    entries: list[IndexEntry] = []
    dir_rel = cam.storage["dir"]
    for lineno, row in enumerate(csv.reader(lines[1:]), start=2):
        where = f"{index_rel}:{lineno}"
        if len(row) != len(INDEX_COLUMNS):
            raise RecordingFormatError(f"{where}: {len(INDEX_COLUMNS)} Spalten erwartet")
        index_s, status, t_mono_s, t_rel_s, file_rel = row
        try:
            index, t_mono, t_rel = int(index_s), int(t_mono_s), int(t_rel_s)
        except ValueError:
            raise RecordingFormatError(f"{where}: Ganzzahl erwartet") from None
        if index != len(entries):
            raise RecordingFormatError(
                f"{where}: Bildnummer {len(entries)} erwartet, {index} gefunden (Lücke/Umordnung)"
            )
        if status not in FRAME_STATUSES:
            raise RecordingFormatError(f"{where}: unbekannter Status {status!r}")
        if t_rel != t_mono - t0_ns or t_rel < 0:
            raise RecordingFormatError(f"{where}: t_rel_ns passt nicht zu t_mono_ns/t0")
        if entries and t_mono < entries[-1].t_mono_ns:
            raise RecordingFormatError(f"{where}: Zeitstempel läuft rückwärts")
        if status == STATUS_OK:
            if check_relative_path(file_rel).parent.as_posix() != dir_rel:
                raise RecordingFormatError(f"{where}: Bilddatei liegt nicht in {dir_rel}/")
        elif file_rel:
            raise RecordingFormatError(f"{where}: fehlender Frame darf keine Datei nennen")
        entries.append(IndexEntry(cam_id, index, status, t_mono, t_rel, file_rel))

    if cam.frame_counts is not None:
        missing = sum(1 for e in entries if e.status != STATUS_OK)
        if (cam.frame_counts["total"], cam.frame_counts["missing"]) != (len(entries), missing):
            raise RecordingFormatError(
                f"{index_rel}: {len(entries)} Zeilen/{missing} fehlend, laut {SESSION_FILE} "
                f"{cam.frame_counts['total']}/{cam.frame_counts['missing']} (unvollständig/verändert)"
            )
    return tuple(entries)
