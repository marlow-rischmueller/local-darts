"""G4: jede Selbstveränderung, einschließlich aktiver Zwillingsgrenzen."""
import pytest
from pk16k_band_cases import safety_specs
from pk16k_band_helpers import check_spec, paths, phases
from test_pk16k_camera_outage import no_hardware


@pytest.mark.parametrize("sp", safety_specs(), ids=lambda s: s["name"])
@paths
@phases
def test_safety_spec(monkeypatch, sp, timed, ticks):
    check_spec(monkeypatch, sp, timed, ticks)
