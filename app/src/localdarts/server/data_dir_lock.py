"""Exklusive OS-Sperre für eine Serverinstanz je Datenstamm."""

import errno
import os
from pathlib import Path
from typing import BinaryIO

from localdarts.storage import StorageError
from localdarts.storage.backup_paths import plain_path


class DataDirInUseError(StorageError):
    """Die Sperrdatei ist durch eine andere Instanz belegt."""


def lock_data_dir(data_dir: Path, *, name: str = "server.lock") -> BinaryIO:
    """Hält die Sperre auf der permanenten Sperrdatei bis zum Schließen des Handles."""
    data_dir = data_dir.resolve()
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        path = data_dir / name
        plain_path(path)
        handle = path.open("a+b")
    except OSError as exc:
        raise StorageError(f"Datenstamm-Sperrdatei nicht zu öffnen ({data_dir}): {exc}") from exc
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            if name == "server.lock":
                raise DataDirInUseError(
                    f"Datenstamm wird bereits verwendet ({data_dir}). Ein Server oder dessen Export läuft noch."
                ) from exc
            raise DataDirInUseError(f"Ordner wird bereits verwendet ({data_dir}, {name}).") from exc
        raise StorageError(f"Datenstamm kann nicht gesperrt werden ({data_dir}): {exc}") from exc
    return handle
