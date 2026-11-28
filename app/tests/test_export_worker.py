"""E-86, SIMULIERT: echter Server und SQLite mit blockiertem atomarem Dateiaustausch."""

import importlib
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from localdarts.server import Settings, create_app
from localdarts.server import confirmation, report
from helpers import config
from localdarts.storage import EventStore, GameSession
from test_live_bridge import Spawner, Tick, wait_for
from test_server_support import SAME, command, dart, get_state, make_client, new_match, ok


def export_status(client, mid):
    response = client.get(f"/api/matches/{mid}/export-status")
    return response.json() if response.status_code == 200 else {}


def enable_confirmation(client, mid):
    response = client.post(f"/api/matches/{mid}/confirmation", headers=SAME, json={
        "type": "meta", "annotation_id": "meta", "confirmation_mode": True,
    })
    assert response.status_code == 200
    return response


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
                second = new_match(client, match_id="second", players=["B"])["match_id"]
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
        assert [(mid, seq) for mid, seq, _ in written] == [("first", 1), ("second", 4), ("first", 4)]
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
                    mid = new_match(client, match_id="pending", players=["A"])["match_id"]
                    enable_confirmation(client, mid)
                    ok(dart(client, mid, "T20"))
                except BaseException:
                    release.set()
                    first.result(timeout=3)
                    raise
                before_stop = time.monotonic()
            assert time.monotonic() - before_stop < 1.5
            assert "Export" in caplog.text
            assert not (tmp_path / "reports" / "pending.json").exists()
            assert not (tmp_path / "confirmations" / "pending.json").exists()
    finally:
        release.set()
    assert returned.wait(2)
    monkeypatch.setattr(report.os, "replace", original)
    with make_client(create_app(settings)) as client:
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
        with make_client(create_app(settings)) as client:
            response = client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME)
            assert response.status_code == 200
            final = ok(command(client, mid, "abort"))
            wait_for(lambda: export_status(client, mid).get("reason") == "previous_exporter_running",
                     what="neuer Schreiber wartet")
            release.set()
            old_exports._thread.join(2)
            assert not old_exports._thread.is_alive()
            wait_for(lambda: export_status(client, mid).get("report") == "saved", what="neuer Schreiber")
            assert json.loads(path.read_bytes())["result"] == final
            assert old_exports._thread not in replaced_by
            assert export_status(client, mid)["report"] == "saved"
            assert old_exports.status(mid)["report"] != "saved"
            assert not list(path.parent.glob("*.tmp"))
    finally:
        release.set()
        old_exports._thread.join(2)


def test_new_writer_waits_for_old_replace_then_exports_latest_match(tmp_path, monkeypatch):
    app_module = importlib.import_module("localdarts.server.app")
    monkeypatch.setattr(app_module, "EXPORT_DRAIN_TIMEOUT_S", 0.15)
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
        assert old_thread.is_alive()
        alias = tmp_path / "sub"
        alias.mkdir()
        second = create_app(Settings(data_dir=alias / ".."))
        with make_client(second) as client:
            response = client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME)
            assert response.status_code == 200
            final = ok(command(client, mid, "abort"))

            def waiting_or_saved():
                status = export_status(client, mid)
                if status.get("reason") or status.get("report") == "saved":
                    return status

            wait_for(waiting_or_saved, what="Wartestatus oder vorzeitiger Austausch")
            during = export_status(client, mid)
            # Dieser neue DB-Stand hat keinen Auftrag in der App. Die erneute Erfassung muss ihn finden.
            GameSession.start(second.state.matches.store, config(("B",), match_id="late"), 1.0)
            writes_while_blocked = list(writes)
            release.set()
            old_thread.join(2)
            assert not old_thread.is_alive()
            wait_for(lambda: export_status(client, mid)["report"] == "saved", what="neuer Export")
            assert json.loads(path.read_bytes())["result"] == final
            assert during == {"report": "pending", "confirmation": "pending",
                              "reason": "previous_exporter_running"}
            assert writes_while_blocked == []
            wait_for(lambda: export_status(client, "late")["report"] == "saved", what="Spiel erneut erfasst")
            new_thread = second.state.matches.exports._thread
            assert writes == [(old_thread, "same.json"), (new_thread, "same.json"), (new_thread, "late.json")]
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
