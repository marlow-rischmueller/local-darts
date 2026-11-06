"""SIMULIERT: echtes HTTP -> CaptureSession -> persistierte Bestätigung."""
import threading

import pytest

from dataset_fakes import T20, make_env, make_scene, state_jsons
from dataset_pk11f_fakes import original_files
from localdarts_vision.dataset.server import make_server
from localdarts_vision.dataset.session import CaptureConfig
from test_dataset_server import _req


@pytest.fixture
def pending(tmp_path):
    e = make_env(tmp_path, scenes=[make_scene(spec=[('place', 1, T20), ('remove', [1])])],
                 config=CaptureConfig(burst=1, settle_s=.1))
    e.drv.until('BEREIT')
    e.rig.place(1)
    e.drv.until('BESTAETIGUNG')
    server = make_server(e.session, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield e, server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        e.store.close()


def payload(e, outcome):
    return {'step_id': e.session.state()['step']['step_id'], 'outcome': outcome,
            'field': 'T20', 'position': {'method': 'keine', 'x_mm': None, 'y_mm': None,
                                       'uncertainty_mm': None}}


@pytest.mark.parametrize('outcome', ['bestaetigt', 'korrigiert', 'unbestimmt', 'nicht_platziert'])
def test_http_place_without_occlusion_is_422_and_writes_nothing(pending, outcome):
    e, server = pending
    before = original_files(e.ds)
    status, _ = _req(server, 'POST', '/api/confirm', payload(e, outcome))
    assert status == 422
    assert original_files(e.ds) == before
    assert e.session.state()['phase'] == 'BESTAETIGUNG'


@pytest.mark.parametrize('occlusion', ['keine', 'teilweise', 'stark'])
def test_http_explicit_occlusion_persists_literal_provenance(pending, occlusion):
    e, server = pending
    body = {**payload(e, 'bestaetigt'), 'occlusion': occlusion}
    assert _req(server, 'POST', '/api/confirm', body)[0] == 200
    state = next(s for s in state_jsons(e.ds) if s['kind'] == 'after')
    assert state['confirmed']['occlusion'] == occlusion
    assert state['confirmed'].get('occlusion_explicit') is True


@pytest.mark.parametrize('occlusion', ['', None, 'unbekannt'])
def test_http_invalid_occlusion_is_422(pending, occlusion):
    e, server = pending
    before = original_files(e.ds)
    body = {**payload(e, 'bestaetigt'), 'occlusion': occlusion}
    assert _req(server, 'POST', '/api/confirm', body)[0] == 422
    assert original_files(e.ds) == before
