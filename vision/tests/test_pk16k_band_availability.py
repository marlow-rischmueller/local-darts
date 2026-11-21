"""G4: Folgewürfe mit fest benannten Fehlsperren und Detektionsgrenzen."""
import pytest
from pk16k_band_cases import avail_specs
from pk16k_band_helpers import check_spec, paths, phases
from test_pk16k_camera_outage import no_hardware


@pytest.mark.parametrize("sp", avail_specs(), ids=lambda s: s["name"])
@paths
@phases
def test_availability_spec(monkeypatch, sp, timed, ticks):
    check_spec(monkeypatch, sp, timed, ticks)
