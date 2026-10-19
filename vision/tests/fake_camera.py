"""Simulierte Kameras für Tests ohne Hardware (Attrappe von `cv2.VideoCapture`)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable

import cv2
import numpy as np


def fake_image(read_no: int, width: int = 16, height: int = 12, channels: int = 3) -> np.ndarray:
    """Eindeutiges Bild je Leseaufruf (Lesenummer in den ersten 4 Bytes)."""
    shape = (height, width) if channels == 1 else (height, width, channels)
    rng = np.random.default_rng(read_no)
    image = rng.integers(0, 256, size=shape, dtype=np.uint8)
    image.reshape(-1)[:4] = np.frombuffer(read_no.to_bytes(4, "little"), dtype=np.uint8)
    return image


def read_no_of(image: np.ndarray) -> int:
    return int.from_bytes(np.ascontiguousarray(image).reshape(-1)[:4].tobytes(), "little")


class FakeCapture:
    """Simuliert eine Kamera. Lesenummer 0 ist das Probebild in `LiveSource.open()`.

    - `opened=False`: Gerät nicht vorhanden/belegt.
    - `fail_reads`: Lesenummern, bei denen `read()` (False, None) liefert;
      `fail_from`: ab dieser Lesenummer schlägt jedes Lesen fehl.
    - `invalid_reads`: Lesenummern mit falscher Bildgröße.
    - `accept_set=False`: `set()` wird abgelehnt, gemeldete Werte bleiben unverändert;
      `reject_set`: nur diese Eigenschaften ablehnen; `set_error`: `set()` dieser Eigenschaft
      wirft `cv2.error`.
    - `size_resets_fourcc`: Setzen von Breite/Höhe setzt FourCC auf diesen Wert zurück
      (beobachtetes DirectShow-Verhalten, `docs/m1a/README.md` §16.4).
    - `frame_size`: tatsächliche Bildgröße (kann von Anforderung/Meldung abweichen).
    - `on_read`: Rückruf je Leseaufruf (z. B. Signal auslösen, blockieren).
    """

    def __init__(
        self,
        *,
        opened: bool = True,
        frame_size: tuple[int, int] = (16, 12),
        channels: int = 3,
        reported: dict[int, float] | None = None,
        accept_set: bool = True,
        reject_set: Iterable[int] = (),
        set_error: int | None = None,
        size_resets_fourcc: float | None = None,
        fail_reads: Iterable[int] = (),
        fail_from: int | None = None,
        invalid_reads: Iterable[int] = (),
        read_delay_s: float = 0.0,
        on_read: Callable[[int], None] | None = None,
        backend_name: str = "FAKE",
    ) -> None:
        self.opened = opened
        self.width, self.height = frame_size
        self.channels = channels
        self.props: dict[int, float] = {
            cv2.CAP_PROP_FRAME_WIDTH: float(self.width),
            cv2.CAP_PROP_FRAME_HEIGHT: float(self.height),
            cv2.CAP_PROP_FPS: 30.0,
            cv2.CAP_PROP_FOURCC: float(cv2.VideoWriter_fourcc(*"YUYV")),
        }
        self.props.update(reported or {})
        self.accept_set = accept_set
        self.reject_set = frozenset(reject_set)
        self.set_error = set_error
        self.size_resets_fourcc = size_resets_fourcc
        self.fail_reads = frozenset(fail_reads)
        self.fail_from = fail_from
        self.invalid_reads = frozenset(invalid_reads)
        self.read_delay_s = read_delay_s
        self.on_read = on_read
        self.backend_name = backend_name
        self.set_calls: list[tuple[int, float]] = []
        self.reads = 0
        self.release_calls = 0
        self.reads_after_release = 0
        self.read_threads: set[str] = set()
        self._lock = threading.Lock()

    def isOpened(self) -> bool:  # noqa: N802
        return self.opened and self.release_calls == 0

    def set(self, prop_id: int, value: float) -> bool:
        self.set_calls.append((prop_id, value))
        if prop_id == self.set_error:
            raise cv2.error("simulierter Fehler in set()")
        if not self.accept_set or prop_id in self.reject_set:
            return False
        self.props[prop_id] = float(value)
        if (self.size_resets_fourcc is not None
                and prop_id in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT)):
            self.props[cv2.CAP_PROP_FOURCC] = self.size_resets_fourcc
        return True

    def get(self, prop_id: int) -> float:
        return self.props.get(prop_id, 0.0)

    def getBackendName(self) -> str:  # noqa: N802
        return self.backend_name

    def read(self) -> tuple[bool, np.ndarray | None]:
        with self._lock:
            n = self.reads
            self.reads += 1
            if self.release_calls:
                self.reads_after_release += 1
        self.read_threads.add(threading.current_thread().name)
        if self.on_read is not None:
            self.on_read(n)
        if self.read_delay_s:
            time.sleep(self.read_delay_s)
        if n in self.fail_reads or (self.fail_from is not None and n >= self.fail_from):
            return False, None
        if n in self.invalid_reads:
            return True, fake_image(n, self.width + 1, self.height, self.channels)
        return True, fake_image(n, self.width, self.height, self.channels)

    def release(self) -> None:
        with self._lock:
            self.release_calls += 1


class FakeFactory:
    """Liefert je Geräteindex eine vorbereitete `FakeCapture`; unbekannte Indizes: nicht geöffnet."""

    def __init__(self, captures: dict[int, FakeCapture] | None = None) -> None:
        self.captures = dict(captures or {})
        self.calls: list[tuple[int, int]] = []
        self.created: list[FakeCapture] = []

    def __call__(self, device: int, api: int) -> FakeCapture:
        self.calls.append((device, api))
        cap = self.captures.get(device) or FakeCapture(opened=False)
        self.created.append(cap)
        return cap


class CountingClock:
    """Thread-sichere Testuhr: jeder Aufruf liefert einen um `step_ns` größeren Wert."""

    name = "counting"

    def __init__(self, start_ns: int = 1_000, step_ns: int = 1_000) -> None:
        self._now = start_ns
        self._step = step_ns
        self._lock = threading.Lock()

    def now_ns(self) -> int:
        with self._lock:
            self._now += self._step
            return self._now

    def describe(self) -> dict:
        return {"simulated": True}


def wait_until(predicate: Callable[[], bool], timeout_s: float = 5.0) -> None:
    deadline = time.monotonic() + timeout_s
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError("Bedingung nicht rechtzeitig erfüllt")
        time.sleep(0.002)
