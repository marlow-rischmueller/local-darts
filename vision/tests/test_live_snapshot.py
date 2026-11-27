"""P1.2c: JPEG-Vorschau aus dem normalen Leseschritt, mit synthetischer Quelle."""
from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from test_live_worker import CAMERAS, _synchronous_worker, _worker_messages


def request(worker, request_id="vorschau"):
    worker._handle_line(json.dumps({"type": "snapshot", "request_id": request_id}))


def run_frames(worker, frames, *, statuses=None, stamps=None, count=1):
    reads = []
    worker._sleep = lambda _delay: None
    worker._clock = lambda: 10.0

    def read():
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
    assert not _worker_messages(worker, "snapshot"), "Antwort entsteht erst im Leseschritt"
    stamps = dict(zip(CAMERAS, (9.8, 9.9, 10.0)))
    run_frames(worker, pictures, stamps=stamps, count=2)

    reply, = _worker_messages(worker, "snapshot")
    assert set(reply) == {"type", "request_id", "cameras"}
    assert reply["request_id"] == "vorschau" and set(reply["cameras"]) == set(CAMERAS)
    timestamps = [reply["cameras"][cid]["at"] for cid in CAMERAS]
    assert timestamps[2] - timestamps[0] == pytest.approx(0.2, abs=1e-6)
    for cid, camera in reply["cameras"].items():
        assert camera["status"] == "FRISCH" and camera["reason"] is None
        assert type(camera["at"]) is float
        image = cv2.imdecode(np.frombuffer(base64.b64decode(camera["jpeg"], validate=True), np.uint8),
                             cv2.IMREAD_COLOR)
        assert image.shape == (270, 480, 3)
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
