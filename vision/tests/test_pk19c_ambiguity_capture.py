"""PK-19c (E-51), SIMULIERT: Capture-Beleg bei unklarer Kamerazuordnung (Worker).

Board-Ereignisse werden wie in test_pk16c_diagnostics.py über SpyMachine.inject eingespeist; die Bilder
stammen aus der simulierten Quelle von test_live_worker.py. Keine Kamera, keine Hardware.
"""
from __future__ import annotations

import ast
import json
import threading
import time
from pathlib import Path

import pytest

from localdarts_vision import live
from localdarts_vision.detection import BoardChanged, BoardObservation as B
from test_live_worker import (CAMERAS, DT, EMPTY, S20, Scene, SpyMachine,  # noqa: F401 - Fixtures
                              calibration_dir, completed_object_veto, isolated, make_worker, wait_until)

LOCK = "kamera_zuordnung_unklar"
ASSIGNMENT = {"views": {"S15": {"class": None, "comparisons": [{"class": None, "known": 0}]}}}
MACHINE = Path(live.__file__).parent / "detection" / "machine.py"

_pending_debug: list[dict] = []


@pytest.fixture(autouse=True)
def _debug_injection(monkeypatch):
    """Wie die echte Maschine (_ambiguous_assignment): Zuordnungsdiagnose in board_debug ergänzen."""
    original = SpyMachine.feed

    def feed(self, frames, at):
        inject = bool(SpyMachine.inject)
        events = original(self, frames, at)
        if inject and _pending_debug:
            self._board_debug = {**(self._board_debug or {}), **_pending_debug.pop()}
        return events

    monkeypatch.setattr(SpyMachine, "feed", feed)
    _pending_debug.clear()
    yield
    _pending_debug.clear()


def _start(make_worker, tmp_path, *extra):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "data"), *extra])
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    worker.show(Scene((S20,)), 1.0)
    worker.settle()
    return worker


def _inject(worker, board, evidence, *, debug=None, scene=Scene((S20,))):
    if debug is not None:
        _pending_debug.append(debug)
    SpyMachine.inject = [BoardChanged(worker.index * 0.1, board, evidence)]
    worker.show(scene, 0.1)
    worker.settle()
    wait_until(lambda: not SpyMachine.inject, "Ereignis eingespeist")


def _boards(worker, evidence):
    return [m for m in worker.messages("board") if m.get("evidence") == evidence]


def _journal(tmp_path):
    files = list((tmp_path / "data").glob("*/events.jsonl"))
    assert len(files) == 1
    return [json.loads(line) for line in files[0].read_text(encoding="utf8").splitlines()]


def _captures(tmp_path):
    result = []
    for path in sorted((tmp_path / "data").glob("*/binding-*-seq-*/capture.json")):
        result.append(json.loads(path.read_text(encoding="utf8")))
    return result


def _recapture_empty(worker, tmp_path):
    worker.send(type="reference_recapture", request_id="r1", binding=1, confirmed=True)
    reply = wait_until(lambda: worker.messages("reference_recapture"), "Leerbild-Anfrage angenommen")
    assert reply[-1]["state"] == "checking", reply[-1]

    # Advance one fresh set at a time near the end of the quiet interval so the
    # authorizing set can be supplied separately, after the archive and journal.
    worker.show(EMPTY, 1.0)
    for _ in range(round(0.6 / DT)):
        worker.show(EMPTY, DT)
        worker.settle()
        if any(c["detection"].get("request_id") == "r1" for c in _captures(tmp_path)):
            break
    else:
        pytest.fail(f"Leerbild r1 nicht archiviert: {worker.messages('reference_recapture')}")

    assert not any(m["state"] == "succeeded" for m in worker.messages("reference_recapture"))
    worker.show(EMPTY, DT)
    worker.settle()
    return wait_until(lambda: [m for m in worker.messages("reference_recapture")
                               if m["state"] in ("succeeded", "failed")], "Leerbild-Ergebnis", timeout=5)


# --------------------------------------------------------------------------- Belegliste

def _unknown_evidences_in_machine() -> set[str]:
    """Alle Belegtexte, mit denen detection/machine.py UNBEKANNT meldet oder sperrt (statisch, ohne Ausführung)."""
    found = set()
    for node in ast.walk(ast.parse(MACHINE.read_text(encoding="utf8"))):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        name = node.func.attr
        texts = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
        if name in ("_lock", "_covered") or (name == "_report" and any(
                isinstance(a, ast.Attribute) and a.attr == "UNBEKANNT" for a in node.args)):
            found.update(texts)
    return found


def test_ambiguity_evidence_list_is_derived_from_machine_and_excludes_other_locks():
    found = _unknown_evidences_in_machine()
    assert live.AMBIGUITY_EVIDENCES == ("kamera_zuordnung_unklar",)
    assert set(live.AMBIGUITY_EVIDENCES) <= found
    # Jeder weitere UNBEKANNT-Beleg der Maschine ist ausdrücklich keine Mehrdeutigkeit (neue Belege fallen hier auf).
    assert found - set(live.AMBIGUITY_EVIDENCES) == {
        "keine_referenz", "zeitruecksprung", "bilder_fehlen", "kamera_zeit_ungueltig",
        "referenz_veraltet", "grosse_abdeckung", "unklare_aenderung"}


def test_default_limit_is_100():
    args = live.build_parser().parse_args(["--calibration-dir", "x"])
    assert args.max_ambiguity_captures == 100


# --------------------------------------------------------------------------- Worker

def test_lock_produces_exactly_one_capture_per_episode_and_new_one_after_leer(make_worker, tmp_path):
    worker = _start(make_worker, tmp_path)
    _inject(worker, B.UNBEKANNT, LOCK, debug={"assignment": ASSIGNMENT})
    _inject(worker, B.UNBEKANNT, LOCK)                      # zweite Meldung derselben Episode
    _inject(worker, B.LEER, "referenz_bestaetigt")          # Episode endet
    _inject(worker, B.UNBEKANNT, LOCK, debug={"assignment": ASSIGNMENT})
    worker.finish()

    locks = _boards(worker, LOCK)
    assert len(locks) == 3
    first, repeat, second = locks
    assert "capture_ref" in first and "capture_ref" not in repeat and "capture_ref" in second
    assert first["capture_ref"] != second["capture_ref"]
    assert first["capture_ref"]["seq"] == first["seq"] and first["capture_ref"]["binding"] == first["binding"] == 1

    folder = Path(first["capture_ref"]["path"])
    data = json.loads((folder / "capture.json").read_text(encoding="utf8"))
    assert data["detection"]["board"] == "UNBEKANNT"
    assert data["detection"]["evidence"] == LOCK
    assert data["detection"]["debug"]["assignment"] == ASSIGNMENT
    assert first["debug"]["assignment"] == ASSIGNMENT
    for kind in ("before", "after"):
        assert len(data["frames"][kind]) == 3
    records = _journal(tmp_path)
    captured = [r["message"] for r in records if r["direction"] == "capture"
                and r["message"].get("detection", {}).get("evidence") == LOCK]
    assert [c["capture_ref"] for c in captured] == [first["capture_ref"], second["capture_ref"]]
    assert all(c["disposition"] == "emitted" for c in captured)
    assert not [r for r in records if r["message"].get("type") == "ambiguity_capture_limit"]


def test_reset_visit_starts_new_episode(make_worker, tmp_path):
    worker = _start(make_worker, tmp_path)
    _inject(worker, B.UNBEKANNT, LOCK)
    worker.send(type="reset_visit", visit_id="v2", binding=2)
    wait_until(lambda: SpyMachine.instances[-1].reset_calls >= 2, "reset_visit 2")
    worker.show(Scene((S20,)), 0.2)
    worker.settle()
    _inject(worker, B.UNBEKANNT, LOCK)
    worker.finish()
    locks = _boards(worker, LOCK)
    assert [m["binding"] for m in locks] == [1, 2]
    assert all("capture_ref" in m for m in locks)


def test_limit_journals_and_sends_board_without_reference(make_worker, tmp_path):
    worker = _start(make_worker, tmp_path, "--max-ambiguity-captures", "1")
    _inject(worker, B.UNBEKANNT, LOCK)
    _inject(worker, B.LEER, "referenz_bestaetigt")
    _inject(worker, B.UNBEKANNT, LOCK)
    _inject(worker, B.LEER, "referenz_bestaetigt")
    _inject(worker, B.UNBEKANNT, LOCK)
    worker.finish()
    locks = _boards(worker, LOCK)
    assert len(locks) == 3
    assert "capture_ref" in locks[0]
    for message in locks[1:]:
        assert "capture_ref" not in message
        assert message["capture_skipped"] == "ambiguity_capture_limit"
    records = [r["message"] for r in _journal(tmp_path)]
    limits = [r for r in records if r.get("type") == "ambiguity_capture_limit"]
    assert [(r["seq"], r["binding"], r["limit"]) for r in limits] == [(m["seq"], 1, 1) for m in locks[1:]]
    assert len([c for c in _captures(tmp_path) if c["detection"].get("evidence") == LOCK]) == 1


@pytest.mark.parametrize("evidence", ["bilder_fehlen", "keine_referenz", "zeitruecksprung",
                                      "kamera_zeit_ungueltig", "grosse_abdeckung", "unklare_aenderung"])
def test_other_unknown_evidence_never_captures(make_worker, tmp_path, evidence):
    worker = _start(make_worker, tmp_path)
    _inject(worker, B.UNBEKANNT, evidence)
    worker.finish()
    messages = _boards(worker, evidence)
    assert messages and all("capture_ref" not in m and "capture_skipped" not in m for m in messages)
    assert not [c for c in _captures(tmp_path) if c["detection"].get("evidence") == evidence]


def test_real_camera_outage_never_captures(make_worker, tmp_path):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "data")])
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    worker.show(EMPTY, 0.2)
    worker.settle()
    worker.source.fail_next(OSError("unplugged fake camera"))
    wait_until(lambda: worker.messages("error"), "Kameraausfall")
    worker.show(EMPTY, 0.2)
    worker.settle()
    worker.finish()
    unknown = [m for m in worker.messages("board") if m["board"] == "UNBEKANNT"]
    assert unknown and all("capture_ref" not in m for m in unknown)
    assert _captures(tmp_path) == []


def test_without_capture_store_lock_is_sent_without_reference(make_worker):
    worker = make_worker()
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    worker.show(Scene((S20,)), 1.0)
    worker.settle()
    _inject(worker, B.UNBEKANNT, LOCK)
    worker.finish()
    locks = _boards(worker, LOCK)
    assert len(locks) == 1 and "capture_ref" not in locks[0] and "capture_skipped" not in locks[0]


def test_lock_before_first_binding_is_discarded_capture_without_board_line(make_worker, tmp_path):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "data")])
    worker.arm()
    worker.wait_ready()
    _inject(worker, B.UNBEKANNT, LOCK, scene=EMPTY)
    worker.finish()
    assert not _boards(worker, LOCK)
    captured = [r["message"] for r in _journal(tmp_path) if r["direction"] == "capture"
                and r["message"].get("detection", {}).get("evidence") == LOCK]
    assert [c["disposition"] for c in captured] == ["discarded"]


def test_stop_during_ambiguity_capture_is_bounded_and_publishes_nothing(make_worker, tmp_path, monkeypatch):
    from localdarts_vision import live_capture
    worker = _start(make_worker, tmp_path)
    entered, release = threading.Event(), threading.Event()
    original = live_capture.encode_png

    def block(*args, **kwargs):
        entered.set()
        release.wait(15)
        return original(*args, **kwargs)

    monkeypatch.setattr(live_capture, "encode_png", block)
    try:
        SpyMachine.inject = [BoardChanged(worker.index * 0.1, B.UNBEKANNT, LOCK)]
        worker.show(Scene((S20,)), 0.1)
        assert entered.wait(10)
        started = time.monotonic()
        worker.send(type="stop")
        worker.thread.join(1.75)
        assert not worker.thread.is_alive(), "stop wartete auf die Mehrdeutigkeits-Capture"
        assert time.monotonic() - started < 1.75
        assert worker.error is None
        lines = worker.out.snapshot()
        release.set()
        time.sleep(0.2)
        assert worker.out.snapshot() == lines, "nach stop noch Protokoll ausgegeben"
    finally:
        release.set()
    assert not _boards(worker, LOCK)
    assert not [c for c in _captures(tmp_path) if c["detection"].get("evidence") == LOCK]


def test_replay_tool_classifies_ambiguity_capture_as_board_state_without_truth(make_worker, tmp_path):
    """pk16j_replay.py: die neue Capture-Art ist ein Boardzustand (keine Wahrheit) und bricht das Werkzeug nicht."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("pk16j_pk19c", Path(__file__).parents[1] / "tools/pk16j_replay.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    worker = _start(make_worker, tmp_path)
    _inject(worker, B.UNBEKANNT, LOCK, debug={"assignment": ASSIGNMENT})
    worker.finish()
    [cap] = [c for c in _captures(tmp_path) if c["detection"].get("evidence") == LOCK]
    result = tool.associate(cap, {})
    assert result["truth_class"] == tool.NC and result["truth_reason"] == "boardzustand_kein_wurf"
    assert result["truth"] is None


def test_reference_recapture_ends_episode_and_next_lock_captures_again(make_worker, tmp_path,
                                                                       completed_object_veto):
    """Review 1 N1: der Leerbild-Austausch (LEER/leerbild_neu, nicht über _send_events) beendet die Sperrepisode."""
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "data")])
    worker.source.frame_metadata = lambda: {
        cid: {"source_t": worker.source.at, "generation": 1, "identity_valid": True} for cid in CAMERAS}
    from localdarts_vision.live import REFERENCE_SETTLE_S
    worker.arm()
    worker.idle(REFERENCE_SETTLE_S)  # P1.2a: Einregelzeit ab dem ersten vollständigen Bildsatz
    worker.wait_ready()
    worker.bind(1)
    worker.show(Scene((S20,)), 0.8)
    worker.settle()
    _inject(worker, B.UNBEKANNT, LOCK)
    worker.show(EMPTY, DT)
    worker.settle()
    before = len(worker.messages())
    done = _recapture_empty(worker, tmp_path)
    assert done[-1]["state"] == "succeeded"
    assert [m["evidence"] for m in worker.messages()[before:] if m["type"] == "board"] == ["leerbild_neu"]
    _inject(worker, B.UNBEKANNT, LOCK, scene=EMPTY)
    worker.finish()
    locks = _boards(worker, LOCK)
    assert len(locks) == 2
    assert "capture_ref" in locks[0], locks[0]
    assert "capture_ref" in locks[1], locks[1]
    assert locks[0]["capture_ref"] != locks[1]["capture_ref"]


def test_unconfirmed_lock_uses_neither_capture_nor_quota(make_worker, tmp_path, completed_object_veto):
    """P1.2a/G1: vor der Leerbild-Bestätigung geht keine Sperre hinaus; sie verbraucht weder Capture noch Kontingent."""
    from localdarts_vision.live import REFERENCE_SETTLE_S
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "data"), "--max-ambiguity-captures", "1"],
                         confirmed=False)
    worker.source.frame_metadata = lambda: {
        cid: {"source_t": worker.source.at, "generation": 1, "identity_valid": True} for cid in CAMERAS}
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    _inject(worker, B.UNBEKANNT, LOCK, scene=EMPTY)
    assert _boards(worker, LOCK) == []
    assert not any(c["detection"].get("evidence") == LOCK for c in _captures(tmp_path))
    worker.idle(REFERENCE_SETTLE_S)
    worker.show(EMPTY, 2 * DT)
    worker.settle()
    done = _recapture_empty(worker, tmp_path)
    assert done[-1]["state"] == "succeeded", done[-1]
    _inject(worker, B.UNBEKANNT, LOCK, scene=EMPTY)
    locks = _boards(worker, LOCK)
    assert len(locks) == 1 and "capture_ref" in locks[0], locks
