"""PowerShell paths use synthetic data and exclusively temporary destinations."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

import pytest

from localdarts.storage import EventStore, backup

ROOT = Path(__file__).resolve().parents[2]
BACKUP = ROOT / "tools" / "Backup-Live501.ps1"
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
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )


def run_backup(tmp_path, data, *args, destination=None):
    return powershell(
        tmp_path,
        "$script = $args[0]; $forwarded = $args[1..($args.Count - 1)]; "
        "try { & $script @forwarded; exit $LASTEXITCODE } "
        "catch { [Console]::Error.WriteLine($_); exit 1 }",
        BACKUP, "-DataRoot", data, "-Destination", destination or tmp_path / "external", *args,
    )


def assert_ok(result):
    assert result.returncode == 0, result.stdout + result.stderr


def file_hashes(directory):
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob("*") if p.is_file()}


@pytest.fixture
def data(tmp_path):
    root = tmp_path / "source"
    captures = root / "live501" / "captures"
    captures.mkdir(parents=True)
    (captures / "a.png").write_bytes(b"capture a")
    database = root / "live501" / "app" / backup.DB_NAME
    database.parent.mkdir()
    store = EventStore(database)
    store.close()
    save(root, 28)
    return root


def save(root, day):
    from datetime import datetime

    return backup.create_backup(root / "live501" / "app" / backup.DB_NAME, root / "backups",
                                now=datetime(2026, 11, day, 12), reason="startup").path


@pytest.mark.parametrize("script", [BACKUP, START], ids=["backup", "start"])
def test_scripts_parse_without_execution(tmp_path, script):
    assert_ok(powershell(tmp_path, r"""
$tokens = $null
$parseErrors = $null
[void][System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { $parseErrors | Out-String | Write-Error; exit 1 }
""", script))


def test_start_declares_live_and_backup_arguments_without_starting(tmp_path):
    result = powershell(tmp_path, r"""
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($args[0], [ref]$tokens, [ref]$errors)
$values = @($ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.StringConstantExpressionAst] }, $true) | ForEach-Object Value)
ConvertTo-Json -InputObject $values -Compress
""", START)
    assert_ok(result)
    assert {"--data-dir", "--data-root", "--calibration-dir", "--live", "--live-python",
            "--live-worker-arg=--calibration-dir", "--live-worker-arg=--test-data-dir", "--port", "--log-file",
            "localdarts.server", "S15", "S16", "S20", "board.json", "board_reference.png"} <= set(json.loads(result.stdout))


def test_plan_leaves_source_and_target_alone(tmp_path, data):
    destination = tmp_path / "external"
    before = file_hashes(data)
    result = run_backup(tmp_path, data)
    assert_ok(result)
    assert "PLAN" in result.stdout and not destination.exists()
    destination.mkdir()
    (destination / "keep.txt").write_bytes(b"unrelated")
    assert_ok(run_backup(tmp_path, data))
    assert file_hashes(destination).keys() == {"keep.txt"}
    assert file_hashes(data) == before


def batches(tmp_path):
    return sorted((tmp_path / "external").glob("transfer-*"))


def test_incremental_transfer_verifies_chain_and_materializes_pk09(tmp_path, data):
    before = file_hashes(data)
    assert_ok(run_backup(tmp_path, data, "-Transfer"))
    assert file_hashes(data) == before
    first, = batches(tmp_path)
    first_files = file_hashes(first)
    saved = save(data, 29)
    captures = data / "live501" / "captures"
    (captures / "identical.png").write_bytes(b"capture a")
    (captures / "b.png").write_bytes(b"capture b")
    before = file_hashes(data)
    assert_ok(run_backup(tmp_path, data, "-Transfer"))
    second, = set(batches(tmp_path)) - {first}
    assert file_hashes(first) == first_files
    assert file_hashes(data) == before
    manifest = json.loads((second / "manifest.json").read_bytes())
    assert manifest["previous"]["name"] == first.name
    assert manifest["previous"]["sha256"] == first_files["manifest.json"]
    assert saved.name in {entry["name"] for entry in manifest["generations"]}
    assert {entry["path"] for entry in manifest["captures"]} == {"identical.png", "b.png"}
    manifests = {e["files"]["manifest.json"]["sha256"] for e in manifest["generations"]}
    assert {p.name for p in (second / "objects").iterdir()} == manifests | {
        hashlib.sha256(b"capture b").hexdigest(),
    }
    assert_ok(run_backup(tmp_path, data, "-Transfer"))
    third, = set(batches(tmp_path)) - {first, second}
    latest = json.loads((third / "manifest.json").read_bytes())
    fresh, = latest["generations"]
    assert latest["captures"] == [] and latest["datasets"] == []
    assert {p.name for p in (third / "objects").iterdir()} == {fresh["files"]["manifest.json"]["sha256"]}
    assert_ok(run_backup(tmp_path, data, "-Verify"))
    output = tmp_path / "extract"
    assert_ok(run_backup(tmp_path, data, "-Verify", "-ExtractGeneration", saved.name, "-ExtractTo", output))
    extracted = output / saved.name
    assert file_hashes(extracted) == file_hashes(saved)
    assert backup.verify_backup(extracted).ok
    capture_object = first / "objects" / hashlib.sha256(b"capture a").hexdigest()
    capture_object.write_bytes(b"same size")
    result = run_backup(tmp_path, data, "-Verify")
    assert result.returncode != 0
    assert "SHA256" in result.stderr
    assert run_backup(tmp_path, data, "-Transfer").returncode != 0
    assert set(batches(tmp_path)) == {first, second, third}


@pytest.mark.parametrize("retry", [False, True])
def test_transfer_snapshots_latest_confirmed_wal_state(tmp_path, data, retry):
    from helpers import config
    from test_storage_support import start_session

    database = data / "live501" / "app" / backup.DB_NAME
    store = EventStore(database)
    try:
        session, game = start_session(store, config(("A",), match_id="transfer-game"))
        game.arm()
        game.play_auto("T20")
        initial = next((data / "backups").iterdir()) / "manifest.json"
        if retry:
            original = initial.read_bytes()
            initial.write_bytes(b"broken local manifest")
            assert run_backup(tmp_path, data, "-Transfer").returncode != 0
            assert not batches(tmp_path)
            initial.write_bytes(original)
            game.play_auto("S20")
        expected = session.events
        assert database.with_name(database.name + "-wal").is_file()
        assert_ok(run_backup(tmp_path, data, "-Transfer"))
        batch, = batches(tmp_path)
        manifest = json.loads((batch / "manifest.json").read_bytes())
        fresh, = [e["name"] for e in manifest["generations"] if e["name"] != initial.parent.name]
        output = tmp_path / "extract"
        assert_ok(run_backup(tmp_path, data, "-Verify", "-ExtractGeneration", fresh, "-ExtractTo", output))
        extracted = output / fresh
        assert backup.verify_backup(extracted).ok
        copied = EventStore(extracted / backup.DB_NAME)
        try:
            assert copied.load_events("transfer-game") == expected
            assert copied.load_match("transfer-game").state().scores == {"A": 421 if retry else 441}
        finally:
            copied.close()
        assert session.events == expected
    finally:
        store.close()


def test_transfer_includes_datasets_and_reuses_existing_capture_hash(tmp_path, data):
    assert_ok(run_backup(tmp_path, data, "-Transfer"))
    dataset = data / "datasets" / "set 01"
    dataset.mkdir(parents=True)
    (dataset / "raw.png").write_bytes(b"capture a")
    (dataset / "ground-truth.json").write_bytes(b"ground truth")
    assert_ok(run_backup(tmp_path, data, "-Transfer"))
    _, second = batches(tmp_path)
    payload = json.loads((second / "manifest.json").read_bytes())
    by_path = {entry["path"]: entry["sha256"] for entry in payload["datasets"]}
    assert by_path == {"set 01/raw.png": hashlib.sha256(b"capture a").hexdigest(),
                       "set 01/ground-truth.json": hashlib.sha256(b"ground truth").hexdigest()}
    assert not (second / "objects" / by_path["set 01/raw.png"]).exists()
    assert_ok(run_backup(tmp_path, data, "-Verify"))


def test_defective_source_publishes_no_batch_and_valid_retry_succeeds(tmp_path, data):
    first, = (data / "backups").iterdir()
    manifest = first / "manifest.json"
    original = manifest.read_bytes()
    manifest.write_bytes(b"bad data")
    before = file_hashes(data)
    assert run_backup(tmp_path, data, "-Transfer").returncode != 0
    assert not batches(tmp_path)
    assert file_hashes(data) == before
    manifest.write_bytes(original)
    assert_ok(run_backup(tmp_path, data, "-Transfer"))
    assert len(batches(tmp_path)) == 1


def test_copy_failure_after_first_object_keeps_chain_and_retry_works(tmp_path, data, monkeypatch):
    from localdarts.storage import transfer

    assert_ok(run_backup(tmp_path, data, "-Transfer"))
    first, = batches(tmp_path)
    before = file_hashes(first)
    save(data, 29)
    copy = transfer._copy_checked

    def interrupted(*args):
        copy(*args)
        raise OSError("Schreibfehler nach der ersten Datei")

    monkeypatch.setattr(transfer, "_copy_checked", interrupted)
    with pytest.raises(OSError, match="Schreibfehler nach der ersten Datei"):
        transfer._publish_transfer(data, first.parent, transfer._read_archive(first.parent))
    assert batches(tmp_path) == [first]
    assert file_hashes(first) == before
    assert not list(first.parent.glob(".pending-transfer-*"))
    assert_ok(run_backup(tmp_path, data, "-Transfer"))
    assert len(batches(tmp_path)) == 2


@pytest.mark.parametrize("relationship", ["equal", "target_inside_source", "source_inside_target"])
def test_refuses_overlapping_destination_without_mutation(tmp_path, data, relationship):
    destination = {"equal": data, "target_inside_source": data / "live501" / "captures",
                   "source_inside_target": tmp_path}[relationship]
    before = file_hashes(data)
    assert run_backup(tmp_path, data, "-Transfer", destination=destination).returncode != 0
    assert file_hashes(data) == before
    assert not (destination / "transfer.lock").exists()


def test_refuses_junction_and_leaves_its_referent_alone(tmp_path, data):
    from localdarts.storage.backup_paths import plain_path

    referent = tmp_path / "innocent"
    referent.mkdir()
    (referent / "keep.txt").write_bytes(b"unrelated")
    destination = tmp_path / "external"
    assert_ok(powershell(tmp_path, "New-Item -ItemType Junction -Path $args[0] -Target $args[1] | Out-Null",
                        destination, referent))
    assert destination.is_junction()
    before = file_hashes(referent)
    obscured = tmp_path / "missing" / ".." / destination.name
    with pytest.raises(OSError, match="Verknüpfung"):
        plain_path(obscured)
    assert run_backup(tmp_path, data, "-Transfer").returncode != 0
    assert file_hashes(referent) == before


def test_refuses_unknown_existing_batch(tmp_path, data):
    unknown = tmp_path / "external" / "transfer-unknown"
    unknown.mkdir(parents=True)
    (unknown / "owner.txt").write_bytes(b"unrelated")
    before = file_hashes(unknown)
    assert run_backup(tmp_path, data, "-Transfer").returncode != 0
    assert file_hashes(unknown) == before
