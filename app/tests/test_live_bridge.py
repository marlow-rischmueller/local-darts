"""PK-08 Teil a: Live-Bridge im Server (docs/schnittstellen/PK-08-live.md).

Alle Tests laufen gegen einen Fake-Worker (injizierte `spawn`-Funktion, steuerbare
Zeilenquelle). Ein einziger Test startet einen echten Python-Einzeiler.

Präzisierte Schnittstelle (vom Implementierer einzuhalten, siehe Bericht):

    from localdarts.live import LiveBridge
    LiveBridge(command, session_lookup, clock, spawn=None, on_change=None, wait=None,
               boot_id=None)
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
        boot_id         injizierbarer Text; Standard je Instanz zufällig/eindeutig.
    reset_visit: {type, visit_id, binding}; bind: {type, binding} ohne Automatenreset.
    dart/board: binding ist Pflicht, visit_id-Echo entfällt.
    command_id: live:<boot>:<lauf>:<seq>, auch lost/end enthalten boot.
    bridge.start() / bridge.stop(grace=2.0)
    bridge.attach(match_id) -> bool   (False bei unbekanntem Match)  / bridge.detach()
    bridge.notify_changed(match_id)   (nach manuellen Kommandos: Visit-Wechsel pruefen)
    bridge.status() -> dict           (Schluessel von GET /api/live, dazu run, automation, notice)
    create_app(settings, clock=..., live_spawn=None); Settings.live_worker: list[str] | None
"""
from __future__ import annotations

import asyncio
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
    ObserveBoard,
    OperatingMode,
    Outcome,
    Source,
    SetMode,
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
    "attached_match", "counters", "run", "automation", "notice", "reference_context_id",
}
BOOT_ID = "test-boot"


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

    def bindings(self) -> list[dict]:
        return [m for m in self.sent if m.get("type") in ("reset_visit", "bind")]

    def binding(self) -> int:
        wait_for(lambda: self.bindings(), what="Bindung beim Worker")
        value = self.bindings()[-1]["binding"]
        assert type(value) is int, "binding muss eine ganze Zahl sein (kein bool)"
        return value

    def stops(self) -> int:
        return sum(1 for m in self.sent if m.get("type") == "stop")


def changed_binding(proc, match_id, after):
    wait_for(lambda: any(m["type"] == "reset_visit" and m["binding"] > after
                         and m["context"]["match_id"] == match_id for m in proc.sent),
             timeout=2, what=f"neue Bindung für {match_id} im selben Prozess")
    reset = next(m for m in proc.sent if m["type"] == "reset_visit" and m["binding"] > after
                 and m["context"]["match_id"] == match_id)
    rearm = next((m for m in proc.sent if m["type"] == "rearm" and m["binding"] == reset["binding"] - 1), None)
    assert rearm is not None, "rearm muss dem reset_visit des neuen Spiels vorausgehen"
    assert proc.sent.index(rearm) < proc.sent.index(reset)
    assert type(rearm["binding"]) is int and type(reset["binding"]) is int
    assert rearm["binding"] > after and rearm["context"]["match_id"] == match_id
    return reset["binding"]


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
    def __init__(self, tmp_path, config=None, flaky=False, boot_id=BOOT_ID, resume=False):
        from localdarts.live import LiveBridge

        config = config or cfg()
        self.boot_id = boot_id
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
            boot_id=boot_id,
        )
        self.store = EventStore(tmp_path / "live.db")
        if resume:
            self.sessions[config.match_id] = GameSession.resume(self.store, config.match_id, self.clock())
        else:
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
            self.proc.binding()

    def line(self, message):
        """Zeile an den aktuellen Worker; wartet, bis die Bridge sie vollständig verarbeitet hat."""
        before = self.counters["lines"]
        self.proc.feed(message)
        wait_for(lambda: self.counters["lines"] == before + 1, what=f"Zeile verarbeitet: {message}")

    def ready(self, ok=True, **extra):
        self.line({"type": "hello", "protocol": 1, "worker": "test"})
        self.line({"type": "status", "ready": ok, "reason": extra.pop("reason", ""),
                   "cameras": extra.pop("cameras", {}), "calibration": extra.pop("calibration", "ok")})

    def binding(self):
        if self.bridge.status()["attached_match"] is None:
            return 0  # Ohne Match muss die Zeile bereits als discarded enden.
        return self.proc.binding()

    def dart(self, seq, segment="T20", quality="SICHER", **extra):
        msg = {"type": "dart", "seq": seq, "quality": quality, "segment": segment, "x_mm": 1.5,
               "y_mm": -2.5, "spread_mm": 1.0, "wire_distance_mm": 3.0, "cameras": ["c0", "c1"],
               "binding": self.binding()}
        msg.update(extra)
        self.line(msg)

    def board(self, seq, state, **extra):
        mid = self.bridge.status()["attached_match"]
        before_visit = self.sessions[mid].state().current_visit_id if mid else None
        self.line({"type": "board", "seq": seq, "board": state, "evidence": "test",
                   "binding": self.binding(), **extra})
        if mid and self.sessions[mid].state().current_visit_id != before_visit:
            visit = self.sessions[mid].state().current_visit_id
            wait_for(lambda: self.proc.resets()[-1:] == [visit], what="Reset nach Board-Finalisierung")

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

def test_repeated_leer_with_new_sequences_is_idempotent_after_takeout(env):
    """Neue seq sind keine Protokollduplikate; LEER darf den nächsten Visit nicht schließen."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    env.board(3, "BELEGT")
    env.board(4, "LEER")
    before = env.view()
    assert before.current_visit_id == "v0002" and before.armed
    binding = env.binding()
    resets = env.proc.resets()
    counters = env.counters
    for seq in (5, 6, 7):
        env.board(seq, "LEER")
        assert env.view() == before
        assert env.binding() == binding
        assert env.proc.resets() == resets
    assert env.counters["forwarded"] == counters["forwarded"] + 3
    for name in ("stale", "duplicates", "rejected", "conflicts", "not_saved"):
        assert env.counters[name] == counters[name]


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
    assert list(dict.fromkeys(env.live_ids())) == [f"live:{BOOT_ID}:1:{i}" for i in range(1, 7)]  # LEER erzeugt zwei Events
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
    recorded = [e for e in env.session.events if e.command_id == f"live:{BOOT_ID}:1:2"][0]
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
    assert env.counters["stale"] == 1
    assert env.bridge.status()["notice"] == "dart_verworfen"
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
    assert solo.bridge.status()["notice"] is None
    rejection = solo.session.events[-1]
    assert rejection.type == "COMMAND_REJECTED" and rejection.data["reason"] == "visit_locked"
    solo.board(seq + 3, "BELEGT")
    solo.board(seq + 4, "LEER")
    view = solo.view()
    assert view.scores["Anna"] == 121 and view.current_visit_id == "v0003"
    assert solo.bridge.status()["notice"] is None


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
    assert env.live_ids() == [f"live:{BOOT_ID}:1:1", f"live:{BOOT_ID}:1:2"]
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
    # E-78: der Durchgang mit aktivem Dart ist nach dem Neustart manuell; „Weiter“ beendet das.
    assert env.session.handle(ManualNext("weiter", 99.0, "v0001")).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
    env.board(1, "LEER")              # gleiche seq wie in Lauf 1, Lauf 2 hat eigene Zaehlung
    env.dart(2, "S20")
    assert len(env.view().darts) == 2
    ids = env.live_ids()
    assert f"live:{BOOT_ID}:1:2" in ids and f"live:{BOOT_ID}:2:2" in ids and len(set(ids)) == len(ids)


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
        # Die bestehende Syntax-/Werteprüfung darf nicht durch fehlende Bindung
        # kurzgeschlossen werden; allein die jeweils defekte Nutzlast ist ungültig.
        try:
            message = json.loads(text)
        except ValueError:
            message = None
        if isinstance(message, dict) and message.get("type") in ("dart", "board"):
            text = json.dumps({**message, "binding": env.binding()})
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


def test_worker_output_limit_restarts_with_unconfirmed_reference(env):
    env.start()
    env.ready()
    env.board(1, "LEER", evidence="leerbild_neu")
    assert env.view().armed
    context = env.bridge.status()["reference_context_id"]
    env.proc.end(4)  # Der Worker hat wegen der vollen JSONL-Warteschlange abgebrochen.
    wait_for(lambda: env.view().board is BoardState.UNBEKANNT, what="Ausfall nach voller Warteschlange")
    assert not env.view().armed
    env.gate.release()
    wait_for(lambda: len(env.spawner.procs) == 2, what="Worker neugestartet")
    env.ready()
    env.board(1, "UNBEKANNT", evidence="leerbild_bestaetigen")
    env.dart(2, "T20")
    status = env.bridge.status()
    assert status["run"] == 2 and env.counters["restarts"] == 1
    assert status["reference_context_id"] not in (None, context)
    assert status["board_evidence"] == "leerbild_bestaetigen"
    assert env.view().board is BoardState.UNBEKANNT and not env.view().armed and not env.view().darts
    env.board(3, "LEER", evidence="leerbild_neu")
    assert env.view().armed


# --------------------------------------------- Abgelehnt, NOT_SAVED, Automatik

def test_rejected_command_changes_nothing_and_is_counted(env):
    env.start()
    env.ready()
    env.dart(1, "T20")                         # nicht scharf: kein LEER zuvor
    assert env.view().darts == ()
    assert env.counters["rejected"] == 1
    assert env.counters["forwarded"] == 0
    assert env.bridge.status()["automation"] == "aktiv"
    assert env.bridge.status()["notice"] == "abgelehnt"
    env.board(2, "LEER")
    env.dart(3, "T20")                         # Bridge arbeitet weiter
    assert len(env.view().darts) == 1


def test_locked_full_visit_is_quiet_but_conflict_stays_visible(env, monkeypatch):
    env.start()
    env.ready()
    env.board(1, "LEER")
    play_visit(env, 2, ["S1", "S2", "S3"], final=None)
    darts = env.view().darts
    env.dart(6, "T20")
    assert env.view().darts == darts
    assert env.counters["rejected"] == 1
    assert env.session.events[-1].type == "COMMAND_REJECTED"
    assert env.session.events[-1].data["reason"] == "visit_locked"
    assert env.bridge.status()["notice"] is None

    with monkeypatch.context() as patch:
        patch.setattr(env.session, "handle", lambda _: Outcome("CONFLICT", "visit_locked"))
        env.dart(7, "T20")
    assert env.view().darts == darts
    assert env.counters["conflicts"] == 1
    assert env.bridge.status()["notice"] == "abgelehnt"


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


def test_late_start_after_stop_cannot_launch_a_worker(env):
    env.bridge.stop()
    env.bridge.start()  # A synchronous HTTP handler can reach this after lifespan shutdown.
    try:
        assert env.bridge._thread is None
    finally:
        env.bridge.stop()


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
    bridge = LiveBridge([sys.executable, "-c", code], {}.get, Tick(), on_change=lambda *a: None,
                        boot_id=BOOT_ID)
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


def test_match_switch_rearms_worker_and_isolates_matches(env):
    other = env.add_match(cfg("m2"))
    env.start()
    env.ready()
    env.board(1, "LEER")
    proc = env.proc
    old_binding = proc.binding()
    a_events = len(env.session.events)
    b_before = other.state()
    assert env.bridge.attach("m2") is True
    assert env.bridge.status()["attached_match"] == "m2"
    binding = changed_binding(proc, "m2", old_binding)
    assert proc.bindings()[-1]["visit_id"] == "v0001"
    assert env.bridge.status()["ready"] is False
    env.line({"type": "status", "ready": True, "binding": binding})
    stale = env.counters["stale"]
    env.board(2, "LEER", binding=old_binding)
    env.dart(3, "T20", binding=old_binding)
    assert env.counters["stale"] == stale + 2
    env.dart(4, "T20", binding=binding)
    assert other.state() == b_before and not other.state().armed

    env.board(5, "LEER", binding=binding)
    assert other.state().armed
    env.dart(6, "S5", binding=binding)
    assert len(env.session.events) == a_events           # Match A unberührt
    assert [d.raw_segment.code for d in other.state().darts] == ["S5"]
    assert env.live_ids(other) == [f"live:{BOOT_ID}:1:5", f"live:{BOOT_ID}:1:6"]
    assert len(env.spawner.calls) == 1 and env.spawner.procs == [proc]
    assert proc.stops() == 0 and proc.poll() is None
    assert env.bridge.status()["run"] == 1 and env.counters["restarts"] == 0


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
    """EVT-03: Die alte Bindung darf dem neuen Spieler keinen Dart zuordnen."""
    env.start()
    env.ready()
    env.board(1, "LEER")
    old_binding = env.binding()
    play_visit(env, 2, ["T20", "T20", "T20"])
    wait_for(lambda: env.proc.resets() == ["v0001", "v0002"], what="Wechsel auf Ben")
    before = len(env.session.events)
    env.dart(8, "S1", binding=old_binding)
    assert len(env.session.events) == before
    assert env.counters["stale"] == 1
    assert env.binding() > old_binding
    env.dart(9, "S2")        # neue Bindung wird angenommen
    assert env.view().darts[-1].player == "Ben"


# ----------------------------------------- Gegenfälle aus Review 1 / Nachtrag

@pytest.mark.parametrize("kind", ["dart", "board"])
@pytest.mark.parametrize("bad", ["missing", None, "wrong", True, "1", 1.5])
def test_missing_or_invalid_binding_never_becomes_a_command(env, kind, bad):
    env.start()
    env.ready()
    env.board(1, "LEER")
    message = {"type": kind, "seq": 2, "board": "BELEGT", "evidence": "test",
               "quality": "SICHER", "segment": "T20", "x_mm": 1, "y_mm": 2}
    if bad != "missing":
        message["binding"] = env.binding() + 1 if bad == "wrong" else bad
    before = env.session.events
    view = env.view()
    env.changes.clear()
    env.line(message)
    assert env.session.events == before
    assert env.view() == view
    assert env.counters["stale"] == 1
    if kind == "dart":
        assert env.bridge.status()["notice"] == "dart_verworfen"
        assert ("live", env.mid) in env.changes


@pytest.mark.parametrize("board", ["LEER", "BELEGT", "TEILENTNAHME", "UNBEKANNT"])
def test_no_board_value_is_forwarded_while_not_ready(env, board):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    env.ready(ok=False)
    before = env.session.events
    env.board(3, board)
    assert env.session.events == before
    assert env.view().board is BoardState.UNBEKANNT
    assert env.view().armed is False
    assert env.counters["not_ready"] == 1
    env.ready()
    assert env.view().armed is False
    env.dart(4, "S1")  # ready allein ersetzt keinen gültigen Boardnachweis.
    assert len(env.view().darts) == 1
    assert env.counters["rejected"] == 1
    env.board(5, "BELEGT")
    env.dart(6, "S2")
    assert len(env.view().darts) == 2


def test_error_loses_readiness_until_explicit_ready_true(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    env.changes.clear()
    env.line({"type": "error", "code": "camera_lost", "message": "Kamera ausgefallen"})
    assert env.bridge.status()["ready"] is False
    assert env.bridge.status()["notice"] == "worker_fehler"
    assert env.bridge.status()["reason"] == "Kamera ausgefallen"
    assert env.view().board is BoardState.UNBEKANNT and env.view().armed is False
    assert ("state", env.mid) in env.changes and ("live", env.mid) in env.changes
    before = env.session.events
    env.line({"type": "error", "code": "camera_lost", "message": "Noch ausgefallen"})
    for seq, board in enumerate(["LEER", "BELEGT", "TEILENTNAHME", "UNBEKANNT"], 3):
        env.board(seq, board)
    env.dart(7, "S1")
    assert env.session.events == before
    assert env.view().current_visit_id == "v0001"
    assert env.counters["not_ready"] == 5
    env.line({"type": "hello", "protocol": 1, "worker": "test"})
    assert env.bridge.status()["ready"] is False
    env.ready()
    assert env.view().armed is False
    env.board(8, "BELEGT")
    env.dart(9, "S2")
    assert len(env.view().darts) == 2


def test_partial_takeout_does_not_finalize_or_rearm_evt05(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    play_visit(env, 2, ["T20", "S5", "D1"], final=None)
    view = env.view()
    resets = env.proc.resets()
    env.board(6, "TEILENTNAHME")  # Zwei entfernt, einer steckt noch: kein Takeout.
    partial = env.view()
    assert partial.board is BoardState.TEILENTNAHME and partial.armed is False
    assert partial.current_visit_id == view.current_visit_id == "v0001"
    assert partial.current_player == "Anna" and partial.scores == view.scores
    assert partial.darts == view.darts and env.proc.resets() == resets
    assert not any(e.type == "VISIT_FINALIZED" for e in env.session.events)
    env.dart(7, "S1")
    assert env.view().darts == view.darts
    assert env.counters["rejected"] == 1
    env.board(8, "LEER")
    assert env.view().current_visit_id == "v0002" and env.view().current_player == "Ben"
    assert len(env.view().darts) == 3
    assert sum(e.type == "VISIT_FINALIZED" for e in env.session.events) == 1


def test_removal_reference_preserves_existing_visit_guard(env):
    from test_live_restart_guard import GUARD_TEXT, _crash_and_restart, _darts_then_occupied

    _darts_then_occupied(env)
    _crash_and_restart(env)
    before = env.session.events
    guard = env.bridge.status()["visit_guard"]
    assert guard and GUARD_TEXT in guard

    for state in ("checking", "succeeded"):
        env.line({"type": "reference_recapture", "request_id": "auto-3", "binding": env.binding(),
                  "trigger": "entnahme", "state": state, "message": "Leerbildprüfung", "at": 1.0})
        assert env.bridge.status()["visit_guard"] == guard
    env.line({"type": "status", "ready": True, "binding": env.binding(), "reference": {"confirmed": True}})
    env.board(1, "TEILENTNAHME", evidence="teilweise_rueckkehr")
    env.dart(2, "T20")
    assert env.bridge.status()["notice"] == "dart_ignoriert"
    assert env.session.events == before
    assert env.bridge.status()["visit_guard"] == guard

    env.board(3, "LEER", evidence="leerbild_neu")
    assert env.session.events == before
    assert env.bridge.status()["visit_guard"] == guard
    assert not env.view().armed
    assert env.counters["protocol_errors"] == 0

    assert env.session.handle(ManualNext("weiter-entnahme", 99.0, "v0001")).status == "ACCEPTED"
    env.bridge.notify_changed(env.mid)
    wait_for(lambda: env.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
    assert env.bridge.status()["visit_guard"] is None
    env.dart(4, "T20")
    assert len(env.view().darts) == 1
    env.board(5, "LEER", evidence="referenz_bestaetigt")
    env.dart(6, "S5")
    assert [(dart.visit_id, dart.raw_segment.code) for dart in env.view().darts] == [("v0001", "T20"), ("v0002", "S5")]


def test_every_board_command_including_loss_is_bound_to_its_visit(env, monkeypatch):
    commands = []
    handle = env.session.handle

    def capture(command):
        commands.append((command, env.view().current_visit_id))
        return handle(command)

    monkeypatch.setattr(env.session, "handle", capture)
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2)
    env.board(3, "BELEGT")
    env.board(4, "LEER")  # ObserveBoard muss v0001 nennen, obwohl es v0002 öffnet.
    env.ready(ok=False)
    env.ready()
    env.board(5, "BELEGT")
    env.proc.end(1)
    wait_for(lambda: env.waits, what="Worker-Ende vollständig verarbeitet")
    boards = [(c, visit) for c, visit in commands if isinstance(c, ObserveBoard)]
    assert len(boards) == 6
    assert all(c.visit_id == visit for c, visit in boards)
    assert all(c.command_id.startswith(f"live:{BOOT_ID}:1:") for c, _ in boards)
    assert any(":lost:" in c.command_id for c, _ in boards)
    assert any(c.command_id.endswith(":end") for c, _ in boards)


@pytest.mark.parametrize("boots", [("boot-a", "boot-b"), (None, None)], ids=["injected", "random-default"])
def test_server_restart_resume_uses_new_boot_for_seq_lost_and_end(tmp_path, boots):
    first = Env(tmp_path, boot_id=boots[0])
    try:
        first.start()
        first.ready()
        first.board(1, "LEER")
        first.dart(2)
        first.ready(ok=False)  # persistiertes lost:1
        first.ready()
        first.board(3, "BELEGT")
        first.proc.end(1)  # persistiertes end
        wait_for(lambda: first.waits, what="erster Server ausgefallen")
        old_events = first.session.events
        first_boot = first.live_ids()[0].split(":")[1]
        assert first_boot and (boots[0] is None or first_boot == boots[0])
    finally:
        first.close()

    second = Env(tmp_path, boot_id=boots[1], resume=True)
    try:
        assert second.session.handle(SetMode("manual-resume", 99, OperatingMode.AUTOMATIK_FREI)).status == "ACCEPTED"
        # P1.4: LEER of the new run cannot close v0001 (active dart); the user confirms with Weiter.
        assert second.session.handle(ManualNext("manual-next", 99.5, "v0001")).status == "ACCEPTED"
        second.start()
        second.ready()
        assert second.bridge.status()["run"] == 1  # Beide Server haben gleiche Laufnummern.
        second.board(1, "LEER")
        second.dart(2, "S20")
        assert len(second.view().darts) == 2
        assert second.view().darts[-1].raw_segment == parse_segment("S20")
        second.ready(ok=False)
        assert second.view().board is BoardState.UNBEKANNT and second.view().armed is False
        second.ready()
        second.board(3, "BELEGT")
        second.proc.end(1)
        wait_for(lambda: second.waits, what="zweiter Server ausgefallen")
        assert second.view().board is BoardState.UNBEKANNT and second.view().armed is False
        assert second.counters["duplicates"] == 0
        assert second.session.events[:len(old_events)] == old_events
        new_events = second.session.events[len(old_events):]
        second_boot = next(e.command_id.split(":")[1] for e in new_events if e.command_id.startswith("live:"))
        assert second_boot and second_boot != first_boot
        assert boots[1] is None or second_boot == boots[1]
        ids = set(second.live_ids())
        for boot in (first_boot, second_boot):
            assert {f"live:{boot}:1:1", f"live:{boot}:1:2", f"live:{boot}:1:3"} <= ids
            assert any(i.startswith(f"live:{boot}:1:lost:") for i in ids)
            assert f"live:{boot}:1:end" in ids
    finally:
        second.close()


# --------------------------------------------------------------------- Server

class ObservedRLock:
    """Meldet den Sperrversuch des Readers vor dem blockierenden acquire.

    Der Test hält den echten HTTP-Lock. Kein Sleep entscheidet die Reihenfolge.
    Funktioniert sowohl bei früher Sperrung als auch beim bisherigen handle-Lock.
    """

    def __init__(self):
        self._lock = threading.RLock()
        self.owner = threading.get_ident()
        self.observe = False
        self.attempted = threading.Event()

    def acquire(self, *args, **kwargs):
        if self.observe and threading.get_ident() != self.owner:
            self.attempted.set()
        return self._lock.acquire(*args, **kwargs)

    def release(self):
        self._lock.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_exc):
        self.release()


def _server_line(bridge, proc, message):
    before = bridge.status()["counters"]["lines"]
    proc.feed(message)
    wait_for(lambda: bridge.status()["counters"]["lines"] == before + 1,
             what=f"Serverzeile verarbeitet: {message}")


def _server_ready(bridge, proc):
    _server_line(bridge, proc, {"type": "hello", "protocol": 1, "worker": "test"})
    _server_line(bridge, proc, {"type": "status", "ready": True})


def _locked_command(matches, mid, **body):
    from localdarts.server.schemas import COMMAND

    response = matches.command(mid, COMMAND.validate_python(body))
    assert response.status_code == 200, response.body


def test_buffered_old_board_lines_cannot_finalize_new_manual_visit(tmp_path):
    from test_server_support import new_match

    spawner = Spawner()
    app = _app(tmp_path, spawner)
    matches = app.state.matches
    matches._lock = lock = ObservedRLock()
    with _client(app) as client:
        mid = new_match(client)["match_id"]
        wait_for(lambda: spawner.procs, what="Worker")
        bridge, proc = app.state.live, spawner.procs[0]
        _server_ready(bridge, proc)
        binding = proc.binding()
        _server_line(bridge, proc, {"type": "board", "seq": 1, "board": "LEER", "binding": binding})
        _server_line(bridge, proc, {"type": "dart", "seq": 2, "quality": "SICHER",
                                  "segment": "T20", "x_mm": 0, "y_mm": 0, "binding": binding})
        before_lines = bridge.status()["counters"]["lines"]
        with lock:
            lock.observe = True
            proc.feed({"type": "board", "seq": 3, "board": "BELEGT", "binding": binding})
            proc.feed({"type": "board", "seq": 4, "board": "LEER", "binding": binding})
            assert lock.attempted.wait(5), "Boardzeile muss vor HTTP auf die Sperre warten"
            lock.observe = False
            _locked_command(matches, mid, type="manual_next", command_id="manual-next", visit_id="v0001")
            _locked_command(matches, mid, type="record_dart", command_id="manual-dart", visit_id="v0002",
                            segment="S5", source="MANUELL")
            before = matches.view(mid)
            events = matches._sessions[mid].events
        wait_for(lambda: bridge.status()["counters"]["lines"] == before_lines + 2,
                 what="beide gepufferten Boardzeilen verarbeitet")
        assert matches.view(mid) == before
        assert matches._sessions[mid].events == events
        assert before.current_visit_id == "v0002" and before.current_player == "Ben"
        assert bridge.status()["counters"]["stale"] == 2
        wait_for(lambda: proc.resets()[-1:] == ["v0002"], what="Reset des neuen Visits")
        assert proc.binding() > binding


def test_correction_drops_waiting_checkout_dart_and_only_binds_worker(tmp_path):
    from test_server_support import new_match

    spawner = Spawner()
    app = _app(tmp_path, spawner)
    matches = app.state.matches
    matches._lock = lock = ObservedRLock()
    with _client(app) as client:
        mid = new_match(client, players=["Anna"], start_score=301)["match_id"]
        wait_for(lambda: spawner.procs, what="Worker")
        bridge, proc = app.state.live, spawner.procs[0]
        _server_ready(bridge, proc)
        binding = proc.binding()
        _server_line(bridge, proc, {"type": "board", "seq": 1, "board": "LEER", "binding": binding})
        for seq in (2, 3, 4):
            _server_line(bridge, proc, {"type": "dart", "seq": seq, "quality": "SICHER",
                                      "segment": "T20", "x_mm": 0, "y_mm": 0, "binding": binding})
        _server_line(bridge, proc, {"type": "board", "seq": 5, "board": "BELEGT", "binding": binding})
        _server_line(bridge, proc, {"type": "board", "seq": 6, "board": "LEER", "binding": binding})
        wait_for(lambda: proc.resets()[-1:] == ["v0002"], what="Reset v0002")
        binding = proc.binding()
        for seq, segment in enumerate(["T20", "T7"], 7):
            _server_line(bridge, proc, {"type": "dart", "seq": seq, "quality": "SICHER",
                                      "segment": segment, "x_mm": 0, "y_mm": 0, "binding": binding})
        _server_line(bridge, proc, {"type": "board", "seq": 9, "board": "BELEGT", "binding": binding})
        _server_line(bridge, proc, {"type": "board", "seq": 10, "board": "LEER", "binding": binding})
        wait_for(lambda: proc.resets()[-1:] == ["v0003"], what="Reset v0003 bei Rest 40")
        binding = proc.binding()
        _server_line(bridge, proc, {"type": "dart", "seq": 11, "quality": "SICHER",
                                  "segment": "D20", "x_mm": 0, "y_mm": 0, "binding": binding})
        assert matches.view(mid).provisional_checkout is True
        resets = proc.resets()
        binding_messages = len(proc.bindings())
        before_lines = bridge.status()["counters"]["lines"]
        with lock:
            lock.observe = True
            proc.feed({"type": "dart", "seq": 12, "quality": "SICHER", "segment": "D10",
                       "x_mm": 1, "y_mm": 1, "binding": binding})
            assert lock.attempted.wait(5), "Dart muss während Checkout auf Sperre warten"
            lock.observe = False
            view = matches.view(mid)
            _locked_command(matches, mid, type="correct_dart", command_id="correction",
                            dart_id=view.darts[-1].dart_id, segment="S20", base_revision=view.revision)
            corrected = matches.view(mid)
            events = matches._sessions[mid].events
        wait_for(lambda: bridge.status()["counters"]["lines"] == before_lines + 1,
                 what="wartender Dart verworfen")
        assert matches.view(mid) == corrected and matches._sessions[mid].events == events
        assert corrected.provisional_checkout is False and corrected.scores["Anna"] == 20
        assert bridge.status()["counters"]["stale"] == 1
        assert bridge.status()["notice"] == "dart_verworfen"
        wait_for(lambda: len(proc.bindings()) > binding_messages, what="neue Bindung nach Korrektur")
        assert proc.resets() == resets  # Bekannte Darts im Worker bleiben erhalten.
        assert proc.bindings()[-1]["type"] == "bind" and proc.binding() > binding
        bridge.notify_changed(mid)  # verspätete HTTP-Benachrichtigung darf nicht erneut resetten.
        assert proc.resets() == resets
        _server_line(bridge, proc, {"type": "dart", "seq": 13, "quality": "SICHER", "segment": "D10",
                                  "x_mm": 1, "y_mm": 1, "binding": proc.binding()})
        assert matches.view(mid).provisional_checkout is True
        assert len(matches.view(mid).darts) == len(corrected.darts) + 1


@pytest.mark.parametrize("state_first", [True, False], ids=["state-before-live", "state-amid-live"])
def test_hub_live_overflow_preserves_last_state_and_coalesces_live(state_first):
    from localdarts.server.hub import Hub, Subscription

    async def scenario():
        hub = Hub()
        sub = Subscription("m1", asyncio.get_running_loop())
        other = Subscription("m2", asyncio.get_running_loop())
        hub.subscribe(sub)
        hub.subscribe(other)
        state = {"type": "state", "state": {"revision": 7, "scores": {"Anna": 441}}}
        if state_first:
            hub.publish("m1", state)
        for n in range(100):
            hub.publish("m1", {"type": "live", "live": {"reason": str(n)}})
            if not state_first and n == 50:
                hub.publish("m1", state)
        # FIFO-Barriere: Alle call_soon_threadsafe-Angebote müssen vorher laufen.
        barrier = asyncio.get_running_loop().create_future()
        asyncio.get_running_loop().call_soon(barrier.set_result, None)
        await barrier
        messages = []
        while not sub.queue.empty():
            messages.append(sub.queue.get_nowait())
        assert [m for m in messages if m["type"] == "state"] == [state]
        assert [m for m in messages if m["type"] == "live"] == [{"type": "live", "live": {"reason": "99"}}]
        assert other.queue.empty()
        hub.unsubscribe(sub)
        hub.unsubscribe(other)

    asyncio.run(scenario())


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


@pytest.mark.parametrize("bind_first", [False, True])
def test_live_calibration_is_persisted_at_binding_and_exported(tmp_path, bind_first):
    from test_server_support import get_state, new_match, wait_for_export

    spawner = Spawner()
    identity = {"dir": "2026-11-06_abend", "sha256": "a" * 64}
    status = {**identity, "created_at": "2026-11-06T17:49:33Z", "cameras": {"S15": {"cv_rms_mm": 0.7}}}
    with _client(_app(tmp_path, spawner)) as client:
        wait_for(lambda: spawner.procs)
        proc = spawner.procs[0]
        proc.feed({"type": "hello", "protocol": 1, "worker": "t"})
        if bind_first:
            state = new_match(client)
        message = {"type": "status", "ready": False, "reason": "", "calibration": status}
        proc.feed(message)
        wait_for(lambda: client.get("/api/live").json()["calibration"] == status)
        if not bind_first:
            state = new_match(client)
        mid = state["match_id"]
        path = f"/api/matches/{mid}/report"
        wait_for(lambda: client.get(path).json().get("calibration") == identity)
        proc.feed({**message, "ready": True})
        wait_for(lambda: client.get("/api/live").json()["ready"])
        report = client.get(path).json()
        assert [e["data"]["calibration"] for e in report["events"] if e["type"] == "CALIBRATION_BOUND"] == [identity]
        assert get_state(client, mid) == state
        wait_for_export(client, mid, "report")
        assert json.loads((tmp_path / "reports" / f"{mid}.json").read_text(encoding="utf-8")) == report

    with _client(_app(tmp_path, spawner, worker=None)) as client:
        assert client.get(path).json()["calibration"] == identity
        assert get_state(client, mid) == state


def test_bad_calibration_survives_stale_worker_binding_and_manual_play_remains_possible(tmp_path):
    from test_server_support import dart, new_match, ok

    spawner = Spawner()
    reason = "Kalibrierung nicht verwendbar: active.json: SHA256 stimmt nicht"
    with _client(_app(tmp_path, spawner)) as client:
        wait_for(lambda: spawner.procs)
        proc = spawner.procs[0]
        first = new_match(client)
        first_binding = proc.binding()
        second = new_match(client, replace_match_ids=[first["match_id"]])
        changed_binding(proc, second["match_id"], first_binding)
        proc.feed({"type": "status", "binding": 0, "ready": False, "reason": reason,
                   "calibration": {"error": reason}})
        wait_for(lambda: client.get("/api/live").json()["reason"] == reason)
        third = new_match(client, replace_match_ids=[second["match_id"]])
        blocked = client.get("/api/live").json()
        assert blocked["ready"] is False and blocked["reason"] == reason
        assert blocked["calibration"] == {"error": reason}
        assert ok(dart(client, third["match_id"], "T20"))["scores"]["Anna"] == 441
        for state in (first, second, third):
            mid = state["match_id"]
            report = client.get(f"/api/matches/{mid}/report").json()
            assert "calibration" not in report
            assert not any(e["type"] == "CALIBRATION_BOUND" for e in report["events"])


def test_live_darts_reach_the_match_over_the_bridge(tmp_path):
    from test_server_support import dart, get_state, new_match, ok

    spawner = Spawner()
    with _client(_app(tmp_path, spawner)) as client:
        wait_for(lambda: spawner.procs, what="Worker")
        mid = new_match(client)["match_id"]
        proc = spawner.procs[0]
        proc.feed({"type": "hello", "protocol": 1, "worker": "t"})
        proc.feed({"type": "status", "ready": True, "reason": "", "cameras": {}, "calibration": "ok"})
        binding = proc.binding()
        proc.feed({"type": "board", "seq": 1, "board": "LEER", "evidence": "t", "binding": binding})
        proc.feed({"type": "dart", "seq": 2, "quality": "SICHER", "segment": "T20", "x_mm": 1.0,
                   "y_mm": 2.0, "spread_mm": 1, "wire_distance_mm": 1, "cameras": ["a"], "binding": binding})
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
        r = command(client, mid, "manual_next", command_id="live:boot:1:5", visit_id=vid)
        assert r.status_code == 422
        r = command(client, mid, "record_dart", visit_id=vid, segment="T20", source="AUTOMATISCH")
        assert r.status_code == 422
        assert get_state(client, mid)["darts"] == []
