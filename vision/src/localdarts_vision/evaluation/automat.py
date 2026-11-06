"""PK-14 Replay ganzer Szenen durch die echte `DetectionMachine` (synthetische Zeit, kein `sleep`).

Jeder Zustand wird als Bewegung plus Ruhe eingespielt: die Bilder des Bursts im 0,1-s-Raster, danach das
letzte Bild wiederholt, bis `settle_s` sicher überschritten ist. Vor dem Entnahme-Zustand mit leerer
Belegung läuft die Ruhe bis über `empty_confirm_s`. Das sind Handplatzierungen: Ohne Wurfdynamik ist das
Ergebnis kein Wurfnachweis.
"""
from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..detection import BoardChanged, BoardObservation, DartDetected, DetectionMachine, MachineConfig
from .truth import StateInfo

FRAME_STEP_S = 0.1
REST_MARGIN_S = FRAME_STEP_S

Images = dict[str, np.ndarray]


@dataclass
class StateReplay:
    state_id: str
    kind: str
    darts: list[DartDetected] = field(default_factory=list)
    board_changes: list[BoardChanged] = field(default_factory=list)
    expects_empty: bool = False
    seconds: float = 0.0

    @property
    def reported_empty(self) -> bool:
        return any(c.board is BoardObservation.LEER for c in self.board_changes)


def rest_steps(config: MachineConfig, expects_empty: bool) -> int:
    rest_s = max(config.settle_s, config.empty_confirm_s if expects_empty else 0.0) + REST_MARGIN_S
    return int(math.ceil(rest_s / FRAME_STEP_S - 1e-9))


def replay_scene(calibrations: Mapping[str, Any], empty_images: Images, states: Sequence[StateInfo],
                 load_frames: Callable[[StateInfo], Mapping[str, list[np.ndarray]]],
                 config: MachineConfig = MachineConfig()) -> list[StateReplay]:
    """Frische Maschine je Szene; `states` ohne den Referenz-Leerzustand, in Aufnahmereihenfolge."""
    machine = DetectionMachine(calibrations, config)
    machine.set_empty_reference(empty_images)
    cameras = sorted(calibrations)
    step = 0
    replays: list[StateReplay] = []
    for state in states:
        frames = load_frames(state)
        burst = min(len(frames[c]) for c in cameras)
        expects_empty = not state.darts and state.kind in ("removed", "empty")
        total = max(burst, rest_steps(config, expects_empty) + 1)
        replay = StateReplay(state.state_id, state.kind, expects_empty=expects_empty)
        started = time.perf_counter()
        for i in range(total):
            images = {c: frames[c][min(i, burst - 1)] for c in cameras}
            for event in machine.feed(images, round(step * FRAME_STEP_S, 6)):
                (replay.darts if isinstance(event, DartDetected) else replay.board_changes).append(event)
            step += 1
        replay.seconds = time.perf_counter() - started
        replays.append(replay)
    return replays
