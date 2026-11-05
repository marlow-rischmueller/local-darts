"""PK-06: Regressionstests aus Review 1 (EVT-04, Namensräume, Abbruch, Telemetrie)."""
from __future__ import annotations

import asyncio
import importlib.metadata
import importlib.util
import socket
import threading

import pytest

from test_server_support import (  # noqa: F401
    SAME, client, clock, command, dart, get_state, make_app, make_client, new_match, ok,
)


# --- base_revision bei Korrekturen ------------------------------------------

@pytest.mark.parametrize("fields", [{}, {"base_revision": None}], ids=["fehlt", "null"])
def test_correction_requires_base_revision(client, fields):
    mid = new_match(client)["match_id"]
    state = ok(dart(client, mid, "S1"))
    r = command(client, mid, "correct_dart", dart_id=state["darts"][0]["dart_id"], segment="S2", **fields)
    assert r.status_code == 422, r.text
    assert get_state(client, mid) == state


# --- Reservierte Namensräume ------------------------------------------------

@pytest.mark.parametrize("command_id", ["resume:r:3", "resume:", "sys:x"])
@pytest.mark.parametrize("type_, fields", [
    ("record_dart", {"visit_id": "v0001", "segment": "S1"}),
    ("correct_dart", {"dart_id": "d", "segment": "S1", "base_revision": 0}),
    ("manual_next", {"visit_id": "v0001"}),
    ("set_mode", {"mode": "PAUSE"}),
    ("abort", {}),
], ids=["record", "correct", "next", "mode", "abort"])
def test_reserved_command_id_422(client, type_, fields, command_id):
    state = new_match(client)
    mid = state["match_id"]
    r = command(client, mid, type_, command_id=command_id, **fields)
    assert r.status_code == 422, r.text
    assert get_state(client, mid) == state


def test_reserved_word_elsewhere_in_id_is_allowed(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "S1", command_id="my-resume:1"))


def test_resume_without_recovery_mode_is_500_without_success(tmp_path, clock):
    """Review-Gegenfall: Altbestand im Store enthält schon die interne Resume-ID."""
    from localdarts.game import MatchConfig, RecordDart, Source, parse_segment
    from localdarts.storage import EventStore, GameSession

    store = EventStore(tmp_path / "localdarts.db")
    session = GameSession.start(store, MatchConfig("r", ("Anna",)), 1.0)
    command_ = RecordDart("resume:r:3", 2.0, "v0001", parse_segment("S1"), Source.MANUELL)
    assert session.handle(command_).status == "ACCEPTED"
    store.close()

    with make_client(make_app(tmp_path, clock)) as c:
        r = c.post("/api/matches/r/resume", json={}, headers=SAME)
        assert r.status_code == 500
        assert r.json() == {"detail": "internal_error"}
        assert c.get("/api/health").json()["write_failed"] is False
        refused = dart(c, "r", "S1", visit_id="v0001")
        assert (refused.status_code, refused.json()["reason"]) == (409, "resume_required")


# --- WebSocket-Abbruch ------------------------------------------------------

class FakeWebSocket:
    def __init__(self) -> None:
        self.sent = asyncio.Event()

    async def accept(self) -> None:
        pass

    async def send_json(self, _message) -> None:
        self.sent.set()

    async def close(self, code: int) -> None:
        pass

    async def receive(self) -> dict:
        await asyncio.Event().wait()
        return {}


def endpoint(app):
    return next(r.endpoint for r in app.routes if r.path == "/ws/matches/{match_id}")


async def finish(task: asyncio.Task) -> None:
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


def test_cancel_during_subscribe_leaves_no_subscription(tmp_path, clock):
    app = make_app(tmp_path, clock)
    with make_client(app) as c:
        mid = new_match(c)["match_id"]
        matches = app.state.matches
        real, entered, release = matches.subscribe, threading.Event(), threading.Event()

        def slow(subscription):
            entered.set()
            release.wait(5)
            return real(subscription)

        matches.subscribe = slow

        async def scenario():
            task = asyncio.create_task(endpoint(app)(FakeWebSocket(), mid))
            assert await asyncio.to_thread(entered.wait, 5)
            task.cancel()
            await asyncio.sleep(0)
            release.set()
            await asyncio.gather(task, return_exceptions=True)

        asyncio.run(scenario())
        assert matches.hub._subscribers == {}


def test_late_worker_cannot_register_closed_subscription():
    from localdarts.server.hub import Hub, Subscription

    hub = Hub()
    subscription = Subscription("m", None)
    hub.unsubscribe(subscription)
    hub.subscribe(subscription)
    assert hub._subscribers == {}


def test_cancel_during_stream_leaves_no_task_or_subscription(tmp_path, clock):
    app = make_app(tmp_path, clock)
    with make_client(app) as c:
        mid = new_match(c)["match_id"]

        async def scenario():
            ws = FakeWebSocket()
            task = asyncio.create_task(endpoint(app)(ws, mid))
            await asyncio.wait_for(ws.sent.wait(), 5)
            await asyncio.sleep(0)
            await finish(task)
            return asyncio.all_tasks() - {asyncio.current_task()}

        assert asyncio.run(scenario()) == set()
        assert app.state.matches.hub._subscribers == {}


# --- Telemetrie -------------------------------------------------------------

def test_telemetry_is_disabled_even_with_env(tmp_path, clock, monkeypatch):
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    app = make_app(tmp_path, clock)
    config = app._telemetry
    assert config["auto_configure"] is False
    for signal in ("tracing", "metrics", "logs", "operation_spans"):
        assert config[signal] is False, signal
    assert not app._native_telemetry.enabled()


def test_no_outbound_connection_on_start_and_requests(tmp_path, clock, monkeypatch):
    attempts: list = []
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_create = socket.create_connection

    def outward(address) -> bool:
        host = address[0] if isinstance(address, tuple) else address
        return host not in ("127.0.0.1", "::1", "localhost")

    def connect(self, address):
        if outward(address):
            attempts.append(address)
            raise OSError("Netzwerk im Test verboten")
        return real_connect(self, address)

    def connect_ex(self, address):
        if outward(address):
            attempts.append(address)
            return 1
        return real_connect_ex(self, address)

    def create_connection(address, *args, **kwargs):
        if outward(address):
            attempts.append(address)
            raise OSError("Netzwerk im Test verboten")
        return real_create(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "create_connection", create_connection)

    with make_client(make_app(tmp_path, clock)) as c:
        mid = new_match(c)["match_id"]
        ok(dart(c, mid, "T20"))
        assert c.get("/api/health").status_code == 200
        assert c.get("/gibt/es/nicht").status_code == 404
    assert attempts == []


def test_opentelemetry_sdk_is_not_installed():
    assert importlib.util.find_spec("opentelemetry.sdk") is None
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        importlib.metadata.version("opentelemetry-sdk")
