"""PK-06: WebSocket-Stream und seine Zugangsprüfung (SYS-07/SYS-08).

Ein leerer Kanal lässt sich im TestClient nicht ohne Blockieren prüfen. Darum
folgt jeder Nicht-Benachrichtigung eine echte Änderung: Die nächste empfangene
Nachricht muss genau diese Änderung sein.
"""
from __future__ import annotations

import pytest
from starlette.websockets import WebSocketDisconnect

from test_server_support import (  # noqa: F401
    BASE, EVIL_ORIGIN, OWN_ORIGIN, PORT, WS_BASE, client, clock, command, dart, get_state,
    new_match, ok, unwrap,
)


def url(match_id: str, base: str = WS_BASE) -> str:
    return f"{base}/ws/matches/{match_id}"


def assert_refused(client, target: str, headers: dict) -> None:
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(target, headers=headers) as ws:
            ws.receive_json()


def test_state_on_connect(client):
    state = new_match(client)
    with client.websocket_connect(url(state["match_id"]), headers=OWN_ORIGIN) as ws:
        assert unwrap(ws.receive_json()) == state


def test_state_after_change(client):
    mid = new_match(client)["match_id"]
    with client.websocket_connect(url(mid), headers=OWN_ORIGIN) as ws:
        ws.receive_json()
        state = ok(dart(client, mid, "T20"))
        assert unwrap(ws.receive_json()) == state


def test_no_message_on_duplicate(client):
    mid = new_match(client)["match_id"]
    with client.websocket_connect(url(mid), headers=OWN_ORIGIN) as ws:
        ws.receive_json()
        first = ok(dart(client, mid, "T20", command_id="c1"))
        assert unwrap(ws.receive_json())["revision"] == first["revision"]

        assert dart(client, mid, "T20", command_id="c1").json()["status"] == "DUPLICATE"
        second = ok(dart(client, mid, "S1"))
        assert unwrap(ws.receive_json())["revision"] == second["revision"]


def test_no_message_on_rejected(client):
    mid = new_match(client)["match_id"]
    with client.websocket_connect(url(mid), headers=OWN_ORIGIN) as ws:
        ws.receive_json()
        assert dart(client, mid, "T20", visit_id="alt").status_code == 409
        state = ok(dart(client, mid, "S1"))
        assert unwrap(ws.receive_json())["revision"] == state["revision"]


def test_two_clients_receive_same_revision(client):
    mid = new_match(client)["match_id"]
    with client.websocket_connect(url(mid), headers=OWN_ORIGIN) as ws1:
        with client.websocket_connect(url(mid), headers=OWN_ORIGIN) as ws2:
            ws1.receive_json()
            ws2.receive_json()
            state = ok(dart(client, mid, "T20"))
            one, two = unwrap(ws1.receive_json()), unwrap(ws2.receive_json())
            assert one["revision"] == two["revision"] == state["revision"]
            assert one == two


def test_other_match_is_not_notified(client):
    watched = new_match(client)["match_id"]
    other = new_match(client)["match_id"]
    with client.websocket_connect(url(watched), headers=OWN_ORIGIN) as ws:
        ws.receive_json()
        ok(dart(client, other, "T20"))
        state = ok(dart(client, watched, "S1"))
        message = unwrap(ws.receive_json())
        assert (message["match_id"], message["revision"]) == (watched, state["revision"])


def test_disconnected_client_does_not_break_commands(client):
    mid = new_match(client)["match_id"]
    with client.websocket_connect(url(mid), headers=OWN_ORIGIN) as ws:
        ws.receive_json()
    ok(dart(client, mid, "T20"))


def test_without_origin_refused(client):
    mid = new_match(client)["match_id"]
    assert_refused(client, url(mid), {})


def test_marker_does_not_replace_origin(client):
    mid = new_match(client)["match_id"]
    assert_refused(client, url(mid), {"X-LocalDarts": "1"})


@pytest.mark.parametrize("origin", [EVIL_ORIGIN, "null", f"http://127.0.0.1:{PORT + 1}",
                                    f"https://127.0.0.1:{PORT}"])
def test_foreign_origin_refused(client, origin):
    mid = new_match(client)["match_id"]
    assert_refused(client, url(mid), {"Origin": origin})


def test_wrong_host_refused(client):
    mid = new_match(client)["match_id"]
    assert_refused(client, url(mid, f"ws://evil.example:{PORT}"), OWN_ORIGIN)


def test_unknown_match_refused(client):
    assert_refused(client, url("nope"), OWN_ORIGIN)
