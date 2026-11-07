"""PK-08b Runde 1, Punkt 3 und 5: `IdentifiedRigSource` gegen ein Fake-Rig (keine Hardware).

Das Fake-Rig bildet die Rig-Schnittstelle nach, die die Quelle nutzt: `start`, `stop`, `frames`, `generation`,
`confirm_identity`, `identity_valid`, `snapshot`. Die Zeit der Quelle läuft über eine Schrittuhr, damit Fristen
deterministisch ablaufen.
"""
from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from localdarts_vision.cameras.identity import IdentityResult, IdentityStatus
from localdarts_vision.cameras.source import IdentifiedRigSource

DEVICES = [0, 1, 2]
REFS = {"A": None, "B": None, "C": None}  # nur durchgereicht; die Attrappe von `identify` liest sie nicht


class StepClock:
    def __init__(self, step: float = 0.05) -> None:
        self.now, self.step = 100.0, step

    def __call__(self) -> float:
        self.now += self.step
        return self.now


class FakeRig:
    def __init__(self, devices=DEVICES) -> None:
        self.devices = list(devices)
        self.gen = {d: 0 for d in self.devices}
        self.confirmed: dict[int, int] = {}
        self.down = False
        self.auto_stamp = True
        self._stamp = 0.0
        self.started = self.stopped = False
        self.block_read = threading.Event()   # gesetzt = Lesen blockiert nicht
        self.block_read.set()
        self.read_entered = threading.Event()
        self.stop_calls = 0

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True
        self.stop_calls += 1
        self.block_read.set()

    def frames(self):
        self.read_entered.set()
        self.block_read.wait(10)
        if self.down or self.stopped:
            return None
        if self.auto_stamp:
            self._stamp += 1.0
        return {d: (np.full((2, 2, 3), d, np.uint8), self._stamp) for d in self.devices}

    def generation(self, device):
        return self.gen.get(device)

    def confirm_identity(self, device, generation) -> bool:
        if self.gen.get(device) != generation:
            return False
        self.confirmed[device] = generation
        return True

    def identity_valid(self, device) -> bool:
        return self.confirmed.get(device) == self.gen.get(device)

    def snapshot(self) -> dict:
        return {d: {"status": "FRISCH", "fps": 30.0, "identity_valid": self.identity_valid(d)} for d in self.devices}

    def fail_devices(self, *devices) -> None:
        for d in devices:
            self.gen[d] += 1


def result(assignment: dict[str, int] | None, status: IdentityStatus = IdentityStatus.EINDEUTIG) -> IdentityResult:
    return IdentityResult(status, dict(assignment or {}), ())


class Identify:
    """Attrappe für `identify`: liefert Ergebnisse der Reihe nach (das letzte wiederholt sich)."""

    def __init__(self, *outcomes, before=None) -> None:
        self.outcomes = list(outcomes)
        self.before = before
        self.calls: list[dict] = []

    def __call__(self, images, references):
        self.calls.append(dict(images))
        if self.before is not None:
            self.before(len(self.calls))
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


ASSIGN = {"A": 0, "B": 1, "C": 2}
PERMUTED = {"A": 2, "B": 0, "C": 1}


def make(rig: FakeRig, identify: Identify, *, clock=None, wait: float = 0.5) -> IdentifiedRigSource:
    return IdentifiedRigSource(DEVICES, REFS, rig=rig, identify_fn=identify, clock=clock or StepClock(),
                               frame_wait_s=wait, identify_interval_s=0.0)


def value_of(image: np.ndarray) -> int:
    return int(image[0, 0, 0])


# --------------------------------------------------------------------------- Zuordnung

def test_permuted_device_indices_yield_frames_under_the_right_camera_ids() -> None:
    rig = FakeRig()
    source = make(rig, Identify(result(PERMUTED)))
    source.start()
    frames = source.frames()
    assert frames is not None and set(frames) == {"A", "B", "C"}
    assert {camera: value_of(image) for camera, image in frames.items()} == PERMUTED  # Bild von Gerät d unter Kamera-ID
    assert rig.started
    assert all(rig.identity_valid(d) for d in DEVICES)


def test_identify_gets_images_by_device_index() -> None:
    rig = FakeRig()
    identify = Identify(result(ASSIGN))
    make(rig, identify).frames()
    assert {d: value_of(img) for d, img in identify.calls[0].items()} == {0: 0, 1: 1, 2: 2}


@pytest.mark.parametrize("outcome", [
    result(None, IdentityStatus.UNBEKANNT),
    result(None, IdentityStatus.MEHRDEUTIG),
    RuntimeError("SIFT kaputt"),
], ids=["unbekannt", "mehrdeutig", "ausnahme"])
def test_no_frames_without_unique_identity(outcome) -> None:
    rig = FakeRig()
    source = make(rig, Identify(outcome))
    assert source.frames() is None
    assert not any(rig.identity_valid(d) for d in DEVICES)
    assert source.identity_note  # Grund wird vermerkt
    states = {info["status"] for info in source.status().values()}
    assert states == {"IDENTITAET_UNBESTAETIGT"}


def test_identity_recovers_after_failed_check() -> None:
    rig = FakeRig()
    source = make(rig, Identify(RuntimeError("einmal"), result(ASSIGN)))
    frames = next((f for f in (source.frames() for _ in range(3)) if f is not None), None)
    assert frames is not None and source.identity_note == ""


# --------------------------------------------------------------------------- Generationswechsel

def test_generation_change_during_identification_gives_no_frames_and_no_confirmation() -> None:
    rig = FakeRig()
    identify = Identify(result(ASSIGN), before=lambda n: rig.fail_devices(1) if n == 1 else None)
    source = make(rig, identify)
    assert source.frames() is None
    assert not rig.identity_valid(1)
    frames = source.frames()           # neue Prüfung mit der neuen Generation
    assert frames is not None and rig.identity_valid(1)


def test_partial_confirmation_gives_no_frames_until_all_devices_are_confirmed() -> None:
    rig = FakeRig()
    identify = Identify(result(ASSIGN), before=lambda n: rig.fail_devices(2) if n == 1 else None)
    source = make(rig, identify)
    assert source.frames() is None
    assert rig.identity_valid(0) and rig.identity_valid(1) and not rig.identity_valid(2)  # Teilbestätigung
    assert source.frames() is not None and all(rig.identity_valid(d) for d in DEVICES)


def test_reassignment_after_outage_uses_the_new_assignment() -> None:
    rig = FakeRig()
    identify = Identify(result(ASSIGN), result(PERMUTED))
    source = make(rig, identify)
    first = source.frames()
    assert first is not None and {c: value_of(i) for c, i in first.items()} == ASSIGN
    rig.down = True
    assert source.frames() is None
    rig.fail_devices(*DEVICES)         # Geräte neu geöffnet, jetzt anders durchnummeriert
    rig.down = False
    seen = [source.frames() for _ in range(4)]
    frames = next((f for f in seen if f is not None), None)
    assert frames is not None, "nach dem Ausfall kommen nie wieder Bilder"
    assert {c: value_of(i) for c, i in frames.items()} == PERMUTED


def test_short_outage_is_reported_as_none_before_frames_return() -> None:
    """Punkt 3: Nach Generationswechsel gibt `frames()` mindestens einmal `None`, auch wenn alles in derselben
    Warteschleife wieder gelingt (Lesefehler, neue Generation, Identifikation erfolgreich, frische Bilder)."""
    rig = FakeRig()
    source = make(rig, Identify(result(ASSIGN)))
    assert source.frames() is not None
    rig.fail_devices(1)                # Lesefehler zwischen zwei Aufrufen; Bilder sind gleich wieder da
    outcomes = [source.frames() for _ in range(3)]
    assert outcomes[0] is None, "kurzer Ausfall blieb dem Worker verborgen"
    assert any(o is not None for o in outcomes[1:]), "Bilder kommen danach wieder"


def test_short_outage_hidden_inside_one_wait_loop_still_gives_none() -> None:
    rig = FakeRig()
    identify = Identify(result(ASSIGN))
    source = make(rig, identify)
    assert source.frames() is not None
    reads = {"n": 0}
    original = rig.frames

    def flaky():
        reads["n"] += 1
        if reads["n"] == 1:
            rig.fail_devices(0)        # Generationswechsel mitten in der Warteschleife
            return None
        return original()

    rig.frames = flaky
    assert source.frames() is None


# --------------------------------------------------------------------------- Zeitstempel

def test_unchanged_timestamps_give_no_second_frameset() -> None:
    rig = FakeRig()
    rig.auto_stamp = False
    source = make(rig, Identify(result(ASSIGN)))
    assert source.frames() is not None
    assert source.frames() is None     # derselbe Satz wird nicht erneut geliefert
    rig._stamp += 1.0
    assert source.frames() is not None


# --------------------------------------------------------------------------- Stop

def test_stop_ends_waiting_frames_call_quickly() -> None:
    rig = FakeRig()
    rig.down = True
    source = IdentifiedRigSource(DEVICES, REFS, rig=rig, identify_fn=Identify(result(ASSIGN)),
                                 frame_wait_s=30.0, identify_interval_s=0.0)
    box: dict = {}
    thread = threading.Thread(target=lambda: box.setdefault("r", source.frames()), daemon=True)
    thread.start()
    assert rig.read_entered.wait(5)
    started = time.monotonic()
    source.stop()
    thread.join(3)
    assert not thread.is_alive() and box["r"] is None and time.monotonic() - started < 3
    assert rig.stopped
    assert source.frames() is None     # nach stop nie wieder Bilder


def test_stop_during_identification_returns_none_without_frames() -> None:
    rig = FakeRig()
    entered, release = threading.Event(), threading.Event()

    def slow(n: int) -> None:
        entered.set()
        release.wait(10)

    source = IdentifiedRigSource(DEVICES, REFS, rig=rig, identify_fn=Identify(result(ASSIGN), before=slow),
                                 frame_wait_s=30.0, identify_interval_s=0.0)
    box: dict = {}

    def run() -> None:
        try:
            box["r"] = source.frames()
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert entered.wait(5)
    source.stop()
    release.set()
    thread.join(3)
    assert not thread.is_alive() and "error" not in box and box["r"] is None


def test_stop_during_blocked_rig_read_does_not_hang() -> None:
    rig = FakeRig()
    rig.block_read.clear()             # Lesen hängt, bis das Rig gestoppt wird
    source = IdentifiedRigSource(DEVICES, REFS, rig=rig, identify_fn=Identify(result(ASSIGN)),
                                 frame_wait_s=30.0, identify_interval_s=0.0)
    box: dict = {}
    thread = threading.Thread(target=lambda: box.setdefault("r", source.frames()), daemon=True)
    thread.start()
    assert rig.read_entered.wait(5)
    stopper = threading.Thread(target=source.stop, daemon=True)
    stopper.start()
    stopper.join(3)
    thread.join(3)
    assert not stopper.is_alive() and not thread.is_alive() and box["r"] is None
