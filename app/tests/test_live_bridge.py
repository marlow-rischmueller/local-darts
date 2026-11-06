"""PK-08 Teil a: Live-Bridge im Server (docs/schnittstellen/PK-08-live.md).

Alle Tests laufen gegen einen Fake-Worker (injizierte `spawn`-Funktion, steuerbare
Zeilenquelle). Ein einziger Test startet einen echten Python-Einzeiler.

Präzisierte Schnittstelle (vom Implementierer einzuhalten, siehe Bericht):

    from localdarts.live import LiveBridge
    LiveBridge(command, session_lookup, clock, spawn=None, on_change=None, wait=None)
        command         Liste der Worker-Argumente (Settings.live_worker)
        session_lookup  match_id -> GameSession | None
        clock           () -> float (Zeitstempel der Kommandos, `at`)
        spawn           (command) -> Prozess mit stdin.write/flush/close, iterierbarem
                        stdout (Textzeilen), poll(), terminate(), kill(), wait(timeout).
                        Standard: subprocess.Popen mit Textpipes (UTF-8).
        on_change       (kind, match_id): kind "state" nach angenommenem Kommando,
                        kind "live" nach Statuswechsel; match_id None ohne Match.
        wait            (sekunden, stopped: threading.Event) -> bool (True = Stop);
                        Standard: stopped.wait(sekunden). Nur fuer den Backoff.
    bridge.start() / bridge.stop(grace=2.0)
    bridge.attach(match_id) -> bool   (False bei unbekanntem Match)  / bridge.detach()
    bridge.notify_changed(match_id)   (nach manuellen Kommandos: Visit-Wechsel pruefen)
    bridge.status() -> dict           (Schluessel von GET /api/live, dazu run, automation, notice)
    create_app(settings, clock=..., live_spawn=None); Settings.live_worker: list[str] | None
"""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time

import pytest

from localdarts.game import (
    BoardState,
    CorrectDart,
    ManualNext,
    MatchConfig,
    Outcome,
    Source,
    parse_segment,
)
from localdarts.storage import EventStore, GameSession

COUNTER_KEYS = {
    "lines", "forwarded", "duplicates", "rejected", "conflicts", "not_saved",
    "discarded", "ignored_unknown", "protocol_errors", "no_hit", "not_ready",
    "stale", "restarts",
}
STATUS_KEYS = {
    "enabled", "running", "ready", "reason", "cameras", "calibration",
    "attached_match", "counters", "run", "automation", "notice",
}


def wait_for(condition, timeout=5.0, what="Bedingung"):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return
        time.sleep(0.005)
    raise AssertionError(f"Zeitüberschreitung: {what}")


# ---------------------------------------------------------------- Fake-Worker

class _Stdout:
    def __init__(self, source: queue.Queue):
        self._q = source

    def __iter__(self):
        return self

    def __next__(self):
        item = self._q.get()
        if item is None:
            self._q.put(None)
            raise StopIteration
        return item


class _Stdin:
    def __init__(self, proc: "FakeProc"):
        self._proc = proc

    def write(self, text: str) -> int:
        if self._proc.returncode is not None:
            raise BrokenPipeError("Worker beendet")
        for line in text.splitlines():
            if line.strip():
                message = json.loads(line)
                self._proc.sent.append(message)
                if message.get("type") == "stop" and self._proc.exit_on_stop:
                    self._proc.end(0)
        return len(text)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        pass


class FakeProc:
    def __init__(self, exit_on_stop: bool = True):
        self._q: queue.Queue = queue.Queue()
        self.stdout = _Stdout(self._q)
        self.stdin = _Stdin(self)
        self.sent: list[dict] = []
        self.returncode: int | None = None
        self.exit_on_stop = exit_on_stop
        self.terminated = False
        self.killed = False

    def feed(self, message) -> None:
        text = message if isinstance(message, str) else json.dumps(message)
        self._q.put(text + "\n")

    def end(self, code: int = 0) -> None:
        if self.returncode is None:
            self.returncode = code
            self._q.put(None)

    def poll(self):
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.end(-15)

    def kill(self) -> None:
        self.killed = True
        self.end(-9)

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired("fake", timeout)
        return self.returncode

    def resets(self) -> list[str]:
        return [m["visit_id"] for m in self.sent if m.get("type") == "reset_visit"]

    def stops(self) -> int:
        return sum(1 for m in self.sent if m.get("type") == "stop")


class Spawner:
    def __init__(self):
        self.calls: list[list[str]] = []
        self.procs: list[FakeProc] = []
        self.fail = False
        self.exit_on_stop = True

    def __call__(self, command):
        self.calls.append(list(command))
        if self.fail:
            raise OSError("spawn fehlgeschlagen")
        proc = FakeProc(self.exit_on_stop)
        self.procs.append(proc)
        return proc


class Tick:
    def __init__(self):
        self.now = 5_000.0
        self._lock = threading.Lock()

    def __call__(self) -> float:
        with self._lock:
            self.now += 1.0
            return self.now


class FlakySession:
    """Dünner Wrapper um die echte GameSession; kann NOT_SAVED erzwingen."""

    def __init__(self, session):
        self.session = session
        self.fail = False

    def handle(self, command):
        if self.fail:
            return Outcome("NOT_SAVED", "Festplatte voll")
        return self.session.handle(command)

    def state(self):
        return self.session.state()

    @property
    def events(self):
        return self.session.events

    @property
    def write_failed(self):
        return self.session.write_failed


def cfg(match_id="m1", players=("Anna", "Ben"), **extra):
    return MatchConfig(match_id=match_id, players=tuple(players), **extra)


class Env:
    def __init__(self, tmp_path, config=None, flaky=False):
        from localdarts.live import LiveBridge

        config = config or cfg()
        self.store = EventStore(tmp_path / "live.db")
        self.sessions: dict = {}
        self.spawner = Spawner()
        self.clock = Tick()
        self.changes: list = []
        self.waits: list[float] = []
        self.gate = threading.Semaphore(0)
        self.flaky = flaky
        self.bridge = LiveBridge(
            ["fake-worker", "--x"], self.sessions.get, self.clock,
            spawn=self.spawner, on_change=lambda *a: self.changes.append(a), wait=self._wait,
        )
        self.add_match(config)
        self.mid = config.match_id

    def _wait(self, seconds, stopped):
        self.waits.append(seconds)
        while not stopped.is_set():
            if self.gate.acquire(timeout=0.01):
                return False
        return True

    def add_match(self, config):
        session = GameSession.start(self.store, config, 1.0)
        self.sessions[config.match_id] = FlakySession(session) if self.flaky else session
        return self.sessions[config.match_id]

    @property
    def session(self):
        return self.sessions[self.mid]

    @property
    def proc(self) -> FakeProc:
        return self.spawner.procs[-1]

    @property
    def counters(self) -> dict:
        return self.bridge.status()["counters"]

    def start(self, attach=True):
        self.bridge.start()
        wait_for(lambda: self.spawner.procs, what="Worker gestartet")
        if attach:
            assert self.bridge.attach(self.mid) is True

    def line(self, message):
        """Zeile an den aktuellen Worker; wartet, bis die Bridge sie vollständig verarbeitet hat."""
        before = self.counters["lines"]
        self.proc.feed(message)
        wait_for(lambda: self.counters["lines"] == before + 1, what=f"Zeile verarbeitet: {message}")

    def ready(self, ok=True, **extra):
        self.line({"type": "hello", "protocol": 1, "worker": "test"})
        self.line({"type": "status", "ready": ok, "reason": extra.pop("reason", ""),
                   "cameras": extra.pop("cameras", {}), "calibration": extra.pop("calibration", "ok")})

    def dart(self, seq, segment="T20", quality="SICHER", **extra):
        msg = {"type": "dart", "seq": seq, "quality": quality, "segment": segment, "x_mm": 1.5,
               "y_mm": -2.5, "spread_mm": 1.0, "wire_distance_mm": 3.0, "cameras": ["c0", "c1"]}
        msg.update(extra)
        self.line(msg)

    def board(self, seq, state, **extra):
        self.line({"type": "board", "seq": seq, "board": state, "evidence": "test", **extra})

    def close(self):
        self.bridge.stop()
        for proc in self.spawner.procs:
            assert proc.returncode is not None, "verwaister Worker"
        self.store.close()

    def view(self):
        return self.session.state()

    def live_ids(self, session=None):
        return [e.command_id for e in (session or self.session).events if e.command_id.startswith("live:")]


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()


@pytest.fixture
def solo(tmp_path):
    """Ein Spieler, 301, Double Out: kurze Bust- und Checkout-Wege."""
    e = Env(tmp_path, cfg(players=("Anna",), start_score=301))
    yield e
    e.close()


def play_visit(e: Env, seq: int, segments, final="LEER") -> int:
    """Darts, dann BELEGT, dann LEER. Gibt die nächste freie seq zurück."""
    for segment in segments:
        e.dart(seq, segment)
        seq += 1
    e.board(seq, "BELEGT")
    seq += 1
    if final:
        e.board(seq, final)
        seq += 1
    return seq


# ------------------------------------------------------------------ Normalablauf

def test_status_has_contract_keys_before_start(env):
    status = env.bridge.status()
    assert STATUS_KEYS <= set(status)
    assert status["enabled"] is True and status["running"] is False
    assert COUNTER_KEYS <= set(status["counters"])
    assert all(isinstance(status["counters"][k], int) for k in COUNTER_KEYS)


def test_start_spawns_with_command_and_reports_running(env):
    env.start(attach=False)
    assert env.spawner.calls == [["fake-worker", "--x"]]
    wait_for(lambda: env.bridge.status()["running"], what="running")
    assert env.bridge.status()["run"] == 1


def test_attach_unknown_match_is_refused(env):
    env.start(attach=False)
    assert env.bridge.attach("gibt-es-nicht") is False
    assert env.bridge.status()["attached_match"] is None


def test_attach_sets_status_and_sends_reset_visit_for_current_visit(env):
    env.start()
    env.ready()
    assert env.bridge.status()["attached_match"] == env.mid
    wait_for(lambda: env.proc.resets() == ["v0001"], what="reset_visit v0001")


def test_status_line_is_reported_and_published(env):
    env.start()
    env.ready(cameras={"cam0": {"status": "OK", "fps": 10.0}}, calibration="ok", reason="bereit")
    status = env.bridge.status()
    assert status["ready"] is True
    assert status["cameras"] == {"cam0": {"status": "OK", "fps": 10.0}}
    assert status["calibration"] == "ok"
    assert status["reason"] == "bereit"
    assert any(kind == "live" for kind, _ in env.changes)


def test_normal_visit_switches_player_and_sends_reset_visit(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    assert env.view().armed is True
    play_visit(env, 2, ["T20", "S5", "D1"])
    view = env.view()
    assert view.current_player == "Ben" and view.current_visit_id == "v0002"
    assert view.scores["Anna"] == 501 - 60 - 5 - 2
    assert [d.source for d in view.darts] == [Source.AUTOMATISCH] * 3
    wait_for(lambda: env.proc.resets() == ["v0001", "v0002"], what="reset_visit v0002")
    assert list(dict.fromkeys(env.live_ids())) == [f"live:1:{i}" for i in range(1, 7)]  # LEER erzeugt zwei Events
    assert env.counters["forwarded"] == 6


def test_dart_fields_reach_the_core(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T19", quality="UNSICHER", x_mm=12.5, y_mm=-3.0)
    dart = env.view().darts[0]
    assert dart.raw_segment == parse_segment("T19")
    assert dart.source is Source.AUTOMATISCH
    assert tuple(dart.position) == (12.5, -3.0)
    assert dart.uncertain is True
    recorded = [e for e in env.session.events if e.command_id == "live:1:2"][0]
    assert recorded.data["detector"] == "pk05"
    assert recorded.data["visit_id"] == "v0001"
    assert recorded.at > 5_000.0  # Zeit stammt aus der injizierten clock


def test_sicher_is_not_uncertain(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "S20", quality="SICHER")
    assert env.view().darts[0].uncertain is False


def test_kein_treffer_creates_no_throw_but_a_notice(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    before = len(env.session.events)
    env.dart(2, None, quality="KEIN_TREFFER")
    assert len(env.session.events) == before
    assert env.counters["no_hit"] == 1
    assert env.bridge.status()["notice"] == "kein_treffer"
    assert env.view().darts == ()


def test_dart_not_forwarded_while_not_ready(env):
    env.start()
    env.ready(ok=False, reason="Kalibrierung fehlt")
    env.board(1, "LEER")
    env.dart(2, "T20")
    assert env.live_ids() == []
    assert env.counters["not_ready"] == 2
    assert env.bridge.status()["reason"] == "Kalibrierung fehlt"


def test_visit_reset_after_manual_next(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    wait_for(lambda: env.proc.resets() == ["v0001"], what="erster Reset")
    assert env.session.handle(ManualNext("man-1", 99.0, "v0001")).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets() == ["v0001", "v0002"], what="Reset nach manual_next")
    env.bridge.notify_changed(env.mid)  # unveraendert: kein weiterer Reset
    env.board(3, "BELEGT")
    assert env.proc.resets() == ["v0001", "v0002"]


def test_visit_reset_after_correction_reopens_earlier_visit(tmp_path):
    e = Env(tmp_path, cfg(players=("Anna",), start_score=301, legs_to_win_set=2))
    try:
        e.start()
        e.ready()
        e.board(1, "LEER")
        seq = play_visit(e, 2, ["T20", "T20", "T20"])          # Rest 121, v0002
        seq = play_visit(e, seq, ["T20", "T7", "D20"])         # Checkout, Leg 1 gewonnen
        assert e.view().legs["Anna"] == 1 and e.view().current_visit_id == "v0003"
        wait_for(lambda: e.proc.resets()[-1:] == ["v0003"], what="Reset v0003")
        revision = e.view().revision
        out = e.session.handle(CorrectDart("cor-1", 99.0, "v0002-d3", parse_segment("S20"), revision))
        assert out.status == "ACCEPTED"
        assert e.view().current_visit_id == "v0002"
        e.bridge.notify_changed(e.mid)
        wait_for(lambda: e.proc.resets()[-1:] == ["v0002"], what="Reset nach Korrektur")
    finally:
        e.close()


def test_state_change_is_published_only_for_accepted_commands(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    assert ("state", env.mid) in env.changes
    env.changes.clear()
    env.session.handle(ManualNext("man-x", 99.0, "v0001"))
    env.dart(2, "T20")            # Visit gewechselt, Automatik nach manual_next nicht scharf
    assert env.counters["rejected"] == 1
    assert ("state", env.mid) not in env.changes


# ----------------------------------------------------------- Bust und Checkout

def test_bust_with_automatic_darts(solo):
    solo.start()
    solo.ready()
    solo.board(1, "LEER")
    seq = play_visit(solo, 2, ["T20", "T20", "T20"])      # Rest 121
    solo.dart(seq, "T20")
    solo.dart(seq + 1, "T20")                              # 121-60-60 = 1: Bust
    assert solo.view().provisional_bust is True
    solo.dart(seq + 2, "T20")                              # Visit gesperrt
    assert solo.counters["rejected"] == 1
    assert len(solo.view().darts) == 5
    solo.board(seq + 3, "BELEGT")
    solo.board(seq + 4, "LEER")
    view = solo.view()
    assert view.scores["Anna"] == 121 and view.current_visit_id == "v0003"


def test_checkout_with_automatic_darts(solo):
    solo.start()
    solo.ready()
    solo.board(1, "LEER")
    seq = play_visit(solo, 2, ["T20", "T20", "T20"])
    seq = play_visit(solo, seq, ["T20", "T7", "D20"], final=None)
    assert solo.view().provisional_checkout is True
    solo.board(seq, "LEER")
    view = solo.view()
    assert view.status.name == "BEENDET" and view.winner == "Anna"


# ------------------------------------------------------------------ Idempotenz

def test_duplicate_line_is_not_counted_twice(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    env.dart(2, "T20")
    env.board(1, "LEER")
    assert len(env.view().darts) == 1
    assert env.live_ids() == ["live:1:1", "live:1:2"]
    assert env.counters["duplicates"] == 2
    assert env.counters["forwarded"] == 2


def test_decreasing_seq_is_stale_and_not_forwarded(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(5, "T20")
    env.dart(4, "S1")
    assert [d.raw_segment.code for d in env.view().darts] == ["T20"]
    assert env.counters["stale"] == 1


def test_worker_restart_with_same_seq_gets_new_run_number(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    env.proc.end(1)
    wait_for(lambda: env.bridge.status()["running"] is False, what="Ausfall erkannt")
    env.gate.release()
    wait_for(lambda: len(env.spawner.procs) == 2, what="Neustart")
    env.ready()
    assert env.bridge.status()["run"] == 2
    assert env.counters["restarts"] == 1
    env.board(1, "BELEGT")            # gleiche seq wie in Lauf 1, Lauf 2 hat eigene Zaehlung
    env.dart(2, "S20")
    assert len(env.view().darts) == 2
    ids = env.live_ids()
    assert "live:1:2" in ids and "live:2:2" in ids and len(set(ids)) == len(ids)


# ------------------------------------------------------------------- Sicherheit

BAD_LINES = [
    "das ist kein json",
    "{kaputt",
    "[1, 2, 3]",
    '"nur ein string"',
    "42",
    "null",
    '{"seq": 3}',
    '{"type": 5}',
    '{"type": "dart"}',
    '{"type": "dart", "seq": 9, "quality": "SICHER"}',
    '{"type": "dart", "seq": "9", "quality": "SICHER", "segment": "T20", "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": true, "quality": "SICHER", "segment": "T20", "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": 0, "quality": "SICHER", "segment": "T20", "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": 9.5, "quality": "SICHER", "segment": "T20", "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": 9, "quality": "SICHER", "segment": "T21", "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": 9, "quality": "SICHER", "segment": "X99", "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": 9, "quality": "SICHER", "segment": 20, "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": 9, "quality": "SICHER", "segment": null, "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": 9, "quality": "VIELLEICHT", "segment": "T20", "x_mm": 1, "y_mm": 1}',
    '{"type": "dart", "seq": 9, "quality": "SICHER", "segment": "T20", "x_mm": "1", "y_mm": 1}',
    '{"type": "dart", "seq": 9, "quality": "SICHER", "segment": "T20", "x_mm": NaN, "y_mm": 1}',
    '{"type": "board", "seq": 9}',
    '{"type": "board", "board": "LEER"}',
    '{"type": "board", "seq": 9, "board": "VERMUTLICH_LEER"}',
    '{"type": "board", "seq": "9", "board": "LEER"}',
    '{"type": "status", "ready": "ja"}',
]


def test_malformed_lines_never_become_commands_and_bridge_survives(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    events_before = len(env.session.events)
    for text in BAD_LINES:
        env.line(text)
    assert len(env.session.events) == events_before
    assert env.counters["protocol_errors"] == len(BAD_LINES)
    assert env.bridge.status()["notice"] == "protokollfehler"
    env.dart(2, "T20")                         # Bridge lebt und arbeitet weiter
    assert len(env.view().darts) == 1


def test_unknown_type_is_ignored_and_counted(env):
    env.start()
    env.ready()
    env.line({"type": "zukunft", "x": 1})
    assert env.counters["ignored_unknown"] == 1
    assert env.counters["protocol_errors"] == 0


def test_wrong_protocol_version_blocks_the_worker(env):
    env.start()
    env.line({"type": "hello", "protocol": 2, "worker": "alt"})
    env.line({"type": "status", "ready": True, "reason": "", "cameras": {}, "calibration": "ok"})
    env.board(1, "LEER")
    env.dart(2, "T20")
    assert env.live_ids() == []
    assert env.bridge.status()["ready"] is False
    assert env.counters["protocol_errors"] >= 1


def test_leer_requires_ready_true(env):
    env.start()
    env.board(1, "LEER")                       # noch kein status
    assert env.view().board is BoardState.UNBEKANNT and env.view().armed is False
    env.ready(ok=False)
    env.board(2, "LEER")
    assert env.view().board is BoardState.UNBEKANNT
    assert env.counters["not_ready"] == 2
    assert env.live_ids() == []


def test_leaving_ready_marks_board_unknown(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    assert env.view().armed is True
    env.line({"type": "status", "ready": False, "reason": "Kamera 2 NICHT_FRISCH",
              "cameras": {}, "calibration": "ok"})      # EVT-15
    view = env.view()
    assert view.board is BoardState.UNBEKANNT and view.armed is False
    env.board(2, "LEER")                                # nicht weitergegeben
    assert env.view().board is BoardState.UNBEKANNT


def test_worker_crash_yields_unbekannt_never_leer(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    env.proc.end(3)
    wait_for(lambda: env.view().board is BoardState.UNBEKANNT, what="UNBEKANNT nach Ausfall")
    view = env.view()
    assert view.armed is False and len(view.darts) == 1
    assert view.current_visit_id == "v0001"           # keine automatische Finalisierung (EVT-06)
    assert env.bridge.status()["ready"] is False
    assert env.bridge.status()["running"] is False


# --------------------------------------------- Abgelehnt, NOT_SAVED, Automatik

def test_rejected_command_changes_nothing_and_is_counted(env):
    env.start()
    env.ready()
    env.dart(1, "T20")                         # nicht scharf: kein LEER zuvor
    assert env.view().darts == ()
    assert env.counters["rejected"] == 1
    assert env.counters["forwarded"] == 0
    assert env.bridge.status()["automation"] == "aktiv"
    env.board(2, "LEER")
    env.dart(3, "T20")                         # Bridge arbeitet weiter
    assert len(env.view().darts) == 1


def test_not_saved_stops_automation_visibly(tmp_path):
    e = Env(tmp_path, flaky=True)
    try:
        e.start()
        e.ready()
        e.board(1, "LEER")
        e.session.fail = True
        e.dart(2, "T20")
        status = e.bridge.status()
        assert e.counters["not_saved"] == 1
        assert status["automation"] == "gestoppt"
        assert status["notice"] == "automatik_gestoppt"
        assert ("live", e.mid) in e.changes
        e.session.fail = False                  # Speicher wieder da: Automatik bleibt trotzdem aus
        events = len(e.session.events)
        e.dart(3, "S1")
        e.board(4, "BELEGT")
        assert len(e.session.events) == events
        assert e.counters["forwarded"] == 1
        assert e.bridge.status()["running"] is True
        e.bridge.attach(e.mid)                  # bewusster Neustart der Automatik
        assert e.bridge.status()["automation"] == "aktiv"
    finally:
        e.close()


# ------------------------------------------------------------ Ausfall und Stop

def test_backoff_sequence_when_worker_cannot_start(env):
    env.spawner.fail = True
    env.bridge.start()
    for n in range(1, 6):
        wait_for(lambda n=n: len(env.waits) >= n, what="Backoff-Wait")
        env.gate.release()
    wait_for(lambda: len(env.waits) >= 6, what="sechster Backoff")
    assert env.waits[:6] == [1, 2, 5, 10, 30, 30]
    assert env.bridge.status()["running"] is False
    env.bridge.stop()


def test_manual_commands_work_while_worker_is_down(env):
    env.start()
    env.ready()
    env.proc.end(1)
    wait_for(lambda: env.bridge.status()["running"] is False, what="Ausfall")
    out = env.session.handle(ManualNext("man-1", 99.0, "v0001"))
    assert out.status == "ACCEPTED"
    assert env.view().current_player == "Ben"
    env.bridge.notify_changed(env.mid)         # darf ohne Worker nicht werfen


def test_stop_sends_stop_and_leaves_no_orphan(env):
    env.start()
    env.ready()
    proc = env.proc
    env.bridge.stop()
    assert proc.stops() == 1
    assert proc.returncode is not None and proc.terminated is False


def test_stop_terminates_a_worker_that_ignores_stop(env):
    env.spawner.exit_on_stop = False
    env.start()
    proc = env.proc
    env.bridge.stop(grace=0.05)
    assert proc.stops() == 1
    assert proc.terminated or proc.killed
    assert proc.returncode is not None
    assert env.bridge.status()["running"] is False


def test_stop_while_waiting_for_backoff_returns(env):
    env.spawner.fail = True
    env.bridge.start()
    wait_for(lambda: env.waits, what="Backoff erreicht")
    started = time.monotonic()
    env.bridge.stop()
    assert time.monotonic() - started < 3.0
    assert env.spawner.procs == []


def test_real_subprocess_exit_and_stop(tmp_path):
    from localdarts.live import LiveBridge

    beat = tmp_path / "beat.txt"
    code = (
        "import sys,time,json,threading\n"
        f"p=r'{beat}'\n"
        "print(json.dumps({'type':'hello','protocol':1,'worker':'t'}),flush=True)\n"
        "print(json.dumps({'type':'status','ready':True,'reason':'','cameras':{},'calibration':'ok'}),flush=True)\n"
        "def b():\n"
        "  while True:\n"
        "    open(p,'w').write(str(time.time())); time.sleep(0.05)\n"
        "threading.Thread(target=b,daemon=True).start()\n"
        "time.sleep(60)\n"   # ignoriert stdin/stop: Bridge muss hart beenden
    )
    bridge = LiveBridge([sys.executable, "-c", code], {}.get, Tick(), on_change=lambda *a: None)
    try:
        bridge.start()
        wait_for(lambda: bridge.status()["ready"] is True, timeout=15, what="echter Worker bereit")
        wait_for(beat.exists, what="Heartbeat")
        started = time.monotonic()
        bridge.stop(grace=0.5)
        assert time.monotonic() - started < 10
        assert bridge.status()["running"] is False
        frozen = beat.read_text()
        time.sleep(0.4)
        assert beat.read_text() == frozen, "Worker laeuft nach stop weiter"
    finally:
        bridge.stop(grace=0.1)


# ------------------------------------------------------ Match-Zuordnung

def test_lines_without_attach_are_discarded_and_not_replayed(env):
    env.start(attach=False)
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20")
    assert env.counters["discarded"] == 2
    assert env.live_ids() == []
    assert env.bridge.attach(env.mid) is True
    env.board(3, "BELEGT")
    assert env.view().darts == ()              # nichts nachträglich zugeordnet


def test_match_switch_restarts_worker_and_isolates_matches(env):
    env.add_match(cfg("m2"))
    env.start()
    env.ready()
    env.board(1, "LEER")
    first = env.proc
    a_events = len(env.session.events)
    assert env.bridge.attach("m2") is True
    assert env.bridge.status()["attached_match"] == "m2"
    wait_for(lambda: len(env.spawner.procs) == 2, what="Neuer Lauf für neues Match")
    assert first.stops() == 1 and first.returncode is not None
    assert env.bridge.status()["run"] == 2
    first.feed({"type": "dart", "seq": 99, "quality": "SICHER", "segment": "T20",
                "x_mm": 0, "y_mm": 0, "spread_mm": 0, "wire_distance_mm": 0, "cameras": []})
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "S5")
    assert len(env.session.events) == a_events           # Match A unberührt
    other = env.sessions["m2"]
    assert [d.raw_segment.code for d in other.state().darts] == ["S5"]
    assert all(i.startswith("live:2:") for i in env.live_ids(other))
    wait_for(lambda: env.spawner.procs[-1].resets()[:1] == ["v0001"], what="Reset für m2")


def test_reattach_same_match_does_not_restart(env):
    env.start()
    env.bridge.attach(env.mid)
    env.bridge.attach(env.mid)
    assert len(env.spawner.procs) == 1


def test_detach_discards_further_lines(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.bridge.detach()
    assert env.bridge.status()["attached_match"] is None
    before = len(env.session.events)
    env.dart(2, "T20")
    assert len(env.session.events) == before
    assert env.counters["discarded"] == 1


def test_late_dart_of_old_visit_is_dropped(env):
    """Entscheidung: `dart` darf optional `visit_id` (Echo des letzten reset_visit) tragen.
    Weicht sie vom aktuellen Visit ab, wird der Dart verworfen (`stale`), nie dem neuen Spieler gutgeschrieben."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    play_visit(env, 2, ["T20", "T20", "T20"])
    wait_for(lambda: env.proc.resets() == ["v0001", "v0002"], what="Wechsel auf Ben")
    before = len(env.session.events)
    env.dart(8, "S1", visit_id="v0001")
    assert len(env.session.events) == before
    assert env.counters["stale"] == 1
    env.dart(9, "S2", visit_id="v0002")        # passender Echo wird angenommen
    assert env.view().darts[-1].player == "Ben"


# --------------------------------------------------------------------- Server

def _app(tmp_path, spawner, worker=("fake",)):
    from localdarts.server import Settings, create_app
    from test_server_support import PORT, FakeClock

    settings = Settings(data_dir=tmp_path, port=PORT, live_worker=list(worker) if worker else None)
    return create_app(settings, clock=FakeClock(), live_spawn=spawner)


def _client(app):
    from test_server_support import make_client

    return make_client(app)


def test_settings_live_worker_defaults_to_none(tmp_path):
    from localdarts.server import Settings

    assert Settings(data_dir=tmp_path).live_worker is None


def test_live_disabled_server_runs_manually_and_never_spawns(tmp_path):
    from test_server_support import dart, get_state, new_match, ok

    def forbidden(_cmd):
        raise AssertionError("Worker darf nicht starten")

    with _client(_app(tmp_path, forbidden, worker=None)) as client:
        body = client.get("/api/live").json()
        assert body["enabled"] is False and body["running"] is False
        mid = new_match(client)["match_id"]
        ok(dart(client, mid, "T20"))
        assert get_state(client, mid)["darts"][0]["source"] == "MANUELL"
        assert client.get("/api/health").json()["status"] == "ok"


def test_api_live_reports_status_and_attach_on_create(tmp_path):
    from test_server_support import new_match

    spawner = Spawner()
    with _client(_app(tmp_path, spawner)) as client:
        wait_for(lambda: spawner.procs, what="Worker vom Server gestartet")
        body = client.get("/api/live").json()
        assert STATUS_KEYS <= set(body) and body["enabled"] is True
        assert body["attached_match"] is None
        mid = new_match(client)["match_id"]
        assert client.get("/api/live").json()["attached_match"] == mid
        proc = spawner.procs[0]
        proc.feed({"type": "hello", "protocol": 1, "worker": "t"})
        proc.feed({"type": "status", "ready": True, "reason": "ok", "cameras": {}, "calibration": "ok"})
        wait_for(lambda: client.get("/api/live").json()["ready"] is True, what="ready")
    assert proc.stops() == 1 and proc.returncode is not None   # Lifespan-Ende beendet den Worker


def test_live_darts_reach_the_match_over_the_bridge(tmp_path):
    from test_server_support import dart, get_state, new_match, ok

    spawner = Spawner()
    with _client(_app(tmp_path, spawner)) as client:
        wait_for(lambda: spawner.procs, what="Worker")
        mid = new_match(client)["match_id"]
        proc = spawner.procs[0]
        proc.feed({"type": "hello", "protocol": 1, "worker": "t"})
        proc.feed({"type": "status", "ready": True, "reason": "", "cameras": {}, "calibration": "ok"})
        proc.feed({"type": "board", "seq": 1, "board": "LEER", "evidence": "t"})
        proc.feed({"type": "dart", "seq": 2, "quality": "SICHER", "segment": "T20", "x_mm": 1.0,
                   "y_mm": 2.0, "spread_mm": 1, "wire_distance_mm": 1, "cameras": ["a"]})
        wait_for(lambda: get_state(client, mid)["darts"], what="Live-Dart im Match")
        live_dart = get_state(client, mid)["darts"][0]
        assert live_dart["source"] == "AUTOMATISCH" and live_dart["segment"] == "T20"
        ok(dart(client, mid, "S1"))                              # manuell geht weiter
        assert client.get("/api/live").json()["counters"]["forwarded"] == 2


def test_websocket_pushes_live_status_messages(tmp_path):
    from test_server_support import OWN_ORIGIN, WS_BASE, new_match

    spawner = Spawner()
    with _client(_app(tmp_path, spawner)) as client:
        wait_for(lambda: spawner.procs, what="Worker")
        mid = new_match(client)["match_id"]
        with client.websocket_connect(f"{WS_BASE}/ws/matches/{mid}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["type"] == "state"
            proc = spawner.procs[0]
            proc.feed({"type": "hello", "protocol": 1, "worker": "t"})
            proc.feed({"type": "status", "ready": True, "reason": "bereit", "cameras": {}, "calibration": "ok"})
            for _ in range(10):
                message = ws.receive_json()
                if message["type"] == "live" and message["live"]["ready"] is True:
                    assert STATUS_KEYS <= set(message["live"])
                    assert message["live"]["reason"] == "bereit"
                    return
            raise AssertionError("keine live-Nachricht mit ready=true")


def test_resume_attaches_the_match(tmp_path):
    from test_server_support import SAME, new_match

    with _client(_app(tmp_path, Spawner())) as client:
        mid = new_match(client)["match_id"]
    with _client(_app(tmp_path, Spawner())) as client:
        assert client.get("/api/live").json()["attached_match"] is None
        assert client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME).status_code == 200
        assert client.get("/api/live").json()["attached_match"] == mid


def test_http_cannot_use_live_prefix_or_automatic_source(tmp_path):
    from test_server_support import command, get_state, new_match

    with _client(_app(tmp_path, Spawner())) as client:
        mid = new_match(client)["match_id"]
        vid = get_state(client, mid)["current_visit_id"]
        r = command(client, mid, "record_dart", command_id="live:x", visit_id=vid, segment="T20")
        assert r.status_code == 422
        r = command(client, mid, "manual_next", command_id="live:1:5", visit_id=vid)
        assert r.status_code == 422
        r = command(client, mid, "record_dart", visit_id=vid, segment="T20", source="AUTOMATISCH")
        assert r.status_code == 422
        assert get_state(client, mid)["darts"] == []
