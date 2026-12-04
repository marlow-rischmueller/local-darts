"""N1: Ausschließlich temporäre Ziele und synthetische Sicherungsgenerationen."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from threading import Event

import pytest

from localdarts.server.settings import Settings
from localdarts.storage import backup
from test_server_backups import Clock, generation, generations, settings, start, wait_for  # noqa: F401
from test_server_support import SAME

NETWORK = "/api/backups/network"
MARKER = "FERTIG.sha256"


@pytest.fixture
def configured(settings):
    return replace(settings, network_backup_dir=settings.data_root / "netz-ziel")


def snapshot(root):
    return {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest() if p.is_file() else None
            for p in root.rglob("*")}


def assert_pathless(response, configured):
    for path in (configured.data_root, configured.network_backup_dir, Path("Z:/LocalDartsSicherung")):
        assert str(path).lower().replace("\\", "/") not in response.text.lower().replace("\\\\", "/")


def run_network(client, configured):
    response = client.post(NETWORK, headers=SAME, json={})
    assert response.status_code == 202, response.text
    assert response.json() == {"status": "running"}
    assert_pathless(response, configured)
    status = wait_for(lambda: result if (result := client.get(NETWORK)).json()["status"] != "running" else None)
    assert status.status_code == 200
    assert_pathless(status, configured)
    return status


def test_target_setting(tmp_path, monkeypatch):
    monkeypatch.delenv("LOCALDARTS_NETWORK_BACKUP_DIR", raising=False)
    assert Settings(tmp_path).network_backup_dir == Path(r"Z:\LocalDartsSicherung")
    target = tmp_path / "example"
    monkeypatch.setenv("LOCALDARTS_NETWORK_BACKUP_DIR", str(target))
    assert Settings(tmp_path).network_backup_dir == target


def test_missing_target_and_same_origin(configured):
    configured = replace(configured, network_backup_dir=configured.data_root / "fehlendes-laufwerk" / "netz-ziel")
    with start(configured, Clock()) as client:
        generation(configured)
        assert client.get(NETWORK).json()["status"] == "idle"
        assert client.get(NETWORK).json()["last_network_backup"] is None
        assert client.post(NETWORK, json={}).status_code in (400, 403)
        assert client.post(NETWORK, headers={**SAME, "Origin": "https://example.test"}, json={}).status_code == 403
        response = run_network(client, configured)
        assert response.json()["status"] == "failed"
        assert response.json()["message"] == "Netzlaufwerk nicht erreichbar"
        assert_pathless(response, configured)
        assert not configured.network_backup_dir.exists()
        assert client.get("/api/health").json()["backup_failed"] is False


def test_latest_verified_generation_and_existing_target_untouched(configured):
    target = configured.network_backup_dir
    target.mkdir()
    existing = target / "vorhanden"
    existing.mkdir()
    (existing / MARKER).write_bytes(b"vorhandene Daten")
    before = snapshot(target)
    clock = Clock()
    with start(configured, clock) as client:
        generation(configured)
        assert snapshot(target) == before  # Start und Statusabfrage schreiben nichts ins Ziel.
        clock.now += timedelta(minutes=1)
        assert client.post("/api/backups/now", headers=SAME, json={}).status_code == 201
        source = generation(configured, 2)
        clock.now += timedelta(minutes=1)
        assert client.post("/api/backups/now", headers=SAME, json={}).status_code == 201
        (generation(configured, 3) / backup.DB_NAME).write_bytes(b"defekt")
        response = run_network(client, configured)
        assert response.json()["status"] == "ok", response.text
        body = response.json()
        last = body["last_network_backup"]
        assert set(last) == {"created_at", "size_bytes"}
        assert body["created_at"] == clock.now.isoformat()
        assert_pathless(response, configured)
        status = client.get(NETWORK)
        assert_pathless(status, configured)
        assert status.json() == body
        copied, = set(target.iterdir()) - {existing}
        assert copied.name == f"network-{clock.now:%Y%m%d-%H%M%S-%f}-1"
        assert backup.verify_backup(copied / source.name).ok
        hashes = {f"{source.name}/{rel}": digest for rel, digest in snapshot(source).items() if digest}
        marker = copied / MARKER
        assert marker.read_text(encoding="utf-8").splitlines() == [
            f"{digest}  {rel}" for rel, digest in sorted(hashes.items())
        ] + [f"# VOLLSTÄNDIG {len(hashes)}"]
        from localdarts.storage.network_backup import is_complete
        assert is_complete(copied)
        assert body["size_bytes"] == sum(p.stat().st_size for p in source.rglob("*") if p.is_file())
        assert generations(configured)[1] == source
        assert {"vorhanden": None, f"vorhanden/{MARKER}": snapshot(target)[f"vorhanden/{MARKER}"]} == before
        # Auch jeder neue Auftrag mit eigener Kennung muss eine vorhandene Kollision unangetastet lassen.
        reserved = target / f"network-{clock.now:%Y%m%d-%H%M%S-%f}-2"
        reserved.mkdir()
        (reserved / "vorhanden").write_bytes(b"bleibt")
        before_collision = snapshot(target)
        collision = run_network(client, configured)
        assert collision.json()["status"] == "failed"
        assert collision.json()["detail"] == "network_backup_exists"
        assert_pathless(collision, configured)
        assert snapshot(target) == before_collision
        assert client.get(NETWORK).json()["last_network_backup"] == last


def test_read_only_target(configured, monkeypatch):
    target = configured.network_backup_dir
    target.mkdir()
    mkdir = Path.mkdir

    def deny_write(path, *args, **kwargs):
        if path.parent == target:
            raise PermissionError(f"schreibgeschützt: {path}")
        return mkdir(path, *args, **kwargs)

    with start(configured, Clock()) as client:
        generation(configured)
        monkeypatch.setattr(Path, "mkdir", deny_write)
        response = run_network(client, configured)
        assert response.json()["status"] == "failed"
        assert response.json()["detail"] == "network_backup_failed"
        assert_pathless(response, configured)
        assert list(target.iterdir()) == []
        assert client.get("/api/health").json()["backup_failed"] is False


@pytest.mark.parametrize("fail", ["copy", "hash"])
def test_partial_or_bad_copy_never_publishes_marker(configured, monkeypatch, fail):
    from localdarts.storage import network_backup

    target = configured.network_backup_dir
    target.mkdir()
    with start(configured, Clock()) as client:
        generation(configured)
        copy_file = network_backup._copy_file

        def faulty_copy(source, destination, cancelled):
            if source.name == backup.DB_NAME and fail == "copy":
                with destination.open("xb") as file:
                    file.write(b"unvollstaendig")
                raise OSError(f"Kopie unterbrochen: {destination}")
            if source.name == backup.DB_NAME and fail == "hash":
                source = source.with_name(backup.MANIFEST_NAME)
            return copy_file(source, destination, cancelled)

        monkeypatch.setattr(network_backup, "_copy_file", faulty_copy)
        response = run_network(client, configured)
        assert response.json()["status"] == "failed"
        assert response.json()["detail"] == ("network_backup_hash_failed" if fail == "hash"
                                             else "network_backup_failed")
        assert_pathless(response, configured)
        partial, = target.iterdir()
        assert list(partial.rglob(backup.DB_NAME))
        assert not (partial / MARKER).exists()
        assert client.get(NETWORK).json()["last_network_backup"] is None
        assert client.get("/api/health").json()["backup_failed"] is False


@pytest.mark.parametrize("failure", ["short_write", "exception"])
def test_partial_marker_write_never_counts_as_complete(configured, monkeypatch, failure):
    from contextlib import contextmanager
    from types import SimpleNamespace
    from localdarts.storage.network_backup import is_complete

    configured.network_backup_dir.mkdir()
    path_open = Path.open
    writes = []

    @contextmanager
    def partial_marker(path, *args, **kwargs):
        with path_open(path, *args, **kwargs) as handle:
            def write(data):
                writes.append(data)
                handle.write(data[:12])
                if failure == "exception":
                    raise OSError("Marker unterbrochen")
                return 12
            yield SimpleNamespace(write=write, flush=handle.flush, fileno=handle.fileno)

    def intercepted_open(path, *args, **kwargs):
        if path.name == MARKER and args == ("xb",):
            return partial_marker(path, *args, **kwargs)
        return path_open(path, *args, **kwargs)

    with start(configured, Clock()) as client:
        generation(configured)
        monkeypatch.setattr(Path, "open", intercepted_open)
        response = run_network(client, configured)
        assert response.json()["status"] == "failed"
        copied, = configured.network_backup_dir.iterdir()
        assert (copied / MARKER).stat().st_size == 12
        assert len(writes) == 1
        assert b"# VOLLST" in writes[0]
        assert not is_complete(copied)
        assert response.json()["last_network_backup"] is None


def test_parallel_click_and_probe_timeout(configured, monkeypatch):
    from localdarts.server import backups

    configured.network_backup_dir.mkdir()
    entered, release = Event(), Event()
    plain_path = backups.plain_path

    def slow_target(path):
        if path == configured.network_backup_dir:
            entered.set()
            assert release.wait(10)
        return plain_path(path)

    with start(configured, Clock()) as client, ThreadPoolExecutor(max_workers=1) as executor:
        generation(configured)
        monkeypatch.setattr(backups, "plain_path", slow_target)
        monkeypatch.setattr(backups, "_NETWORK_PROBE_TIMEOUT_S", 1)
        request = executor.submit(client.post, NETWORK, headers=SAME, json={})
        try:
            assert entered.wait(5)
            concurrent = client.post(NETWORK, headers=SAME, json={})
            assert concurrent.status_code == 409
            assert concurrent.json()["detail"] == "backup_running"
            assert client.get("/api/health").json()["backup_failed"] is False
            response = request.result(timeout=1)
            assert response.status_code == 202
            response = wait_for(lambda: r if (r := client.get(NETWORK)).json()["status"] == "failed" else None)
            assert response.json()["message"] == "Netzlaufwerk nicht erreichbar"
            assert list(configured.network_backup_dir.iterdir()) == []
        finally:
            release.set()


def test_no_verified_source_creates_nothing(configured):
    configured.network_backup_dir.mkdir()
    with start(configured, Clock()) as client:
        (generation(configured) / backup.DB_NAME).write_bytes(b"defekt")
        response = run_network(client, configured)
        assert response.json()["status"] == "failed"
        assert response.json()["detail"] == "no_verified_backup"
        assert_pathless(response, configured)
        assert list(configured.network_backup_dir.iterdir()) == []


def test_parallel_click_during_copy_and_local_backup_remains_available(configured, monkeypatch):
    from localdarts.storage import network_backup

    configured.network_backup_dir.mkdir()
    entered, release = Event(), Event()
    copy_file = network_backup._copy_file

    def slow_copy(source, destination, cancelled):
        entered.set()
        assert release.wait(10)
        return copy_file(source, destination, cancelled)

    with start(configured, Clock()) as client, ThreadPoolExecutor(max_workers=1) as executor:
        generation(configured)
        monkeypatch.setattr(network_backup, "_copy_file", slow_copy)
        request = executor.submit(client.post, NETWORK, headers=SAME, json={})
        try:
            assert entered.wait(5)
            assert request.result(timeout=1).status_code == 202
            assert client.get(NETWORK).json()["status"] == "running"
            response = client.post(NETWORK, headers=SAME, json={})
            assert response.status_code == 409
            assert response.json()["detail"] == "backup_running"
            assert client.post("/api/backups/now", headers=SAME, json={}).status_code == 201
        finally:
            release.set()
        status = wait_for(lambda: r if (r := client.get(NETWORK)).json()["status"] == "ok" else None)
        assert_pathless(status, configured)
        assert len(list(configured.network_backup_dir.glob("*/FERTIG.sha256"))) == 1


def test_shutdown_during_copy_leaves_no_completion_marker(configured, monkeypatch):
    from localdarts.storage import network_backup

    configured.network_backup_dir.mkdir()
    copy_file = network_backup._copy_file

    def interrupted(source, destination, cancelled):
        copy_file(source, destination, cancelled)
        raise backup.BackupCancelled

    with start(configured, Clock()) as client:
        generation(configured)
        monkeypatch.setattr(network_backup, "_copy_file", interrupted)
        response = run_network(client, configured)
        assert response.json()["status"] == "failed"
        assert response.json()["detail"] == "backup_cancelled"
        assert_pathless(response, configured)
        partial, = configured.network_backup_dir.iterdir()
        assert list(partial.rglob("*"))
        assert not (partial / MARKER).exists()
        assert client.get(NETWORK).json()["last_network_backup"] is None


def test_missing_target_is_created_when_parent_is_reachable(configured):
    with start(configured, Clock()) as client:
        generation(configured)
        assert not configured.network_backup_dir.exists()
        response = run_network(client, configured)
        assert response.json()["status"] == "ok"
        assert len(list(configured.network_backup_dir.glob("*/FERTIG.sha256"))) == 1


def test_rotation_only_spares_the_generation_with_an_open_source_handle(configured, monkeypatch):
    from localdarts.server.backups import Backups
    from localdarts.storage import EventStore, network_backup

    configured.network_backup_dir.mkdir()
    clock = Clock()
    runner = Backups(configured, clock)
    EventStore(runner.database).close()
    runner.tick("startup")
    entered, release = Event(), Event()
    copy_file = network_backup._copy_file
    rotate = backup.rotate_backups
    rotations = []

    def held_source(source, destination, cancelled):
        with source.open("rb"):
            entered.set()
            assert release.wait(10)
            return copy_file(source, destination, cancelled)

    def checked_rotation(*args, **kwargs):
        if not release.is_set():
            assert source not in {entry.path for entry in kwargs["known_valid"]}
        rotations.append(True)
        return rotate(*args, **kwargs)

    monkeypatch.setattr(network_backup, "_copy_file", held_source)
    monkeypatch.setattr(backup, "rotate_backups", checked_rotation)
    runner.start_network()
    try:
        assert entered.wait(5)
        source = generation(configured)
        clock.now += timedelta(minutes=1)
        runner.run_now()
        assert not runner.failed
        assert runner._rotation_pending
        assert rotations == [True]
    finally:
        release.set()
    wait_for(lambda: runner.network_status()["status"] == "ok")
    runner._network_thread.join(5)
    runner.tick("scheduled")
    assert not runner.failed
    assert not runner._rotation_pending
    assert rotations == [True, True]


def test_shutdown_does_not_wait_for_hung_network_io(configured, monkeypatch):
    from time import monotonic
    from localdarts.server.backups import Backups
    from localdarts.storage import EventStore, network_backup

    configured.network_backup_dir.mkdir()
    runner = Backups(configured, Clock())
    EventStore(runner.database).close()
    runner.tick("startup")
    entered, release = Event(), Event()
    copy_file = network_backup._copy_file

    def blocked_copy(source, destination, cancelled):
        entered.set()
        assert release.wait(10)
        return copy_file(source, destination, cancelled)

    monkeypatch.setattr(network_backup, "_copy_file", blocked_copy)
    runner.start_network()
    try:
        assert entered.wait(5)
        assert runner._network_thread.daemon
        before = monotonic()
        runner.request_stop()
        runner.join(0.1)
        assert monotonic() - before < 1
        assert runner.network_status()["status"] == "running"
    finally:
        release.set()
    wait_for(lambda: runner.network_status()["status"] == "failed")
    assert not list(configured.network_backup_dir.glob("*/FERTIG.sha256"))
