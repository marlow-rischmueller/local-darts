"""K1 (E-136) SIMULIERT: Leer-Referenz automatisch übernehmen; nie stilles Verwerfen.

- Spielstart: Ist die Referenz unbestätigt, führt der Worker die bestehende `reference_recapture`-Prüfung (Frische,
  Identität, Ruhe, Lagekompensation, Objektveto) selbst aus und übernimmt die Referenz ohne Nutzerklick.
- Objektveto: kein Übernehmen; sichtbarer Zustand „Objekt erkannt (Kamera …) – bitte entfernen“ im `status`,
  danach erneuter automatischer Versuch in einem festen Abstand (keine Dauerschleife).
- HW2-B5 (Neustart, Darts stecken): Darts, die wegen unbestätigter Referenz verworfen werden, erzeugen eine
  Protokollzeile `dart_discarded` statt nur einer stderr-Notiz.
- `--manual-reference` schaltet die Automatik ab (E-63-Verhalten, Diagnose/Tests).

Echter Worker (in-process) mit Attrappen-Quelle, echter DetectionMachine und Objektveto-Attrappe; keine Hardware.
"""
from __future__ import annotations

import time

import pytest

from test_live_worker import (  # noqa: F401 - Fixtures
    DT, EMPTY, EMPTY_WAIT, S20, SETTLE_WAIT, Scene, calibration_dir, completed_object_veto, isolated,
    make_worker, wait_until,
)
from test_p12a_confirmed_reference import HINT, automatic, start

pytestmark = pytest.mark.usefixtures("completed_object_veto")  # Bildklassifikator selbst: test_live_object_veto

DARTS = Scene((S20,))


def pace(worker, scene, seconds, chunk=0.5):
    """Bildsätze in Abschnitten wie bei echter Bildrate: Die Bewegungsmaske eines Versuchs entsteht in einem eigenen
    Thread; ein Rückstau von mehr als 32 Bildsätzen bricht jeden Versuch ab (MAX_MASK_BACKLOG)."""
    for _ in range(round(seconds / chunk)):
        worker.show(scene, chunk)
        worker.settle()
        time.sleep(0.05)


def autos(worker, state=None):
    return [m for m in worker.messages("reference_recapture") if str(m["request_id"]).startswith("auto-")
            and (state is None or m["state"] == state)]


def reference_status(worker):
    states = [m.get("reference") for m in worker.messages("status") if "reference" in m]
    return states[-1] if states else None


def test_game_start_takes_reference_automatically_without_user_request(make_worker, tmp_path):
    worker = start(make_worker, tmp_path, auto_reference=True)
    pace(worker, EMPTY, 2.0)
    done = wait_until(lambda: autos(worker, "succeeded"), "automatische Leerbildübernahme", timeout=10)
    assert done[0]["binding"] == 1
    leer = [m for m in worker.messages("board") if m["board"] == "LEER"]
    assert [(m["binding"], m["evidence"]) for m in leer] == [(1, "leerbild_neu")]
    assert reference_status(worker) == {"confirmed": True}
    worker.show(DARTS, SETTLE_WAIT)
    worker.settle()
    assert [(m["segment"], m["binding"]) for m in worker.messages("dart")] == [("S20", 1)]


def test_status_reports_unconfirmed_reference_while_settling(make_worker, tmp_path):
    worker = start(make_worker, tmp_path, settled=False, auto_reference=True)
    ref = reference_status(worker)
    assert ref is not None and ref["confirmed"] is False and ref["cause"] == "einregeln", ref
    assert isinstance(ref["message"], str) and ref["message"]
    assert autos(worker) == [], "vor Ablauf der Einregelzeit kein Versuch"


def test_object_veto_blocks_shows_camera_and_retries_until_removed(make_worker, tmp_path, completed_object_veto):
    completed_object_veto.add("S20")
    worker = start(make_worker, tmp_path, DARTS, auto_reference=True)
    pace(worker, DARTS, 3.0)
    failed = wait_until(lambda: autos(worker, "failed"), "Veto-Ablehnung", timeout=10)
    assert failed
    assert automatic(worker.messages()) == [], "kein LEER und kein Dart trotz unbestätigter Referenz"
    ref = wait_until(lambda: (r := reference_status(worker)) and r.get("cause") == "objekt" and r, "Objekt-Zustand")
    assert ref["confirmed"] is False
    assert ref["message"] == "Objekt erkannt (Kamera S20) – bitte entfernen."
    # Retry interval: no busy loop. 6 s source time permits at most a few attempts.
    before = {m["request_id"] for m in autos(worker)}
    pace(worker, DARTS, 6.0)
    attempts = {m["request_id"] for m in autos(worker)} - before
    assert 1 <= len(attempts) <= 3, attempts
    # Darts gezogen, Veto frei: automatische Übernahme ohne Nutzerklick.
    completed_object_veto.clear()
    pace(worker, EMPTY, 6.0)
    wait_until(lambda: autos(worker, "succeeded"), "Übernahme nach Entfernen", timeout=10)
    assert reference_status(worker) == {"confirmed": True}
    leer = [m for m in worker.messages("board") if m["board"] == "LEER"]
    assert [m["evidence"] for m in leer] == ["leerbild_neu"]


def test_discarded_dart_while_unconfirmed_is_reported_on_the_protocol(make_worker, tmp_path, completed_object_veto):
    """HW2-B5: verworfene Darts verschwanden still (nur stderr)."""
    completed_object_veto.update({"S16", "S20"})          # z. B. Darts aus der Zeit vor dem Neustart
    worker = start(make_worker, tmp_path, auto_reference=True)
    pace(worker, DARTS, 4.0)
    discarded = wait_until(lambda: worker.messages("dart_discarded"), "dart_discarded", timeout=10)
    assert discarded[0]["binding"] == 1 and discarded[0]["reason"] == "leerbild_unbestaetigt"
    assert worker.messages("dart") == []


def test_manual_reference_flag_keeps_user_confirmation_only(make_worker, tmp_path, monkeypatch):
    import test_p12a_confirmed_reference as p12a
    original = make_worker

    def manual(**kwargs):
        kwargs["extra_args"] = [*kwargs.get("extra_args", ()), "--manual-reference"]
        return original(**kwargs)

    worker = p12a.start(manual, tmp_path)
    worker.show(EMPTY, 4.0)
    worker.settle()
    assert autos(worker) == []
    assert [m["binding"] for m in worker.messages("board") if m.get("evidence") == HINT] == [1]
    ref = reference_status(worker)
    assert ref["confirmed"] is False and ref["cause"] == "manuell"


@pytest.mark.parametrize("message, cause", [
    ("Board während Leerbildaufnahme verändert. Bitte erneut aufnehmen.", "licht"),
    ("Zeitüberschreitung: Board/Licht verändert sich während der Aufnahme – vom Board wegtreten.", "licht"),
    ("Kameras regeln noch ein; Leerbild frühestens 8 s nach dem Kamerastart übernehmen.", "einregeln"),
    ("Zeitüberschreitung: Bewegung oder keine frischen Bilder aller Kameras; mindestens 1 s Ruhe erforderlich.",
     "warten"),
])
def test_failure_causes_are_named(message, cause):
    from localdarts_vision.live import _auto_reference_cause
    assert _auto_reference_cause(message, [])[0] == cause
    assert _auto_reference_cause(message, ["S15"]) == ("objekt", "Objekt erkannt (Kamera S15) – bitte entfernen.")
    if cause == "licht":
        assert _auto_reference_cause(message, [])[1] == "Licht oder Bild hat sich geändert – bitte kurz warten."
