"""LiveSource mit simulierten Kameras: Öffnen, Parameter, Fehler, Puffer, Beenden, Freigabe."""

import dataclasses
import signal
import threading

import cv2
import numpy as np
import pytest

from fake_camera import CountingClock, FakeCapture, FakeFactory, read_no_of, wait_until
from helpers import THREE_CAMS, fixed_wall_clock, read_json
from localdarts_vision.recording import (
    CameraSpec,
    FrameSource,
    LiveSource,
    LiveSourceError,
    ReplaySource,
    record,
    verify_session,
)
from localdarts_vision.recording.live import BACKENDS, decode_fourcc


def _live(captures, specs=None, **kwargs):
    factory = FakeFactory(captures)
    if specs is None:
        specs = [CameraSpec(f"cam_{chr(97 + n)}", device) for n, device in enumerate(captures)]
    kwargs.setdefault("read_retry_delay_s", 0)
    return LiveSource(specs, capture_factory=factory, **kwargs), factory


def _drain(source):
    frames = []
    while (frame := source.read()) is not None:
        frames.append(frame)
    return frames


# --- Konfiguration ------------------------------------------------------------------------

@pytest.mark.parametrize("kwargs", [
    {"camera_id": "Cam_A", "device": 0},                  # Großbuchstaben
    {"camera_id": "cam_a", "device": -1},                 # negativer Index
    {"camera_id": "cam_a", "device": "0"},                # Index als Text
    {"camera_id": "cam_a", "device": True},               # bool ist kein Index
    {"camera_id": "cam_a", "device": 0, "width": 1280},   # Breite ohne Höhe
    {"camera_id": "cam_a", "device": 0, "width": 0, "height": 720},
    {"camera_id": "cam_a", "device": 0, "fps": 0},
    {"camera_id": "cam_a", "device": 0, "fps": float("nan")},
    {"camera_id": "cam_a", "device": 0, "fourcc": "MJPEG"},
    {"camera_id": "cam_a", "device": 0, "fourcc": "MJäG"},
    {"camera_id": "cam_a", "device": 0, "backend": "directshow"},
])
def test_invalid_camera_spec_is_rejected(kwargs):
    with pytest.raises(ValueError):
        CameraSpec(**kwargs)


@pytest.mark.parametrize("specs, kwargs", [
    ([], {}),
    ([CameraSpec("cam_a", 0), CameraSpec("cam_a", 1)], {}),                 # doppelte ID
    ([CameraSpec("cam_a", 0), CameraSpec("cam_b", 0, backend="msmf")], {}),  # doppeltes Gerät
    ([CameraSpec("cam_a", 0)], {"frames_per_camera": 0}),
    ([CameraSpec("cam_a", 0)], {"duration_s": 0}),
    ([CameraSpec("cam_a", 0)], {"buffer_frames": 0}),
    ([CameraSpec("cam_a", 0)], {"buffer_frames": 10, "max_pending": 5}),
    ([CameraSpec("cam_a", 0)], {"max_consecutive_failures": 0}),
    ([CameraSpec("cam_a", 0)], {"stall_timeout_s": -1}),
])
def test_invalid_live_source_configuration_is_rejected(specs, kwargs):
    with pytest.raises(ValueError):
        LiveSource(specs, **kwargs)


def test_logical_id_and_device_are_separate():
    cap = FakeCapture()
    source, factory = _live({2: cap}, specs=[CameraSpec("links", 2, backend="msmf",
                                                        position="links-oben")])
    with source:
        info = source.cameras[0]
    assert factory.calls == [(2, BACKENDS["msmf"])]
    assert info.camera_id == "links" and info.position == "links-oben"
    assert info.device == {"kind": "opencv", "index": 2, "backend_requested": "msmf",
                           "backend": "FAKE"}


def test_requested_parameters_are_set_in_order_and_recorded():
    cap = FakeCapture(frame_size=(1280, 720))
    spec = CameraSpec("cam_a", 0, width=1280, height=720, fps=30.0, fourcc="MJPG")
    source, _ = _live({0: cap}, specs=[spec])
    with source:
        info = source.cameras[0]
    assert cap.set_calls == [
        (cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG")),
        (cv2.CAP_PROP_FRAME_WIDTH, 1280),
        (cv2.CAP_PROP_FRAME_HEIGHT, 720),
        (cv2.CAP_PROP_FPS, 30.0),
    ]
    assert info.requested == {"width": 1280, "height": 720, "fps": 30.0, "fourcc": "MJPG",
                              "backend": "auto"}
    assert info.parameters["set_accepted"] == {"fourcc": True, "width": True, "height": True,
                                               "fps": True}
    assert info.parameters["reported"]["fourcc"] == "MJPG"
    assert (info.width, info.height, info.channels) == (1280, 720, 3)


# --- Reihenfolge der Anforderung je Backend (docs/m1a/README.md §16.4, §17) -----------------

MJPG = cv2.VideoWriter_fourcc(*"MJPG")
YUY2 = cv2.VideoWriter_fourcc(*"YUY2")
FULL_REQUEST = {"width": 1280, "height": 720, "fps": 30.0, "fourcc": "MJPG"}


def _open_with(cap, backend, **request):
    source, _ = _live({0: cap}, specs=[CameraSpec("cam_a", 0, backend=backend, **request)])
    with source:
        return source.cameras[0]


def test_dshow_requests_fourcc_after_size_and_fps():
    cap = FakeCapture(frame_size=(1280, 720))
    info = _open_with(cap, "dshow", **FULL_REQUEST)
    assert cap.set_calls == [
        (cv2.CAP_PROP_FRAME_WIDTH, 1280),
        (cv2.CAP_PROP_FRAME_HEIGHT, 720),
        (cv2.CAP_PROP_FPS, 30.0),
        (cv2.CAP_PROP_FOURCC, MJPG),
    ]
    # Rückgabewerte von set() in Aufrufreihenfolge; angefordert bleibt unverändert
    assert list(info.parameters["set_accepted"].items()) == [
        ("width", True), ("height", True), ("fps", True), ("fourcc", True)]
    assert info.requested == {**FULL_REQUEST, "backend": "dshow"}


@pytest.mark.parametrize("backend", ["auto", "msmf", "avfoundation", "v4l2"])
def test_other_backends_keep_fourcc_first(backend):
    cap = FakeCapture(frame_size=(1280, 720))
    _open_with(cap, backend, **FULL_REQUEST)
    assert [prop for prop, _ in cap.set_calls] == [
        cv2.CAP_PROP_FOURCC, cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FPS]


def test_dshow_order_keeps_mjpg_when_setting_the_size_resets_the_format():
    """Simuliert das am Haupt-PC beobachtete DirectShow-Verhalten (Größe setzt Format zurück)."""
    info = _open_with(FakeCapture(frame_size=(1280, 720), size_resets_fourcc=YUY2),
                      "dshow", **FULL_REQUEST)
    assert info.parameters["reported"]["fourcc"] == "MJPG"
    # Gegenprobe mit der alten Reihenfolge (FourCC zuerst): Format geht verloren und wird
    # trotz set() = True ehrlich als YUY2 gemeldet.
    info = _open_with(FakeCapture(frame_size=(1280, 720), size_resets_fourcc=YUY2),
                      "msmf", **FULL_REQUEST)
    assert info.parameters["set_accepted"]["fourcc"] is True
    assert info.parameters["reported"]["fourcc"] == "YUY2"


@pytest.mark.parametrize("request_, expected", [
    ({"fourcc": "MJPG"}, [cv2.CAP_PROP_FOURCC]),
    ({"width": 640, "height": 480}, [cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT]),
    ({"fps": 15.0, "fourcc": "MJPG"}, [cv2.CAP_PROP_FPS, cv2.CAP_PROP_FOURCC]),
    ({}, []),
])
def test_dshow_sets_only_requested_parameters(request_, expected):
    cap = FakeCapture()
    info = _open_with(cap, "dshow", **request_)
    assert [prop for prop, _ in cap.set_calls] == expected
    assert len(info.parameters["set_accepted"]) == len(expected)


def test_dshow_rejected_set_is_recorded_and_actual_frame_size_wins():
    """Abgelehntes FourCC: Öffnen gelingt, Ablehnung und gemeldeter Modus bleiben sichtbar."""
    cap = FakeCapture(frame_size=(640, 480), reject_set={cv2.CAP_PROP_FOURCC},
                      reported={cv2.CAP_PROP_FOURCC: float(YUY2)})
    info = _open_with(cap, "dshow", **FULL_REQUEST)
    assert info.parameters["set_accepted"] == {"width": True, "height": True, "fps": True,
                                               "fourcc": False}
    assert info.parameters["reported"]["fourcc"] == "YUY2"
    assert (info.width, info.height) == (640, 480)  # Bild, nicht Anforderung/Meldung
    assert info.requested["fourcc"] == "MJPG"


def test_dshow_all_set_rejected_still_opens_with_actual_frame():
    cap = FakeCapture(frame_size=(320, 240), accept_set=False)
    info = _open_with(cap, "dshow", **FULL_REQUEST)
    assert info.parameters["set_accepted"] == {"width": False, "height": False, "fps": False,
                                               "fourcc": False}
    assert (info.width, info.height) == (320, 240)


@pytest.mark.parametrize("backend", ["dshow", "msmf"])
def test_exception_in_set_releases_all_opened_cameras(backend):
    first = FakeCapture()
    second = FakeCapture(set_error=cv2.CAP_PROP_FOURCC)
    specs = [CameraSpec("cam_a", 0, backend=backend, **FULL_REQUEST),
             CameraSpec("cam_b", 1, backend=backend, **FULL_REQUEST)]
    source, _ = _live({0: first, 1: second}, specs=specs)
    with pytest.raises(cv2.error):
        source.open()
    assert first.release_calls == 1 and second.release_calls == 1
    assert second.reads == 0  # kein Probebild nach fehlgeschlagener Anforderung


def test_dshow_probe_failure_after_request_releases_camera():
    cap = FakeCapture(fail_from=0)
    source, _ = _live({0: cap}, specs=[CameraSpec("cam_a", 0, backend="dshow", **FULL_REQUEST)],
                      probe_timeout_s=0.05)
    with pytest.raises(LiveSourceError, match="kein Bild"):
        source.open()
    assert cap.release_calls == 1
    assert cap.set_calls[-1] == (cv2.CAP_PROP_FOURCC, MJPG)


def test_camera_spec_interface_is_unchanged():
    assert [f.name for f in dataclasses.fields(CameraSpec)] == [
        "camera_id", "device", "width", "height", "fps", "fourcc", "backend", "position"]
    spec = CameraSpec("cam_a", 0, backend="dshow", **FULL_REQUEST)
    assert spec.requested() == {**FULL_REQUEST, "backend": "dshow"}
    assert set(BACKENDS) == {"auto", "avfoundation", "msmf", "dshow", "v4l2"}


def test_unrequested_parameters_are_not_set():
    cap = FakeCapture()
    source, _ = _live({0: cap})
    with source:
        info = source.cameras[0]
    assert cap.set_calls == []
    assert info.parameters["set_accepted"] == {}


def test_actual_frame_size_wins_over_request_and_report():
    """Angeforderter und gemeldeter Modus sind kein Nachweis: maßgeblich ist das Bild."""
    cap = FakeCapture(frame_size=(640, 480), accept_set=False,
                      reported={cv2.CAP_PROP_FRAME_WIDTH: 1280, cv2.CAP_PROP_FRAME_HEIGHT: 720,
                                cv2.CAP_PROP_FPS: 0.0, cv2.CAP_PROP_FOURCC: 0.0})
    spec = CameraSpec("cam_a", 0, width=1280, height=720, fps=30.0, fourcc="MJPG")
    source, _ = _live({0: cap}, specs=[spec])
    with source:
        info = source.cameras[0]
    assert (info.width, info.height) == (640, 480)
    assert info.parameters["reported"] == {"width": 1280, "height": 720, "fps": 0,
                                           "fourcc": None, "fourcc_raw": 0}
    assert info.parameters["set_accepted"] == {"fourcc": False, "width": False,
                                               "height": False, "fps": False}
    assert info.fps_nominal is None  # Backend meldet keine Bildrate


def test_grayscale_camera_is_supported():
    source, _ = _live({0: FakeCapture(channels=1)}, frames_per_camera=2)
    with source:
        assert source.cameras[0].pixel_format == "gray8"
        assert [f.image.shape for f in _drain(source)] == [(12, 16), (12, 16)]


@pytest.mark.parametrize("value, expected", [
    (cv2.VideoWriter_fourcc(*"MJPG"), "MJPG"),
    (0, None),
    (-1, None),
    (float("nan"), None),
    (0x00000001, "0x00000001"),
])
def test_decode_fourcc(value, expected):
    assert decode_fourcc(value) == expected


# --- Öffnen schlägt fehl ------------------------------------------------------------------

def test_missing_camera_raises_and_releases():
    source, factory = _live({}, specs=[CameraSpec("cam_a", 0)])  # Gerät 0 existiert nicht
    with pytest.raises(LiveSourceError, match="nicht geöffnet"):
        source.open()
    assert factory.created[0].release_calls == 1


def test_failure_of_second_camera_releases_the_first():
    first = FakeCapture()
    source, factory = _live({0: first}, specs=[CameraSpec("cam_a", 0), CameraSpec("cam_b", 1)])
    with pytest.raises(LiveSourceError, match="cam_b"):
        source.open()
    assert first.release_calls == 1
    assert factory.created[1].release_calls == 1
    with pytest.raises(RuntimeError):
        source.open()  # nur einmal öffnen


def test_camera_without_images_fails_probe_and_is_released():
    cap = FakeCapture(fail_from=0)
    source, _ = _live({0: cap}, probe_timeout_s=0.05)
    with pytest.raises(LiveSourceError, match="kein Bild"):
        source.open()
    assert cap.release_calls == 1


def test_unsupported_pixel_layout_is_rejected():
    cap = FakeCapture(channels=4)
    source, _ = _live({0: cap})
    with pytest.raises(LiveSourceError, match="nicht unterstützt"):
        source.open()
    assert cap.release_calls == 1


def test_read_before_open_and_cameras_before_open_fail():
    source, _ = _live({0: FakeCapture()})
    with pytest.raises(RuntimeError):
        source.read()
    with pytest.raises(RuntimeError):
        source.cameras  # noqa: B018


# --- Lesen --------------------------------------------------------------------------------

def test_frames_have_new_images_contiguous_indices_and_session_clock():
    cap = FakeCapture()
    clock = CountingClock()
    source, _ = _live({0: cap}, frames_per_camera=5, clock=clock)
    with source:
        frames = _drain(source)
    assert [f.index for f in frames] == [0, 1, 2, 3, 4]
    assert all(f.ok for f in frames)
    assert [read_no_of(f.image) for f in frames] == [1, 2, 3, 4, 5]  # 0 = Probebild
    times = [f.t_mono_ns for f in frames]
    assert times == sorted(times) and len(set(times)) == 5
    assert source.stop_reason == "frame_limit"


def test_reading_starts_only_with_first_read():
    """Frames entstehen erst nach dem ersten read() – also nach dem Sitzungsbeginn des Recorders."""
    cap = FakeCapture()
    source, _ = _live({0: cap}, frames_per_camera=3)
    with source:
        assert cap.reads == 1  # nur das Probebild
        t_before = source.clock.now_ns()
        frames = _drain(source)
    assert all(f.t_mono_ns >= t_before for f in frames)


def test_three_cameras_are_read_in_parallel_and_merged_in_time_order():
    caps = {0: FakeCapture(read_delay_s=0.002), 1: FakeCapture(read_delay_s=0.003),
            2: FakeCapture(read_delay_s=0.001)}
    source, _ = _live(caps, frames_per_camera=15)
    with source:
        assert [c.camera_id for c in source.cameras] == list(THREE_CAMS)
        frames = _drain(source)
    times = [f.t_mono_ns for f in frames]
    assert times == sorted(times)
    for cam in THREE_CAMS:
        assert [f.index for f in frames if f.camera_id == cam] == list(range(15))
    threads = set().union(*(c.read_threads for c in caps.values()))
    assert len(threads - {threading.main_thread().name}) == 3  # ein Lesethread je Kamera


def test_stop_reason_is_reliable_when_cameras_finish_simultaneously():
    """Regression: gleichzeitig endende Lesethreads dürfen den Stopgrund nicht verlieren."""
    for _ in range(30):
        source, _ = _live({0: FakeCapture(), 1: FakeCapture(), 2: FakeCapture()},
                          frames_per_camera=2)
        with source:
            _drain(source)
        assert source.capture_summary()["stop_reason"] == "frame_limit"


def test_read_errors_become_visible_missing_frames():
    cap = FakeCapture(fail_reads={2, 3}, invalid_reads={5})
    source, _ = _live({0: cap}, frames_per_camera=6)
    with source:
        frames = _drain(source)
    assert [f.status for f in frames] == ["ok", "missing", "missing", "ok", "missing", "ok"]
    assert all(f.image is None for f in frames if not f.ok)  # kein Ersatzbild
    assert [read_no_of(f.image) for f in frames if f.ok] == [1, 4, 6]
    cam = source.capture_summary()["cameras"]["cam_a"]
    assert cam["delivered"] == {"ok": 3, "read_failed": 2, "invalid_frame": 1, "buffer_full": 0}
    assert cam["read_attempts"] == cam["delivered_total"] == 6


def test_consecutive_read_errors_end_source_with_error_after_draining():
    cap = FakeCapture(fail_from=4)
    source, _ = _live({0: cap}, max_consecutive_failures=3)
    with source:
        frames = []
        with pytest.raises(LiveSourceError, match="3 aufeinanderfolgende Lesefehler"):
            while (frame := source.read()) is not None:
                frames.append(frame)
    assert [f.status for f in frames] == ["ok"] * 3 + ["missing"] * 3
    assert source.stop_reason == "error"
    assert cap.release_calls == 1 and cap.reads_after_release == 0


def test_exception_in_reader_thread_is_reported_and_camera_released():
    def boom(n):
        if n == 3:
            raise RuntimeError("Treiberfehler")

    cap = FakeCapture(on_read=boom)
    source, _ = _live({0: cap})
    with source, pytest.raises(LiveSourceError, match="Treiberfehler"):
        _drain(source)
    assert cap.release_calls == 1


def test_stalled_camera_is_detected_and_handle_released_by_its_thread():
    unblock = threading.Event()

    def block(n):
        if n == 2:
            unblock.wait(10)

    cap = FakeCapture(on_read=block)
    source, _ = _live({0: cap}, stall_timeout_s=0.2, join_timeout_s=0.05)
    source.open()
    with pytest.raises(LiveSourceError, match="kein Leseergebnis"):
        _drain(source)
    source.close()
    summary = source.capture_summary()["cameras"]["cam_a"]
    assert summary["reader_stuck"] is True
    assert cap.release_calls == 0  # nie parallel zu einem laufenden read() freigeben
    unblock.set()
    wait_until(lambda: cap.release_calls == 1)
    assert cap.reads_after_release == 0


# --- Beenden ------------------------------------------------------------------------------

def test_duration_limit_stops_all_cameras():
    caps = {0: FakeCapture(read_delay_s=0.005), 1: FakeCapture(read_delay_s=0.005)}
    source, _ = _live(caps, duration_s=0.1)
    with source:
        frames = _drain(source)
    assert frames and source.stop_reason == "duration"
    assert all(c.release_calls == 1 for c in caps.values())


def test_stop_delivers_buffered_frames_then_ends():
    cap = FakeCapture(read_delay_s=0.002)
    source, _ = _live({0: cap})
    with source:
        frames = [source.read() for _ in range(3)]
        source.stop()
        frames += _drain(source)
    assert source.stop_reason == "stop_requested"
    assert [f.index for f in frames] == list(range(len(frames)))
    summary = source.capture_summary()["cameras"]["cam_a"]
    assert summary["delivered_total"] == len(frames) == summary["read_attempts"]
    assert summary["discarded_on_close"] == 0


def test_stop_before_first_read_reads_nothing():
    cap = FakeCapture()
    source, _ = _live({0: cap})
    with source:
        source.stop()
        assert source.read() is None
    assert cap.reads == 1 and cap.release_calls == 1


def test_close_while_running_joins_threads_releases_and_counts_discarded():
    caps = {0: FakeCapture(read_delay_s=0.001), 1: FakeCapture(read_delay_s=0.001)}
    source, _ = _live(caps)
    source.open()
    source.read()
    wait_until(lambda: source.buffer_fill()[1] >= 5)
    source.close()
    source.close()  # mehrfach aufrufbar
    assert all(c.release_calls == 1 and c.reads_after_release == 0 for c in caps.values())
    assert not [t for t in threading.enumerate() if t.name.startswith("localdarts-live-")]
    summary = source.capture_summary()
    assert summary["stop_reason"] == "closed"
    for cam in summary["cameras"].values():
        assert cam["delivered_total"] + cam["discarded_on_close"] == cam["read_attempts"]
    assert source.read() is None


def test_open_camera_is_released_when_never_read():
    cap = FakeCapture()
    source, _ = _live({0: cap})
    with source:
        pass
    assert cap.release_calls == 1


# --- Puffer -------------------------------------------------------------------------------

def test_full_buffer_drops_images_visibly_and_keeps_memory_bounded():
    cap = FakeCapture()
    source, _ = _live({0: cap}, frames_per_camera=20, buffer_frames=3)
    with source:
        first = source.read()  # startet den Lesethread; Verbraucher pausiert danach
        wait_until(lambda: source.buffer_fill()[1] == 19)  # alle 20 Leseversuche eingereiht
        frames = [first, *_drain(source)]
    summary = source.capture_summary()
    cam = summary["cameras"]["cam_a"]
    assert summary["buffer"]["peak_images"] <= 3
    assert [f.index for f in frames] == list(range(20))
    assert cam["delivered"]["ok"] + cam["delivered"]["buffer_full"] == 20
    assert cam["delivered"]["buffer_full"] >= 16
    assert all(f.image is None for f in frames if not f.ok)
    times = [f.t_mono_ns for f in frames]
    assert times == sorted(times)


def test_buffer_overrun_ends_source_with_error():
    cap = FakeCapture()
    source, _ = _live({0: cap}, buffer_frames=2, max_pending=5)
    with source:
        frames = [source.read()]
        wait_until(lambda: source.error is not None)
        with pytest.raises(LiveSourceError, match="Puffer übergelaufen"):
            while (frame := source.read()) is not None:
                frames.append(frame)
    cam = source.capture_summary()["cameras"]["cam_a"]
    # Je nach Zeitpunkt des ersten read(): 5 gepufferte Einträge (+ ggf. 1 vorher gelesener).
    assert len(frames) in (5, 6)
    assert [f.index for f in frames] == list(range(len(frames)))
    assert cam["delivered_total"] == cam["read_attempts"] == len(frames)
    assert cam["lost_overrun"] == 1
    assert cap.release_calls == 1


# --- Zusammenspiel mit Recorder und Replay -------------------------------------------------

def test_live_recording_roundtrip_is_identical(data_root):
    caps = {0: FakeCapture(fail_reads={4}), 1: FakeCapture(read_delay_s=0.001)}
    source, _ = _live(caps, frames_per_camera=10)
    delivered = []
    session_dir = record(_Tee(source, delivered), data_root, session_id="live",
                         wall_clock=fixed_wall_clock, sequence_digest=True)
    with ReplaySource(session_dir) as replay:
        replayed = list(replay)
    assert [(f.camera_id, f.index, f.t_mono_ns, f.status) for f in replayed] == \
        [(f.camera_id, f.index, f.t_mono_ns, f.status) for f in delivered]
    for a, b in zip(replayed, delivered):
        if a.ok:
            np.testing.assert_array_equal(a.image, b.image)
    meta = read_json(session_dir / "session.json")
    assert meta["status"] == "complete"
    assert meta["clock"]["source"] == "perf_counter_ns"
    assert meta["capture"]["cameras"]["cam_a"]["delivered"]["read_failed"] == 1
    assert meta["cameras"][0]["device"]["index"] == 0
    report = verify_session(session_dir)
    assert report.ok, report.errors
    assert all(c.digest_match for c in report.cameras.values())


def test_live_error_is_saved_as_aborted_session_with_capture_summary(data_root):
    cap = FakeCapture(fail_from=5)
    source, _ = _live({0: cap}, max_consecutive_failures=2)
    with pytest.raises(LiveSourceError):
        record(source, data_root, session_id="err", wall_clock=fixed_wall_clock)
    meta = read_json(data_root / "err" / "session.json")
    assert meta["status"] == "aborted"
    assert "Lesefehler" in meta["capture"]["error"]
    assert cap.release_calls == 1
    with ReplaySource(data_root / "err") as replay:
        assert [f.status for f in replay] == ["ok"] * 4 + ["missing"] * 2


def test_user_interrupt_during_api_recording_closes_cleanly(data_root):
    def interrupt(n):
        if n == 5:
            signal.raise_signal(signal.SIGINT)

    cap = FakeCapture(on_read=interrupt, read_delay_s=0.001)
    source, _ = _live({0: cap})
    with pytest.raises(KeyboardInterrupt):
        record(source, data_root, session_id="ctrl-c", wall_clock=fixed_wall_clock)
    assert cap.release_calls == 1
    assert not [t for t in threading.enumerate() if t.name.startswith("localdarts-live-")
                and t.is_alive()]
    assert read_json(data_root / "ctrl-c" / "session.json")["status"] == "aborted"
    report = verify_session(data_root / "ctrl-c")
    assert report.ok, report.errors


class _Tee(FrameSource):
    """Leitet an eine Quelle weiter und merkt sich alle ausgelieferten Frames."""

    def __init__(self, inner, sink):
        self._inner = inner
        self._sink = sink

    @property
    def cameras(self):
        return self._inner.cameras

    @property
    def clock(self):
        return self._inner.clock

    def open(self):
        self._inner.open()

    def read(self):
        frame = self._inner.read()
        if frame is not None:
            self._sink.append(frame)
        return frame

    def close(self):
        self._inner.close()

    def capture_summary(self):
        return self._inner.capture_summary()
