"""P1.2a SIMULIERT: Leer-Referenz erst nach Nutzerbestätigung (docs/pakete/P1.2-bestaetigte-leerreferenz.md, E-63/E-69/E-78).

Nach `_arm` gilt die Referenz als unbestätigt: keine LEER/BELEGT/TEILENTNAHME/dart-Zeilen, je Marke genau einmal
`board UNBEKANNT` mit `evidence: "leerbild_bestaetigen"`. Bestätigt wird über den vorhandenen Ablauf
`reference_recapture` (frühestens `REFERENCE_SETTLE_S` nach dem ersten vollständigen Bildsatz bzw. dem
letzten Generationswechsel einer Kamera). Danach meldet der Worker ein
weiterhin bestätigtes, ungestörtes LEER unter jeder neuen Marke (keine Erstbindungsausnahme mehr).

Echter Worker (in-process) mit Attrappen-Quelle und echter DetectionMachine; keine Hardware. `confirmed=False`
schaltet die Bestätigungs-Attrappe der Bestandstests ab.
"""
from __future__ import annotations

import json
from pathlib import Path
from weakref import proxy

import numpy as np
import pytest

from machine_helpers import render_all
from test_live_worker import (  # noqa: F401 - Fixtures
    CAMERAS, DT, EMPTY, EMPTY_WAIT, S3, S20, SEED, SETTLE_WAIT, Scene, _strict, _synchronous_worker,
    calibration_dir, completed_object_veto, isolated, make_worker, wait_until,
)

pytestmark = pytest.mark.usefixtures("completed_object_veto")

SETTLE_S = 8.0                       # Vorgabe der Spezifikation (REFERENCE_SETTLE_S)
HINT = "leerbild_bestaetigen"
DARTS = Scene((S20,))


def _metadata(worker):
    # The source owns the callback and keeps a history of full frames.
    source = proxy(worker.source)
    worker.source.frame_metadata = lambda: {
        cid: {"source_t": source.at, "generation": 1, "identity_valid": True} for cid in CAMERAS}


def start(make_worker, tmp_path, scene=EMPTY, *, settled=True, bind=True, cast=False, first_at=0.0,
          auto_reference=False):
    """Prozessstart: `source.start()` bei Quellzeit 0, erster vollständiger Bildsatz bei `first_at` (CameraRig öffnet
    im Hintergrund). `settled`: danach Bildsätze, bis die Einregelzeit ab dem ersten Bildsatz abgelaufen ist."""
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "captures")], confirmed=False,
                         auto_reference=auto_reference)
    _metadata(worker)
    worker.index = round(first_at / DT)
    if cast:
        cast_frames(worker, DT + EMPTY_WAIT)
    else:
        worker.show(scene, DT)
        worker.show(scene, EMPTY_WAIT)
    worker.settle()
    worker.wait_ready()
    if bind:
        worker.bind(1)
        worker.show(scene, 2 * DT)
        worker.settle()
    if settled:
        worker.idle(first_at + SETTLE_S - worker.source.at, scene)
        worker.show(scene, 2 * DT)
        worker.settle()
        assert worker.source.at >= first_at + SETTLE_S
    return worker


def cast_frames(worker, seconds):
    """Farbstich (Live-Test 1, S15 ~6 s): deutlich verschobene Farbkanäle, sonst leeres Board."""
    for _ in range(round(seconds / DT)):
        frames = {cid: np.clip(image.astype(np.int16) + np.array([60, 0, -40], dtype=np.int16), 0, 255)
                  .astype(np.uint8) for cid, image in render_all(EMPTY, SEED, worker.index).items()}
        worker.source.push(worker.index * DT, frames)
        worker.index += 1


def confirm(worker, request_id, binding=1, scene=EMPTY):
    worker.send(type="reference_recapture", request_id=request_id, binding=binding, confirmed=True)
    wait_until(lambda: replies(worker, request_id), f"Antwort auf {request_id}", timeout=5)
    if replies(worker, request_id)[-1]["state"] == "checking":
        worker.show(scene, 1.6)
        worker.settle()
    return wait_until(lambda: [m for m in replies(worker, request_id) if m["state"] != "checking"],
                      f"Ergebnis {request_id}", timeout=5)[-1]


def replies(worker, request_id):
    return [m for m in worker.messages("reference_recapture") if m["request_id"] == request_id]


def hints(messages):
    return [m["binding"] for m in messages if m["type"] == "board" and m.get("evidence") == HINT]


def automatic(messages):
    """Alles, was eine Aufnahme schärfen, schließen oder buchen könnte."""
    return [m for m in messages if m["type"] == "dart"
            or (m["type"] == "board" and m["board"] in ("LEER", "BELEGT", "TEILENTNAHME"))]


# --------------------------------------------------------------------------- Start unbestätigt

@pytest.mark.parametrize("scene", [DARTS, Scene(hand=True)], ids=["dart", "hand"])
def test_start_with_object_in_view_reports_only_the_confirmation_hint(make_worker, tmp_path, scene):
    worker = start(make_worker, tmp_path, scene)
    assert any(m["type"] == "status" and m["ready"] is True for m in worker.messages())
    assert worker.messages("status")[-1]["ready"] is True, "bereit, damit die Bestätigung möglich ist"
    assert hints(worker.messages()) == [1]
    hint = [m for m in worker.messages("board") if m.get("evidence") == HINT][0]
    assert hint["board"] == "UNBEKANNT" and isinstance(hint["seq"], int)
    # Weitere Würfe, Entnahme, Ruhe: nichts davon darf als Treffer oder Board-Zustand hinausgehen.
    worker.show(Scene((S20, S3)), 2 * SETTLE_WAIT)
    worker.show(EMPTY, 2 * EMPTY_WAIT)
    worker.settle()
    assert automatic(worker.messages()) == []
    assert hints(worker.messages()) == [1], "höchstens einmal je Marke"
    worker.bind(2, visit="v2")
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    assert hints(worker.messages()) == [1, 2]
    assert automatic(worker.messages()) == []


def test_confirmation_makes_detection_work_and_leer_follows_every_new_mark(make_worker, tmp_path):
    worker = start(make_worker, tmp_path)
    done = confirm(worker, "c1")
    assert done["state"] == "succeeded", done
    boards = [m for m in worker.messages("board") if m.get("evidence") != HINT]
    assert [(m["board"], m["evidence"], m["binding"]) for m in boards] == [("LEER", "leerbild_neu", 1)]
    worker.show(DARTS, SETTLE_WAIT)
    worker.settle()
    assert [(m["segment"], m["binding"]) for m in worker.messages("dart")] == [("S20", 1)]
    worker.show(EMPTY, EMPTY_WAIT)
    worker.settle()
    worker.bind(2, visit="v2")
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    assert any(m["board"] == "LEER" and m["binding"] == 2 for m in worker.messages("board"))
    assert hints(worker.messages()) == [1], "kein Hinweis mehr nach Bestätigung"


# --------------------------------------------------------------------------- Einregelzeit

def test_colour_cast_start_rejects_confirmation_before_settle_time_then_allows_it(make_worker, tmp_path):
    worker = start(make_worker, tmp_path, settled=False, cast=True)
    worker.show(EMPTY, 0.5)  # Farbstich ist weg, Referenz enthält ihn noch
    worker.settle()
    assert worker.source.at < SETTLE_S
    early = confirm(worker, "early")
    assert early["state"] == "failed"
    assert "Kameras regeln noch ein" in early["message"]
    assert automatic(worker.messages()) == []
    worker.show(EMPTY, SETTLE_S - worker.source.at)
    worker.settle()
    assert worker.source.at >= SETTLE_S
    done = confirm(worker, "late")
    assert done["state"] == "succeeded", done
    worker.show(DARTS, SETTLE_WAIT)
    worker.settle()
    assert [m["segment"] for m in worker.messages("dart")] == ["S20"], "keine Dauersperre nach Farbstich"


def test_settle_counted_from_first_complete_frames_not_from_start_call(make_worker, tmp_path):
    """Review W1: CameraRig.start() kehrt sofort zurück und öffnet im Hintergrund (real 4-5 s nach Rechnerstart).
    Erste Bilder bei 7,0 s: Bestätigung bei ~8 s ist zu früh, erst 8 s nach dem ersten Bildsatz möglich."""
    worker = start(make_worker, tmp_path, settled=False, first_at=7.0)
    worker.idle(8.05 - worker.source.at)
    worker.settle()
    early = confirm(worker, "fast")
    assert early["state"] == "failed" and "Kameras regeln noch ein" in early["message"], early
    worker.idle(7.0 + SETTLE_S - worker.source.at)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    done = confirm(worker, "late")
    assert done["state"] == "succeeded", done
    assert done["at"] - 7.0 >= SETTLE_S


def test_camera_generation_change_restarts_settle_time(make_worker, tmp_path):
    """Wiederverbundene Kamera (neue Generation) regelt neu ein: Einregelzeit beginnt erneut."""
    worker = start(make_worker, tmp_path)
    generation = {cid: 1 for cid in CAMERAS}
    source = proxy(worker.source)
    worker.source.frame_metadata = lambda: {
        cid: {"source_t": source.at, "generation": generation[cid], "identity_valid": True} for cid in CAMERAS}
    generation["S16"] = 2
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    changed_at = worker.source.at - DT
    early = confirm(worker, "after-reconnect")
    assert early["state"] == "failed" and "Kameras regeln noch ein" in early["message"], early
    worker.idle(changed_at + SETTLE_S - worker.source.at)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    done = confirm(worker, "settled-again")
    assert done["state"] == "succeeded", done


def test_settle_time_is_a_named_constant_of_eight_seconds():
    from localdarts_vision import live
    assert live.REFERENCE_SETTLE_S == SETTLE_S


# --------------------------------------------------------------------------- Bereitschaft vor Bindung (19:06)

def test_ready_before_first_mark_then_bind_and_confirm_reports_leer_under_current_mark(make_worker, tmp_path):
    worker = start(make_worker, tmp_path, bind=False)
    assert worker.messages("board") == [], "vor der ersten Marke keine Board-Zeile"
    worker.bind(1)
    worker.show(EMPTY, 2 * EMPTY_WAIT)
    worker.settle()
    assert hints(worker.messages()) == [1]
    assert automatic(worker.messages()) == []
    worker.send(type="bind", binding=2)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    assert hints(worker.messages()) == [1, 2]
    done = confirm(worker, "c1", binding=2)
    assert done["state"] == "succeeded", done
    leer = [m for m in worker.messages("board") if m["board"] == "LEER"]
    assert [(m["binding"], m["evidence"]) for m in leer] == [(2, "leerbild_neu")]
    worker.send(type="bind", binding=3)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    assert [(m["binding"], m["evidence"]) for m in worker.messages("board") if m["board"] == "LEER"] == [
        (2, "leerbild_neu"), (3, "referenz_bestaetigt")]


# --------------------------------------------------------------------------- Ausfall im unbestätigten Zustand

def test_outage_before_confirmation_repeats_hint_and_still_allows_confirmation(make_worker, tmp_path):
    worker = start(make_worker, tmp_path)
    worker.show(EMPTY, DT, none=True)
    worker.settle()
    assert worker.messages("status")[-1]["ready"] is False
    worker.show(EMPTY, 2 * EMPTY_WAIT)
    worker.settle()
    assert worker.messages("status")[-1]["ready"] is True
    assert automatic(worker.messages()) == []
    assert hints(worker.messages()) == [1, 1], "Hinweis nach Wiederkehr erneut (Bridge verwirft ihn bei Ausfall)"
    done = confirm(worker, "c1")
    assert done["state"] == "succeeded", done
    worker.show(DARTS, SETTLE_WAIT)
    worker.settle()
    assert [m["segment"] for m in worker.messages("dart")] == ["S20"]


def test_confirmation_keeps_all_other_preconditions(make_worker, tmp_path):
    worker = start(make_worker, tmp_path)
    assert confirm(worker, "c0", binding=0)["state"] == "failed"
    assert confirm(worker, "c9", binding=9)["state"] == "failed"
    worker.send(type="reference_recapture", request_id="cx", binding=1, confirmed=False)
    assert wait_until(lambda: replies(worker, "cx"), "Antwort", timeout=5)[-1]["state"] == "failed"
    worker.show(EMPTY, DT)
    worker.settle()
    assert automatic(worker.messages()) == []


def test_confirmation_without_archive_stays_impossible(make_worker):
    worker = make_worker(confirmed=False)
    worker.arm()
    worker.idle(SETTLE_S)
    worker.bind(1)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    done = confirm(worker, "c1")
    assert done["state"] == "failed" and "Archiv" in done["message"]
    assert automatic(worker.messages()) == []


# --------------------------------------------------------------------------- Neustart mit Darts (I1, E-78-Nachtrag)

def test_restart_with_darts_in_running_visit_no_leer_before_confirmation(make_worker, tmp_path):
    worker = start(make_worker, tmp_path, DARTS)       # Darts stecken seit vor dem Neustart
    worker.show(DARTS, 2 * EMPTY_WAIT)
    worker.settle()
    assert automatic(worker.messages()) == []
    worker.send(type="bind", binding=2)                 # manuelle Korrektur -> neue Marke
    worker.show(DARTS, 2 * EMPTY_WAIT)
    worker.settle()
    worker.bind(3, visit="v2")                          # „Weiter“ ohne Entnahme
    worker.show(DARTS, 2 * EMPTY_WAIT)
    worker.settle()
    assert automatic(worker.messages()) == [], "unbestätigte Neustart-Referenz schärft nie"
    assert hints(worker.messages()) == [1, 2, 3]


def test_e78_restart_with_darts_weiter_without_removal_never_arms_next_visit(monkeypatch, tmp_path):
    """Nachtrag P1.4: Neustart mit steckenden Darts -> Durchgang manuell -> „Weiter“ ohne Entnahme.
    Echte Worker-Zeilen -> JSONL-Reader -> Bridge -> persistierte GameSession; kein Schärfen bis Bestätigung."""
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "app" / "src"))
    monkeypatch.syspath_prepend(str(root / "app" / "tests"))
    from localdarts.game import BoardState, ManualNext, RecordDart, Source, parse_segment
    from test_live_bridge import Env, wait_for
    from test_live_restart_guard import _crash_and_restart

    env = Env(tmp_path)
    try:
        env.start()
        env.ready()
        env.board(1, "LEER")
        env.dart(2, "T20")
        env.board(3, "BELEGT")
        _crash_and_restart(env)
        assert env.bridge.status()["visit_guard"]
        worker = _synchronous_worker(confirmed=False, reference=DARTS)  # Referenz enthält die steckenden Darts
        worker._handle_line(json.dumps(env.proc.bindings()[-1]))
        tick, cursor = 1, 0
        seen = []

        def run(steps, scene=DARTS):
            nonlocal tick, cursor
            for _ in range(steps):
                worker._step(render_all(scene, SEED, tick), tick * DT, worker._rebinds)
                tick += 1
            lines = worker._stdout.getvalue().splitlines()
            messages = [_strict(line) for line in lines[cursor:]]
            cursor = len(lines)
            for message in messages:
                if message["type"] in ("board", "dart"):
                    env.line(message)
            seen.extend(messages)

        run(30)
        view = env.view()
        for slot, code in ((2, "S1"), (3, "S5")):  # Rest der Aufnahme manuell
            outcome = env.session.handle(RecordDart(f"man-{slot}", 50.0 + slot, view.current_visit_id,
                                                    parse_segment(code), Source.MANUELL))
            assert outcome.status == "ACCEPTED", outcome
        assert env.session.handle(ManualNext("weiter", 60.0, "v0001")).status == "ACCEPTED"
        env.bridge.notify_changed(env.mid)
        wait_for(lambda: env.proc.resets()[-1:] == ["v0002"], what="Reset nach Weiter")
        worker._handle_line(json.dumps(env.proc.bindings()[-1]))
        run(40)                                   # Darts stecken weiter, Board ruhig
        view = env.view()
        assert view.current_visit_id == "v0002"
        assert not view.armed and view.board is not BoardState.LEER_VERIFIZIERT
        assert automatic(seen) == []
        assert env.bridge.status()["board_evidence"] == HINT
    finally:
        env.close()
