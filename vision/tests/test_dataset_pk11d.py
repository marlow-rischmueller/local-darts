"""PK-11d: Regressionen aus dem Probelauf, ausschließlich synthetische Daten."""
import importlib.util
import json
from pathlib import Path

import pytest

from dataset_fakes import (CAMS, T20, S20, D20, make_scene, make_plan_dict, make_env,
                           confirm_current, state_jsons, run_full_scene)
from localdarts_vision.dataset.plan import PlanError, parse_plan
from localdarts_vision.dataset.session import ConfirmError
from localdarts_vision.dataset.store import open_dataset, EventLog, check_chain
from localdarts_vision.dataset.verify import verify_dataset, _check_empty_basis, VerifyReport
from localdarts_vision.dataset.__main__ import main

PARTIAL = [('place', 1, T20), ('place', 2, S20), ('place', 3, D20),
           ('remove', [2]), ('place', 2, S20), ('remove', [1, 2, 3])]


def partial_env(tmp_path, all_removed=False, removed=None):
    e = make_env(tmp_path, scenes=[make_scene(spec=PARTIAL)])
    e.drv.until('BEREIT')
    for dart in (1, 2, 3):
        e.rig.place(dart)
        e.drv.until('BESTAETIGUNG')
        confirm_current(e.session)
    e.rig.remove(removed if removed is not None else [1, 2, 3] if all_removed else [2])
    e.drv.until('BESTAETIGUNG')
    return e


@pytest.mark.parametrize('all_removed', [False, True])
def test_remove_always_records_empty_comparison(tmp_path, all_removed):
    e = partial_env(tmp_path, all_removed)
    state = state_jsons(e.ds)[-1]
    assert set(state['leer_vergleich']['changed_px']) == set(CAMS)
    assert ('leer_statt_teilentnahme' in state['flags']) == all_removed


def test_partial_empty_requires_explicit_occupancy(tmp_path):
    e = partial_env(tmp_path, True)
    with pytest.raises(ConfirmError, match='darts_on_board'):
        confirm_current(e.session)
    for invalid in ([4], [1, 1], [True], '1'):
        with pytest.raises(ConfirmError):
            confirm_current(e.session, darts_on_board=invalid)
    confirm_current(e.session, darts_on_board=[])
    state = state_jsons(e.ds)[-1]
    assert state['darts_on_board'] == []
    assert 'belegung_korrigiert' in state['flags']
    assert state['confirmed']['darts_on_board'] == []
    # Wiederaufnahme muss die Nutzerangabe statt [1,3] verwenden.
    e.store.close()
    e = make_env(tmp_path, scenes=[make_scene(spec=PARTIAL)], resume=True)
    e.drv.until('BEREIT')
    e.rig.place(2)
    e.drv.until('BESTAETIGUNG')
    confirm_current(e.session)
    assert state_jsons(e.ds)[-1]['darts_on_board'] == [2]
    assert e.session.state()['step']['darts'] == [2]
    e.rig.remove([2])
    e.drv.until('BESTAETIGUNG')
    confirm_current(e.session)
    assert verify_dataset(e.ds).ok, verify_dataset(e.ds).errors


def test_remove_extra_dart_reduces_later_removal(tmp_path):
    e = partial_env(tmp_path, removed=[2, 3])
    confirm_current(e.session, darts_on_board=[1])
    e.drv.until('BEREIT')
    e.rig.place(2)
    e.drv.until('BESTAETIGUNG')
    confirm_current(e.session)
    assert e.session.state()['step']['darts'] == [1, 2]
    e.rig.remove([1, 2])
    e.drv.until('BESTAETIGUNG')
    confirm_current(e.session)
    assert verify_dataset(e.ds).ok, verify_dataset(e.ds).errors


def test_pending_partial_warning_survives_resume(tmp_path):
    e = partial_env(tmp_path, True)
    e.store.close()
    e = make_env(tmp_path, scenes=[make_scene(spec=PARTIAL)], resume=True)
    e.drv.until('BESTAETIGUNG')
    assert 'leer_statt_teilentnahme' in e.session.state()['capture']['flags']
    with pytest.raises(ConfirmError):
        confirm_current(e.session)
    confirm_current(e.session, darts_on_board=[])
    assert e.session.state()['capture']['darts_before'] == []


def test_correction_cannot_duplicate_still_present_dart(tmp_path):
    e = partial_env(tmp_path, removed=[3])
    confirm_current(e.session, darts_on_board=[1, 2])
    e.rig.place(3)  # Neue Änderung, Dart 2 wurde tatsächlich nicht entfernt.
    e.drv.until('BESTAETIGUNG')
    with pytest.raises(ConfirmError, match='steckt'):
        confirm_current(e.session)


def test_malformed_correction_is_verify_error_not_exception(tmp_path):
    e = make_env(tmp_path)
    (e.ds / 'korrekturen.jsonl').write_bytes(b'[]\n')
    assert any('korrekturen.jsonl' in error for error in verify_dataset(e.ds).errors)


@pytest.mark.parametrize('value', [0, 3, True, 1.0, '2', None])
def test_invalid_dart_set(value):
    raw = make_plan_dict()
    raw['scenes'][0]['dart_set'] = value
    with pytest.raises(PlanError, match='dart_set'):
        parse_plan(raw, json.dumps(raw).encode())


def test_dart_set_flows_to_api_state_and_dataset(tmp_path):
    scene = make_scene()
    scene['dart_set'] = 2
    e = make_env(tmp_path, scenes=[scene])
    e.drv.until('BEREIT')
    assert e.session.state()['scene']['dart_set'] == 2
    assert state_jsons(e.ds)[0]['dart_set'] == 2
    meta = json.loads((e.ds / 'dataset.json').read_text(encoding='utf-8'))
    assert meta['dart_sets'] == {'1': 'Standard', '2': 'kürzer'}


def test_generated_sets_balanced_and_probe_unchanged():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location('pk11_plans', root / 'vision/tools/pk11_make_plans.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    plan = module.make_main()
    family_sets = {}
    for scene in plan['scenes']:
        assert family_sets.setdefault(scene['family'], scene['dart_set']) == scene['dart_set']
    for split in ('dev', 'holdout'):
        scenes = [s for s in plan['scenes'] if s['split'] == split]
        count = lambda ss: sum(st['action'] == 'place' for s in ss for st in s['steps'])
        assert .2 <= count([s for s in scenes if s['dart_set'] == 2]) / count(scenes) <= .4
        for dart_set in (1, 2):
            coverage = module.coverage({'scenes': [s for s in scenes if s['dart_set'] == dart_set]})
            assert all(coverage[k] for k in ('double_boundary', 'triple_boundary',
                                            'sector_boundary', 'cluster'))
    # Seltene Holdout-Klassen haben nur eine Familie und können nicht auf Sets geteilt werden.
    total = module.coverage(plan)
    short = module.coverage({'scenes': [s for s in plan['scenes'] if s['dart_set'] == 2]})
    for key in ('bull', 'miss', 'double_boundary', 'triple_boundary', 'sector_boundary', 'cluster', 'partial'):
        assert .2 <= short[key] / total[key] <= .4
    import hashlib
    probe = (json.dumps(module.make_probe(), ensure_ascii=False, indent=2) + '\n').encode()
    assert hashlib.sha256(probe).hexdigest() == '29c2d9742a3df644082037bc04676e5c1026bbf1b05a0865693b855627df005f'


def test_corrections_append_only_effective_view_verify_report(tmp_path):
    from localdarts_vision.dataset.report import build_report
    e = make_env(tmp_path)
    run_full_scene(e)
    state = next(s for s in state_jsons(e.ds) if s['kind'] == 'after')
    files = {p: p.read_bytes() for p in e.ds.rglob('*') if p.is_file()}
    args = ['correct', str(e.ds), '--state', state['state_id'], '--darts-on-board', '',
            '--reason', 'Probelauf: alle entfernt', '--by', 'nutzer']
    assert main(args) == 0
    first = (e.ds / 'korrekturen.jsonl').read_bytes()
    assert main(args) == 0
    data = (e.ds / 'korrekturen.jsonl').read_bytes()
    assert data.startswith(first) and len(data.splitlines()) == 2
    assert not check_chain(data)[1]
    assert all(p.read_bytes() == original for p, original in files.items())
    effective = next(s for s in open_dataset(e.ds).states() if s['state_id'] == state['state_id'])
    assert effective['effective_darts_on_board'] == [] and effective['korrigiert'] is True
    assert effective['darts_on_board'] == [1]
    report = verify_dataset(e.ds)
    assert report.ok, report.errors
    assert any('Korrektur' in w for w in report.warnings)
    assert 'Probelauf: alle entfernt' in build_report(e.ds).read_text(encoding='utf-8')
    log = EventLog(e.ds / 'korrekturen.jsonl')
    log.load()
    log.append('korrektur', state_id='unbekannt', darts_on_board=[], reason='x', by='nutzer')
    assert any('unbekannt' in error for error in verify_dataset(e.ds).errors)
    (e.ds / 'korrekturen.jsonl').write_bytes(data.replace(b'Probelauf', b'Falschxxx', 1))
    assert any('korrekturen.jsonl' in error for error in verify_dataset(e.ds).errors)


def test_empty_basis_requires_all_three_cameras():
    states = {'a': {'kind': 'empty', 'cameras': dict.fromkeys(CAMS)},
              'b': {'kind': 'empty', 'cameras': dict.fromkeys(CAMS), 'leer_basis': {
                  'state_id': 'a', 'min_change_px': 25, 'changed_px': {'S15': 0}}}}
    report = VerifyReport('synthetisch')
    _check_empty_basis(states, report)
    assert any('Leer-Basis' in error for error in report.errors)
