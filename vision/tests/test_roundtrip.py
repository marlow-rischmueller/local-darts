"""Aufnahme → Replay: Reihenfolge, Bilddaten, Zeitstempel und Metadaten."""

import numpy as np

import localdarts_vision
from helpers import FIXED_UTC, THREE_CAMS, fixed_wall_clock, read_json, read_lines
from localdarts_vision.recording import (
    CameraInfo,
    Frame,
    Recorder,
    ReplaySource,
    SyntheticSource,
    record,
)
from localdarts_vision.recording.synthetic import SimulatedClock


def _replay_all(session_dir):
    with ReplaySource(session_dir) as replay:
        return list(replay)


def _source_frames(**kwargs):
    with SyntheticSource(**kwargs) as source:
        return list(source)


def test_single_camera_roundtrip(make_recording):
    session_dir, source = make_recording(camera_ids=("cam_a",), num_frames=12)
    frames = _replay_all(session_dir)

    assert [(f.camera_id, f.index) for f in frames] == [("cam_a", i) for i in range(12)]
    for f in frames:
        assert f.ok
        assert f.t_mono_ns == source.timestamp_ns("cam_a", f.index)
        np.testing.assert_array_equal(f.image, source.expected_image("cam_a", f.index))
        assert SyntheticSource.decode_marker(f.image) == (0, f.index)


def test_three_camera_roundtrip_matches_original_stream(make_recording):
    kwargs = dict(camera_ids=THREE_CAMS, num_frames=15, seed=3, jitter_ns=4_000_000,
                  start_offsets_ns={"cam_b": 7_000_000, "cam_c": 11_000_000})
    session_dir, _ = make_recording(**kwargs)
    original = _source_frames(**kwargs)
    replayed = _replay_all(session_dir)

    assert [(f.camera_id, f.index, f.t_mono_ns, f.status) for f in replayed] == \
           [(f.camera_id, f.index, f.t_mono_ns, f.status) for f in original]
    for orig, rep in zip(original, replayed):
        assert rep.image.dtype == np.uint8 and rep.image.shape == (48, 64, 3)
        np.testing.assert_array_equal(rep.image, orig.image)


def test_order_is_time_order_and_per_camera_contiguous(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=10, jitter_ns=9_000_000,
                                    start_offsets_ns={"cam_c": 2_000_000})
    frames = _replay_all(session_dir)
    times = [f.t_mono_ns for f in frames]
    assert times == sorted(times)
    for cam in THREE_CAMS:
        assert [f.index for f in frames if f.camera_id == cam] == list(range(10))


def test_png_storage_preserves_arbitrary_pixel_data_exactly(data_root):
    rng = np.random.default_rng(42)
    color = rng.integers(0, 256, size=(31, 17, 3), dtype=np.uint8)
    color[0, 0] = (0, 0, 0)
    color[-1, -1] = (255, 255, 255)
    gray = np.tile(np.arange(256, dtype=np.uint8), (5, 1))
    cams = [CameraInfo("color", 17, 31, 3), CameraInfo("gray", 256, 5, 1)]
    clock = SimulatedClock(0)

    for compression in (0, 9):
        with Recorder(data_root, cams, clock, session_id=f"exact-{compression}",
                      png_compression=compression) as rec:
            rec.write(Frame("color", 0, 10, color))
            rec.write(Frame("gray", 0, 20, gray))
        frames = {f.camera_id: f for f in _replay_all(rec.session_dir)}
        np.testing.assert_array_equal(frames["color"].image, color)
        np.testing.assert_array_equal(frames["gray"].image, gray)
        assert frames["gray"].image.shape == (5, 256)


def test_grayscale_synthetic_roundtrip(make_recording):
    session_dir, source = make_recording(camera_ids=("mono",), channels=1, num_frames=3)
    for f in _replay_all(session_dir):
        assert f.image.ndim == 2
        np.testing.assert_array_equal(f.image, source.expected_image("mono", f.index))


def test_timestamps_monotonic_and_relative_to_session_start(make_recording):
    start = 5_000_000_000
    session_dir, source = make_recording(camera_ids=THREE_CAMS, num_frames=6, start_ns=start,
                                         jitter_ns=1_000_000)
    replay = ReplaySource(session_dir)
    assert replay.session.t0_mono_ns == start
    for entry in replay.entries():
        assert entry.t_mono_ns == source.timestamp_ns(entry.camera_id, entry.index)
        assert entry.t_rel_ns == entry.t_mono_ns - start == replay.session.t_rel_ns(entry.t_mono_ns)

    header, first = read_lines(session_dir / "cam_a" / "frames.csv")[:2]
    assert header == "frame_index,status,t_mono_ns,t_rel_ns,file"
    t_first = source.timestamp_ns("cam_a", 0)
    assert first == f"0,ok,{t_first},{t_first - start},cam_a/00000000.png"


def test_session_metadata_is_complete_and_correct(make_recording):
    session_dir, _ = make_recording(session_id="meta-check", camera_ids=THREE_CAMS,
                                    num_frames=4, fps=25.0, seed=9, drops={"cam_c": [1]})
    meta = read_json(session_dir / "session.json")

    assert meta["format"] == "localdarts-recording"
    assert meta["format_version"] == 1
    assert meta["session_id"] == "meta-check" == session_dir.name
    assert meta["status"] == "complete"
    assert meta["purpose"] == "reference"
    assert meta["created_utc"] == "2026-10-18T16:03:12.123456Z"
    assert meta["closed_utc"] == "2026-10-18T16:03:12.123456Z"
    assert meta["clock"] == {"source": "synthetic", "unit": "ns", "t0_mono_ns": 0,
                             "details": {"simulated": True}}
    assert meta["tool"]["name"] == "localdarts-vision"
    assert meta["tool"]["version"] == localdarts_vision.__version__
    assert set(meta["host"]) >= {"os", "os_release", "machine", "python", "numpy", "opencv"}

    assert [c["id"] for c in meta["cameras"]] == list(THREE_CAMS)
    cam_c = meta["cameras"][2]
    assert (cam_c["width"], cam_c["height"], cam_c["pixel_format"]) == (64, 48, "bgr24")
    assert cam_c["fps_nominal"] == 25.0
    assert cam_c["device"] == {"kind": "synthetic"}
    assert cam_c["requested"] == {"width": 64, "height": 48, "fps": 25.0}
    assert cam_c["parameters"]["seed"] == 9
    assert cam_c["storage"] == {"format": "png", "lossless": True, "png_compression": 3,
                                "dir": "cam_c", "index": "cam_c/frames.csv"}
    assert cam_c["frames"]["total"] == 4 and cam_c["frames"]["missing"] == 1

    info = ReplaySource(session_dir).session
    assert info.session_id == "meta-check"
    assert info.created_utc == FIXED_UTC
    assert info.camera_ids == THREE_CAMS
    assert info.cameras[2].info.fps_nominal == 25.0


def test_replay_is_repeatable(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=3)
    replay = ReplaySource(session_dir)
    with replay:
        first = [(f.camera_id, f.index) for f in replay]
    with replay:
        second = [(f.camera_id, f.index) for f in replay]
    assert first == second and len(first) == 9


def test_replay_can_be_recorded_again_identically(make_recording, data_root):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=5, jitter_ns=2_000_000,
                                    drops={"cam_a": [2]})
    copy_dir = record(ReplaySource(session_dir), data_root, session_id="copy",
                      wall_clock=fixed_wall_clock)
    original, copy = ReplaySource(session_dir), ReplaySource(copy_dir)
    assert copy.entries() == original.entries()
    for a, b in zip(_replay_all(session_dir), _replay_all(copy_dir)):
        assert (a.camera_id, a.index, a.t_mono_ns, a.status) == \
               (b.camera_id, b.index, b.t_mono_ns, b.status)
        if a.ok:
            np.testing.assert_array_equal(a.image, b.image)


def test_max_frames_limits_recording(data_root):
    session_dir = record(SyntheticSource(THREE_CAMS, num_frames=10), data_root,
                         session_id="limited", max_frames=7)
    assert len(ReplaySource(session_dir).entries()) == 7
