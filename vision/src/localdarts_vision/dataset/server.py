"""Lokaler HTTP-Server (nur 127.0.0.1) für die Aufnahmeoberfläche.

Alle Zugriffe auf die Sitzung laufen unter `lock`, damit HTTP-Threads nicht in `update` geraten.
Host- und Origin-Prüfung schützen vor DNS-Rebinding und fremden Webseiten im selben Browser.
"""
from __future__ import annotations

import json
import mimetypes
import re
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .session import CaptureError, ConfirmError

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY_BYTES = 1 << 20
_PREVIEW_RE = re.compile(r"^/api/preview/([A-Za-z0-9_-]+)\.jpg$")
_NO_UI = ("<!DOCTYPE html><html lang='de'><meta charset='utf-8'><title>Datensatz</title>"
          "<p>Aufnahmeserver läuft. Die Oberfläche (dataset/web/) ist noch nicht installiert; "
          "Zustand unter <a href='/api/state'>/api/state</a>.</p></html>").encode("utf-8")
SIM_ROUTES = ("/api/sim/place", "/api/sim/remove", "/api/sim/hand", "/api/sim/kill_camera",
              "/api/sim/restore_camera")


class DatasetServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # Unter Windows würde sonst ein belegter Port still geteilt.

    def __init__(self, port: int, session: Any, *, simulate: bool, lock: Any, preview: Any,
                 sim: Any, web_dir: Path) -> None:
        self.session = session
        self.simulate = simulate
        self.lock = lock
        self.preview = preview
        self.sim = sim
        self.web_dir = web_dir
        super().__init__(("127.0.0.1", port), _Handler)


def make_server(session: Any, port: int = 8765, *, simulate: bool = False, lock: Any = None,
                preview: Callable[[str, str], bytes | None] | None = None, sim: Any = None,
                web_dir: Path = WEB_DIR) -> DatasetServer:
    return DatasetServer(port, session, simulate=simulate, lock=lock or threading.RLock(),
                         preview=preview, sim=sim, web_dir=web_dir)


class _Handler(BaseHTTPRequestHandler):
    server: DatasetServer
    protocol_version = "HTTP/1.1"
    server_version = "LocalDartsDataset/1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 – Signatur der Basisklasse
        pass  # Polling alle 250 ms würde das Terminal fluten.

    # --- Antworten ---------------------------------------------------------------------------------

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, obj: Any) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _error(self, status: int, message: str, **extra: Any) -> None:
        self._json(status, {"error": message, **extra})

    # --- Schutz ------------------------------------------------------------------------------------

    def _allowed_hosts(self) -> tuple[str, str]:
        port = self.server.server_address[1]
        return f"127.0.0.1:{port}", f"localhost:{port}"

    def _host_ok(self) -> bool:
        return self.headers.get("Host", "") in self._allowed_hosts()

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin", "")
        return not origin or origin in tuple(f"http://{h}" for h in self._allowed_hosts())

    # --- GET ---------------------------------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 – Name vorgegeben
        if not self._host_ok():
            self._error(403, "Host nicht erlaubt")
            return
        url = urlsplit(self.path)
        path = url.path
        try:
            if path == "/api/state":
                with self.server.lock:
                    state = self.server.session.state()
                self._json(200, state)
            elif path == "/api/plan":
                plan = getattr(self.server.session, "plan_dict", None)
                self._json(200, plan) if plan is not None else self._error(404, "Kein Plan")
            elif (match := _PREVIEW_RE.match(path)) is not None:
                self._preview(match.group(1), parse_qs(url.query).get("v", ["live"])[0])
            elif path.startswith("/api/"):
                self._error(404, "Unbekannter Pfad")
            else:
                self._static(path)
        except (BrokenPipeError, ConnectionError):
            raise
        except Exception as exc:  # noqa: BLE001 – Fehler sichtbar an die Oberfläche melden
            self._error(500, repr(exc))

    do_HEAD = do_GET  # noqa: N815

    def _preview(self, camera: str, version: str) -> None:
        source = self.server.preview
        image = source(camera, version) if source is not None else None
        if image is None:
            self._error(404, "Keine Vorschau")
        else:
            self._send(200, image, "image/jpeg")

    def _static(self, path: str) -> None:
        root = self.server.web_dir
        if not root.is_dir():
            if path == "/":
                self._send(200, _NO_UI, "text/html; charset=utf-8")
            else:
                self._error(404, "Nicht gefunden")
            return
        relative = "index.html" if path == "/" else path.lstrip("/")
        target = (root / relative).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file():
            self._error(404, "Nicht gefunden")
            return
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind.endswith(("javascript", "json", "svg+xml")):
            kind += "; charset=utf-8"
        self._send(200, target.read_bytes(), kind)

    # --- POST --------------------------------------------------------------------------------------

    def _body(self) -> Any:
        """JSON-Körper oder `None`, wenn die Antwort schon gesendet wurde."""
        kind = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY_BYTES:
            self.close_connection = True
            self._error(413, "Anfrage zu groß")
            return None
        data = self.rfile.read(length)
        if kind != "application/json":
            self._error(415, "Nur application/json")
            return None
        try:
            payload = json.loads(data.decode("utf-8")) if data else {}
        except (UnicodeDecodeError, ValueError):
            self._error(400, "Kein gültiges JSON")
            return None
        if not isinstance(payload, dict):
            self._error(400, "JSON-Objekt erwartet")
            return None
        return payload

    def do_POST(self) -> None:  # noqa: N802 – Name vorgegeben
        if not self._host_ok() or not self._origin_ok():
            self.close_connection = True
            self._error(403, "Anfrage nicht erlaubt")
            return
        path = urlsplit(self.path).path
        if path in SIM_ROUTES and not self.server.simulate:
            self.close_connection = True
            self._error(404, "Unbekannter Pfad")
            return
        payload = self._body()
        if payload is None:
            return
        try:
            self._dispatch(path, payload)
        except ConfirmError as exc:
            self._error(422, str(exc), conflict=exc.conflict)
        except CaptureError as exc:
            self._error(409, str(exc))
        except (BrokenPipeError, ConnectionError):
            raise
        except Exception as exc:  # noqa: BLE001 – Fehler sichtbar an die Oberfläche melden
            self._error(500, repr(exc))

    def _dispatch(self, path: str, payload: dict) -> None:
        session = self.server.session
        with self.server.lock:
            if path == "/api/confirm":
                result = session.confirm(payload)
            elif path == "/api/manual_capture":
                result = session.manual_capture()
            elif path == "/api/retake":
                result = session.retake()
            elif path == "/api/accept_reference":
                result = session.accept_reference(payload)
            elif path == "/api/skip_step":
                result = session.skip_step(payload.get("reason"))
            elif path in SIM_ROUTES:
                self._sim(path, payload)
                return
            else:
                self._error(404, "Unbekannter Pfad")
                return
        self._json(200, result if result is not None else {"ok": True})

    def _sim(self, path: str, payload: dict) -> None:
        sim = self.server.sim
        if sim is None:
            self._error(503, "Keine Simulation aktiv")
            return
        try:
            getattr(sim, path.rsplit("/", 1)[1])(payload)
        except (KeyError, TypeError, ValueError) as exc:
            self._error(422, f"Ungültige Simulationsanfrage: {exc!r}")
            return
        self._json(200, {"ok": True})
