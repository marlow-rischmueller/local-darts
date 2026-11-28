"""PK-19c (E-51), SIMULIERT/offline: Mehrdeutigkeit des Workers → Capture-Referenz im Bestätigungsexport.

Bridge-Vertragstest mit Worker-Zeilen in genau der Form, die `vision/src/localdarts_vision/live.py` seit PK-19c sendet
(siehe vision/tests/test_pk19c_ambiguity_capture.py): `board=UNBEKANNT`, `evidence=kamera_zuordnung_unklar`,
`capture_ref` (run_id, capture_id, binding, seq, path) bzw. `capture_skipped=ambiguity_capture_limit`. Echte Bridge,
echte Spielsitzung, echte Bestätigungsablage; kein Prozess, keine Kamera."""
from __future__ import annotations

import json

import pytest

from localdarts.server.confirmation import LIMITATIONS, Confirmations
from localdarts.server.exports import Exports
from test_live_bridge import Env, cfg, env, wait_for  # noqa: F401

RUN = "2026-11-21T150000-000000Z-abc"
LOCK = "kamera_zuordnung_unklar"


class EnvC(Env):
    def __init__(self, tmp_path, **kwargs):
        from localdarts.live import LiveBridge

        super().__init__(tmp_path, **kwargs)
        self.exports = Exports(self.store, self.clock, tmp_path / "reports", tmp_path / "confirmations")
        self.confirmations = Confirmations(self.store, self.clock, self.exports.request)
        self.calls: list = []

        def on_capture(match_id, command_id, ref):
            self.calls.append((match_id, command_id, ref))
            return self.confirmations.link_capture(match_id, command_id, ref)

        self.bridge = LiveBridge(["fake-worker", "--x"], self.sessions.get, self.clock, spawn=self.spawner,
                                 on_change=lambda *a: self.changes.append(a), wait=self._wait, boot_id=self.boot_id,
                                 on_capture=on_capture)
        self.store.add_annotation(self.mid, annotation_id="meta1", kind="session_meta", key="", at=1.0,
                                  data={"confirmation_mode": True, "throw_mode": "wurf", "dart_model": "schwarz"})


@pytest.fixture
def ec(tmp_path):
    e = EnvC(tmp_path)
    e.exports.start()
    try:
        e.start()
        e.ready()
        e.board(1, "LEER")
        e.dart(2, "T20")
        yield e
    finally:
        e.bridge.stop()
        e.exports.stop(2)
        e.close()


def worker_lock(ec, seq, **extra):
    """Board-Zeile wie vom Worker (PK-19c) gesendet."""
    ec.line({"type": "board", "seq": seq, "binding": ec.binding(), "board": "UNBEKANNT", "evidence": LOCK,
             "debug": {"empty": {}, "assignment": {"views": {}}}, **extra})


def observed(ec):
    return [ev for ev in ec.session.events if ev.type == "BOARD_OBSERVED" and ev.data.get("evidence") == LOCK]


def test_worker_ambiguity_capture_appears_in_export_with_matching_row_id(ec, tmp_path):
    darts_before = [d.segment.code for d in ec.view().darts]
    scores_before = dict(ec.view().scores)
    ref = {"run_id": RUN, "capture_id": "binding-1-seq-3", "binding": ec.binding(), "seq": 3,
           "path": "C:/LocalDartsData/live501/captures/x/binding-1-seq-3"}
    worker_lock(ec, 3, capture_ref=ref)
    [event] = observed(ec)
    assert ec.calls[-1][1] == event.command_id
    wait_for(lambda: ec.exports.status(ec.mid)["confirmation"] == "saved", what="Bestätigungsexport")
    files = list((tmp_path / "confirmations").glob("*.json"))
    assert len(files) == 1
    exported = json.loads(files[0].read_text(encoding="utf8"))
    [item] = exported["ambiguities"]
    assert item["source"] == "worker" and item["evidence"] == LOCK
    assert item["capture"]["row_id"] == f"{RUN}/binding-1-seq-3"
    assert item["capture"]["seq"] == 3 and "path" not in item["capture"]
    assert item["capture_reason"] is None
    # Spielstand unverändert: die Mehrdeutigkeit bucht und entfernt nichts.
    assert [d.segment.code for d in ec.view().darts] == darts_before == ["T20"]
    assert dict(ec.view().scores) == scores_before


def test_capture_limit_reason_is_worker_capture_limit(ec):
    worker_lock(ec, 3, capture_skipped="ambiguity_capture_limit")
    [event] = observed(ec)
    [item] = ec.confirmations.document(ec.mid)["ambiguities"]
    assert item["capture"] is None and item["capture_reason"] == "worker_capture_limit"
    assert [d.segment.code for d in ec.view().darts] == ["T20"]
    assert ec.calls[-1][1] == event.command_id


def test_worker_line_without_reference_is_legacy_reason(ec):
    worker_lock(ec, 3)
    [item] = ec.confirmations.document(ec.mid)["ambiguities"]
    assert item["capture"] is None and item["capture_reason"] == "worker_ohne_capture_referenz"
    assert ec.calls == []


def test_unknown_capture_skipped_value_is_ignored(ec):
    worker_lock(ec, 3, capture_skipped="irgendwas")
    [item] = ec.confirmations.document(ec.mid)["ambiguities"]
    assert item["capture"] is None and item["capture_reason"] == "worker_ohne_capture_referenz"
    assert ec.calls == []
    assert ec.counters["protocol_errors"] == 0


def test_link_capture_rejects_unknown_skip_marker(ec):
    assert ec.confirmations.link_capture(ec.mid, "c1", {"capture_skipped": "irgendwas"}) is False


def test_limitation_pk19c_only_mentions_legacy_data():
    texts = [item["text"] for item in LIMITATIONS if item["id"] == "PK-19c"]
    assert texts, "Einschränkung für Altdaten bleibt dokumentiert"
    assert all("Altdaten" in text for text in texts)
    assert not any("folgt" in text for text in texts)
