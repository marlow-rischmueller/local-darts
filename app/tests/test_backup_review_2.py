"""PK-09 Runde 3: Regressionen aus pk-09-review-2 und Managerfestlegungen."""

import json
import os
import sys
from pathlib import Path

import pytest

from localdarts.storage import EventStore
from localdarts.storage import backup as backup_module
from localdarts.storage.store import RestoreInterruptedError
from localdarts.storage.backup import BackupError, RestoreRefused, create_backup, restore_backup
from test_backup import (
    JOURNAL, NOW, crash_process, list_backups, restore_case, small_db, tree_bytes,
    verify_backup,
)


def stale_directory(path, monkeypatch):
    # Feste Uhr und explizite mtime, ohne Sleeps oder Abhängigkeit von der Systemzeit.
    monkeypatch.setattr(backup_module.time, "time", lambda: 2_000_000_000)
    os.utime(path, (1_000_000_000, 1_000_000_000))


def owned_failed_attempt(db, root):
    """Echten Fehlversuch erzeugen; dessen Markerformat bleibt Sache der Implementierung."""
    with pytest.raises(BackupError):
        create_backup(db, root, now=NOW, extra_files=[root / "missing.json"])
    failed, = list_backups(root).failed
    return failed.path


@pytest.mark.parametrize("name", ["failed-private", "tmp-private"])
def test_review_2_purge_preserves_unmarked_directories(tmp_path, monkeypatch, name):
    db = small_db(tmp_path)
    root = tmp_path / "backups"
    unrelated = root / name
    unrelated.mkdir(parents=True)
    (unrelated / "keep.txt").write_bytes(b"not a backup attempt")
    stale_directory(unrelated, monkeypatch)
    before = tree_bytes(unrelated)

    result = create_backup(db, root, now=NOW)

    assert unrelated.is_dir(), "Ordner allein aufgrund seines Namens geloescht"
    assert tree_bytes(unrelated) == before
    assert verify_backup(result.path).ok


@pytest.mark.parametrize("name", ["failed-live", "tmp-live"])
@pytest.mark.parametrize("owned", [False, True], ids=["unmarked", "own-marker"])
def test_review_2_stage_failure_preserves_live_target_before_journal(
    tmp_path, monkeypatch, name, owned,
):
    generation, live, newer = restore_case(tmp_path)
    root = tmp_path / "root"
    root.mkdir()
    target = root / name
    if owned:
        # Auch ein eigener Marker darf niemals die Loeschung des Ziels erlauben.
        attempt = owned_failed_attempt(live / "localdarts.db", root)
        attempt.rename(target)
        for entry in live.iterdir():
            entry.rename(target / entry.name)
        live.rmdir()
    else:
        live.rename(target)
    (target / "outside-backup-scope.txt").write_bytes(b"must survive without safety copy")
    stale_directory(target, monkeypatch)
    before = tree_bytes(target)
    failure = OSError("injected staging failure")
    stages = []

    def fail_stage(*args):
        stages.append(True)
        assert not (target / JOURNAL).exists()
        raise failure

    monkeypatch.setattr(backup_module, "_stage", fail_stage)
    with pytest.raises(BackupError) as raised:
        restore_backup(generation.path, target, overwrite=True, safety_dir=root, now=NOW)

    assert raised.value.__cause__ is failure
    assert stages == [True]
    assert target.is_dir(), "Vorsicherung hat Liveziel vor dem Journal geloescht"
    assert tree_bytes(target) == before
    assert not (target / JOURNAL).exists()
    assert any(item.reason == "pre-restore" for item in list_backups(root).valid)
    store = EventStore(target / "localdarts.db")
    try:
        assert len(store.load_events("m-bkp")) == len(newer)
    finally:
        store.close()


def test_review_2_purge_preserves_marked_ancestor_of_source(tmp_path, monkeypatch):
    db = small_db(tmp_path)
    root = tmp_path / "root"
    ancestor = owned_failed_attempt(db, root)
    generation = create_backup(db, ancestor / "generations", now=NOW)
    _, target, _ = restore_case(tmp_path)
    before = tree_bytes(ancestor)
    reached_stage = []

    def fail_stage(*args):
        reached_stage.append(True)
        raise OSError("injected staging failure")

    monkeypatch.setattr(backup_module, "_stage", fail_stage)
    with pytest.raises(BackupError):
        restore_backup(generation.path, target, overwrite=True, safety_dir=root, now=NOW)

    assert reached_stage == [True]
    assert ancestor.is_dir(), "Eigener Marker erlaubt keine Loeschung eines Quellvorfahren"
    assert tree_bytes(ancestor) == before
    assert verify_backup(generation.path).ok


def symlink_or_skip(link, destination):
    try:
        link.symlink_to(destination)
    except OSError as exc:
        if sys.platform == "win32":
            pytest.skip(f"Windows erlaubt keinen DB-Symlink: {exc}")
        raise


@pytest.mark.parametrize("journal_location", ["supplied", "resolved"])
@pytest.mark.parametrize("real_symlink", [False, True], ids=["resolve-monkeypatch", "symlink"])
def test_review_2_store_checks_both_db_parents_before_open(
    tmp_path, monkeypatch, journal_location, real_symlink,
):
    external = small_db(tmp_path)
    target = tmp_path / "target"
    target.mkdir()
    supplied = target / "localdarts.db"
    if real_symlink:
        symlink_or_skip(supplied, external)
    else:
        resolve = Path.resolve

        def redirect(path, *args, **kwargs):
            if path == supplied:
                return external
            return resolve(path, *args, **kwargs)

        monkeypatch.setattr(Path, "resolve", redirect)
    parent = target if journal_location == "supplied" else external.parent
    (parent / JOURNAL).write_bytes(b"interrupted journal")
    before = tree_bytes(tmp_path)
    opened = []
    connect = backup_module.sqlite3.connect

    def track_connect(*args, **kwargs):
        opened.append(True)
        return connect(*args, **kwargs)

    monkeypatch.setattr(backup_module.sqlite3, "connect", track_connect)
    with pytest.raises(RestoreInterruptedError):
        store = EventStore(supplied)
        store.close()
    assert opened == [], "Journal muss vor sqlite3.connect geprueft werden"
    assert tree_bytes(tmp_path) == before


def test_review_2_restore_refuses_db_symlink_before_work(tmp_path, monkeypatch):
    generation, target, _ = restore_case(tmp_path)
    external = tmp_path / "external.db"
    (target / "localdarts.db").rename(external)
    symlink_or_skip(target / "localdarts.db", external)
    before = tree_bytes(tmp_path)

    def unexpected_work(*args, **kwargs):
        pytest.fail("Restore beginnt trotz symbolisch verlinkter Ziel-DB")

    monkeypatch.setattr(backup_module, "_safety_backup", unexpected_work)
    monkeypatch.setattr(backup_module, "_stage", unexpected_work)
    monkeypatch.setattr(backup_module, "_swap", unexpected_work)
    with pytest.raises(RestoreRefused):
        restore_backup(generation.path, target, overwrite=True, safety_dir=tmp_path / "safe", now=NOW)
    assert (target / "localdarts.db").is_symlink()
    assert tree_bytes(tmp_path) == before


def test_review_2_recovery_crash_after_returning_old_db_symlink_blocks_store(tmp_path):
    # Historischen Abbruchzustand vor Journalentfernung nachbilden. Neue Restores
    # muessen Symlinks ablehnen; Recovery muss bestehende Altjournale noch sperren.
    generation, target, _ = restore_case(tmp_path)
    external = tmp_path / "external.db"
    (target / "localdarts.db").rename(external)
    token = "a" * 32
    old = target / f".restore-old-{token}"
    old.mkdir()
    symlink_or_skip(old / "localdarts.db", external)
    (target / "files").rename(old / "files")
    (target / "localdarts.db").write_bytes((generation.path / "localdarts.db").read_bytes())
    (target / "files").mkdir()
    (target / "files" / "config.json").write_bytes(b'{"restored": true}')
    (target / JOURNAL).write_text(json.dumps({
        "version": 1, "intent": "restore", "token": token,
        "generation": str(generation.path), "originals": ["localdarts.db", "files"],
    }), encoding="utf-8")

    crash_process(generation, target, "recover_localdarts.db", mode="recover")

    assert (target / JOURNAL).is_file()
    assert (target / "localdarts.db").is_symlink()
    assert (target / "localdarts.db").resolve() == external
    assert (target / "files" / "config.json").read_bytes() == b'{"restored": true}'
    assert (old / "files" / "config.json").read_bytes() == b'{"live": true}'
    before = tree_bytes(tmp_path)
    with pytest.raises(RestoreInterruptedError):
        store = EventStore(target / "localdarts.db")
        store.close()
    assert tree_bytes(tmp_path) == before
