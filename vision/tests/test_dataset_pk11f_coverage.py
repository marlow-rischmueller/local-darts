"""Coverage-CLI und strikte Holdout-Isolation ohne Zugriff auf echte Daten.

Das JSON-Zählschema und die Definition 'bewertet' sind im Auftrag offen;
Zähldimensionen werden nach deren Klärung ergänzt, keine erfundenen Schlüssel.
"""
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
