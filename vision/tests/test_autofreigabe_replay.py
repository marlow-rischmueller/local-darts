from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import autofreigabe_replay as replay


@pytest.fixture
def label_dir(tmp_path):
    directory = tmp_path / "labels"
    directory.mkdir()
    (directory / "cases-corrected.json").write_text("[]", encoding="utf-8")
    (directory / "visual-audit.json").write_text("{}", encoding="utf-8")
    (directory / "audit-corrections.json").write_text("[]", encoding="utf-8")
    return directory


@pytest.mark.parametrize("folder", ["reports", "confirmations"])
@pytest.mark.parametrize("match_id", ["A-Match", "z-Match"])
def test_duplicate_match_exports_stop_replay(tmp_path, label_dir, folder, match_id):
    live = tmp_path / "live"
    directory = live / "app" / folder
    directory.mkdir(parents=True)
    legacy_name = f"{match_id}.json"
    hashed_name = f"h.{sha256(match_id.encode('utf-8')).hexdigest()}.json"
    for row_id, name in enumerate((legacy_name, hashed_name)):
        payload = {"match_id": match_id, "darts": [{"capture": {"row_id": row_id}}]}
        (directory / name).write_text(json.dumps(payload), encoding="utf-8")

    rules_path = Path(replay.__file__).with_name("pk16j_truth_rules.json")
    labels, errors = replay.read_label_sources(live, label_dir, rules_path, replay.Sources())
    assert len(errors) == 1
    assert all(part in errors[0] for part in (folder, repr(match_id), legacy_name, hashed_name))
    assert labels is None

    with pytest.raises(SystemExit) as exc:
        replay.run(live, tmp_path / "calibration", label_dir, tmp_path / "output")
    assert errors[0] in str(exc.value)


def test_unique_match_exports_load_as_before(tmp_path, label_dir):
    live = tmp_path / "live"
    reports = {}
    confirmed = {}
    for folder in ("reports", "confirmations"):
        directory = live / "app" / folder
        directory.mkdir(parents=True)
        for match_id in ("match-1", "match-2"):
            if folder == "reports":
                payload = reports[match_id] = {"match_id": match_id}
            else:
                dart = confirmed[match_id] = {"capture": {"row_id": match_id}}
                payload = {"match_id": match_id, "darts": [dart, {}]}
            (directory / f"{match_id}.json").write_text(json.dumps(payload), encoding="utf-8")

    rules_path = Path(replay.__file__).with_name("pk16j_truth_rules.json")
    labels, errors = replay.read_label_sources(live, label_dir, rules_path, replay.Sources())
    assert errors == []
    assert labels == ({}, confirmed, reports, replay.load_rules(rules_path))


@pytest.mark.parametrize("ending", [b"", b"\n"])
def test_capture_journal_only_tolerates_unfinished_final_line(tmp_path, capsys, ending):
    path = tmp_path / "events.jsonl"
    item = {"message": {"capture_ref": {"run_id": tmp_path.name, "capture_id": "capture"}}}
    path.write_bytes((json.dumps(item) + "\n").encode() + b'{"incomplete":' + ending)
    if ending:
        with pytest.raises(ValueError):
            replay.read_journal(path, replay.Sources())
    else:
        assert replay.read_journal(path, replay.Sources()) == {"capture": [item]}
        assert "events.jsonl:2" in capsys.readouterr().err


def make_point(at, generation=0, source_delay=0.0):
    return replay.Point(at, (at - source_delay,) * 3, (generation,) * 3, {})


def make_frames(value=0):
    return {cid: np.full((64, 64, 3), value, dtype=np.uint8) for cid in replay.CAMS}


def make_timeline():
    return replay.Timeline(replay.DetectionMachine(dict.fromkeys(replay.CAMS)))


def test_proxy_accepts_endpoint_comparison_but_gap_restarts_strict_quiet():
    timeline = make_timeline()
    frames = make_frames()
    assert not timeline.step(make_point(0), frames)["proxy"]
    for at in (2, 4, 6):
        assert not timeline.step(make_point(at), frames)["proxy"]
    row = timeline.step(make_point(8), frames)
    assert row["proxy"] and not row["strict"]
    assert not timeline.step(make_point(8.5), frames)["strict"]
    assert timeline.step(make_point(9), frames)["strict"]


def test_unchanged_machine_motion_rule_and_generation_change_restart_quiet():
    timeline = make_timeline()
    quiet = make_frames()
    changed = dict(quiet, S16=np.full_like(quiet["S16"], 20))
    timeline.step(make_point(0), quiet)
    timeline.step(make_point(8), quiet)
    row = timeline.step(make_point(8.5), changed)
    assert row["moved"] == ["S16"] and not row["proxy"]
    assert timeline.step(make_point(9.5), changed)["proxy"]
    assert not timeline.step(make_point(10, generation=1), changed)["settled"]


def test_stale_image_and_non_increasing_source_time_interrupt_evidence():
    timeline = make_timeline()
    frames = make_frames()
    timeline.step(make_point(0), frames)
    assert timeline.step(make_point(8), frames)["proxy"]
    assert not timeline.step(make_point(8.5, source_delay=0.5), frames)["proxy"]
    assert not timeline.step(make_point(10, source_delay=1.01), frames)["usable"]
    assert not timeline.step(make_point(11), frames)["proxy"]


def test_radius_boundaries_and_unknown_do_not_depend_on_veto():
    board, band, outside, _ = replay.ZONE_NAMES
    assert [replay.radius_zone([r, 0]) for r in (170, 170.01, 230, 230.01)] == [board, band, band, outside]
    assert replay.radius_zone(None) == replay.UNKNOWN
    assert replay.field_zone("MISS") == replay.UNKNOWN
    assert replay.field_zone("D20") == replay.ZONE_NAMES[0]
    assert replay.verdict(dict(label=dict(state="Hand"), veto="ok")) == "Fehlannahme"
    assert replay.verdict(dict(label=dict(state="unklar"), veto="ok")) == "Unklar/ok"


def test_conflicting_labels_stay_unknown_and_visual_evidence_overrides_worker():
    weak_empty = replay.Label("leer", "Worker", rank=1)
    verified = replay.Label("belegt", "Sichtprüfung", rank=3)
    assert replay.combine_labels([weak_empty, verified]) == verified
    assert replay.combine_labels([replay.Label("leer", "Nutzer", rank=3), verified]).state == replay.UNKNOWN


def test_latency_includes_veto_runtime_and_requires_a_labelled_empty_success():
    rows = [dict(label=dict(state="leer"), at=1, veto="veto", veto_s=2),
            dict(label=dict(state="unklar"), at=2, veto="ok", veto_s=2),
            dict(label=dict(state="leer"), at=4, veto="ok", veto_s=2)]
    assert replay.latency(rows, False) == 5
    assert replay.latency(rows, True) is None
    rows[-1]["closing_gate"] = dict(status="Archiv-Schlussvergleich ok", at=6.5)
    assert replay.latency(rows, True) == 5.5


def test_journalled_recapture_requires_exact_camera_stamps_and_qualifies_across_archive_gap():
    point = make_point(9)
    measurements = dict(last_at=9, quiet_s=1.01, frames=11,
                        cameras={cid: dict(source_t=9, generation=0) for cid in replay.CAMS})
    cap = dict(capture_id="binding-1-seq-2", detection=dict(kind="reference_recapture", measurements=measurements))
    journal = dict(event_seq=12, direction="prepared_output",
                   message=dict(type="reference_recapture", at=9, measurements=measurements))
    assert replay.historical_quiet(cap, make_point(9, source_delay=0.01), [journal]) is None
    assert replay.historical_quiet(cap, point, []) is None
    point.quiet_evidence.append(replay.historical_quiet(cap, point, [journal]))
    timeline = make_timeline()
    timeline.step(make_point(0), make_frames())
    row = timeline.step(point, make_frames(30))
    assert row["strict"] and row["historical"]
    assert not row["reconstructed"] and not row["proxy"]


def test_board_event_requires_matching_capture_diagnostics():
    point = make_point(9)
    detection = dict(board="LEER", evidence="referenz_bestaetigt", at=9)
    cap = dict(capture_id="binding-1-seq-2", detection=detection)
    journal = dict(event_seq=22, direction="capture", message=dict(type="capture", detection=detection))
    assert replay.historical_quiet(cap, point, [journal])["line"] == 22
    assert replay.historical_quiet(cap, make_point(9.1), [journal]) is None
    assert replay.historical_quiet(cap, point, [dict(journal, direction="prepared_output")]) is None


def test_closing_gate_requires_post_veto_source_times_and_compares_full_frames(monkeypatch):
    from localdarts_vision.calibration import CameraCalibration

    frames = make_frames()
    homography = np.eye(3)
    cal = {cid: CameraCalibration(cid, homography, (64, 64), "", None, "synthetic") for cid in replay.CAMS}
    monkeypatch.setattr(replay, "compensate", lambda *_: SimpleNamespace(homography=homography))
    points = [make_point(9), make_point(9.7, source_delay=0.15), make_point(9.9)]
    for point in points:
        point.bindings.add(1)
    timeline = [dict(usable=True, gap_s=0.7, source_gap_s=0.7, moved=[]) for _ in points]
    monkeypatch.setattr(replay, "read_frames", lambda *_: frames)
    passed = replay.closing_gate(0, points, timeline, frames, 0.6, cal, frames, None)
    assert passed["status"] == "Archiv-Schlussvergleich ok" and passed["at"] == 9.9

    changed = {**frames, "S16": np.full_like(frames["S16"], 255)}
    monkeypatch.setattr(replay, "read_frames", lambda *_: changed)
    rejected = replay.closing_gate(0, points, timeline, frames, 0.6, cal, frames, None)
    assert rejected["status"] == "Vollbildvergleich lehnt ab"
