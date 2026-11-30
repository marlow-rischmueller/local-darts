"""Hilfsprozess für SYS-01 und SYS-02 (PK-02). Kein Test; wird vom Test als Subprozess gestartet.

Aufruf: python storage_crash_probe.py <db-pfad> <szenario> [<closer>]

Szenarien:
  dart_exit         Dart bestätigen, Zeile `ACK` ausgeben, dann os._exit (SYS-01)
  dart_wait         Dart bestätigen, `ACK` ausgeben, dann auf stdin blockieren; der Test beendet hart (SYS-01)
  visit_skip_append Abbruch vor dem Aufruf des echten EventStore.append des Visit-Abschlusses (SYS-02)
  visit_after_append Abbruch unmittelbar nach Rückkehr des echten append (SYS-02)
  visit_before_commit Abbruch, sobald die SQLite-Verbindung COMMIT auslöst (SYS-02, best effort)
  visit_between_inserts Abbruch (Exitcode 80) nach dem ersten INSERT des Visit-Abschluss-Stapels
closer: `next` oder `takeout` (nur visit_*)
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))

from helpers import GameDriver, config  # noqa: E402
from localdarts.game import BoardState, Source  # noqa: E402
from localdarts.storage import EventStore, GameSession  # noqa: E402

MATCH_ID = "probe-match"


def emit(tag: str, payload: dict) -> None:
    print(f"{tag} {json.dumps(payload)}", flush=True)


def snapshot(session) -> dict:
    view = session.state()
    return {
        "revision": view.revision,
        "current_player": view.current_player,
        "visit_id": view.current_visit_id,
        "dart_ids": [dart.dart_id for dart in view.darts],
    }


def attach(session) -> GameDriver:
    driver = GameDriver(config(("A", "B"), match_id=MATCH_ID))
    driver.match = session
    return driver


def contains_finalize(events) -> bool:
    return any(getattr(e.type, "name", e.type) == "VISIT_FINALIZED" for e in events)


def install_fault(kind: str) -> None:
    original = EventStore.append

    if kind == "visit_skip_append":

        def append(self, match_id, events, **kwargs):
            if contains_finalize(events):
                os._exit(77)
            return original(self, match_id, events, **kwargs)

    elif kind == "visit_after_append":

        def append(self, match_id, events, **kwargs):
            result = original(self, match_id, events, **kwargs)
            if contains_finalize(events):
                os._exit(78)
            return result

    elif kind in ("visit_before_commit", "visit_between_inserts"):
        armed = {"on": False}
        real_connect = sqlite3.connect

        class Proxy:
            def __init__(self, inner):
                object.__setattr__(self, "_inner", inner)

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def __setattr__(self, name, value):
                setattr(self._inner, name, value)

            def _maybe_die(self, sql):
                if armed["on"] and kind == "visit_before_commit" and str(sql).strip().upper().startswith(("COMMIT", "END")):
                    os._exit(79)

            def execute(self, sql, *args):
                self._maybe_die(sql)
                return self._inner.execute(sql, *args)

            def executemany(self, sql, rows):
                rows = list(rows)
                if armed["on"] and kind == "visit_between_inserts" and len(rows) > 1:
                    self._inner.execute(sql, rows[0])
                    os._exit(80)
                return self._inner.executemany(sql, rows)

            def executescript(self, sql):
                self._maybe_die(sql)
                return self._inner.executescript(sql)

            def commit(self):
                if armed["on"] and kind == "visit_before_commit":
                    os._exit(79)
                return self._inner.commit()

            def __enter__(self):
                self._inner.__enter__()
                return self

            def __exit__(self, exc_type, exc, tb):
                if exc_type is None and armed["on"] and kind == "visit_before_commit":
                    os._exit(79)
                return self._inner.__exit__(exc_type, exc, tb)

        sqlite3.connect = lambda *a, **k: Proxy(real_connect(*a, **k))

        def append(self, match_id, events, **kwargs):
            armed["on"] = contains_finalize(events)
            try:
                return original(self, match_id, events, **kwargs)
            finally:
                armed["on"] = False

    else:
        raise SystemExit(f"unbekanntes Szenario {kind}")

    EventStore.append = append


def main() -> None:
    db = Path(sys.argv[1])
    scenario = sys.argv[2]
    closer = sys.argv[3] if len(sys.argv) > 3 else "next"

    if scenario.startswith("visit_"):
        install_fault(scenario)

    store = EventStore(db)
    session = GameSession.start(store, config(("A", "B"), match_id=MATCH_ID), 0.5)
    driver = attach(session)
    driver.arm()

    if scenario in ("dart_exit", "dart_wait"):
        command = driver.record_command("T20", source=Source.AUTOMATISCH)
        outcome = session.handle(command)
        if outcome.status != "ACCEPTED":
            raise SystemExit(f"Dart nicht bestätigt: {outcome.status} {outcome.reason}")
        dart_event = [e for e in outcome.events if getattr(e.type, "name", e.type) == "DART_RECORDED"][0]
        emit(
            "ACK",
            {
                "command_id": command.command_id,
                "seq": dart_event.seq,
                "dart_id": session.state().darts[-1].dart_id,
                "revision": session.state().revision,
            },
        )
        if scenario == "dart_exit":
            os._exit(9)
        sys.stdin.read()  # blockiert, bis der Test den Prozess beendet
        os._exit(10)

    driver.throws("T20", "S20", "S1", source=Source.AUTOMATISCH)
    if closer == "takeout":
        driver.observe(BoardState.BELEGT_VERIFIZIERT)
    emit("PRE", snapshot(session))
    if closer == "next":
        driver.next_player()
    else:
        driver.observe(BoardState.LEER_VERIFIZIERT)
    # Erreicht der Prozess diese Stelle, wurde der Visit abgeschlossen und nichts hat ihn beendet.
    emit("DONE", snapshot(session))
    os._exit(0)


if __name__ == "__main__":
    main()
