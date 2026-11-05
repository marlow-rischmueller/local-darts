"""PK-03: Paralleler Kamerabetrieb mit gefälschten Handles (CAM-001, CAM-005, CAM-007, EVT-15)."""

from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Callable, Iterator

import cv2
import numpy as np
import pytest

from fake_camera import FakeCapture, read_no_of, wait_until
from localdarts_vision.cameras.health import FrameHealth, FrameStatus, Observation
from localdarts_vision.cameras.rig import CameraRig, open_dshow

FRAME_SIZE = (160, 120)
READ_DELAY_S = 0.002
GATE_TIMEOUT_S = 15.0  # Nur Sicherung, falls ein Test seine Sperre nicht mehr öffnet.
STOP_BOUND_S = 8.0


@pytest.fixture(autouse=True)
def no_real_camera(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("Tests dürfen keine echte Kamera öffnen")

    monkeypatch.setattr(cv2, "VideoCapture", forbidden)


def status_name(value: object) -> str:
    """Ob `snapshot` das Enum oder dessen Text führt, ist nicht festgelegt."""
    if isinstance(value, FrameStatus):
        return value.name
    return str(value).rsplit(".", 1)[-1].upper()


def capture(**kwargs) -> FakeCapture:
    kwargs.setdefault("frame_size", FRAME_SIZE)
    kwargs.setdefault("read_delay_s", READ_DELAY_S)
    return FakeCapture(**kwargs)


def healthy(devices: tuple[int, ...] = (0, 1, 2)) -> dict[int, FakeCapture]:
    return {device: capture() for device in devices}


def opener(handles: dict[int, FakeCapture]) -> Callable[[int], FakeCapture]:
    return lambda device: handles[device]


def health_with(**kwargs) -> Callable[..., FrameHealth]:
    return lambda *args, **more: FrameHealth(**kwargs)


def block_from(read_no: int, gate: threading.Event) -> Callable[[int], None]:
    def on_read(n: int) -> None:
        if n >= read_no:
            gate.wait(GATE_TIMEOUT_S)

    return on_read


class SwitchCapture(FakeCapture):
    """Gültiges, offenes Handle, das sich normal verhält, bis der Test einen Schalter setzt.

    Ersetzt `FreezingCapture(freeze_from=…)`: Ein Zählerwert sagt nichts darüber, ob das Rig
    zuvor schon Normalbetrieb gesehen hat. Mit Schaltern bestimmt der Test den Zeitpunkt.

    - `freeze`: liefert ab dann immer dasselbe Bild (EVT-15).
    - `fail`: `read()` liefert (False, None); wieder löschen = Gerät kehrt zurück.
    - `raise_error`: `read()` wirft `error`.
    - `block`: `read()` hängt, bis `gate` gesetzt wird; `blocked` meldet das Erreichen.
    """

    def __init__(self, gate: threading.Event | None = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.freeze = threading.Event()
        self.fail = threading.Event()
        self.raise_error = threading.Event()
        self.block = threading.Event()
        self.blocked = threading.Event()
        self.gate = gate if gate is not None else threading.Event()
        self.error: Exception = RuntimeError("Lesefehler")
        self.frozen: np.ndarray | None = None

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self.block.is_set():
            self.blocked.set()
            self.gate.wait(GATE_TIMEOUT_S)
        ok, image = super().read()
        if self.raise_error.is_set():
            raise self.error
        if self.fail.is_set():
            return False, None
        if ok and self.freeze.is_set():
            if self.frozen is None:
                self.frozen = image
            return True, self.frozen.copy()
        return ok, image


class ReleaseFailingCapture(FakeCapture):
    def release(self) -> None:
        super().release()
        raise cv2.error("simulierter Fehler in release()")


class Rigs:
    """Baut Rigs für einen Test und räumt sie auch nach Fehlschlägen vollständig auf."""

    def __init__(self) -> None:
        self.threads_before = set(threading.enumerate())
        self.rigs: list[CameraRig] = []
        self.gates: list[threading.Event] = []

    def build(self, devices, open_camera, **kwargs) -> CameraRig:
        rig = CameraRig(devices, open_camera, **kwargs)
        self.rigs.append(rig)
        return rig

    def gate(self) -> threading.Event:
        event = threading.Event()
        self.gates.append(event)
        return event

    def new_threads(self) -> list[threading.Thread]:
        return [t for t in threading.enumerate()
                if t not in self.threads_before and t.is_alive()]

    def close(self) -> None:
        for gate in self.gates:
            gate.set()
        for rig in self.rigs:
            with contextlib.suppress(Exception):
                rig.stop()


@pytest.fixture
def rigs() -> Iterator[Rigs]:
    helper = Rigs()
    yield helper
    helper.close()


def wait_for_frames(rig: CameraRig, devices=(0, 1, 2)) -> None:
    wait_until(lambda: all(rig.latest(device) is not None for device in devices))


def status_of(rig: CameraRig, device: int) -> str:
    return status_name(rig.snapshot()[device]["status"])


# --- Normalbetrieb ------------------------------------------------------------------------------


def test_all_devices_deliver_and_are_fresh(rigs: Rigs) -> None:
    handles = healthy()
    rig = rigs.build([0, 1, 2], opener(handles))

    rig.start()

    wait_until(rig.all_fresh)
    wait_for_frames(rig)
    for device in (0, 1, 2):
        image, timestamp = rig.latest(device)
        assert isinstance(image, np.ndarray)
        assert image.shape == (FRAME_SIZE[1], FRAME_SIZE[0], 3)
        assert isinstance(timestamp, float)


def test_each_device_is_read_by_its_own_thread(rigs: Rigs) -> None:
    main = threading.get_ident()
    readers: dict[int, set[int]] = {0: set(), 1: set(), 2: set()}

    def note_reader(device: int) -> Callable[[int], None]:
        def on_read(n: int) -> None:
            if threading.get_ident() != main:  # Ein Probebild beim Start zählt hier nicht.
                readers[device].add(threading.get_ident())

        return on_read

    handles = {device: capture(on_read=note_reader(device)) for device in readers}
    rig = rigs.build([0, 1, 2], opener(handles))

    rig.start()
    wait_until(lambda: all(readers.values()))

    assert not (readers[0] & readers[1] or readers[0] & readers[2] or readers[1] & readers[2])


def test_opens_exactly_the_given_devices(rigs: Rigs) -> None:
    handles = healthy((4, 9))
    opened: list[int] = []

    def open_camera(device: int) -> FakeCapture:
        opened.append(device)
        return handles[device]

    rig = rigs.build([4, 9], open_camera)
    rig.start()
    wait_for_frames(rig, (4, 9))

    assert sorted(opened) == [4, 9]
    assert sorted(rig.snapshot()) == [4, 9]


def test_latest_is_none_before_start(rigs: Rigs) -> None:
    rig = rigs.build([0], opener(healthy((0,))))

    assert rig.latest(0) is None
    assert rig.all_fresh() is False


def test_latest_keeps_only_newest_frame(rigs: Rigs) -> None:
    handles = healthy((0,))
    rig = rigs.build([0], opener(handles))

    rig.start()
    wait_until(lambda: handles[0].reads >= 40)
    reads_seen = handles[0].reads

    assert read_no_of(rig.latest(0)[0]) >= reads_seen - 5


def test_timestamps_rise_and_are_comparable_across_devices(rigs: Rigs) -> None:
    rig = rigs.build([0, 1], opener(healthy((0, 1))))

    rig.start()
    wait_for_frames(rig, (0, 1))
    first = rig.latest(0)[1]
    wait_until(lambda: rig.latest(0)[1] > first)

    assert abs(rig.latest(0)[1] - rig.latest(1)[1]) < 1.0


def test_snapshot_has_health_fields_per_device(rigs: Rigs) -> None:
    rig = rigs.build([0, 2], opener(healthy((0, 2))))

    rig.start()
    wait_until(rig.all_fresh)

    snapshot = rig.snapshot()
    assert sorted(snapshot) == [0, 2]
    for entry in snapshot.values():
        assert {"frames", "failures", "repeats", "fps", "last_age_s", "status"} <= set(entry)
        assert entry["frames"] >= 1


def test_custom_health_factory_is_used_per_device(rigs: Rigs) -> None:
    created: list[FrameHealth] = []

    def factory(*args, **kwargs) -> FrameHealth:
        created.append(FrameHealth())
        return created[-1]

    rig = rigs.build([0, 1, 2], opener(healthy()), health_factory=factory)
    rig.start()
    wait_for_frames(rig)

    assert len(created) == 3
    assert len({id(item) for item in created}) == 3


# --- Stockendes Gerät ---------------------------------------------------------------------------


def test_stalling_device_does_not_stop_the_others(rigs: Rigs) -> None:
    gate = rigs.gate()
    handles = {0: capture(), 1: SwitchCapture(gate, frame_size=FRAME_SIZE,
                                              read_delay_s=READ_DELAY_S), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles),
                     health_factory=health_with(stale_after_s=0.2))

    rig.start()
    wait_until(rig.all_fresh)  # Verschärft: erst Normalbetrieb aller Geräte, dann Stillstand.
    handles[1].block.set()
    wait_until(handles[1].blocked.is_set)
    reads_0, reads_2 = handles[0].reads, handles[2].reads

    wait_until(lambda: handles[0].reads >= reads_0 + 20 and handles[2].reads >= reads_2 + 20)
    wait_until(lambda: status_of(rig, 1) == "NICHT_FRISCH"
               and status_of(rig, 0) == "FRISCH" and status_of(rig, 2) == "FRISCH")
    assert rig.all_fresh() is False
    assert rig.latest(1) is None  # Verschärft: kein altes Bild eines stehenden Geräts.
    assert rig.latest(0) is not None and rig.latest(2) is not None


def test_device_stalling_from_first_read_does_not_block_start(rigs: Rigs) -> None:
    gate = rigs.gate()
    handles = {0: capture(), 1: capture(on_read=block_from(0, gate)), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles))

    starter = threading.Thread(target=rig.start, daemon=True)
    starter.start()
    starter.join(timeout=STOP_BOUND_S)

    assert not starter.is_alive()
    wait_for_frames(rig, (0, 2))
    assert rig.latest(1) is None
    assert rig.all_fresh() is False


def test_frozen_device_with_open_handle_blocks_all_fresh(rigs: Rigs) -> None:
    """EVT-15: Kamera 2 liefert weiter formal gültige Bilder, 1 und 3 sind aktuell.

    Deterministisch: Zuerst wird Normalbetrieb aller drei Geräte nachgewiesen, dann friert
    Gerät 1 auf Kommando ein, und es werden tatsächlich beobachtete Wiederholungen abgewartet."""
    frozen_camera = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    handles = {0: capture(), 1: frozen_camera, 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles),
                     health_factory=health_with(stale_after_s=5.0, freeze_after_frames=5))

    rig.start()
    wait_until(rig.all_fresh)
    assert [status_of(rig, device) for device in (0, 1, 2)] == ["FRISCH"] * 3
    assert rig.snapshot()[1]["repeats"] == 0

    frozen_camera.freeze.set()

    wait_until(lambda: rig.snapshot()[1]["repeats"] >= 6)
    wait_until(lambda: status_of(rig, 1) == "NICHT_FRISCH"
               and status_of(rig, 0) == "FRISCH" and status_of(rig, 2) == "FRISCH")
    assert handles[1].isOpened()
    assert rig.all_fresh() is False
    assert rig.latest(1) is None
    assert rig.latest(0) is not None and rig.latest(2) is not None


# --- Ausfall ------------------------------------------------------------------------------------


def test_all_fresh_turns_false_when_one_device_fails(rigs: Rigs) -> None:
    failing = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    handles = {0: capture(), 1: failing, 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles))

    rig.start()
    wait_until(rig.all_fresh)  # Verschärft: erst Normalbetrieb, dann Ausfall auf Kommando.
    failing.fail.set()

    wait_until(lambda: status_of(rig, 1) == "AUSGEFALLEN")
    assert rig.all_fresh() is False
    assert rig.snapshot()[1]["failures"] >= 1
    assert status_of(rig, 0) == "FRISCH"
    assert status_of(rig, 2) == "FRISCH"


def test_failed_device_gets_no_new_timestamp(rigs: Rigs) -> None:
    """Ausfälle werden nie durch alte Bilder mit neuer Zeit ersetzt."""
    failing = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    rig = rigs.build([0], opener({0: failing}))

    rig.start()
    wait_until(lambda: rig.latest(0) is not None)
    failing.fail.set()
    wait_until(lambda: status_of(rig, 0) == "AUSGEFALLEN")
    before = rig.latest(0)
    time.sleep(0.05)

    # Verschärft: Vorher durfte nach dem Ausfall das alte Bild weiter geliefert werden.
    assert before is None
    assert rig.latest(0) is None


def test_device_without_any_frame_has_no_latest(rigs: Rigs) -> None:
    handles = {0: capture(fail_from=0)}
    rig = rigs.build([0], opener(handles))

    rig.start()
    wait_until(lambda: handles[0].reads >= 1 and status_of(rig, 0) == "AUSGEFALLEN")

    assert rig.latest(0) is None
    assert rig.all_fresh() is False


@pytest.mark.parametrize("error", [RuntimeError("Lesefehler"), cv2.error("Lesefehler")],
                         ids=["runtime", "cv2"])
def test_exception_in_read_affects_only_that_device_and_releases_all(
        rigs: Rigs, error: Exception) -> None:
    raising = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    raising.error = error
    handles = {0: capture(), 1: raising, 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles),
                     health_factory=health_with(stale_after_s=0.2))

    rig.start()
    wait_until(rig.all_fresh)  # Verschärft: erst Normalbetrieb, dann Fehler auf Kommando.
    raising.raise_error.set()
    wait_until(lambda: handles[1].release_calls == 1)
    reads_0 = handles[0].reads
    wait_until(lambda: handles[0].reads >= reads_0 + 10)
    wait_until(lambda: status_of(rig, 1) != "FRISCH" and status_of(rig, 0) == "FRISCH")
    assert rig.all_fresh() is False
    assert rig.latest(1) is None

    rig.stop()

    assert [handles[d].release_calls for d in (0, 1, 2)] == [1, 1, 1]


def test_exception_on_open_lets_other_devices_run(rigs: Rigs) -> None:
    handles = {0: capture(), 2: capture()}

    def open_camera(device: int) -> FakeCapture:
        if device == 1:
            raise cv2.error("simulierter Fehler beim Öffnen")
        return handles[device]

    rig = rigs.build([0, 1, 2], open_camera)
    rig.start()

    wait_for_frames(rig, (0, 2))
    assert rig.latest(1) is None
    assert rig.all_fresh() is False
    assert status_of(rig, 1) != "FRISCH"

    rig.stop()

    assert [handles[d].release_calls for d in (0, 2)] == [1, 1]


def test_unopened_handle_counts_as_failure_and_is_released(rigs: Rigs) -> None:
    handles = {0: capture(), 1: capture(opened=False), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles))

    rig.start()
    wait_for_frames(rig, (0, 2))

    assert rig.latest(1) is None
    assert rig.all_fresh() is False
    rig.stop()
    assert handles[1].release_calls == 1


# --- Null Kameras (CAM-007) ---------------------------------------------------------------------


def test_zero_devices_start_and_stop_without_error(rigs: Rigs) -> None:
    rig = rigs.build([], opener({}))

    rig.start()

    assert rig.snapshot() == {}
    assert rig.all_fresh() is False  # „alle frisch“ darf bei null Kameras nicht leer wahr werden.
    assert rig.latest(0) is None
    rig.stop()


def test_no_device_can_be_opened_starts_without_error(rigs: Rigs) -> None:
    def open_camera(device: int) -> FakeCapture:
        raise cv2.error("keine Kamera angeschlossen")

    rig = rigs.build([0, 1, 2], open_camera)

    rig.start()

    assert sorted(rig.snapshot()) == [0, 1, 2]
    assert all(status_of(rig, device) != "FRISCH" for device in (0, 1, 2))
    assert rig.all_fresh() is False
    rig.stop()
    assert rigs.new_threads() == []


# --- Stoppen ------------------------------------------------------------------------------------


def test_stop_releases_all_handles_once_and_ends_threads(rigs: Rigs) -> None:
    handles = healthy()
    rig = rigs.build([0, 1, 2], opener(handles))
    rig.start()
    wait_for_frames(rig)

    rig.stop()

    assert rigs.new_threads() == []
    assert [handle.release_calls for handle in handles.values()] == [1, 1, 1]
    assert [handle.reads_after_release for handle in handles.values()] == [0, 0, 0]


def test_stop_is_idempotent(rigs: Rigs) -> None:
    handles = healthy()
    rig = rigs.build([0, 1, 2], opener(handles))
    rig.start()
    wait_for_frames(rig)

    rig.stop()
    rig.stop()
    rig.stop()

    assert [handle.release_calls for handle in handles.values()] == [1, 1, 1]
    assert rigs.new_threads() == []


def test_stop_without_start_is_harmless(rigs: Rigs) -> None:
    handles = healthy()
    rig = rigs.build([0, 1, 2], opener(handles))

    rig.stop()
    rig.stop()

    assert rigs.new_threads() == []


def test_not_fresh_after_stop(rigs: Rigs) -> None:
    rig = rigs.build([0, 1, 2], opener(healthy()))
    rig.start()
    wait_until(rig.all_fresh)

    rig.stop()

    assert rig.all_fresh() is False
    assert rig.frames() is None
    assert all(rig.latest(device) is None for device in (0, 1, 2))  # Verschärft


def test_failing_release_does_not_keep_other_handles_open(rigs: Rigs) -> None:
    handles = {0: ReleaseFailingCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S),
               1: capture(), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles))
    rig.start()
    wait_for_frames(rig)

    with contextlib.suppress(Exception):
        rig.stop()

    assert [handles[d].release_calls for d in (0, 1, 2)] == [1, 1, 1]
    assert rigs.new_threads() == []


def test_stop_returns_and_releases_with_read_stuck_in_driver(rigs: Rigs) -> None:
    """Ein hängendes `read()` darf `stop()` nicht endlos halten. Das Handle wird nie während
    eines laufenden `read()` freigegeben, sondern erst, sobald es zurückkehrt (wie `LiveSource`)."""
    gate = rigs.gate()
    handles = {0: capture(), 1: capture(on_read=block_from(3, gate))}
    rig = rigs.build([0, 1], opener(handles))
    rig.start()
    wait_until(lambda: handles[1].reads >= 4)

    stopper = threading.Thread(target=rig.stop, daemon=True)
    stopper.start()
    stopper.join(timeout=STOP_BOUND_S)
    returned = not stopper.is_alive()
    released_during_read = handles[1].release_calls
    gate.set()

    assert returned
    assert released_during_read == 0
    wait_until(lambda: handles[1].release_calls == 1 and rigs.new_threads() == [])
    assert handles[1].reads_after_release == 0
    assert handles[0].release_calls == 1


def test_stop_of_healthy_rig_is_quick(rigs: Rigs) -> None:
    rig = rigs.build([0, 1, 2], opener(healthy()))
    rig.start()
    wait_for_frames(rig)

    begin = time.monotonic()
    rig.stop()

    assert time.monotonic() - begin < 2.0


# --- open_dshow ---------------------------------------------------------------------------------


def test_open_dshow_requests_contract_parameters_without_real_camera(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """MJPG 1280×720 30 fps über DirectShow. FourCC-Rücksetzung wie am realen Gerät simuliert."""
    yuy2 = float(cv2.VideoWriter_fourcc(*"YUY2"))
    mjpg = float(cv2.VideoWriter_fourcc(*"MJPG"))
    created: list[tuple[FakeCapture, tuple]] = []

    def fake_video_capture(*args) -> FakeCapture:
        handle = FakeCapture(frame_size=(1280, 720), size_resets_fourcc=yuy2)
        created.append((handle, args))
        return handle

    monkeypatch.setattr(cv2, "VideoCapture", fake_video_capture)

    # Index, den kein angeschlossenes Gerät hat: Auch ein Fehler im Test öffnet keine Kamera.
    returned = open_dshow(97)

    assert len(created) == 1
    handle, args = created[0]
    assert returned is not None
    assert args[:2] == (97, cv2.CAP_DSHOW)
    requested = dict(handle.set_calls)
    if len(args) > 2:  # OpenCV erlaubt Parameter direkt beim Öffnen.
        values = list(args[2])
        requested.update(zip(values[::2], values[1::2], strict=True))
    else:
        assert handle.get(cv2.CAP_PROP_FOURCC) == mjpg
    assert float(requested[cv2.CAP_PROP_FOURCC]) == mjpg
    assert float(requested[cv2.CAP_PROP_FRAME_WIDTH]) == 1280.0
    assert float(requested[cv2.CAP_PROP_FRAME_HEIGHT]) == 720.0
    assert float(requested[cv2.CAP_PROP_FPS]) == 30.0


# --- Inhaltsfrische im Rig (Review 1, Befund 2) -------------------------------------------------


def test_repeated_identical_frames_never_renew_the_timestamp(rigs: Rigs) -> None:
    """Das Handle liefert weiter pünktlich, aber dasselbe Bild: Zeit und Frische bleiben alt.

    Die Freeze-Zählung ist ausgeschaltet; allein das Alter des Inhalts muss entscheiden."""
    camera = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    rig = rigs.build([0], opener({0: camera}),
                     health_factory=health_with(stale_after_s=0.3, freeze_after_frames=10**9))
    rig.start()
    wait_until(lambda: rig.latest(0) is not None)

    camera.freeze.set()
    wait_until(lambda: rig.snapshot()[0]["repeats"] >= 3)
    reads_before = camera.reads
    wait_until(lambda: rig.latest(0) is None)

    wait_until(lambda: camera.reads >= reads_before + 50)
    entry = rig.snapshot()[0]
    assert rig.latest(0) is None
    assert rig.all_fresh() is False
    assert entry["last_age_s"] > 0.3
    assert entry["received_age_s"] < entry["last_age_s"]


# --- Gemeinsame Veröffentlichung (Review 1, Befund 3) -------------------------------------------


class PausingHealth(FrameHealth):
    """Hält `observe_detailed` an, NACHDEM der Status FRISCH berechnet wurde."""

    def __init__(self) -> None:
        super().__init__()
        self.entered = threading.Event()
        self.proceed = threading.Event()

    def observe_detailed(self, frame) -> Observation:
        observation = super().observe_detailed(frame)
        if observation.status is FrameStatus.FRISCH and not self.entered.is_set():
            self.entered.set()
            self.proceed.wait(GATE_TIMEOUT_S)
        return observation


def test_status_is_never_published_before_the_image(rigs: Rigs) -> None:
    """Gegenfall: Steht der Status auf FRISCH, aber das Bild fehlt noch, darf `all_fresh()`
    nicht wahr sein, während `latest()` leer ist (vorher deterministisch reproduzierbar)."""
    health = PausingHealth()
    rig = rigs.build([0], opener(healthy((0,))), health_factory=lambda: health)
    rigs.gates.append(health.proceed)
    rig.start()
    assert health.entered.wait(STOP_BOUND_S)
    seen: list[tuple[bool, object]] = []

    def ask() -> None:
        seen.append((rig.all_fresh(), rig.latest(0)))

    asker = threading.Thread(target=ask, daemon=True)
    asker.start()
    asker.join(0.3)
    health.proceed.set()
    asker.join(STOP_BOUND_S)

    assert not asker.is_alive()
    fresh, latest = seen[0]
    assert not fresh or latest is not None


def test_fresh_set_is_consistent_with_latest(rigs: Rigs) -> None:
    rig = rigs.build([0, 1, 2], opener(healthy()))
    rig.start()
    wait_until(rig.all_fresh)

    frames = rig.frames()

    assert frames is not None and sorted(frames) == [0, 1, 2]
    for device, (image, stamp) in frames.items():
        assert isinstance(image, np.ndarray) and isinstance(stamp, float)
        assert rig.latest(device) is not None


def test_frames_is_none_if_any_device_is_not_fresh(rigs: Rigs) -> None:
    handles = {0: capture(), 1: capture(opened=False), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles))
    rig.start()
    wait_for_frames(rig, (0, 2))

    assert rig.frames() is None
    assert rig.all_fresh() is False


def test_frames_is_none_before_start_and_without_devices(rigs: Rigs) -> None:
    assert rigs.build([0], opener(healthy((0,)))).frames() is None
    assert rigs.build([], opener({})).frames() is None


def test_all_fresh_true_always_means_latest_delivers_for_every_device(rigs: Rigs) -> None:
    rig = rigs.build([0, 1, 2], opener(healthy()),
                     health_factory=health_with(stale_after_s=5.0))
    rig.start()
    violations = 0
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        frames = rig.frames()
        if rig.all_fresh() and any(rig.latest(device) is None for device in (0, 1, 2)):
            violations += 1
        assert frames is None or sorted(frames) == [0, 1, 2]

    assert violations == 0


# --- Generation und Identität (Review 1, Befund 4; CAM-006, EVT-16) -----------------------------


def test_ready_is_false_until_identity_is_confirmed(rigs: Rigs) -> None:
    rig = rigs.build([0, 1, 2], opener(healthy()))
    rig.start()
    wait_until(rig.all_fresh)

    assert rig.ready() is False
    assert [rig.identity_valid(device) for device in (0, 1, 2)] == [False] * 3
    assert all(rig.snapshot()[device]["identity_valid"] is False for device in (0, 1, 2))
    for device in (0, 1, 2):
        assert rig.confirm_identity(device, rig.generation(device)) is True

    assert rig.ready() is True
    assert all(rig.snapshot()[device]["identity_valid"] is True for device in (0, 1, 2))


def test_ready_needs_every_device_confirmed(rigs: Rigs) -> None:
    rig = rigs.build([0, 1, 2], opener(healthy()))
    rig.start()
    wait_until(rig.all_fresh)
    rig.confirm_identity(0, rig.generation(0))
    rig.confirm_identity(1, rig.generation(1))

    assert rig.ready() is False


def test_returning_device_is_not_ready_without_new_identification(rigs: Rigs) -> None:
    """Gegenfall aus dem Review: Bild → Lesefehler → neues Bild darf ohne `identify` nicht
    wieder gelten, auch wenn `all_fresh()` wieder wahr ist."""
    flaky = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    rig = rigs.build([0, 1, 2], opener({0: capture(), 1: flaky, 2: capture()}))
    rig.start()
    wait_until(rig.all_fresh)
    old_generation = rig.generation(1)
    for device in (0, 1, 2):
        assert rig.confirm_identity(device, rig.generation(device))
    assert rig.ready() is True

    flaky.fail.set()
    wait_until(lambda: status_of(rig, 1) == "AUSGEFALLEN")
    flaky.fail.clear()
    wait_until(rig.all_fresh)

    assert rig.all_fresh() is True
    assert rig.generation(1) > old_generation
    assert rig.identity_valid(1) is False
    assert rig.ready() is False
    assert rig.snapshot()[1]["identity_valid"] is False
    assert rig.snapshot()[1]["generation"] == rig.generation(1)
    assert rig.identity_valid(0) and rig.identity_valid(2)  # Unbeteiligte Geräte bleiben gültig.


def test_confirming_an_old_generation_is_refused(rigs: Rigs) -> None:
    flaky = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    rig = rigs.build([0], opener({0: flaky}))
    rig.start()
    wait_until(rig.all_fresh)
    stale_generation = rig.generation(0)
    flaky.fail.set()
    wait_until(lambda: rig.generation(0) > stale_generation)
    flaky.fail.clear()
    wait_until(rig.all_fresh)

    assert rig.confirm_identity(0, stale_generation) is False
    assert rig.ready() is False
    assert rig.confirm_identity(0, rig.generation(0)) is True
    assert rig.ready() is True


def test_confirmation_is_lost_by_a_later_failure(rigs: Rigs) -> None:
    flaky = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    rig = rigs.build([0], opener({0: flaky}))
    rig.start()
    wait_until(rig.all_fresh)
    assert rig.confirm_identity(0, rig.generation(0))
    assert rig.ready() is True

    flaky.fail.set()
    wait_until(lambda: rig.identity_valid(0) is False)
    flaky.fail.clear()
    wait_until(rig.all_fresh)

    assert rig.ready() is False


def test_generation_rises_on_exception_and_on_failed_open(rigs: Rigs) -> None:
    raising = SwitchCapture(frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)

    def open_camera(device: int) -> FakeCapture:
        if device == 2:
            raise cv2.error("kein Gerät")
        return {0: capture(), 1: raising}[device]

    rig = rigs.build([0, 1, 2], open_camera)
    rig.start()
    wait_until(lambda: rig.generation(2) >= 1)
    wait_until(lambda: rig.latest(1) is not None)
    start_generation = rig.generation(1)
    raising.raise_error.set()

    wait_until(lambda: rig.generation(1) > start_generation)
    assert rig.generation(0) == 0
    assert rig.ready() is False


def test_confirm_and_validity_of_unknown_device(rigs: Rigs) -> None:
    rig = rigs.build([0], opener(healthy((0,))))

    assert rig.confirm_identity(5, 0) is False
    assert rig.identity_valid(5) is False
    assert rig.generation(5) is None


def test_ready_is_false_before_start_and_after_stop(rigs: Rigs) -> None:
    rig = rigs.build([0, 1], opener(healthy((0, 1))))
    assert rig.ready() is False
    rig.start()
    wait_until(rig.all_fresh)
    for device in (0, 1):
        rig.confirm_identity(device, rig.generation(device))
    assert rig.ready() is True

    rig.stop()

    assert rig.ready() is False


# --- Hängender Treiber (Review 1, Befund 6) -----------------------------------------------------


def test_blocked_read_is_reported_as_reader_stuck(rigs: Rigs) -> None:
    gate = rigs.gate()
    blocking = SwitchCapture(gate, frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    rig = rigs.build([0, 1], opener({0: capture(), 1: blocking}), stuck_after_s=0.2)
    rig.start()
    wait_until(rig.all_fresh)
    assert rig.snapshot()[1]["reader_stuck"] is False

    blocking.block.set()

    wait_until(lambda: rig.snapshot()[1]["reader_stuck"] is True)
    assert rig.snapshot()[0]["reader_stuck"] is False
    gate.set()
    wait_until(lambda: rig.snapshot()[1]["reader_stuck"] is False)


def test_stop_returns_boundedly_and_reports_stuck_reader(rigs: Rigs) -> None:
    gate = rigs.gate()
    blocking = SwitchCapture(gate, frame_size=FRAME_SIZE, read_delay_s=READ_DELAY_S)
    rig = rigs.build([0, 1], opener({0: capture(), 1: blocking}), stop_timeout_s=0.5)
    rig.start()
    wait_until(rig.all_fresh)
    blocking.block.set()
    wait_until(blocking.blocked.is_set)

    begin = time.monotonic()
    rig.stop()

    assert time.monotonic() - begin < 3.0
    assert rig.snapshot()[1]["reader_stuck"] is True
    assert rig.snapshot()[0]["reader_stuck"] is False
    assert blocking.release_calls == 0  # Nie während eines laufenden `read()`.
    gate.set()
    wait_until(lambda: blocking.release_calls == 1)
    assert blocking.reads_after_release == 0


# --- Öffnen (Review 1, Befund 7) ----------------------------------------------------------------


class OpenLog:
    """Fabrik, die Aufrufe, Gleichzeitigkeit und Startzeiten festhält; einzelne Geräte hängen."""

    def __init__(self, handles: dict[int, FakeCapture], hanging: dict[int, threading.Event],
                 delay_s: float = 0.0) -> None:
        self.handles = handles
        self.hanging = hanging
        self.delay_s = delay_s
        self.calls: list[int] = []
        self.started: dict[int, float] = {}
        self.entered: dict[int, threading.Event] = {d: threading.Event() for d in handles}
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    def __call__(self, device: int) -> FakeCapture:
        with self._lock:
            self.calls.append(device)
            self.started[device] = time.monotonic()
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        self.entered[device].set()
        try:
            time.sleep(self.delay_s)
            if device in self.hanging:
                self.hanging[device].wait(GATE_TIMEOUT_S)
            return self.handles[device]
        finally:
            with self._lock:
                self.active -= 1


def test_factory_is_never_called_in_parallel(rigs: Rigs) -> None:
    log = OpenLog(healthy(), {}, delay_s=0.03)
    rig = rigs.build([0, 1, 2], log)

    rig.start()
    wait_until(rig.all_fresh)

    assert log.calls == [0, 1, 2]
    assert log.max_active == 1


def test_hanging_open_marks_device_failed_and_opens_the_next(rigs: Rigs) -> None:
    gate = rigs.gate()
    handles = healthy()
    log = OpenLog(handles, {0: gate})
    rig = rigs.build([0, 1, 2], log, open_timeout_s=0.3)

    begin = time.monotonic()
    rig.start()
    assert time.monotonic() - begin < 1.0
    wait_for_frames(rig, (1, 2))

    assert status_of(rig, 0) == "AUSGEFALLEN"
    assert rig.snapshot()[0]["generation"] >= 1
    assert rig.snapshot()[0]["reader_stuck"] is True
    assert rig.snapshot()[1]["reader_stuck"] is False
    assert rig.latest(0) is None and rig.all_fresh() is False
    # Die nächste Öffnung beginnt erst nach der Zeitgrenze, nicht parallel zum Wartenden.
    assert log.started[1] - log.started[0] >= 0.25
    assert log.started[2] >= log.started[1]


def test_handle_returning_after_timeout_is_released_immediately(rigs: Rigs) -> None:
    gate = rigs.gate()
    handles = healthy()
    log = OpenLog(handles, {0: gate})
    rig = rigs.build([0, 1, 2], log, open_timeout_s=0.2)
    rig.start()
    wait_for_frames(rig, (1, 2))
    wait_until(lambda: status_of(rig, 0) == "AUSGEFALLEN")
    assert handles[0].release_calls == 0

    gate.set()

    wait_until(lambda: handles[0].release_calls == 1)
    assert handles[0].reads == 0
    assert status_of(rig, 0) == "AUSGEFALLEN"
    assert rig.latest(0) is None
    wait_until(lambda: rig.snapshot()[0]["reader_stuck"] is False)


def test_stop_during_open_is_safe_and_releases_a_late_handle(rigs: Rigs) -> None:
    gate = rigs.gate()
    handles = healthy()
    log = OpenLog(handles, {0: gate})
    rig = rigs.build([0, 1, 2], log)
    rig.start()
    assert log.entered[0].wait(STOP_BOUND_S)

    stopper = threading.Thread(target=rig.stop, daemon=True)
    stopper.start()
    stopper.join(STOP_BOUND_S)

    assert not stopper.is_alive()
    assert log.calls == [0]  # Nach dem Stopp wird kein weiteres Gerät geöffnet.
    gate.set()
    wait_until(lambda: handles[0].release_calls == 1)
    assert handles[0].reads == 0
    assert [handles[d].release_calls for d in (1, 2)] == [0, 0]
    wait_until(lambda: rigs.new_threads() == [])


def test_stop_right_after_start_never_leaks_a_handle(rigs: Rigs) -> None:
    for _ in range(20):
        handles = healthy()
        log = OpenLog(handles, {})
        rig = rigs.build([0, 1, 2], log)
        rig.start()
        rig.stop()
        opened = list(log.calls)
        wait_until(lambda: all(handles[d].release_calls == 1 for d in opened))
        assert all(handles[d].release_calls == 0 for d in handles if d not in opened)
        assert all(handles[d].reads_after_release == 0 for d in handles)


class _GatedLock:
    """Hält den Öffner-Thread an, bevor er das Rig-Lock zum ersten Mal erwirbt."""

    def __init__(self) -> None:
        self._inner = threading.Lock()
        self.reached = threading.Event()
        self.gate = threading.Event()
        self._armed = False

    def arm(self) -> None:
        self._armed = True

    def __enter__(self) -> None:
        if self._armed and threading.current_thread().name == "localdarts-rig-open":
            self._armed = False
            self.reached.set()
            self.gate.wait(GATE_TIMEOUT_S)
        self._inner.acquire()

    def __exit__(self, *exc: object) -> None:
        self._inner.release()


def test_factory_is_never_called_after_stop_returned(rigs: Rigs) -> None:
    handles = healthy()
    log = OpenLog(handles, {})
    rig = rigs.build([0, 1, 2], log)
    lock = _GatedLock()
    rig._lock = lock  # type: ignore[assignment]
    lock.arm()
    rig.start()
    assert lock.reached.wait(STOP_BOUND_S)

    rig.stop()
    assert rig.snapshot()[0]["reader_stuck"] is True  # lebender Öffner wird gemeldet
    lock.gate.set()
    wait_until(lambda: rigs.new_threads() == [])

    assert log.calls == []
    assert all(h.release_calls == 0 for h in handles.values())


def test_factory_is_never_called_by_helper_resumed_after_stop(rigs: Rigs) -> None:
    handles = healthy()
    log = OpenLog(handles, {})
    rig = rigs.build([0, 1, 2], log)
    entered, gate = threading.Event(), threading.Event()
    original = rig._open_helper

    def paused(reader, attempt) -> None:
        entered.set()
        gate.wait(GATE_TIMEOUT_S)
        original(reader, attempt)

    rig._open_helper = paused  # type: ignore[method-assign]
    rig.start()
    assert entered.wait(STOP_BOUND_S)

    rig.stop()
    gate.set()
    wait_until(lambda: rigs.new_threads() == [])

    assert log.calls == []
    assert all(h.release_calls == 0 for h in handles.values())
