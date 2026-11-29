"""Gemeinsame Hilfen der Servertests (PK-06). Enthält selbst keine Tests.

`localdarts.server` wird bewusst erst in den Fixtures importiert, damit ein
fehlendes Paket einzelne Tests rot färbt statt die Sammlung abzubrechen.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
WS_BASE = f"ws://127.0.0.1:{PORT}"
SAME = {"X-LocalDarts": "1"}
OWN_ORIGIN = {"Origin": BASE}
EVIL_ORIGIN = "http://evil.example"

CSP = "default-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; img-src 'self' data:"

STATE_KEYS = {
    "match_id", "status", "revision", "rules_version", "mode", "board", "armed",
    "current_player", "current_visit_id", "phase", "visit_start_score", "in_open",
    "darts", "scores", "legs", "sets", "leg_number", "set_number", "winner",
    "provisional_checkout", "provisional_bust", "warnings",
}
DART_KEYS = {
    "dart_id", "slot", "visit_id", "player", "raw_segment", "segment", "source",
    "position", "uncertain", "corrected", "score_after", "bust", "checkout",
}

_URL = re.compile(r"(?:(?:https?|wss?):)?//[a-z0-9.\-]+", re.I)
_LOCAL = re.compile(r"^(?:(?:https?|wss?):)?//(?:127\.0\.0\.1|localhost)(?:$|[:/])", re.I)


def external_urls(text: str) -> list[str]:
    return [m.group(0) for m in _URL.finditer(text) if not _LOCAL.match(m.group(0))]


@dataclass
class FakeClock:
    now: float = 1_000.0
    calls: int = 0

    def __call__(self) -> float:
        self.calls += 1
        self.now += 1.0
        return self.now


def make_app(data_dir: Path, clock: FakeClock, **settings: Any):
    from localdarts.server import Settings, create_app

    return create_app(Settings(data_dir=data_dir, port=PORT, **settings), clock=clock)


def make_client(app) -> TestClient:
    return TestClient(app, base_url=BASE, raise_server_exceptions=False)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def client(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as c:
        yield c


def new_match(client: TestClient, **body: Any) -> dict:
    body.setdefault("players", ["Anna", "Ben"])
    r = client.post("/api/matches", json=body, headers=SAME)
    assert r.status_code == 201, r.text
    return r.json()


def seed_legacy_match(client: TestClient, match_id: str, players: tuple[str, ...]) -> str:
    """Erzeugt einen Altbestand, der über die aktuelle Start-API nicht mehr entstehen kann."""
    from localdarts.game import MatchConfig
    from localdarts.storage import GameSession

    matches = client.app.state.matches
    GameSession.start(matches.store, MatchConfig(match_id=match_id, players=players), matches.clock())
    return match_id


def get_state(client: TestClient, match_id: str) -> dict:
    r = client.get(f"/api/matches/{match_id}")
    assert r.status_code == 200, r.text
    return r.json()


def wait_for_export(client: TestClient, match_id: str, kind: str, expected: str | None = "saved") -> None:
    deadline = time.monotonic() + 5
    while True:
        response = client.get(f"/api/matches/{match_id}/export-status")
        assert response.status_code == 200, response.text
        status = response.json()[kind]
        if status == expected:
            return
        assert time.monotonic() < deadline, (match_id, kind, expected, status)
        time.sleep(0.01)


def command(client: TestClient, match_id: str, type_: str, **fields: Any):
    fields.setdefault("command_id", uuid4().hex)
    return client.post(
        f"/api/matches/{match_id}/commands", json={"type": type_, **fields}, headers=SAME
    )


def dart(client: TestClient, match_id: str, segment: str, **fields: Any):
    if "visit_id" not in fields:
        fields["visit_id"] = get_state(client, match_id)["current_visit_id"]
    fields.setdefault("source", "MANUELL")
    return command(client, match_id, "record_dart", segment=segment, **fields)


def next_visit(client: TestClient, match_id: str, **fields: Any):
    if "visit_id" not in fields:
        fields["visit_id"] = get_state(client, match_id)["current_visit_id"]
    return command(client, match_id, "manual_next", **fields)


def ok(response) -> dict:
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ACCEPTED", body
    return body["state"]


def unwrap(message: dict) -> dict:
    """PK-06 lässt offen, ob Resume/WebSocket den Zustand direkt oder in `state` liefern."""
    return message.get("state", message)
