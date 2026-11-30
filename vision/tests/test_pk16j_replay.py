"""Synthetic PK-16j acceptance tests. No real-data or hardware dependency."""
import copy
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path

import cv2
import pytest

from localdarts_vision.calibration import save_calibration
from machine_helpers import EMPTY, S20, Scene, make_calibrations, render_all

spec = importlib.util.spec_from_file_location('pk16j', Path(__file__).parents[1] / 'tools/pk16j_replay.py')
j = importlib.util.module_from_spec(spec)
spec.loader.exec_module(j)


def report_fixture():
    dart = dict(dart_id='v1-d1', visit_id='v1', source='AUTOMATISCH', raw_segment='S20', segment='T20',
                position=[0, 130], corrected_position=[0, 103], corrected=True, removed=False)
    event = dict(seq=2, type='DART_RECORDED', command_id='live:1:2',
                 data=dict(dart_id='v1-d1', visit_id='v1', source='AUTOMATISCH', segment='S20', position=[0, 130]))
    corrections = [dict(seq=3, type='DART_CORRECTED', command_id='click',
                        data=dict(dart_id='v1-d1', segment='T20', position=[0, 103]))]
    report = dict(match_id='m', events=[event, *corrections], result=dict(darts=[dart]))
    cap = dict(seq=2, binding=1, context=dict(match_id='m', visit_id='v1', command_prefix='live:1:'))
    return cap, report, dart


@pytest.mark.parametrize('corrected,final,rule,expected', [
    (True, 'T20', 'accepted_unconfirmed', j.FIELD),
    (True, 'S20', 'accepted_unconfirmed', j.POSITION),
    (False, 'S20', 'accepted_unconfirmed', j.ACCEPTED),
    (False, 'S20', 'implicit_checked', j.IMPLICIT)])
def test_truth_classes_do_not_promote_uncorrected_positions(corrected, final, rule, expected):
    _, _, dart = report_fixture()
    dart.update(corrected=corrected, segment=final)
    result = j.truth_for(dart, rule)
    assert result['truth_class'] == expected
    if expected in (j.FIELD, j.POSITION):
        assert result['truth']['position_mm'] == [0, 103]
    elif expected == j.IMPLICIT:
        assert result['truth']['segment'] == 'S20'
        assert result['truth']['position_mm'] is None
    else:
        assert result['truth'] is None


def test_correction_assignment_uses_keys_and_preserves_all_events():
    cap, report, dart = report_fixture()
    report['events'].append(dict(seq=4, type='DART_CORRECTED', command_id='click2',
                                 data=dict(dart_id='v1-d1', segment='T20', position=[1, 103])))
    dart['corrected_position'] = [1, 103]
    assigned = j.associate(cap, {'m': report})
    assert assigned['dart_id'] == 'v1-d1'
    assert assigned['join_method'] == 'match_id+command_id+dart_id'
    assert assigned['live']['position_mm'] == [0, 130]
    assert [e['seq'] for e in assigned['correction_events']] == [3, 4]
    assert j.truth_for(assigned['final_report_dart'], 'accepted_unconfirmed')['truth']['position_mm'] == [1, 103]
    cap['context']['command_prefix'] = 'another:'
    assert j.associate(cap, {'m': report})['truth_reason'] == 'keine_eindeutige_command_zuordnung'


@pytest.mark.parametrize('damage,reason', [
    ('recapture', 'leerbild_neuaufnahme'), ('unbound', 'capture_ohne_spielbindung_command_prefix'),
    ('report', 'kein_bericht'), ('duplicate', 'keine_eindeutige_command_zuordnung'),
    ('visit', 'dart_oder_visit_widerspruch'), ('position', 'bericht_record_widerspruch')])
def test_noncomparable_assignment(damage, reason):
    cap, report, dart = report_fixture()
    reports = {'m': report}
    if damage == 'recapture':
        cap['detection'] = dict(kind='reference_recapture')
    elif damage == 'unbound':
        del cap['context']['command_prefix']
    elif damage == 'report':
        reports = {}
    elif damage == 'duplicate':
        report['events'].append(report['events'][0])
    elif damage == 'visit':
        cap['context']['visit_id'] = 'wrong'
    else:
        dart['position'] = [1, 130]
    result = j.associate(cap, reports)
    assert result['truth_class'] == j.NC
    assert result['truth_reason'] == reason


def test_manual_removed_and_reset_are_not_confirmed_correction():
    _, _, dart = report_fixture()
    assert j.truth_for(dict(dart, source='MANUELL'), 'implicit_checked')['truth_class'] == j.NC
    assert j.truth_for(dict(dart, removed=True), 'implicit_checked')['truth_class'] == j.NC
    assert j.truth_for(dict(dart, corrected=False, corrected_position=None), 'accepted_unconfirmed')['truth_class'] == j.ACCEPTED


def prediction(identity, field, position, cls=j.FIELD):
    return dict(id=identity, truth_class=cls, truth_reason=None,
                truth=None if cls in (j.ACCEPTED, j.NC) else dict(segment='S20', position_mm=[0, 130]),
                replay=dict(segment=field, position_mm=position, quality='SICHER', used_cameras=['S15'],
                            observations=[dict(camera_id='S16', reason='nicht_laenglich')]), runtime_ms=5)


def test_compare_repaired_worsened_lost_additional_unconfirmed_and_missing():
    a = {r['id']: r for r in [prediction('repair', 'T20', [0, 103]), prediction('worse', 'S20', [0, 130]),
                             prediction('lost', 'S20', [0, 130]), prediction('extra', None, None),
                             prediction('accepted', 'S20', [0, 130], j.ACCEPTED),
                             prediction('missing', 'S20', [0, 130])]}
    b = copy.deepcopy(a)
    b['repair']['replay'].update(segment='S20', position_mm=[0, 130])
    b['worse']['replay'].update(segment='T20', position_mm=[0, 60])
    b['lost']['replay'].update(segment=None, position_mm=None)
    b['extra']['replay'].update(segment='S20', position_mm=[0, 130])
    b['accepted']['replay']['segment'] = 'T20'
    del b['missing']
    result = j.compare_rows(a, b)
    details = {d['id']: d for d in result['details']}
    assert details['repair']['status'] == 'repariert'
    assert details['worse']['status'] == 'verschlechtert'
    assert details['lost']['lost'] is True
    assert details['extra']['additional'] is True
    assert details['accepted']['status'] == 'feldwechsel_unbestaetigt'
    assert details['missing']['status'] == 'fehlt_in_b'
    assert result['b'][j.FIELD]['gross_over_50mm'] == 1
    assert result['b'][j.FIELD]['false_secure'] == 2
    assert result['b'][j.FIELD]['position_error_mm']['max'] == 70
    assert result['b'][j.ACCEPTED]['field_wrong'] == 0
    assert result['lost'] == 2  # Includes the entirely missing row.
    assert result['additional'] == 1


@pytest.mark.parametrize('cls', j.CLASSES)
@pytest.mark.parametrize('absent', [True, False])
def test_compare_position_presence_counts_all_truth_classes_and_missing_rows(cls, absent):
    hit = prediction('dart', 'S20', [0, 130], cls)
    empty = {} if absent else {'dart': prediction('dart', None, None, j.NC)}
    lost = j.compare_rows({'dart': hit}, empty)
    additional = j.compare_rows(empty, {'dart': hit})
    assert lost['lost'] == additional['additional'] == 1
    assert lost['lost_ids'] == additional['additional_ids'] == ['dart']
    assert lost['details'][0]['lost'] is True
    assert additional['details'][0]['additional'] is True
    assert lost['additional'] == additional['lost'] == 0


def test_compare_all_counters_include_unmatched_and_changed_truth_rows():
    wrong = prediction('only-a', 'T20', [0, 0])
    changed = prediction('changed', 'T20', [0, 0])
    unconfirmed = prediction('changed', 'S20', [0, 130], j.ACCEPTED)
    unconfirmed['replay'].update(used_cameras=['S20'],
                                observations=[dict(camera_id='S20', reason='ok')])
    result = j.compare_rows({'only-a': wrong, 'changed': changed}, {'changed': unconfirmed})
    assert result['a'][j.FIELD]['false_secure'] == 2
    assert result['a'][j.FIELD]['false_secure_ids'] == ['only-a', 'changed']
    assert result['a'][j.FIELD]['gross_over_50mm'] == 2
    assert result['a'][j.FIELD]['gross_over_50mm_ids'] == ['only-a', 'changed']
    assert result['a'][j.FIELD]['used_cameras'] == {'S15': 2}
    assert result['a'][j.FIELD]['camera_reasons'] == {'S16:nicht_laenglich': 2}
    assert result['b'][j.ACCEPTED]['used_cameras'] == {'S20': 1}
    assert result['b'][j.ACCEPTED]['camera_reasons'] == {'S20:ok': 1}
    assert result['b'][j.ACCEPTED]['secure'] == 1
    assert result['b'][j.ACCEPTED]['false_secure'] == 0  # No truth must stay unevaluated.
    assert result['b'][j.ACCEPTED]['gross_over_50mm'] == 0
    assert result['field_change_ids'] == result['unjudged_field_change_ids'] == ['changed']
    detail = next(d for d in result['details'] if d['id'] == 'changed')
    assert detail['status'] == 'wahrheit_nicht_vergleichbar'
    assert (detail['field_a'], detail['field_b']) == ('T20', 'S20')
    assert detail['truth_class_a'] == j.FIELD
    assert detail['truth_class_b'] == j.ACCEPTED
    assert detail['error_a_mm'] == 130
    assert detail['error_b_mm'] is None
    assert result['counts'].get('repariert', 0) == 0


@pytest.mark.parametrize('cls', [j.FIELD, j.ACCEPTED, j.NC])
def test_compare_field_changes_are_visible_without_comparable_truth(cls):
    a = prediction('dart', 'T20', [0, 0], cls)
    b = prediction('dart', 'S20', [0, 130], cls)
    if cls == j.FIELD:
        # Same class, different truth: per-run accuracy is valid, repair is not.
        b['truth'] = dict(segment='S1', position_mm=[10, 130])
    result = j.compare_rows({'dart': a}, {'dart': b})
    assert result['field_change_ids'] == result['unjudged_field_change_ids'] == ['dart']
    assert result['counts'].get('repariert', 0) == result['counts'].get('verschlechtert', 0) == 0
    if cls == j.FIELD:
        assert result['a'][cls]['field_wrong'] == result['b'][cls]['field_wrong'] == 1
        assert result['a'][cls]['false_secure'] == result['b'][cls]['false_secure'] == 1
        assert result['a'][cls]['gross_over_50mm'] == 1
        assert result['b'][cls]['gross_over_50mm'] == 0


def test_compare_missing_rows_without_positions_are_not_hits():
    row = prediction('empty', None, None, j.NC)
    for a, b in [({'empty': row}, {}), ({}, {'empty': row})]:
        result = j.compare_rows(a, b)
        assert result['lost'] == result['additional'] == 0
        assert result['lost_ids'] == result['additional_ids'] == []
        assert result['field_change_ids'] == []


def comparison_fixture(tmp_path, rows_a, rows_b, **metadata_b):
    a, b = tmp_path / 'a', tmp_path / 'b'
    meta = dict(cameras=['S15', 'S16', 'S20'], source=str(tmp_path / 'source'),
                calibration=str(tmp_path / 'calibration'), truth_rules={'version': 1})
    for folder, rows, summary in [(a, rows_a, meta), (b, rows_b, dict(meta, **metadata_b))]:
        folder.mkdir()
        j.write_json(folder / 'summary.json', summary)
        (folder / 'darts.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    return a, b


def test_compare_ablation_metadata_and_markdown_totals(tmp_path):
    row = prediction('lost', 'T20', [0, 0])
    a, b = comparison_fixture(tmp_path, [row], [], cameras=['S15', 'S20'])
    result = j.compare(a, b, tmp_path / 'compare')
    assert result['metadata']['a']['cameras'] == ['S15', 'S16', 'S20']
    assert result['metadata']['b']['cameras'] == ['S15', 'S20']
    assert result['metadata']['camera_selection_differs'] is True
    assert result['warnings'] == []  # Camera ablation is supported.
    assert result['capture_sets'] == dict(a=1, b=0, shared=0, only_a=['lost'], only_b=[])
    md = (tmp_path / 'compare/compare.md').read_text(encoding='utf-8')
    assert 'S15,S16,S20' in md and 'S15,S20' in md
    assert '| Verlorene Treffer | 1 |' in md
    assert '| Zusätzliche Treffer | 0 |' in md
    assert '| lost |' in md
    assert 'S16:nicht_laenglich' in md
    assert 'false_secure_ids' not in md  # Human-readable evidence list instead of JSON keys.
    assert result['a'][j.FIELD]['false_secure'] == result['a'][j.FIELD]['gross_over_50mm'] == 1
    assert j.read_json(tmp_path / 'compare/compare.json')['lost_ids'] == ['lost']


@pytest.mark.parametrize('key,value,warning', [
    ('source', '/another-source', 'different_source'),
    ('calibration', '/another-calibration', 'different_calibration'),
    ('truth_rules', {'version': 2}, 'different_truth_rules')])
def test_compare_warns_about_incompatible_metadata(tmp_path, key, value, warning):
    a, b = comparison_fixture(tmp_path, [], [], **{key: value})
    result = j.compare(a, b, tmp_path / 'compare')
    assert warning in {w['code'] for w in result['warnings']}
    assert warning in (tmp_path / 'compare/compare.md').read_text(encoding='utf-8')


@pytest.mark.parametrize('area', ['source', 'calibration'])
def test_compare_warns_if_same_path_has_changed_content(tmp_path, area):
    a, b = comparison_fixture(tmp_path, [], [])
    manifest = dict(source={'capture.png': 'same'}, calibration={'board.json': 'same'})
    j.write_json(a / 'source_manifest.json', manifest)
    manifest[area][next(iter(manifest[area]))] = 'changed'
    j.write_json(b / 'source_manifest.json', manifest)
    result = j.compare(a, b, tmp_path / 'compare')
    assert f'different_{area}_content' in {w['code'] for w in result['warnings']}


def test_compare_missing_metadata_is_explicit(tmp_path):
    a, b = comparison_fixture(tmp_path, [], [])
    (b / 'summary.json').unlink()
    result = j.compare(a, b, tmp_path / 'compare')
    assert 'missing_metadata' in {w['code'] for w in result['warnings']}
    assert 'WARNUNG missing_metadata' in (tmp_path / 'compare/compare.md').read_text(encoding='utf-8')


@pytest.mark.parametrize('live_field', ['S20', 'S5', 'S1'])
def test_compare_repair_and_worsening_use_only_replay_a_and_b(live_field):
    # A may already disagree with historical Live (the known reconstruction issue).
    a = prediction('dart', 'S20', [0, 130])
    a['live'] = dict(segment=live_field, position_mm=[0, 103])
    a['archived_detection'] = dict(segment=live_field)
    a['live_difference'] = dict(field_changed=True)
    same = copy.deepcopy(a)
    assert j.compare_rows({'dart': a}, {'dart': same})['counts'] == {'unveraendert': 1}
    wrong = copy.deepcopy(a)
    wrong['replay']['segment'] = 'T20'
    assert j.compare_rows({'dart': wrong}, {'dart': a})['counts'] == {'repariert': 1}
    assert j.compare_rows({'dart': a}, {'dart': wrong})['counts'] == {'verschlechtert': 1}


def test_compare_truth_change_and_duplicate_are_explicit(tmp_path):
    a = prediction('a', 'S20', [0, 130])
    b = dict(a, truth_class=j.ACCEPTED, truth=None)
    assert j.compare_rows({'a': a}, {'a': b})['details'][0]['status'] == 'wahrheit_nicht_vergleichbar'
    (tmp_path / 'darts.jsonl').write_text((json.dumps(a) + '\n') * 2)
    with pytest.raises(ValueError, match='duplicate'):
        j.load_rows(tmp_path)


COMBINATIONS = [c for n in (1, 2, 3) for c in itertools.combinations(j.CAMERAS, n)]


@pytest.mark.parametrize('cameras', COMBINATIONS)
def test_ablation_evaluates_real_machine_with_only_selected_images(cameras):
    calibrations = {c: cal for c, cal in make_calibrations().items() if c in cameras}
    adapter = j.PairReplay(calibrations)
    before = {c: f for c, f in render_all(EMPTY, 3, 0).items() if c in cameras}
    after = {c: f for c, f in render_all(Scene((S20,)), 3, 1).items() if c in cameras}
    cap = dict(seq=2, context=dict(match_id='m', visit_id='v1'), binding=1,
               compensation={c: dict(homography=cal.homography.tolist()) for c, cal in calibrations.items()})
    result, elapsed = adapter.evaluate(before, after, cap)
    assert set(adapter.machine._calibrations) == set(cameras)
    assert {o['camera_id'] for o in result['observations']} == set(cameras)
    assert set(result['used_cameras']) <= set(cameras)
    assert result['position_mm'] is not None
    # A single projected shaft has an unresolved endpoint; ablation must expose
    # that detector behavior rather than claim single-camera field accuracy.
    if len(cameras) >= 2:
        assert result['segment'] == 'S20'
    assert elapsed > 0
    if len(cameras) < 3:
        assert result['quality'] != 'SICHER'
    assert j.camera_selection(','.join(reversed(cameras))) == cameras


@pytest.mark.parametrize('value', ['', 'S15,S15', 'S17'])
def test_invalid_ablation(value):
    with pytest.raises(ValueError):
        j.camera_selection(value)


def synthetic_files(tmp_path):
    source, calibration = tmp_path / 'source', tmp_path / 'calibration'
    folder = source / 'captures/session/binding-1-seq-2'
    folder.mkdir(parents=True)
    calibration.mkdir()
    calibrations = make_calibrations()
    cap, report, _ = report_fixture()
    cap.update(capture_id=folder.name, frames={}, compensation={})
    for cid, model in calibrations.items():
        (calibration / cid).mkdir()
        save_calibration(calibration / cid / 'board.json', model)
        cap['compensation'][cid] = dict(homography=model.homography.tolist())
    for kind, scene in [('before', EMPTY), ('after', Scene((S20,)))]:
        cap['frames'][kind] = {}
        for cid, image in render_all(scene, 3, 0).items():
            path = folder / f'{kind}-{cid}.png'
            assert cv2.imwrite(str(path), image)
            cap['frames'][kind][cid] = dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                           shape=list(image.shape))
    j.write_json(folder / 'capture.json', cap)
    (source / 'app/reports').mkdir(parents=True)
    j.write_json(source / 'app/reports/m.json', report)
    return source, calibration, folder


def test_run_readonly_and_compare_artifacts(tmp_path, capsys):
    source, calibration, folder = synthetic_files(tmp_path)
    journal = folder.parent / "events.jsonl"
    journal.write_bytes((json.dumps({"message": {"capture_ref": {"capture_id": folder.name}}}) + "\n").encode()
                        + b'{"unfinished":')
    before = j.inventory(source), j.inventory(calibration)
    out = tmp_path / 'out'
    result = j.run(source, calibration, out)
    assert result['source_unchanged'] is True
    assert result['by_truth_class'][j.FIELD]['n'] == 1
    assert result['by_truth_class'][j.FIELD]['field_wrong'] == 1
    assert result['live_differences']  # synthetic rendering is not exact report position
    assert j.inventory(source) == before[0]
    assert j.inventory(calibration) == before[1]
    row = next(iter(j.load_rows(out).values()))
    assert row["journal_evidence"] == ["captures/session/events.jsonl:1"]
    assert "events.jsonl:2" in capsys.readouterr().err
    assert row['correction_events'][0]['seq'] == 3
    assert row['replay']['segment'] == 'S20'
    comparison = j.compare(out, out, tmp_path / 'comparison')
    assert comparison['counts'] == {'unveraendert': 1}
    assert (tmp_path / 'comparison/compare.md').exists()
    assert (tmp_path / 'comparison/compare.json').exists()
    with pytest.raises(ValueError, match='overlap'):
        j.compare(out, out, source / 'bad-comparison')
    with pytest.raises(ValueError, match='new directory'):
        j.run(source, calibration, out)


@pytest.mark.parametrize('area', ['source', 'calibration', 'parent'])
def test_output_cannot_overlap_inputs(tmp_path, area):
    source, calibration, _ = synthetic_files(tmp_path)
    output = {'source': source / 'out', 'calibration': calibration / 'out', 'parent': tmp_path}[area]
    before = j.inventory(source), j.inventory(calibration)
    with pytest.raises(ValueError, match='overlap'):
        j.run(source, calibration, output)
    assert (j.inventory(source), j.inventory(calibration)) == before


def test_missing_images_manual_report_and_unbound_capture_are_listed(tmp_path):
    source, calibration, folder = synthetic_files(tmp_path)
    cap = j.read_json(folder / 'capture.json')
    del cap['context']['command_prefix']
    cap['frames']['after'].pop('S16')
    j.write_json(folder / 'capture.json', cap)
    report = j.read_json(source / 'app/reports/m.json')
    report['result']['darts'].append(dict(report['result']['darts'][0], dart_id='manual', source='MANUELL'))
    j.write_json(source / 'app/reports/m.json', report)
    result = j.run(source, calibration, tmp_path / 'out')
    reasons = {v['reason'] for v in result['non_comparable']}
    assert reasons == {'capture_ohne_spielbindung_command_prefix', 'bericht_dart_ohne_capture', 'manuell_eingegeben'}
    assert len(result['replay_errors']) == 1
    assert len(j.load_rows(tmp_path / 'out')) == 3


def test_replay_input_failure_preserves_confirmed_truth_for_loss_comparison(tmp_path):
    source, calibration, folder = synthetic_files(tmp_path)
    cap = j.read_json(folder / 'capture.json')
    cap['frames']['after'].pop('S16')
    j.write_json(folder / 'capture.json', cap)
    result = j.run(source, calibration, tmp_path / 'out')
    assert result['by_truth_class'][j.FIELD]['n'] == 1
    assert result['by_truth_class'][j.FIELD]['field_wrong'] == 1
    assert result['by_truth_class'][j.FIELD]['missing_position']
    assert len(result['replay_errors']) == 1
    assert result['non_comparable'] == []


def test_ablation_changes_no_source_frames(tmp_path):
    source, calibration, _ = synthetic_files(tmp_path)
    before = j.inventory(source)
    result = j.run(source, calibration, tmp_path / 'out', cameras='S15,S20')
    row = next(iter(j.load_rows(tmp_path / 'out').values()))
    assert row['camera_inputs']['S16'] == 'ablation_omitted'
    assert row['replay']['omitted_cameras'] == ['S16']
    assert result['cameras'] == ('S15', 'S20')
    assert before == j.inventory(source)
