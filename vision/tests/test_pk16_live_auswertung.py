"""PK-16a: small synthetic audit fixtures, no cameras or external datasets."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3

import pytest


spec = importlib.util.spec_from_file_location(
    "pk16", Path(__file__).parents[1] / "tools" / "pk16_live_auswertung.py")
pk16 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pk16)


def event(seq, kind, **data):
    return {"match_id": "m", "seq": seq, "type": kind, "at": 1000 + seq,
            "command_id": f"c{seq}", "data": data}


def recorded(seq=1, **extra):
    return event(seq, "DART_RECORDED", dart_id="d", visit_id="v1",
                 source="AUTOMATISCH", segment="S20", position=[1, 70], **extra)


def test_acceptance_is_never_ground_truth_and_unfinished_is_unverifiable():
    dart = pk16.reduce_darts([recorded()])[0]
    assert dart["classification"] == 4
    darts = pk16.reduce_darts([recorded(), event(2, "VISIT_FINALIZED", visit_id="v1", via="TAKEOUT")])
    assert darts[0]["classification"] == 3
    assert darts[0]["raw_position_mm"] == [1, 70]
    assert pk16.classify(darts[0], {"independent": False, "reference": "user-click", "scope": "segment"}) == 3
    assert pk16.classify(darts[0], {"independent": True}) == 3
    assert pk16.classify(darts[0], {"independent": True, "reference": "survey:1", "scope": "segment"}) == 1


def test_correction_reset_removal_restore_preserve_history_and_raw_values():
    events = [recorded(), event(2, "DART_CORRECTED", dart_id="d", segment="T20", position=[0, 103]),
              event(3, "DART_CORRECTION_RESET", dart_id="d"),
              event(4, "DART_REMOVED", dart_id="d"), event(5, "DART_RESTORED", dart_id="d"),
              event(6, "VISIT_FINALIZED", visit_id="v1", via="MANUAL_NEXT")]
    dart = pk16.reduce_darts(events)[0]
    assert dart["classification"] == 2  # reset does not erase user intervention
    assert dart["raw_segment"] == dart["effective_segment"] == "S20"
    assert dart["corrected_position_mm"] is None
    assert dart["removed"] is False
    assert len(dart["history"]) == 4
    assert dart["correction_count"] == 1


def test_removed_auto_and_manual_addition_are_not_silently_accepted():
    dart = pk16.reduce_darts([recorded(), event(2, "DART_REMOVED", dart_id="d"),
                              event(3, "VISIT_FINALIZED", visit_id="v1", via="TAKEOUT")])[0]
    assert dart["classification"] == 4
    manual = recorded()
    manual["data"]["source"] = "MANUELL"
    assert pk16.reduce_darts([manual, event(2, "VISIT_FINALIZED", visit_id="v1")])[0]["classification"] == 4


def test_match_scoping_and_correction_without_prior_dart_fails():
    other = recorded()
    other["match_id"] = "other"
    darts = pk16.reduce_darts([recorded(), other, event(2, "DART_CORRECTED", dart_id="d", segment="T20")])
    assert [d["classification"] for d in darts] == [2, 4]
    with pytest.raises(ValueError, match="unknown dart"):
        pk16.reduce_darts([event(1, "DART_CORRECTED", dart_id="missing", segment="T20")])


def test_duplicate_sequences_and_record_ids_fail():
    with pytest.raises(ValueError, match="duplicate"):
        pk16.reduce_darts([recorded(), recorded()])
    with pytest.raises(ValueError, match="duplicate"):
        pk16.reduce_darts([recorded(), recorded(2)])


def test_journal_hash_chain_and_line_evidence(tmp_path):
    path = tmp_path / "events.jsonl"
    first = json.dumps({"event_seq": 1, "at": "2026-11-07T17:00:00Z", "direction": "output",
                        "message": {"type": "hello"}, "prev_sha256": None}) + "\n"
    second = json.dumps({"event_seq": 2, "at": "2026-11-07T17:00:01Z", "direction": "output",
                         "message": {"type": "board", "board": "LEER"},
                         "prev_sha256": hashlib.sha256(first.encode()).hexdigest()}) + "\n"
    path.write_bytes((first + second).encode())
    rows = pk16.read_journal(path, tmp_path)
    assert rows[1]["evidence"] == "events.jsonl:2"
    path.write_bytes((first + second.replace('"event_seq": 2', '"event_seq": 3')).encode())
    with pytest.raises(ValueError, match="sequence"):
        pk16.read_journal(path, tmp_path)
    path.write_bytes((first + second.replace(hashlib.sha256(first.encode()).hexdigest(), "bad")).encode())
    with pytest.raises(ValueError, match="hash"):
        pk16.read_journal(path, tmp_path)
    path.write_bytes((first + '{"broken":\n').encode())
    with pytest.raises(ValueError, match="events.jsonl:2"):
        pk16.read_journal(path, tmp_path)


@pytest.mark.parametrize("tail", [b'{"unfinished":', b'{"text":"\xc3'])
def test_journal_ignores_only_unfinished_tail(tmp_path, capsys, tail):
    path = tmp_path / "events.jsonl"
    first = b'{"event_seq":1,"message":{},"prev_sha256":null}\n'
    path.write_bytes(first + tail)
    assert [row["event_seq"] for row in pk16.read_journal(path, tmp_path)] == [1]
    assert "events.jsonl:2" in capsys.readouterr().err
    path.write_bytes(first + tail + b"\n" + first)
    with pytest.raises(ValueError, match="events.jsonl:2"):
        pk16.read_journal(path, tmp_path)


def test_journal_valid_final_line_without_newline_still_checks_hash(tmp_path):
    path = tmp_path / "events.jsonl"
    path.write_bytes(b'{"event_seq":1,"message":{},"prev_sha256":null}')
    assert len(pk16.read_journal(path, tmp_path)) == 1
    path.write_bytes(b'{"event_seq":1,"message":{},"prev_sha256":"bad"}')
    with pytest.raises(ValueError, match="hash"):
        pk16.read_journal(path, tmp_path)


def test_capture_join_uses_command_id_not_time_or_visit():
    cap = {"context": {"match_id": "m", "command_prefix": "live:boot:1:"}, "seq": 7}
    good = recorded()
    good["command_id"] = "live:boot:1:7"
    distractor = event(2, "COMMAND_REJECTED", reason="not_armed")
    assert pk16.capture_events(cap, [good, distractor]) == [good]
    assert pk16.capture_events({**cap, "seq": 8}, [good]) == []
    unbound = {"context": {"match_id": "m"}, "seq": 7}
    assert pk16.capture_events(unbound, [good]) == []
    assert pk16.unbound_capture_reason(unbound) == "capture_without_game_binding"


def test_sqlite_snapshot_includes_wal_and_preserves_source(tmp_path):
    source = tmp_path / "input"
    output = tmp_path / "output"
    source.mkdir()
    output.mkdir()
    db = source / "localdarts.db"
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("CREATE TABLE events (match_id, seq, type, at, command_id, data_json)")
        conn.execute("INSERT INTO events VALUES ('m', 1, 'MATCH_STARTED', 1, 'c1', '{}')")
        conn.commit()
        before = {p.name: p.read_bytes() for p in source.iterdir()}
        rows = pk16.read_database_snapshot(db, output)
        assert rows[0]["type"] == "MATCH_STARTED"
        assert rows[0]["data"] == {}
        assert before == {p.name: p.read_bytes() for p in source.iterdir()}


def test_output_overlap_holdout_and_escape_rejected(tmp_path):
    source = tmp_path / "input"
    source.mkdir()
    with pytest.raises(ValueError, match="overlap"):
        pk16.validate_roots(source, source / "out")
    with pytest.raises(ValueError, match="overlap"):
        pk16.validate_roots(source, tmp_path)
    with pytest.raises(ValueError, match="holdout"):
        pk16.validate_roots(tmp_path / "datasets" / "main-holdout", tmp_path / "out")
    with pytest.raises(ValueError, match="outside"):
        pk16.inside(source, "../escape.png")


def test_image_metrics_measure_brightness_and_translation_only():
    import cv2
    import numpy as np

    rng = np.random.default_rng(123)
    before = rng.integers(30, 180, (128, 128, 3), dtype=np.uint8)
    after = before + 10
    metrics = pk16.image_metrics(before, after)
    assert metrics["gray_mean_delta"] == pytest.approx(10, abs=0.01)
    shifted = cv2.warpAffine(before, np.float32([[1, 0, 4], [0, 1, -2]]), (128, 128))
    metrics = pk16.image_metrics(before, shifted)
    assert metrics["phase_shift_px"][0] == pytest.approx(4, abs=0.7)
    assert metrics["phase_shift_px"][1] == pytest.approx(-2, abs=0.7)
    assert "classification" not in metrics


def test_empty_evidence_does_not_mean_rebinding():
    rows = [dict(evidence="log:1", at="2026-11-07T17:00:00Z", direction="output",
                 message=dict(type="board", board="LEER", binding=1, evidence="referenz_bestaetigt")),
            dict(evidence="log:2", at="2026-11-07T17:00:02Z", direction="output",
                 message=dict(type="dart", binding=1)),
            dict(evidence="log:3", at="2026-11-07T17:00:04Z", direction="output",
                 message=dict(type="board", board="TEILENTNAHME", binding=1)),
            dict(evidence="log:4", at="2026-11-07T17:00:05Z", direction="output",
                 message=dict(type="board", board="LEER", binding=1, evidence="referenz_bestaetigt")),
            dict(evidence="log:5", at="2026-11-07T17:00:05.1Z", direction="input",
                 message=dict(type="reset_visit", binding=2)),
            dict(evidence="log:6", at="2026-11-07T17:00:05.2Z", direction="output",
                 message=dict(type="board", board="LEER", binding=2))]
    observations = pk16.board_intervals(rows)
    assert [r["kind"] for r in observations if r["board"] == "LEER"] == [
        "initial_confirmation", "automatic_return", "binding_repeat"]
    assert observations[1]["until_next_empty_s"] == 1


def audit_fixture(tmp_path):
    source, out = tmp_path / 'source', tmp_path / 'out'
    run = source / 'captures/r'
    folder = run / 'binding-1-seq-1'
    folder.mkdir(parents=True)
    (source / 'app/reports').mkdir(parents=True)
    cap = dict(run_id='r', capture_id=folder.name, binding=1, seq=1,
               context=dict(match_id='m', visit_id='v1', command_prefix='c'),
               frames=dict(before={}, after={}), compensation={}, captured_at=1001)
    pk16.write_json(folder / 'capture.json', cap)
    pk16.write_json(run / 'run.json', dict(run_id='r', calibration_files={}, camera_ids=[]))
    ref = dict(run_id='r', capture_id=folder.name, binding=1, seq=1, path=str(folder))
    messages = [dict(type='reset_visit', binding=1, match_id='m', visit_id='v1', command_prefix='c'),
                dict(type='dart', binding=1, seq=1, capture_ref=ref)]
    previous, raw = None, b''
    for i, message in enumerate(messages, 1):
        line = (json.dumps(dict(event_seq=i, at=1000+i, direction='input' if i == 1 else 'output',
                                message=message, prev_sha256=previous)) + '\n').encode()
        raw += line
        previous = hashlib.sha256(line).hexdigest()
    (run / 'events.jsonl').write_bytes(raw)
    e = recorded()
    with sqlite3.connect(source / 'app/localdarts.db') as conn:
        conn.execute('CREATE TABLE events (match_id, seq, type, at, command_id, data_json)')
        conn.execute('INSERT INTO events VALUES (?,?,?,?,?,?)',
                     (e['match_id'], e['seq'], e['type'], e['at'], e['command_id'], json.dumps(e['data'])))
    pk16.write_json(source / 'app/reports/m.json', dict(match_id='m', events=[
        {k: e[k] for k in ('seq', 'type', 'at', 'command_id', 'data')}], result=dict(status='LAEUFT')))
    return source, out, folder, cap


@pytest.mark.parametrize("with_utc_time", [False, True])
def test_audit_complete_synthetic_inventory(tmp_path, with_utc_time):
    source, out, folder, cap = audit_fixture(tmp_path)
    if with_utc_time:
        pk16.write_json(folder / "capture.json", dict(cap, after_at_utc="2026-12-02T19:00:00.000000Z"))
    summary = pk16.audit(source, out)
    assert summary['completeness']['status'] == 'ok'
    assert summary['completeness']['findings'] == []
    assert summary['captures'] == summary['recorded_darts'] == 1


@pytest.mark.parametrize('kind', ['reference_recapture', 'unbound_throw'])
def test_audit_unbound_captures_are_counted_without_time_join(tmp_path, kind):
    source, out, folder, cap = audit_fixture(tmp_path)
    other = folder.parent / 'binding-2-seq-2'
    unbound = dict(cap, capture_id=other.name, binding=2, seq=2, context={},
                   detection=dict(kind=kind))
    pk16.write_json(other / 'capture.json', unbound)
    journal = folder.parent / 'events.jsonl'
    lines = journal.read_bytes().splitlines(keepends=True)
    row = dict(event_seq=3, at=1003, direction='capture',
               message=dict(type='capture', capture_ref=dict(run_id='r', capture_id=other.name,
                                                            binding=2, seq=2, path=str(other))),
               prev_sha256=hashlib.sha256(lines[-1]).hexdigest())
    journal.write_bytes(b''.join(lines) + (json.dumps(row) + '\n').encode())
    before = pk16.inventory(source)
    summary = pk16.audit(source, out)
    assert summary['captures'] == 2
    assert summary['recorded_darts'] == 1
    expected = 'reference_recapture' if kind == 'reference_recapture' else 'capture_without_game_binding'
    assert summary['unbound_capture_classes'] == {expected: 1}
    captures = pk16.read_json(out / 'captures.json')
    assert captures[1]['classification'] == 4
    assert captures[1]['game_events'] == []
    assert pk16.inventory(source) == before


@pytest.mark.parametrize('damage', ['cross_run', 'unknown_id', 'wrong_path',
                                   'missing_run_id', 'missing_binding', 'missing_seq',
                                   'missing_path'])
def test_audit_requires_unique_run_local_capture_reference(tmp_path, damage):
    source, out, folder, cap = audit_fixture(tmp_path)
    journal = folder.parent / 'events.jsonl'
    rows = [json.loads(line) for line in journal.read_text().splitlines()]
    ref = dict(rows[1]['message']['capture_ref'])
    if damage == 'cross_run':
        other = source / 'captures/r2/binding-12-seq-21'
        other_cap = {**cap, 'run_id': 'r2', 'capture_id': other.name, 'binding': 12, 'seq': 21}
        pk16.write_json(other / 'capture.json', other_cap)
        pk16.write_json(other.parent / 'run.json', dict(run_id='r2', calibration_files={}, camera_ids=[]))
        other_ref = dict(run_id='r2', capture_id=other.name, binding=12, seq=21, path=str(other))
        # R2 has its own valid reference; R1 retains its original output reference.
        other_row = {**rows[0], 'direction': 'capture',
                     'message': dict(type='capture', capture_ref=other_ref)}
        (other.parent / 'events.jsonl').write_text(json.dumps(other_row) + '\n')
        ref.update(other_ref, run_id='r')
    elif damage == 'unknown_id':
        ref['capture_id'] = 'absent'
    elif damage == 'wrong_path':
        ref['path'] = str(folder.parent)
    else:
        del ref[damage.removeprefix('missing_')]
    rows.insert(1, {**rows[1], 'direction': 'capture',
                    'message': dict(type='capture', capture_ref=ref)})
    previous, raw = None, b''
    for i, row in enumerate(rows, 1):
        row.update(event_seq=i, prev_sha256=previous)
        line = (json.dumps(row) + '\n').encode()
        raw += line
        previous = hashlib.sha256(line).hexdigest()
    journal.write_bytes(raw)
    with pytest.raises(ValueError, match='audit evidence check failed'):
        pk16.audit(source, out)
    summary = pk16.read_json(out / 'summary.json')
    assert summary['status'] == summary['completeness']['status'] == 'error'
    assert summary['completeness']['findings']
    assert summary['source_bytes_unchanged'] is True


@pytest.mark.parametrize('damage,code', [
    ('manifest', 'missing_manifest'), ('report', 'missing_report'),
    ('visit', 'identity_conflict'), ('seq', 'identity_conflict'),
    ('duplicate', 'multiple_capture_assignment'), ('journal', 'capture_without_journal'),
    ('db_only', 'automatic_dart_without_capture'), ('run', 'identity_conflict'),
    ('binding', 'identity_conflict'), ('reference', 'identity_conflict')])
def test_audit_rejects_incomplete_or_conflicting_evidence(tmp_path, damage, code):
    source, out, folder, cap = audit_fixture(tmp_path)
    if damage == 'manifest':
        (folder / 'capture.json').unlink()
    elif damage == 'report':
        (source / 'app/reports/m.json').unlink()
    elif damage == 'journal':
        (source / 'captures/r/events.jsonl').write_bytes(b'')
    elif damage == 'db_only':
        with sqlite3.connect(source / 'app/localdarts.db') as conn:
            e = recorded(2)
            e['data']['dart_id'] = 'd2'
            conn.execute('INSERT INTO events VALUES (?,?,?,?,?,?)',
                         ('m', 2, e['type'], e['at'], 'c2', json.dumps(e['data'])))
    elif damage == 'duplicate':
        pk16.write_json(folder.parent / 'extra/capture.json', cap)
    else:
        if damage == 'visit':
            cap['context']['visit_id'] = 'v9999'
        elif damage == 'seq':
            cap['seq'] = 2
        elif damage == 'run':
            cap['run_id'] = 'other'
        elif damage == 'binding':
            cap['binding'] = 99
        else:
            cap['capture_id'] = 'other'
        pk16.write_json(folder / 'capture.json', cap)
    with pytest.raises(ValueError, match='audit evidence check failed'):
        pk16.audit(source, out)
    summary = pk16.read_json(out / 'summary.json')
    assert summary['completeness']['status'] == 'error'
    assert code in {f['code'] for f in summary['completeness']['findings']}


def test_manifest_paths_must_stay_inside_their_own_capture_or_run(tmp_path):
    """Review Runde 3: Bild- und Kalibrierpfade eines Manifests dürfen nicht in einen anderen Lauf zeigen."""
    source = tmp_path / "live"
    own = source / "captures" / "run-a" / "binding-1-seq-2"
    other = source / "captures" / "run-b" / "binding-12-seq-21"
    for folder in (own, other):
        folder.mkdir(parents=True)
        (folder / "after-S20.png").write_bytes(b"x")
    assert pk16.inside_folder(source, own, "after-S20.png") == (own / "after-S20.png").resolve()
    with pytest.raises(ValueError, match="leaves its folder"):
        pk16.inside_folder(source, own, "../../run-b/binding-12-seq-21/after-S20.png")
    with pytest.raises(ValueError, match="leaves its folder"):
        pk16.inside_folder(source, own.parent, "../run-b/binding-12-seq-21/after-S20.png")
    with pytest.raises(ValueError, match="outside source"):
        pk16.inside_folder(source, own, "../../../../elsewhere.png")


def test_calibration_is_loaded_only_with_matching_manifest_hash(tmp_path):
    """Review Runde 4: Eine Boarddatei ohne Hash-Eintrag in run.json darf nicht in die Auswertung gelangen."""
    source = tmp_path / "live"
    run = source / "captures" / "run-a"
    board = run / "calibration" / "S15" / "board.json"
    board.parent.mkdir(parents=True)
    board.write_bytes(b"{}")
    digest = hashlib.sha256(b"{}").hexdigest()
    listed = {"calibration_files": {"calibration/S15/board.json": digest}}
    assert pk16.hashed_board(source, run, listed, "S15") == board.resolve()
    with pytest.raises(ValueError, match="without manifest hash"):
        pk16.hashed_board(source, run, {"calibration_files": {}}, "S15")
    board.write_bytes(b"{ }")
    with pytest.raises(ValueError, match="hash mismatch"):
        pk16.hashed_board(source, run, listed, "S15")
