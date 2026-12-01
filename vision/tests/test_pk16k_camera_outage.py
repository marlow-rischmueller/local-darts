"""PK-16k, SIMULIERT: kleine Bilder, feste Zeit/Seed, echte Quelle und Maschine.

Treiber, Identifikation, Kompensation und Archiv-I/O sind Fakes.
Der Test für Ausfälle beim Archivieren gibt außerdem das Veto-Ergebnis vor. Kein Thread
und kein VideoCapture; _step ist der unveränderte Schritt der Worker-Schleife.
"""
import io
import itertools
import json
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from localdarts_vision import live
from localdarts_vision.calibration import CameraCalibration, SessionCalibration
from localdarts_vision.cameras.health import FrameHealth, FrameStatus
from localdarts_vision.cameras.identity import IdentityResult, IdentityStatus
from localdarts_vision.cameras.rig import CameraRig
from localdarts_vision.cameras.source import IdentifiedRigSource
from localdarts_vision.detection import BoardObservation
from test_live_source import FakeRig, Identify, make, result, ASSIGN
from test_live_worker import completed_object_veto, use_synchronous_output

IDS = ("S15", "S16", "S20")
SUBSETS = [s for n in (1, 2, 3) for s in itertools.combinations(IDS, n)]
PHASES = ("empty", "motion", "pending_hit", "occupied", "removal", "recapture")
SEED = 16011


@pytest.fixture(autouse=True)
def no_hardware(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("PK-16k darf keine Kamera öffnen")
    monkeypatch.setattr(cv2, "VideoCapture", forbidden)
    monkeypatch.setattr(live, "compensate", lambda base, *args:
                        SessionCalibration(base, base.homography, np.eye(3), 0.))


def images(scene, index):
    frames = {}
    for k, cid in enumerate(IDS):
        image = np.full((256, 256, 3), 80, np.uint8)
        # Sensorrauschen: neuer Inhalt, keine Bewegungs-/Differenzstruktur.
        rng = np.random.default_rng([SEED, index, k])
        image[:4, :4] += rng.integers(0, 4, (4, 4, 3), dtype=np.uint8)
        if scene in ("dart", "hand", "far_dart"):
            endpoint = ((48, 120), (128, 170), (208, 120))[k]
            offset = (35, -35) if scene == "far_dart" else (0, 0)
            cv2.line(image, (128 + offset[0], 70 + offset[1]),
                     (endpoint[0] + offset[0], endpoint[1] + offset[1]), (210, 210, 210), 6)
        if scene == "hand":
            cv2.rectangle(image, (25, 30), (230, 230), (150, 180, 210), -1)
        frames[cid] = image
    return frames


class Archive:
    def __init__(self):
        self.entries = []
        self.on_publish = lambda: None

    def journal(self, *args):
        pass

    def publish(self, **kwargs):
        self.entries.append(kwargs)
        self.on_publish()
        return {"capture_id": "synthetic", "seq": kwargs["seq"]}


class RigSource(IdentifiedRigSource):
    def frame_metadata(self):
        stamps = dict(zip(sorted(self._devices), self._last_stamp or ()))
        return {cid: {"source_t": stamps.get(d), "device": d,
                      "generation": self._rig.generation(d),
                      "identity_valid": self._rig.identity_valid(d)}
                for cid, d in self._assignment.items()}


class Harness:
    def __init__(self, capture_delay_ticks=None, start_at=100.):
        self.now, self.index = start_at, 0
        self.capture_delay_ticks = capture_delay_ticks or {}
        self.history = {}
        self.assignment = dict(zip(IDS, (0, 1, 2)))
        self.rig = CameraRig((0, 1, 2), lambda d: pytest.fail("Treiber geöffnet"),
                             health_factory=lambda: FrameHealth(clock=lambda: self.now))
        self.rig._started = True  # kein Öffner/Lesethread; _publish wird vom Replay gespeist
        self.source = RigSource((0, 1, 2), dict.fromkeys(IDS), rig=self.rig,
                                identify_fn=lambda *a: IdentityResult(
                                    IdentityStatus.EINDEUTIG, self.assignment.copy(), ()),
                                clock=lambda: self.now, frame_wait_s=0., identify_interval_s=0.)
        args = SimpleNamespace(fps=10.)
        self.out = io.StringIO()
        self.worker = live._Worker(args, io.StringIO(), self.out, io.StringIO(),
                                   None, lambda: self.now, lambda s: None)
        use_synchronous_output(self.worker)
        self.worker._source = self.source
        # P1.2a: Diese Tests prüfen Ausfälle im Betrieb NACH der Nutzerbestätigung des Leerbilds; die Bestätigung
        # selbst prüft test_p12a_confirmed_reference.py.
        self.worker._reference_confirmed = True
        h = np.array([[1., 0., 128.], [0., -1., 200.], [0., 0., 1.]])
        self.worker._calibrations = {
            cid: CameraCalibration(cid, h.copy(), (256, 256), "synthetisch", 0., "synthetisch")
            for cid in IDS}
        self.worker._references = images("empty", 0)
        self.worker._binding = 1
        for _ in range(18):
            self.step()
        assert self.worker._machine.confirmed_empty
        # P1.2a: Kameras liefern schon länger als die Einregelzeit (Generationswechsel beginnen sie weiterhin neu).
        assert self.worker._settle_since is not None
        self.worker._settle_since -= live.REFERENCE_SETTLE_S

    def messages(self, kind=None):
        rows = [json.loads(s) for s in self.out.getvalue().splitlines()]
        return [r for r in rows if kind is None or r["type"] == kind]

    def step(self, scene="empty", *, drop=(), freeze=(), black=(), lag=(), scenes=None, dt=.1):
        self.now = round(self.now + dt, 6)
        self.index += 1
        frames = images(scene, self.index)
        if scenes:
            frames.update({cid: images(value, self.index)[cid] for cid, value in scenes.items()})
        if lag:
            old_scene = images("empty", self.index)
            frames.update({cid: old_scene[cid] for cid in lag})
        for cid in black:
            frames[cid][:] = 0
        self.history[self.index] = frames
        for cid, device in self.assignment.items():
            if cid not in freeze:
                ticks = self.capture_delay_ticks.get(cid, 0)
                captured = self.history.get(self.index - ticks, frames)[cid]
                now = self.now
                self.now = round(now - ticks * .1, 6)
                self.rig._publish(self.rig._readers[device], None if cid in drop else captured)
                self.now = now
        # Nur wenige kleine Bildsätze für Aufnahmeversatz behalten.
        self.history = {i: f for i, f in self.history.items() if i >= self.index - 5}
        w = self.worker
        w._frame_recapture = w._recapture
        w._step(self.source.frames(), self.now, w._rebinds)

    def hold(self, scene="empty", count=18, **kwargs):
        for _ in range(count):
            self.step(scene, **kwargs)

    def recapture(self, request_id="r1"):
        self.worker._capture = Archive()
        self.worker._start_recapture({"type": "reference_recapture", "request_id": request_id,
                                      "binding": 1, "confirmed": True})
        assert self.worker._recapture is not None


def prepare(h, phase):
    if phase in ("occupied", "removal"):
        h.hold("dart")
        assert len(h.messages("dart")) == 1
    if phase == "motion":
        h.step("hand")
        assert h.worker._machine.state == "BEWEGUNG"
    elif phase == "pending_hit":
        h.step("dart")
        assert not h.messages("dart")
    elif phase == "removal":
        h.step("empty")
        assert not h.worker._machine.confirmed_empty
    elif phase == "recapture":
        h.recapture()


@pytest.mark.parametrize("drop", SUBSETS, ids=lambda s: "+".join(s))
@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("fault", ("read", "black", "frozen"))
def test_outage_matrix_and_clean_restart(phase, drop, fault):
    h = Harness()
    prepare(h, phase)
    before = len(h.messages("dart"))
    machine = h.worker._machine
    reference = machine._empty
    version = machine.reference_version
    detection_reference = machine._detection_empty
    recovery = "dart" if phase in ("motion", "pending_hit", "occupied") else "empty"
    failure = {"read": {"drop": drop}, "black": {"black": drop},
               "frozen": {"freeze": drop, "dt": .51}}[fault]
    h.step(recovery, **failure)
    assert h.worker._untrusted
    assert machine.board is BoardObservation.UNBEKANNT
    assert not machine.confirmed_empty
    status = h.messages("status")[-1]
    assert status["ready"] is False
    expected_status = {"read": "AUSGEFALLEN", "black": "SCHWARZ", "frozen": "NICHT_FRISCH"}[fault]
    assert all(status["cameras"][cid]["status"] == expected_status for cid in drop)
    assert machine._empty is reference
    assert len(h.messages("dart")) == before
    if phase == "recapture":
        assert h.messages("reference_recapture")[-1]["state"] == "failed"
        assert h.worker._capture.entries == []
    h.hold(recovery)
    assert len(h.messages("dart")) == before  # auch kein Duplikat des alten Darts
    h.hold("empty")
    assert machine.confirmed_empty and not h.worker._untrusted
    assert h.worker._machine is machine
    assert machine._detection_empty is detection_reference
    assert machine.reference_version == version + (phase in ("occupied", "removal"))
    for image in machine._empty.values():
        assert np.all(image[4:, 4:] == 80)  # kein Dart-/Handinhalt eingebrannt
    h.hold("dart")
    assert len(h.messages("dart")) == before + 1
    assert h.messages("dart")[-1]["segment"] == "S20"
    assert h.messages("dart")[-1]["quality"] == "UNSICHER"
    h.hold("dart")
    assert len(h.messages("dart")) == before + 1


@pytest.mark.parametrize("drop", SUBSETS, ids=lambda s: "+".join(s))
@pytest.mark.parametrize("fault", ("read", "black", "frozen"))
def test_outage_during_archive_keeps_reference_then_recaptures(drop, fault, completed_object_veto):
    h = Harness()
    h.recapture()
    machine, reference = h.worker._machine, h.worker._machine._empty
    archive = h.worker._capture
    def fail():
        if fault == "frozen":
            h.now += .51
        fresh = images("empty", h.index + 1)
        for cid, device in h.assignment.items():
            if cid not in drop:
                h.rig._publish(h.rig._readers[device], fresh[cid])
            elif fault != "frozen":
                frame = None if fault == "read" else np.zeros((256, 256, 3), np.uint8)
                h.rig._publish(h.rig._readers[device], frame)
    archive.on_publish = fail
    h.hold()
    assert len(archive.entries) == 1
    assert h.messages("reference_recapture")[-1]["state"] == "failed"
    assert h.worker._machine is machine and machine._empty is reference
    assert h.worker._untrusted
    assert not h.messages("dart")
    h.hold()
    assert machine.confirmed_empty and not h.worker._untrusted
    if fault == "read":
        # P1.2a/W1: ein Lesefehler erhöht die Kamerageneration; die Einregelzeit beginnt neu.
        h.worker._start_recapture({"type": "reference_recapture", "request_id": "early", "binding": 1,
                                   "confirmed": True})
        assert h.worker._recapture is None
        early = h.messages("reference_recapture")[-1]
        assert early["state"] == "failed" and "Kameras regeln noch ein" in early["message"], early
        h.hold(count=round(live.REFERENCE_SETTLE_S / .1) + 1)
    h.recapture("r2")
    # Die Bildfolge liefert nach dem Archivieren weitere frische Sätze für das Schlusstor.
    h.hold()
    assert h.messages("reference_recapture")[-1]["state"] == "succeeded"
    assert h.worker._machine is not machine
    assert h.worker._machine.confirmed_empty
    assert not h.messages("dart")
    h.hold("dart")
    assert len(h.messages("dart")) == 1


@pytest.mark.parametrize("affected", SUBSETS, ids=lambda s: "+".join(s))
@pytest.mark.parametrize("delay", (.49, .51))
def test_content_age_below_and_above_health_deadline(affected, delay):
    h = Harness()
    h.step(freeze=affected, dt=delay)
    expected = FrameStatus.FRISCH.value if delay < .5 else FrameStatus.NICHT_FRISCH.value
    assert all(h.source.status()[cid]["status"] == expected for cid in affected)
    if delay > .5:
        assert h.messages("status")[-1]["ready"] is False
    assert not h.messages("dart")
    h.hold()
    assert h.worker._machine.confirmed_empty


@pytest.mark.parametrize("affected", SUBSETS, ids=lambda s: "+".join(s))
@pytest.mark.parametrize("delay", (.49, .51))
def test_read_failure_recovers_below_and_above_health_deadline(affected, delay):
    h = Harness()
    h.hold("dart")
    assert len(h.messages("dart")) == 1
    h.step("dart", drop=affected)
    h.step("dart", dt=delay)
    assert h.worker._untrusted
    h.hold("dart")
    assert len(h.messages("dart")) == 1
    h.hold("empty")
    assert not h.worker._untrusted
    h.hold("dart")
    assert len(h.messages("dart")) == 2


@pytest.mark.parametrize("affected", SUBSETS, ids=lambda s: "+".join(s))
def test_repeated_content_with_new_receive_times_expires_and_recovers(affected):
    h = Harness()
    frozen = images("empty", h.index)
    for _ in range(16):
        h.now += .01
        h.index += 1
        fresh = images("empty", h.index)
        for cid, device in h.assignment.items():
            h.rig._publish(h.rig._readers[device], frozen[cid] if cid in affected else fresh[cid])
        h.worker._step(h.source.frames(), h.now, h.worker._rebinds)
    status = h.messages("status")[-1]
    assert not status["ready"]
    assert all(status["cameras"][cid]["status"] == "NICHT_FRISCH" for cid in affected)
    assert not h.messages("dart")
    h.hold()
    assert h.worker._machine.confirmed_empty


@pytest.mark.parametrize("mode", ("standing", "backward", "nan"))
@pytest.mark.parametrize("device", (0, 1, 2))
def test_each_source_timestamp_must_advance(mode, device):
    rig = FakeRig()
    rig.auto_stamp = False
    stamps = {d: 10. for d in (0, 1, 2)}
    rig.frames = lambda: {d: (np.full((2, 2, 3), d, np.uint8), t) for d, t in stamps.items()}
    source = make(rig, Identify(result(ASSIGN)), wait=0.)
    assert source.frames() is not None
    stamps.update({d: 11. for d in stamps})
    stamps[device] = {"standing": 10., "backward": 9., "nan": float("nan")}[mode]
    assert source.frames() is None, "zweifelhafte Einzelzeit als neuer Bildsatz geliefert"
    stamps.update({d: 12. for d in stamps})
    assert source.frames() is not None


def test_partly_synchronous_sets_wait_for_all_cameras_without_lowering_watermark():
    rig = FakeRig()
    stamps = dict.fromkeys((0, 1, 2), 10.)
    rig.frames = lambda: {d: (np.full((2, 2, 3), d, np.uint8), t) for d, t in stamps.items()}
    source = make(rig, Identify(result(ASSIGN)), wait=0.)
    assert source.frames() is not None
    stamps.update({0: 11., 1: 10., 2: 11.})
    assert source.frames() is None
    stamps[1] = 10.9
    assert source.frames() is not None  # verschiedene Zeiten, aber jeder Inhalt neu
    stamps.update({0: 12., 1: 9., 2: 12.})
    assert source.frames() is None
    stamps[1] = 10.8
    assert source.frames() is None  # Rücksprung darf die letzte gültige Zeit nicht senken
    stamps[1] = 11.9
    assert source.frames() is not None


@pytest.mark.parametrize("repeats,expected", ((14, FrameStatus.FRISCH), (15, FrameStatus.NICHT_FRISCH)))
def test_health_identical_run_boundary_uses_content_not_receive_time(repeats, expected):
    now = [100.]
    health = FrameHealth(clock=lambda: now[0])
    for index in range(3):
        health.observe(images("empty", index)["S15"])
    frozen = images("empty", 2)["S15"]
    for _ in range(repeats):
        now[0] += .01
        observation = health.observe_detailed(frozen)
    assert observation.status is expected
    assert observation.content_at == 100.
    assert health.snapshot()["received_age_s"] == 0.


@pytest.mark.parametrize("lag", SUBSETS[:-1], ids=lambda s: "+".join(s))
@pytest.mark.parametrize("ticks", (2, 4, 7))
def test_partly_synchronous_throw_is_never_duplicated(lag, ticks):
    h = Harness()
    h.hold("dart", ticks, lag=lag)
    assert not h.worker._machine.confirmed_empty
    h.hold("dart")
    darts = h.messages("dart")
    assert len(darts) == 1, "zeitversetzte Sichten eines Wurfs dürfen kein zweiter Wurf werden"
    assert darts[0]["segment"] is not None and darts[0]["quality"] == "UNSICHER"
    if ticks == 7:
        assert h.worker._machine.board is BoardObservation.UNBEKANNT
        assert h.messages("board")[-1]["evidence"] == "kamera_zuordnung_unklar"
        assert len(h.worker._machine._known) == 1
    h.hold("empty")
    assert h.worker._machine.confirmed_empty


@pytest.mark.parametrize("missing", SUBSETS[:-1], ids=lambda s: "+".join(s))
def test_distinct_following_dart_with_common_motion_and_complementary_views_is_still_reported(missing):
    h = Harness()
    h.hold("dart", lag=missing)
    assert len(h.messages("dart")) == 1
    # Gemeinsame Bewegung belegt den Folgewurf auch bei späterer Verdeckung.
    h.step("hand", scenes={cid: "far_dart" for cid in missing})
    h.hold("dart", scenes={cid: "far_dart" for cid in missing})
    assert len(h.messages("dart")) == 2
    assert h.messages("dart")[-1]["quality"] == "UNSICHER"


@pytest.mark.parametrize("missing", SUBSETS[:-1], ids=lambda s: "+".join(s))
def test_review6_distinct_far_views_need_no_motion_in_unchanged_old_views(missing):
    h = Harness()
    h.hold("dart", lag=missing)
    h.hold("dart", scenes={cid: "far_dart" for cid in missing})
    assert len(h.messages("dart")) == 2
    assert h.worker._machine.board is BoardObservation.BELEGT


@pytest.mark.parametrize("drop", SUBSETS, ids=lambda s: "+".join(s))
def test_device_rebinding_requires_new_identity_and_empty(drop):
    h = Harness()
    h.hold("dart")
    assert len(h.messages("dart")) == 1
    h.step("dart", drop=drop)
    old_generation = {d: h.rig.generation(d) for d in (0, 1, 2)}
    h.assignment = {"S15": 2, "S16": 0, "S20": 1}
    # Ersatzgeräte/Indexwechsel: alle bisherigen Identitätsbestätigungen entwerten.
    for reader in h.rig._readers.values():
        h.rig._publish(reader, None)
    h.hold("dart")
    assert h.source._assignment == h.assignment
    assert all(h.rig.generation(d) > old_generation[d] and h.rig.identity_valid(d) for d in (0, 1, 2))
    assert h.worker._untrusted
    assert len(h.messages("dart")) == 1
    h.hold("empty")
    assert not h.worker._untrusted
    h.hold("dart")
    assert len(h.messages("dart")) == 2


@pytest.mark.parametrize("drop", SUBSETS, ids=lambda s: "+".join(s))
def test_actual_worker_lines_reach_bridge_without_loss_or_double_booking(drop, monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "app" / "src"))
    monkeypatch.syspath_prepend(str(root / "app" / "tests"))
    from test_live_bridge import Env
    from localdarts.game import BoardState
    from localdarts.storage import GameSession

    env = Env(tmp_path)
    try:
        env.start()
        env.line({"type": "hello", "protocol": 1, "worker": "pk16k-replay"})
        h = Harness()
        assert h.worker._binding == env.binding()
        cursor = 0
        def pump():
            nonlocal cursor
            rows = h.messages()
            for message in rows[cursor:]:
                env.line(message)
            cursor = len(rows)
        pump()
        assert env.view().armed
        h.hold("dart")
        pump()
        assert env.view().scores["Anna"] == 481
        h.step("dart", drop=drop)
        pump()
        assert env.view().board is BoardState.UNBEKANNT and not env.view().armed
        assert not env.bridge.status()["ready"]
        h.hold("dart")
        pump()
        assert len(env.view().darts) == 1 and env.view().scores["Anna"] == 481
        h.hold("empty")
        pump()
        assert env.view().current_player == "Ben"
        h.worker._handle_line(json.dumps({"type": "reset_visit", "binding": env.binding(),
                                          "visit_id": env.view().current_visit_id}))
        h.hold("empty", 3)
        pump()
        assert env.view().armed
        h.hold("dart")
        pump()
        env.line(h.messages("dart")[-1])  # identische Zeile erneut zugestellt
        assert env.view().scores == {"Anna": 481, "Ben": 481}
        assert len(env.view().darts) == 2
        restored = GameSession.resume(env.store, env.mid, 200.).state()
        assert restored.scores == env.view().scores and restored.darts == env.view().darts
    finally:
        env.close()


def review_overlap_frames(original, scene, index, endpoint=(46, 117)):
    frames = original(scene, index)
    if scene == "dart":
        frame = original("empty", index)["S15"]
        cv2.line(frame, (128, 70), endpoint, (210, 210, 210), 6)
        frames["S15"] = frame
    return frames


def test_review2_overlapping_delayed_views_cannot_emit_a_second_dart(monkeypatch):
    h = Harness()
    h.hold("dart", 7, lag=("S20",))
    assert len(h.messages("dart")) == 1
    original = images
    monkeypatch.setattr(__import__(__name__), "images",
                        lambda scene, index: review_overlap_frames(original, scene, index))
    h.hold("dart", 8)
    assert len(h.messages("dart")) == 1, "Review: gemeinsames S15 umgeht die disjoint-Sperre"
    assert h.worker._machine.board is BoardObservation.UNBEKANNT


@pytest.mark.parametrize("reason", ("bilder_fehlen", "zeitruecksprung", "kamera_zuordnung_unklar", "kamera_zeit_ungueltig"))
@pytest.mark.parametrize("another_loss", (False, True))
def test_review2_reset_immediately_after_lock_is_deferred_until_valid_quiet_frames(reason, another_loss):
    h = Harness()
    machine = h.worker._machine
    machine._lock(h.now, reason)
    assert machine._current is None
    h.worker._handle_line(json.dumps({"type": "reset_visit", "binding": 2, "visit_id": "v2"}))
    assert machine._rebase_pending, "Reset darf ohne aktuellen Bildsatz nicht verloren gehen"
    if another_loss:
        h.step(drop=IDS)
        assert machine._rebase_pending, "Auch weitere Bildausfälle dürfen den Reset nicht löschen"
    h.hold("dart", 12)
    assert machine.state != "GESPERRT"
    assert not machine._rebase_pending
    assert h.worker._untrusted is another_loss  # neuer Ausfall braucht weiterhin LEER oder einen neuen Reset
    assert not h.messages("dart")


@pytest.mark.parametrize("camera", IDS)
@pytest.mark.parametrize("delay", (1, 2, 4))
def test_review2_every_evaluated_frame_is_after_global_motion_plus_settle(camera, delay, monkeypatch):
    h = Harness({camera: delay})
    seen = []
    original = h.worker._send_dart
    def send(event, **kwargs):
        machine = h.worker._machine
        times = {cid: row["source_t"] for cid, row in h.source.frame_metadata().items()}
        seen.append((h.now, machine._last_motion, times))
        original(event, **kwargs)
    monkeypatch.setattr(h.worker, "_send_dart", send)
    h.hold("dart", 18)
    assert len(seen) == 1
    _, motion, times = seen[0]
    assert min(times.values()) + 1e-9 >= motion + h.worker._machine._config.settle_s


DENSE_GRID = [(dx, dy) for dx in range(-12, 13, 4) for dy in (-3, 0, 3) if (dx, dy) != (0, 0)]


def dense_frames(original, leading, offset, scene, index):
    frames = original("empty", index)
    for k, cid in enumerate(IDS):
        tip = (128, 97)  # (0,103) im Board
        direction = ((-80, 50), (0, 100), (80, 50))[k]
        if scene in ("first", "second", "throw") and cid in leading:
            cv2.line(frames[cid], tip, tuple(a + b for a, b in zip(tip, direction)), (210, 210, 210), 6)
        if scene in ("second", "throw") and cid not in leading:
            point = (tip[0] + offset[0], tip[1] - offset[1])
            cv2.line(frames[cid], point, tuple(a + b for a, b in zip(point, direction)), (210, 210, 210), 6)
        if scene == "throw":
            # Synthetische Vorbewegung; kein Nachweis eines echten Wurfs.
            cv2.rectangle(frames[cid], (100, 20), (160, 40), (150, 150, 150), -1)
    return frames


@pytest.mark.parametrize("leading", (("S15", "S16"), ("S20",)))
@pytest.mark.parametrize("shifted", (False, True), ids=("synchron", "capture-delay-0.2s"))
@pytest.mark.parametrize("offset", DENSE_GRID)
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_review7_dense_complement_is_ambiguous_even_with_pre_motion(
        leading, shifted, offset, timed, monkeypatch):
    original = images
    monkeypatch.setattr(__import__(__name__), "images",
                        lambda scene, index: dense_frames(original, leading, offset, scene, index))
    h = Harness({"S20": 2} if shifted else None)
    if not timed:
        machine = h.worker._machine
        monkeypatch.setattr(machine, "feed_timed", lambda frames, at, times: machine.feed(frames, at))
    h.hold("first", 18)
    assert len(h.messages("dart")) == 1
    h.step("throw")
    h.hold("second", 17)
    # E-47: rein komplementär in beiden Richtungen. Vorbewegung liefert keine
    # unabhängige Sicht. Rückschritt gegenüber R6: 80 leading1-Parametrisierungen.
    assert len(h.messages("dart")) == 1
    assert h.worker._machine._board_evidence == "kamera_zuordnung_unklar"


@pytest.mark.parametrize("timed", (False, True), ids=("legacy", "source-times"))
@pytest.mark.parametrize("lag_ticks", (7, 14, 50))
def test_review2_perspective_delayed_wobble_is_not_a_new_dart(timed, lag_ticks):
    from machine_helpers import Dart, Scene, make_calibrations, render_all
    from test_live_worker import _synchronous_worker
    worker = _synchronous_worker()
    index = 0
    if timed:
        worker._source = SimpleNamespace(
            frame_metadata=lambda: {cid: {"source_t": index * .1} for cid in IDS},
            status=lambda: {cid: {"status": "FRISCH", "fps": 10.} for cid in IDS})
    def show(tilt, count, lag=False):
        nonlocal index
        for _ in range(count):
            frames = render_all(Scene((Dart(0., 130., tilt_deg=tilt),)), SEED, index)
            if lag:
                frames["S16"] = render_all(Scene((Dart(0., 130., tilt_deg=40.),)), SEED, index)["S16"]
            worker._step(frames, index * .1, worker._rebinds)
            index += 1
    show(40., 18)
    show(50., lag_ticks, lag=True)
    show(50., 12)
    darts = [json.loads(s) for s in worker._stdout.getvalue().splitlines() if json.loads(s)["type"] == "dart"]
    assert len(darts) == 1, "Review: verspätetes S16 nach 40°->50° erzeugt einen zweiten Wurf"


@pytest.mark.parametrize("bad", (None, float("nan"), float("inf"), "100", "future", "backward", "standing"))
def test_review2_invalid_capture_times_lock_and_reset_recovers(bad):
    h = Harness()
    original = h.source.frame_metadata
    previous_stamp = h.worker._machine._previous_times["S20"]
    def metadata():
        rows = original()
        value = {"future": h.now + .1, "backward": h.now - 2.,
                 "standing": previous_stamp}.get(bad, bad)
        rows["S20"]["source_t"] = value
        return rows
    h.source.frame_metadata = metadata
    h.step("dart")
    assert h.worker._machine.board is BoardObservation.UNBEKANNT
    assert h.worker._machine._board_evidence == "kamera_zeit_ungueltig"
    assert not h.messages("dart")
    h.worker._handle_line(json.dumps({"type": "reset_visit", "binding": 2, "visit_id": "v2"}))
    h.source.frame_metadata = original
    h.hold("dart")
    assert h.worker._machine.state != "GESPERRT" and not h.messages("dart")


@pytest.mark.parametrize("lag_ticks", (7, 10, 18, 30, 50))
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("overlap", (False, True), ids=("disjoint", "overlap"))
def test_review2_overlapping_worker_lines_store_only_one_dart(monkeypatch, tmp_path, lag_ticks, timed, overlap):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "app" / "src"))
    monkeypatch.syspath_prepend(str(root / "app" / "tests"))
    from test_live_bridge import Env
    from localdarts.storage import GameSession
    env = Env(tmp_path)
    try:
        env.start()
        env.line({"type": "hello", "protocol": 1, "worker": "pk16k-review2"})
        h = Harness()
        if not timed:
            machine = h.worker._machine
            monkeypatch.setattr(machine, "feed_timed", lambda frames, at, times: machine.feed(frames, at))
        cursor = 0
        def pump():
            nonlocal cursor
            rows = h.messages()
            for message in rows[cursor:]:
                env.line(message)
            cursor = len(rows)
        pump()
        h.hold("dart", lag_ticks, lag=("S20",))
        pump()
        assert env.view().scores["Anna"] == 481
        original = images
        if overlap:
            monkeypatch.setattr(__import__(__name__), "images",
                                lambda scene, index: review_overlap_frames(original, scene, index))
        h.hold("dart", 8)
        pump()
        restored = GameSession.resume(env.store, env.mid, 200.).state()
        assert (env.view().scores["Anna"], len(env.view().darts),
                restored.scores["Anna"], len(restored.darts)) == (481, 1, 481, 1)
    finally:
        env.close()


def test_review4_small_shaft_change_does_not_replace_the_normal_motion_criterion(monkeypatch):
    h = Harness()
    h.hold("dart")
    machine = h.worker._machine
    original = images
    changed = review_overlap_frames(original, "dart", h.index + 1, (47, 119))
    assert not machine._moved(machine._current, changed), "1-Pixel-Variante unter grobem Bewegungsmaß"
    previous_motion = machine._last_motion
    monkeypatch.setattr(__import__(__name__), "images",
                        lambda scene, index: review_overlap_frames(original, scene, index, (47, 119)))
    h.step("dart")
    assert machine._last_motion == previous_motion
    assert machine._timing_clear
    assert len(h.messages("dart")) == 1


def test_review2_reset_with_current_frame_still_waits_for_all_capture_times():
    h = Harness({"S20": 4})
    h.hold("dart", 5)
    machine = h.worker._machine
    assert machine._current is not None and not machine._timing_clear
    assert machine._last_at - machine._last_motion >= machine._config.settle_s
    h.worker._handle_line(json.dumps({"type": "reset_visit", "binding": 2, "visit_id": "v2"}))
    assert machine._rebase_pending, "Worker-Ruhe allein darf die Aufnahmezeitbarriere nicht umgehen"
    h.hold("dart", 12)
    assert not machine._rebase_pending and machine.state == "RUHE"
    assert not h.messages("dart")


@pytest.mark.parametrize("leading", (("S15", "S16"), ("S20",)))
def test_review7_common_batch_time_keeps_complement_ambiguous(leading):
    from localdarts_vision.detection import DartDetected
    h = Harness()
    machine = h.worker._machine
    events = []
    for scene in ("first", "second"):
        for tick in range(18):
            h.now = round(h.now + .1, 6)
            h.index += 1
            step_scene = "throw" if scene == "second" and tick == 0 else scene
            frames = dense_frames(images, leading, (4, 0), step_scene, h.index)
            events.extend(machine.feed(frames, h.now))
    found = [e for e in events if isinstance(e, DartDetected)]
    # 81. leading1-Rückschritt: auch gemeinsame Satzzeit erlaubt keinen
    # Schluss von synthetischer Vorbewegung auf einen zweiten physischen Dart.
    assert machine.state == "GESPERRT" and len(found) == 1


def test_review3_delayed_wobble_keeps_source_time_with_capture_skew():
    # S16: 0,4 s Aufnahmeversatz plus 0,6 s verspätet sichtbares Wackeln.
    from machine_helpers import Dart, Scene, render_all
    from test_live_worker import _synchronous_worker
    worker = _synchronous_worker()
    index, delay = 0, 4
    history = {}
    worker._source = SimpleNamespace(
        frame_metadata=lambda: {cid: {"source_t": (index - (delay if cid == "S16" else 0)) * .1}
                                for cid in IDS},
        status=lambda: {cid: {"status": "FRISCH", "fps": 10.} for cid in IDS})
    for tilt, count, lag in ((40., 18, False), (50., 6, True), (50., 18, False)):
        for _ in range(count):
            frames = render_all(Scene((Dart(0., 130., tilt_deg=tilt),)), SEED, index)
            if lag:
                frames["S16"] = render_all(Scene((Dart(0., 130., tilt_deg=40.),)), SEED, index)["S16"]
            history[index] = frames
            frames = {cid: history.get(index - (delay if cid == "S16" else 0), frames)[cid] for cid in IDS}
            worker._step(frames, index * .1, worker._rebinds)
            history = {i: f for i, f in history.items() if i >= index - delay}
            index += 1
    darts = [json.loads(s) for s in worker._stdout.getvalue().splitlines() if json.loads(s)["type"] == "dart"]
    assert len(darts) == 1, "Wackelzeit und Folgemotion müssen dieselbe Quellzeitbasis benutzen"
    assert worker._machine.board is BoardObservation.UNBEKANNT
    assert worker._machine._board_evidence == "kamera_zuordnung_unklar"


def test_review3_fast_single_view_wobble_retains_conservative_lock():
    from machine_helpers import Dart, Scene, render_all
    from test_live_worker import _synchronous_worker
    worker = _synchronous_worker()
    index = 0
    worker._source = SimpleNamespace(
        frame_metadata=lambda: {cid: {"source_t": index * .1} for cid in IDS},
        status=lambda: {cid: {"status": "FRISCH", "fps": 10.} for cid in IDS})
    for count, wobble in ((7, False), (18, True)):
        for _ in range(count):
            frames = render_all(Scene((Dart(0., 130., tilt_deg=40.),)), SEED, index)
            if wobble:
                frames["S16"] = render_all(Scene((Dart(0., 130., tilt_deg=50.),)), SEED, index)["S16"]
            worker._step(frames, index * .1, worker._rebinds)
            index += 1
    darts = [json.loads(s) for s in worker._stdout.getvalue().splitlines() if json.loads(s)["type"] == "dart"]
    assert len(darts) == 1, "Zeitlich unklare Einzelsicht darf auch ohne zuvor zugeordnetes Wackeln nicht buchen"
    assert worker._machine.board is BoardObservation.UNBEKANNT


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("noise", ("scattered", "flicker"))
def test_review4_sparse_noise_and_small_flicker_still_settle(monkeypatch, timed, noise):
    h = Harness()
    machine = h.worker._machine
    if not timed:
        monkeypatch.setattr(machine, "feed_timed", lambda frames, at, times: machine.feed(frames, at))
    original = images
    def noisy(scene, index):
        frames = original(scene, index)
        if index % 2:
            if noise == "scattered":
                for j in range(20):
                    frames["S15"][8 + 12 * (j // 10), 10 + 12 * (j % 10)] = 110
            else:
                frames["S15"][8:10, 10:20] = 110
        return frames
    assert not machine._moved(noisy("dart", 100), noisy("dart", 101))
    monkeypatch.setattr(__import__(__name__), "images", noisy)
    h.hold("dart", 40)
    assert not h.worker._untrusted
    assert all(row["status"] == "FRISCH" for row in h.source.status().values())
    assert machine.state == "RUHE"
    assert len(h.messages("dart")) == 1


@pytest.mark.parametrize("lag_ticks", (10, 18, 30, 50))
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("endpoint", (None, (46, 117), (47, 119)), ids=("disjoint", "overlap", "subthreshold"))
def test_review4_long_delayed_views_never_book_twice(monkeypatch, lag_ticks, timed, endpoint):
    h = Harness()
    if not timed:
        machine = h.worker._machine
        monkeypatch.setattr(machine, "feed_timed", lambda frames, at, times: machine.feed(frames, at))
    h.hold("dart", lag_ticks, lag=("S20",))
    assert len(h.messages("dart")) == 1
    original = images
    if endpoint is not None:
        monkeypatch.setattr(__import__(__name__), "images",
                            lambda scene, index: review_overlap_frames(original, scene, index, endpoint))
    h.hold("dart", 8)
    assert len(h.messages("dart")) == 1
    assert h.worker._machine.board is BoardObservation.UNBEKANNT


@pytest.mark.parametrize("leading", (("S15", "S16"), ("S20",)))
@pytest.mark.parametrize("delay", (0, 2))
@pytest.mark.parametrize("offset", ((4, 0), (-12, -3), (12, 3)))
@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_review4_static_complement_without_common_motion_remains_ambiguous(monkeypatch, leading, delay, offset, timed):
    original = images
    monkeypatch.setattr(__import__(__name__), "images",
                        lambda scene, index: dense_frames(original, leading, offset, scene, index))
    h = Harness({"S20": delay} if delay else None)
    if not timed:
        machine = h.worker._machine
        monkeypatch.setattr(machine, "feed_timed", lambda frames, at, times: machine.feed(frames, at))
    h.hold("first", 50)
    h.hold("second", 18)
    assert len(h.messages("dart")) == 1
    assert h.worker._machine.board is BoardObservation.UNBEKANNT
