"""Beschädigte, unvollständige oder manipulierte Aufnahmen führen zu klaren Fehlern."""

import numpy as np
import pytest

from helpers import THREE_CAMS, fixed_wall_clock, read_json, read_lines, write_json, write_lines
from localdarts_vision.recording import (
    IncompleteRecordingError,
    Recorder,
    RecordingFormatError,
    ReplaySource,
    SyntheticSource,
)
from localdarts_vision.recording.format import encode_png


@pytest.fixture
def session_dir(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=4)
    return session_dir


def _edit_session(session_dir, edit):
    path = session_dir / "session.json"
    meta = read_json(path)
    edit(meta)
    write_json(path, meta)


def _edit_index(session_dir, edit, cam="cam_a"):
    path = session_dir / cam / "frames.csv"
    lines = read_lines(path)
    write_lines(path, edit(lines))


def _replay_all(session_dir):
    with ReplaySource(session_dir) as replay:
        return list(replay)


# --- session.json --------------------------------------------------------------------------

def test_missing_session_file(session_dir):
    (session_dir / "session.json").unlink()
    with pytest.raises(RecordingFormatError, match="session.json fehlt"):
        ReplaySource(session_dir)


def test_truncated_session_json(session_dir):
    path = session_dir / "session.json"
    path.write_bytes(path.read_bytes()[:50])
    with pytest.raises(RecordingFormatError, match="kein gültiges UTF-8-JSON"):
        ReplaySource(session_dir)


def test_unsupported_format_version(session_dir):
    _edit_session(session_dir, lambda m: m.update(format_version=2))
    with pytest.raises(RecordingFormatError, match="Formatversion 2"):
        ReplaySource(session_dir)


@pytest.mark.parametrize("field", ["clock", "cameras", "created_utc", "session_id", "purpose"])
def test_missing_required_field(session_dir, field):
    _edit_session(session_dir, lambda m: m.pop(field))
    with pytest.raises(RecordingFormatError, match=field):
        ReplaySource(session_dir)


@pytest.mark.parametrize("edit", [
    lambda m: m.update(status="paused"),
    lambda m: m.update(format="something-else"),
    lambda m: m["clock"].update(t0_mono_ns="0"),
    lambda m: m["clock"].update(unit="ms"),
    lambda m: m["cameras"][0].update(width=True),
    lambda m: m["cameras"][0].update(pixel_format="rgb48"),
    lambda m: m["cameras"][1].update(id="cam_a"),
    lambda m: m["cameras"][0]["storage"].update(format="mjpeg-avi"),
    lambda m: m["cameras"][0]["storage"].update(lossless=False),
    lambda m: m["cameras"][0].update(frames=None),
])
def test_invalid_metadata_values(session_dir, edit):
    _edit_session(session_dir, edit)
    with pytest.raises(RecordingFormatError):
        ReplaySource(session_dir)


# --- frames.csv ----------------------------------------------------------------------------

def test_missing_index_file(session_dir):
    (session_dir / "cam_b" / "frames.csv").unlink()
    with pytest.raises(RecordingFormatError, match="Indexdatei fehlt: cam_b/frames.csv"):
        ReplaySource(session_dir)


def test_removed_index_row_is_detected_as_gap(session_dir):
    _edit_index(session_dir, lambda lines: lines[:2] + lines[3:])
    with pytest.raises(RecordingFormatError, match="Lücke"):
        ReplaySource(session_dir)


def test_truncated_index_of_complete_session_is_detected(session_dir):
    _edit_index(session_dir, lambda lines: lines[:-1])
    with pytest.raises(RecordingFormatError, match="unvollständig/verändert"):
        ReplaySource(session_dir)


def test_partial_last_line_of_complete_session_is_rejected(session_dir):
    path = session_dir / "cam_a" / "frames.csv"
    lines = read_lines(path)
    write_lines(path, lines[:-1] + [lines[-1][:5]], trailing_newline=False)
    with pytest.raises(RecordingFormatError, match="letzte Zeile ist unvollständig"):
        ReplaySource(session_dir)


def test_index_with_crlf_line_endings_is_rejected(session_dir):
    path = session_dir / "cam_a" / "frames.csv"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    with pytest.raises(RecordingFormatError, match="Kopfzeile"):
        ReplaySource(session_dir)


@pytest.mark.parametrize("edit", [
    lambda lines: ["index,status"] + lines[1:],                         # Kopfzeile
    lambda lines: lines[:1] + [lines[1] + ",extra"] + lines[2:],        # Spaltenzahl
    lambda lines: lines[:1] + [lines[1].replace("0,ok,", "x,ok,", 1)] + lines[2:],
    lambda lines: lines[:1] + [lines[1].replace(",ok,", ",broken,")] + lines[2:],
    lambda lines: lines[:1] + [_with_t_rel(lines[1], 123)] + lines[2:],  # t_rel inkonsistent
    lambda lines: lines[:1] + [lines[2].replace("1,", "0,", 1), lines[1].replace("0,", "1,", 1)]
    + lines[3:],                                                         # Zeit rückwärts
    lambda lines: lines[:1] + [lines[1].replace("cam_a/", "cam_b/")] + lines[2:],
])
def test_malformed_index_rows(session_dir, edit):
    _edit_index(session_dir, edit)
    with pytest.raises(RecordingFormatError):
        ReplaySource(session_dir)


def _with_t_rel(line, value):
    parts = line.split(",")
    parts[3] = str(value)
    return ",".join(parts)


# --- Bilddateien -----------------------------------------------------------------------------

def test_missing_image_file_is_an_error_not_a_missing_frame(session_dir):
    (session_dir / "cam_b" / "00000001.png").unlink()
    replay = ReplaySource(session_dir)  # Index ist intakt
    with pytest.raises(RecordingFormatError, match="Bilddatei fehlt: cam_b/00000001.png"):
        _replay_all(session_dir)
    assert replay.entries("cam_b")[1].status == "ok"


@pytest.mark.parametrize("damage", [
    lambda data: data[: len(data) // 2],                     # abgeschnitten
    lambda data: b"\x89PNG garbage" + bytes(100),            # kein PNG
    lambda data: b"",                                        # leer
    lambda data: data[:60] + bytes([data[60] ^ 0xFF]) + data[61:],  # einzelnes Byte gekippt
])
def test_damaged_image_file_raises(session_dir, damage):
    path = session_dir / "cam_c" / "00000002.png"
    path.write_bytes(damage(path.read_bytes()))
    with pytest.raises(RecordingFormatError, match="cam_c/00000002.png"):
        _replay_all(session_dir)


def test_image_with_wrong_dimensions_raises(session_dir):
    other = np.zeros((10, 10, 3), dtype=np.uint8)
    (session_dir / "cam_a" / "00000000.png").write_bytes(encode_png(other))
    with pytest.raises(RecordingFormatError, match="statt"):
        _replay_all(session_dir)


# --- unvollständige Sitzung (Absturz während der Aufnahme) ------------------------------------

def test_crashed_recording_requires_explicit_opt_in(data_root):
    source = SyntheticSource(THREE_CAMS, num_frames=5)
    recorder = Recorder(data_root, source.cameras, source.clock, session_id="crash",
                        wall_clock=fixed_wall_clock)
    with source:
        recorder.open()
        try:
            for frame in list(source)[:7]:
                recorder.write(frame)
            # Absturzzustand: kein close(); zusätzlich halb geschriebene Indexzeile.
            with open(recorder.session_dir / "cam_a" / "frames.csv", "a", encoding="utf-8",
                      newline="") as fh:
                fh.write("3,ok,99")

            with pytest.raises(IncompleteRecordingError):
                ReplaySource(recorder.session_dir)
            replay = ReplaySource(recorder.session_dir, allow_incomplete=True)
            assert replay.session.status == "recording"
            assert [len(replay.entries(c)) for c in THREE_CAMS] == [3, 2, 2]
            with replay:
                assert all(f.ok for f in replay)
        finally:
            recorder.close()
