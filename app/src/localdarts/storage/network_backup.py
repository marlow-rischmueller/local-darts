"""Kopiert eine verifizierte lokale Generation mit ausschließlich exklusiven Schreibzugriffen."""

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from . import backup
from .backup_paths import plain_path

MARKER_NAME = "FERTIG.sha256"


def is_complete(folder: Path) -> bool:
    """Prüft Abschluss, Hashlistenformat und Anzahl. Dateihashes separat gegen die Liste prüfen."""
    try:
        content = plain_path(folder / MARKER_NAME).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    lines = content.splitlines()
    if not content.endswith("\n") or len(lines) < 2:
        return False
    if lines[-1] != f"# VOLLSTÄNDIG {len(lines) - 1}":
        return False
    names = set()
    for line in lines[:-1]:
        match = re.fullmatch(r"[0-9a-f]{64}  (.+)", line)
        if match is None:
            return False
        name = match[1]
        if not all(backup._safe_name(part) for part in name.split("/")) or name.casefold() in names:
            return False
        names.add(name.casefold())
    return True


class NoVerifiedGeneration(backup.BackupError):
    """Es gibt keine gültige lokale Kopiervorlage."""


class DestinationExists(backup.BackupError):
    """Der per Zeitstempel bestimmte Zielordner ist bereits belegt."""


class CopyMismatch(backup.BackupError):
    """Die vom Ziel zurückgelesenen Daten stimmen nicht mit der Vorlage überein."""


def check_target(directory: Path, target: Path) -> None:
    """Rein lexikalische Prüfung vor jedem möglichen Schreibzugriff auf das Ziel."""
    if Path(os.path.abspath(target)).is_relative_to(Path(os.path.abspath(directory))):
        raise backup.BackupError("Netzziel liegt im lokalen Sicherungsbestand.")


def _copy_file(source: Path, destination: Path, cancelled: backup.Cancellation) -> None:
    backup._check_cancelled(cancelled)
    with plain_path(source).open("rb") as reader, destination.open("xb") as writer:
        while chunk := reader.read(1024 * 1024):
            backup._check_cancelled(cancelled)
            writer.write(chunk)
            backup._check_cancelled(cancelled)
        writer.flush()
        backup._check_cancelled(cancelled)
        os.fsync(writer.fileno())
        backup._check_cancelled(cancelled)


def latest_verified(directory: Path, cancelled: backup.Cancellation) -> tuple[Path, dict]:
    candidates = backup.list_backups(directory, full_check=False, cancelled=cancelled).valid
    for candidate in candidates:
        verdict, manifest = backup._inspect(candidate.path, cancelled=cancelled)
        if verdict.ok:
            return candidate.path, manifest
    raise NoVerifiedGeneration


def copy_latest(directory: Path, target: Path, now: datetime, cancelled: backup.Cancellation, *,
                verified: tuple[Path, dict] | None = None, run_id: int | None = None) -> int:
    check_target(directory, target)
    source, manifest = verified or latest_verified(directory, cancelled)
    manifest_path = source / backup.MANIFEST_NAME
    manifest_bytes = plain_path(manifest_path).read_bytes()
    if json.loads(manifest_bytes) != manifest:
        raise backup.BackupError("Lokales Manifest wurde nach der Prüfung geändert.")
    entries = {**manifest["files"], backup.MANIFEST_NAME: {
        "sha256": hashlib.sha256(manifest_bytes).hexdigest(), "size": len(manifest_bytes),
    }}

    backup._check_cancelled(cancelled)
    suffix = f"-{run_id}" if run_id is not None else ""
    destination = target / f"network-{now:%Y%m%d-%H%M%S-%f}{suffix}"
    try:
        # Restrisiko: Ein externer Junctiontausch zwischen Pfadprüfung und Zugriff bleibt möglich (TOCTOU).
        plain_path(target)
        destination.mkdir()
    except FileExistsError as exc:
        raise DestinationExists from exc

    # Originalstruktur für die bestehende Wiederherstellung erhalten.
    generation = destination / source.name
    generation.mkdir()
    parents = {parent for rel in entries for parent in Path(rel).parents if parent != Path(".")}
    if (source / backup.FILES_DIR).is_dir():
        parents.add(Path(backup.FILES_DIR))
    for parent in sorted(parents, key=lambda p: len(p.parts)):
        plain_path(generation / parent.parent)
        (generation / parent).mkdir()
    for rel in sorted(entries):
        backup._check_cancelled(cancelled)
        out = generation / rel
        plain_path(out.parent)
        _copy_file(source / rel, out, cancelled)

    lines = []
    for rel, meta in sorted(entries.items()):
        backup._check_cancelled(cancelled)
        if backup._sha256(plain_path(generation / rel), cancelled) != meta["sha256"]:
            raise CopyMismatch(f"Prüfsumme weicht ab: {rel}")
        lines.append(f'{meta["sha256"]}  {source.name}/{rel}\n')

    backup._check_cancelled(cancelled)
    # Ein sichtbarer Marker ist erst mit passendem Abschluss vollständig, siehe is_complete.
    lines.append(f"# VOLLSTÄNDIG {len(entries)}\n")
    content = "".join(lines).encode("utf-8")
    with (plain_path(destination) / MARKER_NAME).open("xb") as marker:
        backup._check_cancelled(cancelled)
        if marker.write(content) != len(content):
            raise backup.BackupError("Prüfdatei wurde unvollständig geschrieben.")
        marker.flush()
        # Restrisiko: Ein fsync-Fehler nach dem Schreiben kann einen gültigen Marker hinterlassen.
        os.fsync(marker.fileno())
    if not is_complete(destination):
        raise CopyMismatch("Prüfdatei ist unvollständig.")
    backup._check_cancelled(cancelled)
    return sum(meta["size"] for meta in entries.values())
