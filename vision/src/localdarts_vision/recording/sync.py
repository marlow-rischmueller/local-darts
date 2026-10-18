"""Zeitbasierte Zuordnung von Frames mehrerer Kameras zu Frame-Sätzen.

Die Kameras sind nicht hardwaresynchronisiert. Die Zuordnung behauptet daher keine
Gleichzeitigkeit, sondern gruppiert Frames, deren Zeitstempel höchstens `tolerance_ns`
auseinanderliegen, und legt die tatsächliche Abweichung offen:

- Jeder Frame landet in genau einem Frame-Satz (nichts wird verdoppelt oder verworfen).
- Hat eine Kamera im Zeitfenster keinen Frame oder nur einen fehlenden Frame, steht sie in
  `FrameSet.missing`; es wird kein anderes Bild eingesetzt.
- `FrameSet.skew_ns` und `offset_ns()` zeigen die zeitliche Streuung innerhalb des Satzes.

Verfahren: Das Fenster beginnt beim frühesten noch nicht zugeordneten Frame (Anker). Jede
Kamera steuert ihren nächsten noch nicht zugeordneten Frame bei, wenn dieser höchstens
`tolerance_ns` nach dem Anker liegt. Ist `tolerance_ns` kleiner als die halbe Bildperiode,
wird so stets der zeitlich nächste Frame gewählt.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar

from .model import Frame


class _Timed(Protocol):
    @property
    def camera_id(self) -> str: ...

    @property
    def t_mono_ns(self) -> int: ...


T = TypeVar("T", bound=_Timed)


@dataclass(frozen=True, slots=True, eq=False)
class FrameSet:
    """Frames verschiedener Kameras, die zeitlich zusammengehören (innerhalb der Toleranz)."""

    camera_ids: tuple[str, ...]
    frames: Mapping[str, Frame]
    tolerance_ns: int

    @property
    def t_ref_ns(self) -> int:
        """Zeitstempel des frühesten Frames im Satz (Anker)."""
        return min(f.t_mono_ns for f in self.frames.values())

    @property
    def missing(self) -> tuple[str, ...]:
        """Kameras ohne gültiges Bild in diesem Satz."""
        return tuple(
            cam for cam in self.camera_ids
            if cam not in self.frames or not self.frames[cam].ok
        )

    @property
    def complete(self) -> bool:
        return not self.missing

    @property
    def skew_ns(self) -> int:
        """Spanne der Zeitstempel aller gültigen Bilder im Satz (0 bei weniger als zwei)."""
        times = [f.t_mono_ns for f in self.frames.values() if f.ok]
        return max(times) - min(times) if len(times) >= 2 else 0

    def offset_ns(self, camera_id: str) -> int:
        """Abstand des Frames dieser Kamera zum Anker."""
        return self.frames[camera_id].t_mono_ns - self.t_ref_ns


def group_by_time(
    items: Iterable[T], camera_ids: Sequence[str], tolerance_ns: int
) -> Iterator[dict[str, T]]:
    """Gruppiert Elemente mit `camera_id` und `t_mono_ns` nach Zeit (siehe Moduldoku).

    Die Elemente müssen je Kamera nach Zeit sortiert sein. Liefert je Gruppe ein Dict
    `camera_id -> Element` in der Reihenfolge von `camera_ids`.
    """
    if tolerance_ns < 0:
        raise ValueError("tolerance_ns muss >= 0 sein")
    queues: dict[str, deque[T]] = {cam: deque() for cam in camera_ids}
    for item in items:
        queue = queues.get(item.camera_id)
        if queue is None:
            raise ValueError(f"Unbekannte Kamera-ID {item.camera_id!r}")
        if queue and item.t_mono_ns < queue[-1].t_mono_ns:
            raise ValueError(f"Zeitstempel von {item.camera_id!r} sind nicht sortiert")
        queue.append(item)

    while True:
        heads = [(queues[cam][0].t_mono_ns, cam) for cam in camera_ids if queues[cam]]
        if not heads:
            return
        anchor = min(t for t, _ in heads)
        yield {cam: queues[cam].popleft() for t, cam in heads if t - anchor <= tolerance_ns}


def frame_sets(
    frames: Iterable[Frame], camera_ids: Sequence[str], tolerance_ns: int
) -> Iterator[FrameSet]:
    """Wie `group_by_time`, aber direkt für `Frame`-Objekte mit `FrameSet` als Ergebnis."""
    cams = tuple(camera_ids)
    for group in group_by_time(frames, cams, tolerance_ns):
        yield FrameSet(cams, group, tolerance_ns)
