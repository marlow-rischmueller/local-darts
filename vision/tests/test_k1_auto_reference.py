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

import threading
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


# --------------------------------------------------------------------------- K1b (Review-Folgepunkte K1)

def attempts(worker):
    """Automatische Versuche in Reihenfolge: (request_id, erste Quellzeit, Ende-Quellzeit oder None)."""
    seen: dict[str, list] = {}
    for m in autos(worker):
        entry = seen.setdefault(m["request_id"], [m["at"], None])
        if m["state"] in ("succeeded", "failed"):
            entry[1] = m["at"]
    return [(rid, first, end) for rid, (first, end) in seen.items()]


def pace_until(worker, scene, condition, what, limit_s=40.0, chunk=0.5):
    """Bildsätze in Abschnitten, bis `condition()` gilt (Quellzeit begrenzt)."""
    for _ in range(round(limit_s / chunk)):
        result = condition()
        if result:
            return result
        pace(worker, scene, chunk, chunk)
    result = condition()
    assert result, f"Quellzeit {limit_s} s ohne {what}"
    return result


def new_mark(worker, binding, scene=EMPTY):
    """reset_visit mit neuer Marke (worker.bind wartet auf die zuletzt erzeugte Maschine, hier ein Kandidat)."""
    worker.send(type="reset_visit", visit_id=f"v{binding}", binding=binding)
    worker.show(scene, 2 * DT)
    worker.settle()


def user_result(worker, request_id):
    return [m for m in worker.messages("reference_recapture")
            if m["request_id"] == request_id and m["state"] != "checking"]


def test_k1b_retry_interval_backs_off_while_object_stays(make_worker, tmp_path, completed_object_veto):
    """CPU (Review K1): Steckt ein Objekt dauerhaft, wächst der Abstand 3 s → 6 s → 10 s (gedeckelt)."""
    completed_object_veto.add("S20")
    worker = start(make_worker, tmp_path, DARTS, auto_reference=True)
    pace(worker, DARTS, 40.0)
    runs = attempts(worker)
    gaps = [round(nxt[1] - cur[2], 1) for cur, nxt in zip(runs, runs[1:]) if cur[2] is not None]
    assert len(gaps) >= 3, (runs, gaps)
    expected = [3.0, 6.0, *[10.0] * (len(gaps) - 2)]
    for gap, delay in zip(gaps, expected):
        # Ein Versuch beginnt mit dem ersten Bildsatz nach Ablauf; seine erste Meldung folgt nach der Maske.
        assert delay - 0.2 <= gap <= delay + 1.6, (gaps, expected)
    assert len(runs) <= 6, f"Dauerlauf statt Backoff: {len(runs)} Versuche in 40 s"
    assert automatic(worker.messages()) == []


def _three_failures(worker, completed_object_veto):
    completed_object_veto.add("S20")
    pace_until(worker, DARTS, lambda: len(autos(worker, "failed")) >= 3, "drei Ablehnungen")
    return autos(worker, "failed")[-1]["at"]


def test_k1b_pulling_darts_resets_backoff_and_takes_reference_quickly(make_worker, tmp_path, completed_object_veto):
    """Nach dem Ziehen trotz langem Abstand zügig übernehmen: deutliche Bildänderung setzt den Abstand auf kurz."""
    worker = start(make_worker, tmp_path, DARTS, auto_reference=True)
    _three_failures(worker, completed_object_veto)   # nächster Versuch regulär erst 10 s später
    pulled_at = worker.source.at
    completed_object_veto.clear()
    pace(worker, Scene(hand=True), 1.0)              # Hand zieht die Darts
    done = pace_until(worker, EMPTY, lambda: autos(worker, "succeeded"), "Übernahme nach dem Ziehen", limit_s=12.0)
    assert done[0]["at"] - pulled_at <= 6.5, (done[0]["at"], pulled_at)
    assert reference_status(worker) == {"confirmed": True}
    assert [m["evidence"] for m in worker.messages("board") if m["board"] == "LEER"] == ["leerbild_neu"]


def test_k1b_new_mark_resets_backoff(make_worker, tmp_path, completed_object_veto):
    worker = start(make_worker, tmp_path, DARTS, auto_reference=True)
    _three_failures(worker, completed_object_veto)
    before = {rid for rid, _, _ in attempts(worker)}
    new_mark(worker, 2, DARTS)
    marked_at = worker.source.at
    new = pace_until(worker, DARTS, lambda: [r for r in attempts(worker) if r[0] not in before],
                     "Versuch unter neuer Marke", limit_s=8.0)
    assert new[0][1] - marked_at <= 4.6, (new, marked_at)
    assert all(m["binding"] == 2 for m in autos(worker) if m["request_id"] == new[0][0])


def test_k1b_user_request_ends_running_auto_attempt(make_worker, tmp_path):
    """Fehlender Test (a): Die Nutzeraufnahme beendet einen laufenden automatischen Versuch und übernimmt."""
    worker = start(make_worker, tmp_path, auto_reference=True)
    pace_until(worker, EMPTY, lambda: autos(worker, "checking"), "laufender Auto-Versuch", limit_s=2.0, chunk=0.1)
    running = autos(worker, "checking")[0]["request_id"]
    assert not autos(worker, "succeeded")
    worker.send(type="reference_recapture", request_id="user-1", binding=1, confirmed=True)
    wait_until(lambda: [m for m in autos(worker, "failed") if m["request_id"] == running], "Auto-Versuch beendet",
               timeout=5)
    ended = [m for m in autos(worker) if m["request_id"] == running]
    assert ended[-1]["state"] == "failed" and "Nutzeraufnahme" in ended[-1]["message"]
    user = pace_until(worker, EMPTY, lambda: user_result(worker, "user-1"), "Ergebnis der Nutzeraufnahme", limit_s=6.0)
    assert user[-1]["state"] == "succeeded", user
    assert not autos(worker, "succeeded")
    leer = [m for m in worker.messages("board") if m["board"] == "LEER"]
    assert [(m["binding"], m["evidence"]) for m in leer] == [(1, "leerbild_neu")]


@pytest.mark.parametrize("kind", ["reset_visit", "bind"])
def test_k1b_new_mark_during_auto_attempt_never_takes_it_under_old_mark(make_worker, tmp_path, kind):
    """Fehlender Test (b): neue Marke bzw. reset_visit während eines automatischen Versuchs."""
    worker = start(make_worker, tmp_path, auto_reference=True)
    pace_until(worker, EMPTY, lambda: autos(worker, "checking"), "laufender Auto-Versuch", limit_s=2.0, chunk=0.1)
    running = autos(worker, "checking")[0]["request_id"]
    assert not autos(worker, "succeeded")
    if kind == "reset_visit":
        new_mark(worker, 2)
    else:
        worker.send(type="bind", binding=2)
    wait_until(lambda: [m for m in autos(worker, "failed") if m["request_id"] == running], "Abbruch durch Marke",
               timeout=5)
    done = pace_until(worker, EMPTY, lambda: autos(worker, "succeeded"), "Übernahme unter neuer Marke", limit_s=10.0)
    assert done[0]["request_id"] != running and done[0]["binding"] == 2
    leer = [m for m in worker.messages("board") if m["board"] == "LEER"]
    assert [(m["binding"], m["evidence"]) for m in leer] == [(2, "leerbild_neu")]
    assert worker.messages("dart") == []


def test_k1b_user_request_while_auto_mask_builds_takes_over(make_worker, tmp_path, monkeypatch):
    """Punkt 2: Baut der Auto-Versuch noch seine Bewegungsmaske, scheitert die Nutzeraufnahme nicht daran."""
    from localdarts_vision.reference_recapture_motion import RecaptureMotion

    prepare = RecaptureMotion.prepare
    entered, release = threading.Event(), threading.Event()
    calls = []

    def blocking(self):
        calls.append(self)
        if len(calls) == 1:
            entered.set()
            release.wait(10)
        return prepare(self)

    monkeypatch.setattr(RecaptureMotion, "prepare", blocking)
    worker = start(make_worker, tmp_path, auto_reference=True)
    try:
        worker.show(EMPTY, 2 * DT)
        worker.settle()
        assert entered.wait(5), "Auto-Versuch baut keine Maske"
        worker.send(type="reference_recapture", request_id="user-1", binding=1, confirmed=True)
        user = pace_until(worker, EMPTY, lambda: user_result(worker, "user-1"), "Ergebnis der Nutzeraufnahme",
                          limit_s=6.0)
        assert user[-1]["state"] == "succeeded", user
    finally:
        release.set()
    pace(worker, EMPTY, 1.0)
    assert not autos(worker, "succeeded")
    texts = " ".join(m["message"] for m in worker.messages("reference_recapture"))
    assert "Bewegungsmaske" not in texts and "Live-Server" not in texts and "Start-Live501" not in texts
    assert [m["evidence"] for m in worker.messages("board") if m["board"] == "LEER"] == ["leerbild_neu"]


def test_k1b_leer_repeated_after_failed_user_request(make_worker):
    """Punkt 3: Die Bridge verwirft Board-Zeilen, solange ihre Nutzeraufnahme läuft (sie bindet vorher neu). Ein LEER,
    das der Worker zwischen neuer Marke und Aufnahmeauftrag sendet, ginge verloren. Scheitert die Aufnahme, muss der
    Worker das bestätigte LEER unter der aktuellen Marke erneut senden (sonst bleibt das Board UNBEKANNT)."""
    worker = make_worker()                              # bestätigte Referenz, Automatik aus, ohne Archiv
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    worker.send(type="bind", binding=2)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    wait_until(lambda: [m for m in worker.messages("board") if m["board"] == "LEER" and m["binding"] == 2],
               "LEER unter Marke 2")
    worker.send(type="reference_recapture", request_id="user-2", binding=2, confirmed=True)
    wait_until(lambda: user_result(worker, "user-2"), "Ablehnung", timeout=5)
    assert user_result(worker, "user-2")[-1]["state"] == "failed"
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    leer = [m for m in worker.messages("board") if m["board"] == "LEER" and m["binding"] == 2]
    assert len(leer) == 2, "LEER nach gescheiterter Nutzeraufnahme erneut senden"
    assert leer[-1]["evidence"] == "referenz_bestaetigt"
    assert worker.messages("dart") == []
