"""Tests for the Windows autostart tooling (F3.7a).

No test starts a server, a camera or a browser. Shortcuts are created only below
pytest tmp_path via -StartupDir; the real Startup folder is never touched.
Start-Live501.ps1 is exercised in plan mode and with a stubbed launcher. The health probe is
injected with the test-only environment variable LOCALDARTS_TEST_HEALTH
(up|down), see tools/LocalDarts.Common.ps1.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil

import pytest

from test_live501_tools import assert_ok, powershell, ps_literal

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
INSTALL = TOOLS / "Install-Verknuepfung.ps1"
COMMON = TOOLS / "LocalDarts.Common.ps1"
START = TOOLS / "Start-Live501.ps1"
POWERSHELL = shutil.which("powershell.exe") or shutil.which("powershell")
pytestmark = pytest.mark.skipif(os.name != "nt" or not POWERSHELL, reason="Windows PowerShell tools")

READ_LNK = r"""
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($args[0])
ConvertTo-Json -Compress -InputObject ([ordered]@{ target = $s.TargetPath; arguments = $s.Arguments;
    workdir = $s.WorkingDirectory; window = $s.WindowStyle })
"""


def run_install(tmp_path, target, *flags):
    code = ("$ErrorActionPreference = 'Stop'\n"
            "try { & " + ps_literal(INSTALL) + " @args; exit 0 } catch { [Console]::Error.WriteLine($_); exit 1 }\n")
    return powershell(tmp_path, code, "-ZielDir", target, *flags)


def read_lnk(tmp_path, path):
    result = powershell(tmp_path, READ_LNK, path)
    assert_ok(result)
    return json.loads(result.stdout)


def plan(tmp_path, health, *flags):
    code = ("$ErrorActionPreference = 'Stop'\n$env:LOCALDARTS_TEST_HEALTH = " + ps_literal(health)
            + "\ntry { & " + ps_literal(START) + " @args; exit 0 } catch { [Console]::Error.WriteLine($_); exit 1 }\n")
    result = powershell(tmp_path, code, "-PlanOnly", *flags)
    assert_ok(result)
    return json.loads(result.stdout[result.stdout.index("{"):])


@pytest.mark.parametrize("script", [INSTALL, COMMON, START], ids=["install", "common", "start"])
def test_shortcut_scripts_parse(tmp_path, script):
    code = r"""
$tokens = $null
$parseErrors = $null
[void][System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { $parseErrors | Out-String | Write-Error; exit 1 }
if (-not (Test-Path -LiteralPath $args[0] -PathType Leaf)) { exit 1 }
"""
    assert_ok(powershell(tmp_path, code, script))


def test_whatif_creates_nothing(tmp_path):
    startup = tmp_path / "startup"
    assert_ok(run_install(tmp_path, startup, "-WhatIf"))
    assert not startup.exists()
    startup.mkdir()
    assert_ok(run_install(tmp_path, startup, "-WhatIf"))
    assert list(startup.iterdir()) == []


@pytest.mark.parametrize("flags", [(), ("-Ziel", "Desktop"), ("-Ziel", "Autostart")],
                         ids=["default", "desktop", "autostart"])
def test_install_creates_exact_shortcut_and_is_idempotent(tmp_path, flags):
    target = tmp_path / "shortcuts"
    assert_ok(run_install(tmp_path, target, *flags))
    lnk = target / "LocalDarts.lnk"
    assert lnk.is_file()
    expected_args = ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File "'
                     + str(ROOT / "tools" / "Start-Live501.ps1") + '" -Live -OpenBrowser')
    first = read_lnk(tmp_path, lnk)
    assert first["target"].lower().endswith("powershell.exe")
    assert first["arguments"] == expected_args
    assert Path(first["workdir"]).resolve() == ROOT.resolve()
    assert first["window"] == 7
    assert_ok(run_install(tmp_path, target, *flags))
    assert [p.name for p in target.iterdir()] == ["LocalDarts.lnk"]
    assert read_lnk(tmp_path, lnk) == first


@pytest.mark.parametrize("destination", ["Desktop", "Autostart"])
def test_remove_deletes_only_localdarts_shortcut(tmp_path, destination):
    startup = tmp_path / "startup"
    startup.mkdir()
    (startup / "Other.lnk").write_bytes(b"other")
    (startup / "notes.txt").write_bytes(b"keep")
    flags = ("-Ziel", destination)
    assert_ok(run_install(tmp_path, startup, *flags, "-Remove"))  # nothing to remove: no error
    assert_ok(run_install(tmp_path, startup, *flags))
    assert_ok(run_install(tmp_path, startup, *flags, "-Remove", "-WhatIf"))
    assert (startup / "LocalDarts.lnk").exists()
    assert_ok(run_install(tmp_path, startup, *flags, "-Remove"))
    assert sorted(p.name for p in startup.iterdir()) == ["Other.lnk", "notes.txt"]
    assert (startup / "Other.lnk").read_bytes() == b"other"


def test_plan_without_new_switches_is_unchanged_behavior(tmp_path):
    for health in ("up", "down"):
        result = plan(tmp_path, health)
        assert result["startServer"] is True and result["openBrowser"] is False
        assert result["logFile"] is None


def test_plan_single_instance_and_browser(tmp_path):
    down = plan(tmp_path, "down", "-OpenBrowser", "-Port", "8123")
    assert down["startServer"] is True and down["openBrowser"] is True
    assert down["url"] == "http://127.0.0.1:8123/"
    up = plan(tmp_path, "up", "-OpenBrowser", "-Port", "8123")
    assert up["startServer"] is False and up["openBrowser"] is True
    assert up["logFile"] is None


def test_plan_log_file_is_timestamped_in_logdir_and_not_created(tmp_path):
    logs = tmp_path / "logs"
    result = plan(tmp_path, "down", "-LogDir", logs)
    assert Path(result["logFile"]).parent == logs
    assert re.fullmatch(r"server-\d{8}-\d{6}\.log", Path(result["logFile"]).name)
    assert not logs.exists()
    default = plan(tmp_path, "down", "-OpenBrowser", "-DataRoot", tmp_path / "data")
    assert Path(default["logFile"]).parent == tmp_path / "data" / "logs"


@pytest.mark.parametrize("code,waits", [(0, False), (130, False), (23, True)])
def test_server_exit_waits_only_on_errors(tmp_path, code, waits):
    script = ("$ErrorActionPreference = 'Stop'\n. " + ps_literal(COMMON) + "\n"
              "Complete-LocalDartsServer -ExitCode ([int]$args[0]) -LogFile $args[1] "
              "-WaitForKey { Write-Output 'TASTENABFRAGE' }\n")
    path = tmp_path / "server.log"
    result = powershell(tmp_path, script, code, path)
    assert_ok(result)
    assert ("TASTENABFRAGE" in result.stdout) == waits
    assert path.exists() == waits
    if waits:
        assert f"Exitcode {code}" in path.read_text(encoding="utf-8-sig")


def test_start_script_reports_failed_launcher_without_keyboard(tmp_path):
    script = r"""
Add-Type @'
using System;
public class LocalDartsConsoleProcess : IDisposable {
    public int Run(string python, string launcher, string[] arguments) { return 23; }
    public void Dispose() {}
}
'@
& START -DataRoot $args[0]
exit $LASTEXITCODE
""".replace("START", ps_literal(START))
    root = tmp_path / "data"
    result = powershell(tmp_path, script, root)
    assert result.returncode == 23, result.stdout + result.stderr
    assert "Fehler – Taste drücken" in result.stdout + result.stderr
    log_file, = (root / "logs").glob("server-*.log")
    assert "Exitcode 23" in log_file.read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("use_default_calibration", [False, True])
def test_start_passes_backup_paths_alongside_t5_log_file(tmp_path, use_default_calibration):
    script = r"""
Add-Type @'
using System;
public class LocalDartsConsoleProcess : IDisposable {
    public int Run(string python, string launcher, string[] arguments) {
        Console.WriteLine(String.Join("\n", arguments));
        return 0;
    }
    public void Dispose() {}
}
'@
$env:USERPROFILE = $args[3]
if ($args[4] -eq 'live') {
    & START -DataRoot $args[0] -LogDir $args[1] -Live
} else {
    & START -DataRoot $args[0] -LogDir $args[1] -CalibrationDir $args[2]
}
exit $LASTEXITCODE
""".replace("START", ps_literal(START))
    live = tmp_path / "custom" / "live501"
    logs = tmp_path / "logs"
    profile = tmp_path / "profile"
    calibration = (profile / "LocalDartsData" / "calibration" / "2026-11-06_abend"
                   if use_default_calibration else tmp_path / "calibration" / "active")
    for camera in ("S15", "S16", "S20"):
        folder = calibration / camera
        folder.mkdir(parents=True)
        for name in ("board.json", "board_reference.png"):
            (folder / name).touch()
    result = powershell(tmp_path, script, live, logs, calibration, profile,
                        "live" if use_default_calibration else "manual")
    assert_ok(result)
    args = result.stdout.splitlines()
    assert args[args.index("--data-dir") + 1] == str(live / "app")
    assert args[args.index("--data-root") + 1] == str(live.parent)
    assert args[args.index("--calibration-dir") + 1] == str(calibration)
    assert Path(args[args.index("--log-file") + 1]).parent == logs


@pytest.mark.parametrize("valid", [True, False])
def test_live_start_passes_pointer_and_keeps_server_available_without_legacy_directory(tmp_path, valid):
    script = r"""
Add-Type @'
using System;
public class LocalDartsConsoleProcess : IDisposable {
    public int Run(string python, string launcher, string[] arguments) {
        Console.WriteLine(String.Join("\n", arguments));
        return 0;
    }
    public void Dispose() {}
}
'@
$env:USERPROFILE = $args[1]
& START -DataRoot $args[0] -Live
exit $LASTEXITCODE
""".replace("START", ps_literal(START))
    live = tmp_path / "data" / "live501"
    profile = tmp_path / "profile"
    pointer = live.parent / "calibration" / "active.json"
    selected = pointer.parent / "selected"
    selected.mkdir(parents=True)
    pointer.write_text(json.dumps({"dir": "selected", "sha256": {"S15/board.json": "a" * 64}})
                       if valid else "{", encoding="utf-8")
    result = powershell(tmp_path, script, live, profile)
    assert_ok(result)
    args = result.stdout.splitlines()
    assert "--live-worker-arg=--calibration-pointer" in args
    assert f"--live-worker-arg={pointer}" in args
    legacy = profile / "LocalDartsData" / "calibration" / "2026-11-06_abend"
    assert f"--live-worker-arg={legacy}" in args
    assert args[args.index("--calibration-dir") + 1] == str(selected if valid else legacy)


def test_log_rotation_keeps_newest_ten_and_foreign_files(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    names = [f"server-20260101-0000{i:02d}.log" for i in range(11)]
    for name in names:
        (logs / name).write_text("x")
    (logs / "other.log").write_text("keep")
    (logs / "server-notes.txt").write_text("keep")
    (logs / "sub").mkdir()
    code = ". " + ps_literal(COMMON) + "\nRemove-OldServerLogs -LogDir $args[0] -Keep 10\n"
    assert_ok(powershell(tmp_path, code, logs))
    remaining = sorted(p.name for p in logs.iterdir())
    assert names[0] not in remaining
    assert all(name in remaining for name in names[1:])
    assert {"other.log", "server-notes.txt", "sub"} <= set(remaining)
    assert len(remaining) == 13


def test_live_start_resolves_relative_calibration_dir_against_current_location(tmp_path):
    # F3.6a Review 1 B3: ein relatives -CalibrationDir wird wie auf der Hauptlinie absolut weitergereicht.
    script = r"""
Add-Type @'
using System;
public class LocalDartsConsoleProcess : IDisposable {
    public int Run(string python, string launcher, string[] arguments) {
        Console.WriteLine(String.Join("\n", arguments));
        return 0;
    }
    public void Dispose() {}
}
'@
$env:USERPROFILE = $args[1]
Set-Location -LiteralPath $args[2]
& START -DataRoot $args[0] -CalibrationDir 'calib' -Live
exit $LASTEXITCODE
""".replace("START", ps_literal(START))
    live = tmp_path / "data" / "live501"
    workdir = tmp_path / "work"
    calibration = workdir / "calib"
    calibration.mkdir(parents=True)
    result = powershell(tmp_path, script, live, tmp_path / "profile", workdir)
    assert_ok(result)
    args = result.stdout.splitlines()
    assert f"--live-worker-arg={calibration}" in args
    assert args[args.index("--calibration-dir") + 1] == str(calibration)
