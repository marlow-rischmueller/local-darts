"""Worker-Läufe und explizite G4-Erwartungen; keine Abhängigkeit vom Prototyp."""
import pytest

import test_pk16k_camera_outage as outage
from test_pk16k_assignment_invariants import use_feed
from pk16k_band_cases import render


# G4: solo=6 sperrt one2/one3-S15; one5 liegt mit ca. 6,6 px außerhalb.
DOUBLE = {
    f"widen-one{g}-{cams}"
    for g in (2, 3, 5) for cams in ("S15+S20", "S15+S16+S20")
} | {"widen-one5-S15", "combo-complete+widen-one"}
BLOCKED = {
    f"near-{d}mm-{axis}-nur-S15" for d in (2, 3, 4) for axis in ("x", "y")
} - {"near-2mm-x-nur-S15"}
BLOCKED |= {"near-2mm-x-alle", "near-6mm-x-nur-S15"}
BLOCKED |= {f"axial-end-{c}" for c in outage.IDS}
MISSED = {"near-2mm-x-nur-S15", "near-2mm-x-S16-verdeckt"}


def run_spec(monkeypatch, sp, timed, ticks):
    original = outage.images
    monkeypatch.setattr(outage, "images", lambda scene, index:
                        render(sp[scene], index, original) if scene in ("A", "B") else original(scene, index))
    worker = outage.Harness()
    machine = use_feed(worker, timed, monkeypatch)
    worker.hold("A", ticks)
    assert len(worker.messages("dart")) == 1, sp["name"]
    worker.hold("B", 18)
    assert not worker.worker._untrusted
    return worker, machine


def outcome(worker, machine):
    return len(worker.messages("dart")), machine._board_evidence == "kamera_zuordnung_unklar"


def check_spec(monkeypatch, sp, timed, ticks):
    worker, machine = run_spec(monkeypatch, sp, timed, ticks)
    hits, locked = outcome(worker, machine)
    name = sp["name"]
    if sp["expect"] == 1:
        assert hits == (2 if name in DOUBLE else 1), name
        if name in DOUBLE:
            assert not locked
        elif sp["family"] != "Drehung um Spitze":
            # G4: Auffüllen der Mittellücke erzeugt keinen neuen Kandidaten
            # (32/312 ok); es braucht dann auch keine Zuordnungssperre.
            assert locked == (not name.startswith("complete-middle-")), name
        else:
            assert locked == (name in {"droop-3deg-S15", "droop-6deg-S15"})
    else:
        assert hits == (1 if name in BLOCKED | MISSED else 2), name
        assert locked == (name in BLOCKED), name
    return worker, machine


phases = pytest.mark.parametrize("ticks", (7, 30))
paths = pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
