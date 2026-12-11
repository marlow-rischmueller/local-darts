"""HW3-N H1 (Hardwaretest 06.12., AKTUELLE_HARDWARE; hier SIMULIERT): Leerbild hängt nach Surround-Treffern in
TEILENTNAHME.

Befund: Zwei Surround-Treffer (MISS, r ≈ 181/228 mm) und S13; nach dem Ziehen aller Darts meldet der Worker
`TEILENTNAHME/teilweise_rueckkehr` und bleibt dort, weil eine bleibende Bildänderung im Surround (Loch/Abdruck/
verschobener Ring) nicht zur Leer-Referenz passt und K1 nur bei unbestätigter Referenz automatisch prüft.

Ziel: Bleibt nach einer Entnahme eine ruhige Restabweichung, aber kein bekannter Dart steht mehr in der
Kameramehrheit, startet der Worker nach ≥ 5 s Ruhe denselben automatischen Leerbildversuch mit Objektveto wie K1
(gleiche Backoff-Stufen). Ein tatsächlich steckender Dart (Board oder Surround) bleibt TEILENTNAHME.

Synthetische Folge (machine_helpers): Surround-Darts r ≈ 200 mm, Restabdruck = dunkle Flecken an den Einstichstellen;
„Geist“ = in Kamera S16 bleibt eine dart-ähnliche Spur (wie im Protokoll `known_present` nur in S16).
"""
from __future__ import annotations

import time

import cv2
import pytest

from machine_helpers import DART_WIDTH_PX, DT, EMPTY, S20, Dart, Scene, make_calibrations, project, render_all
from localdarts_vision.detection import BoardChanged, BoardObservation, DartDetected, DetectionMachine

from test_live_worker import (  # noqa: F401 - Fixtures
    SEED, calibration_dir, completed_object_veto, isolated, make_worker, wait_until,
)
from test_p12a_confirmed_reference import start

pytestmark = pytest.mark.usefixtures("completed_object_veto")  # Bildklassifikator selbst: test_live_object_veto

SUR1 = Dart(0.0, 200.0)        # Surround oberhalb der 20, r = 200 mm
SUR2 = Dart(150.0, 130.0)      # Surround, r ≈ 198 mm
MARKS = ((0.0, 200.0), (150.0, 130.0))
THROWN = Scene((SUR1, SUR2, S20))
TILTED_SURROUND = Scene((Dart(SUR1.x, SUR1.y, tilt_deg=50.0, azimuth_deg=90.0),))
QUIET_S = 5.0


def frames(scene: Scene, index: int, *, marks=(), ghost: Dart | None = None, seed: int = SEED) -> dict:
    """Szene plus bleibender Abdruck (`marks`) und optional eine dart-ähnliche Spur in S16 (`ghost`)."""
    out = render_all(scene, seed, index)
    for cid, image in out.items():
        for x, y in marks:
            cv2.circle(image, project(cid, (x, y, 0.0)), 7, (40, 40, 40), -1)
    if ghost is not None:
        cv2.line(out["S16"], project("S16", (ghost.x, ghost.y, 0.0)), project("S16", ghost.end_mm()),
                 (110, 110, 110), DART_WIDTH_PX + 2, cv2.LINE_AA)
    return out


# --------------------------------------------------------------------------- Automat

class Sim:
    def __init__(self):
        self.machine = DetectionMachine(make_calibrations())
        self.machine.set_empty_reference(render_all(EMPTY, SEED, 0))
        self.index = 1
        self.events: list = []

    def hold(self, scene: Scene, seconds: float, **extra) -> None:
        for _ in range(round(seconds / DT)):
            self.events.extend(self.machine.feed(frames(scene, self.index, **extra), self.index * DT))
            self.index += 1

    def boards(self):
        return [(e.board, e.evidence) for e in self.events if isinstance(e, BoardChanged)]


def thrown_and_pulled(sim: Sim) -> None:
    sim.hold(EMPTY, 2.0)
    sim.hold(Scene((SUR1,)), 1.0)
    sim.hold(Scene((SUR1, SUR2)), 1.0)
    sim.hold(THROWN, 1.0)
    sim.hold(Scene(THROWN.darts, hand=True), 1.0)


@pytest.mark.parametrize("ghost", [None, SUR1], ids=["abdruck", "abdruck_mit_spur_in_S16"])
def test_machine_flags_removal_residue_without_remaining_dart(ghost):
    sim = Sim()
    assert not sim.machine.removal_residue(), "leeres Board ohne Entnahme: kein Rest"
    thrown_and_pulled(sim)
    sim.hold(EMPTY, 2.0, marks=MARKS, ghost=ghost)
    assert (BoardObservation.TEILENTNAHME, "teilweise_rueckkehr") in sim.boards()
    assert not sim.machine.confirmed_empty
    assert sim.machine.removal_residue()


@pytest.mark.parametrize("remaining", [Scene((SUR1,)), Scene((S20,)), Scene((SUR2, S20))],
                         ids=["surround", "board", "surround_und_board"])
def test_machine_never_flags_residue_while_a_known_dart_still_sticks(remaining):
    sim = Sim()
    thrown_and_pulled(sim)
    sim.hold(remaining, 3.0, marks=MARKS)
    assert sim.boards()[-1] == (BoardObservation.TEILENTNAHME, "teilweise_rueckkehr")
    assert not sim.machine.removal_residue()


@pytest.mark.xfail(strict=True, reason="E-155: Restrisiko gekippter Surround-Dart > 170 mm; ohne H1-Rückfall nicht vom Abdruck unterscheidbar")
def test_tilted_surround_dart_keeps_machine_in_partial_removal():
    sim = Sim()
    thrown_and_pulled(sim)
    sim.events.clear()

    # Gleiche Spitze bei r = 200 mm, aber beim Ziehen wird der Schaft zur Seite gedrückt.
    sim.hold(TILTED_SURROUND, 1.0, marks=MARKS)
    assert sim.boards()[-1] == (BoardObservation.TEILENTNAHME, "teilweise_rueckkehr")
    assert not sim.machine.removal_residue()
    sim.hold(TILTED_SURROUND, QUIET_S + 1.0, marks=MARKS)
    assert sim.machine.board is BoardObservation.TEILENTNAHME
    assert not sim.machine.confirmed_empty
    assert not sim.machine.removal_residue()
    assert not any(isinstance(event, DartDetected) for event in sim.events)


def test_machine_residue_ends_with_motion_and_with_new_dart():
    sim = Sim()
    thrown_and_pulled(sim)
    sim.hold(EMPTY, 2.0, marks=MARKS)
    assert sim.machine.removal_residue()
    sim.hold(Scene(hand=True), DT, marks=MARKS)
    assert not sim.machine.removal_residue(), "Bewegung: kein Rest-Anlass"
    sim.hold(EMPTY, 1.0, marks=MARKS)
    assert sim.machine.removal_residue()
    sim.hold(Scene((S20,)), 1.0, marks=MARKS)
    assert not sim.machine.removal_residue(), "neuer Dart steckt"


# --------------------------------------------------------------------------- Worker

def push(worker, scene: Scene, seconds: float, chunk: float = 0.5, **extra) -> None:
    """Bildsätze wie bei echter Bildrate in Abschnitten (Bewegungsmaske eines Versuchs läuft im eigenen Thread)."""
    for _ in range(round(seconds / chunk)):
        for _ in range(round(chunk / DT)):
            worker.source.push(worker.index * DT, frames(scene, worker.index, **extra))
            worker.index += 1
        worker.settle()
        time.sleep(0.05)


def push_until(worker, scene: Scene, condition, what: str, limit_s: float = 20.0, **extra):
    for _ in range(round(limit_s / 0.5)):
        result = condition()
        if result:
            return result
        push(worker, scene, 0.5, **extra)
    result = condition()
    assert result, f"Quellzeit {limit_s} s ohne {what}"
    return result


def autos(worker, state=None):
    return [m for m in worker.messages("reference_recapture") if str(m["request_id"]).startswith("auto-")
            and (state is None or m["state"] == state)]


def residue_autos(worker, state=None):
    return [m for m in autos(worker, state) if m.get("trigger") == "entnahme"]


def boards(worker):
    return [(m["board"], m["evidence"]) for m in worker.messages("board")]


def reference_status(worker):
    states = [m.get("reference") for m in worker.messages("status") if "reference" in m]
    return states[-1] if states else None


def game(make_worker, tmp_path):
    """Worker mit automatisch bestätigter Referenz (K1) unter Marke 1, dann Surround-Treffer und S20, Ziehen."""
    worker = start(make_worker, tmp_path, auto_reference=True)
    push_until(worker, EMPTY, lambda: autos(worker, "succeeded"), "K1-Übernahme beim Spielstart")
    assert reference_status(worker) == {"confirmed": True}
    push(worker, EMPTY, 2.0)
    push(worker, Scene((SUR1,)), 1.0)
    push(worker, Scene((SUR1, SUR2)), 1.0)
    push(worker, THROWN, 1.0)
    assert [m["segment"] for m in worker.messages("dart")] == ["MISS", "MISS", "S20"]
    push(worker, Scene(THROWN.darts, hand=True), 1.0)
    return worker


@pytest.mark.parametrize("ghost", [None, SUR1], ids=["abdruck", "abdruck_mit_spur_in_S16"])
def test_residue_after_full_removal_takes_reference_after_quiet_and_detects_next_dart(make_worker, tmp_path, ghost):
    worker = game(make_worker, tmp_path)
    pulled_at = worker.source.at
    push(worker, EMPTY, 1.0, marks=MARKS, ghost=ghost)
    assert boards(worker)[-1] == ("TEILENTNAHME", "teilweise_rueckkehr")
    assert residue_autos(worker) == [], "vor 5 s Ruhe kein Versuch"
    done = push_until(worker, EMPTY, lambda: residue_autos(worker, "succeeded"), "Übernahme nach Ruhe",
                      marks=MARKS, ghost=ghost)
    first = residue_autos(worker)[0]
    assert first["at"] - pulled_at >= QUIET_S, (first["at"], pulled_at)
    assert done[0]["at"] - pulled_at <= QUIET_S + 6.0, (done[0]["at"], pulled_at)
    assert boards(worker)[-1] == ("LEER", "leerbild_neu")
    assert reference_status(worker) == {"confirmed": True}, "Erfolg ohne Meldung"
    # Nächster Durchgang: Weiter und neuer Dart werden erkannt (Abdruck gehört zur neuen Referenz).
    worker.send(type="reset_visit", visit_id="v2", binding=2)
    push(worker, EMPTY, 1.0, marks=MARKS, ghost=ghost)
    push(worker, Scene((S20,)), 1.0, marks=MARKS, ghost=ghost)
    assert [m["segment"] for m in worker.messages("dart")][-1] == "S20"
    assert worker.messages("dart")[-1]["binding"] == 2


@pytest.mark.parametrize("remaining", [Scene((SUR1,)), Scene((S20,))], ids=["surround", "board"])
def test_dart_still_sticking_stays_teilentnahme_without_attempt(make_worker, tmp_path, remaining):
    """Kein falsches LEER: Objektveto deckt den Surround nicht ab (Attrappe sagt hier sogar „ok“)."""
    worker = game(make_worker, tmp_path)
    push(worker, remaining, 15.0, marks=MARKS)
    assert boards(worker)[-1] == ("TEILENTNAHME", "teilweise_rueckkehr")
    assert residue_autos(worker) == []
    assert [b for b in boards(worker) if b[0] == "LEER"][-1] != ("LEER", "leerbild_neu") or \
        len([b for b in boards(worker) if b == ("LEER", "leerbild_neu")]) == 1, "nur die K1-Übernahme beim Start"


@pytest.mark.xfail(strict=True, reason="E-155: Restrisiko gekippter Surround-Dart > 170 mm; ohne H1-Rückfall nicht vom Abdruck unterscheidbar")
def test_worker_waits_for_tilted_surround_dart_before_taking_reference(make_worker, tmp_path):
    worker = game(make_worker, tmp_path)
    darts_before = worker.messages("dart")
    board_count = len(boards(worker))

    # Das Veto-Double lässt den Versuch passieren, wie das Board-Veto beim Surround-Treffer.
    push(worker, TILTED_SURROUND, QUIET_S + 5.0, marks=MARKS)
    assert not residue_autos(worker)
    assert boards(worker)[-1] == ("TEILENTNAHME", "teilweise_rueckkehr")
    assert all(board != "LEER" for board, _ in boards(worker)[board_count:])
    assert worker.messages("dart") == darts_before

    push_until(worker, EMPTY, lambda: residue_autos(worker, "succeeded"),
               "Übernahme nach tatsächlicher Entnahme", marks=MARKS)
    assert boards(worker)[-1] == ("LEER", "leerbild_neu")
    assert worker.messages("dart") == darts_before


def test_moving_hand_prevents_attempt(make_worker, tmp_path):
    worker = game(make_worker, tmp_path)
    push(worker, EMPTY, 1.0, marks=MARKS)
    for shift in range(12):                          # 12 s Hand im Bild, ständig bewegt
        push(worker, Scene(hand=True, hand_shift_px=(shift % 2) * 40), 1.0, marks=MARKS)
    assert residue_autos(worker) == []
    assert boards(worker).count(("LEER", "leerbild_neu")) == 1, "nur die K1-Übernahme beim Spielstart"


def test_object_veto_names_camera_backs_off_and_takes_over_when_removed(make_worker, tmp_path, completed_object_veto):
    worker = game(make_worker, tmp_path)
    completed_object_veto.add("S20")
    push(worker, EMPTY, 40.0, marks=MARKS)
    failed = residue_autos(worker, "failed")
    assert failed, boards(worker)
    # Ohne bekannte Dartprojektion meldet der Automat nach 5 s zusätzlich `referenz_veraltet`; beides ist nicht leer.
    assert boards(worker)[-1] in (("TEILENTNAHME", "teilweise_rueckkehr"), ("UNBEKANNT", "referenz_veraltet"))
    assert boards(worker).count(("LEER", "leerbild_neu")) == 1, "nur die K1-Übernahme beim Spielstart"
    ref = reference_status(worker)
    assert ref == {"confirmed": True, "cause": "objekt", "message": "Objekt erkannt (Kamera S20) – bitte entfernen."}
    # Gleiche Backoff-Stufen wie K1b: 3 s → 6 s → 10 s.
    runs: dict[str, list] = {}
    for m in residue_autos(worker):
        entry = runs.setdefault(m["request_id"], [m["at"], None])
        if m["state"] in ("succeeded", "failed"):
            entry[1] = m["at"]
    runs = list(runs.values())
    gaps = [round(nxt[0] - cur[1], 1) for cur, nxt in zip(runs, runs[1:]) if cur[1] is not None]
    assert len(gaps) >= 2, runs
    for gap, delay in zip(gaps, [3.0, 6.0, 10.0, 10.0]):
        assert delay - 0.2 <= gap <= delay + 1.6, gaps
    assert len(runs) <= 6, f"Dauerlauf statt Backoff: {len(runs)}"
    completed_object_veto.clear()
    push_until(worker, EMPTY, lambda: residue_autos(worker, "succeeded"), "Übernahme nach Entfernen", marks=MARKS)
    assert boards(worker)[-1] == ("LEER", "leerbild_neu")
    assert reference_status(worker) == {"confirmed": True}, "Hinweis nach Erfolg weg"
