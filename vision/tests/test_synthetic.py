import numpy as np
import pytest

from helpers import THREE_CAMS
from localdarts_vision.recording import STATUS_MISSING, SyntheticSource


def _read_all(source):
    with source:
        return list(source)


def test_same_parameters_give_identical_frames():
    kwargs = dict(camera_ids=THREE_CAMS, num_frames=5, seed=7, jitter_ns=2_000_000)
    first, second = _read_all(SyntheticSource(**kwargs)), _read_all(SyntheticSource(**kwargs))
    assert [(f.camera_id, f.index, f.t_mono_ns) for f in first] == \
           [(f.camera_id, f.index, f.t_mono_ns) for f in second]
    for a, b in zip(first, second):
        np.testing.assert_array_equal(a.image, b.image)


def test_different_seed_gives_different_images():
    a = _read_all(SyntheticSource(num_frames=1, seed=1))[0]
    b = _read_all(SyntheticSource(num_frames=1, seed=2))[0]
    assert not np.array_equal(a.image, b.image)


def test_timestamps_follow_period_offsets_and_bounded_jitter():
    period = round(1e9 / 30)
    source = SyntheticSource(THREE_CAMS, num_frames=20, start_ns=1_000, jitter_ns=3_000_000,
                             start_offsets_ns={"cam_b": 5_000_000})
    frames = _read_all(source)
    assert [f.t_mono_ns for f in frames] == sorted(f.t_mono_ns for f in frames)
    for f in frames:
        base = 1_000 + (5_000_000 if f.camera_id == "cam_b" else 0) + f.index * period
        assert base <= f.t_mono_ns <= base + 3_000_000
    for cam in THREE_CAMS:
        times = [f.t_mono_ns for f in frames if f.camera_id == cam]
        assert all(b > a for a, b in zip(times, times[1:]))
        assert [f.index for f in frames if f.camera_id == cam] == list(range(20))


def test_marker_encodes_camera_and_index():
    source = SyntheticSource(THREE_CAMS, num_frames=300)
    for f in _read_all(source):
        assert SyntheticSource.decode_marker(f.image) == (THREE_CAMS.index(f.camera_id), f.index)


def test_drops_produce_missing_frames_without_image():
    frames = _read_all(SyntheticSource(THREE_CAMS, num_frames=4, drops={"cam_b": [1, 3]}))
    missing = [(f.camera_id, f.index) for f in frames if not f.ok]
    assert missing == [("cam_b", 1), ("cam_b", 3)]
    assert all(f.image is None and f.status == STATUS_MISSING for f in frames if not f.ok)


def test_clock_follows_emitted_frames():
    source = SyntheticSource(num_frames=3, start_ns=500)
    with source:
        assert source.clock.now_ns() == 500
        frame = source.read()
        assert source.clock.now_ns() == frame.t_mono_ns


@pytest.mark.parametrize("kwargs", [
    dict(camera_ids=()),
    dict(camera_ids=("cam_a", "cam_a")),
    dict(jitter_ns=round(1e9 / 30)),
    dict(fps=0),
    dict(num_frames=-1),
    dict(drops={"cam_x": [0]}),
    dict(start_offsets_ns={"cam_a": -1}),
    dict(width=1, height=1, channels=1),
])
def test_invalid_parameters_are_rejected(kwargs):
    with pytest.raises(ValueError):
        SyntheticSource(**kwargs)


def test_read_requires_open():
    with pytest.raises(RuntimeError):
        SyntheticSource().read()
