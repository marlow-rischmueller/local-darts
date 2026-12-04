"""PK-06: Sicherheit nach Vertrag 04 §6 und SYS-07/SYS-08."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from test_server_support import (  # noqa: F401
    BASE, CSP, EVIL_ORIGIN, OWN_ORIGIN, PORT, SAME, client, clock, dart, external_urls,
    get_state, make_app, make_client, new_match, ok,
)

JSON = {"Content-Type": "application/json"}
BODY = b'{"players": ["Mallory"]}'
ABORT = b'{"type": "abort", "command_id": "evil"}'
BAD_ORIGINS = [
    EVIL_ORIGIN, "null", f"http://127.0.0.1:{PORT + 1}", f"https://127.0.0.1:{PORT}",
    f"http://127.0.0.1.evil.example:{PORT}", f"http://evil.example:{PORT}",
]


def match_count(client) -> int:
    return client.get("/api/matches").text.count('"match_id"')


# --- Host -----------------------------------------------------------------

@pytest.mark.parametrize("host", [
    "evil.example", f"evil.example:{PORT}", f"127.0.0.1:{PORT + 1}", "127.0.0.1",
    f"192.168.1.5:{PORT}", f"127.0.0.1.evil.example:{PORT}",
])
@pytest.mark.parametrize("path", ["/api/health", "/api/matches", "/", "/static/app.js"])
def test_wrong_host_on_get_403(client, host, path):
    assert client.get(path, headers={"Host": host}).status_code == 403


def test_wrong_host_on_post_403_without_effect(client):
    r = client.post("/api/matches", content=BODY,
                    headers={**JSON, **SAME, "Host": "evil.example"})
    assert r.status_code == 403
    assert match_count(client) == 0


@pytest.mark.parametrize("host", [f"127.0.0.1:{PORT}", f"localhost:{PORT}"])
def test_allowed_hosts(client, host):
    assert client.get("/api/health", headers={"Host": host}).status_code == 200


# --- Origin und Content-Type ----------------------------------------------

@pytest.mark.parametrize("origin", BAD_ORIGINS)
def test_foreign_origin_on_create_403(client, origin):
    r = client.post("/api/matches", content=BODY, headers={**JSON, **SAME, "Origin": origin})
    assert r.status_code == 403
    assert match_count(client) == 0


@pytest.mark.parametrize("origin", BAD_ORIGINS)
def test_foreign_origin_on_command_403(client, origin):
    state = new_match(client)
    mid = state["match_id"]
    r = client.post(f"/api/matches/{mid}/commands", content=ABORT,
                    headers={**JSON, **SAME, "Origin": origin})
    assert r.status_code == 403
    assert get_state(client, mid) == state


def test_foreign_origin_on_resume_403(client):
    state = new_match(client)
    mid = state["match_id"]
    r = client.post(f"/api/matches/{mid}/resume", content=b"{}",
                    headers={**JSON, "Origin": EVIL_ORIGIN})
    assert r.status_code == 403
    assert get_state(client, mid) == state


def test_own_origin_without_marker_allowed(client):
    r = client.post("/api/matches", content=BODY, headers={**JSON, **OWN_ORIGIN})
    assert r.status_code == 201


def test_no_origin_with_marker_allowed(client):
    assert client.post("/api/matches", content=BODY, headers={**JSON, **SAME}).status_code == 201


@pytest.mark.parametrize("headers", [{}, {"X-LocalDarts": "0"}, {"X-LocalDarts": ""}], ids=repr)
def test_no_origin_without_valid_marker_403(client, headers):
    r = client.post("/api/matches", content=BODY, headers={**JSON, **headers})
    assert r.status_code == 403
    assert match_count(client) == 0


@pytest.mark.parametrize("content_type", [
    "text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x", None,
], ids=repr)
def test_wrong_content_type_403(client, content_type):
    headers = {**OWN_ORIGIN, **SAME}
    if content_type:
        headers["Content-Type"] = content_type
    r = client.post("/api/matches", content=BODY, headers=headers)
    assert r.status_code == 403
    assert match_count(client) == 0


def test_no_cors(client):
    r = client.get("/api/health", headers={"Origin": EVIL_ORIGIN})
    assert "access-control-allow-origin" not in r.headers
    preflight = client.options("/api/matches", headers={
        "Origin": EVIL_ORIGIN, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-localdarts",
    })
    assert "access-control-allow-origin" not in preflight.headers
    assert "access-control-allow-headers" not in preflight.headers


# --- Übergroßer Körper ----------------------------------------------------

def test_oversized_with_content_length_413(client):
    state = new_match(client)
    mid = state["match_id"]
    big = b'{"pad": "' + b"x" * 20_000 + b'"}'
    r = client.post(f"/api/matches/{mid}/commands", content=big, headers={**JSON, **SAME})
    assert r.status_code == 413
    assert get_state(client, mid) == state


def test_oversized_chunked_413(client):
    def chunks():
        for _ in range(10):
            yield b" " * 4096

    r = client.post("/api/matches", content=chunks(), headers={**JSON, **SAME})
    assert r.status_code == 413
    assert match_count(client) == 0


def test_body_at_limit_is_processed(client):
    body = BODY + b" " * (16384 - len(BODY))
    r = client.post("/api/matches", content=body, headers={**JSON, **SAME})
    assert r.status_code == 201


def test_body_one_byte_over_limit_413(client):
    body = BODY + b" " * (16385 - len(BODY))
    assert client.post("/api/matches", content=body, headers={**JSON, **SAME}).status_code == 413


def test_max_body_bytes_setting_applies(tmp_path, clock):
    with make_client(make_app(tmp_path, clock, max_body_bytes=64)) as c:
        body = BODY + b" " * 64
        assert c.post("/api/matches", content=body, headers={**JSON, **SAME}).status_code == 413


def _asgi_post(app, headers, chunk_count):
    """Sendet den Körper stückweise und zählt, wie viel die Anwendung abholt."""
    pulled = {"bytes": 0, "calls": 0}
    responses: list[dict] = []
    chunk = b" " * 4096

    async def receive():
        pulled["calls"] += 1
        if pulled["calls"] > chunk_count:
            return {"type": "http.disconnect"}
        pulled["bytes"] += len(chunk)
        return {"type": "http.request", "body": chunk, "more_body": pulled["calls"] < chunk_count}

    async def send(message):
        responses.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
        "scheme": "http", "path": "/api/matches", "raw_path": b"/api/matches", "query_string": b"",
        "root_path": "", "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", PORT),
        "headers": [(b"host", f"127.0.0.1:{PORT}".encode()),
                    (b"content-type", b"application/json"), (b"x-localdarts", b"1"), *headers],
    }
    asyncio.run(app(scope, receive, send))
    return responses[0]["status"], pulled


@pytest.mark.parametrize("headers", [[], [(b"content-length", b"10")]], ids=["chunked", "false-length"])
def test_stream_is_not_read_past_limit(tmp_path, clock, headers):
    app = make_app(tmp_path, clock)
    status, pulled = _asgi_post(app, headers, chunk_count=1000)
    assert status == 413
    assert pulled["bytes"] <= 16384 + 4096


def test_declared_oversize_is_refused_before_reading(tmp_path, clock):
    app = make_app(tmp_path, clock)
    status, pulled = _asgi_post(app, [(b"content-length", b"999999999")], chunk_count=1000)
    assert status == 413
    assert pulled["bytes"] == 0


# --- Antwort-Header -------------------------------------------------------

@pytest.mark.parametrize("path", ["/api/health", "/api/matches", "/api/matches/nope", "/api/matches/nope/stats",
                                  "/api/matches/nope/stats.csv"])
def test_api_security_headers(client, path):
    r = client.get(path)
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == CSP
    assert r.headers["cache-control"] == "no-store"


def test_security_headers_on_forbidden_and_invalid(client):
    forbidden = client.get("/api/health", headers={"Host": "evil.example"})
    invalid = client.post("/api/matches", json={}, headers=SAME)
    for r in (forbidden, invalid):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["content-security-policy"] == CSP


@pytest.mark.parametrize("path", ["/", "/alt", "/neu"])
def test_security_headers_on_ui_path(client, path):
    r = client.get(path)
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == CSP


# --- Keine internen Pfade -------------------------------------------------

def assert_clean(text: str, data_dir: Path) -> None:
    for needle in (str(data_dir), data_dir.as_posix(), "Traceback", 'File "', ".py", "geheim",
                   "sqlite", "site-packages"):
        assert needle not in text, needle


def test_error_responses_contain_no_paths(client, tmp_path):
    responses = [
        client.get("/api/matches/nope"),
        client.get("/gibt/es/nicht"),
        client.post("/api/matches", json={}, headers=SAME),
        client.post("/api/matches", content=b"{", headers={**JSON, **SAME}),
        client.get("/api/health", headers={"Host": "evil.example"}),
    ]
    for r in responses:
        assert r.status_code >= 400
        assert_clean(r.text, tmp_path)


def test_unexpected_error_is_500_without_details(client, tmp_path, monkeypatch):
    from localdarts.storage import GameSession

    mid = new_match(client)["match_id"]

    def boom(self, command):
        raise RuntimeError(f"Kaputt in {tmp_path} und C:/geheim/x.py")

    monkeypatch.setattr(GameSession, "handle", boom)
    r = dart(client, mid, "S1")
    assert r.status_code == 500
    assert_clean(r.text, tmp_path)


@pytest.mark.parametrize("name", ["../../etc/passwd", "..%2f..%2fetc%2fpasswd"])
def test_static_path_traversal_refused(client, name):
    r = client.get(f"/static/{name}")
    assert r.status_code in (403, 404)


# --- Host-Bindung ---------------------------------------------------------

@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.5", "localhost", "127.0.0.2", ""])
def test_non_loopback_binding_is_value_error(tmp_path, host):
    from localdarts.server import Settings, create_app

    with pytest.raises(ValueError):
        create_app(Settings(data_dir=tmp_path, host=host))


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_loopback_binding_allowed(tmp_path, host):
    from localdarts.server import Settings, create_app

    assert create_app(Settings(data_dir=tmp_path, host=host)) is not None


def test_settings_defaults(tmp_path):
    from localdarts.server import Settings

    s = Settings(data_dir=tmp_path)
    assert (s.host, s.port, s.max_body_bytes) == ("127.0.0.1", 8765, 16384)


# --- Keine externen URLs --------------------------------------------------

@pytest.mark.parametrize("path", ["/", "/alt", "/neu", "/docs", "/redoc", "/openapi.json", "/api/health", "/api/matches"])
def test_no_external_url_in_responses(client, path):
    new_match(client)
    assert external_urls(client.get(path).text) == []


def test_no_external_url_in_state_and_errors(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "S1"))
    for r in (client.get(f"/api/matches/{mid}"), client.post("/api/matches", json={}, headers=SAME)):
        assert external_urls(r.text) == []


def test_no_external_url_in_static_files(client):
    import localdarts.server as server

    static = Path(server.__file__).parent / "static"
    for file in (p for p in static.rglob("*") if p.is_file()):
        rel = file.relative_to(static).as_posix()
        r = client.get(f"/static/{rel}")
        assert r.status_code == 200, rel
        assert external_urls(r.text) == [], rel
