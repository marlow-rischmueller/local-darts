"""Prüfsumme, Erfassungsstatistik und vollständige Prüfung (`verify_session`)."""

import shutil

import numpy as np
import pytest

from helpers import THREE_CAMS, fixed_wall_clock, read_json, read_lines, write_json, write_lines
from localdarts_vision.recording import (
    Frame,
    RecordingFormatError,
    ReplaySource,
    SequenceDigest,
    SyntheticSource,
    record,
    verify_session,
)


@pytest.fixture
def digest_recording(data_root):
    source = SyntheticSource(THREE_CAMS, num_frames=6, jitter_ns=1_000_000, drops={"cam_b": [2]})
    session_dir = record(source, data_root, session_id="digest", wall_clock=fixed_wall_clock,
                         sequence_digest=True)
    return session_dir, source


def test_digest_is_stored_and_matches_original_frames(digest_recording):
    session_dir, source = digest_recording
    digest = SequenceDigest(THREE_CAMS)
    with source:
        for frame in source:
            digest.update(frame)
    meta = read_json(session_dir / "session.json")
    assert meta["sequence_digest"] == {"algorithm": "sha256-frames-v1",
                                       "cameras": digest.hexdigests()}
    assert ReplaySource(session_dir).session.sequence_digest == digest.hexdigests()


def test_digest_is_off_by_default_and_old_sessions_stay_valid(make_recording):
    session_dir, _ = make_recording()
    meta = read_json(session_dir / "session.json")
    assert "sequence_digest" not in meta and "capture" not in meta
    report = verify_session(session_dir)
    assert report.ok
    assert any("keine Prüfsumme" in w for w in report.warnings)
    assert report.cameras["cam_a"].digest_match is None


def test_digest_depends_on_order_time_status_and_pixels():
    img = np.zeros((2, 2, 3), np.uint8)
    variants = [
        [Frame("c", 0, 10, img), Frame("c", 1, 20, img)],
        [Frame("c", 0, 10, img), Frame("c", 1, 21, img)],               # Zeit
        [Frame("c", 0, 10, img), Frame("c", 1, 20, None, "missing")],   # Status
        [Frame("c", 0, 10, img), Frame("c", 1, 20, img + 1)],           # Pixel
        [Frame("c", 1, 20, img), Frame("c", 0, 10, img)],               # Reihenfolge
    ]
    values = set()
    for frames in variants:
        d = SequenceDigest(["c"])
        for f in frames:
            d.update(f)
        values.add(d.hexdigests()["c"])
    assert len(values) == len(variants)


def test_verify_accepts_valid_recording(digest_recording):
    session_dir, _ = digest_recording
    report = verify_session(session_dir)
    assert report.ok, report.errors
    assert report.warnings == []
    assert {c: (k.total, k.ok, k.missing, k.digest_match) for c, k in report.cameras.items()} == {
        "cam_a": (6, 6, 0, True), "cam_b": (6, 5, 1, True), "cam_c": (6, 6, 0, True)}


def test_verify_detects_swapped_images_via_digest(digest_recording):
    session_dir, _ = digest_recording
    a, b = session_dir / "cam_a" / "00000001.png", session_dir / "cam_a" / "00000002.png"
    tmp = a.with_suffix(".swap")
    a.rename(tmp)
    b.rename(a)
    tmp.rename(b)
    report = verify_session(session_dir)
    assert not report.ok
    assert any("cam_a: Prüfsumme stimmt nicht" in e for e in report.errors)
    assert report.cameras["cam_b"].digest_match is True


def test_verify_collects_all_image_errors(digest_recording):
    session_dir, _ = digest_recording
    (session_dir / "cam_a" / "00000001.png").write_bytes(b"kaputt")
    (session_dir / "cam_c" / "00000004.png").unlink()
    report = verify_session(session_dir)
    assert not report.ok
    assert any("00000001.png" in e for e in report.errors)
    assert any("Bilddatei fehlt: cam_c/00000004.png" in e for e in report.errors)


def test_verify_reports_format_errors(digest_recording):
    session_dir, _ = digest_recording
    index = session_dir / "cam_b" / "frames.csv"
    lines = read_lines(index)
    write_lines(index, lines[:3] + lines[4:])  # Zeile entfernt → Lücke
    report = verify_session(session_dir)
    assert not report.ok and report.session is None
    assert "Lücke" in report.errors[0]


def test_verify_flags_unexpected_files_and_directories(digest_recording):
    session_dir, _ = digest_recording
    (session_dir / "cam_a" / "fremd.png").write_bytes(b"x")
    (session_dir / "extra").mkdir()
    (session_dir / ".DS_Store").write_bytes(b"")
    report = verify_session(session_dir)
    assert "unerwartete Datei: cam_a/fremd.png" in report.errors
    assert "unerwartetes Verzeichnis: extra" in report.errors
    assert any(".DS_Store" in w for w in report.warnings)


def test_orphan_files_of_aborted_session_are_only_warnings(digest_recording):
    session_dir, _ = digest_recording
    meta = read_json(session_dir / "session.json")
    meta["status"] = "aborted"
    write_json(session_dir / "session.json", meta)
    (session_dir / "cam_a" / "00000099.png.tmp").write_bytes(b"x")
    report = verify_session(session_dir)
    assert report.ok, report.errors
    assert any("00000099.png.tmp" in w for w in report.warnings)
    assert any("aborted" in w for w in report.warnings)


def test_incomplete_session_needs_allow_incomplete(digest_recording):
    session_dir, _ = digest_recording
    meta = read_json(session_dir / "session.json")
    meta["status"] = "recording"
    write_json(session_dir / "session.json", meta)
    assert not verify_session(session_dir).ok
    assert verify_session(session_dir, allow_incomplete=True).ok


def test_capture_summary_is_checked_against_index(digest_recording):
    session_dir, _ = digest_recording
    meta = read_json(session_dir / "session.json")
    meta["capture"] = {"cameras": {
        cam: {"delivered": {"ok": 6, "read_failed": 0, "invalid_frame": 0, "buffer_full": 0}}
        for cam in THREE_CAMS}}
    write_json(session_dir / "session.json", meta)
    report = verify_session(session_dir)
    assert [e for e in report.errors if e.startswith("cam_b: Erfassung meldet 6 Frames (6 ok)")]
    assert len(report.errors) == 1


@pytest.mark.parametrize("bad", [
    "abc",
    {"algorithm": "md5", "cameras": {}},
    {"algorithm": "sha256-frames-v1", "cameras": {"cam_a": "0" * 64}},       # Kameras fehlen
    {"algorithm": "sha256-frames-v1", "cameras": dict.fromkeys(THREE_CAMS, "zu kurz")},
])
def test_invalid_digest_field_is_a_format_error(digest_recording, bad):
    session_dir, _ = digest_recording
    meta = read_json(session_dir / "session.json")
    meta["sequence_digest"] = bad
    write_json(session_dir / "session.json", meta)
    with pytest.raises(RecordingFormatError, match="sequence_digest"):
        ReplaySource(session_dir)


def test_invalid_capture_field_is_a_format_error(digest_recording):
    session_dir, _ = digest_recording
    meta = read_json(session_dir / "session.json")
    meta["capture"] = [1, 2]
    write_json(session_dir / "session.json", meta)
    with pytest.raises(RecordingFormatError, match="capture"):
        ReplaySource(session_dir)


def test_moved_recording_still_verifies(digest_recording, tmp_path):
    session_dir, _ = digest_recording
    target = tmp_path / "anderer Ort mit Ümlaut" / "kopie"
    shutil.copytree(session_dir, target)
    assert verify_session(target).ok
