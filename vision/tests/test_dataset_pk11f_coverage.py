"""Coverage-CLI, exakte Vertragszählungen und strikte Holdout-Isolation."""
import json
from pathlib import Path

import pytest

from dataset_fakes import T20, make_scene
from dataset_pk11f_fakes import original_files, small_dataset
from test_dataset_pk11f import cli


@pytest.mark.parametrize('as_json', [False, True])
def test_coverage_accepts_multiple_datasets_and_writes_nothing(tmp_path, capsys, as_json):
    datasets = []
    for name, split in [('dev-data', 'dev'), ('probe-data', 'probe')]:
        folder = tmp_path / name
        folder.mkdir()
        datasets.append(small_dataset(folder, scenes=[make_scene(split=split, spec=[
            ('place', 1, T20), ('remove', [1])])]))
    before = [original_files(ds) for ds in datasets]
    assert cli(['coverage', *map(str, datasets), *(['--json'] if as_json else [])]) == 0
    output = capsys.readouterr().out
    assert output.strip()
    if as_json:
        assert isinstance(json.loads(output), (dict, list))
    assert [original_files(ds) for ds in datasets] == before


def test_coverage_never_reads_holdout_states_or_images_or_creates_access_log(tmp_path, monkeypatch, capsys):
    scenes = [make_scene('D01', 'FD', 'dev', spec=[('place', 1, T20), ('remove', [1])]),
              make_scene('H01', 'FH', 'holdout', spec=[('place', 1, T20), ('remove', [1])])]
    ds = small_dataset(tmp_path, scenes=scenes)
    before = original_files(ds)
    real_open = Path.open

    def guarded_open(path, *args, **kwargs):
        assert 'states_holdout' not in path.parts, f'Coverage liest Holdout: {path}'
        assert path.name != 'holdout_access.log', 'Coverage protokolliert Holdout-Zugriff'
        return real_open(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, 'open', guarded_open)
        assert cli(['coverage', str(ds), '--json']) == 0
        assert json.loads(capsys.readouterr().out)
    assert original_files(ds) == before
    assert not (ds / 'holdout_access.log').exists()


def expected_counts(n=0, sets=(0, 0), sectors=None, rings=None, tags=None):
    return {'n': n, 'sets': dict(zip(('1', '2'), sets)),
            'sektoren': {**dict.fromkeys([*map(str, range(1, 21)), 'bull', 'miss'], 0),
                         **(sectors or {})},
            'ringe': {**dict.fromkeys(['single', 'double', 'triple', 'bull', 'miss'], 0),
                      **(rings or {})}, 'tags': tags or {}}


def test_coverage_exact_dimensions_and_effective_sets(tmp_path, capsys):
    from dataset_pk11f_fakes import append_correction, state_id
    scenes, confirmations = [], {}
    # Numeric sectors (including 20), all rings, both bulls and miss; confirmed fields win.
    fields = ['S1', 'D2', 'T3', 'T20', 'S25', 'D25', 'MISS']
    for i, field in enumerate(fields, 1):
        sid = f'D{i:02}'
        scenes.append(make_scene(sid, f'F{i:02}', tags=['alle', 'gerade' if i % 2 == 0 else 'ungerade'],
                                 spec=[('place', 1, T20), ('remove', [1])]))
        confirmations[f'{sid}-1'] = {'field': field, 'outcome': 'korrigiert' if i % 2 else 'bestaetigt'}
    ds = small_dataset(tmp_path, scenes=scenes, confirmations=confirmations)
    append_correction(ds, state_id=state_id(ds, 'D01-1'), dart_set=2)
    append_correction(ds, scene_id='D02', dart_set=2)
    # Scene priority beats the later state correction; independent kinds preserve the set.
    append_correction(ds, state_id=state_id(ds, 'D02-1'), dart_set=1)
    append_correction(ds, state_id=state_id(ds, 'D01-1'), darts_on_board=[])
    before = original_files(ds)
    assert cli(['coverage', str(ds), '--json']) == 0
    counts = expected_counts(7, (5, 2),
        {'1': 1, '2': 1, '3': 1, '20': 1, 'bull': 2, 'miss': 1},
        {'single': 1, 'double': 1, 'triple': 2, 'bull': 2, 'miss': 1},
        {'alle': 7, 'gerade': 3, 'ungerade': 4})
    assert json.loads(capsys.readouterr().out) == {
        'datasets': {'fixture': counts}, 'gesamt': counts, 'nur_holdout_sektoren': []}
    assert original_files(ds) == before


def test_coverage_exact_assessed_placement_filter(tmp_path, capsys):
    scenes = [make_scene(f'D{i}', f'F{i}', tags=['gezählt'],
                        spec=[('place', 1, T20), ('remove', [1])]) for i in range(1, 9)]
    confirmations = {
        'D2-1': {'outcome': 'korrigiert'},
        'D3-1': {'outcome': 'unbestimmt'},
        'D4-1': {'outcome': 'nicht_platziert'},
        'D5-1': {'field': None}, 'D6-1': {'field': ''},
    }
    ds = small_dataset(tmp_path, scenes=scenes, confirmations=confirmations, state_fields={
        'D7-1': {'kind': 'before'},
        'D8-1': {'planned': {'action': 'remove', 'darts': [1]}},
    })
    assert cli(['coverage', str(ds), '--json']) == 0
    counts = expected_counts(2, (2, 0), {'20': 2}, {'triple': 2}, {'gezählt': 2})
    assert json.loads(capsys.readouterr().out) == {
        'datasets': {'fixture': counts}, 'gesamt': counts, 'nur_holdout_sektoren': []}


def test_coverage_exact_dataset_totals_and_plan_only_holdout_sectors(tmp_path, capsys, monkeypatch):
    import math

    def target(sector):
        angle = math.radians(18 * sector)  # 0=20, 1=1, 2=18
        return {'x_mm': 130 * math.sin(angle), 'y_mm': 130 * math.cos(angle),
                'field': ['S20', 'S1', 'S18'][sector], 'ring_zone': 'single_aussen', 'boundary': None}

    datasets = []
    for name, split, sector in [('dev-data', 'dev', 0), ('probe-data', 'probe', 1)]:
        folder = tmp_path / name
        folder.mkdir()
        scenes = [make_scene('D01', 'FD', split, tags=[split], spec=[
            ('place', 1, target(sector)), ('remove', [1])])]
        scenes += [make_scene(f'H{i}', f'FH{i}', 'holdout', spec=[
            ('place', 1, target(i)), ('remove', [1])]) for i in range(3)]
        ds = small_dataset(folder, scenes=scenes)
        meta_path = ds / 'dataset.json'
        meta = json.loads(meta_path.read_text(encoding='utf-8'))
        meta['dataset_id'] = name
        meta_path.write_text(json.dumps(meta), encoding='utf-8')
        datasets.append(ds)
    before = [original_files(ds) for ds in datasets]
    real_open = Path.open

    def guarded_open(path, *args, **kwargs):
        assert 'states_holdout' not in path.parts
        assert path.suffix != '.png'
        assert path.name != 'holdout_access.log'
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded_open)
    assert cli(['coverage', *map(str, datasets), '--json']) == 0
    # Exclusive sectors are computed across both plans, including unassessed placements.
    expected = {'datasets': {'dev-data': expected_counts(1, (1, 0), {'20': 1}, {'single': 1}, {'dev': 1}),
                             'probe-data': expected_counts(1, (1, 0), {'1': 1}, {'single': 1}, {'probe': 1})},
                'gesamt': expected_counts(2, (2, 0), {'20': 1, '1': 1}, {'single': 2}, {'dev': 1, 'probe': 1}),
                'nur_holdout_sektoren': [18]}
    assert json.loads(capsys.readouterr().out) == expected
    monkeypatch.undo()
    assert [original_files(ds) for ds in datasets] == before
