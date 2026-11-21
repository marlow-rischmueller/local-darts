"""SIMULIERT: begrenzte Git-Metadaten ohne Hardware oder produktive Daten."""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from localdarts_vision.recording import format as fmt

SHA = "a" * 40


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8")


@pytest.mark.parametrize("kind", ["loose", "packed", "detached", "worktree", "missing",
                                  "broken", "oversize", "badref", "badsha", "badpacked",
                                  "oversize_packed", "badgitdir", "badcommon"])
def test_git_files(tmp_path, kind):
    root = tmp_path / "repo"
    git = root / ".git"
    put(git / "HEAD", "ref: refs/heads/main\n")
    expected = {"commit": SHA, "source": "git_files"}
    if kind == "loose":
        put(git / "refs/heads/main", SHA)
    elif kind == "packed":
        put(git / "packed-refs", "# pack-refs with: peeled\n" + SHA + " refs/heads/main\n")
    elif kind == "detached":
        put(git / "HEAD", SHA)
    elif kind == "worktree":
        actual = tmp_path / "common/worktrees/w"
        (git / "HEAD").unlink()
        git.rmdir()
        put(git, "gitdir: ../common/worktrees/w\n")
        put(actual / "HEAD", "ref: refs/heads/main\n")
        put(actual / "commondir", "../..\n")
        put(tmp_path / "common/packed-refs", SHA + " refs/heads/main\n")
    else:
        expected = None
        if kind == "missing":
            (git / "HEAD").unlink()
        elif kind == "broken":
            (git / "HEAD").write_bytes(b"\xff")
        elif kind == "oversize":
            put(git / "HEAD", SHA + " " * (1024 * 1024 + 1))
        elif kind == "badref":
            put(git / "HEAD", "ref: ../../outside")
        elif kind == "badsha":
            put(git / "refs/heads/main", "not-a-sha")
        elif kind == "badpacked":
            put(git / "packed-refs", "not-a-sha refs/heads/main\n")
        elif kind == "oversize_packed":
            put(git / "packed-refs", "#" * (1024 * 1024 + 1))
        elif kind == "badgitdir":
            (git / "HEAD").unlink()
            git.rmdir()
            put(git, "not a gitdir")
        elif kind == "badcommon":
            put(git / "commondir", "missing")
    assert fmt.detect_git_commit_files(root) == expected


@pytest.fixture
def fake_git(tmp_path, monkeypatch):
    """PATH-Skript: hängt selbst oder verlässt sich auf pipe-erbenden Enkel."""
    if os.name != "nt":
        pytest.skip("Windows-Skriptattrappe (Zielplattform)")
    # A script avoids unsigned test binaries rejected by Windows App Control.
    script = tmp_path / "fake_git.py"
    script.write_text('''import os, subprocess, sys, time
from pathlib import Path
marker = Path(os.environ["FAKE_GIT_MARKER"])
with marker.open("a") as stream:
    stream.write(str(os.getpid()) + "\\n")
mode = os.environ["FAKE_GIT_MODE"]
if sys.argv[1:] == ["child"]:
    import threading
    threading.Event().wait()
elif mode in ("ok", "clean"):
    print("a" * 40 if "rev-parse" in sys.argv else ("?? file" if mode == "ok" else ""))
else:
    subprocess.Popen([sys.executable, __file__, "child"])
    until = time.monotonic() + 3
    while len(marker.read_text().splitlines()) < 2 and time.monotonic() < until:
        time.sleep(.01)
    if mode != "orphan":
        import threading
        threading.Event().wait()
''', encoding="utf8")
    exe = tmp_path / "git.cmd"
    exe.write_text('@echo off\n"' + sys.executable + '" "' + str(script) + '" %*\n', encoding="utf8")
    marker = tmp_path / "pids"
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("FAKE_GIT_MARKER", str(marker))
    monkeypatch.setenv("FAKE_GIT_MODE", "hang")
    probe_env = os.environ.copy()
    probe_env["FAKE_GIT_MODE"] = "ok"
    probe = subprocess.run([str(exe), "rev-parse", "HEAD"], env=probe_env,
                           capture_output=True, text=True, timeout=3)
    assert probe.returncode == 0 and probe.stdout.strip() == SHA, (probe.returncode, probe.stderr)
    marker.unlink()
    yield marker
    # Cleanup even when testing the unfixed baseline; only PIDs of this fixture.
    if marker.exists():
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        for pid in marker.read_text().splitlines():
            handle = kernel.OpenProcess(1, False, int(pid))
            if handle:
                kernel.TerminateProcess(handle, 1)
                kernel.CloseHandle(handle)


def assert_gone(marker):
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    pids = marker.read_text().splitlines()
    assert len(pids) >= 2, "Enkel wurde nicht gestartet"
    for pid in pids:
        handle = kernel.OpenProcess(0x100000, False, int(pid))
        if handle:
            try:
                assert kernel.WaitForSingleObject(handle, 1500) == 0, f"Restprozess {pid}"
            finally:
                kernel.CloseHandle(handle)


@pytest.mark.parametrize("mode", ["hang", "orphan"])
def test_git_subprocess_deadline(fake_git, monkeypatch, mode, tmp_path):
    monkeypatch.setenv("FAKE_GIT_MODE", mode)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    started = time.monotonic()
    with (tmp_path / "output").open("w") as output:
        proc = subprocess.Popen([sys.executable, "-c",
                                 "from localdarts_vision.recording.format import detect_git_commit; "
                                 "assert detect_git_commit() is None"], env=env,
                                stdout=output, stderr=output)
        try:
            proc.wait(7)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(3)
    assert proc.returncode == 0, (tmp_path / "output").read_text()
    elapsed = time.monotonic() - started
    print(f"git mode={mode}: {elapsed:.3f}s")
    assert elapsed < 7
    assert_gone(fake_git)


@pytest.mark.parametrize("mode", ["ok", "clean"])
def test_git_subprocess_format_preserved(fake_git, monkeypatch, mode):
    monkeypatch.setenv("FAKE_GIT_MODE", mode)
    native = subprocess.Popen
    calls = []
    def checked(*args, **kwargs):
        calls.append(kwargs)
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert kwargs["close_fds"] is True
        assert kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW
        assert kwargs["creationflags"] & 0x4  # suspended until assigned to job
        assert kwargs["stdout"] != subprocess.PIPE
        return native(*args, **kwargs)
    monkeypatch.setattr(subprocess, "Popen", checked)
    assert fmt.detect_git_commit() == {"commit": SHA, "dirty": mode == "ok"}
    assert len(calls) == 2


def test_git_files_io_error_is_optional(tmp_path, monkeypatch):
    put(tmp_path / ".git/HEAD", SHA)
    def fail(*args, **kwargs):
        raise PermissionError("denied")
    monkeypatch.setattr(Path, "open", fail)
    assert fmt.detect_git_commit_files(tmp_path) is None
