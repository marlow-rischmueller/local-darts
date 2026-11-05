"""Gemeinsame Hilfen für die PK-02-Tests (kein Test selbst).

Schnittstelle: docs/schnittstellen/PK-02-storage.md. Der `GameDriver` aus helpers.py wird
an eine `GameSession` gehängt, damit alle Spielabläufe über die einzige Schreibstelle laufen.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from helpers import GameDriver, config, event_type
from localdarts.game import Match
from localdarts.storage import EventStore, GameSession

PROBE = Path(__file__).resolve().parent / "storage_crash_probe.py"


def new_store(tmp_path: Path, name: str = "localdarts.db") -> EventStore:
    return EventStore(tmp_path / name)


def attach(session, serial: int = 0) -> GameDriver:
    """Treiber, dessen Kommandos durch `session` laufen. `serial` trennt Kommando-IDs mehrerer Sitzungen."""
    driver = GameDriver(config())
    driver.match = session
    driver._serial = serial
    driver._clock = 1000.0 * (serial // 1000 + 1)
    return driver


def start_session(store: EventStore, cfg, *, serial: int = 0):
    session = GameSession.start(store, cfg, 0.5)
    return session, attach(session, serial)


def collect_events(driver: GameDriver) -> list:
    """Sammelt alle von der Sitzung gemeldeten Events (außer NOT_SAVED) in Reihenfolge."""
    collected: list = []

    def hook(command, outcome):
        if outcome.status != "NOT_SAVED":
            collected.extend(outcome.events)

    driver.after_send = hook
    return collected


def norm(event) -> tuple:
    """Vergleichsform eines Events, unabhängig von tuple/list nach JSON-Rundlauf."""
    return (
        event.seq,
        event_type(event),
        event.at,
        event.command_id,
        json.dumps(json.loads(json.dumps(event.to_dict()["data"])), sort_keys=True),
    )


def count_rows(db: Path, table: str = "events") -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_replay_equals_live(store: EventStore, session, match_id: str) -> None:
    live = session.state()
    assert store.load_match(match_id).state() == live
    assert Match.replay(store.load_events(match_id)).state() == live


def types_of(events) -> list[str]:
    return [event_type(e) for e in events]


def run_probe(db: Path, scenario: str, closer: str | None = None, *, kill_after_ack: bool = False):
    """Startet den Probe-Prozess. Rückgabe: (Zeilen als dict tag->payload, Exitcode, stderr)."""
    args = [sys.executable, str(PROBE), str(db), scenario] + ([closer] if closer else [])
    proc = subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    lines: dict[str, dict] = {}
    if kill_after_ack:
        first = proc.stdout.readline()
        assert first.startswith("ACK "), f"Probe lieferte keine Bestätigung: {first!r} {proc.stderr.read()}"
        lines["ACK"] = json.loads(first[4:])
        proc.kill()
        proc.wait(timeout=60)
        proc.stdout.close()
        proc.stdin.close()
        err = proc.stderr.read()
    else:
        out, err = proc.communicate(timeout=120)
        for line in out.splitlines():
            tag, _, payload = line.partition(" ")
            if payload.startswith("{"):
                lines[tag] = json.loads(payload)
    proc.stderr.close()
    return lines, proc.returncode, err
