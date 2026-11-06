"""PK-11f Nachbesserung: Standard-Report liest Holdout nie; verify bleibt vollständig; HTTP/Resume-Regressionen."""
import os
import threading
from pathlib import Path

from dataset_fakes import CAMS, T20, confirm_current, make_env, make_scene, state_jsons
from dataset_pk11f_fakes import original_files, small_dataset, state_id
from localdarts_vision.dataset.report import build_report
from localdarts_vision.dataset.server import make_server
from localdarts_vision.dataset.session import CaptureConfig
from localdarts_vision.dataset.verify import verify_dataset
from test_dataset_pk11f import cli
from test_dataset_server import _req

ONE = [('place', 1, T20), ('remove', [1])]
SECRETS = ('H01', 'H02', 'holdout_flag_geheim')


def holdout_guard(monkeypatch):
    def check(path, what):
        parts = Path(os.fspath(path)).parts
        assert 'states_holdout' not in parts, f'Report greift auf Holdout zu ({what}): {path}'

    for name in ('glob', 'rglob', 'iterdir', 'is_dir', 'exists', 'stat'):
        def make(real, name=name):
            def guarded(path, *args, **kwargs):
                check(path, name)
                return real(path, *args, **kwargs)
            return guarded
        monkeypatch.setattr(Path, name, make(getattr(Path, name)))
    for name in ('scandir', 'listdir'):
        def make_os(real, name=name):
            def guarded(path='.', *args, **kwargs):
                check(path, f'os.{name}')
                return real(path, *args, **kwargs)
            return guarded
        monkeypatch.setattr(os, name, make_os(getattr(os, name)))
    real_open = Path.open

    def guarded_open(path, *args, **kwargs):
        check(path, 'open')
        assert path.name != 'holdout_access.log', 'Report protokolliert Holdout-Zugriff'
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded_open)


def assert_no_holdout(text):
    for secret in SECRETS:
        assert secret not in text, secret


def flagged_dataset(tmp_path):
    scenes = [make_scene('D01', 'FD', 'dev', spec=ONE), make_scene('H01', 'FH', 'holdout', spec=ONE)]
    return small_dataset(tmp_path, scenes=scenes,
                         state_fields={'H01-1': {'flags': ['holdout_flag_geheim']}})


def test_default_report_never_reads_holdout_and_hides_flags(tmp_path, monkeypatch, capsys):
    ds = flagged_dataset(tmp_path)
    holdout_guard(monkeypatch)
    assert cli(['report', str(ds)]) == 0
    monkeypatch.undo()
    captured = capsys.readouterr()
    assert_no_holdout((ds / 'report.html').read_text(encoding='utf-8') + captured.out + captured.err)
    assert not (ds / 'holdout_access.log').exists()


def test_default_report_hides_holdout_verify_errors(tmp_path, monkeypatch, capsys):
    ds = flagged_dataset(tmp_path)
    next(p for p in (ds / 'states_holdout').rglob('*.png')).unlink()
    holdout_guard(monkeypatch)
    cli(['report', str(ds)])
    monkeypatch.undo()
    captured = capsys.readouterr()
    assert_no_holdout((ds / 'report.html').read_text(encoding='utf-8') + captured.out + captured.err)
    assert not (ds / 'holdout_access.log').exists()


def unrecorded_holdout_dataset(tmp_path):
    scenes = [make_scene('D01', 'FD', 'dev', spec=ONE), make_scene('H02', 'FH', 'holdout', spec=ONE)]
    e = make_env(tmp_path, scenes=scenes)
    e.drv.until('BEREIT')
    e.rig.place(1)
    e.drv.until('BESTAETIGUNG')
    confirm_current(e.session)
    e.rig.remove([1])
    e.drv.until('BESTAETIGUNG')
    confirm_current(e.session)
    e.store.close()  # sofort schließen: H02 bleibt unaufgenommen
    return e.ds


def test_default_report_hides_unrecorded_holdout_scene_but_verify_reports_it(tmp_path, monkeypatch):
    ds = unrecorded_holdout_dataset(tmp_path)
    assert any('H02' in w and 'nicht aufgenommen' in w for w in verify_dataset(ds).warnings)
    holdout_guard(monkeypatch)
    page = build_report(ds).read_text(encoding='utf-8')
    monkeypatch.undo()
    assert_no_holdout(page)
    assert 'nicht aufgenommen' not in page
    assert not (ds / 'holdout_access.log').exists()


def test_verify_stays_complete_including_holdout(tmp_path, capsys):
    ds = flagged_dataset(tmp_path)
    assert any('holdout_flag_geheim' in w for w in verify_dataset(ds).warnings)
    assert cli(['verify', str(ds)]) == 0
    assert 'holdout_flag_geheim' in capsys.readouterr().out


def test_report_with_holdout_shows_flags_and_logs_access(tmp_path):
    ds = flagged_dataset(tmp_path)
    page = build_report(ds, include_holdout=True).read_text(encoding='utf-8')
    assert 'holdout_flag_geheim' in page
    assert (ds / 'holdout_access.log').read_text(encoding='utf-8').strip()


# --- HTTP: remove ohne Verdeckung ---------------------------------------------------------------

def test_http_remove_without_occlusion_still_confirms(tmp_path):
    e = make_env(tmp_path, scenes=[make_scene(spec=ONE)], config=CaptureConfig(burst=1, settle_s=.1))
    e.drv.until('BEREIT')
    e.rig.place(1)
    e.drv.until('BESTAETIGUNG')
    confirm_current(e.session)
    e.rig.remove([1])
    e.drv.until('BESTAETIGUNG')
    server = make_server(e.session, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        body = {'step_id': e.session.state()['step']['step_id'], 'outcome': 'bestaetigt'}
        assert _req(server, 'POST', '/api/confirm', body)[0] == 200
        assert next(s for s in state_jsons(e.ds) if s['kind'] == 'removed')['confirmed']
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        e.store.close()


# --- Resume eines Altbestands ohne occlusion_explicit ------------------------------------------

def test_resume_open_legacy_dataset_without_occlusion_explicit(tmp_path):
    spec = [('place', 1, T20), ('place', 2, T20), ('remove', [1, 2])]
    e = make_env(tmp_path, scenes=[make_scene(spec=spec)])
    real_confirm = e.store.confirm

    def legacy_confirm(state_id, confirmed, *args, **kwargs):
        return real_confirm(state_id, {k: v for k, v in confirmed.items()
                                       if k != 'occlusion_explicit'}, *args, **kwargs)

    e.store.confirm = legacy_confirm
    e.drv.until('BEREIT')
    e.rig.place(1)
    e.drv.until('BESTAETIGUNG')
    confirm_current(e.session)
    assert all('occlusion_explicit' not in (s.get('confirmed') or {}) for s in state_jsons(e.ds))
    e.store.close()
    del e.session, e.store
    e2 = make_env(tmp_path, scenes=[make_scene(spec=spec)], resume=True)
    try:
        assert e2.session.state()['step']['step_id'] == 'P01-2'
        e2.rig.place(1)
        e2.drv.until('BEREIT')
        e2.rig.place(2)
        e2.drv.until('BESTAETIGUNG')
        confirm_current(e2.session)
    finally:
        e2.store.close()


# --- Dev -> Holdout -> Dev: Leer-Basis zeigt auf unsichtbaren Holdout-Zustand --------------------

def interleaved_dataset(tmp_path):
    scenes = [make_scene('D01', 'FD', 'dev', spec=ONE), make_scene('H01', 'FH', 'holdout', spec=ONE),
              make_scene('D02', 'FD', 'dev', spec=ONE)]
    return small_dataset(tmp_path, scenes=scenes)


def test_default_report_interleaved_scenes_no_holdout_id_no_false_error(tmp_path, monkeypatch):
    ds = interleaved_dataset(tmp_path)
    assert verify_dataset(ds).ok
    holdout_guard(monkeypatch)
    hidden = verify_dataset(ds, include_holdout=False)
    page = build_report(ds).read_text(encoding='utf-8')
    monkeypatch.undo()
    assert hidden.errors == [], hidden.errors
    assert_no_holdout(chr(10).join(hidden.errors + hidden.warnings) + page)
    assert 'Leer-Basis' not in page
    assert not (ds / 'holdout_access.log').exists()


def test_full_verify_interleaved_scenes_no_errors(tmp_path, capsys):
    ds = interleaved_dataset(tmp_path)
    report = verify_dataset(ds)
    assert report.errors == [], report.errors
    assert cli(['verify', str(ds)]) == 0


# --- Runde 4: Dev-Leeraufnahme mit Holdout-Basis wird weiter auf Dev-Zustand geprüft ----------------

def _bad_dev_empty_dataset(tmp_path, changed_px, extra=None):
    for sub in ('probe', 'real'):
        (tmp_path / sub).mkdir()
    probe = interleaved_dataset(tmp_path / 'probe')
    basis = state_id(probe, 'H01-empty')
    leer = {'state_id': basis, 'min_change_px': 10, 'changed_px': changed_px}
    fields = {'D02-empty': {'leer_basis': leer, **(extra or {})}}
    scenes = [make_scene('D01', 'FD', 'dev', spec=ONE), make_scene('H01', 'FH', 'holdout', spec=ONE),
              make_scene('D02', 'FD', 'dev', spec=ONE)]
    return small_dataset(tmp_path / 'real', scenes=scenes, state_fields=fields)


def _filtered_errors(ds, monkeypatch):
    holdout_guard(monkeypatch)
    hidden = verify_dataset(ds, include_holdout=False)
    monkeypatch.undo()
    return hidden


def test_filtered_verify_reports_incomplete_changed_px_on_dev_empty(tmp_path, monkeypatch):
    ds = _bad_dev_empty_dataset(tmp_path, {})
    assert verify_dataset(ds).errors
    hidden = _filtered_errors(ds, monkeypatch)
    assert any('D02-empty' in e for e in hidden.errors), hidden.errors
    assert_no_holdout(chr(10).join(hidden.errors + hidden.warnings))


def test_filtered_verify_reports_exceeded_limit_on_dev_empty(tmp_path, monkeypatch):
    ds = _bad_dev_empty_dataset(tmp_path, dict.fromkeys(CAMS, 100))
    assert verify_dataset(ds).errors
    hidden = _filtered_errors(ds, monkeypatch)
    assert any('D02-empty' in e for e in hidden.errors), hidden.errors
    assert_no_holdout(chr(10).join(hidden.errors + hidden.warnings))
