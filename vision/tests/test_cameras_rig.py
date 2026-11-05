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
from localdarts_vision.cameras.health import FrameHealth, FrameStatus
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


def raise_from(read_no: int, error: Exception) -> Callable[[int], None]:
    def on_read(n: int) -> None:
        if n >= read_no:
            raise error

    return on_read


class FreezingCapture(FakeCapture):
    """Gültiges, offenes Handle, das ab `freeze_from` immer dasselbe Bild liefert (EVT-15)."""

    def __init__(self, freeze_from: int, **kwargs) -> None:
        super().__init__(**kwargs)
        self.freeze_from = freeze_from
        self.frozen: np.ndarray | None = None

    def read(self) -> tuple[bool, np.ndarray | None]:
        ok, image = super().read()
        if ok and self.reads > self.freeze_from:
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
    handles = {0: capture(), 1: capture(on_read=block_from(5, gate)), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles),
                     health_factory=health_with(stale_after_s=0.2))

    rig.start()
    wait_until(lambda: handles[1].reads >= 6)
    reads_0, reads_2 = handles[0].reads, handles[2].reads

    wait_until(lambda: handles[0].reads >= reads_0 + 20 and handles[2].reads >= reads_2 + 20)
    wait_until(lambda: status_of(rig, 1) == "NICHT_FRISCH"
               and status_of(rig, 0) == "FRISCH" and status_of(rig, 2) == "FRISCH")
    assert rig.all_fresh() is False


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
    """EVT-15: Kamera 2 liefert weiter formal gültige Bilder, 1 und 3 sind aktuell."""
    handles = {0: capture(), 1: FreezingCapture(5, frame_size=FRAME_SIZE,
                                                read_delay_s=READ_DELAY_S), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles),
                     health_factory=health_with(stale_after_s=5.0, freeze_after_frames=5))

    rig.start()

    wait_until(lambda: status_of(rig, 1) == "NICHT_FRISCH"
               and status_of(rig, 0) == "FRISCH" and status_of(rig, 2) == "FRISCH")
    assert handles[1].isOpened()
    assert rig.all_fresh() is False


# --- Ausfall ------------------------------------------------------------------------------------


def test_all_fresh_turns_false_when_one_device_fails(rigs: Rigs) -> None:
    handles = {0: capture(), 1: capture(fail_from=8), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles))

    rig.start()
    wait_until(lambda: handles[1].reads >= 9)

    wait_until(lambda: status_of(rig, 1) == "AUSGEFALLEN")
    assert rig.all_fresh() is False
    assert rig.snapshot()[1]["failures"] >= 1
    assert status_of(rig, 0) == "FRISCH"
    assert status_of(rig, 2) == "FRISCH"


def test_failed_device_gets_no_new_timestamp(rigs: Rigs) -> None:
    """Ausfälle werden nie durch alte Bilder mit neuer Zeit ersetzt."""
    handles = {0: capture(fail_from=4)}
    rig = rigs.build([0], opener(handles))

    rig.start()
    wait_until(lambda: handles[0].reads >= 5 and status_of(rig, 0) == "AUSGEFALLEN")
    before = rig.latest(0)
    time.sleep(0.05)

    after = rig.latest(0)
    assert (before is None) == (after is None)
    if before is not None:
        assert after[1] == before[1]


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
    handles = {0: capture(), 1: capture(on_read=raise_from(3, error)), 2: capture()}
    rig = rigs.build([0, 1, 2], opener(handles),
                     health_factory=health_with(stale_after_s=0.2))

    rig.start()
    wait_until(lambda: handles[1].reads >= 4)
    reads_0 = handles[0].reads
    wait_until(lambda: handles[0].reads >= reads_0 + 10)
    wait_until(lambda: status_of(rig, 1) != "FRISCH" and status_of(rig, 0) == "FRISCH")
    assert rig.all_fresh() is False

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
