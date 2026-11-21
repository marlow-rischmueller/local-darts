"""Best-effort commit metadata using bounded local file reads only."""
from pathlib import Path
import os
import re
import stat

_MAX_FILE = 1024 * 1024
_SHA = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\Z")


def _read(path: Path) -> str:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if os.name != "nt":
        flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_FILE:
            raise ValueError("Git metadata is not a bounded regular file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(_MAX_FILE + 1)
    finally:
        os.close(fd)
    if len(raw) > _MAX_FILE:
        raise ValueError("Git metadata too large")
    return raw.decode("utf8").rstrip("\r\n")


def _valid_ref(ref: str) -> bool:
    return (ref.startswith("refs/") and not ref.endswith(".") and ".." not in ref
            and "@{" not in ref
            and not any(ord(c) <= 32 or ord(c) == 127 or c in "~^:?*[\\" for c in ref)
            and all(part and not part.startswith(".") and not part.endswith(".lock")
                    for part in ref.split("/")))


def _inside(path: Path, boundary: Path) -> Path:
    resolved = Path(os.path.realpath(path))
    resolved.relative_to(boundary)  # ValueError: symlink/junction escapes the Git directory
    return resolved


def detect_git_commit_files(start: Path | None = None) -> dict[str, str] | None:
    """Return {commit, source: git_files}, or None for absent/invalid metadata.

    No index scan, dirty flag, subprocess, ref recursion or retry. Paths are
    anchored to this module (not cwd), unless explicitly supplied for testing.
    """
    try:
        here = Path(start if start is not None else __file__).resolve()
        if here.is_file():
            here = here.parent
        for root in (here, *here.parents):
            git = root / ".git"
            if git.exists():
                break
        else:
            return None
        if git.is_file():
            pointer = _read(git)
            if not pointer.startswith("gitdir: ") or "\n" in pointer:
                return None
            git = root / pointer[8:]
        git = Path(os.path.realpath(git))
        head = _read(git / "HEAD")
        if _SHA.fullmatch(head):
            return {"commit": head.lower(), "source": "git_files"}
        if not head.startswith("ref: "):
            return None
        ref = head[5:]
        if not _valid_ref(ref):
            return None
        common = git
        if (git / "commondir").exists():
            pointer = _read(git / "commondir")
            if not pointer or "\n" in pointer:
                return None
            common = Path(os.path.realpath(git / pointer))
        for directory in dict.fromkeys((git, common)):
            loose = _inside(directory / ref, directory)
            if loose.exists():
                commit = _read(loose)
                return {"commit": commit.lower(), "source": "git_files"} if _SHA.fullmatch(commit) else None
        for line in _read(_inside(common / "packed-refs", common)).splitlines():
            if line.startswith(("#", "^")) or not line:
                continue
            parts = line.split(" ")
            if len(parts) != 2 or not _SHA.fullmatch(parts[0]):
                return None
            if parts[1] == ref:
                return {"commit": parts[0].lower(), "source": "git_files"}
    except (OSError, ValueError, RuntimeError):
        return None
    return None
