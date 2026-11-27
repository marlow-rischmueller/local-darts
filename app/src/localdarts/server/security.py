"""Sicherheitsprüfungen als reine ASGI-Middleware: gilt für HTTP, WebSocket und Streams."""

import json
import logging

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import ClientDisconnect

from .settings import Settings

_SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
CSP = "default-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; img-src 'self' data:"
_logger = logging.getLogger("localdarts.server")


def _one(headers: Headers, name: str) -> str | None:
    """Wert eines Headers; mehrfach gesetzt zählt als ungültig (leerer Text)."""
    values = headers.getlist(name)
    if not values:
        return None
    return values[0] if len(values) == 1 else ""


def _declared_length(headers: Headers) -> int | None:
    value = _one(headers, "content-length")
    return int(value) if value and value.isascii() and value.isdigit() else None


class SecurityMiddleware:
    def __init__(self, app, settings: Settings) -> None:
        self.app = app
        self.max_body = settings.max_body_bytes
        self.hosts = (f"127.0.0.1:{settings.port}", f"localhost:{settings.port}")

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "websocket":
            await self._websocket(scope, receive, send)
        elif scope["type"] == "http":
            await self._http(scope, receive, send)
        else:
            await self.app(scope, receive, send)

    async def _websocket(self, scope, receive, send) -> None:
        headers = Headers(scope=scope)
        host = _one(headers, "host")
        if host in self.hosts and _one(headers, "origin") == f"http://{host}":
            await self.app(scope, receive, send)
        else:
            await send({"type": "websocket.close", "code": 1008})

    async def _http(self, scope, receive, send) -> None:
        started = False
        path = scope["path"]

        async def secured_send(message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Content-Security-Policy"] = CSP
                if path == "/api" or path.startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        headers = Headers(scope=scope)
        if not self._allowed(scope["method"], headers):
            await _refuse(secured_send, 403, "forbidden")
            return
        if scope["method"] not in _SAFE_METHODS:
            declared = _declared_length(headers)
            if declared is not None and declared > self.max_body:
                await _refuse(secured_send, 413, "body_too_large")
                return
            try:
                buffered = await self._buffer(receive)
            except ClientDisconnect:
                return
            if buffered is None:
                await _refuse(secured_send, 413, "body_too_large")
                return
            receive = buffered
        try:
            await self.app(scope, receive, secured_send)
        except Exception:
            if started:
                raise
            _logger.exception("Unerwarteter Fehler")
            await _refuse(secured_send, 500, "internal_error")

    def _allowed(self, method: str, headers: Headers) -> bool:
        host = _one(headers, "host")
        if host not in self.hosts:
            return False
        if method in _SAFE_METHODS:
            return True
        content_type = (_one(headers, "content-type") or "").split(";")[0]
        if content_type.strip().lower() != "application/json":
            return False
        origin = _one(headers, "origin")
        if origin is None:
            return _one(headers, "x-localdarts") == "1"
        return origin == f"http://{host}"

    async def _buffer(self, receive):
        """Liest höchstens bis zur Grenze. None bei Überschreitung, sonst ein Ersatz für `receive`."""
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":
                raise ClientDisconnect()
            body += message.get("body", b"")
            if len(body) > self.max_body:
                return None
            if not message.get("more_body", False):
                return _replay(bytes(body), receive)


def _replay(body: bytes, receive):
    pending = [{"type": "http.request", "body": body, "more_body": False}]

    async def replayed():
        return pending.pop() if pending else await receive()

    return replayed


async def _refuse(send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})
