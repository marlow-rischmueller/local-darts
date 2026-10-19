"""Nur relative, plattformneutrale Pfade; Aufnahmen sind verschiebbar."""

import csv
import json
import re
import shutil
from pathlib import Path

import numpy as np
import pytest

from helpers import THREE_CAMS, fixed_wall_clock, read_json, read_lines, write_lines
from localdarts_vision.recording import RecordingFormatError, ReplaySource, SyntheticSource, record
from localdarts_vision.recording.format import check_relative_path, resolve_relative_path
from localdarts_vision.recording.model import validate_camera_id, validate_session_id

_ABSOLUTE = re.compile(r"^(/|~|[A-Za-z]:|\\\\)")


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def test_metadata_and_index_contain_only_relative_paths(make_recording, tmp_path):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=3, drops={"cam_b": [1]})
    text = (session_dir / "session.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text and str(Path.home()) not in text
    for value in _strings(json.loads(text)):
        assert not _ABSOLUTE.match(value), value
        assert "\\" not in value, value

    meta = read_json(session_dir / "session.json")
    for cam in meta["cameras"]:
        check_relative_path(cam["storage"]["dir"])
        check_relative_path(cam["storage"]["index"])
        index_text = (session_dir / cam["storage"]["index"]).read_text(encoding="utf-8")
        assert str(tmp_path) not in index_text
        for row in csv.DictReader(index_text.splitlines()):
            if row["status"] == "ok":
                assert check_relative_path(row["file"]).parts[0] == cam["id"]


def test_index_and_metadata_use_lf_line_endings_on_every_os(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=3, drops={"cam_b": [1]})
    for rel in ["session.json", *(f"{c}/frames.csv" for c in THREE_CAMS)]:
        data = (session_dir / rel).read_bytes()
        assert b"\r" not in data, rel
        assert data.endswith(b"\n"), rel


def test_session_directory_contains_exactly_the_referenced_files(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=3, drops={"cam_b": [1]})
    replay = ReplaySource(session_dir)
    expected = {"session.json"} | {f"{c}/frames.csv" for c in THREE_CAMS}
    expected |= {e.file for e in replay.entries() if e.status == "ok"}
    actual = {p.relative_to(session_dir).as_posix() for p in session_dir.rglob("*") if p.is_file()}
    assert actual == expected


def test_moved_recording_replays_identically(make_recording, tmp_path):
    session_dir, source = make_recording(camera_ids=THREE_CAMS, num_frames=3)
    moved = tmp_path / "anderer Ort" / "kopie"
    shutil.copytree(session_dir, moved)
    shutil.rmtree(session_dir)
    with ReplaySource(moved) as replay:
        frames = list(replay)
    assert len(frames) == 9
    for f in frames:
        np.testing.assert_array_equal(f.image, source.expected_image(f.camera_id, f.index))


def test_non_ascii_and_space_in_data_root(tmp_path):
    root = tmp_path / "Aufnahmen äöü ß – Test"
    session_dir = record(SyntheticSource(num_frames=2), root, session_id="umlaut",
                         wall_clock=fixed_wall_clock)
    with ReplaySource(session_dir) as replay:
        assert [f.index for f in replay] == [0, 1]


def test_resolved_paths_use_native_separators(tmp_path):
    assert resolve_relative_path(tmp_path, "cam_a/00000000.png") == tmp_path / "cam_a" / "00000000.png"


@pytest.mark.parametrize("rel", ["cam_a", "cam_a/frames.csv", "cam_b/00000001.png"])
def test_valid_relative_paths(rel):
    assert check_relative_path(rel).as_posix() == rel


@pytest.mark.parametrize("rel", [
    "", "/etc/passwd", "/Users/x/rec", "C:/Users/x", "C:\\Users\\x", "c:frames.csv",
    "\\\\server\\share\\x.png", "cam_a\\00000000.png", "../x.png", "cam_a/../../x.png",
    "./cam_a", "cam_a//x.png", "cam_a/", "~/rec", "cam a/x.png", "cam_a/x.png:stream", None, 5,
])
def test_unsafe_paths_are_rejected(rel):
    with pytest.raises(RecordingFormatError):
        check_relative_path(rel)


def test_unsafe_path_in_index_is_rejected_on_open(make_recording):
    session_dir, _ = make_recording(num_frames=2)
    index = session_dir / "cam_a" / "frames.csv"
    write_lines(index, [line.replace("cam_a/00000001.png", "/tmp/x.png")
                        for line in read_lines(index)])
    with pytest.raises(RecordingFormatError, match="nicht relativ"):
        ReplaySource(session_dir)


def test_unsafe_storage_dir_in_metadata_is_rejected(make_recording):
    session_dir, _ = make_recording(num_frames=1)
    path = session_dir / "session.json"
    meta = read_json(path)
    meta["cameras"][0]["storage"]["dir"] = "C:\\recordings\\cam_a"
    path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(RecordingFormatError):
        ReplaySource(session_dir)


@pytest.mark.parametrize("cam_id", ["cam_a", "links", "c1", "board-left_2"])
def test_valid_camera_ids(cam_id):
    assert validate_camera_id(cam_id) == cam_id


@pytest.mark.parametrize("cam_id", ["", "Cam_A", "con", "NUL", "com1", "lpt9", "a/b", "../a",
                                    "a.b", "_a", "a" * 33, "kamera ä", None])
def test_invalid_camera_ids(cam_id):
    with pytest.raises(ValueError):
        validate_camera_id(cam_id)


@pytest.mark.parametrize("sid", ["", "a/b", "..", "aux", "x" * 65, "C:x"])
def test_invalid_session_ids(sid):
    with pytest.raises(ValueError):
        validate_session_id(sid)
