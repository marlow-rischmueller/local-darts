"""Isolated acceptance tests for the Windows Live501 operator scripts.

The Start-Live501 probes use a plan or a console stub. No camera, server, or real network target is contacted.
Backup subprocesses use only tmp_path; the Z: PLAN probe intercepts path access.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKUP = ROOT / "tools" / "Backup-Live501.ps1"
COMMON = ROOT / "tools" / "LocalDarts.Common.ps1"
START = ROOT / "tools" / "Start-Live501.ps1"
POWERSHELL = shutil.which("powershell.exe") or shutil.which("powershell")
pytestmark = pytest.mark.skipif(os.name != "nt" or not POWERSHELL, reason="Windows PowerShell tools")


def ps_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def powershell(tmp_path, code, *arguments):
    wrapper = tmp_path / f"probe-{uuid4().hex}.ps1"
    wrapper.write_text(code, encoding="utf-8-sig")
    return subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
         str(wrapper), *map(str, arguments)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45,
    )


def run_backup(tmp_path, inputs, *, destination=None, generation="test-generation", transfer=True,
               prelude="", omit_destination=False, script=BACKUP):
    code = ("$ErrorActionPreference = 'Stop'\n" + prelude + "\ntry { & " + ps_literal(script)
            + " @args; exit 0 } catch { [Console]::Error.WriteLine($_); exit 1 }\n")
    arguments = ["-DataRoot", inputs["data"], "-CalibrationDir", inputs["calibration"],
                 "-Generation", generation, "-LogDirectory", tmp_path / "logs"]
    if not omit_destination:
        arguments.extend(["-Destination", destination or inputs["destination"]])
    if transfer:
        arguments.append("-Transfer")
    return powershell(tmp_path, code, *arguments)


def hashes(directory, *, exclude=()):
    return {str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in directory.rglob("*")
            if path.is_file() and not any(path.is_relative_to(ignored) for ignored in exclude)}


def assert_ok(result):
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.fixture
def inputs(tmp_path):
    data = tmp_path / "input" / "data"
    calibration = tmp_path / "input" / "calibration"
    files = {
        data / "datasets" / "scene 01" / "raw.png": b"original-png\x00\xff\x01",
        data / "datasets" / "scene 01" / "korrekturen.jsonl": b'{"append_only":true}\n',
        calibration / "S15" / "board.json": b'{"calibration":"fixture"}',
        calibration / "S15" / "board_reference.png": b"reference-original\x00",
        data / "live501" / "captures" / "capture.png": b"capture-original",
        data / "live501" / "app" / "reports" / "match.json": b'{"score":441}',
    }
    for path, value in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    return {"data": data, "calibration": calibration,
            "destination": tmp_path / "destination", "original_files": files}


@pytest.mark.parametrize("script", [BACKUP, START], ids=["backup", "start"])
def test_live501_scripts_parse_without_execution(tmp_path, script):
    code = r"""
$tokens = $null
$parseErrors = $null
[void][System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { $parseErrors | Out-String | Write-Error; exit 1 }
"""
    assert_ok(powershell(tmp_path, code, script))


def test_start_script_declares_explicit_live_arguments_without_starting_it(tmp_path):
    code = r"""
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$tokens, [ref]$parseErrors)
$values = @($ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.StringConstantExpressionAst] }, $true) | ForEach-Object Value)
ConvertTo-Json -InputObject $values -Compress
"""
    result = powershell(tmp_path, code, START)
    assert_ok(result)
    values = json.loads(result.stdout)
    assert {"--live", "--live-python", "--live-worker-arg=--calibration-dir",
            "--live-worker-arg=--test-data-dir", "localdarts.server", "--data-dir", "--port"} <= set(values)
    # Die Worker-Tests prüfen die Kameradateien einschließlich der Hashes vor dem Quellenstart.
    assert {"--live-worker-arg=--calibration-pointer", "active.json"} <= set(values)


@pytest.mark.parametrize("hardwaretest", [True, False])
def test_start_live_plan_forwards_keep_captures_only_for_hardwaretest(tmp_path, hardwaretest):
    code = r"""
$ErrorActionPreference = 'Stop'
& $args[0] -PlanOnly -Live -Hardwaretest:($args[1] -eq 'keep') `
    -InstallRoot $args[2] -DataRoot $args[3] -CalibrationDir $args[4]
exit $LASTEXITCODE
"""
    data = tmp_path / "data"
    result = powershell(tmp_path, code, START, "keep" if hardwaretest else "normal",
                        tmp_path / "install", data, tmp_path / "calibration")
    assert_ok(result)
    arguments = json.loads(result.stdout)["liveWorkerArgs"]
    assert "--live-worker-arg=--test-data-dir" in arguments
    assert f"--live-worker-arg={data / 'captures'}" in arguments
    assert ("--live-worker-arg=--keep-captures" in arguments) is hardwaretest
    assert not data.exists()


def test_start_hardwaretest_requires_live_even_in_plan(tmp_path):
    code = r"""
$ErrorActionPreference = 'Stop'
& $args[0] -PlanOnly -Hardwaretest -InstallRoot $args[1] -DataRoot $args[2] -CalibrationDir $args[3]
exit $LASTEXITCODE
"""
    result = powershell(tmp_path, code, START, tmp_path / "install", tmp_path / "data",
                        tmp_path / "calibration")

    assert result.returncode != 0
    assert "-Hardwaretest erfordert -Live" in result.stderr


def test_hardwaretest_cannot_reuse_running_server(tmp_path):
    checkout = tmp_path / "checkout"
    tools = checkout / "tools"
    tools.mkdir(parents=True)
    script = tools / START.name
    shutil.copyfile(START, script)
    (tools / COMMON.name).write_text(COMMON.read_text(encoding="utf-8-sig") + r"""
function Wait-ServerThenOpenBrowser { throw 'TEST: Browserstart' }
function Invoke-LocalDartsPythonConsole { throw 'TEST: Serverstart' }
""", encoding="utf-8-sig")
    for package in ("app", "vision"):
        interpreter = checkout / package / ".venv" / "Scripts" / "python.exe"
        interpreter.parent.mkdir(parents=True)
        interpreter.touch()

    code = r"""
$ErrorActionPreference = 'Stop'
$env:LOCALDARTS_TEST_HEALTH = 'up'
& $args[0] -Live -Hardwaretest -OpenBrowser -InstallRoot $args[1] -DataRoot $args[2] -CalibrationDir $args[3]
exit $LASTEXITCODE
"""
    data = tmp_path / "data"
    result = powershell(tmp_path, code, script, tmp_path / "install", data, tmp_path / "calibration")

    assert result.returncode != 0
    assert "-Hardwaretest braucht einen neuen Serverstart" in result.stderr
    assert "TEST:" not in result.stderr
    assert not data.exists()


def test_plan_does_not_contact_default_z_drive_or_create_target(tmp_path, inputs):
    # Intercept Join-Path as well: PowerShell otherwise resolves the drive provider.
    prelude = r"""
function global:Join-Path {
    param([string]$Path, [string]$ChildPath)
    if ($Path -like 'Z:*') { return $Path.TrimEnd('\') + '\' + $ChildPath }
    Microsoft.PowerShell.Management\Join-Path @PSBoundParameters
}
function global:Test-Path {
    param([string]$LiteralPath, [string]$PathType)
    if ($LiteralPath -like 'Z:*') { throw 'TEST: network target contacted during PLAN' }
    Microsoft.PowerShell.Management\Test-Path @PSBoundParameters
}
"""
    before = hashes(tmp_path / "input")
    result = run_backup(tmp_path, inputs, omit_destination=True, transfer=False, prelude=prelude)
    assert_ok(result)
    assert "PLAN" in result.stdout
    assert hashes(tmp_path / "input") == before
    assert not inputs["destination"].exists()
    assert not (tmp_path / "logs").exists()


def test_plan_does_not_create_or_modify_local_destination(tmp_path, inputs):
    destination = inputs["destination"]
    before = hashes(tmp_path / "input")
    assert_ok(run_backup(tmp_path, inputs, transfer=False))
    assert not destination.exists()
    destination.mkdir()
    (destination / "keep.txt").write_bytes(b"unrelated")
    target_before = hashes(destination)
    assert_ok(run_backup(tmp_path, inputs, transfer=False))
    assert hashes(destination) == target_before
    assert hashes(tmp_path / "input") == before
    assert not (tmp_path / "logs").exists()


def test_unreachable_drive_persists_each_failure_locally_without_contacting_z(tmp_path, inputs):
    make_closed_game_database(inputs)
    prelude = r"""
function global:Test-Path {
    param([string]$LiteralPath, [string]$PathType)
    if ($LiteralPath -like 'Z:*') { return $false }
    Microsoft.PowerShell.Management\Test-Path @PSBoundParameters
}
"""
    before = hashes(tmp_path / "input")
    for attempt in (1, 2):
        result = run_backup(tmp_path, inputs, omit_destination=True, prelude=prelude)
        assert result.returncode != 0
        logs = list((tmp_path / "logs").glob("*.log"))
        assert len(logs) == attempt, "every transfer attempt retains its own local log"
        for path in logs:
            text = path.read_text(encoding="utf-8-sig")
            assert "START:" in text and "FAILED:" in text
            assert "Ziellaufwerk nicht erreichbar" in text
            assert "COMPLETE:" not in text
    assert hashes(tmp_path / "input") == before
    assert not inputs["destination"].exists()


def check_manifest(target):
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8-sig"))
    assert manifest["complete"] is True
    assert manifest["generation"] == target.name
    declared = manifest["files"]
    assert declared and len({row["path"] for row in declared}) == len(declared)
    for row in declared:
        relative = Path(row["path"])
        assert not relative.is_absolute() and ".." not in relative.parts
        path = target / relative
        assert path.is_file()
        assert row["size"] == path.stat().st_size
        assert row["sha256"].lower() == hashlib.sha256(path.read_bytes()).hexdigest()
    copied_files = {path.relative_to(target).as_posix() for name in manifest["sources"]
                    for path in (target / name).rglob("*") if path.is_file()}
    assert {row["path"] for row in declared} == copied_files
    return manifest


def make_closed_game_database(inputs):
    from helpers import config
    from localdarts.storage import EventStore
    from test_storage_support import start_session

    database = inputs["data"] / "live501" / "app" / "localdarts.db"
    store = EventStore(database)
    try:
        _, game = start_session(store, config(("A",), match_id="staging-protection"))
        game.play("T20")
    finally:
        store.close()
    return database


def assert_closed_sources_unchanged(tmp_path, inputs, database, before):
    wal = database.with_name(database.name + "-wal")
    shm = database.with_name(database.name + "-shm")
    # SQLite may leave read-side bookkeeping after opening a closed WAL database.
    assert not wal.exists() or wal.stat().st_size == 0
    assert hashes(tmp_path / "input", exclude=(inputs["data"] / "backup-staging", wal, shm)) == before


def test_transfer_refuses_missing_game_database_before_creating_target(tmp_path, inputs):
    result = run_backup(tmp_path, inputs)
    assert result.returncode != 0
    assert "localdarts.db" in result.stderr and "-DataRoot" in result.stderr
    assert not inputs["destination"].exists()


@pytest.mark.parametrize("interpreter_exists", [False, True], ids=["missing", "unstartable"])
def test_transfer_fails_when_python_cannot_start(tmp_path, inputs, interpreter_exists):
    make_closed_game_database(inputs)
    checkout = tmp_path / "checkout"
    script = checkout / "tools" / BACKUP.name
    script.parent.mkdir(parents=True)
    shutil.copyfile(BACKUP, script)
    shutil.copyfile(COMMON, script.parent / COMMON.name)
    interpreter = checkout / "app" / ".venv" / "Scripts" / "python.exe"
    if interpreter_exists:
        interpreter.parent.mkdir(parents=True)
        interpreter.write_bytes(b"not an executable")
    result = run_backup(tmp_path, inputs, script=script, prelude="$global:LASTEXITCODE = 0")
    assert result.returncode != 0
    assert "Python der App-venv" in (result.stdout + result.stderr)
    assert not (inputs["destination"] / "test-generation" / "manifest.json").exists()


def test_transfer_snapshot_is_allowed_below_server_reserve(tmp_path, inputs):
    from localdarts.storage.backup import verify_backup

    make_closed_game_database(inputs)
    checkout = tmp_path / "checkout"
    script = checkout / "tools" / BACKUP.name
    script.parent.mkdir(parents=True)
    shutil.copyfile(BACKUP, script)
    shutil.copyfile(COMMON, script.parent / COMMON.name)
    source = checkout / "app" / "src"
    shutil.copytree(ROOT / "app" / "src", source)
    (source / "sitecustomize.py").write_text(
        "from pathlib import Path\nfrom types import SimpleNamespace\nimport shutil\n"
        "Path(__file__).with_name('space-probe').touch()\n"
        "shutil.disk_usage = lambda path: SimpleNamespace(free=150_000_000)\n", encoding="utf-8")
    result = powershell(tmp_path, "New-Item -ItemType Junction -Path $args[0] -Target $args[1] | Out-Null",
                        checkout / "app" / ".venv", Path(sys.executable).parents[1].resolve())
    assert_ok(result)
    result = run_backup(tmp_path, inputs, script=script)
    assert (source / "space-probe").is_file()
    assert_ok(result)
    target = inputs["destination"] / "test-generation"
    check_manifest(target)
    assert verify_backup(target / "database_snapshot").ok


def test_start_and_transfer_share_default_data_root(tmp_path, inputs):
    profile = tmp_path / "profile"
    fallback_data = profile / "LocalDartsData" / "datasets"
    fallback_data.mkdir(parents=True)
    (fallback_data / "old.txt").write_text("historical")
    result = powershell(tmp_path, r"""
$env:LOCALDARTS_DATA_DIR = $args[2]
$env:USERPROFILE = $args[3]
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
& $args[0]
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $args[1] -CalibrationDir $args[4] -Destination $args[5]
exit $LASTEXITCODE
""", START, BACKUP, inputs["data"], profile, inputs["calibration"], inputs["destination"])
    assert_ok(result)
    lines = result.stdout.splitlines()
    assert lines[lines.index("--data-root") + 1] == str(inputs["data"])
    assert lines[lines.index("--data-dir") + 1] == str(inputs["data"] / "live501" / "app")
    assert f"datasets: {inputs['data'] / 'datasets'}" in lines
    assert not inputs["destination"].exists()


def test_native_copy_includes_all_optional_files_and_consistent_gamesession_snapshot(tmp_path, inputs):
    from helpers import config
    from localdarts.storage import EventStore
    from localdarts.storage.backup import verify_backup
    from test_storage_support import start_session

    database = inputs["data"] / "live501" / "app" / "localdarts.db"
    store = EventStore(database)
    try:
        session, game = start_session(store, config(("A",), match_id="tool-backup"))
        game.arm()
        game.play_auto("T20", position=(1.0, 2.0), uncertain=True)
        expected = [event.to_dict() for event in session.events]
        # Keep the writer open: the snapshot must include committed WAL contents.
        assert database.with_name(database.name + "-wal").exists()
        database_before = database.read_bytes()
        wal_before = database.with_name(database.name + "-wal").read_bytes()
        result = run_backup(tmp_path, inputs)
        assert_ok(result)
        target = inputs["destination"] / "test-generation"
        manifest = check_manifest(target)
        assert {"datasets", "calibration", "captures", "app_reports", "database_snapshot"} <= set(manifest["sources"])
        snapshot = target / "database_snapshot"
        assert verify_backup(snapshot).ok
        recovered = EventStore(snapshot / "localdarts.db")
        try:
            assert [event.to_dict() for event in recovered.load_events("tool-backup")] == expected
            assert recovered.load_match("tool-backup").state().scores == {"A": 441}
        finally:
            recovered.close()
        assert [event.to_dict() for event in session.events] == expected
        assert database.read_bytes() == database_before
        assert database.with_name(database.name + "-wal").read_bytes() == wal_before
        for path, original in inputs["original_files"].items():
            assert path.read_bytes() == original
    finally:
        store.close()


def test_native_failure_has_no_completed_manifest_and_same_generation_resumes(tmp_path, inputs):
    database = make_closed_game_database(inputs)
    prelude = r"""
function global:robocopy.exe {
    New-Item -ItemType Directory -Force -Path $args[1] | Out-Null
    $global:LASTEXITCODE = 8
}
"""
    before = hashes(tmp_path / "input")
    result = run_backup(tmp_path, inputs, prelude=prelude)
    assert result.returncode != 0
    target = inputs["destination"] / "test-generation"
    assert not (target / "manifest.json").exists()
    assert "INCOMPLETE" in (target / "incomplete.txt").read_text(encoding="utf-8-sig")
    assert_closed_sources_unchanged(tmp_path, inputs, database, before)
    assert_ok(run_backup(tmp_path, inputs))
    check_manifest(target)
    assert_closed_sources_unchanged(tmp_path, inputs, database, before)


def test_hash_failure_never_publishes_completed_manifest_and_retry_succeeds(tmp_path, inputs):
    database = make_closed_game_database(inputs)
    prelude = r"""
Import-Module Microsoft.PowerShell.Utility
function global:Get-FileHash {
    param([string]$LiteralPath, [string]$Algorithm)
    $actual = Microsoft.PowerShell.Utility\Get-FileHash @PSBoundParameters
    if ($LiteralPath.StartsWith(__DESTINATION__, [StringComparison]::OrdinalIgnoreCase)) {
        return [pscustomobject]@{ Hash = ('0' * 64) }
    }
    return $actual
}
""".replace("__DESTINATION__", ps_literal(inputs["destination"]))
    before = hashes(tmp_path / "input")
    result = run_backup(tmp_path, inputs, prelude=prelude)
    assert result.returncode != 0
    target = inputs["destination"] / "test-generation"
    assert not (target / "manifest.json").exists()
    assert "INCOMPLETE" in (target / "incomplete.txt").read_text(encoding="utf-8-sig")
    assert_closed_sources_unchanged(tmp_path, inputs, database, before)
    assert_ok(run_backup(tmp_path, inputs))
    check_manifest(target)
    assert_closed_sources_unchanged(tmp_path, inputs, database, before)


def test_retry_snapshots_latest_committed_game_instead_of_reusing_failed_attempt(tmp_path, inputs):
    from helpers import config
    from localdarts.storage import EventStore
    from test_storage_support import start_session

    database = inputs["data"] / "live501" / "app" / "localdarts.db"
    store = EventStore(database)
    try:
        session, game = start_session(store, config(("A",), match_id="retry-game"))
        game.arm()
        game.play_auto("T20")
        failed = run_backup(tmp_path, inputs, prelude=r"""
function global:robocopy.exe { $global:LASTEXITCODE = 8 }
""")
        assert failed.returncode != 0
        target = inputs["destination"] / "test-generation"
        assert not (target / "manifest.json").exists()
        # The game advances after snapshot preparation but before retry.
        game.play_auto("S20")
        expected = [event.to_dict() for event in session.events]
        assert_ok(run_backup(tmp_path, inputs))
        check_manifest(target)
        recovered = EventStore(target / "database_snapshot" / "localdarts.db")
        try:
            assert [event.to_dict() for event in recovered.load_events("retry-game")] == expected
            assert recovered.load_match("retry-game").state().scores == {"A": 421}
        finally:
            recovered.close()
        assert [event.to_dict() for event in session.events] == expected
        for path, original in inputs["original_files"].items():
            assert path.read_bytes() == original
    finally:
        store.close()


@pytest.mark.parametrize("relationship", ["equal", "target_inside_source", "source_inside_target"])
def test_transfer_rejects_overlapping_paths_without_writing(tmp_path, inputs, relationship):
    make_closed_game_database(inputs)
    if relationship == "equal":
        destination, generation = inputs["data"], "datasets"
    elif relationship == "target_inside_source":
        destination, generation = inputs["data"] / "datasets", "child"
    else:
        destination, generation = tmp_path, "input"
    before = hashes(tmp_path / "input")
    result = run_backup(tmp_path, inputs, destination=destination, generation=generation)
    assert result.returncode != 0
    assert hashes(tmp_path / "input") == before


def test_unknown_existing_generation_is_not_adopted_or_written(tmp_path, inputs):
    make_closed_game_database(inputs)
    target = inputs["destination"] / "test-generation"
    target.mkdir(parents=True)
    (target / "owner.txt").write_bytes(b"unrelated generation, never adopt")
    before = hashes(target)
    result = run_backup(tmp_path, inputs)
    assert result.returncode != 0
    assert hashes(target) == before


@pytest.mark.parametrize("junction_at", ["generation", "destination"])
def test_transfer_refuses_target_junction_and_preserves_its_referent(tmp_path, inputs, junction_at):
    make_closed_game_database(inputs)
    innocent = tmp_path / "innocent"
    innocent.mkdir()
    (innocent / "keep.txt").write_bytes(b"never write through this junction")
    destination = inputs["destination"]
    if junction_at == "generation":
        destination.mkdir()
        junction = destination / "test-generation"
    else:
        junction = destination
    result = powershell(tmp_path, "New-Item -ItemType Junction -Path $args[0] -Target $args[1] | Out-Null",
                        junction, innocent)
    assert_ok(result)
    assert junction.is_junction()
    before = hashes(innocent)
    result = run_backup(tmp_path, inputs)
    assert result.returncode != 0
    assert hashes(innocent) == before


def test_completed_generation_is_never_overwritten(tmp_path, inputs):
    make_closed_game_database(inputs)
    assert_ok(run_backup(tmp_path, inputs))
    target = inputs["destination"] / "test-generation"
    check_manifest(target)
    before = hashes(target)
    (inputs["data"] / "datasets" / "new.txt").write_bytes(b"new source after completed generation")
    result = run_backup(tmp_path, inputs)
    assert result.returncode != 0
    assert hashes(target) == before


def test_snapshot_staging_junction_is_refused_without_writing_referent(tmp_path, inputs):
    make_closed_game_database(inputs)
    innocent = tmp_path / "innocent-staging"
    innocent.mkdir()
    (innocent / "keep.txt").write_bytes(b"never create snapshots here")
    junction = inputs["data"] / "backup-staging"
    assert_ok(powershell(
        tmp_path, "New-Item -ItemType Junction -Path $args[0] -Target $args[1] | Out-Null",
        junction, innocent,
    ))
    assert junction.is_junction()
    innocent_before = hashes(innocent)
    originals = {path: path.read_bytes() for path in inputs["original_files"]}
    database = inputs["data"] / "live501" / "app" / "localdarts.db"
    database_before = database.read_bytes()
    result = run_backup(tmp_path, inputs)
    assert result.returncode != 0
    assert hashes(innocent) == innocent_before
    assert database.read_bytes() == database_before
    assert all(path.read_bytes() == value for path, value in originals.items())
    assert not (inputs["destination"] / "test-generation" / "manifest.json").exists()


def test_unknown_existing_snapshot_staging_is_never_adopted(tmp_path, inputs):
    make_closed_game_database(inputs)
    staging = inputs["data"] / "backup-staging" / "test-generation"
    staging.mkdir(parents=True)
    (staging / "owner.txt").write_bytes(b"unrelated snapshots belong to someone else")
    before = hashes(tmp_path / "input")
    result = run_backup(tmp_path, inputs)
    assert result.returncode != 0
    assert hashes(tmp_path / "input") == before
    assert not (inputs["destination"] / "test-generation" / "manifest.json").exists()


@pytest.mark.parametrize("relationship", ["target_equals_staging", "target_contains_staging"])
def test_backup_target_cannot_overlap_snapshot_staging_before_any_mutation(tmp_path, inputs, relationship):
    make_closed_game_database(inputs)
    if relationship == "target_equals_staging":
        destination, generation = inputs["data"] / "backup-staging", "test-generation"
    else:
        destination, generation = inputs["data"], "backup-staging"
    before = hashes(tmp_path / "input")
    result = run_backup(tmp_path, inputs, destination=destination, generation=generation)
    assert result.returncode != 0
    assert hashes(tmp_path / "input") == before
    assert not (inputs["data"] / "backup-staging").exists()
