"""E-86, SIMULIERT: echter Server und SQLite mit blockiertem atomarem Dateiaustausch."""

import hashlib
import importlib
import json
import logging
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from localdarts.server import Settings, create_app
from localdarts.server import confirmation, report
from localdarts.server.data_dir_lock import DataDirInUseError
from localdarts.server.exports import Exports
from helpers import config
from localdarts.storage import EventStore, GameSession, StorageError
from test_live_bridge import Spawner, Tick, wait_for
from test_server_support import SAME, command, dart, get_state, make_client, new_match, ok, seed_legacy_match


def export_status(client, mid):
    response = client.get(f"/api/matches/{mid}/export-status")
    return response.json() if response.status_code == 200 else {}


def reopen_after_exporter_exit(app, settings):
    thread = app.state.matches.exports._thread
    thread.join(2)
    assert not thread.is_alive()
    reopened = None

    def try_reopen():
        nonlocal reopened
        try:
            reopened = create_app(settings)
        except DataDirInUseError:
            return False  # Der Cleanup-Thread muss das Handle nach join noch schließen.
        return True

    wait_for(try_reopen, what="Datenstamm wieder frei")
    return reopened


def enable_confirmation(client, mid):
    response = client.post(f"/api/matches/{mid}/confirmation", headers=SAME, json={
        "type": "meta", "annotation_id": "meta", "confirmation_mode": True,
    })
    assert response.status_code == 200
    return response


_LIGA_HASH = hashlib.sha256(b"Liga 2024").hexdigest()


@pytest.mark.parametrize(("first_id", "second_id", "first_stem", "second_stem", "create_during_export"), [
    ("Liga 2024", _LIGA_HASH, f"h.{_LIGA_HASH}", _LIGA_HASH, False),
    ("SpielA", "spiela", "h." + hashlib.sha256(b"SpielA").hexdigest(), "spiela", False),
    ("ſpiel", "Spiel", "h." + hashlib.sha256("ſpiel".encode("utf-8")).hexdigest(),
     "h." + hashlib.sha256(b"Spiel").hexdigest(), True),
])
def test_export_filenames_are_distinct_on_windows(tmp_path, monkeypatch, first_id, second_id,
                                                 first_stem, second_stem, create_during_export):
    def seed(store, mid, player):
        GameSession.start(store, config((player,), match_id=mid), 1.0)
        store.add_annotation(mid, annotation_id="meta", kind="session_meta", key="", at=2.0,
                             data={"confirmation_mode": True})

    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        seed(store, first_id, "A")
        if not create_during_export:
            seed(store, second_id, "B")

    entered, release = threading.Event(), threading.Event()
    original = report.os.replace

    def block_first_replace(source, destination):
        if not entered.is_set():
            entered.set()
            assert release.wait(8)
        original(source, destination)

    if create_during_export:
        monkeypatch.setattr(report.os, "replace", block_first_replace)

    with make_client(create_app(Settings(data_dir=tmp_path))) as client:
        if create_during_export:
            try:
                assert entered.wait(2)
                assert new_match(client, match_id=second_id, players=["B"], replace_match_ids=[first_id])["match_id"] == second_id
                enable_confirmation(client, second_id)
            finally:
                release.set()

        # Die zweite Anmeldung muss vollständig bearbeitet sein, auch wenn sie nach altem Verhalten
        # die Statuswerte des ersten Spiels erst nach dessen Dateiaustausch auf not_saved setzte.
        for mid in (second_id, first_id):
            wait_for(lambda: all(export_status(client, mid)[kind] in {"saved", "not_saved"}
                                 for kind in ("report", "confirmation")), what=f"beide Exporte für {mid}")
        for mid in (first_id, second_id):
            assert export_status(client, mid) == {"report": "saved", "confirmation": "saved"}

        for kind, directory, download_suffix in (
            ("report", "reports", ".json"),
            ("confirmation", "confirmations", "-bestaetigung.json"),
        ):
            files = {path.name: path for path in (tmp_path / directory).glob("*.json")}
            assert set(files) == {f"{first_stem}.json", f"{second_stem}.json"}
            assert len({name.casefold() for name in files}) == 2
            for mid, stem in ((first_id, first_stem), (second_id, second_stem)):
                document = json.loads(files[f"{stem}.json"].read_text(encoding="utf-8"))
                assert document["match_id"] == mid
                download = client.get(f"/api/matches/{mid}/{kind}")
                assert download.status_code == 200
                assert download.headers["Content-Disposition"] == f'attachment; filename="{stem}{download_suffix}"'
                downloaded = download.json()
                if kind == "confirmation":
                    downloaded["generated_at"] = document["generated_at"]
                assert downloaded == document
        stats = client.get(f"/api/matches/{first_id}/stats.csv")
        assert stats.status_code == 200
        assert stats.headers["Content-Disposition"] == f'attachment; filename="{first_stem}-statistik.csv"'


def test_second_app_is_rejected_for_same_data_root(tmp_path):
    with make_client(create_app(Settings(data_dir=tmp_path))) as client:
        mid = new_match(client)["match_id"]
        alias = tmp_path / "sub"
        alias.mkdir()
        with pytest.raises(StorageError, match="Datenstamm wird bereits verwendet"):
            with make_client(create_app(Settings(data_dir=alias / ".."))):
                pass
        assert client.get(f"/api/matches/{mid}").status_code == 200


def test_second_server_process_is_rejected_for_same_data_root(tmp_path):
    with make_client(create_app(Settings(data_dir=tmp_path))):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        result = subprocess.run(
            [sys.executable, "-m", "localdarts.server", "--data-dir", str(tmp_path), "--port", str(port)],
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
                 "PYTHONIOENCODING": "utf-8"},
            capture_output=True, encoding="utf-8", timeout=4,
        )
        assert result.returncode == 1
        assert "Start abgebrochen: Datenstamm wird bereits verwendet" in result.stderr


def test_data_root_lock_is_released_after_normal_stop(tmp_path):
    settings = Settings(data_dir=tmp_path)
    with make_client(create_app(settings)) as first:
        mid = new_match(first)["match_id"]
        assert (tmp_path / "server.lock").is_file()
    with make_client(create_app(settings)) as second:
        assert get_state(second, mid)["match_id"] == mid
        wait_for(lambda: export_status(second, mid)["report"] == "saved", what="Export nach normalem Stopp")


def test_stop_returns_on_time_when_worker_is_blocked_in_logging(tmp_path, monkeypatch):
    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        GameSession.start(store, config(("A",), match_id="logging"), 1.0)
        exports = Exports(store, time.time, tmp_path / "reports", tmp_path / "confirmations")
        entered, release = threading.Event(), threading.Event()

        def fail(_events):
            raise OSError("Testfehler beim Berichtsexport")

        class BlockingHandler(logging.Handler):
            def emit(self, _record):
                if threading.current_thread() is exports._thread:
                    entered.set()
                    assert release.wait(8)

        logger = logging.getLogger("localdarts.server")
        handler = BlockingHandler()
        logger.addHandler(handler)
        monkeypatch.setattr(report, "build_report", fail)
        exports.start()
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                try:
                    assert entered.wait(2)
                    pool.submit(exports.stop, 0.05).result(timeout=0.5)
                    assert exports._thread.is_alive()
                    assert exports.status("logging")["stop_timed_out"] is True
                finally:
                    release.set()
        finally:
            exports._thread.join(2)
            logger.removeHandler(handler)


@pytest.mark.parametrize("directory", ["reports", "confirmations"])
def test_blocked_export_leaves_bridge_and_http_free_with_committed_captures(tmp_path, monkeypatch, directory):
    spawner = Spawner()
    app = create_app(Settings(data_dir=tmp_path, live_worker=["fake"]), clock=Tick(), live_spawn=spawner)
    entered, release = threading.Event(), threading.Event()
    original = report.os.replace

    def replace(source, destination):
        document = json.loads(source.read_text(encoding="utf-8"))
        if destination.parent.name == directory and (document.get("darts") or document.get("result", {}).get("darts")):
            entered.set()
            assert release.wait(8), "Export im Test nicht freigegeben"
        original(source, destination)

    monkeypatch.setattr(report.os, "replace", replace)
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        mid = new_match(client, players=["A"])["match_id"]
        enable_confirmation(client, mid)
        wait_for(lambda: spawner.procs and spawner.procs[-1].bindings(), what="Bindung")
        proc = spawner.procs[-1]
        proc.feed({"type": "hello", "protocol": 1, "worker": "fake"})
        proc.feed({"type": "status", "ready": True, "binding": proc.binding()})
        proc.feed({"type": "board", "seq": 1, "board": "LEER", "binding": proc.binding()})
        wait_for(lambda: get_state(client, mid)["armed"], what="leeres Board")

        def feed(seq, segment):
            proc.feed({"type": "dart", "seq": seq, "binding": proc.binding(), "segment": segment,
                       "quality": "SICHER", "x_mm": 0., "y_mm": 103.,
                       "capture_ref": {"run_id": "sim", "capture_id": f"dart-{seq}"}})

        def verify_while_blocked():
            wait_for(lambda: len(get_state(client, mid)["darts"]) == 2, what="beide Bridge-Würfe")
            state = get_state(client, mid)
            corrected = ok(command(client, mid, "correct_dart", dart_id=state["darts"][0]["dart_id"],
                                   segment="D20", base_revision=state["revision"]))
            # Zweite DB-Verbindung: eine noch offene Transaktion wäre hier unsichtbar.
            with closing(EventStore(tmp_path / "localdarts.db")) as reader:
                events = reader.load_events(mid)
                assert [e.data["segment"] for e in events if e.type == "DART_RECORDED"] == ["T20", "S5"]
                assert reader.load_match(mid).state().revision == corrected["revision"]
                assert len([a for a in reader.load_annotations(mid) if a.kind == "capture_link"]) == 2
            assert client.get(f"/api/matches/{mid}/report").json()["result"] == corrected
            confirmation = client.get(f"/api/matches/{mid}/confirmation").json()
            assert [d["final_field"] for d in confirmation["darts"]] == ["D20", "S5"]
            assert [d["capture"]["row_id"] for d in confirmation["darts"]] == ["sim/dart-2", "sim/dart-3"]
            response = client.post(f"/api/matches/{mid}/confirmation", headers=SAME, json={
                "type": "meta", "annotation_id": "while-blocked", "dart_model": "silber",
            })
            assert response.status_code == 200 and response.json()["status"] == "ACCEPTED"
            assert response.json()["export_status"] == "pending" and response.json()["export_saved"] is False
            with closing(EventStore(tmp_path / "localdarts.db")) as reader:
                assert reader.load_annotations(mid)[-1].annotation_id == "while-blocked"
            status = export_status(client, mid)
            assert status["confirmation" if directory == "confirmations" else "report"] == "pending"

        try:
            feed(2, "T20")
            assert entered.wait(2)
            feed(3, "S5")
            pool.submit(verify_while_blocked).result(timeout=3)
        finally:
            release.set()


def test_coalesces_by_match_while_one_writer_is_blocked(tmp_path, monkeypatch):
    app = create_app(Settings(data_dir=tmp_path))
    entered, release = threading.Event(), threading.Event()
    original = report.os.replace
    written = []

    def replace(source, destination):
        document = json.loads(source.read_text(encoding="utf-8"))
        written.append((document["match_id"], document["events"][-1]["seq"], threading.get_ident()))
        if len(written) == 1:
            entered.set()
            assert release.wait(8)
        original(source, destination)

    monkeypatch.setattr(report.os, "replace", replace)
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        try:
            first = pool.submit(new_match, client, match_id="first", players=["A"])
            assert entered.wait(2)
            first.result(timeout=2)

            def book():
                second = seed_legacy_match(client, "second", ("B",))
                assert client.post(f"/api/matches/{second}/resume", json={}, headers=SAME).status_code == 200
                for mid in ("first", second):
                    for segment in ("S1", "S2", "S3"):
                        ok(dart(client, mid, segment))

            pool.submit(book).result(timeout=3)
            assert len(written) == 1
        finally:
            release.set()
        for mid in ("first", "second"):
            wait_for(lambda: export_status(client, mid).get("report") == "saved", what=f"Export {mid}")
            disk = json.loads((tmp_path / "reports" / f"{mid}.json").read_text(encoding="utf-8"))
            assert disk == client.get(f"/api/matches/{mid}/report").json()
        assert [(mid, seq) for mid, seq, _ in written] == [("first", 1), ("second", 5), ("first", 4)]
        assert len({writer for _, _, writer in written}) == 1


def test_failure_is_visible_and_retried_on_next_commit(tmp_path, monkeypatch, caplog):
    app = create_app(Settings(data_dir=tmp_path))
    original = report.os.replace

    def fail(_source, _destination):
        raise OSError("Test: Dateiaustausch fehlgeschlagen")

    with make_client(app) as client:
        mid = new_match(client, players=["A"])["match_id"]
        enable_confirmation(client, mid)
        wait_for(lambda: export_status(client, mid).get("confirmation") == "saved", what="erster Export")
        monkeypatch.setattr(report.os, "replace", fail)
        ok(dart(client, mid, "T20"))
        wait_for(lambda: export_status(client, mid) == {"report": "not_saved", "confirmation": "not_saved"},
                 what="sichtbarer Fehler für beide Dateien")
        assert "Dateiaustausch fehlgeschlagen" in caplog.text
        assert client.get(f"/api/matches/{mid}/report").json()["result"]["scores"] == {"A": 441}
        monkeypatch.setattr(report.os, "replace", original)
        ok(dart(client, mid, "S5"))
        wait_for(lambda: export_status(client, mid) == {"report": "saved", "confirmation": "saved"},
                 what="Wiederholung beim nächsten Stand")


def test_stop_is_bounded_and_restart_rebuilds_pending_exports(tmp_path, monkeypatch, caplog):
    settings = Settings(data_dir=tmp_path)
    app_module = importlib.import_module("localdarts.server.app")
    monkeypatch.setattr(app_module, "EXPORT_DRAIN_TIMEOUT_S", 0.15, raising=False)
    app = create_app(settings)
    entered, release, returned = threading.Event(), threading.Event(), threading.Event()
    original = report.os.replace

    def replace(source, destination):
        if destination.name == "held.json":
            entered.set()
            assert release.wait(8)
            returned.set()
        original(source, destination)

    monkeypatch.setattr(report.os, "replace", replace)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with make_client(app) as client:
                try:
                    first = pool.submit(new_match, client, match_id="held")
                    assert entered.wait(2)
                    first.result(timeout=2)
                    mid = new_match(client, match_id="pending", players=["A"], replace_match_ids=["held"])["match_id"]
                    enable_confirmation(client, mid)
                    ok(dart(client, mid, "T20"))
                except BaseException:
                    release.set()
                    first.result(timeout=3)
                    raise
                before_stop = time.monotonic()
            assert time.monotonic() - before_stop < 1.5
            assert app.state.matches.exports.status(mid)["stop_timed_out"] is True
            assert "Exportfrist beim Stopp erreicht" not in caplog.text
            assert not (tmp_path / "reports" / "pending.json").exists()
            assert not (tmp_path / "confirmations" / "pending.json").exists()
    finally:
        release.set()
    assert returned.wait(2)
    monkeypatch.setattr(report.os, "replace", original)
    with make_client(reopen_after_exporter_exit(app, settings)) as client:
        wait_for(lambda: export_status(client, mid) == {"report": "saved", "confirmation": "saved"},
                 what="Dateien nach Neustart")
        snapshot = json.loads((tmp_path / "reports" / "pending.json").read_text(encoding="utf-8"))
        assert snapshot["result"]["scores"] == {"A": 441}
        confirmation = json.loads((tmp_path / "confirmations" / "pending.json").read_text(encoding="utf-8"))
        assert confirmation["darts"][0]["final_field"] == "T20"
        download = client.get(f"/api/matches/{mid}/confirmation").json()
        download["generated_at"] = confirmation["generated_at"]
        assert download == confirmation


@pytest.mark.parametrize("stage", ["snapshot", "build"])
def test_export_deadline_also_bounds_snapshot_and_build(tmp_path, monkeypatch, stage):
    settings = Settings(data_dir=tmp_path)
    app_module = importlib.import_module("localdarts.server.app")
    monkeypatch.setattr(app_module, "EXPORT_DRAIN_TIMEOUT_S", 0.15)
    app = create_app(settings)
    exports = app.state.matches.exports
    entered, release, stop = threading.Event(), threading.Event(), threading.Event()
    started = []

    def hold(function):
        def blocked(*args, **kwargs):
            if threading.current_thread().name == "localdarts-export":
                entered.set()
                assert release.wait(5)
            return function(*args, **kwargs)
        return blocked

    if stage == "snapshot":
        monkeypatch.setattr(json, "loads", hold(json.loads))
    else:
        monkeypatch.setattr(report, "build_report", hold(report.build_report))

    def run_server():
        with make_client(app) as client:
            started.append(client)
            assert stop.wait(5)

    with ThreadPoolExecutor(max_workers=1) as pool:
        stopped = pool.submit(run_server)
        try:
            wait_for(lambda: started, what="Server bereit")
            new_match(started[0], match_id="missed")
            assert entered.wait(2)
            stop.set()
            stopped.result(timeout=1.5)
        finally:
            stop.set()
            release.set()
    exports._thread.join(2)
    assert not exports._thread.is_alive()
    assert not (tmp_path / "reports" / "missed.json").exists()


def test_abandoned_writer_cannot_replace_the_new_instances_export(tmp_path, monkeypatch):
    settings = Settings(data_dir=tmp_path)
    app_module = importlib.import_module("localdarts.server.app")
    monkeypatch.setattr(app_module, "EXPORT_DRAIN_TIMEOUT_S", 0.15)
    old = create_app(settings)
    old_exports = old.state.matches.exports
    entered, release = threading.Event(), threading.Event()
    original = report.os.fsync
    replace = report.os.replace
    replaced_by = []

    def fsync(fd):
        original(fd)
        if threading.current_thread() is old_exports._thread:
            entered.set()
            assert release.wait(8)

    monkeypatch.setattr(report.os, "fsync", fsync)

    def record_replace(source, destination):
        replace(source, destination)
        replaced_by.append(threading.current_thread())

    monkeypatch.setattr(report.os, "replace", record_replace)
    path = tmp_path / "reports" / "same.json"
    try:
        with make_client(old) as client:
            mid = new_match(client, match_id="same", players=["A"])["match_id"]
            assert entered.wait(2)
        assert old_exports._thread.is_alive()
        with pytest.raises(DataDirInUseError):
            create_app(settings)
        release.set()
        with make_client(reopen_after_exporter_exit(old, settings)) as client:
            response = client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME)
            assert response.status_code == 200
            final = ok(command(client, mid, "abort"))
            wait_for(lambda: export_status(client, mid).get("report") == "saved", what="neuer Schreiber")
            assert json.loads(path.read_bytes())["result"] == final
            assert old_exports._thread not in replaced_by
            assert export_status(client, mid)["report"] == "saved"
            assert old_exports.status(mid)["report"] != "saved"
            assert not list(path.parent.glob("*.tmp"))
    finally:
        release.set()
        old_exports._thread.join(2)


def test_hanging_replace_keeps_data_root_locked_until_exporter_has_ended(tmp_path, monkeypatch):
    app_module = importlib.import_module("localdarts.server.app")
    monkeypatch.setattr(app_module, "EXPORT_DRAIN_TIMEOUT_S", 0.15)
    match_ids = EventStore.match_ids
    scans = []

    def record_scan(store):
        scans.append(store)
        return match_ids(store)

    monkeypatch.setattr(EventStore, "match_ids", record_scan)
    old = create_app(Settings(data_dir=tmp_path))
    old_thread = old.state.matches.exports._thread
    entered, release = threading.Event(), threading.Event()
    path = tmp_path / "reports" / "same.json"
    original = report.os.replace
    writes = []

    def replace(source, destination):
        if threading.current_thread() is old_thread:
            entered.set()
            assert release.wait(8)
        original(source, destination)
        writes.append((threading.current_thread(), destination.name))

    monkeypatch.setattr(report.os, "replace", replace)
    try:
        with make_client(old) as client:
            mid = new_match(client, match_id="same", players=["A"])["match_id"]
            assert entered.wait(2)
            late = seed_legacy_match(client, "late", ("B",))
            old.state.matches.exports.request(late)
        assert old_thread.is_alive()
        alias = tmp_path / "sub"
        alias.mkdir()
        with pytest.raises(StorageError, match="Datenstamm wird bereits verwendet"):
            with make_client(create_app(Settings(data_dir=alias / ".."))):
                pass
        assert old.state.matches.exports.status(mid)["stop_timed_out"] is True
        assert not path.exists() and writes == []
        assert scans == [old.state.matches.store] * 2  # Startscan des Exporters und Prüfung beim Spielstart
        release.set()
        second = reopen_after_exporter_exit(old, Settings(data_dir=alias / ".."))
        with make_client(second) as client:
            response = client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME)
            assert response.status_code == 200
            final = ok(command(client, mid, "abort"))

            wait_for(lambda: export_status(client, mid)["report"] == "saved", what="neuer Export")
            assert json.loads(path.read_bytes())["result"] == final
            wait_for(lambda: export_status(client, late)["report"] == "saved", what="Spiel erneut erfasst")
            new_thread = second.state.matches.exports._thread
            assert writes[0] == (old_thread, "same.json")
            assert set(writes[1:]) == {(new_thread, "same.json"), (new_thread, "late.json")}
            assert writes.count((new_thread, "late.json")) == 1
            assert scans == [old.state.matches.store, old.state.matches.store, second.state.matches.store]
    finally:
        release.set()
        old_thread.join(2)


def test_blocked_export_read_leaves_bridge_and_http_free(tmp_path, monkeypatch):
    spawner = Spawner()
    app = create_app(Settings(data_dir=tmp_path, live_worker=["fake"]), clock=Tick(), live_spawn=spawner)
    entered, release = threading.Event(), threading.Event()
    original = json.loads
    build = confirmation.build_confirmation
    exported_darts = []

    def decode(data, *args, **kwargs):
        if threading.current_thread().name == "localdarts-export" and isinstance(data, str) and "blocked-read" in data:
            entered.set()
            assert release.wait(8)
        return original(data, *args, **kwargs)

    def remember(*args, **kwargs):
        document = build(*args, **kwargs)
        if threading.current_thread().name == "localdarts-export":
            exported_darts.append([dart["final_field"] for dart in document["darts"]])
        return document

    monkeypatch.setattr(confirmation, "build_confirmation", remember)
    with make_client(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        mid = new_match(client, players=["A"])["match_id"]
        wait_for(lambda: spawner.procs and spawner.procs[-1].bindings(), what="Bindung")
        proc = spawner.procs[-1]
        proc.feed({"type": "hello", "protocol": 1, "worker": "fake"})
        proc.feed({"type": "status", "ready": True, "binding": proc.binding()})
        proc.feed({"type": "board", "seq": 1, "board": "LEER", "binding": proc.binding()})
        wait_for(lambda: get_state(client, mid)["armed"], what="leeres Board")
        monkeypatch.setattr(json, "loads", decode)
        response = client.post(f"/api/matches/{mid}/confirmation", headers=SAME, json={
            "type": "meta", "annotation_id": "meta", "confirmation_mode": True, "dart_model": "blocked-read",
        })
        assert response.status_code == 200

        def book_and_correct():
            proc.feed({"type": "dart", "seq": 2, "binding": proc.binding(), "segment": "T20",
                       "quality": "SICHER", "x_mm": 0., "y_mm": 103.})
            wait_for(lambda: len(get_state(client, mid)["darts"]) == 1, what="Bridge-Wurf")
            state = get_state(client, mid)
            assert state["scores"] == {"A": 441}
            corrected = ok(command(client, mid, "correct_dart", dart_id=state["darts"][0]["dart_id"],
                                   segment="D20", base_revision=state["revision"]))
            assert corrected["scores"] == {"A": 461}
            with closing(sqlite3.connect(tmp_path / "localdarts.db")) as conn:
                [booked, correction] = conn.execute(
                    "SELECT type FROM events WHERE match_id=? AND type LIKE 'DART_%' ORDER BY seq", (mid,)).fetchall()
                assert booked == ("DART_RECORDED",)
                assert correction == ("DART_CORRECTED",)

        try:
            assert entered.wait(2)
            pool.submit(book_and_correct).result(timeout=3)
            assert export_status(client, mid)["confirmation"] == "pending"
        finally:
            release.set()
        wait_for(lambda: export_status(client, mid)["confirmation"] == "saved", what="Bestätigung nach Lesefreigabe")
        assert exported_darts == [[], ["D20"]]


def test_corrupt_annotation_only_fails_confirmation_export(tmp_path, caplog):
    with make_client(create_app(Settings(data_dir=tmp_path))) as client:
        mid = new_match(client, players=["A"])["match_id"]
        enable_confirmation(client, mid)
        wait_for(lambda: export_status(client, mid) == {"report": "saved", "confirmation": "saved"},
                 what="erster Export")
        path = tmp_path / "confirmations" / f"{mid}.json"
        previous = path.read_bytes()
        with closing(sqlite3.connect(tmp_path / "localdarts.db")) as conn, conn:
            conn.execute(
                "INSERT INTO annotations (match_id, seq, annotation_id, kind, key, at, event_seq, data_json) "
                "VALUES (?, 2, 'broken', 'session_meta', '', 1, 1, '{')", (mid,))

        state = ok(dart(client, mid, "T20"))
        wait_for(lambda: export_status(client, mid)["confirmation"] == "not_saved", what="Bestätigung fehlerhaft")
        assert export_status(client, mid)["report"] == "saved"
        disk = json.loads((tmp_path / "reports" / f"{mid}.json").read_text(encoding="utf-8"))
        assert disk["result"] == state
        assert path.read_bytes() == previous
        assert "Annotation" in caplog.text and "nicht lesbar" in caplog.text
