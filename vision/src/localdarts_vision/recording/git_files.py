"""Best-effort commit metadata using bounded local file reads only."""
from pathlib import Path
import re
import stat

_MAX_FILE = 1024 * 1024
_SHA = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\Z")
_REF = re.compile(r"refs/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\Z")


def _read(path: Path) -> str:
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_FILE:
        raise ValueError("Git metadata is not a bounded regular file")
    with path.open("rb") as stream:
        raw = stream.read(_MAX_FILE + 1)
    if len(raw) > _MAX_FILE:
        raise ValueError("Git metadata too large")
    return raw.decode("utf8").strip()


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
            git = (root / pointer[8:]).resolve()
        head = _read(git / "HEAD")
        if _SHA.fullmatch(head):
            return {"commit": head.lower(), "source": "git_files"}
        if not head.startswith("ref: "):
            return None
        ref = head[5:]
        if not _REF.fullmatch(ref) or ".." in ref or "@{" in ref:
            return None
        common = git
        if (git / "commondir").exists():
            pointer = _read(git / "commondir")
            if not pointer or "\n" in pointer:
                return None
            common = (git / pointer).resolve()
        for directory in dict.fromkeys((git, common)):
            loose = directory / ref
            if loose.exists():
                commit = _read(loose)
                return {"commit": commit.lower(), "source": "git_files"} if _SHA.fullmatch(commit) else None
        for line in _read(common / "packed-refs").splitlines():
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
