"""SIMULIERT: Aufbewahrung der Live-Diagnosebilder in temporären Ordnern."""
from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from localdarts_vision import live_capture
from localdarts_vision.calibration.model import save_calibration
from localdarts_vision.dataset.store import DATASET_FILE, HOLDOUT_LOG, STATES_HOLDOUT
from localdarts_vision.recording.format import encode_png
from machine_helpers import CAMERAS, EMPTY, make_calibrations, render_all
from test_live_worker import isolated, make_worker, wait_until


NOW = datetime(2026, 12, 12, 10, 11, 12, 123456, tzinfo=timezone.utc)
SUFFIX = "a" * 32


@pytest.fixture
def calibration_dir(tmp_path):
    root = tmp_path / "calibration"
    images = render_all(EMPTY, 3, 0)
    for camera, calibration in make_calibrations().items():
        folder = root / camera
        folder.mkdir(parents=True)
        save_calibration(folder / "board.json", calibration)
        (folder / "board_reference.png").write_bytes(encode_png(images[camera]))
    return root


def _run_id(at, suffix=SUFFIX):
    return at.strftime("%Y-%m-%dT%H%M%S-%fZ-") + suffix


def _old_run(root, suffix=SUFFIX, *, age=timedelta(days=8)):
    run = root / _run_id(NOW - age, suffix)
    run.mkdir(parents=True)
    (run / "diagnose.png").write_bytes(b"synthetic")
    return run


def test_uses_name_and_strict_utc_cutoff(tmp_path):
    old = _old_run(tmp_path)
    ancient = _old_run(tmp_path, age=timedelta(days=7, microseconds=1))
    boundary = _old_run(tmp_path, age=timedelta(days=7))
    recent = _old_run(tmp_path, age=timedelta(days=6))
    old_mtime = (NOW - timedelta(days=180)).timestamp()
    os.utime(recent, (old_mtime, old_mtime))
    notes = []

    assert live_capture.prune_expired_runs(tmp_path, NOW, note=notes.append) == [old.name, ancient.name]
    assert not old.exists() and not ancient.exists()
    assert boundary.is_dir() and recent.is_dir()
    assert all(any(name in note and "Alter" in note for note in notes) for name in (old.name, ancient.name))


def test_size_limit_counts_nested_files_and_prunes_oldest_until_at_limit(tmp_path):
    newest = _old_run(tmp_path, age=timedelta(days=1))
    middle = _old_run(tmp_path, age=timedelta(days=2))
    oldest = _old_run(tmp_path, age=timedelta(days=3))
    nested = newest / "nested"
    nested.mkdir()
    (nested / "more.png").write_bytes(b"123")
    notes = []

    assert live_capture.prune_expired_runs(tmp_path, NOW, max_bytes=12, note=notes.append) == [
        oldest.name, middle.name,
    ]
    assert not oldest.exists() and not middle.exists()
    assert sum(path.stat().st_size for path in newest.rglob("*.png")) == 12
    assert all(any(name in note and "Größengrenze" in note for note in notes)
               for name in (oldest.name, middle.name))


def test_protected_runs_are_excluded_from_size_limit(tmp_path):
    marked = _old_run(tmp_path, "b" * 32, age=timedelta(days=5))
    listed = _old_run(tmp_path, "c" * 32, age=timedelta(days=4))
    dataset = _old_run(tmp_path, "d" * 32, age=timedelta(days=3))
    removable = _old_run(tmp_path, age=timedelta(days=2))
    retained = _old_run(tmp_path, age=timedelta(days=1))
    (marked / "AUFBEWAHREN").touch()
    (tmp_path / "aufbewahren.txt").write_text(listed.name, encoding="utf-8")
    (dataset / DATASET_FILE).touch()

    assert live_capture.prune_expired_runs(tmp_path, NOW, max_bytes=9) == [removable.name]
    assert not removable.exists()
    for run in (marked, listed, dataset, retained):
        assert (run / "diagnose.png").read_bytes() == b"synthetic"


def test_marker_and_utf8_list_with_comments_protect_runs(tmp_path):
    marked = _old_run(tmp_path)
    listed = _old_run(tmp_path, "b" * 32)
    commented = _old_run(tmp_path, "c" * 32)
    (marked / "AuFbEwAhReN").touch()
    (tmp_path / "aufbewahren.txt").write_text(
        f"  # Aufnahmen für Replay\n\n  {listed.name.upper()}  \n# {commented.name}\n",
        encoding="utf-8-sig",
    )

    assert live_capture.prune_expired_runs(tmp_path, NOW) == [commented.name]
    assert (marked / "diagnose.png").is_file()
    assert (listed / "diagnose.png").is_file()


@pytest.mark.parametrize("name", [DATASET_FILE, HOLDOUT_LOG, STATES_HOLDOUT])
def test_nested_dataset_entry_protects_run(tmp_path, name):
    protected = _old_run(tmp_path)
    removable = _old_run(tmp_path, "b" * 32)
    entry = protected / "nested" / "dataset" / name
    entry.parent.mkdir(parents=True)
    if name == STATES_HOLDOUT:
        entry.mkdir()
    else:
        entry.touch()
    notes = []

    assert live_capture.prune_expired_runs(tmp_path, NOW, note=notes.append) == [removable.name]
    assert entry.exists()
    assert (protected / "diagnose.png").is_file()
    assert any(protected.name in note and "Prüfdatensatz" in note for note in notes)


@pytest.mark.parametrize("kind", ["invalid-utf8", "permission-error", "directory"])
def test_unreadable_list_aborts_with_note(tmp_path, monkeypatch, kind):
    run = _old_run(tmp_path)
    protection = tmp_path / "aufbewahren.txt"
    if kind == "directory":
        protection.mkdir()
    elif kind == "invalid-utf8":
        protection.write_bytes(b"\xff")
    else:
        protection.touch()
        read_text = Path.read_text

        def denied(path, *args, **kwargs):
            if path == protection:
                raise PermissionError("Test: kein Lesezugriff")
            return read_text(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", denied)
    notes = []

    assert live_capture.prune_expired_runs(tmp_path, NOW, note=notes.append) == []
    assert (run / "diagnose.png").is_file()
    assert any("aufbewahren.txt" in note for note in notes)


def test_only_exact_names_of_direct_child_directories(tmp_path):
    timestamp = NOW - timedelta(days=8)
    name = _run_id(timestamp)
    foreign = [
        "calibration", "ground_truth", "logs", name + ".partial", "x" + name, name[:-1],
        _run_id(timestamp, "B" * 32), _run_id(timestamp, "c" * 32).replace("T", "t"),
        name.replace("11", "99", 1),
        name.replace("-123456Z", "-12345Z"),
    ]
    for folder in foreign:
        (tmp_path / folder).mkdir()
    nested = _old_run(tmp_path / "logs")
    (tmp_path / name).write_bytes(b"ordinary file")

    assert live_capture.prune_expired_runs(tmp_path, NOW) == []
    assert (tmp_path / name).read_bytes() == b"ordinary file"
    assert all((tmp_path / folder).is_dir() for folder in foreign)
    assert (nested / "diagnose.png").is_file()


@pytest.mark.parametrize("kind", ["junction", "symlink", "file-symlink"])
def test_reparse_points_in_or_as_a_run_stay_with_external_target(tmp_path, kind):
    root = tmp_path / "runs"
    run = _old_run(root)
    external = tmp_path / "external"
    external.mkdir()
    image = external / "keep.png"
    image.write_bytes(b"outside")
    as_run = root / _run_id(NOW - timedelta(days=8), "b" * 32)
    inside = run / "nested" / "link"
    inside.parent.mkdir()
    links = [inside] if kind == "file-symlink" else [inside, as_run]
    if kind == "junction":
        if sys.platform != "win32":
            pytest.skip("NTFS-Junction nur unter Windows")
        import _winapi

        for link in links:
            _winapi.CreateJunction(str(external), str(link))
    else:
        try:
            for link in links:
                link.symlink_to(image if kind == "file-symlink" else external,
                                target_is_directory=kind == "symlink")
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                pytest.skip("Windows erlaubt diesem Konto keine Symlinks")
            raise
    unprotected = _old_run(root, "c" * 32)
    retained = _old_run(root, age=timedelta(days=1))
    notes = []

    assert live_capture.prune_expired_runs(root, NOW, max_bytes=9, note=notes.append) == [unprotected.name]
    assert (retained / "diagnose.png").is_file()
    assert all(link.exists() for link in links)
    assert (run / "diagnose.png").is_file()
    assert image.read_bytes() == b"outside"
    for candidate in [run, *links[1:]]:
        assert any(candidate.name in note for note in notes)


def test_delete_error_is_reported_and_next_run_is_deleted(tmp_path, monkeypatch):
    blocked = _old_run(tmp_path)
    removable = _old_run(tmp_path, "b" * 32)
    rmtree = shutil.rmtree

    def delete(path, *args, **kwargs):
        if path == blocked:
            raise PermissionError("Test: Löschung verweigert")
        return rmtree(path, *args, **kwargs)

    monkeypatch.setattr(shutil, "rmtree", delete)
    notes = []

    assert live_capture.prune_expired_runs(tmp_path, NOW, note=notes.append) == [removable.name]
    assert (blocked / "diagnose.png").is_file()
    assert not removable.exists()
    assert any(blocked.name in note and "verweigert" in note for note in notes)


def test_generated_run_id_matches_retention_pattern(calibration_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(live_capture, "utc_now", lambda: NOW)
    store = live_capture.CaptureStore(tmp_path / "runs", calibration_dir, CAMERAS)

    assert live_capture.prune_expired_runs(store.run_dir.parent, NOW) == []
    assert (store.run_dir / "run.json").is_file()
    assert not (store.run_dir / "AUFBEWAHREN").exists()
    assert live_capture.prune_expired_runs(store.run_dir.parent, NOW + timedelta(days=8)) == [store.run_id]


@pytest.mark.parametrize("blocked_age", [6, 8])
def test_failed_deletion_still_counts_toward_limit(tmp_path, monkeypatch, blocked_age):
    blocked = _old_run(tmp_path, age=timedelta(days=blocked_age))
    middle = _old_run(tmp_path, age=timedelta(days=2))
    newest = _old_run(tmp_path, age=timedelta(days=1))
    rmtree = shutil.rmtree

    def delete(path, *args, **kwargs):
        if path == blocked:
            raise PermissionError("Test: Löschung verweigert")
        return rmtree(path, *args, **kwargs)

    monkeypatch.setattr(shutil, "rmtree", delete)
    notes = []

    assert live_capture.prune_expired_runs(tmp_path, NOW, max_bytes=9, note=notes.append) == [
        middle.name, newest.name,
    ]
    assert not middle.exists() and not newest.exists()
    assert (blocked / "diagnose.png").is_file()
    assert any(blocked.name in note and "verweigert" in note for note in notes)


def test_partial_deletion_counts_only_the_remaining_bytes(tmp_path, monkeypatch):
    partial = _old_run(tmp_path, age=timedelta(days=3))
    (partial / "rest.png").write_bytes(b"123")
    middle = _old_run(tmp_path, age=timedelta(days=2))
    newest = _old_run(tmp_path, age=timedelta(days=1))
    rmtree = shutil.rmtree

    def delete(path, *args, **kwargs):
        if path == partial:
            (partial / "diagnose.png").unlink()
            raise PermissionError("Test: rest.png gesperrt")
        return rmtree(path, *args, **kwargs)

    monkeypatch.setattr(shutil, "rmtree", delete)

    # Vorher 12 + 9 + 9 = 30 Bytes; nach der Teillöschung 3 + 9 + 9 = 21 → nur ein weiterer Lauf muss weichen.
    assert live_capture.prune_expired_runs(tmp_path, NOW, max_bytes=12) == [middle.name]
    assert (partial / "rest.png").is_file() and newest.is_dir()


@pytest.mark.parametrize("change", ["eintrag", "unlesbar"])
def test_protection_list_is_reread_before_each_deletion(tmp_path, monkeypatch, change):
    first = _old_run(tmp_path, age=timedelta(days=2))
    second = _old_run(tmp_path, age=timedelta(days=1))
    original = live_capture._protected_run_ids
    calls = []

    def changed_during_inventory(root):
        calls.append(root)
        if len(calls) == 1:
            return original(root)
        if change == "unlesbar":
            raise ValueError("Test: Liste unlesbar")
        return {first.name.casefold()}

    monkeypatch.setattr(live_capture, "_protected_run_ids", changed_during_inventory)
    notes = []

    assert live_capture.prune_expired_runs(tmp_path, NOW, max_bytes=0, note=notes.append) == (
        [second.name] if change == "eintrag" else [])
    assert first.is_dir()
    assert any(first.name in note or "nicht lesbar" in note for note in notes)


def test_keep_marks_run_before_first_calibration_image(calibration_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(live_capture, "utc_now", lambda: NOW)
    write_new = live_capture._write_new
    written = []

    def observe_write(path, data):
        written.append(path)
        write_new(path, data)

    monkeypatch.setattr(live_capture, "_write_new", observe_write)
    root = tmp_path / "runs"
    store = live_capture.CaptureStore(root, calibration_dir, CAMERAS, keep=True)
    marker = store.run_dir / "AUFBEWAHREN"

    assert written[0] == marker
    assert marker.read_bytes() == b""
    assert live_capture.prune_expired_runs(root, NOW + timedelta(days=8), max_bytes=0) == []
    assert (store.run_dir / "run.json").is_file()


@pytest.mark.parametrize("keep", [True, False])
def test_worker_applies_keep_captures_flag(tmp_path, make_worker, keep):
    root = tmp_path / "runs"
    flags = ("--keep-captures",) if keep else ()
    worker = make_worker(extra_args=("--test-data-dir", str(root), *flags))
    wait_until(lambda: worker.source.started or worker.messages("error"), "Workerstart oder Fehler")

    assert worker.source.started, worker.messages("error")
    run, = root.iterdir()
    marker = run / "AUFBEWAHREN"
    if keep:
        assert marker.read_bytes() == b""
    else:
        assert not marker.exists()


@pytest.mark.parametrize("problem", [None, "list", "delete"])
def test_worker_prunes_before_creating_capture_run_and_reports(tmp_path, monkeypatch, make_worker, problem):
    root = tmp_path / "runs"
    old = _old_run(root)
    monkeypatch.setattr(live_capture, "utc_now", lambda: NOW)
    if problem == "list":
        (root / "aufbewahren.txt").write_bytes(b"\xff")
    elif problem == "delete":
        def denied(path):
            assert path == old
            raise PermissionError("Test: Löschung verweigert")

        monkeypatch.setattr(shutil, "rmtree", denied)
    observed = []
    mkdir = Path.mkdir

    def observe_creation(path, *args, **kwargs):
        if path.parent == root and path.name.startswith(NOW.strftime("%Y-%m-%dT")):
            observed.append(old.exists())
        return mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", observe_creation)
    worker = make_worker(extra_args=("--test-data-dir", str(root)))
    wait_until(lambda: worker.source.started, "simulierte Bildquelle gestartet")

    assert observed == [problem is not None]
    assert old.exists() is (problem is not None)
    assert any((folder / "run.json").is_file() for folder in root.iterdir())
    assert ("aufbewahren.txt" if problem == "list" else old.name) in worker.err.getvalue()
    if problem == "delete":
        assert "verweigert" in worker.err.getvalue()


def test_worker_preserves_run_containing_loaded_calibration(tmp_path, monkeypatch, calibration_dir, make_worker):
    root = tmp_path / "runs"
    old = _old_run(root)
    removable = _old_run(root, "b" * 32)
    active = old / "calibration"
    shutil.copytree(calibration_dir, active)
    monkeypatch.setattr(live_capture, "utc_now", lambda: NOW)

    worker = make_worker(calibration_dir=root / ".." / active.relative_to(tmp_path),
                         extra_args=("--test-data-dir", str(root)))
    wait_until(lambda: worker.source.started or worker.messages("error"), "Workerstart oder Fehler")

    assert worker.source.started, worker.messages("error")
    assert not removable.exists()
    captured, = (folder for folder in root.iterdir() if (folder / "run.json").is_file())
    for camera in CAMERAS:
        for name in ("board.json", "board_reference.png"):
            original = (active / camera / name).read_bytes()
            assert (captured / "calibration" / camera / name).read_bytes() == original
    assert old.name in worker.err.getvalue() and "aktive Kalibrierung" in worker.err.getvalue()


def test_protection_list_name_is_case_insensitive(tmp_path):
    from localdarts_vision.live_capture import _protected_run_ids

    run = "2026-01-01T000000-000000Z-" + "a" * 32
    (tmp_path / "AUFBEWAHREN.TXT").write_text("# Kommentar\n" + run.upper() + "\n", encoding="utf-8")
    assert _protected_run_ids(tmp_path) == {run.casefold()}
