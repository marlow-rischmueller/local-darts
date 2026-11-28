"""Isolierte Tests für den HW1-Starter. Win32-Prozessliste und Kamerazugriff sind abgefangen."""
from __future__ import annotations

import os
import shutil

import pytest

from test_live501_tools import ROOT, assert_ok, powershell, ps_literal

START = ROOT / "tools" / "Start-HwSitzung.ps1"
COMMON = ROOT / "tools" / "LocalDarts.Common.ps1"
pytestmark = pytest.mark.skipif(os.name != "nt" or not shutil.which("powershell.exe"),
                                reason="Windows PowerShell tools")


def run_start(tmp_path, prelude, *flags):
    code = (prelude + "\ntry { & " + ps_literal(START)
            + " @args; exit $LASTEXITCODE } catch { [Console]::Error.WriteLine($_); exit 1 }")
    return powershell(tmp_path, code, *flags)


def test_hw1_plan_prints_all_steps_without_probing_processes(tmp_path):
    root = tmp_path / "Daten mit Leerzeichen"
    result = run_start(tmp_path, r"""
function global:Get-CimInstance { throw 'Prozessliste im Planmodus abgefragt' }
""", "-PlanOnly", "-DataRoot", root, "-CalibrationDir", root / "fehlt")
    assert_ok(result)
    assert result.stdout.count("=== Schritt ") == 14
    assert "Schritt 14/14 (A14)" in result.stdout
    assert "überspringt" in result.stdout
    assert not root.exists()


@pytest.mark.parametrize("command", [
    r'"C:\Python\python.exe" -m "localdarts.server" --port 19191 "--live"',
    r'C:\Python\python.exe -m localdarts_vision.live --calibration-dir C:\data\calibration',
])
def test_hw1_refuses_live_process_before_launch(tmp_path, command):
    code = """
function global:Get-CimInstance {
    [pscustomobject]@{ ProcessId = 15432; CommandLine = COMMAND }
}
function global:Stop-Process { throw 'Werkzeug darf keinen Prozess beenden' }
function global:Test-Path { throw 'Live-Konflikt muss vor dem Python-Aufruf abbrechen' }
""".replace("COMMAND", ps_literal(command))
    result = run_start(tmp_path, code)
    assert result.returncode != 0
    assert "15432" in result.stderr and "regulaer beenden" in result.stderr


def test_hw1_process_probe_ignores_manual_server_and_module_prefix(tmp_path):
    code = r"""
function global:Get-CimInstance {
    [pscustomobject]@{ ProcessId = 1122; CommandLine = 'python -m localdarts.server --port 8765 --live-python unused' }
    [pscustomobject]@{ ProcessId = 3344; CommandLine = 'python -m localdarts_vision.live_capture' }
}
. COMMON
if (@(Get-LocalDartsLiveProcesses).Count) { exit 1 }
""".replace("COMMON", ps_literal(COMMON))
    assert_ok(powershell(tmp_path, code))
