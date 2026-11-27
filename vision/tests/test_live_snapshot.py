"""P1.2c: JPEG-Vorschau aus dem normalen Leseschritt, mit synthetischer Quelle."""
from __future__ import annotations

import base64
import io
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from localdarts_vision.live import _Worker
from test_live_worker import CAMERAS, PipeIn, PipeOut, _synchronous_worker, _worker_messages, wait_until


def request(worker, request_id="vorschau"):
    worker._handle_line(json.dumps({"type": "snapshot", "request_id": request_id}))


def run_frames(worker, frames, *, statuses=None, stamps=None, count=1):
    reads = []
    worker._sleep = lambda _delay: None
    worker._clock = lambda: 10.0

    def read():
        if len(reads) == 1:
            worker._send_snapshot(worker._snapshot_requests.get_nowait())
        reads.append(1)
        if len(reads) > count:
            worker._stop.set()
            return None
        return frames

    worker._source = SimpleNamespace(
        frames=read,
        status=lambda: {cid: {"status": (statuses or {}).get(cid, "FRISCH")} for cid in CAMERAS},
        frame_metadata=lambda: {cid: {"source_t": (stamps or {}).get(cid, 9.9)} for cid in CAMERAS},
    )
    worker._loop(worker._source)
    assert len(reads) == count + 1


@pytest.fixture
def pictures():
    return {cid: np.full((540, 960, 3), 40 + 50 * index, dtype=np.uint8)
            for index, cid in enumerate(CAMERAS)}


def test_snapshot_returns_three_resized_jpegs_without_touching_detection(monkeypatch, pictures):
    worker = _synchronous_worker(confirmed=False)
    monkeypatch.setattr(worker._machine, "feed", lambda *_args: [])
    # Im normalen ersten Schritt werden Versionsstand und Bestätigungshinweis synchronisiert.
    worker._step(pictures, 9.5, worker._rebinds)
    fields = ("_machine", "_reference_at", "_reference_version", "_active_reference",
              "_reference_confirmed", "_seq", "_binding", "_rebinds", "_recapture")
    before = tuple(getattr(worker, field) for field in fields)
    reference = {cid: frame.copy() for cid, frame in worker._machine._empty.items()}
    feeds = []
    monkeypatch.setattr(worker._machine, "feed_timed", lambda *args: feeds.append(args) or [])
    request(worker)
    assert not _worker_messages(worker, "snapshot"), "Der Kommandoleser kodiert kein Bild"
    stamps = dict(zip(CAMERAS, (9.8, 9.9, 10.0)))
    run_frames(worker, pictures, stamps=stamps, count=2)

    reply, = _worker_messages(worker, "snapshot")
    assert all(worker._latest_frames[cid][0] is frame for cid, frame in pictures.items())
    assert set(reply) == {"type", "request_id", "cameras"}
    assert reply["request_id"] == "vorschau" and set(reply["cameras"]) == set(CAMERAS)
    timestamps = [reply["cameras"][cid]["at"] for cid in CAMERAS]
    assert timestamps[2] - timestamps[0] == pytest.approx(0.2, abs=1e-6)
    for cid, camera in reply["cameras"].items():
        assert camera["status"] == "FRISCH" and camera["reason"] is None
        assert type(camera["at"]) is float
        image = cv2.imdecode(np.frombuffer(base64.b64decode(camera["jpeg"], validate=True), np.uint8),
                             cv2.IMREAD_COLOR)
        assert image.shape == (180, 320, 3)
        assert abs(float(image.mean()) - float(pictures[cid].mean())) < 2
        np.testing.assert_array_equal(worker._machine._empty[cid], reference[cid])
    assert tuple(getattr(worker, field) for field in fields) == before
    assert len(feeds) == 2
    assert all(at == 10.0 and all(frames[cid] is pictures[cid] for cid in CAMERAS)
               for frames, at, _stamps in feeds)


def test_snapshot_in_standby_explains_missing_stale_and_failed_cameras(pictures):
    worker = _synchronous_worker()
    worker._handle_line('{"type":"standby","binding":2}')
    missing, stale, failed = CAMERAS
    del pictures[missing]
    request(worker, "standby")
    run_frames(worker, pictures, statuses={failed: "AUSGEFALLEN"}, stamps={stale: 1.0})

    reply, = _worker_messages(worker, "snapshot")
    assert reply["request_id"] == "standby" and set(reply["cameras"]) == set(CAMERAS)
    assert reply["cameras"][failed]["status"] == "AUSGEFALLEN"
    for entry in reply["cameras"].values():
        assert entry["jpeg"] is None and entry["at"] is None and entry["reason"]
    assert worker._standby and worker._machine is None and worker._seq == 0 and worker._binding == 2


@pytest.mark.parametrize("raises", [False, True])
def test_snapshot_encoding_failure_is_local_and_never_journaled(monkeypatch, pictures, raises):
    worker = _synchronous_worker()
    worker._handle_line('{"type":"standby","binding":2}')
    journal = []
    worker._capture = SimpleNamespace(journal=lambda *args: journal.append(args))
    original = cv2.imencode
    first = next(iter(CAMERAS))

    def encode(extension, frame, params):
        if frame[0, 0, 0] == pictures[first][0, 0, 0]:
            if raises:
                raise cv2.error("simulierter JPEG-Fehler")
            return False, None
        return original(extension, frame, params)

    monkeypatch.setattr(cv2, "imencode", encode)
    request(worker, "encode")
    run_frames(worker, pictures, count=2)

    reply, = _worker_messages(worker, "snapshot")
    broken, *healthy = [reply["cameras"][cid] for cid in CAMERAS]
    assert broken["jpeg"] is None and broken["reason"]
    assert all(camera["jpeg"] for camera in healthy)
    assert journal and all("encode" not in str(entry) and "jpeg" not in str(entry) for entry in journal)
    assert not _worker_messages(worker, "error")


def test_snapshot_during_recapture_keeps_processing_the_same_frames(monkeypatch, pictures):
    worker = _synchronous_worker()
    pending = {"request_id": "leerbild", "binding": 1}
    worker._recapture = pending
    steps = []
    monkeypatch.setattr(worker, "_recapture_step", lambda frames, at: steps.append((frames, at)))
    request(worker, "parallel")
    run_frames(worker, pictures, count=2)

    reply, = _worker_messages(worker, "snapshot")
    assert reply["request_id"] == "parallel"
    assert all(camera["jpeg"] for camera in reply["cameras"].values())
    assert worker._recapture is pending and pending == {"request_id": "leerbild", "binding": 1}
    assert len(steps) == 2 and all(frames is pictures and at == 10.0 for frames, at in steps)
    assert worker._reference_confirmed and worker._seq == 0 and worker._binding == 1


def test_blocked_snapshot_write_does_not_stop_steps_or_commands(monkeypatch, pictures):
    writing_snapshot = threading.Event()
    release_pipe = threading.Event()
    steps = []
    thread_names = []

    class SlowPipe(PipeOut):
        def write(self, line):
            message = json.loads(line)
            thread_names.append(threading.current_thread().name)
            if message.get("request_id") == "first":
                writing_snapshot.set()
                assert release_pipe.wait(5), "simulierte Pipe wurde nicht freigegeben"
            return super().write(line)

    incoming, outgoing = PipeIn(), SlowPipe()
    worker = _Worker(SimpleNamespace(fps=100), incoming, outgoing, io.StringIO(),
                     None, lambda: 1.0, None)
    worker._calibrations = dict.fromkeys(CAMERAS)
    worker._source = SimpleNamespace(
        frames=lambda: pictures,
        status=lambda: {cid: {"status": "FRISCH"} for cid in CAMERAS},
        stop=lambda: None,
    )
    worker._standby = True
    monkeypatch.setattr(worker, "_run", lambda: worker._loop(worker._source))
    original_step = worker._step

    def count_step(*args):
        steps.append(1)
        original_step(*args)

    monkeypatch.setattr(worker, "_step", count_step)
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(worker.run)
        try:
            wait_until(lambda: len(steps) >= 2, "erste Schritte")
            incoming.feed('{"type":"snapshot","request_id":"first"}\n')
            assert writing_snapshot.wait(2)
            before = len(steps)
            incoming.feed('{"type":"snapshot","request_id":"busy"}\n'
                          + "".join(json.dumps({"type": "snapshot", "request_id": f"extra-{i}"}) + "\n"
                                    for i in range(100))
                          + '{"type":"standby","binding":1}\n'
                          '{"type":"standby","binding":2}\n')
            wait_until(lambda: len(steps) >= before + 3 and worker._binding == 2
                       and worker._pending_rebinds == 0, "weitere Schritte und Kommandos trotz blockierter Pipe",
                       timeout=1)
            assert len(worker._output) == 3, "höchstens eine Ablehnung und zwei Statusmeldungen"
        finally:
            release_pipe.set()
            incoming.feed('{"type":"stop"}\n')
            assert running.result(timeout=5) == 0
    messages = [json.loads(line) for line in outgoing.snapshot()]
    hello, initial_status, first, *following = messages
    assert hello["type"] == "hello"
    assert initial_status["type"] == "status" and initial_status["binding"] == 0
    assert first["request_id"] == "first" and all(c["jpeg"] for c in first["cameras"].values())
    busy, = [message for message in following if message["type"] == "snapshot"]
    assert busy["request_id"] == "busy" and busy["available"] is False and busy["reason"]
    assert [message["binding"] for message in following if message["type"] == "status"] == [1, 2]
    assert len(set(thread_names)) == 1
    assert outgoing.partial_flushes == 0 and outgoing.flushes >= len(outgoing.snapshot())


@pytest.mark.parametrize("limit", [2, 3], ids=["batch-passt-nicht", "grenze-erreicht"])
def test_output_line_limit_stops_worker_and_releases_cameras(monkeypatch, limit):
    monkeypatch.setattr("localdarts_vision.live.MAX_OUTPUT_LINES", limit, raising=False)
    writing = threading.Event()
    read = threading.Event()
    released = threading.Event()

    class BlockedPipe(PipeOut):
        def write(self, line):
            if json.loads(line)["type"] == "hello":
                writing.set()
                assert read.wait(5)
            return super().write(line)

    incoming, outgoing, stderr = PipeIn(), BlockedPipe(), io.StringIO()
    worker = _Worker(SimpleNamespace(fps=10), incoming, outgoing, stderr, None, time.monotonic, None)
    worker._source = SimpleNamespace(stop=released.set)
    dart = {"type": "dart", "seq": 1}
    result = {"type": "reference_recapture", "state": "succeeded"}
    board = {"type": "board", "seq": 2, "board": "LEER"}

    def produce():
        assert writing.wait(2)
        worker._emit(dart)
        worker._write_reference_result([json.dumps(message) + "\n" for message in (result, board)])
        worker._emit({"type": "status", "ready": True})
        worker._stop.wait()

    monkeypatch.setattr(worker, "_run", produce)
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(worker.run)
        try:
            assert released.wait(1), "Die Warteschlangengrenze muss selbst den Kamerastopp auslösen"
            read.set()
            assert running.result(timeout=4) == 4
        finally:
            read.set()
            incoming.close()
    assert f"{limit} JSONL-Zeilen" in stderr.getvalue()
    hello, *queued = map(json.loads, outgoing.snapshot())
    assert hello["type"] == "hello"
    assert queued == ([dart, result, board] if limit == 3 else [dart])


def test_stop_drains_one_second_of_gameplay_to_reading_bridge(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "app" / "src"))
    monkeypatch.setenv("PYTHONPATH", str(root / "vision" / "src"), prepend=os.pathsep)
    from localdarts.live import LiveBridge

    play = [
        {"type": "status", "ready": True},
        {"type": "board", "seq": 1, "board": "LEER"},
        {"type": "dart", "seq": 2, "segment": "T20", "quality": "SICHER"},
        {"type": "board", "seq": 3, "board": "BELEGT"},
    ]
    jpeg = "A" * (64 * 1024)
    snapshot = {"type": "snapshot", "request_id": "preview", "cameras": {"S15": {"jpeg": jpeg}}}
    script = """
import json, sys, time
from pathlib import Path
from types import SimpleNamespace
from localdarts_vision import live

markers = Path(sys.argv[1])
play = dict(zip((0, 2, 6, 9), json.loads(sys.argv[2])))

class FakeWorker(live._Worker):
    def _run(self):
        self._source = SimpleNamespace(stop=lambda: (markers / "released").touch())
        self._emit({"type": "snapshot", "request_id": "preview", "cameras": {"S15": {"jpeg": "A" * (64 * 1024)}}})
        for tick in range(10):
            if tick in play:
                self._emit(play[tick])
            time.sleep(0.1)
        (markers / "queued").touch()
        self._stop.wait()

live._Worker = FakeWorker
raise SystemExit(live.main(["--calibration-dir", str(markers)]))
"""
    bridge = LiveBridge([sys.executable, "-c", script, str(tmp_path), json.dumps(play)],
                        lambda _: None, time.monotonic)
    reading = threading.Event()
    seen = []
    procs = []
    line = bridge._line

    def read_line(run, text):
        assert text.endswith("\n")
        seen.append(json.loads(text))
        if not procs:
            procs.append(run.proc)
            assert reading.wait(8)
        time.sleep(0.02)
        line(run, text)

    monkeypatch.setattr(bridge, "_line", read_line)
    bridge.start()
    try:
        wait_until(lambda: (tmp_path / "queued").exists(), "eine Sekunde Spielbetrieb in der Pipe", timeout=8)
        assert [message["type"] for message in seen] == ["hello"]
        with ThreadPoolExecutor(max_workers=1) as pool:
            stopping = pool.submit(bridge.stop)
            try:
                wait_until(lambda: (tmp_path / "released").exists(), "Kamerafreigabe vor dem Leeren", timeout=2)
            finally:
                reading.set()
            stopping.result(timeout=6)
        assert procs[0].returncode == 0
        assert seen[1:] == [snapshot, *play]
        assert bridge.status()["counters"]["lines"] == len(seen)
    finally:
        reading.set()
        bridge.stop()


@pytest.mark.parametrize("resumes_reading", [True, False], ids=["liest-weiter", "bleibt-blockiert"])
def test_cli_stop_drains_output_after_releasing_cameras(tmp_path, resumes_reading):
    # Ein synthetischer Snapshot füllt die echte stdout-Pipe. Die Marker laufen separat.
    script = """
import sys, threading
from pathlib import Path
from types import SimpleNamespace
from localdarts_vision import live

markers = Path(sys.argv[1])
snapshot_queued = threading.Event()

class FakeWorker(live._Worker):
    def _run(self):
        self._source = SimpleNamespace(stop=lambda: (markers / "released").touch())
        if snapshot_queued.wait(5):
            self._emit({"type": "dart", "seq": 1})
            self._emit({"type": "board", "seq": 2})
            self._emit({"type": "status", "ready": False})
            (markers / "queued").touch()
        self._stop.wait()

    def _send_snapshot(self, request_id):
        self._emit({"type": "snapshot", "request_id": request_id, "jpeg": "A" * (1024 * 1024)})
        snapshot_queued.set()

live._Worker = FakeWorker
raise SystemExit(live.main(["--calibration-dir", str(markers)]))
"""
    child_env = os.environ.copy()
    src = str(Path(__file__).resolve().parents[1] / "src")
    child_env["PYTHONPATH"] = os.pathsep.join(filter(None, (src, child_env.get("PYTHONPATH"))))
    with subprocess.Popen([sys.executable, "-c", script, str(tmp_path)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf8", env=child_env) as proc:
        try:
            proc.stdin.write('{"type":"snapshot","request_id":"first"}\n')
            proc.stdin.flush()
            wait_until(lambda: (tmp_path / "queued").exists(), "eingereihte Spielmeldungen", timeout=8)
            started = time.monotonic()
            proc.stdin.write('{"type":"stop"}\n')
            proc.stdin.flush()
            wait_until(lambda: (tmp_path / "released").exists(), "Kamerafreigabe bei blockierter Pipe", timeout=1)
            if resumes_reading:
                time.sleep(1.5)
                out, err = proc.communicate(timeout=3)
                assert proc.returncode == 0, err
                assert out.endswith("\n")
                hello, snapshot, *following = map(json.loads, out.splitlines())
                assert hello["type"] == "hello"
                assert snapshot == {"type": "snapshot", "request_id": "first", "jpeg": "A" * (1024 * 1024)}
                assert following == [{"type": "dart", "seq": 1}, {"type": "board", "seq": 2},
                                     {"type": "status", "ready": False}]
            else:
                assert proc.wait(timeout=5) == 3
                assert time.monotonic() - started >= 3
                assert "stopp_deadline" in proc.stderr.read()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)
