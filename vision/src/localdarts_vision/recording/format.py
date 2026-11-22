"""Konstanten und Hilfsfunktionen des Aufnahmeformats v1 (siehe docs/formats/recording-v1.md).

Hier liegt alles, was Recorder und Replay gemeinsam brauchen: Namen und Versionen,
sichere relative Pfade, PNG-Kodierung, atomares Schreiben und Zeitformate.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import cv2
import numpy as np

from .git_files import detect_git_commit_files
from .git_process import git_output

FORMAT_NAME = "localdarts-recording"
FORMAT_VERSION = 1

SESSION_FILE = "session.json"
INDEX_FILE = "frames.csv"
INDEX_COLUMNS = ("frame_index", "status", "t_mono_ns", "t_rel_ns", "file")

# Lebenszyklus einer Sitzung (Feld `status` in session.json).
SESSION_RECORDING = "recording"  # noch offen oder Recorder abgestürzt
SESSION_COMPLETE = "complete"  # regulär abgeschlossen
SESSION_ABORTED = "aborted"  # nach einem Fehler sauber geschlossen; Daten konsistent
SESSION_STATUSES = (SESSION_RECORDING, SESSION_COMPLETE, SESSION_ABORTED)

# Zweck einer Aufnahme: Referenzaufnahmen müssen verlustfrei gespeichert sein.
PURPOSE_REFERENCE = "reference"
PURPOSE_DIAGNOSTIC = "diagnostic"
PURPOSES = (PURPOSE_REFERENCE, PURPOSE_DIAGNOSTIC)

STORAGE_PNG = "png"
DEFAULT_PNG_COMPRESSION = 3

# Optionale Prüfsumme je Kamera über Bildnummer, Status, Zeitstempel und Bilddaten
# (Feld `sequence_digest` in session.json, siehe Format §3a).
DIGEST_ALGORITHM = "sha256-frames-v1"

_UTC_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
# Jeder Pfadbestandteil: konservativer, auf allen Dateisystemen gültiger Zeichensatz.
_PATH_PART_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]*$")


class RecordingError(Exception):
    """Basisklasse aller Fehler beim Aufnehmen oder Wiedergeben."""


class RecordingFormatError(RecordingError):
    """Aufnahme ist beschädigt, unvollständig oder entspricht nicht dem Format."""


class IncompleteRecordingError(RecordingFormatError):
    """Sitzung wurde nicht regulär abgeschlossen (z. B. Absturz während der Aufnahme)."""


def relative_path(*parts: str) -> str:
    """Baut einen relativen Pfad im Format (immer `/` als Trenner) und prüft ihn."""
    rel = "/".join(parts)
    check_relative_path(rel)
    return rel


def check_relative_path(rel: object) -> PurePosixPath:
    """Prüft, dass `rel` ein sicherer relativer Pfad innerhalb des Aufnahmeverzeichnisses ist.

    Abgelehnt werden u. a. absolute Pfade, Laufwerksbuchstaben, Backslashes, `..`, leere
    Bestandteile und Zeichen außerhalb von `[A-Za-z0-9._-]`.
    """
    if not isinstance(rel, str) or not rel:
        raise RecordingFormatError(f"Pfad muss eine nicht leere Zeichenkette sein: {rel!r}")
    if "\\" in rel or rel.startswith("/") or ":" in rel:
        raise RecordingFormatError(f"Pfad ist nicht relativ bzw. nicht plattformneutral: {rel!r}")
    path = PurePosixPath(rel)
    if str(path) != rel:
        raise RecordingFormatError(f"Pfad ist nicht normalisiert: {rel!r}")
    for part in path.parts:
        if part in (".", "..") or not _PATH_PART_RE.fullmatch(part):
            raise RecordingFormatError(f"Unzulässiger Pfadbestandteil {part!r} in {rel!r}")
    return path


def resolve_relative_path(session_dir: Path, rel: object) -> Path:
    """Wandelt einen relativen Formatpfad in einen plattformspezifischen Pfad unter `session_dir`."""
    return session_dir.joinpath(*check_relative_path(rel).parts)


def frame_file_name(index: int) -> str:
    return f"{index:08d}.png"


def format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ValueError("Zeitpunkt muss eine Zeitzone haben (UTC erwartet)")
    return dt.astimezone(timezone.utc).strftime(_UTC_FORMAT)


def parse_utc(value: object) -> datetime:
    if not isinstance(value, str):
        raise RecordingFormatError(f"UTC-Zeitpunkt erwartet, nicht {value!r}")
    try:
        return datetime.strptime(value, _UTC_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise RecordingFormatError(f"Ungültiger UTC-Zeitpunkt {value!r}") from exc


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def encode_png(image: np.ndarray, compression: int = DEFAULT_PNG_COMPRESSION) -> bytes:
    ok, buf = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, compression])
    if not ok:
        raise RecordingError("PNG-Kodierung fehlgeschlagen")
    return buf.tobytes()


def decode_png(data: bytes) -> np.ndarray | None:
    """Dekodiert PNG-Daten unverändert (Kanalzahl und Bittiefe bleiben erhalten)."""
    if not data:
        return None
    return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)


# Dateien werden über Python gelesen/geschrieben und nur im Speicher kodiert
# (cv2.imencode/imdecode), weil cv2.imread/imwrite unter Windows keine Nicht-ASCII-Pfade
# unterstützen.
def write_bytes_atomic(path: Path, data: bytes, *, fsync: bool = False) -> None:
    """Schreibt erst in eine temporäre Datei und benennt sie dann um (kein halbes Bild)."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        if fsync:
            fh.flush()
            os.fsync(fh.fileno())
    os.replace(tmp, path)


def write_json_atomic(path: Path, obj: Any) -> None:
    text = json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    write_bytes_atomic(path, text.encode("utf-8"), fsync=True)


class SequenceDigest:
    """Laufende SHA-256-Prüfsumme je Kamera über die Frames in Bildnummernreihenfolge.

    Je Frame gehen Bildnummer, Status, Zeitstempel, Form und Datentyp sowie die rohen
    Bilddaten ein. Gleiche Prüfsumme beim Aufnehmen und beim Replay belegt also identische
    Reihenfolge, identische Zeitstempel und bitgenau identische Bilder je Kamera. Die
    Verschränkung der Kameras untereinander geht bewusst nicht ein (bei gleichen
    Zeitstempeln ist sie nicht eindeutig).
    """

    algorithm = DIGEST_ALGORITHM

    def __init__(self, camera_ids: Any) -> None:
        self._hashes = {cam: hashlib.sha256() for cam in camera_ids}

    def update(self, frame: Any) -> None:
        self._feed(self._hashes[frame.camera_id], frame)

    @classmethod
    def advanced(cls, h: Any, frame: Any) -> Any:
        """Kopie von `h` nach `frame`; `h` selbst bleibt unverändert (Recorder, D1)."""
        h = h.copy()
        cls._feed(h, frame)
        return h

    def set_hash(self, camera_id: str, h: Any) -> None:
        self._hashes[camera_id] = h

    def current(self, camera_id: str) -> Any:
        return self._hashes[camera_id]

    @staticmethod
    def _feed(h: Any, frame: Any) -> None:
        image = frame.image
        if image is None:
            h.update(f"{frame.index},{frame.status},{frame.t_mono_ns}\n".encode("ascii"))
            return
        shape = "x".join(str(n) for n in image.shape)
        h.update(f"{frame.index},{frame.status},{frame.t_mono_ns},{shape},{image.dtype.str}\n"
                 .encode("ascii"))
        h.update(np.ascontiguousarray(image))

    def hexdigests(self) -> dict[str, str]:
        return {cam: h.hexdigest() for cam, h in self._hashes.items()}

    def to_meta(self) -> dict[str, Any]:
        return {"algorithm": self.algorithm, "cameras": self.hexdigests()}


def host_info() -> dict[str, str]:
    """Plattform- und Bibliotheksversionen. Bewusst ohne Hostnamen und Benutzernamen."""
    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "opencv": cv2.__version__,
    }


def detect_git_commit() -> dict[str, Any] | None:
    """Git-Commit des Werkzeugs, falls aus einem Git-Checkout ausgeführt; sonst `None`."""
    here = Path(__file__).resolve().parent
    deadline = time.monotonic() + 5

    def git(*args: str) -> str:
        executable = shutil.which("git")
        if executable is None:
            raise FileNotFoundError("git")
        return git_output([executable, "-C", str(here), *args], deadline)

    try:
        commit = git("rev-parse", "HEAD")
        if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", commit):
            return None
        dirty = bool(git("status", "--porcelain"))  # inkl. unversionierter, nicht ignorierter Dateien
    except (OSError, subprocess.SubprocessError):
        return None
    return {"commit": commit, "dirty": dirty}
