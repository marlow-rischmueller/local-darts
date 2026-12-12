"""Auswahl, Integrität und Metadaten der Kalibrierung beim Worker-Start."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from ..cameras.identity import REFERENCE_IMAGE
from .model import CALIBRATION_FILE, CalibrationError, CameraCalibration


def calibration_directory(pointer: Path, name: str) -> Path:
    if (not isinstance(name, str) or not name or name.endswith((".", " "))
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)):
        raise CalibrationError("dir muss ein Ordnername im Kalibrierstamm sein")
    if name.startswith(".") and name.lower().endswith(".tmp"):
        raise CalibrationError("Temporärer Fit-Ordner kann nicht aktiviert werden.")
    root = pointer.parent.resolve()
    directory = root / name
    if directory.resolve() != directory or not directory.is_dir():
        raise CalibrationError(f"Kalibrierordner nicht verwendbar: {name}")
    return directory


def _selection(fallback: Path, pointer: Path | None) -> tuple[Path, dict | None]:
    if pointer is None:
        return fallback, None
    try:
        raw = pointer.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        if not pointer.is_symlink():
            return fallback, None
        raise CalibrationError("Zeigerziel fehlt") from None
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise CalibrationError("JSON-Objekt erwartet")
    directory = calibration_directory(pointer, data.get("dir"))
    expected = data.get("sha256")
    if not isinstance(expected, dict) or not expected:
        raise CalibrationError("SHA256-Dateiliste fehlt")
    hashes = {}
    for file, digest in expected.items():
        relative = PurePosixPath(file.replace("\\", "/"))
        key = relative.as_posix()
        if (relative.is_absolute() or ".." in relative.parts or key in hashes
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest)):
            raise CalibrationError(f"ungültiger SHA256-Eintrag: {file}")
        hashes[key] = digest.lower()
    return directory, hashes


def _artifact_hashes(directory: Path) -> dict[str, str]:
    hashes = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink() or path.is_junction():
            raise CalibrationError(f"verknüpftes Kalibrierartefakt: {path.name}")
        if path.is_file():
            with path.open("rb") as stream:
                hashes[path.relative_to(directory).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return hashes


@contextmanager
def staged_pointer(pointer: Path, name: str):
    directory = calibration_directory(pointer, name)
    manifest = {"dir": directory.name, "sha256": _artifact_hashes(directory)}
    stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=pointer.parent,
                                         prefix=f".{pointer.name}-", suffix=".tmp", delete=False)
    pending = Path(stream.name)
    try:
        with stream:
            json.dump(manifest, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        yield pending
    finally:
        pending.unlink(missing_ok=True)


def _fingerprint(directory: Path, expected: dict | None) -> str:
    folders = tuple(directory.iterdir())
    if expected is not None:
        required = {f"{folder.name}/{file}" for folder in folders
                    if folder.is_dir() and not folder.name.startswith("_")
                    for file in (CALIBRATION_FILE, REFERENCE_IMAGE)}
        if missing := required - expected.keys():
            raise CalibrationError(f"SHA256 fehlt für {min(missing)}")

    hashes = _artifact_hashes(directory)
    for file, digest in (expected or {}).items():
        if hashes.get(file) != digest:
            raise CalibrationError(f"SHA256 stimmt nicht für {file}")
    canonical = json.dumps(hashes, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def select_calibration(fallback: Path, pointer: Path | None) -> tuple[Path, str]:
    try:
        directory, expected = _selection(fallback, pointer)
    except (CalibrationError, OSError, ValueError) as exc:
        raise CalibrationError(f"{pointer.name}: {exc}") from exc
    try:
        return directory, _fingerprint(directory, expected)
    except (CalibrationError, OSError) as exc:
        if expected is not None:
            raise CalibrationError(f"{pointer.name}: {exc}") from exc
        raise


def calibration_status(directory: Path, digest: str, calibrations: dict[str, CameraCalibration]) -> dict:
    created_at = max(cal.created_at for cal in calibrations.values())
    try:
        summary = json.loads((directory / "kalibrierung.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        summary = None
    if isinstance(summary, dict) and isinstance(summary.get("created_at"), str) and summary["created_at"]:
        created_at = summary["created_at"]

    cameras = {}
    for cid, cal in calibrations.items():
        fit = cal.metadata.get("fit")
        fit = fit if isinstance(fit, dict) else {}
        validation = fit.get("cross_validation")
        images = fit.get("image_rms_mm")
        image_errors = list(images.values()) if isinstance(images, dict) else []
        worst_image = (max(image_errors) if image_errors and all(
            type(value) in (int, float) and math.isfinite(value) and value >= 0 for value in image_errors
        ) else None)
        candidates = {
            "rms_px": cal.rms_px,
            "cv_rms_mm": validation.get("rms_mm") if isinstance(validation, dict) else None,
            "fit_rms_mm": fit.get("normal_rms_mm"),
            "image_rms_mm": worst_image,
        }
        cameras[cid] = {name: value for name, value in candidates.items()
                        if type(value) in (int, float) and math.isfinite(value)}
        folder = Path(cal.source).parent
        if folder.parent == directory and (folder / "overlay.png").is_file():
            cameras[cid]["overlay_dir"] = folder.name
    return {"dir": directory.name, "sha256": digest, "created_at": created_at, "cameras": cameras}
