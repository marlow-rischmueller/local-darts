"""Verhalten des Recorders bei gültigen und ungültigen Eingaben."""

import re

import numpy as np
import pytest

from helpers import fixed_wall_clock, read_json
from localdarts_vision.recording import (
    CameraInfo,
    Frame,
    PerfCounterClock,
    Recorder,
    RecordingError,
    ReplaySource,
)
from localdarts_vision.recording.recorder import new_session_id
from localdarts_vision.recording.synthetic import SimulatedClock

CAMS = [CameraInfo("cam_a", 4, 3), CameraInfo("cam_b", 4, 3)]


def _image(value=0):
    return np.full((3, 4, 3), value, dtype=np.uint8)


@pytest.fixture
def recorder(data_root):
    rec = Recorder(data_root, CAMS, SimulatedClock(100), session_id="rec",
                   wall_clock=fixed_wall_clock)
    rec.open()
    yield rec
    rec.close()


def test_status_is_recording_while_open_and_complete_after_close(recorder):
    meta_path = recorder.session_dir / "session.json"
    assert read_json(meta_path)["status"] == "recording"
    recorder.write(Frame("cam_a", 0, 100, _image()))
    recorder.close()
    meta = read_json(meta_path)
    assert meta["status"] == "complete"
    assert meta["cameras"][0]["frames"] == {"total": 1, "missing": 0,
                                            "t_rel_first_ns": 0, "t_rel_last_ns": 0}
    assert meta["cameras"][1]["frames"]["total"] == 0


def test_existing_session_directory_is_never_overwritten(recorder, data_root):
    again = Recorder(data_root, CAMS, SimulatedClock(0), session_id="rec")
    with pytest.raises(FileExistsError):
        again.open()


@pytest.mark.parametrize("frame", [
    Frame("cam_x", 0, 100, _image()),                     # unbekannte Kamera
    Frame("cam_a", 1, 100, _image()),                     # Bildnummer übersprungen
    Frame("cam_a", 0, 99, _image()),                      # vor Sitzungsbeginn
    Frame("cam_a", 0, 100, np.zeros((3, 4), np.uint8)),   # falsche Form
    Frame("cam_a", 0, 100, _image().astype(np.uint16)),   # falscher Datentyp
    Frame("cam_a", 0, 100, None),                         # ok ohne Bild
    Frame("cam_a", 0, 100, _image(), "missing"),          # fehlend mit Bild
    Frame("cam_a", 0, 100, None, "lost"),                 # unbekannter Status
])
def test_invalid_frames_are_rejected(recorder, frame):
    with pytest.raises(ValueError):
        recorder.write(frame)


def test_backwards_timestamp_is_rejected(recorder):
    recorder.write(Frame("cam_a", 0, 200, _image()))
    with pytest.raises(ValueError, match="rückwärts"):
        recorder.write(Frame("cam_a", 1, 150, _image()))


def test_write_after_close_fails(recorder):
    recorder.close()
    with pytest.raises(RecordingError):
        recorder.write(Frame("cam_a", 0, 100, _image()))


def test_error_during_recording_marks_session_aborted_but_readable(data_root):
    with pytest.raises(ValueError):
        with Recorder(data_root, CAMS, SimulatedClock(0), session_id="abort") as rec:
            rec.write(Frame("cam_a", 0, 10, _image(1)))
            rec.write(Frame("cam_b", 0, 12, None, "missing"))
            rec.write(Frame("cam_a", 5, 20, _image(2)))
    replay = ReplaySource(rec.session_dir)
    assert replay.session.status == "aborted"
    with replay:
        assert [(f.camera_id, f.index, f.status) for f in replay] == \
               [("cam_a", 0, "ok"), ("cam_b", 0, "missing")]


def test_no_temporary_files_remain(recorder):
    for i in range(3):
        recorder.write(Frame("cam_a", i, 100 + i, _image(i)))
    recorder.close()
    assert not list(recorder.session_dir.rglob("*.tmp"))


@pytest.mark.parametrize("kwargs", [
    dict(cameras=[]),
    dict(cameras=[CameraInfo("cam_a", 4, 3), CameraInfo("cam_a", 4, 3)]),
    dict(purpose="training"),
    dict(png_compression=10),
    dict(session_id="../escape"),
])
def test_invalid_recorder_configuration(data_root, kwargs):
    args = dict(cameras=CAMS, clock=SimulatedClock(0)) | kwargs
    with pytest.raises(ValueError):
        Recorder(data_root, **args)


def test_generated_session_id_format():
    sid = new_session_id(fixed_wall_clock())
    assert re.fullmatch(r"20261018T160312Z-[0-9a-f]{8}", sid)


def test_perf_counter_clock_is_monotonic():
    clock = PerfCounterClock()
    a, b = clock.now_ns(), clock.now_ns()
    assert b >= a
    assert clock.describe()["monotonic"] is True


# D1 (23.11.2026): Ein Abbruch (Strg+C) an jeder Stelle von write() hinterlässt eine prüfbare Sitzung:
# Bild, Indexzeile, Zähler und Prüfsumme in session.json passen zusammen; kein Frame doppelt oder halb.
@pytest.mark.parametrize("where,expected_total", [
    ("before_image", 1), ("after_image", 2), ("after_row", 2), ("in_booking", 2), ("after_booking", 2),
])
def test_interrupt_anywhere_in_write_leaves_consistent_session(data_root, monkeypatch, where, expected_total):
    from localdarts_vision.recording import recorder as recorder_module
    from localdarts_vision.recording import verify_session
    from localdarts_vision.recording.format import SequenceDigest

    armed = {"on": False}

    def trip():
        if armed["on"]:
            armed["on"] = False
            raise KeyboardInterrupt

    original_atomic = recorder_module.write_bytes_atomic
    original_row = Recorder._write_row
    original_book = Recorder._book
    original_advanced = SequenceDigest.advanced.__func__

    def atomic(path, data):
        if where == "before_image":
            trip()
        original_atomic(path, data)
        if where == "after_image":
            trip()

    def row(self, cam, frame, file_rel):
        original_row(self, cam, frame, file_rel)
        if where == "after_row":
            trip()

    def advanced(cls, h, frame):
        if where == "in_booking":
            trip()
        return original_advanced(cls, h, frame)

    def book(self, cam, frame):
        original_book(self, cam, frame)
        if where == "after_booking":
            trip()

    monkeypatch.setattr(recorder_module, "write_bytes_atomic", atomic)
    monkeypatch.setattr(Recorder, "_write_row", row)
    monkeypatch.setattr(SequenceDigest, "advanced", classmethod(advanced))
    monkeypatch.setattr(Recorder, "_book", book)

    with pytest.raises(KeyboardInterrupt):
        with Recorder(data_root, CAMS, SimulatedClock(0), session_id="d1", wall_clock=fixed_wall_clock,
                      sequence_digest=True) as rec:
            rec.write(Frame("cam_a", 0, 10, _image(1)))
            rec.write(Frame("cam_b", 0, 11, None, "missing"))
            armed["on"] = True
            rec.write(Frame("cam_a", 1, 20, _image(2)))
    meta = read_json(rec.session_dir / "session.json")
    assert meta["status"] == "aborted"
    assert meta["cameras"][0]["frames"]["total"] == expected_total
    report = verify_session(rec.session_dir)
    assert report.ok, report.errors
