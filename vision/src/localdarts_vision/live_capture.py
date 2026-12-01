"""Opt-in live test evidence, never ground truth and never an automatic score evaluation.

Original frames and calibration are immutable. A capture becomes usable only after
all six PNGs have been read back and its directory has been published. Unfinished
directories remain visibly named .partial; no existing data is replaced.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import re
import sys
import threading
from datetime import timedelta
from enum import Enum
from pathlib import Path
from uuid import uuid4

import numpy as np

from . import __version__
from .cli import find_git_root
from .recording.format import decode_png, detect_git_commit_files, encode_png, format_utc, utc_now


class CaptureError(RuntimeError):
    """Evidence could not be saved completely; automatic forwarding must pause."""


def json_value(value):
    """Diagnostics contain dataclasses, enums and numpy scalars, but no image arrays."""
    if dataclasses.is_dataclass(value):
        return {f.name: json_value(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Enum):
        return value.name
    if isinstance(value, dict):
        return {str(k): json_value(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_value(v) for v in value]
    if isinstance(value, np.generic):
        return json_value(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Unsupported diagnostic value: {type(value).__name__}")


def _json(data) -> bytes:
    return (json.dumps(json_value(data), ensure_ascii=True, allow_nan=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("utf8")


def read_capture_journal(path: Path):
    """Read records with their line numbers and original bytes for hash verification."""
    with path.open("rb") as stream:
        for line_no, raw in enumerate(stream, 1):
            try:
                row = json.loads(raw.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                if raw.endswith(b"\n"):
                    raise ValueError(f"{path}:{line_no}: {exc}") from exc
                print(f"Hinweis {path}:{line_no} – unvollständige Schlusszeile ignoriert.", file=sys.stderr)
                break
            yield line_no, raw, row


def _write_new(path: Path, data: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


class CaptureStore:
    def __init__(self, root: Path, calibration_dir: Path, camera_ids, *, run_id: str | None = None, config=None):
        root = Path(root).expanduser().resolve()
        if find_git_root(root) is not None:
            raise CaptureError(f"Testdatenverzeichnis liegt im Git-Repository: {root}")
        self.run_id = run_id or (format_utc(utc_now()).replace(":", "").replace(".", "-") + "-" + uuid4().hex)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", self.run_id):
            raise CaptureError("Ungültige run_id")
        self.camera_ids = tuple(sorted(camera_ids))
        if len(self.camera_ids) != 3 or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", c)
                                            for c in self.camera_ids):
            raise CaptureError("Testdatenerfassung braucht drei sichere Kamera-IDs")
        root.mkdir(parents=True, exist_ok=True)
        self.run_dir = root / self.run_id
        self.run_dir.mkdir()  # Deliberately fail on collision, never resume/overwrite.
        self._lock = threading.Lock()
        self._previous_hash = None
        self._event_seq = 0
        hashes = {}
        for cid in self.camera_ids:
            source = Path(calibration_dir) / cid
            destination = self.run_dir / "calibration" / cid
            destination.mkdir(parents=True)
            for name in ("board.json", "board_reference.png", "baseline.json", "fit-report.json", "overlay.png"):
                path = source / name
                if name in ("board.json", "board_reference.png") or path.exists():
                    raw = path.read_bytes()
                    target = destination / name
                    _write_new(target, raw)
                    hashes[target.relative_to(self.run_dir).as_posix()] = hashlib.sha256(raw).hexdigest()
        _write_new(self.run_dir / "run.json", _json({
            "schema": "localdarts.live-test-run/1", "run_id": self.run_id,
            "created_at": format_utc(utc_now()), "worker": __version__, "git": detect_git_commit_files(),
            "ground_truth": None, "warning": "Unbewertete Live-Testdaten; Erkennung ist keine Ground Truth.",
            "camera_ids": self.camera_ids, "calibration_files": hashes,
            "config": config,
        }))
        _write_new(self.run_dir / "events.jsonl", b"")

    def journal(self, direction: str, message: dict) -> None:
        with self._lock:
            record = {"event_seq": self._event_seq + 1, "at": format_utc(utc_now()),
                      "direction": direction, "message": message, "prev_sha256": self._previous_hash}
            raw = _json(record)
            try:
                with (self.run_dir / "events.jsonl").open("ab") as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
            except OSError as exc:
                raise CaptureError(f"Ereignisprotokoll nicht schreibbar: {exc}") from exc
            self._event_seq += 1
            self._previous_hash = hashlib.sha256(raw).hexdigest()

    def publish(self, *, binding, seq, before, after, detection, context, before_at, after_at,
                cameras, compensation, before_metadata=None, after_metadata=None, cancelled=None,
                worker_clock=None) -> dict:
        """worker_clock nur übergeben, wenn after_at aus derselben Uhr stammt."""
        capture_id = f"binding-{binding}-seq-{seq}"
        target = self.run_dir / capture_id
        staging = self.run_dir / (capture_id + ".partial")
        try:
            if target.exists():
                raise FileExistsError(target)
            staging.mkdir()
            frames = {}
            for kind, images in (("before", before), ("after", after)):
                if set(images) != set(self.camera_ids):
                    raise CaptureError(f"Unvollständige {kind}-Originalbilder")
                frames[kind] = {}
                for cid in self.camera_ids:
                    if cancelled is not None and cancelled():
                        raise CaptureError("Aufnahme bei Stopp abgebrochen; Originalbilder bleiben .partial")
                    image = images[cid]
                    raw = encode_png(image, compression=1)
                    path = staging / f"{kind}-{cid}.png"
                    _write_new(path, raw)
                    decoded = decode_png(path.read_bytes())
                    if decoded is None or not np.array_equal(decoded, image):
                        raise CaptureError(f"PNG-Prüfung fehlgeschlagen: {path}")
                    frames[kind][cid] = {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest(),
                                         "shape": list(image.shape), "dtype": str(image.dtype)}
            worker_now = worker_clock() if worker_clock is not None else None
            captured_at = utc_now()
            data = {"schema": "localdarts.live-test-capture/1", "run_id": self.run_id,
                    "capture_id": capture_id, "binding": binding, "seq": seq,
                    "captured_at": format_utc(captured_at), "ground_truth": None,
                    "before_at": before_at, "after_at": after_at,
                    "timestamp_basis": "monotonic worker receipt; per-camera source times when available",
                    "before_metadata": before_metadata, "after_metadata": after_metadata,
                    "frames": frames, "detection": detection, "context": context,
                    "cameras": cameras, "compensation": compensation}
            if type(worker_now) in (int, float) and type(after_at) in (int, float):
                try:
                    age = worker_now - after_at
                    if math.isfinite(age) and age >= 0:
                        data["after_at_utc"] = format_utc(captured_at - timedelta(seconds=age))
                except OverflowError:
                    pass  # Kein darstellbarer UTC-Zeitpunkt.
            _write_new(staging / "capture.json", _json(data))
            if cancelled is not None and cancelled():
                raise CaptureError("Aufnahme bei Stopp abgebrochen; Originalbilder bleiben .partial")
            staging.rename(target)
        except Exception as exc:  # codec errors and disk errors are equally incomplete evidence
            raise CaptureError(f"Originalbilder nicht vollständig gespeichert: {exc}") from exc
        return {"run_id": self.run_id, "capture_id": capture_id, "binding": binding, "seq": seq,
                "path": str(target)}
