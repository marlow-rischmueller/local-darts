import io
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from localdarts_vision import live
from localdarts_vision.cameras.health import FrameHealth, FrameStatus
from localdarts_vision.cameras.rig import CameraRig
from localdarts_vision.cameras.source import IdentifiedRigSource
from test_live_source import ASSIGN, DEVICES, PERMUTED, REFS, FakeRig, Identify, make, result
from test_live_worker import use_synchronous_output


def worker_for(source, captures=None):
    worker = live._Worker(SimpleNamespace(fps=10.0, test_data_dir=captures), io.StringIO(),
                          io.StringIO(), io.StringIO(), None, lambda: 0.0, None)
    use_synchronous_output(worker)
    worker._source = source
    return worker


def messages(worker):
    return [json.loads(line) for line in worker._stdout.getvalue().splitlines()]


def test_loss_of_freshness_counts_once_until_the_camera_recovers():
    now = 100.0
    health = FrameHealth(freeze_after_frames=2, clock=lambda: now)

    def observe(value):
        return health.observe(np.full((8, 8, 3), value, np.uint8))

    for value in (40, 41, 42):
        status = observe(value)
    assert status is FrameStatus.FRISCH
    assert health.snapshot()["dropouts"] == 0

    assert observe(42) is FrameStatus.FRISCH
    assert observe(42) is FrameStatus.NICHT_FRISCH
    assert health.snapshot()["dropouts"] == 1
    assert observe(42) is FrameStatus.NICHT_FRISCH
    assert health.snapshot()["dropouts"] == 1
    assert observe(43) is FrameStatus.FRISCH

    now += 1.0
    snapshot = health.snapshot()
    assert snapshot["status"] == "NICHT_FRISCH"
    assert snapshot["dropouts"] == health.snapshot()["dropouts"] == 2
    assert observe(44) is FrameStatus.FRISCH

    now += 1.0
    assert observe(45) is FrameStatus.FRISCH
    assert health.snapshot()["dropouts"] == 3

    now += 1.0
    assert health.status() is FrameStatus.NICHT_FRISCH
    assert health.observe(None) is FrameStatus.AUSGEFALLEN
    assert health.snapshot()["dropouts"] == 4


def test_dropout_and_return_are_counted_once_from_camera_health(monkeypatch):
    now = 100.0
    monkeypatch.setattr(live, "time", SimpleNamespace(monotonic=lambda: now))
    rig = CameraRig(DEVICES, lambda _: pytest.fail("Kein Treiberzugriff"),
                    health_factory=lambda: FrameHealth(stale_after_s=2.0, clock=lambda: now))
    rig._started = True
    source = IdentifiedRigSource(DEVICES, REFS, rig=rig, identify_fn=Identify(result(ASSIGN)),
                                 clock=lambda: now, frame_wait_s=0, identify_interval_s=0)
    worker = worker_for(source)

    def feed(value, missing=()):
        nonlocal now
        now += 0.1
        for device, reader in rig._readers.items():
            frame = None if device in missing else np.full((8, 8, 3), value, np.uint8)
            rig._publish(reader, frame)
        return source.frames()

    for value in (40, 41, 42):
        frames = feed(value)
    assert set(frames) == set(ASSIGN)
    worker._status(True, "")
    assert messages(worker)[-1]["metrics"]["cameras"] == {cid: {"dropouts": 0} for cid in ASSIGN}
    assert feed(43, missing=(1,)) is None
    assert feed(44, missing=(1,)) is None
    now += 1
    worker._status(False, "Kamera B ausgefallen")
    assert messages(worker)[-1]["metrics"]["cameras"]["B"] == {"dropouts": 1}
    assert feed(45) is None  # Quellvertrag: erst Ausfall melden, dann wieder Bildsätze liefern.
    assert set(feed(46)) == set(ASSIGN)
    now += 1
    worker._status(True, "")
    assert messages(worker)[-1]["metrics"]["cameras"]["B"] == {"dropouts": 1}
    assert feed(47, missing=(1,)) is None
    now += 1
    worker._status(False, "Kamera B ausgefallen")
    assert messages(worker)[-1]["metrics"]["cameras"]["B"] == {"dropouts": 2}


def test_metrics_use_only_existing_status_messages_at_most_once_per_second(monkeypatch):
    now = 100.0
    monkeypatch.setattr(live, "time", SimpleNamespace(monotonic=lambda: now))
    worker = worker_for(None)
    worker._status(False, "warten")
    for now in (100.5, 100.99):
        worker._status(False, "warten", force=True)
    worker._reset_session_state()
    worker._status(False, "neue Bindung", force=True)
    now = 101.0
    worker._status(False, "neue Bindung", force=True)
    for now in (102, 103, 104, 105):
        worker._status(False, "neue Bindung")
    assert ["metrics" in msg for msg in messages(worker)] == [True, False, False, False, True]
    now = 106.0
    worker._status(False, "neue Bindung")
    assert len(messages(worker)) == 6 and "metrics" in messages(worker)[-1]


def test_process_metrics_handle_limits_and_missing_rss(monkeypatch):
    from localdarts_vision import process_metrics

    times = iter((None, 0, 100, 90, 90.125))

    def process_times():
        total = next(times)
        if total is None:
            raise OSError("CPU-Zeit nicht verfügbar")
        return SimpleNamespace(user=total, system=0)

    monkeypatch.setattr(process_metrics, "os", SimpleNamespace(times=process_times, cpu_count=lambda: 2))
    monkeypatch.setattr(process_metrics, "sys", SimpleNamespace(platform="linux"))
    sampler = process_metrics.ProcessMetrics()
    assert sampler.sample(0) == {"cpu_percent": None, "rss_mb": None}
    assert sampler.sample(0.99) is None
    assert sampler.sample(1)["cpu_percent"] is None
    assert sampler.sample(2)["cpu_percent"] == 100  # Anteil am System, höchstens 100 %
    assert sampler.sample(3)["cpu_percent"] == 0
    assert sampler.sample(4)["cpu_percent"] == 6.25  # 12,5 % eines Kerns bei 2 Kernen


def test_worker_atomically_replaces_confirmed_assignment_on_reconnect(tmp_path, monkeypatch):
    rig = FakeRig()
    source = make(rig, Identify(result(ASSIGN), result(PERMUTED), result(PERMUTED)))
    worker = worker_for(source, tmp_path / "captures")
    target = tmp_path / "camera_assignment.json"
    replace = live.os.replace
    seen = []

    def inspect_before_replace(pending, destination):
        assert destination == target and Path(pending).parent == target.parent
        assert Path(pending) != target
        seen.append((target.read_bytes() if target.exists() else None, Path(pending).read_bytes()))
        replace(pending, destination)

    monkeypatch.setattr(live.os, "replace", inspect_before_replace)
    worker._publish_camera_assignment()
    assert not target.exists()
    assert source.frames() is not None
    worker._publish_camera_assignment()
    first = target.read_bytes()
    assert seen == [(None, first)]

    assert source.frames() is not None
    worker._publish_camera_assignment()
    assert len(seen) == 1
    rig.fail_devices(1)
    assert source.frames() is None
    worker._publish_camera_assignment()
    second = target.read_bytes()
    assert seen[1] == (first, second)
    rig.fail_devices(0)
    assert source.frames() is None
    worker._publish_camera_assignment()
    third = target.read_bytes()
    assert seen[2] == (second, third)
    timestamps = []
    for raw, expected in zip((first, second, third), (ASSIGN, PERMUTED, PERMUTED), strict=True):
        document = json.loads(raw)
        assert set(document) == {"cameras"}
        cameras = document["cameras"]
        assert set(cameras) == set(expected)
        stamps = {entry["at"] for entry in cameras.values()}
        assert len(stamps) == 1
        at = stamps.pop()
        assert datetime.fromisoformat(at).utcoffset().total_seconds() == 0
        timestamps.append(at)
        assert cameras == {cid: {"device_index": device, "device_name": None, "source": "identity", "at": at}
                           for cid, device in expected.items()}
    assert len(set(timestamps)) == 3
    assert list(tmp_path.iterdir()) == [target]


def test_worker_preserves_previous_file_on_replace_error_and_retries(tmp_path, monkeypatch):
    now = 100.0
    monkeypatch.setattr(live, "time", SimpleNamespace(monotonic=lambda: now))
    assignment = {"A": {"device_index": 2, "device_name": "Testkamera", "source": "fixed",
                        "at": "2026-11-30T12:00:00+00:00"}}
    worker = worker_for(SimpleNamespace(camera_assignment=assignment), tmp_path / "captures")
    target = tmp_path / "camera_assignment.json"
    target.write_text("{}", encoding="utf-8")

    def fail(*_):
        raise PermissionError("Datei kurz gesperrt")

    with monkeypatch.context() as patch:
        patch.setattr(live.os, "replace", fail)
        worker._publish_camera_assignment()
    worker._publish_camera_assignment()
    assert target.read_text(encoding="utf-8") == "{}"
    assert list(tmp_path.iterdir()) == [target]
    now += 1
    worker._publish_camera_assignment()
    assert json.loads(target.read_text(encoding="utf-8")) == {"cameras": assignment}
