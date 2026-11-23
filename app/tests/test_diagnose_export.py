"""Tests for tools/Export-Diagnose.ps1 (F3.7c, OPS-005).

Only temporary data roots below pytest tmp_path are used; the real
LocalDartsData folder is never read or written. The git probe can be
disabled with the test-only variable LOCALDARTS_TEST_GIT=missing and the size
limit lowered with LOCALDARTS_DIAG_MAX_BYTES.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import zipfile

import pytest

from test_live501_tools import assert_ok, powershell, ps_literal

ROOT = Path(__file__).resolve().parents[2]
EXPORT = ROOT / "tools" / "Export-Diagnose.ps1"
POWERSHELL = shutil.which("powershell.exe") or shutil.which("powershell")
pytestmark = pytest.mark.skipif(os.name != "nt" or not POWERSHELL, reason="Windows PowerShell tools")

NOGIT = {"LOCALDARTS_TEST_GIT": "missing"}


def run_export(tmp_path, data, out, *flags, env=None):
    prelude = "".join(f"$env:{k} = {ps_literal(v)}\n" for k, v in (env or {}).items())
    code = ("$ErrorActionPreference = 'Stop'\n" + prelude
            + "try { & " + ps_literal(EXPORT) + " @args; exit 0 } catch { [Console]::Error.WriteLine($_); exit 1 }\n")
    return powershell(tmp_path, code, "-DataRoot", data, "-OutDir", out,
                      "-CalibrationDir", tmp_path / "cal" / "prod", *flags)


def tree_hash(root, skip=("out",)):
    digest = {}
    for path in sorted(Path(root).rglob("*")):
        rel = path.relative_to(root)
        if path.is_file() and rel.parts[0] not in skip and not rel.name.startswith("probe-"):
            digest[str(rel)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


@pytest.fixture
def data(tmp_path):
    root = tmp_path / "data" / "live501"
    files = {
        "logs/server-20260101-000001.log": b"log1",
        "logs/server-20260102-000001.log": b"log2",
        "logs/other.txt": b"not a server log",
        "app/live501.db": b"SQLITE",
        "app/live501.db-wal": b"WAL",
        "settings.env": b"SECRET=1",
        ".env": b"SECRET=2",
    }
    for index in range(1, 8):
        run = f"captures/2026-11-0{index}T000000-run{index}"
        files[f"{run}/run.json"] = b'{"run":%d}' % index
        files[f"{run}/events.jsonl"] = b'{"e":1}\n'
        files[f"{run}/binding-1-seq-2/capture.json"] = b'{"c":1}'
        files[f"{run}/binding-1-seq-2/before-S15.png"] = b"PNG"
        files[f"{run}/binding-1-seq-2/frame.jpg"] = b"JPG"
        files[f"{run}/binding-1-seq-2/data.npz"] = b"NPZ"
        files[f"{run}/binding-1-seq-2/bestaetigung.json"] = b'{"ground_truth":1}'
        files[f"{run}/calibration/kalibrierung.json"] = b"CALDATA"
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    cal = tmp_path / "cal"
    (cal / "prod").mkdir(parents=True)
    (cal / "prod" / "kalibrierung.json").write_bytes(b"CALDATA-SECRET")
    (cal / "prod.sha256").write_text("abc123 *./S15/board.json\n", encoding="utf-8")
    return root


def names(zip_path):
    with zipfile.ZipFile(zip_path) as archive:
        return sorted(archive.namelist())


def export(tmp_path, data, *flags, env=None):
    out = tmp_path / "out"
    assert_ok(run_export(tmp_path, data, out, *flags, env=env or NOGIT))
    zips = list(out.glob("localdarts-diagnose-*.zip"))
    assert len(zips) == 1
    return zips[0]


def test_script_parses(tmp_path):
    code = r"""
$tokens = $null
$parseErrors = $null
[void][System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { $parseErrors | Out-String | Write-Error; exit 1 }
"""
    assert_ok(powershell(tmp_path, code, EXPORT))


def test_zip_contains_only_allowed_files(tmp_path, data):
    entries = names(export(tmp_path, data))
    assert "versions.txt" in entries and "calibration.txt" in entries and "manifest.json" in entries
    assert "logs/server-20260101-000001.log" in entries and "logs/server-20260102-000001.log" in entries
    assert "logs/other.txt" not in entries
    runs = [e for e in entries if e.startswith("runs/")]
    assert runs
    for entry in runs:
        assert entry.endswith(("/run.json", "/events.jsonl", "/capture.json")), entry
    for entry in entries:
        lowered = entry.lower()
        assert not lowered.endswith((".png", ".jpg", ".npz", ".env", ".sqlite")), entry
        assert ".db" not in lowered and "bestaetigung" not in lowered and "ground_truth" not in lowered, entry
        assert "kalibrierung.json" not in lowered, entry


def test_runs_limit_default_and_explicit(tmp_path, data):
    def run_dirs(zip_path):
        return {e.split("/")[1] for e in names(zip_path) if e.startswith("runs/")}

    default = run_dirs(export(tmp_path, data))
    assert default == {f"2026-11-0{i}T000000-run{i}" for i in range(3, 8)}
    shutil.rmtree(tmp_path / "out")
    two = run_dirs(export(tmp_path, data, "-Runs", "2"))
    assert two == {f"2026-11-0{i}T000000-run{i}" for i in (6, 7)}


def test_logs_limited_to_ten_newest(tmp_path, data):
    for index in range(3, 15):
        (data / "logs" / f"server-202601{index:02d}-000001.log").write_bytes(b"x")
    logs = [e for e in names(export(tmp_path, data)) if e.startswith("logs/")]
    assert len(logs) == 10
    assert "logs/server-20260101-000001.log" not in logs


def test_calibration_txt_has_only_name_and_hashes(tmp_path, data):
    with zipfile.ZipFile(export(tmp_path, data)) as archive:
        text = archive.read("calibration.txt").decode("utf-8-sig")
    assert "prod" in text and "abc123 *./S15/board.json" in text
    assert "CALDATA" not in text


def test_manifest_lists_all_entries_with_size_and_hash(tmp_path, data):
    with zipfile.ZipFile(export(tmp_path, data)) as archive:
        manifest = json.loads(archive.read("manifest.json").decode("utf-8-sig"))
        listed = {item["path"]: item for item in manifest["entries"]}
        assert set(listed) == set(archive.namelist()) - {"manifest.json"}
        for name, item in listed.items():
            content = archive.read(name)
            assert item["size"] == len(content)
            assert item["sha256"].lower() == hashlib.sha256(content).hexdigest()


def test_versions_txt_without_git_is_robust(tmp_path, data):
    with zipfile.ZipFile(export(tmp_path, data)) as archive:
        text = archive.read("versions.txt").decode("utf-8-sig")
    assert "git" in text.lower() and "Windows" in text and "Python" in text


def test_whatif_writes_nothing(tmp_path, data):
    out = tmp_path / "out"
    assert_ok(run_export(tmp_path, data, out, "-WhatIf", env=NOGIT))
    assert not out.exists()
    out.mkdir()
    assert_ok(run_export(tmp_path, data, out, "-WhatIf", env=NOGIT))
    assert list(out.iterdir()) == []


def test_source_data_unchanged(tmp_path, data):
    before = tree_hash(tmp_path)
    export(tmp_path, data)
    assert tree_hash(tmp_path) == before


def test_missing_folders_give_clear_message(tmp_path):
    data = tmp_path / "nonexistent" / "live501"
    out = tmp_path / "out"
    result = run_export(tmp_path, data, out, env=NOGIT)
    assert_ok(result)
    assert "nicht vorhanden" in result.stdout + result.stderr
    zips = list(out.glob("localdarts-diagnose-*.zip"))
    assert len(zips) == 1
    assert "manifest.json" in names(zips[0])


def test_size_limit_aborts_with_message(tmp_path, data):
    out = tmp_path / "out"
    result = run_export(tmp_path, data, out, env={**NOGIT, "LOCALDARTS_DIAG_MAX_BYTES": "10"})
    assert result.returncode != 0
    assert "zu gross" in (result.stdout + result.stderr).lower()
    assert not out.exists() or not list(out.glob("*.zip"))
