"""Fehlende Frames bleiben als solche erkennbar und werden nie ersetzt."""

from helpers import THREE_CAMS, read_json
from localdarts_vision.recording import STATUS_MISSING, ReplaySource

PERIOD_NS = round(1e9 / 30)


def test_dropped_frames_are_recorded_and_replayed_as_missing(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=6,
                                    drops={"cam_b": [2, 3]})
    replay = ReplaySource(session_dir)

    cam_b = replay.entries("cam_b")
    assert [e.status for e in cam_b] == ["ok", "ok", "missing", "missing", "ok", "ok"]
    assert [e.file for e in cam_b if e.status == STATUS_MISSING] == ["", ""]
    assert not (session_dir / "cam_b" / "00000002.png").exists()
    assert not (session_dir / "cam_b" / "00000003.png").exists()

    with replay:
        frames = [f for f in replay if f.camera_id == "cam_b"]
    assert [f.index for f in frames] == list(range(6))
    assert [(f.index, f.image is None) for f in frames if not f.ok] == [(2, True), (3, True)]

    meta = read_json(session_dir / "session.json")
    counts = {c["id"]: c["frames"]["missing"] for c in meta["cameras"]}
    assert counts == {"cam_a": 0, "cam_b": 2, "cam_c": 0}


def test_frame_sets_mark_missing_cameras_without_substitution(make_recording):
    session_dir, source = make_recording(camera_ids=THREE_CAMS, num_frames=5,
                                         jitter_ns=2_000_000, drops={"cam_b": [2]})
    sets = list(ReplaySource(session_dir).frame_sets(tolerance_ns=5_000_000))

    assert len(sets) == 5
    for n, fs in enumerate(sets):
        assert {f.index for f in fs.frames.values()} == {n}
        if n == 2:
            assert fs.missing == ("cam_b",) and not fs.complete
            assert fs.frames["cam_b"].image is None
        else:
            assert fs.complete
        for cam, frame in fs.frames.items():
            if frame.ok:
                assert (frame.image == source.expected_image(cam, n)).all()


def test_camera_outside_tolerance_is_reported_missing_not_matched(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=4,
                                    start_offsets_ns={"cam_c": 12_000_000})
    sets = list(ReplaySource(session_dir).frame_sets(tolerance_ns=5_000_000))

    # cam_c liegt 12 ms neben den anderen: eigene Sätze, nie mit cam_a/cam_b kombiniert.
    assert len(sets) == 8
    for fs in sets:
        assert set(fs.frames) in ({"cam_a", "cam_b"}, {"cam_c"})
        assert fs.skew_ns <= 5_000_000
    assert [fs.missing for fs in sets[:2]] == [("cam_c",), ("cam_a", "cam_b")]
    seen = sorted((f.camera_id, f.index) for fs in sets for f in fs.frames.values())
    assert seen == sorted((cam, i) for cam in THREE_CAMS for i in range(4))


def test_large_tolerance_shows_deviation_explicitly(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=3,
                                    start_offsets_ns={"cam_c": 12_000_000})
    sets = list(ReplaySource(session_dir).frame_sets(tolerance_ns=15_000_000))
    assert len(sets) == 3 and all(fs.complete for fs in sets)
    assert all(fs.skew_ns == 12_000_000 and fs.offset_ns("cam_c") == 12_000_000 for fs in sets)
