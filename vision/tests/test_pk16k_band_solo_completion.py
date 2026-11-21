"""Review 6 HOCH 1: Vervollständigung eines nur in einer Kamera gebuchten Darts.

Erwartung aus der Physik, nicht aus dem Code: Wird dieselbe Sicht nur vollständiger
(optional mit späten Sichten), ist das derselbe ruhende Dart → nie eine zweite Buchung
(Sperre zulässig). Echte Folgedarts außerhalb der K-Geraden bzw. weiter als L_max
werden gebucht; der kollineare Folgedart vor der Spitze in nur einer Kamera ist der
Zwilling der Vervollständigung und fällt unter P-B2 (Sperre, E-56).
"""
import pytest

from pk16k_band_cases import solo_completion_specs
from pk16k_band_helpers import run_spec, outcome, paths, phases
from test_pk16k_camera_outage import no_hardware


@pytest.mark.parametrize("sp", solo_completion_specs(), ids=lambda s: s["name"])
@paths
@phases
def test_solo_completion(monkeypatch, sp, timed, ticks):
    worker, machine = run_spec(monkeypatch, sp, timed, ticks)
    hits, locked = outcome(worker, machine)
    if sp["expect"] == 1:
        assert hits == 1, sp["name"]
    elif "p_b2" in sp["tags"]:
        assert (hits, locked) == (1, True), sp["name"]
    else:
        assert (hits, locked) == (2, False), sp["name"]


@pytest.mark.parametrize("name", ("solo-follow-axial-beyond-S15", "solo-follow-lateral25-S20"))
@paths
def test_band_error_is_not_independent(monkeypatch, name, timed):
    """Review 6 NIEDRIG 2: Kalibrierfehler in der Bandprüfung → Sperre, nie Buchung."""
    from localdarts_vision.detection import machine as module
    from localdarts_vision.calibration import CalibrationError
    import test_pk16k_camera_outage as outage
    from test_pk16k_assignment_invariants import use_feed
    from pk16k_band_cases import render

    sp = next(s for s in solo_completion_specs() if s["name"] == name)
    original = outage.images
    monkeypatch.setattr(outage, "images", lambda scene, index:
                        render(sp[scene], index, original) if scene in ("A", "B") else original(scene, index))
    worker = outage.Harness()
    machine = use_feed(worker, timed, monkeypatch)
    worker.hold("A", 7)
    assert len(worker.messages("dart")) == 1

    def broken(*args, **kwargs):
        raise CalibrationError("Testfehler")

    monkeypatch.setattr(module, "_dart_length_px", broken)
    worker.hold("B", 18)
    assert outcome(worker, machine) == (1, True)
    views = machine.board_debug["assignment"]["views"]
    assert views and all(v["comparisons"][0].get("error") == "kalibrierung" for v in views.values())
