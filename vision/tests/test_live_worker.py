"""PK-08b: Live-Worker `python -m localdarts_vision.live` (docs/schnittstellen/PK-08-live.md).

Keine Hardware: Der Worker läuft in-process über `live.main(argv, stdin=, stdout=, stderr=, source_factory=,
clock=, sleep=)`. Die Bildquelle ersetzt Rig und Identitätsprüfung und liefert Bildsätze nach Kamera-ID.
Angenommene Quelle (siehe Bericht, Vertragslücke): `start()`, `stop()`, `frames() -> dict[str, ndarray] | None`
(blockiert bis zum nächsten Bildsatz; None = Satz unvollständig), `status() -> {Name: {"status", "fps"}}`.
`source_factory(devices)` bekommt die Geräteliste. Die Zeit der Erkennung kommt aus `clock()`, das direkt nach
`frames()` gelesen wird. Der Automat ist die echte `DetectionMachine` (Sim-Bilder); `live.DetectionMachine` und
`live.compensate` müssen Modulattribute sein, damit Tests sie beobachten können.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import queue
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from localdarts_vision.calibration import CalibrationError, SessionCalibration, load_calibrations
from localdarts_vision.detection import DartDetected, DartQuality, DetectionMachine, FusedDart
from machine_helpers import CAMERAS, DT, EMPTY, S3, S6, S20, Dart, Scene, make_calibrations, render_all

TIMEOUT = 40.0
SEED = 3
SETTLE_WAIT = 0.6   # Ruhe plus Auswertung je Dart (MachineConfig-Standard settle_s = 0.3)
EMPTY_WAIT = 1.6    # Leerbestätigung (empty_confirm_s = 1.0) plus Reserve
CAM_OK = {cid: {"status": "OK", "fps": 30.0} for cid in CAMERAS}


# --------------------------------------------------------------------------- Attrappen

class PipeIn:
    """Textstrom wie ein Pipe-Ende: `readline` blockiert bis zu einer vollständigen Zeile oder EOF."""

    def __init__(self) -> None:
        self._buffer = ""
        self._closed = False
        self._cond = threading.Condition()

    def feed(self, text: str) -> None:
        with self._cond:
            self._buffer += text
            self._cond.notify_all()

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def readline(self, *_size) -> str:
        with self._cond:
            while "\n" not in self._buffer and not self._closed:
                self._cond.wait(0.05)
            if "\n" in self._buffer:
                line, _, self._buffer = self._buffer.partition("\n")
                return line + "\n"
            rest, self._buffer = self._buffer, ""
            return rest  # EOF: Rest ohne Zeilenende oder ""

    def __iter__(self):
        while line := self.readline():
            yield line

    def read(self, *_size) -> str:
        return "".join(self)


class PipeOut:
    """Sammelt vollständige Zeilen. Ein `flush` mit angefangener Zeile wird als Verstoß gezählt."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._partial = ""
        self.lines: list[str] = []
        self.partial_flushes = 0
        self.flushes = 0
        self.encoding = "utf-8"

    def write(self, text) -> int:
        assert isinstance(text, str)
        with self._lock:
            self._partial += text
            while "\n" in self._partial:
                line, _, self._partial = self._partial.partition("\n")
                self.lines.append(line)
        return len(text)

    def flush(self) -> None:
        with self._lock:
            self.flushes += 1
            if self._partial:
                self.partial_flushes += 1

    @property
    def partial(self) -> str:
        with self._lock:
            return self._partial

    def snapshot(self) -> list[str]:
        with self._lock:
            return list(self.lines)


def _strict(text: str) -> dict:
    def refuse(name):  # NaN/Infinity sind kein JSON
        raise ValueError(name)

    value = json.loads(text, parse_constant=refuse)
    assert isinstance(value, dict) and isinstance(value.get("type"), str), text
    return value


class FakeSource:
    """Bildquelle: Der Test legt Bildsätze mit Zeit ein; `frames()` blockiert, solange nichts da ist."""

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._stopped = threading.Event()
        self.started = False
        self.stopped = False
        self.devices = None
        self.at = 0.0
        self.blocked = False
        self.camera_status = {cid: dict(info) for cid, info in CAM_OK.items()}
        self.raise_next: Exception | None = None
        self.taken: list[dict | None] = []
        self.hold_next: tuple[threading.Event, threading.Event] | None = None

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True
        self._stopped.set()

    def status(self) -> dict:
        return {cid: dict(info) for cid, info in self.camera_status.items()}

    def clock(self) -> float:
        return self.at

    def push(self, at: float, frames) -> None:
        self._queue.put((at, frames))

    def fail_next(self, exc: Exception) -> None:
        self._queue.put(exc)

    def frames(self):
        self.blocked = True
        try:
            while True:
                if self._stopped.is_set():
                    return None
                try:
                    item = self._queue.get(timeout=0.02)
                except queue.Empty:
                    continue
                if isinstance(item, Exception):
                    raise item
                self.at, frames = item
                self.taken.append(frames)
                gate, self.hold_next = self.hold_next, None
                if gate is not None:  # Bildsatz ist gelesen, aber noch nicht beim Worker angekommen
                    gate[0].set()
                    gate[1].wait(10)
                return frames
        finally:
            self.blocked = False

    def idle(self) -> bool:
        return self._queue.empty() and self.blocked


class SpyMachine(DetectionMachine):
    """Echte Maschine; zählt Aufrufe, kann Ereignisse einschleusen und Darts zurückhalten."""

    instances: list[SpyMachine] = []
    inject: list = []
    hold_dart: tuple[threading.Event, threading.Event] | None = None

    def __init__(self, calibrations, *args, **kwargs) -> None:
        super().__init__(calibrations, *args, **kwargs)
        self.received = calibrations
        self.reset_calls = 0
        self.feeds = 0
        SpyMachine.instances.append(self)

    def reset_visit(self) -> None:
        self.reset_calls += 1
        super().reset_visit()

    def feed(self, frames, at):
        self.feeds += 1
        events = super().feed(frames, at)
        if SpyMachine.inject:
            events = [*events, *SpyMachine.inject]
            SpyMachine.inject = []
        gate = SpyMachine.hold_dart
        if gate is not None and any(isinstance(e, DartDetected) for e in events):
            entered, release = gate
            entered.set()
            release.wait(10)
        return events


def stub_compensate(*args, **kwargs):
    base = args[0]
    return SessionCalibration(base, base.homography, np.eye(3), 0.0)


# --------------------------------------------------------------------------- Fixtures

@pytest.fixture(scope="module")
def calibration_dir(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("kalibrierung")
    for cid, calibration in make_calibrations().items():
        folder = root / cid
        folder.mkdir()
        data = {
            "camera_id": cid, "points": {"bull": [640.0, 360.0]}, "homography": calibration.homography.tolist(),
            "image_size": list(calibration.image_size), "undistorted": False, "lens_created_at": None,
            "rms_px": 1.0, "created_at": "2026-11-05T00:00:00+00:00",
        }
        (folder / "board.json").write_text(json.dumps(data), encoding="utf-8")
        ok, png = cv2.imencode(".png", render_all(EMPTY, SEED, 0)[cid])
        assert ok
        (folder / "board_reference.png").write_bytes(png.tobytes())
    return root


def tree_state(root: Path) -> dict:
    return {str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(root.rglob("*"))}


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """Kein Zugriff auf produktive Daten: Arbeitsverzeichnis, Daten- und Home-Verzeichnis liegen im Temp."""
    cwd, data = tmp_path / "cwd", tmp_path / "daten"
    cwd.mkdir()
    data.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setenv("LOCALDARTS_DATA_DIR", str(data))
    monkeypatch.setenv("USERPROFILE", str(data))
    monkeypatch.setenv("HOME", str(data))
    SpyMachine.instances = []
    SpyMachine.inject = []
    SpyMachine.hold_dart = None
    yield
    SpyMachine.hold_dart = None


def preconfirmed_worker_class(live):
    """P1.2a: Nach `_arm` gilt die Leer-Referenz als unbestätigt (nur Hinweis `leerbild_bestaetigen`).

    Die Bestandstests prüfen Darts, Board-Zeilen, Bindung und Ausfälle im Betrieb NACH der Bestätigung. Diese
    Testattrappe setzt den bestätigten Zustand direkt nach `_arm`, statt jedes Mal die echte Bestätigung über
    `reference_recapture` (Capture-Archiv, Kamera-Metadaten, Einregelzeit) durchzuspielen. Den echten Weg zur
    Bestätigung prüft test_p12a_confirmed_reference.py (`confirmed=False`).
    """
    class PreconfirmedWorker(live._Worker):
        def _arm(self, frames, at):
            super()._arm(frames, at)
            if self._machine is not None:
                self._reference_confirmed = True

    return PreconfirmedWorker


class Worker:
    def __init__(self, monkeypatch, calibration_dir, *, compensate=stub_compensate, extra_args=(),
                 real_sleep=False, confirmed=True, auto_reference=False) -> None:
        from localdarts_vision import live

        if compensate is not None:
            monkeypatch.setattr(live, "compensate", compensate)
        monkeypatch.setattr(live, "DetectionMachine", SpyMachine)
        if confirmed:
            monkeypatch.setattr(live, "_Worker", preconfirmed_worker_class(live))
        self.live = live
        self.source = FakeSource()
        self.stdin, self.out, self.err = PipeIn(), PipeOut(), io.StringIO()
        # K1 (E-136): Bestandstests prüfen den manuellen Bestätigungsweg (E-63) bzw. den Betrieb danach; die
        # automatische Leerbildübernahme prüft test_k1_auto_reference.py (`auto_reference=True`).
        manual = [] if auto_reference else ["--manual-reference"]
        self.argv = ["--calibration-dir", str(calibration_dir), *extra_args, *manual]
        self.code = None
        self.error: BaseException | None = None
        self.index = 0
        self.real_sleep = real_sleep
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _factory(self, devices):
        self.source.devices = list(devices)
        return self.source

    def _run(self) -> None:
        try:
            extra = {} if self.real_sleep else {"sleep": lambda _s: None}  # sonst: Standard-Taktpause
            self.code = self.live.main(self.argv, stdin=self.stdin, stdout=self.out, stderr=self.err,
                                       source_factory=self._factory, clock=self.source.clock, **extra)
        except BaseException as exc:  # noqa: BLE001 - der Test muss jeden Absturz sehen
            self.error = exc

    def start(self) -> Worker:
        self.thread.start()
        return self

    # --- Bildfolgen (Zeit läuft nur über die Bildnummer, wie in den Automatentests)
    def show(self, scene: Scene, seconds: float, *, none: bool = False) -> None:
        for _ in range(round(seconds / DT)):
            self.source.push(self.index * DT, None if none else render_all(scene, SEED, self.index))
            self.index += 1

    def arm(self) -> None:
        """Startbild für Kompensation und Leer-Referenz, danach eingeschwungene Leerphase."""
        self.show(EMPTY, DT)
        self.show(EMPTY, EMPTY_WAIT)
        self.settle()

    def idle(self, seconds: float, scene: Scene = EMPTY, step: float = 0.5) -> None:
        """Ruhige Bildsätze im Abstand `step` (unter max_frame_gap_s), einmal gerendert: schnelle Vorlaufzeit,
        z. B. für die Einregelzeit vor einer Leerbild-Bestätigung (P1.2a)."""
        frames = render_all(scene, SEED, self.index)
        jump = round(step / DT)
        for _ in range(math.ceil(seconds / step)):
            self.source.push(self.index * DT, {cid: image.copy() for cid, image in frames.items()})
            self.index += jump

    def settle(self) -> None:
        wait_until(lambda: self.source.idle(), "Quelle leer gelesen")

    # --- Nachrichten
    def send(self, **message) -> None:
        self.stdin.feed(json.dumps(message) + "\n")

    def messages(self, kind: str | None = None) -> list[dict]:
        parsed = [_strict(line) for line in self.out.snapshot()]
        return [m for m in parsed if kind is None or m["type"] == kind]

    def wait_for(self, predicate, what: str):
        return wait_until(lambda: predicate(self.messages()), what)

    def wait_ready(self) -> None:
        self.wait_for(lambda ms: any(m["type"] == "status" and m["ready"] is True for m in ms), "status ready=true")

    def bind(self, binding: int, visit: str = "v1") -> None:
        self.send(type="reset_visit", visit_id=visit, binding=binding)
        wait_until(lambda: SpyMachine.instances and SpyMachine.instances[-1].reset_calls >= 1,
                   "reset_visit angewendet")

    def finish(self) -> None:
        self.stdin.close()
        self.thread.join(TIMEOUT)
        assert not self.thread.is_alive(), "Worker endet nicht nach stdin-EOF"
        assert self.error is None, repr(self.error)

    def close(self) -> None:
        self.source.stop()
        self.stdin.close()
        self.thread.join(5)


def wait_until(condition, what: str, timeout: float = TIMEOUT):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = condition()
        if result:
            return result
        time.sleep(0.01)
    raise AssertionError(f"Zeitüberschreitung: {what}")


@pytest.fixture
def make_worker(monkeypatch, calibration_dir):
    workers: list[Worker] = []

    def factory(**kwargs) -> Worker:
        worker = Worker(monkeypatch, kwargs.pop("calibration_dir", calibration_dir), **kwargs)
        workers.append(worker)
        return worker.start()

    yield factory
    for worker in workers:
        worker.close()
        # Release consumed frames even if the stopped worker is still referenced.
        worker.source.taken.clear()


@pytest.fixture
def completed_object_veto(monkeypatch):
    """Isolate the older recapture and archive checks from the new image classifier and its scheduling."""
    from concurrent.futures import Future

    from localdarts_vision import live
    from localdarts_vision.detection.object_veto import CameraVeto, ObjectVetoResult

    blocked = set()

    def completed(subject, frames):
        future = Future()
        future.set_result(ObjectVetoResult("veto" if blocked else "ok", {
            cid: CameraVeto(cid, cid in blocked, "objekt_im_board" if cid in blocked else "ok")
            for cid in subject._calibrations
        }))
        return future

    monkeypatch.setattr(live._Worker, "_start_object_veto", completed)
    return blocked


@pytest.fixture
def armed(make_worker):
    """Bereiter Worker mit Bindung 1."""
    worker = make_worker()
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    # Marke wird vor frames() gelesen: erst nach mindestens einem Leerlauf-Bildsatz unter der neuen Marke
    # darf ein Dart einer Einspeisung gelten (ein schon unterwegs befindlicher Bildsatz wird verworfen).
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    # P1.2a: Die Erstbindungsausnahme entfällt. Eine bestätigte, ungestörte Leer-Referenz wird unter jeder neuen
    # Marke als LEER gemeldet, auch unter der ersten (früher unterdrückt; Startsperre 19:06).
    leer = wait_until(lambda: [m for m in worker.messages("board") if m["board"] == "LEER"], "LEER unter Marke 1")
    assert [(m["seq"], m["binding"], m["evidence"]) for m in leer] == [(1, 1, "referenz_bestaetigt")]
    return worker


def darts(worker: Worker) -> list[dict]:
    return worker.messages("dart")


# --------------------------------------------------------------------------- Protokollformat

def test_first_line_is_hello_and_stdout_is_pure_protocol(make_worker) -> None:
    worker = make_worker()
    worker.arm()
    worker.wait_ready()
    worker.show(Scene((S20,)), SETTLE_WAIT)
    worker.wait_for(lambda ms: any(m["type"] == "dart" for m in ms), "ein Dart")
    first = worker.messages()[0]
    assert first["type"] == "hello" and first["protocol"] == 1
    assert isinstance(first["worker"], str) and first["worker"]
    worker.finish()
    for line in worker.out.snapshot():
        assert line == line.strip() and _strict(line)
    assert worker.out.partial == "" and worker.out.partial_flushes == 0
    assert worker.out.flushes >= len(worker.out.snapshot())  # jede Meldung wird sofort ausgeliefert


def test_default_devices_are_all_three_and_source_is_started(make_worker) -> None:
    worker = make_worker()
    worker.arm()
    worker.wait_ready()
    assert worker.source.devices == [0, 1, 2] and worker.source.started
    worker.finish()


def test_ready_status_reports_cameras_and_calibration(make_worker) -> None:
    worker = make_worker()
    worker.arm()
    worker.wait_ready()
    status = [m for m in worker.messages("status") if m["ready"] is True][-1]
    assert status["cameras"] == CAM_OK
    assert isinstance(status["reason"], str)
    assert status["calibration"]["cameras"] == {cid: {"rms_px": 1.0} for cid in CAMERAS}
    worker.finish()


# --------------------------------------------------------------------------- dart

def test_sure_dart_carries_binding_and_measurements(armed) -> None:
    armed.show(Scene((S20,)), SETTLE_WAIT)
    found = wait_until(lambda: darts(armed), "Dart gemeldet")
    assert len(found) == 1
    dart = found[0]
    assert dart["seq"] == 2 and dart["binding"] == 1  # P1.2a: seq 1 ist das LEER der ersten Marke (armed)
    assert dart["quality"] == "SICHER" and dart["segment"] == "S20"
    assert abs(dart["x_mm"] - S20.x) <= 10.0 and abs(dart["y_mm"] - S20.y) <= 10.0
    assert isinstance(dart["spread_mm"], (int, float)) and isinstance(dart["wire_distance_mm"], (int, float))
    assert dart["cameras"] == sorted(dart["cameras"]) and set(dart["cameras"]) <= set(CAMERAS)
    assert len(dart["cameras"]) >= 2
    armed.finish()


@pytest.mark.parametrize(("has_directory", "context", "saved"), [
    (True, {"captures": False}, False),
    (True, {"captures": True}, True),
    (True, {}, True),
    (False, {"captures": True}, False),
])
def test_diagnostic_capture_depends_on_bind_and_directory(make_worker, tmp_path, has_directory, context, saved):
    output = tmp_path / "captures"
    worker = make_worker(extra_args=["--test-data-dir", str(output)] if has_directory else [])
    worker.arm()
    worker.wait_ready()
    worker.send(type="reset_visit", visit_id="v1", binding=1, context=context)
    wait_until(lambda: SpyMachine.instances[-1].reset_calls == 1, "Bindung angewendet")
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    worker.show(Scene((S20,)), SETTLE_WAIT)
    message = wait_until(lambda: darts(worker), "Dart gemeldet")[0]
    worker.finish()
    assert message["binding"] == 1 and message["segment"] == "S20"
    assert ("capture_ref" in message) is saved
    captures = list(output.glob("*/*/capture.json"))
    if saved:
        ref = message["capture_ref"]
        assert captures == [output / ref["run_id"] / ref["capture_id"] / "capture.json"]
    else:
        assert not captures


@pytest.mark.parametrize(("event_offset", "clock_offset", "expected"), [
    (0, .25, True),
    (-.25, .25, False),
    (0, -.25, False),
], ids=["gleiche-uhr", "abweichende-bildzeit", "uhrruecksprung"])
def test_capture_records_utc_of_evaluated_image_set(make_worker, tmp_path, monkeypatch,
                                                   event_offset, clock_offset, expected):
    from localdarts_vision import live_capture

    output = tmp_path / "captures"
    worker = make_worker(extra_args=["--test-data-dir", str(output)])
    utc_origin = datetime(2026, 12, 2, 19, tzinfo=timezone.utc)
    monkeypatch.setattr(live_capture, "utc_now", lambda: utc_origin + timedelta(seconds=worker.source.at))
    original_feed = SpyMachine.feed
    evaluated = []

    def feed(machine, frames, at):
        events = original_feed(machine, frames, at)
        if any(isinstance(event, DartDetected) for event in events):
            evaluated.append(at)
            worker.source.at = at + clock_offset
            return [replace(event, at=at + event_offset) if isinstance(event, DartDetected) else event
                    for event in events]
        return events

    monkeypatch.setattr(SpyMachine, "feed", feed)
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    worker.show(Scene((S20,)), SETTLE_WAIT)
    message = wait_until(lambda: darts(worker), "Dart mit Capture gemeldet")[0]
    worker.finish()

    ref = message["capture_ref"]
    path = output / ref["run_id"] / ref["capture_id"] / "capture.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert len(evaluated) == 1
    assert manifest["after_at"] == evaluated[0] + event_offset
    assert "after_at_utc" not in message and "after_at_utc" not in ref
    assert ("after_at_utc" in manifest) is expected
    if expected:
        image_utc = datetime.fromisoformat(manifest["after_at_utc"])
        captured_utc = datetime.fromisoformat(manifest["captured_at"])
        assert image_utc == utc_origin + timedelta(seconds=evaluated[0])
        assert captured_utc - image_utc == timedelta(seconds=clock_offset)


def test_diagnostic_capture_changes_only_with_a_new_binding(make_worker, tmp_path):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "captures")])
    worker.arm()
    worker.wait_ready()
    found = []
    scene = EMPTY
    for binding, enabled, added in [(1, False, S20), (2, True, S6)]:
        worker.send(type="reset_visit", visit_id=f"v{binding}", binding=binding, context={"captures": enabled})
        wait_until(lambda: SpyMachine.instances[-1].reset_calls == binding, "Bindung angewendet")
        worker.show(scene, 0.6)
        worker.settle()
        scene = Scene((*scene.darts, added))
        worker.show(scene, SETTLE_WAIT)
        found = wait_until(lambda: len(darts(worker)) == binding and darts(worker), "Dart gemeldet")
        assert found[-1]["binding"] == binding
    worker.finish()
    assert ["capture_ref" in dart for dart in found] == [False, True]


def test_capture_flag_enables_following_frames_without_resetting_the_visit(make_worker, tmp_path):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "captures")])
    worker.arm()
    worker.wait_ready()
    worker.send(type="reset_visit", visit_id="v1", binding=1, context={"captures": False})
    wait_until(lambda: SpyMachine.instances[-1].reset_calls == 1, "Bindung angewendet")
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    worker.show(Scene((S20,)), SETTLE_WAIT)
    first = wait_until(lambda: darts(worker), "Dart vor Capture-Flag")[0]
    assert "capture_ref" not in first

    worker.send(type="captures", enabled=True)
    # Eine abgelehnte Referenzanfrage bestätigt die Abarbeitung der vorherigen Steuernachricht.
    worker.send(type="reference_recapture", binding=1, request_id="barrier", confirmed=False)
    worker.wait_for(lambda ms: any(m.get("request_id") == "barrier" and m["state"] == "failed"
                                   for m in ms), "Steuernachrichten verarbeitet")
    worker.show(Scene((S20,)), 2 * DT)
    worker.settle()
    worker.show(Scene((S20, S6)), SETTLE_WAIT)
    second = wait_until(lambda: len(darts(worker)) == 2 and darts(worker)[-1], "Dart nach Capture-Flag")
    assert first["binding"] == second["binding"] == second["capture_ref"]["binding"] == 1
    assert [first["segment"], second["segment"]] == ["S20", "S6"]
    assert SpyMachine.instances[-1].reset_calls == 1
    worker.finish()


def test_unsure_dart_is_reported_as_unsicher(armed) -> None:
    armed.show(Scene((S20,)), SETTLE_WAIT)
    armed.show(Scene((S20, Dart(3.0, 130.0))), SETTLE_WAIT)
    found = wait_until(lambda: len(darts(armed)) >= 2 and darts(armed), "zwei Darts")
    assert [d["quality"] for d in found] == ["SICHER", "UNSICHER"]
    assert [d["seq"] for d in found] == [2, 3]  # P1.2a: seq 1 ist das LEER der ersten Marke (armed)
    armed.finish()


def test_no_hit_has_null_segment_and_valid_json(armed) -> None:
    miss = FusedDart(DartQuality.KEIN_TREFFER, None, None, None, (), None, None, (), "kein_dart")
    SpyMachine.inject = [DartDetected(0.0, miss)]
    armed.show(EMPTY, 2 * DT)
    found = wait_until(lambda: darts(armed), "KEIN_TREFFER gemeldet")
    assert found[0]["quality"] == "KEIN_TREFFER" and found[0]["segment"] is None
    assert found[0]["x_mm"] is None or np.isfinite(found[0]["x_mm"])  # strikt geparst: kein NaN
    armed.finish()


def test_seq_is_shared_by_dart_and_board_and_strictly_rising(armed) -> None:
    before = len(armed.messages())  # P1.2a: seq 1 ist das LEER der ersten Marke aus `armed`
    armed.show(Scene((S20,)), SETTLE_WAIT)
    armed.show(Scene((S20, S6)), SETTLE_WAIT)
    armed.show(Scene((S20, S6), hand=True), 0.8)
    armed.show(EMPTY, 4.0)
    messages = wait_until(
        lambda: (ms := [m for m in armed.messages()[before:] if m["type"] in ("dart", "board")])
        and any(m["type"] == "board" and m["board"] == "LEER" for m in ms) and ms,
        "Leer erkannt")
    armed.settle()
    messages = [m for m in armed.messages() if m["type"] in ("dart", "board")]
    assert [m["seq"] for m in messages] == list(range(1, len(messages) + 1))
    assert [m["type"] for m in messages[1:3]] == ["dart", "dart"]
    assert messages[-1]["type"] == "board" and messages[-1]["board"] == "LEER"
    armed.finish()


# --------------------------------------------------------------------------- board

def test_board_line_after_removal_carries_binding_and_evidence(armed) -> None:
    before = len(armed.messages())  # P1.2a: nur das Entnahme-LEER, nicht das LEER der ersten Marke aus `armed`
    armed.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: darts(armed), "Dart")
    armed.show(Scene((S20,), hand=True), 0.8)
    armed.show(EMPTY, 4.0)
    empty = wait_until(lambda: [m for m in armed.messages()[before:] if m["type"] == "board"
                                and m["board"] == "LEER"], "LEER")
    armed.settle()
    empty = [m for m in armed.messages()[before:] if m["type"] == "board" and m["board"] == "LEER"]
    assert len(empty) == 1 and empty[0]["binding"] == 1
    assert empty[0]["seq"] > darts(armed)[0]["seq"]  # Entnahme-LEER nach dem Dart, nicht seq 1 aus `armed`
    assert isinstance(empty[0]["evidence"], str) and isinstance(empty[0]["seq"], int)
    assert {m["board"] for m in armed.messages("board")} <= {"LEER", "BELEGT", "TEILENTNAHME", "UNBEKANNT"}
    armed.finish()


# --------------------------------------------------------------------------- Kameraausfall

def test_missing_frames_give_not_ready_unknown_board_and_no_dart(armed) -> None:
    armed.source.camera_status["S16"] = {"status": "AUSGEFALLEN", "fps": 0.0}
    armed.show(EMPTY, 2.0, none=True)
    status = wait_until(lambda: [m for m in armed.messages("status") if m["ready"] is False], "ready=false")
    assert status[-1]["reason"] and status[-1]["cameras"]["S16"]["status"] == "AUSGEFALLEN"
    # P1.2a: seq 1 ist das LEER der ersten Marke (armed); geprüft wird alles ab dem Ausfall.
    board = wait_until(lambda: [m for m in armed.messages("board") if m["seq"] > 1], "Board gemeldet")
    assert all(m["board"] == "UNBEKANNT" for m in board)
    assert darts(armed) == []
    armed.finish()


def test_source_exception_gives_error_and_not_ready_but_process_lives(armed) -> None:
    armed.source.fail_next(OSError("Kamera weg"))
    err = wait_until(lambda: armed.messages("error"), "error-Zeile")
    assert isinstance(err[0]["code"], str) and err[0]["code"] and isinstance(err[0]["message"], str)
    wait_until(lambda: armed.messages("status")[-1]["ready"] is False, "ready=false nach Fehler")
    assert armed.thread.is_alive() and darts(armed) == []
    armed.finish()


# --------------------------------------------------------------------------- Ende

def test_stdin_eof_ends_cleanly_without_rest(armed) -> None:
    armed.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: darts(armed), "Dart")
    before = len(armed.out.snapshot())
    armed.stdin.close()
    armed.thread.join(TIMEOUT)
    assert not armed.thread.is_alive() and armed.error is None and armed.code == 0
    assert armed.source.stopped
    after = [_strict(line) for line in armed.out.snapshot()[before:]]
    assert [m for m in after if m["type"] in ("dart", "board")] == []
    assert armed.out.partial == ""


def test_stdin_eof_with_unterminated_last_line_ends_cleanly(armed) -> None:
    armed.stdin.feed('{"type":"reset_visit","visit_id":"v9","bin')
    armed.finish()
    assert armed.code == 0 and armed.source.stopped
    assert SpyMachine.instances[-1].reset_calls == 1  # nur die Bindung aus dem Aufbau, nichts vom Rest


def test_stop_message_ends_cleanly_and_releases_source(armed) -> None:
    armed.send(type="stop")
    armed.thread.join(TIMEOUT)
    assert not armed.thread.is_alive() and armed.error is None and armed.code == 0
    assert armed.source.stopped and armed.out.partial == ""


def test_module_help_runs_as_script() -> None:
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-m", "localdarts_vision.live", "--help"], capture_output=True,
                          text=True, timeout=60, env={**__import__("os").environ, "PYTHONPATH": str(root / "src")})
    assert done.returncode == 0 and "--calibration-dir" in done.stdout


# --------------------------------------------------------------------------- Eingabe

def test_commands_split_across_chunks_and_packed_in_one_chunk(make_worker) -> None:
    worker = make_worker()
    worker.arm()
    worker.wait_ready()
    line = json.dumps({"type": "reset_visit", "visit_id": "a", "binding": 4}) + "\n"
    worker.stdin.feed(line[:7])
    time.sleep(0.1)
    assert SpyMachine.instances[-1].reset_calls == 0  # unvollständige Zeile wirkt nie
    worker.stdin.feed(line[7:] + json.dumps({"type": "bind", "binding": 5}) + "\n")
    wait_until(lambda: SpyMachine.instances[-1].reset_calls == 1, "zerstückelte Zeile angewendet")
    worker.show(Scene((S20,)), SETTLE_WAIT)
    assert wait_until(lambda: darts(worker), "Dart")[0]["binding"] == 5  # bind folgt dem reset_visit
    assert SpyMachine.instances[-1].reset_calls == 1
    worker.finish()


@pytest.mark.parametrize("junk", [
    "kein json\n", "[1, 2]\n", "42\n", "\n", '{"no": "type"}\n', '{"type": 7}\n', '{"type": "unbekannt_xyz"}\n',
    '{"type": "reset_visit", "visit_id": "x"}\n',                    # ohne binding
    '{"type": "reset_visit", "visit_id": "x", "binding": "7"}\n',    # binding kein int
    '{"type": "reset_visit", "visit_id": "x", "binding": true}\n',   # bool ist kein int
    '{"type": "bind"}\n', '{"type": "bind", "binding": 1.5}\n',
])
def test_invalid_line_changes_nothing_and_does_not_crash(armed, junk) -> None:
    armed.stdin.feed(junk)
    armed.show(Scene((S20,)), SETTLE_WAIT)
    found = wait_until(lambda: darts(armed), "Dart trotz ungültiger Zeile")
    assert armed.thread.is_alive() and armed.error is None
    assert found[0]["binding"] == 1 and SpyMachine.instances[-1].reset_calls == 1
    armed.finish()


# --------------------------------------------------------------------------- Rebinding

def test_reset_visit_applies_to_machine_and_new_binding_labels_following_lines(armed) -> None:
    armed.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: darts(armed), "erster Dart")
    armed.settle()
    armed.send(type="reset_visit", visit_id="v2", binding=2)
    wait_until(lambda: SpyMachine.instances[-1].reset_calls == 2, "zweiter reset_visit")
    armed.show(Scene((S20,)), 0.6)  # Ruhe, damit die Basis neu gesetzt wird
    armed.show(Scene((S20, S6)), SETTLE_WAIT)
    found = wait_until(lambda: len(darts(armed)) >= 2 and darts(armed), "zweiter Dart")
    assert [d["binding"] for d in found] == [1, 2]
    assert [d["segment"] for d in found] == ["S20", "S6"]
    armed.finish()


def test_bind_changes_only_the_mark_not_the_machine(armed) -> None:
    armed.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: darts(armed), "erster Dart")
    armed.send(type="bind", binding=3)
    armed.show(Scene((S20,)), 2 * DT)   # Marke erst verarbeiten: ein Dart aus laufendem Bildsatz wird sonst verworfen
    armed.settle()
    armed.show(Scene((S20, S6)), SETTLE_WAIT)
    found = wait_until(lambda: len(darts(armed)) >= 2 and darts(armed), "zweiter Dart")
    assert SpyMachine.instances[-1].reset_calls == 1
    assert [d["binding"] for d in found] == [1, 3]
    assert [d["segment"] for d in found] == ["S20", "S6"]  # der bekannte Dart wurde nicht erneut gemeldet
    armed.finish()


def test_no_dart_under_the_old_binding_after_rebinding(armed) -> None:
    """Ein beim Eintreffen von `reset_visit` gerade fertiger Dart darf nie mit der neuen Bindung erscheinen."""
    entered, release = threading.Event(), threading.Event()
    SpyMachine.hold_dart = (entered, release)
    armed.show(Scene((S20,)), SETTLE_WAIT)
    assert entered.wait(TIMEOUT), "Maschine hat den Dart nie geliefert"
    armed.send(type="reset_visit", visit_id="v2", binding=2)
    time.sleep(0.3)
    release.set()
    SpyMachine.hold_dart = None
    armed.settle()
    time.sleep(0.2)
    assert all(d["binding"] != 2 for d in darts(armed))  # entweder verworfen oder mit Bindung 1
    armed.finish()


def test_binding_never_decreases_across_lines(armed, monkeypatch) -> None:
    applied = []
    original = armed.live._Worker._rebind

    def rebind(subject, binding, **kwargs):
        result = original(subject, binding, **kwargs)
        if subject._source is armed.source:
            applied.append(binding)
        return result

    monkeypatch.setattr(armed.live._Worker, "_rebind", rebind)
    armed.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: darts(armed), "Dart")
    armed.send(type="bind", binding=2)
    wait_until(lambda: 2 in applied, "Bindung 2 angewendet")
    armed.show(Scene((S20, S6)), SETTLE_WAIT)
    armed.send(type="bind", binding=3)
    wait_until(lambda: 3 in applied, "Bindung 3 vor neuer Bildphase angewendet")
    armed.show(Scene((S20, S6), hand=True), 0.8)
    armed.show(EMPTY, 4.0)
    wait_until(lambda: any(m["board"] == "LEER" and m["binding"] == 3
                           for m in armed.messages("board")), "LEER unter letzter Bindung")
    bindings = [m["binding"] for m in armed.messages() if m["type"] in ("dart", "board")]
    assert bindings == sorted(bindings) and bindings[0] == 1 and bindings[-1] == 3
    armed.finish()


# --------------------------------------------------------------------------- Kalibrierung

def _not_ready_without_output(worker: Worker) -> None:
    worker.show(EMPTY, DT)
    worker.show(Scene((S20,)), 2.5)
    status = wait_until(lambda: [m for m in worker.messages("status") if m["ready"] is False], "ready=false")
    assert status[-1]["reason"] and status[-1]["calibration"]
    time.sleep(0.3)
    assert not [m for m in worker.messages() if m["type"] in ("dart", "board") and m.get("board") != "UNBEKANNT"]
    assert all(m["ready"] is False for m in worker.messages("status"))
    worker.finish()
    assert worker.source.stopped or not worker.source.started


def test_missing_calibration_dir_gives_not_ready(make_worker, tmp_path) -> None:
    _not_ready_without_output(make_worker(calibration_dir=tmp_path / "gibt_es_nicht"))


@pytest.fixture
def active_calibration(tmp_path, calibration_dir):
    root = tmp_path / "activations"
    selected = shutil.copytree(calibration_dir, root / "selected")
    board = next(selected.glob("*/board.json"))
    artifact = json.loads(board.read_text(encoding="utf-8"))
    artifact["fit"] = {"cross_validation": {"rms_mm": 0.125}, "normal_rms_mm": 0.25}
    board.write_text(json.dumps(artifact), encoding="utf-8")
    (selected / "kalibrierung.json").write_text('{"created_at":"2026-11-06T17:49:33Z"}', encoding="utf-8")
    hashes = {file.relative_to(selected).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
              for file in selected.rglob("*") if file.is_file()}
    return root / "active.json", selected, {"dir": selected.name, "sha256": hashes}, artifact["camera_id"]


@pytest.mark.parametrize("with_pointer", [False, True])
def test_active_calibration_identity_and_quality(make_worker, calibration_dir, active_calibration, with_pointer):
    pointer, selected, manifest, camera_id = active_calibration
    if with_pointer:
        pointer.write_text(json.dumps(manifest), encoding="utf-8")
    chosen = selected if with_pointer else calibration_dir
    hashes = {file.relative_to(chosen).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
              for file in chosen.rglob("*") if file.is_file()}
    expected = hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    before = tree_state(chosen)
    worker = make_worker(extra_args=["--calibration-pointer", str(pointer)])
    worker.arm()
    worker.wait_ready()
    status = next(line for line in worker.messages("status") if line["ready"])
    assert status["calibration"]["dir"] == chosen.name
    assert status["calibration"]["sha256"] == expected
    expected_date = "2026-11-06T17:49:33Z" if with_pointer else "2026-11-05T00:00:00+00:00"
    assert status["calibration"]["created_at"] == expected_date
    assert status["calibration"]["cameras"][camera_id] == (
        {"rms_px": 1.0, "cv_rms_mm": 0.125, "fit_rms_mm": 0.25} if with_pointer else {"rms_px": 1.0})
    assert "recommendation" not in status["calibration"]
    assert tree_state(chosen) == before


@pytest.mark.parametrize("problem", ["changed", "unlisted", "invalid_json", "outside", "missing_target"])
def test_invalid_active_calibration_does_not_fall_back_or_open_source(make_worker, active_calibration, problem):
    pointer, selected, manifest, _ = active_calibration
    reference = next(selected.glob("*/board_reference.png"))
    if problem == "changed":
        reference.write_bytes(reference.read_bytes() + b"changed")
    elif problem == "unlisted":
        del manifest["sha256"][reference.relative_to(selected).as_posix()]
    elif problem == "outside":
        manifest["dir"] = "../selected"
    elif problem == "missing_target":
        manifest["dir"] = "missing"
    pointer.write_text("{" if problem == "invalid_json" else json.dumps(manifest), encoding="utf-8")
    worker = make_worker(extra_args=["--calibration-pointer", str(pointer)])
    blocked = wait_until(lambda: worker.messages("status"), "Kalibrierung gesperrt")[-1]
    assert blocked["ready"] is False
    assert "active.json" in blocked["reason"]
    assert blocked["calibration"] == {"error": blocked["reason"]}
    worker.finish()
    assert worker.source.devices is None
    assert not worker.source.started
    assert not worker.messages("dart")


def test_empty_calibration_dir_gives_not_ready(make_worker, tmp_path) -> None:
    (tmp_path / "leer").mkdir()
    _not_ready_without_output(make_worker(calibration_dir=tmp_path / "leer"))


def test_corrupt_calibration_gives_not_ready(make_worker, tmp_path) -> None:
    broken = tmp_path / "kaputt"
    (broken / "S20").mkdir(parents=True)
    (broken / "S20" / "board.json").write_text("{nicht json", encoding="utf-8")
    _not_ready_without_output(make_worker(calibration_dir=broken))


def test_compensation_failure_gives_not_ready(make_worker) -> None:
    def refuse(*_args, **_kwargs):
        raise CalibrationError("Drift 40.0 px überschreitet Grenze 12.0 px")

    _not_ready_without_output(make_worker(compensate=refuse))


def test_machine_gets_compensated_calibrations_and_files_stay_untouched(make_worker, calibration_dir) -> None:
    before = tree_state(calibration_dir)
    shift = np.array([[1.0, 0.0, 5.0], [0.0, 1.0, -3.0], [0.0, 0.0, 1.0]])
    calls = []

    def shifted(base, reference, frame, *rest):
        calls.append((base, reference, frame))
        return SessionCalibration(base, shift @ base.homography, shift, 6.0)

    worker = make_worker(compensate=shifted)
    worker.arm()
    worker.wait_ready()
    worker.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: darts(worker), "Dart")
    originals = load_calibrations(calibration_dir)
    assert sorted(c[0].camera_id for c in calls) == sorted(CAMERAS)
    first = worker.source.taken[0]
    for base, reference, frame in calls:
        stored = cv2.imdecode(np.fromfile(calibration_dir / base.camera_id / "board_reference.png", np.uint8), cv2.IMREAD_COLOR)
        assert np.array_equal(reference, stored)          # Referenz kommt aus der Kalibrierung
        assert np.array_equal(frame, first[base.camera_id])  # aktuelles Bild der Kamera
    used = SpyMachine.instances[-1].received
    assert set(used) == set(CAMERAS)
    for cid, calibration in used.items():
        assert np.allclose(calibration.homography, shift @ originals[cid].homography)
    worker.finish()
    assert tree_state(calibration_dir) == before          # keine produktive Kalibrierung geschrieben


def test_nothing_is_written_to_cwd_or_data_dir(make_worker, tmp_path) -> None:
    worker = make_worker()
    worker.arm()
    worker.wait_ready()
    worker.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: darts(worker), "Dart")
    worker.finish()
    assert list((tmp_path / "cwd").rglob("*")) == [] and list((tmp_path / "daten").rglob("*")) == []


def test_real_compensation_with_identical_frames_makes_worker_ready(make_worker) -> None:
    worker = make_worker(compensate=None)
    worker.arm()
    worker.wait_ready()
    worker.show(Scene((S3,)), SETTLE_WAIT)
    assert wait_until(lambda: darts(worker), "Dart")[0]["segment"] == "S3"
    worker.finish()


# --------------------------------------------------------------------------- Codex-Runde 1 (PK-08b)

MISS = FusedDart(DartQuality.KEIN_TREFFER, None, None, None, (), None, None, (), "kein_dart")


# --------------------------------------------------------------------------- Codex-Runde 3 (PK-08b)

def _synchronous_worker(*, confirmed=True, reference=EMPTY):
    """Echter Worker/Automat, aber Schritte und Quellzeit vollständig vom Test gesteuert.

    `confirmed=True` (Bestandstests): Leer-Referenz gilt als vom Nutzer bestätigt (P1.2a, siehe
    `preconfirmed_worker_class`). `confirmed=False`: Zustand wie direkt nach `_arm` (Prozessstart).
    """
    from localdarts_vision import live

    worker = live._Worker(SimpleNamespace(fps=10), io.StringIO(), io.StringIO(), io.StringIO(),
                          None, lambda: 0.0, lambda _s: None)
    use_synchronous_output(worker)
    worker._calibrations = make_calibrations()
    worker._machine = DetectionMachine(worker._calibrations)
    worker._machine.set_empty_reference(render_all(reference, SEED, 0))
    if confirmed:
        worker._reference_confirmed = True
    worker._handle_line(json.dumps({"type": "reset_visit", "visit_id": "v1", "binding": 1}))
    return worker


def use_synchronous_output(worker):
    """Collect queued lines in unit tests that drive the worker without run()."""
    def enqueue(lines, *, release_slot=None):
        worker._stdout.writelines(lines)
        if release_slot is not None:
            release_slot.release()

    worker._enqueue_output = enqueue


def _worker_messages(worker, kind):
    return [m for line in worker._stdout.getvalue().splitlines()
            if (m := _strict(line))["type"] == kind]


@pytest.mark.parametrize("how", ["bind", "reset_visit"])
@pytest.mark.parametrize("occupied", [False, True], ids=["wieder_leer", "dart_steckt"])
def test_review3_motion_after_stale_leer_recovers_worker_bridge(monkeypatch, tmp_path, how, occupied):
    """Echte Worker-Zeilen -> JSONL-Reader -> Bridge -> persistierte GameSession."""
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "app" / "src"))
    monkeypatch.syspath_prepend(str(root / "app" / "tests"))
    from localdarts.game import BoardState, CorrectDart, parse_segment
    from localdarts_vision.detection import BoardObservation
    from test_live_bridge import Env, wait_for

    env = Env(tmp_path)
    try:
        env.start()
        env.ready()
        env.board(1, "LEER")
        env.dart(2)
        worker = _synchronous_worker()
        assert env.binding() == worker._binding == 1
        worker._seq = 2  # Bereits an die Bridge gelieferter Spielbeginn.
        cursor = 0
        tick = 0

        def step(scene=EMPTY, *, missing=False):
            nonlocal cursor, tick
            worker._step(None if missing else render_all(scene, SEED, tick), tick * DT,
                         worker._rebinds)
            tick += 1
            lines = worker._stdout.getvalue().splitlines()
            result = [_strict(line) for line in lines[cursor:]]
            cursor = len(lines)
            return result

        for message in step(missing=True):
            env.line(message)
        assert env.view().board is BoardState.UNBEKANNT and not env.view().armed
        pending = []
        for _ in range(20):
            for message in step():
                if message["type"] == "board" and message["board"] == "LEER":
                    pending.append(message)
                else:
                    env.line(message)
        assert len(pending) == 1 and pending[0]["binding"] == 1
        assert worker._machine.confirmed_empty
        view = env.view()
        outcome = env.session.handle(CorrectDart(
            "review3-correction", env.clock(), view.darts[-1].dart_id,
            parse_segment("S20"), view.revision))
        assert outcome.status == "ACCEPTED"
        env.bridge.notify_changed(env.mid)
        wait_for(lambda: env.binding() > 1, what="Marke nach manueller Revision")
        corrected = env.view()
        stale = env.counters["stale"]
        env.line(pending[0])
        assert env.counters["stale"] == stale + 1
        assert env.view() == corrected

        # Bewegung vor Übernahme der neuen Marke entwertet das alte LEER.
        for message in step(Scene(hand=True)):
            env.line(message)
        assert worker._machine.board is BoardObservation.LEER
        assert not worker._machine.confirmed_empty
        worker._handle_line(json.dumps({"type": how, "binding": env.binding(), "visit_id": "v1"}))
        scene = Scene((S20,)) if occupied else EMPTY
        after_motion = []
        for _ in range(10):  # 0.9 s seit erstem Rückkehrbild: noch keine Bestätigung.
            after_motion.extend(step(scene))
        assert not any(m["type"] == "board" and m["board"] == "LEER" for m in after_motion)
        for _ in range(20):
            after_motion.extend(step(scene))
        repeated = [m for m in after_motion if m["type"] == "board" and m["board"] == "LEER"]
        assert len(repeated) == (0 if occupied else 1), after_motion
        if occupied:
            for message in after_motion:
                if message["type"] != "dart":
                    env.line(message)
            assert not worker._machine.confirmed_empty
            assert env.view().board is BoardState.UNBEKANNT and not env.view().armed
        else:
            for message in after_motion:
                env.line(message)
            recovered = env.view()
            assert recovered.board is BoardState.LEER_VERIFIZIERT and recovered.armed
            assert recovered.scores == corrected.scores
            assert repeated[0]["binding"] == worker._binding
            assert repeated[0]["seq"] > pending[0]["seq"]
            for _ in range(20):
                assert not [m for m in step() if m["type"] == "board"]
            assert env.view() == recovered
    finally:
        env.close()


@pytest.mark.parametrize("how", ["bind", "reset_visit"])
def test_counter_and_binding_cannot_expose_a_mixed_frameset(how):
    """Review 2: Zähler schon erhöht, Bindung noch 1; bind(2) endet vor _step.

    Die injizierte Sperre hält den Eingabethread vor seinem ersten acquire an.
    Bei atomarer Übernahme bleibt damit auch der Zähler noch unverändert.
    Events erzwingen jede Kante; die Timeouts dienen nur als Deadlock-Wache.
    """
    worker = _synchronous_worker()
    attempted, release, bound = threading.Event(), threading.Event(), threading.Event()
    original_lock = worker._lock
    errors = []

    class InputGate:
        def __enter__(self):
            if threading.current_thread() is writer:
                attempted.set()
                assert release.wait(5), "Bildsatz muss vor Bindungsübernahme gelesen werden"
            original_lock.acquire()
            return self

        def __exit__(self, *_exc):
            original_lock.release()

    def bind():
        try:
            worker._handle_line(json.dumps({"type": how, "binding": 2, "visit_id": "v2"}))
        except BaseException as exc:
            errors.append(exc)
        finally:
            bound.set()

    class Source:
        def frames(self):
            assert worker._binding == 1
            release.set()
            assert bound.wait(5), "Neue Bindung muss vor _step vollständig übernommen sein"
            assert worker._binding == 2
            return render_all(EMPTY, SEED, 1)

        def status(self):
            return CAM_OK

    # Nur den Detektionsinhalt injizieren; _loop, _step und Protokollausgabe bleiben echt.
    hit = FusedDart(quality=DartQuality.SICHER, segment="S20", x_mm=0.0, y_mm=-100.0,
                    used_cameras=tuple(CAMERAS), spread_mm=0.0, wire_distance_mm=5.0,
                    observations=(), reason="test")

    def detect(_frames, _at):
        worker._stop.set()  # genau ein Schleifendurchlauf, unabhängig von der Rechendauer
        return [DartDetected(0.0, hit)]

    worker._machine.feed = detect
    worker._lock = InputGate()
    worker._sleep = lambda _s: worker._stop.set()
    writer = threading.Thread(target=bind, daemon=True)
    writer.start()
    try:
        assert attempted.wait(5), "Eingabethread muss vor Bindungsübernahme anhalten"
        worker._loop(Source())
    finally:
        release.set()
        writer.join(5)
    assert not writer.is_alive() and not errors, errors
    assert _worker_messages(worker, "dart") == [], "Alter Bildsatz darf niemals Bindung 2 erhalten"
    # Die neue Marke muss danach normal nutzbar bleiben.
    worker._step(render_all(EMPTY, SEED, 2), DT, worker._rebinds)
    assert [m["binding"] for m in _worker_messages(worker, "dart")] == [2]


@pytest.mark.parametrize("how", ["bind", "reset_visit"])
def test_confirmed_leer_is_repeated_for_each_new_binding_after_outage(how):
    """Review 2: Das erste LEER kann in der Bridge veralten; keine neue Bewegung nötig."""
    from localdarts_vision.detection import BoardObservation

    worker = _synchronous_worker()
    worker._step(None, 0.0, worker._rebinds)
    assert worker._untrusted
    empty = render_all(EMPTY, SEED, 0)
    for index in range(1, 41):
        worker._step(empty, index * DT, worker._rebinds)
    assert worker._machine.board is BoardObservation.LEER
    assert not worker._untrusted
    original = [m for m in _worker_messages(worker, "board") if m["board"] == "LEER"]
    assert original and original[-1]["binding"] == 1

    tick = 41
    for binding in (2, 3):
        before = len(_worker_messages(worker, "board"))
        worker._handle_line(json.dumps({"type": how, "binding": binding, "visit_id": "v1"}))
        for _ in range(10):
            worker._step(empty, tick * DT, worker._rebinds)
            tick += 1
        repeated = _worker_messages(worker, "board")[before:]
        assert any(m["board"] == "LEER" and m["binding"] == binding for m in repeated), (
            "Bestätigtes LEER muss nach jeder neuen Marke erneut hinaus", binding, repeated)
    boards = _worker_messages(worker, "board")
    assert [m["seq"] for m in boards] == sorted({m["seq"] for m in boards})


@pytest.mark.parametrize("how", ["bind", "reset_visit"])
def test_confirmed_leer_is_not_repeated_after_new_motion(how):
    """Die Wiederholung darf einen historischen Leerzustand während Bewegung nicht erneuern."""
    from localdarts_vision.detection import BoardObservation

    worker = _synchronous_worker()
    empty = render_all(EMPTY, SEED, 0)
    for index in range(40):
        worker._step(empty, index * DT, worker._rebinds)
    assert worker._machine.board is BoardObservation.LEER
    moving = render_all(Scene((S20,), hand=True), SEED, 0)
    worker._step(moving, 40 * DT, worker._rebinds)
    before = len(_worker_messages(worker, "board"))
    worker._handle_line(json.dumps({"type": how, "binding": 2, "visit_id": "v1"}))
    worker._step(moving, 41 * DT, worker._rebinds)
    assert not any(m["board"] == "LEER" for m in _worker_messages(worker, "board")[before:])



@pytest.mark.parametrize("how", ["bind", "reset_visit"])
def test_dart_of_frameset_read_before_a_new_mark_is_dropped(armed, how) -> None:
    """Punkt 1: Die Marke gehört zum Bildsatz und wird vor `frames()` gelesen."""
    entered, release = threading.Event(), threading.Event()
    armed.source.hold_next = (entered, release)
    SpyMachine.inject = [DartDetected(0.0, MISS)]
    armed.show(EMPTY, DT)
    assert entered.wait(TIMEOUT), "Bildsatz nie gelesen"
    if how == "bind":
        armed.send(type="bind", binding=2)
        time.sleep(0.3)
    else:
        armed.send(type="reset_visit", visit_id="v2", binding=2)
        wait_until(lambda: SpyMachine.instances[-1].reset_calls == 2, "zweiter reset_visit")
    release.set()
    armed.settle()
    time.sleep(0.3)
    assert darts(armed) == []  # weder mit Bindung 1 noch mit Bindung 2
    SpyMachine.inject = [DartDetected(0.0, MISS)]
    armed.show(EMPTY, DT)
    assert wait_until(lambda: darts(armed), "Dart unter neuer Marke")[0]["binding"] == 2
    armed.finish()


def test_dart_dropped_when_bind_arrives_while_machine_is_computing(armed) -> None:
    entered, release = threading.Event(), threading.Event()
    SpyMachine.hold_dart = (entered, release)
    armed.show(Scene((S20,)), SETTLE_WAIT)
    assert entered.wait(TIMEOUT), "Maschine hat den Dart nie geliefert"
    armed.send(type="bind", binding=2)
    time.sleep(0.3)
    release.set()
    SpyMachine.hold_dart = None
    armed.settle()
    time.sleep(0.3)
    assert darts(armed) == []
    armed.finish()


def _board_lines_after(worker: Worker, count: int) -> list[dict]:
    return worker.messages("board")[count:]


def test_leer_passes_after_outage_even_though_darts_are_blocked(armed) -> None:
    """Punkt 2: Dart -> Ausfall -> Kamera zurück -> Darts entfernt -> leeres Board: LEER muss die Bridge erreichen."""
    armed.show(Scene((S20,)), SETTLE_WAIT)
    wait_until(lambda: darts(armed), "Dart")
    armed.show(Scene((S20,)), 0.5, none=True)
    wait_until(lambda: armed.messages("status")[-1]["ready"] is False, "ready=false")
    sent_darts = len(darts(armed))
    known = len(armed.messages("board"))
    armed.show(Scene((S20,)), 0.4)
    armed.show(Scene((S20,), hand=True), 0.8)
    armed.show(EMPTY, 4.0)
    wait_until(lambda: any(m["board"] == "LEER" for m in _board_lines_after(armed, known)), "LEER nach Wiederkehr")
    after = _board_lines_after(armed, known)
    assert {m["board"] for m in after} <= {"UNBEKANNT", "LEER"}  # BELEGT bleibt gesperrt
    leer = [m for m in after if m["board"] == "LEER"][-1]
    assert leer["binding"] == 1
    assert len(darts(armed)) == sent_darts
    assert armed.messages("status")[-1]["ready"] is True
    armed.finish()


def test_current_empty_board_is_resent_when_machine_already_holds_leer(armed) -> None:
    """Punkt 2: Maschine hält LEER schon, die Bridge steht nach dem Ausfall auf UNBEKANNT."""
    armed.show(EMPTY, 0.5, none=True)
    wait_until(lambda: armed.messages("status")[-1]["ready"] is False, "ready=false")
    known = len(armed.messages("board"))
    armed.show(EMPTY, 1.5)  # mehr als empty_confirm_s (1,0 s): LEER braucht nach dem Ausfall neue Bestätigung
    last = wait_until(lambda: (ms := _board_lines_after(armed, known)) and ms[-1]["board"] == "LEER" and ms[-1],
                      "aktuelles LEER nach Wiederkehr")
    assert last["binding"] == 1
    armed.finish()


def test_no_leer_after_outage_when_board_returns_occupied(armed) -> None:
    """Ein LEER aus der Zeit vor dem Ausfall gilt nie: Kommt das Board belegt zurück, geht kein LEER hinaus."""
    armed.show(EMPTY, 0.5, none=True)
    wait_until(lambda: armed.messages("status")[-1]["ready"] is False, "ready=false")
    known = len(armed.messages("board"))
    armed.show(Scene((S20,)), 1.5)
    armed.settle()
    time.sleep(0.2)
    assert all(m["board"] != "LEER" for m in _board_lines_after(armed, known))
    armed.finish()


def test_belegt_and_darts_stay_blocked_after_outage(armed) -> None:
    armed.show(EMPTY, 0.5, none=True)
    wait_until(lambda: armed.messages("status")[-1]["ready"] is False, "ready=false")
    known = len(armed.messages("board"))
    armed.show(EMPTY, 0.3)
    armed.show(Scene((S20,), hand=True), 0.8)
    armed.show(Scene((S20,)), SETTLE_WAIT)
    armed.settle()
    time.sleep(0.2)
    assert darts(armed) == []
    assert all(m["board"] in ("UNBEKANNT", "LEER") for m in _board_lines_after(armed, known))
    armed.finish()


# --------------------------------------------------------------------------- Stop in der Taktpause

@pytest.mark.parametrize("how", ["stop", "eof"])
def test_stop_interrupts_the_frame_period_pause(make_worker, how) -> None:
    """Punkt 4: Mit `--fps 0.1` (10 s Takt) beendet `stop` oder EOF den Worker sofort, nicht erst nach der Pause."""
    worker = make_worker(extra_args=("--fps", "0.1"), real_sleep=True)
    worker.show(EMPTY, DT)
    wait_until(lambda: len(worker.source.taken) == 1, "erster Bildsatz")
    time.sleep(0.3)  # Worker steckt jetzt in der Taktpause
    started = time.monotonic()
    if how == "stop":
        worker.send(type="stop")
    else:
        worker.stdin.close()
    worker.thread.join(4.0)
    assert not worker.thread.is_alive(), "Worker bleibt in der Taktpause hängen"
    assert time.monotonic() - started < 4.0 and worker.error is None and worker.code == 0
