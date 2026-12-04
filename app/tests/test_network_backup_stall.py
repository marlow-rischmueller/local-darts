"""N1 Review 2: Stillstand, Quellschutz und Zielprüfung ausschließlich mit temporären Daten."""
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Event
from time import sleep

import pytest

from localdarts.server import backups
from localdarts.storage import EventStore, backup, network_backup
from test_server_backups import Clock, generation, settings, start, wait_for  # noqa: F401
from test_server_network_backup import NETWORK, configured, run_network, snapshot  # noqa: F401
from test_server_support import SAME


@pytest.fixture
def runner(configured):
    instance = backups.Backups(configured, Clock())
    EventStore(instance.database).close()
    instance.tick("startup")
    yield instance
    instance.request_stop()


def test_stall_fails_without_status_polling_and_retry_uses_new_folder(runner, monkeypatch):
    assert backups.NETWORK_STALL_S == 600
    monkeypatch.setattr(backups, "NETWORK_STALL_S", 0.1)
    entered, release = Event(), Event()
    copy_file = network_backup._copy_file

    def blocked_first_copy(source, destination, cancelled):
        if not entered.is_set():
            with source.open("rb"):
                entered.set()
                assert release.wait(10)
        return copy_file(source, destination, cancelled)

    monkeypatch.setattr(network_backup, "_copy_file", blocked_first_copy)
    runner.start_network()
    old_thread = runner._network_thread
    try:
        assert entered.wait(5)
        old_folder, = runner.settings.network_backup_dir.iterdir()
        wait_for(lambda: runner._network_state["status"] == "failed")
        assert runner.network_status()["message"] == "Netzlaufwerk antwortet nicht"
        assert not network_backup.is_complete(old_folder)
        assert not runner.failed
        runner.start_network()  # Gleiche Uhrzeit, dennoch neuer exklusiver Ordner.
        wait_for(lambda: runner.network_status()["status"] == "ok")
        successful = runner.network_status()
        assert len(list(runner.settings.network_backup_dir.iterdir())) == 2
        assert len(list(runner.settings.network_backup_dir.glob("*/FERTIG.sha256"))) == 1
    finally:
        release.set()
        old_thread.join(5)
    assert not old_thread.is_alive()
    assert runner.network_status() == successful
    assert not network_backup.is_complete(old_folder)
    assert not (old_folder / network_backup.MARKER_NAME).exists()


def test_expired_worker_cannot_publish_success_or_release_a_new_run(runner, monkeypatch):
    monkeypatch.setattr(backups, "NETWORK_STALL_S", 0.2)
    first_entered, first_release = Event(), Event()
    second_entered, second_release = Event(), Event()

    def ignores_cancellation(*args, **kwargs):
        if not first_entered.is_set():
            first_entered.set()
            assert first_release.wait(10)
        else:
            second_entered.set()
            assert second_release.wait(10)
        return 999

    monkeypatch.setattr(network_backup, "copy_latest", ignores_cancellation)
    runner.start_network()
    first_thread = runner._network_thread
    try:
        assert first_entered.wait(5)
        wait_for(lambda: runner.network_status()["status"] == "failed")
        monkeypatch.setattr(backups, "NETWORK_STALL_S", 600)
        runner.start_network()
        assert second_entered.wait(5)
        first_release.set()
        first_thread.join(5)
        assert not first_thread.is_alive()
        assert runner.network_status()["status"] == "running"
        assert runner.last_network_backup is None
        with pytest.raises(backups.BackupBusy):
            runner.start_network()
    finally:
        first_release.set()
        second_release.set()
        first_thread.join(5)
        runner._network_thread.join(5)


def test_copy_checkpoints_reset_stall_deadline(runner, monkeypatch):
    monkeypatch.setattr(backups, "NETWORK_STALL_S", 0.15)
    copy_file = network_backup._copy_file

    def progressing(source, destination, cancelled):
        if source.name == backup.DB_NAME:
            with source.open("rb") as reader, destination.open("xb") as writer:
                for _ in range(5):
                    writer.write(reader.read(10))
                    assert not cancelled()
                    sleep(0.05)
                writer.write(reader.read())
                assert not cancelled()
            return
        return copy_file(source, destination, cancelled)

    monkeypatch.setattr(network_backup, "_copy_file", progressing)
    runner.start_network()
    wait_for(lambda: runner.network_status()["status"] != "running")
    assert runner.network_status()["status"] == "ok"


def test_all_other_generations_rotate_even_after_network_stall(runner, monkeypatch):
    monkeypatch.setattr(backups, "NETWORK_STALL_S", 0.1)
    entered, release = Event(), Event()
    copy_file = network_backup._copy_file
    source = next(iter(backup.list_backups(runner.directory).valid)).path
    clock = runner.clock

    def blocked_copy(source, destination, cancelled):
        with source.open("rb"):
            entered.set()
            assert release.wait(10)
        return copy_file(source, destination, cancelled)

    monkeypatch.setattr(network_backup, "_copy_file", blocked_copy)
    runner.start_network()
    old_thread = runner._network_thread
    try:
        assert entered.wait(5)
        wait_for(lambda: runner.network_status()["status"] == "failed")
        # Mehrere reguläre Generationen desselben Tages erzwingen Rotation auch ohne alte Tagesplätze.
        clock.now += timedelta(minutes=1)
        obsolete = runner.create(clock.now, "scheduled").path
        clock.now += timedelta(minutes=1)
        newest = runner.create(clock.now, "scheduled").path
        runner._rotate(clock.now, backup.list_backups(runner.directory).valid, None)
        assert source.is_dir()
        assert newest.is_dir()
        assert not obsolete.exists()
        assert not runner.failed
    finally:
        release.set()
        old_thread.join(5)
    runner._rotate(clock.now, backup.list_backups(runner.directory).valid, None)
    assert not source.exists()
    assert newest.is_dir()


@pytest.mark.parametrize("relative", [False, True])
def test_overlap_is_rejected_before_probe_creates_target(configured, monkeypatch, relative):
    with start(configured, Clock()) as client:
        local = generation(configured).parent
        target = local / "unzulässiges-netzziel"
        if relative:
            monkeypatch.chdir(configured.data_root)
            target = Path("live501/app/backups/unzulässiges-netzziel")
        altered = replace(configured, network_backup_dir=target)
    with start(altered, Clock()) as client:
        generation(altered)
        before = snapshot(local)
        status = run_network(client, altered).json()
        assert status["status"] == "failed"
        assert snapshot(local) == before
        assert not (local / "unzulässiges-netzziel").exists()


def test_direct_copy_rejects_normalized_overlap_before_any_creation(runner):
    # Der lexikalische Umweg über ".." muss dieselbe Grenze beachten.
    target = runner.directory.parent / "anderer-ordner" / ".." / "backups" / "neu"
    before = snapshot(runner.directory)
    with pytest.raises(backup.BackupError, match="lokalen Sicherungsbestand"):
        network_backup.copy_latest(runner.directory, target, runner.clock.now, None)
    assert snapshot(runner.directory) == before
