"""G4: Nachsacken bleibt im vorhandenen Wackelpfad."""
import pytest
from pk16k_band_cases import droop_specs
from pk16k_band_helpers import check_spec, paths, phases
from test_pk16k_camera_outage import no_hardware


@pytest.mark.parametrize("sp", droop_specs(), ids=lambda s: s["name"])
@paths
@phases
def test_droop_spec(monkeypatch, sp, timed, ticks):
    check_spec(monkeypatch, sp, timed, ticks)
