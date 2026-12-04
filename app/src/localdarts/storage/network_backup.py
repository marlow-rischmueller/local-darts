"""Kopiert eine verifizierte lokale Generation mit ausschließlich exklusiven Schreibzugriffen."""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from . import backup
from .backup_paths import plain_path


class NoVerifiedGeneration(backup.BackupError):
    """Es gibt keine gültige lokale Kopiervorlage."""


class DestinationExists(backup.BackupError):
    """Der per Zeitstempel bestimmte Zielordner ist bereits belegt."""


class CopyMismatch(backup.BackupError):
    """Die vom Ziel zurückgelesenen Daten stimmen nicht mit der Vorlage überein."""


def _copy_file(source: Path, destination: Path, cancelled: backup.Cancellation) -> None:
    with plain_path(source).open("rb") as reader, destination.open("xb") as writer:
        while chunk := reader.read(1024 * 1024):
            backup._check_cancelled(cancelled)
            writer.write(chunk)
        writer.flush()
        os.fsync(writer.fileno())


def copy_latest(directory: Path, target: Path, now: datetime, cancelled: backup.Cancellation) -> int:
    if target.is_relative_to(directory):
        raise backup.BackupError("Netzziel liegt im lokalen Sicherungsbestand.")
    candidates = backup.list_backups(directory, full_check=False, cancelled=cancelled).valid
    for candidate in candidates:
        source = candidate.path
        verdict, manifest = backup._inspect(source, cancelled=cancelled)
        if verdict.ok:
            break
    else:
        raise NoVerifiedGeneration

    manifest_path = source / backup.MANIFEST_NAME
    manifest_bytes = plain_path(manifest_path).read_bytes()
    if json.loads(manifest_bytes) != manifest:
        raise backup.BackupError("Lokales Manifest wurde nach der Prüfung geändert.")
    entries = {**manifest["files"], backup.MANIFEST_NAME: {
        "sha256": hashlib.sha256(manifest_bytes).hexdigest(), "size": len(manifest_bytes),
    }}

    backup._check_cancelled(cancelled)
    destination = target / f"network-{now:%Y%m%d-%H%M%S-%f}"
    try:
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
    # Ein abgebrochener Lauf bleibt liegen. Nur die vollständige Hashliste kennzeichnet eine fertige Kopie.
    with (plain_path(destination) / "FERTIG.sha256").open("xb") as marker:
        marker.write("".join(lines).encode("utf-8"))
        marker.flush()
        os.fsync(marker.fileno())
    return sum(meta["size"] for meta in entries.values())
