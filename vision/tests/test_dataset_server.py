from __future__ import annotations

import http.client
import json
import threading

import pytest

from localdarts_vision.dataset.server import make_server
from localdarts_vision.dataset.session import ConfirmError


class FakeSession:
    def __init__(self):
        self.confirmed = []

    def state(self):
        return {"schema": 1, "dataset_id": "ds1", "phase": "BEREIT", "error": None}

    def confirm(self, payload):
        if "field" not in payload:
            raise ConfirmError("field fehlt")
        self.confirmed.append(payload)
        return {"ok": True}

    def manual_capture(self, now=None):
        return None

    def retake(self):
        return None

    def skip_step(self, reason):
        return None

    def accept_reference(self, payload):
        if "reason" not in payload:
            raise ConfirmError("reason fehlt")
        self.confirmed.append(payload)
        return None


def _start(simulate):
    srv = make_server(FakeSession(), port=0, simulate=simulate)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


@pytest.fixture
def server():
    srv = _start(False)
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def sim_server():
    srv = _start(True)
    yield srv
    srv.shutdown()
    srv.server_close()


def _req(srv, method, path, body=None, headers=None):
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Host": f"127.0.0.1:{port}"}
    if body is not None:
        h["Content-Type"] = "application/json"
        body = json.dumps(body)
    h.update(headers or {})
    conn.request(method, path, body=body, headers=h)
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r.status, data


def test_binds_loopback_only(server):
    assert server.server_address[0] == "127.0.0.1"


def test_state(server):
    status, data = _req(server, "GET", "/api/state")
    assert status == 200 and json.loads(data)["phase"] == "BEREIT"


def test_state_localhost_host_allowed(server):
    port = server.server_address[1]
    assert _req(server, "GET", "/api/state", headers={"Host": f"localhost:{port}"})[0] == 200


def test_confirm_ok(server):
    assert _req(server, "POST", "/api/confirm", {"step_id": "x", "field": "T20"})[0] == 200


def test_confirm_invalid_422(server):
    assert _req(server, "POST", "/api/confirm", {"step_id": "x"})[0] == 422


def test_accept_reference_reaches_session(server):
    body = {"reason": "Dart fiel heraus", "darts_on_board": []}
    assert _req(server, "POST", "/api/accept_reference", body)[0] == 200
    assert server.session.confirmed == [body]
    assert _req(server, "POST", "/api/accept_reference", {})[0] == 422


def test_wrong_host_403(server):
    assert _req(server, "GET", "/api/state", headers={"Host": "evil.example"})[0] == 403


def test_foreign_origin_403(server):
    st, _ = _req(server, "POST", "/api/confirm", {"step_id": "x", "field": "T20"},
                 headers={"Origin": "http://evil.example"})
    assert st == 403


def test_same_origin_allowed(server):
    port = server.server_address[1]
    st, _ = _req(server, "POST", "/api/confirm", {"step_id": "x", "field": "T20"},
                 headers={"Origin": f"http://127.0.0.1:{port}"})
    assert st == 200


def test_wrong_content_type_415(server):
    st, _ = _req(server, "POST", "/api/confirm", {"step_id": "x", "field": "T20"},
                 headers={"Content-Type": "text/plain"})
    assert st == 415


def test_sim_endpoints_disabled_by_default(server):
    assert _req(server, "POST", "/api/sim/place", {})[0] == 404


def test_sim_endpoints_enabled_with_flag(sim_server):
    assert _req(sim_server, "POST", "/api/sim/place", {})[0] != 404
