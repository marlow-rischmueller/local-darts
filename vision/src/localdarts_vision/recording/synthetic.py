"""Synthetische Frame-Quelle für automatisierte Tests ohne Kamera.

Bilder und Zeitstempel sind vollständig durch die Parameter (insbesondere `seed`) bestimmt
und lassen sich mit `expected_image()` jederzeit neu erzeugen. Jedes Bild besteht aus
Zufallsrauschen (verlustbehaftete Kompression würde sofort auffallen) und einem Marker in
den ersten Bytes, der Kameranummer und Bildnummer kodiert.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import numpy as np

from .model import STATUS_MISSING, STATUS_OK, CameraInfo, Frame, FrameSource

GENERATOR_NAME = "noise-marker-v1"
_MARKER_BYTES = 5  # 1 Byte Kameranummer + 4 Byte Bildnummer (little endian)


class SimulatedClock:
    """Uhr der synthetischen Quelle: steht auf dem Zeitstempel des zuletzt gelieferten Frames."""

    name = "synthetic"

    def __init__(self, start_ns: int) -> None:
        self._now = start_ns

    def now_ns(self) -> int:
        return self._now

    def describe(self) -> dict[str, Any]:
        return {"simulated": True}

    def _set(self, t_ns: int) -> None:
        self._now = t_ns


class SyntheticSource(FrameSource):
    """Erzeugt `num_frames` Frames je Kamera mit fester Bildrate.

    Zeitstempel: `start_ns + start_offsets_ns[cam] + i * Periode + Jitter`, wobei der Jitter
    gleichverteilt in `[0, jitter_ns]` liegt. `drops` nennt je Kamera Bildnummern, die als
    fehlende Frames (`status == "missing"`, kein Bild) geliefert werden.
    """

    def __init__(
        self,
        camera_ids: Sequence[str] = ("cam_a",),
        *,
        width: int = 64,
        height: int = 48,
        channels: int = 3,
        fps: float = 30.0,
        num_frames: int = 10,
        seed: int = 0,
        start_ns: int = 0,
        jitter_ns: int = 0,
        start_offsets_ns: Mapping[str, int] | None = None,
        drops: Mapping[str, Iterable[int]] | None = None,
    ) -> None:
        if len(camera_ids) == 0 or len(set(camera_ids)) != len(camera_ids):
            raise ValueError("camera_ids muss mindestens eine und nur eindeutige IDs enthalten")
        if len(camera_ids) > 255:
            raise ValueError("höchstens 255 Kameras (Marker-Kodierung)")
        if fps <= 0 or not 0 <= num_frames < 2**32:
            raise ValueError("fps muss > 0 und num_frames in [0, 2**32) liegen")
        period_ns = round(1e9 / fps)
        if not 0 <= jitter_ns < period_ns:
            raise ValueError("jitter_ns muss in [0, Bildperiode) liegen")
        if width * height * channels < _MARKER_BYTES:
            raise ValueError("Bild zu klein für den Marker")
        offsets = dict(start_offsets_ns or {})
        drop_sets = {cam: frozenset(idx) for cam, idx in (drops or {}).items()}
        for name, mapping in (("start_offsets_ns", offsets), ("drops", drop_sets)):
            unknown = set(mapping) - set(camera_ids)
            if unknown:
                raise ValueError(f"{name} nennt unbekannte Kameras: {sorted(unknown)}")
        if any(v < 0 for v in offsets.values()):
            raise ValueError("start_offsets_ns muss >= 0 sein")

        self._camera_ids = tuple(camera_ids)
        self._num_frames = num_frames
        self._seed = seed
        self._start_ns = start_ns
        self._period_ns = period_ns
        self._jitter_ns = jitter_ns
        self._offsets = offsets
        self._drops = drop_sets
        self._cameras = tuple(
            CameraInfo(
                camera_id=cam,
                width=width,
                height=height,
                channels=channels,
                fps_nominal=float(fps),
                device={"kind": "synthetic"},
                requested={"width": width, "height": height, "fps": float(fps)},
                parameters={
                    "generator": GENERATOR_NAME,
                    "seed": seed,
                    "num_frames": num_frames,
                    "jitter_ns": jitter_ns,
                    "start_offset_ns": offsets.get(cam, 0),
                    "dropped_indices": sorted(drop_sets.get(cam, ())),
                },
            )
            for cam in self._camera_ids
        )
        self._clock = SimulatedClock(start_ns)
        self._schedule: list[tuple[int, int, int]] | None = None
        self._pos = 0

    @property
    def cameras(self) -> tuple[CameraInfo, ...]:
        return self._cameras

    @property
    def clock(self) -> SimulatedClock:
        return self._clock

    def timestamp_ns(self, camera_id: str, index: int) -> int:
        """Zeitstempel, den die Quelle für (`camera_id`, `index`) liefert."""
        cam_no = self._camera_ids.index(camera_id)
        jitter = 0
        if self._jitter_ns:
            rng = np.random.default_rng([self._seed, cam_no, index, 1])
            jitter = int(rng.integers(0, self._jitter_ns, endpoint=True))
        return (self._start_ns + self._offsets.get(camera_id, 0)
                + index * self._period_ns + jitter)

    def expected_image(self, camera_id: str, index: int) -> np.ndarray:
        """Erzeugt das Bild für (`camera_id`, `index`) deterministisch neu."""
        cam_no = self._camera_ids.index(camera_id)
        info = self._cameras[cam_no]
        rng = np.random.default_rng([self._seed, cam_no, index, 0])
        image = rng.integers(0, 256, size=info.shape, dtype=np.uint8)
        flat = image.reshape(-1)
        flat[0] = cam_no
        flat[1:_MARKER_BYTES] = np.frombuffer(index.to_bytes(4, "little"), dtype=np.uint8)
        return image

    @staticmethod
    def decode_marker(image: np.ndarray) -> tuple[int, int]:
        """Liest (Kameranummer, Bildnummer) aus einem synthetischen Bild."""
        flat = np.ascontiguousarray(image).reshape(-1)
        return int(flat[0]), int.from_bytes(flat[1:_MARKER_BYTES].tobytes(), "little")

    def is_dropped(self, camera_id: str, index: int) -> bool:
        return index in self._drops.get(camera_id, ())

    def open(self) -> None:
        schedule = [
            (self.timestamp_ns(cam, i), cam_no, i)
            for cam_no, cam in enumerate(self._camera_ids)
            for i in range(self._num_frames)
        ]
        schedule.sort()
        self._schedule = schedule
        self._pos = 0
        self._clock._set(self._start_ns)

    def read(self) -> Frame | None:
        if self._schedule is None:
            raise RuntimeError("SyntheticSource.open() wurde nicht aufgerufen")
        if self._pos >= len(self._schedule):
            return None
        t_ns, cam_no, index = self._schedule[self._pos]
        self._pos += 1
        self._clock._set(t_ns)
        cam = self._camera_ids[cam_no]
        if self.is_dropped(cam, index):
            return Frame(cam, index, t_ns, None, STATUS_MISSING)
        return Frame(cam, index, t_ns, self.expected_image(cam, index), STATUS_OK)

    def close(self) -> None:
        self._schedule = None
