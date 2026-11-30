"""Offline release tooling with local Git commits and a fake PK-09 CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

from test_autostart_tools import read_lnk
from test_live501_tools import assert_ok, powershell, ps_literal

TOOLS = Path(__file__).resolve().parents[2] / "tools"
pytestmark = pytest.mark.skipif(
    os.name != "nt" or not shutil.which("git") or not shutil.which("powershell.exe"),
    reason="Windows PowerShell and Git",
)

FAKE_SERVER = """
import json
from pathlib import Path
import sqlite3
import sys

args = sys.argv[1:]
if args == ["--help"]:
    sys.exit(SMOKE_STATUS)
assert "--pre-update-backup" in args, args
data = Path(args[args.index("--data-dir") + 1])
backups = data / "backups"
generation = backups / f"backup-fixture-{len(list(backups.glob('backup-*')))}"
generation.mkdir(parents=True)
with sqlite3.connect(data / "localdarts.db") as db:
    schema, = db.execute("SELECT value FROM schema_meta WHERE key = 'schema_version'").fetchone()
(generation / "manifest.json").write_text(json.dumps({"schema_version": int(schema), "reason": "pre-update"}))
print(generation)
"""
FAKE_RESTORE = """
from pathlib import Path
import sqlite3
import sys

args = sys.argv[1:]
data = Path(args[args.index("--data-dir") + 1])
assert "--overwrite" in args, args
assert Path(args[-2]).parent == data / "backups", args
with sqlite3.connect(data / "localdarts.db") as db:
    db.execute("UPDATE schema_meta SET value = '3' WHERE key = 'schema_version'")
(data / "restore-called").write_text("yes")
"""


class Releases:
    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.repo = tmp_path / "repo"
        self.base = tmp_path / "install root"
        self.data = tmp_path / "data"
        self.server_data = self.data / "live501" / "app"
        self.current = self.base / "current"
        self.repo.mkdir()
        self.server_data.mkdir(parents=True)
        with sqlite3.connect(self.server_data / "localdarts.db") as db:
            db.execute("CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT)")
            db.execute("INSERT INTO schema_meta VALUES ('schema_version', '3')")
        self.git("init")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        for component in ("app", "vision"):
            self.write(f"{component}/requirements.txt", "")
        self.write(".gitignore", ".venv/\n")
        self.write("app/src/localdarts/server.py", "SMOKE_STATUS = 0\n" + FAKE_SERVER)
        self.write("app/src/localdarts/storage/store.py", "SCHEMA_VERSION = 3\n")
        self.write("app/src/localdarts/storage/restore.py", FAKE_RESTORE)
        self.write("vision/src/localdarts_vision/__init__.py", "")
        for script in ("Start-Live501.ps1", "LocalDarts.Common.ps1"):
            self.write(f"tools/{script}", (TOOLS / script).read_text(encoding="utf-8-sig"))
        self.old = self.commit("old")
        self.write("product.txt", "new")
        self.write("app/src/localdarts/storage/store.py", "SCHEMA_VERSION = 4\n")
        self.new = self.commit("new")
        self.write("product.txt", "uncommitted")
        self.write("untracked.txt", "untracked")
        subprocess.run(
            [sys.executable, "-m", "venv", "--without-pip",
             self.repo / "app" / ".venv", self.repo / "vision" / ".venv"],
            check=True, capture_output=True,
        )

    def write(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def git(self, *args):
        result = subprocess.run(
            ["git", "-C", self.repo, *args], check=True, capture_output=True, text=True,
        )
        return result.stdout.strip()

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run(self, script, *args, confirm=False):
        code = (
            "$ErrorActionPreference = 'Stop'\n"
            f"$env:LOCALDARTS_INSTALL_ROOT = {ps_literal(self.base)}\n"
            f"$env:LOCALDARTS_DATA_DIR = {ps_literal(self.data)}\n"
            f"$env:USERPROFILE = {ps_literal(self.tmp / 'profile')}\n"
            f"Set-Location -LiteralPath {ps_literal(self.repo)}\n"
        )
        if confirm:
            code += "function Read-Host { 'JA' }\n"
        code += (f"try {{ & {ps_literal(TOOLS / script)} @args; exit 0 }} "
                 "catch { [Console]::Error.WriteLine($_); exit 1 }\n")
        return powershell(self.tmp, code, *args)

    def install(self, *args):
        return self.run("Install-LocalDarts.ps1", "-Ref", self.old, *args)

    def update(self, *args, confirm=False):
        return self.run("Update-LocalDarts.ps1", *args, confirm=confirm)

    def history(self):
        return json.loads((self.base / "history.json").read_text(encoding="utf-8-sig"))

    def migrate(self):
        with sqlite3.connect(self.server_data / "localdarts.db") as db:
            db.execute("UPDATE schema_meta SET value = '4' WHERE key = 'schema_version'")


@pytest.fixture
def releases(tmp_path):
    return Releases(tmp_path)


def test_install_archives_only_commit_and_uses_shared_venvs(releases):
    assert_ok(releases.install("-InstallRoot", releases.base))
    release = releases.current.resolve()
    assert release.parent == releases.base / "releases"
    tracked = set(releases.git("ls-tree", "-r", "--name-only", releases.old).splitlines())
    assert {p.relative_to(release).as_posix() for p in release.rglob("*") if p.is_file()} == tracked
    assert (releases.base / "venv" / "requirements.sha256").is_file()
    for component in ("app", "vision"):
        assert (releases.base / "venv" / component / "Scripts" / "python.exe").is_file()


def test_missing_repo_venv_leaves_no_active_release(releases):
    (releases.repo / "vision" / ".venv" / "Scripts" / "python.exe").unlink()
    assert releases.install().returncode != 0
    assert not releases.current.exists()


def test_changed_requirements_reject_update(releases):
    assert_ok(releases.install())
    old = releases.current.resolve()
    releases.write("app/requirements.txt", "a-new-dependency==1\n")
    ref = releases.commit("changed requirements")
    result = releases.update("-Ref", ref)
    assert result.returncode != 0
    assert "requirements" in (result.stdout + result.stderr).lower()
    assert releases.current.resolve() == old
    assert not (releases.base / "history.json").exists()


def test_update_with_held_server_lock_changes_nothing(releases):
    import msvcrt

    assert_ok(releases.install())
    old = releases.current.resolve()
    with (releases.server_data / "server.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        result = releases.update("-Ref", releases.new)
        assert result.returncode != 0
        assert "server" in (result.stdout + result.stderr).lower()
    assert releases.current.resolve() == old
    assert not (releases.server_data / "backups").exists()
    assert not (releases.base / "history.json").exists()
    assert list((releases.base / "releases").iterdir()) == [old]


def test_update_changes_current_and_records_backup(releases):
    assert_ok(releases.install())
    old = releases.current.resolve()
    (releases.server_data / "server.lock").touch()  # The PK-09 lock file is permanent.
    assert_ok(releases.update("-Ref", releases.new))
    assert (releases.current / "product.txt").read_text() == "new"
    entry, = releases.history()
    assert Path(entry["old"]) == old
    assert Path(entry["new"]) == releases.current.resolve()
    assert entry["time"]
    manifest = Path(entry["backup"]) / "manifest.json"
    assert manifest.parent.parent == releases.server_data / "backups"
    assert json.loads(manifest.read_text())["reason"] == "pre-update"


@pytest.mark.parametrize("migrated", [False, True])
def test_rollback_checks_actual_db_and_requires_confirmed_restore(releases, migrated):
    assert_ok(releases.install())
    old = releases.current.resolve()
    assert_ok(releases.update("-Ref", releases.new))
    new = releases.current.resolve()
    if migrated:
        releases.migrate()
        assert releases.update("-Ref", releases.old).returncode != 0
        assert releases.current.resolve() == new
        assert releases.update("-Rollback").returncode != 0
        assert releases.current.resolve() == new
        assert releases.update("-Rollback", "-RestoreData").returncode != 0
        assert releases.current.resolve() == new
        assert not (releases.server_data / "restore-called").exists()
        assert_ok(releases.update("-Rollback", "-RestoreData", confirm=True))
        assert (releases.server_data / "restore-called").is_file()
    else:
        assert_ok(releases.update("-Rollback"))
        assert not (releases.server_data / "restore-called").exists()
    assert releases.current.resolve() == old


def test_failed_smoke_leaves_release_incomplete_and_current_unchanged(releases):
    assert_ok(releases.install())
    old = releases.current.resolve()
    releases.write("app/src/localdarts/server.py", "SMOKE_STATUS = 19\n" + FAKE_SERVER)
    broken = releases.commit("broken smoke")
    assert releases.update("-Ref", broken).returncode != 0
    assert releases.current.resolve() == old
    incomplete, = set((releases.base / "releases").iterdir()) - {old}
    assert (incomplete / ".incomplete").is_file()
    assert not (releases.base / "history.json").exists()


def test_shortcut_uses_stable_current_path(releases):
    assert_ok(releases.install())
    destination = releases.tmp / "shortcuts"
    assert_ok(releases.run("Install-Verknuepfung.ps1", "-ZielDir", destination))
    shortcut = read_lnk(releases.tmp, destination / "LocalDarts.lnk")
    assert f'"{releases.current / "tools" / "Start-Live501.ps1"}"' in shortcut["arguments"]
    assert Path(shortcut["workdir"]) == releases.current


def test_second_update_appends_history_and_rolls_back_one_step(releases):
    assert_ok(releases.install())
    assert_ok(releases.update("-Ref", releases.new))
    second = releases.current.resolve()
    releases.write("product.txt", "third")
    third = releases.commit("third")
    assert_ok(releases.update("-Ref", third))
    history = releases.history()
    assert len(history) == 2
    assert Path(history[0]["new"]) == Path(history[1]["old"]) == second
    assert Path(history[1]["new"]) == releases.current.resolve()
    assert_ok(releases.update("-Rollback"))
    assert releases.current.resolve() == second


def test_start_loads_active_source_with_the_shared_app_venv(releases):
    assert_ok(releases.install())
    assert_ok(releases.update("-Ref", releases.new))
    code = """
Add-Type @'
using System;
public class LocalDartsConsoleProcess : IDisposable {
    public int Run(string python, string launcher, string[] arguments) {
        Console.WriteLine(launcher);
        Console.WriteLine(Environment.GetEnvironmentVariable("PYTHONPATH"));
        return 0;
    }
    public void Dispose() {}
}
'@
& START -InstallRoot $args[0] -DataRoot $args[1]
exit $LASTEXITCODE
""".replace("START", ps_literal(TOOLS / "Start-Live501.ps1"))
    result = powershell(releases.tmp, code, releases.base, releases.data / "live501")
    assert_ok(result)
    assert str(releases.base / "venv" / "app" / "Scripts" / "python.exe") in result.stdout
    assert str(releases.current.resolve() / "app" / "src") in result.stdout
