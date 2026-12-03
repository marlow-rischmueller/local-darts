"""Hilfsprozess für PK-19a (Annotationen, Absturz). Kein Test; wird als Subprozess gestartet.

Aufruf: python annotation_crash_probe.py <db-pfad> <szenario>
  after_commit    zwei Annotationen schreiben (beide committet), dann os._exit(9)
  before_commit   eine Annotation committen, die zweite stirbt vor dem COMMIT (os._exit(9))
  migration_exit  Altformat v1 anlegen, Migration stirbt kurz vor dem COMMIT (os._exit(9))
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))

from helpers import config  # noqa: E402
from localdarts.storage import EventStore, GameSession  # noqa: E402

MATCH_ID = "probe-match"


def start(db: Path) -> EventStore:
    store = EventStore(db)
    GameSession.start(store, config(("A", "B"), match_id=MATCH_ID), 1.0)
    return store


def add(store, annotation_id, at):
    return store.add_annotation(MATCH_ID, annotation_id=annotation_id, kind="dart_verdict", key="v0001-d1",
                                at=at, data={"verdict": "richtig"})


def downgrade(db: Path) -> None:
    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.execute("DROP TABLE IF EXISTS tournament_withdrawals")
    conn.execute("DROP TABLE IF EXISTS tournament_phase_log")
    conn.execute("DROP TABLE IF EXISTS tournament_log")
    conn.execute("DROP TABLE IF EXISTS tournaments")
    conn.execute("DROP TABLE IF EXISTS profile_log")
    conn.execute("DROP TABLE IF EXISTS profiles")
    for trigger in ("annotations_no_update", "annotations_no_delete", "annotations_no_replace"):
        conn.execute(f"DROP TRIGGER IF EXISTS {trigger}")
    conn.execute("DROP TABLE IF EXISTS annotations")
    conn.execute("UPDATE schema_meta SET value='1' WHERE key='schema_version'")
    conn.close()


class Dying:
    """Proxy: beendet den Prozess, sobald `trigger` ausgeführt werden soll."""

    def __init__(self, inner, trigger):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_trigger", trigger)

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def execute(self, sql, *args):
        if str(sql).strip().upper().startswith(self._trigger()):
            os._exit(9)
        return self._inner.execute(sql, *args)


def main() -> None:
    db, scenario = Path(sys.argv[1]), sys.argv[2]
    if scenario == "after_commit":
        store = start(db)
        add(store, "p1", 2.0)
        add(store, "p2", 3.0)
        os._exit(9)
    if scenario == "before_commit":
        store = start(db)
        add(store, "p1", 2.0)
        armed = {"on": False}
        real = sqlite3.connect

        def connect(*args, **kwargs):
            return Dying(real(*args, **kwargs), lambda: "COMMIT" if armed["on"] else "\0")

        # Schon geöffnete Verbindung des Stores durch Proxy ersetzen.
        store._conn = Dying(store._conn, lambda: "COMMIT" if armed["on"] else "\0")
        armed["on"] = True
        add(store, "p2", 3.0)
        os._exit(1)  # nie erreicht
    if scenario == "migration_exit":
        store = start(db)
        store.close()
        downgrade(db)
        real_init = EventStore._create_schema  # unverändert; Migration läuft über eigene Verbindung
        real = sqlite3.connect

        def connect(*args, **kwargs):
            return Dying(real(*args, **kwargs), lambda: "COMMIT")

        sqlite3.connect = connect  # type: ignore[assignment]
        import localdarts.storage.store as store_module

        store_module.sqlite3.connect = connect  # gleicher Modulzugriff
        EventStore(db)  # Migration stirbt vor COMMIT
        os._exit(1)
    raise SystemExit(f"unbekanntes Szenario {scenario}")


if __name__ == "__main__":
    main()
