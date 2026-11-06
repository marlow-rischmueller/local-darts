"""PK-11f: kleine synthetische Datensätze, ausschließlich unter pytest tmp_path.

Kein CaptureSession-Umweg: Auch historische Metadaten werden vor Veröffentlichung
gesetzt, sodass die Originalhashes für verify gültig bleiben.
"""
import json

import numpy as np

from dataset_fakes import CAMS, T20, make_plan_dict, make_scene, write_plan
from localdarts_vision.dataset.plan import load_plan
from localdarts_vision.dataset.store import DatasetStore, EventLog


def small_dataset(tmp_path, scenes=None, state_fields=None, confirmations=None):
    scenes = scenes or [make_scene(spec=[('place', 1, T20), ('remove', [1])])]
    plan = load_plan(write_plan(tmp_path / 'fixture-plan.json', make_plan_dict(scenes)))
    store = DatasetStore.create(tmp_path / 'data', 'fixture', plan, {'config': {'burst': 1}})
    basis = None
    try:
        for scene in plan.scenes:
            board, previous = [], None
            records = [(f"{scene['scene_id']}-empty", 'empty', None)] + [
                (step['step_id'], 'after' if step['action'] == 'place' else 'removed', step)
                for step in scene['steps']]
            for step_id, kind, step in records:
                if kind == 'after':
                    board.append(step['dart'])
                elif kind == 'removed':
                    board = [d for d in board if d not in step['darts']]
                record = {'scene_id': scene['scene_id'], 'step_id': step_id,
                          'split': scene['split'], 'kind': kind, 'prev_state_id': previous,
                          'darts_on_board': list(board), 'planned': step,
                          'dart_set': scene.get('dart_set', 1), 'flags': [], 'change': {}}
                if kind == 'empty' and basis:
                    record['leer_basis'] = {'state_id': basis, 'min_change_px': 25,
                                           'changed_px': dict.fromkeys(CAMS, 0)}
                record.update((state_fields or {}).get(step_id, {}))
                # None in state_fields removes an optional historical field.
                record = {key: value for key, value in record.items()
                          if value is not None or key in ('prev_state_id', 'planned')}
                value = len(store.states) * 7 + 20
                state = store.publish(record, {cam: [(np.full((24, 32, 3), value, np.uint8),
                                                      float(value))] for cam in CAMS})
                previous = state['state_id']
                if kind == 'empty':
                    basis = previous
                else:
                    confirmed = {'outcome': 'bestaetigt', 'field': step.get('target', {}).get('field'),
                                 'position': {'method': 'keine', 'x_mm': None, 'y_mm': None,
                                              'uncertainty_mm': None}, 'occlusion': 'keine'}
                    confirmed.update((confirmations or {}).get(step_id, {}))
                    store.confirm(previous, confirmed, [])
        return store.path
    finally:
        store.close()


def original_files(ds):
    return {p.relative_to(ds).as_posix(): p.read_bytes() for p in ds.rglob('*')
            if p.is_file() and p.name != 'korrekturen.jsonl'}


def state_id(ds, step_id='P01-1'):
    for sub in ('states', 'states_holdout'):
        for file in (ds / sub).glob('*/state.json'):
            state = json.loads(file.read_text(encoding='utf-8'))
            if state['step_id'] == step_id:
                return state['state_id']
    raise AssertionError(f'Fixture fehlt: {step_id}')


def append_correction(ds, **fields):
    """Unabhängig vom correct-Writer: lesbaren Legacy-/neuen Stream aufbauen."""
    log = EventLog(ds / 'korrekturen.jsonl')
    if log.path.exists():
        log.load()
    return log.append('korrektur', reason='Testkorrektur', by='test', **fields)
