"""Recorder: schreibt Frames einer Quelle samt Metadaten im Aufnahmeformat v1.

Ablauf: `open()` legt das Sitzungsverzeichnis an und schreibt `session.json` mit
`status = "recording"`. Jeder Frame wird zuerst als PNG (atomar) und danach als Zeile in
`<kamera>/frames.csv` geschrieben. `close()` ergänzt Zähler und Endzeit und setzt den Status
auf `complete` (bzw. `aborted`, wenn die Aufnahme durch einen Fehler beendet wurde).
Optional schreibt `close()` außerdem eine Prüfsumme je Kamera (`sequence_digest`) und die
Erfassungsstatistik der Quelle (`capture`) in `session.json` (Format §3a).
Ein Absturz hinterlässt dadurch höchstens eine unvollständige letzte CSV-Zeile und eine
verwaiste PNG-/Temporärdatei, aber nie eine Indexzeile ohne Bild.
"""

from __future__ import annotations

import csv
import itertools
import os
import secrets
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Any

import numpy as np

from .. import TOOL_NAME, __version__
from .format import (
    DEFAULT_PNG_COMPRESSION,
    FORMAT_NAME,
    FORMAT_VERSION,
    INDEX_COLUMNS,
    INDEX_FILE,
    PURPOSES,
    SESSION_ABORTED,
    SESSION_COMPLETE,
    SESSION_FILE,
    SESSION_RECORDING,
    STORAGE_PNG,
    RecordingError,
    SequenceDigest,
    detect_git_commit,
    encode_png,
    format_utc,
    frame_file_name,
    host_info,
    relative_path,
    resolve_relative_path,
    utc_now,
    write_bytes_atomic,
    write_json_atomic,
)
from .model import (
    FRAME_STATUSES,
    STATUS_OK,
    CameraInfo,
    Clock,
    Frame,
    FrameSource,
    validate_session_id,
)


def new_session_id(now: datetime) -> str:
    """Sitzungs-ID aus UTC-Zeit und Zufallsanteil, z. B. `20261018T160312Z-3f9a1c2b`."""
    return f"{format_utc(now)[:19].replace('-', '').replace(':', '')}Z-{secrets.token_hex(4)}"


@dataclass(slots=True)
class _CameraState:
    info: CameraInfo
    dir_rel: str
    index_rel: str
    index_file: IO[str]
    writer: Any
    done: _Done | None = None   # gebuchter Stand; wird je Frame mit genau einer Zuweisung ersetzt (D1)

    @property
    def next_index(self) -> int:
        return self.done.next_index

    @property
    def last_t_ns(self) -> int | None:
        return self.done.last_t_ns


@dataclass(frozen=True)
class _Done:
    next_index: int = 0
    missing: int = 0
    first_t_ns: int | None = None
    last_t_ns: int | None = None
    digest: Any = None


class Recorder:
    """Schreibt eine Sitzung nach `data_root/<session_id>/`.

    `data_root` wird immer vom Aufrufer vorgegeben (kein fest codierter Pfad) und sollte
    außerhalb des Git-Repositorys liegen. Das Sitzungsverzeichnis darf noch nicht existieren.
    """

    def __init__(
        self,
        data_root: Path | str,
        cameras: Sequence[CameraInfo],
        clock: Clock,
        *,
        session_id: str | None = None,
        purpose: str = "reference",
        notes: str = "",
        png_compression: int = DEFAULT_PNG_COMPRESSION,
        sequence_digest: bool = False,
        wall_clock: Callable[[], datetime] = utc_now,
    ) -> None:
        ids = [c.camera_id for c in cameras]
        if not ids or len(set(ids)) != len(ids):
            raise ValueError("mindestens eine Kamera und nur eindeutige Kamera-IDs erforderlich")
        if purpose not in PURPOSES:
            raise ValueError(f"purpose muss einer von {PURPOSES} sein")
        if not 0 <= png_compression <= 9:
            raise ValueError("png_compression muss in [0, 9] liegen")
        self._cameras = tuple(cameras)
        self._clock = clock
        self._wall_clock = wall_clock
        self._session_id = validate_session_id(session_id or new_session_id(wall_clock()))
        self._session_dir = Path(data_root) / self._session_id
        self._purpose = purpose
        self._notes = notes
        self._png_compression = png_compression
        self._state = "new"
        self._meta: dict[str, Any] = {}
        self._cams: dict[str, _CameraState] = {}
        self._t0_ns = 0
        self._digest = SequenceDigest(ids) if sequence_digest else None
        self._capture: dict[str, Any] | None = None
        self._pending: tuple | None = None  # angefangener Frame in write() (D1)

    @property
    def session_dir(self) -> Path:
        return self._session_dir

    @property
    def session_id(self) -> str:
        return self._session_id

    def open(self) -> None:
        if self._state != "new":
            raise RecordingError("Recorder kann nur einmal geöffnet werden")
        self._session_dir.mkdir(parents=True, exist_ok=False)
        created = self._wall_clock()
        self._t0_ns = self._clock.now_ns()
        cameras_meta = []
        for info in self._cameras:
            dir_rel = relative_path(info.camera_id)
            index_rel = relative_path(info.camera_id, INDEX_FILE)
            resolve_relative_path(self._session_dir, dir_rel).mkdir()
            fh = open(resolve_relative_path(self._session_dir, index_rel),
                      "w", encoding="utf-8", newline="")
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(INDEX_COLUMNS)
            fh.flush()
            self._cams[info.camera_id] = _CameraState(
                info, dir_rel, index_rel, fh, writer,
                _Done(digest=None if self._digest is None else self._digest.current(info.camera_id)))
            cameras_meta.append(_camera_meta(info, dir_rel, index_rel, self._png_compression))

        self._meta = {
            "format": FORMAT_NAME,
            "format_version": FORMAT_VERSION,
            "session_id": self._session_id,
            "status": SESSION_RECORDING,
            "purpose": self._purpose,
            "created_utc": format_utc(created),
            "closed_utc": None,
            "clock": {
                "source": self._clock.name,
                "unit": "ns",
                "t0_mono_ns": self._t0_ns,
                "details": self._clock.describe(),
            },
            "tool": {"name": TOOL_NAME, "version": __version__, "git": detect_git_commit()},
            "host": host_info(),
            "cameras": cameras_meta,
            "notes": self._notes,
        }
        write_json_atomic(self._session_dir / SESSION_FILE, self._meta)
        self._state = "open"

    def write(self, frame: Frame) -> None:
        if self._state != "open":
            raise RecordingError("Recorder ist nicht geöffnet")
        cam = self._cams.get(frame.camera_id)
        if cam is None:
            raise ValueError(f"Unbekannte Kamera-ID {frame.camera_id!r}")
        if frame.index != cam.next_index:
            raise ValueError(
                f"{frame.camera_id}: Bildnummer {cam.next_index} erwartet, {frame.index} erhalten"
            )
        if frame.t_mono_ns < self._t0_ns:
            raise ValueError(f"{frame.camera_id}: Zeitstempel liegt vor dem Sitzungsbeginn")
        if cam.last_t_ns is not None and frame.t_mono_ns < cam.last_t_ns:
            raise ValueError(f"{frame.camera_id}: Zeitstempel läuft rückwärts")
        if frame.status not in FRAME_STATUSES:
            raise ValueError(f"Unbekannter Frame-Status {frame.status!r}")

        file_rel = ""
        if frame.status == STATUS_OK:
            _check_image(frame.image, cam.info)
            file_rel = relative_path(cam.dir_rel, frame_file_name(frame.index))
        elif frame.image is not None:
            raise ValueError("Fehlender Frame darf kein Bild enthalten")
        # D1: Ab hier kann ein Abbruch (Strg+C) jederzeit eintreffen. close() schließt den angefangenen
        # Frame ab, sodass Bild, Indexzeile, Zähler und Prüfsumme in session.json zusammenpassen.
        self._pending = (cam, frame, file_rel)
        if file_rel:
            write_bytes_atomic(resolve_relative_path(self._session_dir, file_rel),
                               encode_png(frame.image, self._png_compression))
        self._write_row(cam, frame, file_rel)
        self._book(cam, frame)
        self._pending = None

    def _write_row(self, cam: _CameraState, frame: Frame, file_rel: str) -> None:
        cam.writer.writerow([frame.index, frame.status, frame.t_mono_ns,
                             frame.t_mono_ns - self._t0_ns, file_rel])
        cam.index_file.flush()

    def _book(self, cam: _CameraState, frame: Frame) -> None:
        old = cam.done
        new = _Done(
            next_index=old.next_index + 1,
            missing=old.missing + (frame.status != STATUS_OK),
            first_t_ns=frame.t_mono_ns if old.first_t_ns is None else old.first_t_ns,
            last_t_ns=frame.t_mono_ns,
            digest=None if old.digest is None else SequenceDigest.advanced(old.digest, frame),
        )
        cam.done = new  # einzige Zuweisung: gebucht oder nicht

    def _finish_pending(self) -> None:
        """Nach Abbruch mitten in write(): angefangenen Frame genau einmal und nur vollständig abschließen."""
        pending, self._pending = self._pending, None
        if pending is None:
            return
        cam, frame, file_rel = pending
        if frame.index < cam.next_index:
            return  # bereits gebucht
        cam.index_file.flush()
        with open(resolve_relative_path(self._session_dir, cam.index_rel), encoding="utf-8", newline="") as fh:
            rows = sum(1 for _ in fh) - 1  # ohne Kopfzeile
        if rows == cam.next_index:  # Zeile fehlt
            if file_rel and not resolve_relative_path(self._session_dir, file_rel).exists():
                return  # Bild nie vollständig geschrieben: Frame gilt als nicht aufgenommen
            self._write_row(cam, frame, file_rel)
        self._book(cam, frame)

    def set_capture(self, summary: Mapping[str, Any] | None) -> None:
        """Merkt die Erfassungsstatistik der Quelle vor; sie wird beim Schließen gespeichert."""
        self._capture = None if summary is None else dict(summary)

    def close(self, *, aborted: bool = False) -> None:
        if self._state != "open":
            return
        self._finish_pending()
        for cam_meta in self._meta["cameras"]:
            cam = self._cams[cam_meta["id"]]
            cam.index_file.flush()
            os.fsync(cam.index_file.fileno())
            cam.index_file.close()
            cam_meta["frames"] = {
                "total": cam.done.next_index,
                "missing": cam.done.missing,
                "t_rel_first_ns": None if cam.done.first_t_ns is None else cam.done.first_t_ns - self._t0_ns,
                "t_rel_last_ns": None if cam.done.last_t_ns is None else cam.done.last_t_ns - self._t0_ns,
            }
        if self._digest is not None:
            for cam_id, cam in self._cams.items():
                self._digest.set_hash(cam_id, cam.done.digest)
            self._meta["sequence_digest"] = self._digest.to_meta()
        if self._capture is not None:
            self._meta["capture"] = self._capture
        self._meta["status"] = SESSION_ABORTED if aborted else SESSION_COMPLETE
        self._meta["closed_utc"] = format_utc(self._wall_clock())
        write_json_atomic(self._session_dir / SESSION_FILE, self._meta)
        self._state = "closed"

    def __enter__(self) -> Recorder:
        self.open()
        return self

    def __exit__(self, exc_type: object, *exc_info: object) -> None:
        self.close(aborted=exc_type is not None)


def record(
    source: FrameSource,
    data_root: Path | str,
    *,
    max_frames: int | None = None,
    **recorder_kwargs: Any,
) -> Path:
    """Öffnet `source`, schreibt alle (bzw. höchstens `max_frames`) Frames und gibt das
    Sitzungsverzeichnis zurück. Die Erfassungsstatistik der Quelle wird mitgespeichert,
    auch wenn die Aufnahme durch einen Fehler endet."""
    with source:
        recorder = Recorder(data_root, source.cameras, source.clock, **recorder_kwargs)
        with recorder:
            try:
                for frame in itertools.islice(source, max_frames):
                    recorder.write(frame)
            finally:
                source.close()  # erst schließen: Statistik ist dann endgültig
                recorder.set_capture(source.capture_summary())
    return recorder.session_dir


def _camera_meta(info: CameraInfo, dir_rel: str, index_rel: str, compression: int) -> dict:
    return {
        "id": info.camera_id,
        "position": info.position,
        "width": info.width,
        "height": info.height,
        "pixel_format": info.pixel_format,
        "fps_nominal": info.fps_nominal,
        "device": dict(info.device),
        "requested": dict(info.requested),
        "parameters": dict(info.parameters),
        "storage": {
            "format": STORAGE_PNG,
            "lossless": True,
            "png_compression": compression,
            "dir": dir_rel,
            "index": index_rel,
        },
        "frames": None,
    }


def _check_image(image: np.ndarray | None, info: CameraInfo) -> None:
    if not isinstance(image, np.ndarray):
        raise ValueError(f"{info.camera_id}: Bild fehlt bei Status 'ok'")
    if image.dtype != np.uint8 or image.shape != info.shape:
        raise ValueError(
            f"{info.camera_id}: Bild {image.shape}/{image.dtype} passt nicht zu {info.shape}/uint8"
        )
