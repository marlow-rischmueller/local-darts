"""E-86, SIMULIERT: echter Server und SQLite mit blockiertem atomarem Dateiaustausch."""

import importlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from localdarts.server import Settings, create_app
from localdarts.server import report
from localdarts.storage import EventStore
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
        store = app.state.matches.store
        monkeypatch.setattr(store, "load_annotations", hold(store.load_annotations))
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
