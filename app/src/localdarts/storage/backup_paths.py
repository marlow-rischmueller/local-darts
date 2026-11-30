"""Dateisystemgrenzen für Sicherung, Transport und Diagnose."""

import os
import stat
from pathlib import Path


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def plain_path(path: Path) -> Path:
    """Prüft auch Vorfahren, ohne symbolischen Links oder Junctions zu folgen."""
    path = Path(os.path.abspath(path))
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            break
        if is_link(info):
            raise OSError(f"Verknüpfung nicht zulässig: {part}")
    return path


def tree_files(directory: Path):
    """Liefert nur reguläre Dateien aus einem Baum ohne Verknüpfungen."""
    for entry in sorted(directory.iterdir()):
        info = entry.lstat()
        if is_link(info):
            raise OSError(f"Verknüpfung nicht zulässig: {entry}")
        if stat.S_ISDIR(info.st_mode):
            yield from tree_files(entry)
        elif stat.S_ISREG(info.st_mode):
            yield entry
        else:
            raise OSError(f"Keine reguläre Datei: {entry}")
