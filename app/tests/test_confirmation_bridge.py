"""PK-19a: Die Live-Bridge meldet Aufnahme-Referenzen gebuchter Darts und Boardmeldungen (E-48, Zuordnung zu Bildern).

Ehrlicher Stand (Runde 2, Befund 7): Der Vision-Worker liefert nur für gebuchte Darts eine `capture_ref`. Für Mehrdeutigkeiten
(`kamera_zuordnung_unklar`, `board=UNBEKANNT`) erzeugt er derzeit keine Aufnahme. Die Tests mit eingespeister Boardreferenz
sind deshalb VERTRAGSTESTS der Bridge-Schnittstelle (sie gelten, sobald ein Worker die Referenz liefert) und kein Beleg
für einen echten Worker. Nachfolge: PK-19b (Ereignisaufnahme aus dem RAM-Ringpuffer) bzw. Worker-Erweiterung nach dem
PK-16k-Merge (`vision/` ändert PK-16k parallel)."""
from __future__ import annotations

import pytest

from test_live_bridge import Env, cfg, env, wait_for  # noqa: F401

REF = {"binding": 1, "capture_id": "binding-1-seq-2", "run_id": "2026-11-13T010023-211545Z-abc", "seq": 2,
       "path": "C:/LocalDartsData/live501/captures/x"}


class Env2(Env):
    def __init__(self, tmp_path, **kwargs):
        from localdarts.live import LiveBridge

        super().__init__(tmp_path, **kwargs)
        self.calls: list = []
        self.raise_in_callback = False
        self.bridge = LiveBridge(["fake-worker", "--x"], self.sessions.get, self.clock, spawn=self.spawner,
                                 on_change=lambda *a: self.changes.append(a), wait=self._wait, boot_id=self.boot_id,
                                 on_capture=self._capture)

    def _capture(self, match_id, command_id, ref):
        self.calls.append((match_id, command_id, ref))
        if self.raise_in_callback:
            raise RuntimeError("Datenbank weg")


@pytest.fixture
def e2(tmp_path):
    e = Env2(tmp_path)
    yield e
    e.close()


def started(e):
    e.start()
    e.ready()
    e.board(1, "LEER")
    return e


def test_accepted_dart_reports_capture_ref_with_its_command_id(e2):
    started(e2)
    e2.dart(2, "T20", capture_ref=REF)
    dart_events = [ev for ev in e2.session.events if ev.type == "DART_RECORDED"]
    assert len(dart_events) == 1
    assert e2.calls == [("m1", dart_events[0].command_id, REF)]


def test_dart_without_capture_ref_reports_nothing(e2):
    started(e2)
    e2.dart(2, "T20")
    assert e2.calls == []


def test_unforwarded_dart_reports_nothing(e2):
    e2.start()
    e2.ready(ok=False)  # nicht bereit: Dart wird verworfen
    e2.dart(2, "T20", capture_ref=REF)
    assert e2.calls == []


def test_no_hit_reports_nothing(e2):
    started(e2)
    e2.dart(2, None, quality="KEIN_TREFFER", capture_ref=REF)
    assert e2.calls == []


def test_contract_injected_board_capture_ref_is_reported_with_board_command_id(e2):
    """Vertragstest: die Referenz wird künstlich eingespeist; der echte Worker liefert sie derzeit nicht."""
    started(e2)
    e2.dart(2, "T20")
    e2.line({"type": "board", "seq": 3, "board": "UNBEKANNT", "evidence": "kamera_zuordnung_unklar",
             "binding": e2.binding(), "capture_ref": {**REF, "capture_id": "binding-1-seq-3", "seq": 3}})
    observed = [ev for ev in e2.session.events if ev.type == "BOARD_OBSERVED" and
                ev.data.get("evidence") == "kamera_zuordnung_unklar"]
    assert len(observed) == 1
    assert e2.calls[-1][1] == observed[0].command_id and e2.calls[-1][2]["capture_id"] == "binding-1-seq-3"


def test_failing_callback_never_disturbs_the_game(e2):
    started(e2)
    e2.raise_in_callback = True
    e2.dart(2, "T20", capture_ref=REF)
    e2.dart(3, "S5", capture_ref=REF)
    assert [d.segment.code for d in e2.view().darts] == ["T20", "S5"]
    assert len(e2.calls) == 2
    assert e2.counters["protocol_errors"] == 0


def test_bridge_without_callback_is_unchanged(env):
    env.start()
    env.ready()
    env.board(1, "LEER")
    env.dart(2, "T20", capture_ref=REF)
    assert [d.segment.code for d in env.view().darts] == ["T20"]
