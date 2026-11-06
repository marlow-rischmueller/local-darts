"""SIMULIERT – PK-11f-Vertrag für append-only Metadatenkorrekturen.

Absichtlich keine xfail-Markierungen: fehlendes Verhalten bleibt für TDD RED.

RED am 06.11.2026 (unveränderte Produktion auf feature/pk-11f):
1. test_correct_api_new_kinds_*, test_correct_cli_accepts_*, test_invalid_api_*,
   test_legacy_correction_* und test_new_correction_*: neue Parameter fehlen;
   API TypeError, CLI Exit 2 statt erfolgreichem Append bzw. fachlicher Validierung.
2. test_last_correction_*, test_effective_*, test_scene_set_*, test_state_set_*,
   test_corrected_occlusion_*: neue Records werden abgewiesen, effektive Felder fehlen.
3. test_verify_accepts_* und test_verify_rejects_unknown_*: neue Metadatenrecords
   scheitern an der Belegungspflicht; unbekannte Ziele werden noch nicht geprüft.
4. test_default_report_*: Legacy-Freitext/Belegung aus Holdout stehen in Warnungen;
   Szenenkorrekturen scheitern bereits beim Lesen.
5. test_dataset_pk11f_confirm.py: fehlende Verdeckung bei unbestimmt/nicht_platziert
   ergibt HTTP 200; occlusion_explicit fehlt. web/occlusion.test.mjs: HTML wählt
   'keine' voraus, confirmPayload ersetzt null/undefined durch 'keine'.
6. test_dataset_pk11f_coverage.py: Unterkommando fehlt. Exakte Zähltests sind bis
   zur Klärung des JSON-Schemas und der Definition 'bewertet' offen.
"""
import json

import pytest

from dataset_fakes import T20, make_scene
from dataset_pk11f_fakes import (append_correction, original_files, small_dataset, state_id)
from localdarts_vision.dataset.__main__ import main
from localdarts_vision.dataset.report import build_report
from localdarts_vision.dataset.store import (StoreError, check_chain, correct_dataset,
                                           open_dataset, read_corrections, sha256_bytes)
from localdarts_vision.dataset.verify import verify_dataset


def cli(args):
    try:
        return main(args)
    except SystemExit as exc:
        return exc.code


@pytest.fixture
def ds(tmp_path):
    return small_dataset(tmp_path)


def effective(ds, step='P01-1'):
    return next(s for s in open_dataset(ds).states() if s['step_id'] == step)


@pytest.mark.parametrize('target,fields', [
    ('state', {'dart_set': 2}), ('scene', {'dart_set': 2}),
    ('state', {'occlusion': 'stark'}),
    ('state', {'darts_on_board': [], 'dart_set': 2, 'occlusion': 'teilweise'}),
])
def test_correct_api_new_kinds_are_append_only(ds, target, fields):
    before = original_files(ds)
    target_fields = {'state_id': state_id(ds)} if target == 'state' else {'scene_id': 'P01'}
    record = correct_dataset(ds, **target_fields, **fields, reason='Metadaten geprüft', by='prüfer')
    assert all(record[k] == value for k, value in {**target_fields, **fields}.items())
    assert original_files(ds) == before
    assert not check_chain((ds / 'korrekturen.jsonl').read_bytes())[1]


@pytest.mark.parametrize('target,args', [
    ('state', ['--dart-set', '1']), ('scene', ['--dart-set', '2']),
    ('state', ['--occlusion', 'keine']), ('state', ['--occlusion', 'teilweise']),
    ('state', ['--occlusion', 'stark']),
    ('state', ['--darts-on-board', '', '--dart-set', '2', '--occlusion', 'stark']),
])
def test_correct_cli_accepts_new_kinds(ds, target, args):
    before = original_files(ds)
    value = state_id(ds) if target == 'state' else 'P01'
    assert cli(['correct', str(ds), f'--{target}', value, *args,
                '--reason', 'Test', '--by', 'test']) == 0
    assert original_files(ds) == before
    assert len(read_corrections(ds)) == 1


@pytest.mark.parametrize('fields', [
    {'state_id': 'nicht-vorhanden', 'dart_set': 2},
    {'scene_id': 'nicht-vorhanden', 'dart_set': 2},
    {'state_id': 'STATE', 'dart_set': 3},
    {'state_id': 'STATE', 'occlusion': 'erwartet'},
    {'state_id': 'STATE', 'occlusion': 'unbekannt'},
    {'state_id': 'STATE', 'occlusion': 'falsch'},
    {'state_id': 'STATE'},
    {'dart_set': 2},
    {'state_id': 'STATE', 'scene_id': 'P01', 'dart_set': 2},
    {'scene_id': 'P01', 'darts_on_board': []},
    {'scene_id': 'P01', 'occlusion': 'keine'},
    {'state_id': 'STATE', 'dart_set': 2, 'reason': ''},
    {'state_id': 'STATE', 'dart_set': 2, 'by': ''},
])
def test_invalid_api_correction_writes_nothing(ds, fields):
    # Ein vorhandener Legacy-Strom muss auch nach fehlgeschlagenem Append exakt bleiben.
    append_correction(ds, state_id=state_id(ds), darts_on_board=[])
    before = {p: p.read_bytes() for p in ds.rglob('*') if p.is_file()}
    fields = {**fields}
    if fields.get('state_id') == 'STATE':
        fields['state_id'] = state_id(ds)
    args = {'reason': 'Test', 'by': 'test', **fields}
    with pytest.raises((StoreError, ValueError)):
        correct_dataset(ds, **args)
    assert {p: p.read_bytes() for p in ds.rglob('*') if p.is_file()} == before


@pytest.mark.parametrize('args', [
    ['--state', 'STATE'], ['--state', 'STATE', '--dart-set', '3'],
    ['--scene', 'unbekannt', '--dart-set', '2'],
    ['--state', 'unbekannt', '--dart-set', '2'],
    ['--state', 'STATE', '--occlusion', 'unbekannt'],
    ['--scene', 'P01', '--darts-on-board', ''],
    ['--scene', 'P01', '--occlusion', 'keine'],
    ['--state', 'STATE', '--scene', 'P01', '--dart-set', '2'],
    ['--dart-set', '2'],
])
def test_invalid_cli_correction_writes_nothing(ds, args):
    args = [state_id(ds) if item == 'STATE' else item for item in args]
    before = original_files(ds)
    assert cli(['correct', str(ds), *args, '--reason', 'Test', '--by', 'test']) != 0
    assert original_files(ds) == before
    assert not (ds / 'korrekturen.jsonl').exists()


@pytest.mark.parametrize('missing', ['--reason', '--by'])
def test_cli_reason_and_author_required(ds, missing):
    args = ['correct', str(ds), '--state', state_id(ds), '--darts-on-board', '']
    args += ['--by', 'test'] if missing == '--reason' else ['--reason', 'Test']
    assert cli(args) != 0
    assert not (ds / 'korrekturen.jsonl').exists()


def test_legacy_correction_bytes_and_hash_chain_continue(ds):
    # Exakt die alten Felder, ohne Schemawechsel oder nachträgliche Erweiterungen.
    legacy = {'seq': 1, 't': '2026-11-06T12:00:00Z', 't_mono': 123.0,
              'event': 'korrektur', 'prev_sha256': None, 'state_id': state_id(ds),
              'darts_on_board': [], 'reason': 'Probe: entnommen', 'by': 'nutzer'}
    first = (json.dumps(legacy, ensure_ascii=False) + '\n').encode('utf-8')
    file = ds / 'korrekturen.jsonl'
    file.write_bytes(first)
    assert read_corrections(ds) == [legacy]
    old = effective(ds)
    assert old['effective_darts_on_board'] == [] and old['korrektur'] == legacy
    before = original_files(ds)
    correct_dataset(ds, state_id=state_id(ds), dart_set=2, reason='Set berichtigt', by='test')
    data = file.read_bytes()
    assert data.startswith(first)
    rows, errors = check_chain(data)
    assert not errors and len(rows) == 2
    assert rows[1]['seq'] == 2 and rows[1]['prev_sha256'] == sha256_bytes(first.rstrip(b'\n'))
    assert effective(ds)['effective_darts_on_board'] == []
    assert original_files(ds) == before


def test_last_correction_wins_independently_per_kind(ds):
    sid = state_id(ds)
    for fields in ({'darts_on_board': []}, {'occlusion': 'teilweise'}, {'dart_set': 1},
                   {'darts_on_board': [2]}, {'occlusion': 'stark'}, {'dart_set': 2}):
        append_correction(ds, state_id=sid, **fields)
    got = effective(ds)
    assert got['effective_darts_on_board'] == [2]
    assert got['effective_dart_set'] == 2
    assert got['effective_occlusion'] == {'value': 'stark', 'source': 'korrektur'}
    assert got['darts_on_board'] == [1] and got['korrigiert'] is True
    assert got['korrektur']  # Legacy-Belegungshinweis bleibt vorhanden.


@pytest.mark.parametrize('plan_set,state_set,expected', [
    (None, None, 1), (2, None, 2), (2, 1, 1), (1, 2, 2),
])
def test_effective_set_falls_back_to_state_plan_default(tmp_path, plan_set, state_set, expected):
    scene = make_scene(spec=[('place', 1, T20), ('remove', [1])])
    if plan_set is not None:
        scene['dart_set'] = plan_set
    ds = small_dataset(tmp_path, scenes=[scene], state_fields={'P01-1': {'dart_set': state_set}})
    assert effective(ds)['effective_dart_set'] == expected


@pytest.mark.parametrize('scene_first', [True, False])
def test_scene_set_correction_has_priority_over_state_and_applies_to_whole_scene(ds, scene_first):
    records = [{'scene_id': 'P01', 'dart_set': 2}, {'state_id': state_id(ds), 'dart_set': 1}]
    for record in records if scene_first else reversed(records):
        append_correction(ds, **record)
    states = open_dataset(ds).states()
    assert states and all(s['effective_dart_set'] == 2 for s in states)


def test_scene_set_latest_wins_without_changing_other_scene(tmp_path):
    scenes = [make_scene('P01', 'F01', spec=[('place', 1, T20), ('remove', [1])]),
              make_scene('P02', 'F02', spec=[('place', 1, T20), ('remove', [1])])]
    ds = small_dataset(tmp_path, scenes=scenes)
    for dart_set in (1, 2):
        append_correction(ds, scene_id='P01', dart_set=dart_set)
    for state in open_dataset(ds).states():
        assert state['effective_dart_set'] == (2 if state['scene_id'] == 'P01' else 1)
        assert state['effective_darts_on_board'] == state['darts_on_board']


def test_state_set_correction_is_scoped_to_one_state(ds):
    sid = state_id(ds)
    append_correction(ds, state_id=sid, dart_set=2)
    for state in open_dataset(ds).states():
        assert state['effective_dart_set'] == (2 if state['state_id'] == sid else 1)
        assert state['effective_darts_on_board'] == state['darts_on_board']


def test_uncorrected_occupancy_compatibility(ds):
    got = effective(ds)
    assert got['effective_darts_on_board'] == got['darts_on_board'] == [1]
    assert got['korrigiert'] is False


@pytest.mark.parametrize('damage', ['hash', 'truncated'])
def test_new_correction_never_repairs_or_rewrites_damaged_legacy_chain(ds, damage):
    append_correction(ds, state_id=state_id(ds), darts_on_board=[])
    file = ds / 'korrekturen.jsonl'
    original = file.read_bytes()
    file.write_bytes(original + (original if damage == 'hash' else b'{"seq": 2'))
    damaged = file.read_bytes()
    with pytest.raises((StoreError, ValueError)):
        correct_dataset(ds, state_id=state_id(ds), dart_set=2, reason='Test', by='test')
    assert file.read_bytes() == damaged


@pytest.mark.parametrize('expected,confirmed,result', [
    (False, {}, ('unbekannt', 'plan')),
    (True, {}, ('erwartet', 'plan')),
    (True, {'occlusion': 'keine'}, ('erwartet', 'plan')),
    (False, {'occlusion': 'stark'}, ('unbekannt', 'plan')),
    (True, {'occlusion': 'keine', 'occlusion_explicit': False}, ('erwartet', 'plan')),
    (True, {'occlusion': 'keine', 'occlusion_explicit': 1}, ('erwartet', 'plan')),
    (True, {'occlusion': 'keine', 'occlusion_explicit': True}, ('keine', 'nutzer')),
    (False, {'occlusion': 'teilweise', 'occlusion_explicit': True}, ('teilweise', 'nutzer')),
    (False, {'occlusion': 'stark', 'occlusion_explicit': True}, ('stark', 'nutzer')),
])
def test_effective_occlusion_requires_literal_explicit_user_choice(tmp_path, expected, confirmed, result):
    scene = make_scene(spec=[('place', 1, T20), ('remove', [1])])
    scene['steps'][0]['occlusion_expected'] = expected
    ds = small_dataset(tmp_path, scenes=[scene], confirmations={'P01-1': confirmed})
    assert effective(ds)['effective_occlusion'] == dict(zip(('value', 'source'), result))


@pytest.mark.parametrize('value', ['keine', 'teilweise', 'stark'])
def test_corrected_occlusion_overrides_explicit_user(tmp_path, value):
    ds = small_dataset(tmp_path, confirmations={'P01-1': {
        'occlusion': 'teilweise', 'occlusion_explicit': True}})
    append_correction(ds, state_id=state_id(ds), occlusion=value)
    assert effective(ds)['effective_occlusion'] == {'value': value, 'source': 'korrektur'}


@pytest.mark.parametrize('fields', [
    {'state_id': 'STATE', 'dart_set': 2}, {'scene_id': 'P01', 'dart_set': 2},
    {'state_id': 'STATE', 'occlusion': 'stark'},
    {'state_id': 'STATE', 'darts_on_board': [], 'dart_set': 2, 'occlusion': 'keine'},
])
def test_verify_accepts_new_corrections_as_warning_and_cli_exit_zero(ds, fields, capsys):
    baseline = verify_dataset(ds)
    assert baseline.ok, baseline.errors
    fields = {k: state_id(ds) if v == 'STATE' else v for k, v in fields.items()}
    append_correction(ds, **fields)
    before = original_files(ds)
    report = verify_dataset(ds)
    assert report.ok, report.errors
    assert report.stats['corrections'] == 1
    assert any('Korrektur' in warning for warning in report.warnings)
    assert cli(['verify', str(ds), '--json']) == 0
    assert json.loads(capsys.readouterr().out)['ok'] is True
    assert original_files(ds) == before


@pytest.mark.parametrize('target', ['state', 'scene'])
def test_verify_rejects_unknown_correction_target(ds, target):
    fields = {'state_id': 'unbekannt', 'dart_set': 2} if target == 'state' else {
        'scene_id': 'unbekannt', 'dart_set': 2}
    append_correction(ds, **fields)
    report = verify_dataset(ds)
    assert not report.ok
    assert any('unbekannt' in error for error in report.errors)


@pytest.mark.parametrize('target', ['state', 'scene'])
def test_default_report_excludes_holdout_correction_details(tmp_path, target, capsys):
    scene = make_scene('H01', 'FH', 'holdout', spec=[('place', 1, T20), ('remove', [1])])
    ds = small_dataset(tmp_path, scenes=[scene])
    fields = {'state_id': state_id(ds, 'H01-1'), 'darts_on_board': [3]} if target == 'state' else {
        'scene_id': 'H01', 'dart_set': 2}
    # Echte Legacy-Belegung reproduziert den MITTEL-Befund unabhängig von neuen Arten.
    from localdarts_vision.dataset.store import EventLog
    EventLog(ds / 'korrekturen.jsonl').append('korrektur', reason='HOLDOUT_FREITEXT_GEHEIM',
                                           by='HOLDOUT_URHEBER_GEHEIM', **fields)
    before = original_files(ds)
    assert cli(['report', str(ds)]) == 0
    page = (ds / 'report.html').read_text(encoding='utf-8')
    captured = capsys.readouterr()
    output = page + captured.out + captured.err
    for secret in ('HOLDOUT_FREITEXT_GEHEIM', 'HOLDOUT_URHEBER_GEHEIM',
                   fields.get('state_id', 'H01'), '[3]'):
        assert secret not in output
    assert not (ds / 'holdout_access.log').exists()
    assert all((ds / name).read_bytes() == data for name, data in before.items())


def test_report_with_holdout_keeps_legacy_correction_visible_and_logs_access(tmp_path):
    ds = small_dataset(tmp_path, scenes=[make_scene(split='holdout', spec=[
        ('place', 1, T20), ('remove', [1])])])
    correct_dataset(ds, state_id(ds), [], 'Sichtbare Freigabe', 'test')
    assert 'Sichtbare Freigabe' in build_report(ds, include_holdout=True).read_text(encoding='utf-8')
    assert (ds / 'holdout_access.log').read_text(encoding='utf-8').strip()
