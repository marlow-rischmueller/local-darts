"""G3/G5: aktive Zwillingspartner statt xfail oder vorgetäuschter Trennbarkeit."""
import numpy as np
import pytest

from pk16k_band_cases import twin_specs, render
from pk16k_band_helpers import run_spec, outcome, DOUBLE, phases, paths
import test_pk16k_camera_outage as outage
from test_pk16k_camera_outage import no_hardware


@pytest.mark.parametrize("pair", twin_specs(), ids=lambda pair: pair[0]["name"])
@paths
@phases
def test_twins_are_decided_equally(monkeypatch, pair, timed, ticks):
    original = outage.images
    a, b = pair
    for cid in outage.IDS:
        left = render(a['B'], 0, original)[cid]
        right = render(b['B'], 0, original)[cid]
        assert np.count_nonzero(np.any(left != right, axis=2)) < 120
    results = []
    for sp in pair:
        with monkeypatch.context() as patch:
            worker, machine = run_spec(patch, sp, timed, ticks)
            results.append(outcome(worker, machine))
    assert results[0] == results[1]
    assert results[0] == ((2, False) if a['name'] in DOUBLE else (1, True))
