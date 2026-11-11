"""Conservative recapture: validate against the OLD empty reference, never the candidate."""
from __future__ import annotations

import copy
import math
import time


class RecaptureRejected(ValueError):
    pass


class ReferenceRecapture:
    TIMEOUT_S = 10.0
    MIN_FRAMES = 3

    def __init__(self, machine, metadata, at, originals):
        self.started = time.monotonic()
        if len(machine._calibrations) != 3:
            raise RecaptureRejected("Leerbild benötigt genau drei Kameras.")
        self.probe = copy.deepcopy(machine)
        self.probe._confirmed_empty = False
        self.probe._confirm_since = None
        self.probe._last_at = None
        self.probe._last_motion = at
        # Startup historically takes its first live frame as empty. It must not
        # allow a dart already present at startup to be laundered by recapture.
        self.original_probe = copy.deepcopy(machine)
        self.original_probe.set_empty_reference(originals)
        self.started_at = at
        self.last_at = at
        self.count = 0
        self.measurements = {"frames": 0, "cameras": {}, "started_at": at}
        self.previous = self._stamps(metadata, at)

    def _stamps(self, metadata, at):
        self.measurements["last_metadata"] = metadata
        stamps = {}
        for cid in self.probe._calibrations:
            info = metadata.get(cid, {})
            stamp, generation = info.get("source_t"), info.get("generation")
            if (type(stamp) not in (int, float) or not math.isfinite(stamp)
                    or at - stamp > self.probe._config.max_frame_gap_s or stamp > at
                    or type(generation) is not int or info.get("identity_valid") is not True):
                raise RecaptureRejected(f"Kamera {cid} ohne frische, zugeordnete Daten.")
            stamps[cid] = (generation, stamp)
        return stamps

    def feed(self, frames, metadata, at):
        if not self.probe._complete(frames):
            raise RecaptureRejected("Bildsatz unvollständig: drei frische Kamerabilder erforderlich.")
        if at <= self.last_at or at - self.last_at > self.probe._config.max_frame_gap_s:
            raise RecaptureRejected("Bildlücke oder ungültige Zeitfolge; Leerbild abgebrochen.")
        stamps = self._stamps(metadata, at)
        for cid, (generation, stamp) in stamps.items():
            previous_generation, previous_stamp = self.previous[cid]
            if generation != previous_generation or stamp <= previous_stamp:
                raise RecaptureRejected(f"Kamera {cid}: eingefrorene Daten oder Kamerawechsel.")
        self.probe.feed(frames, at)  # same motion, empty region, tolerance and known-dart protection
        self.original_probe.feed(frames, at)
        self.count += 1
        self.last_at, self.previous = at, stamps
        self.measurements = {
            "frames": self.count, "started_at": self.started_at, "last_at": at,
            "quiet_s": at - self.probe._last_motion,
            "empty_confirm_s": self.probe._config.empty_confirm_s,
            "empty_max_full_px": self.probe._config.empty_max_full_px,
            "known_dart_present": any(self.probe._present(d) for d in self.probe._known),
            "cameras": {cid: {"deviating_px": self.probe._deviating_px(cid),
                               "original_deviating_px": self.original_probe._deviating_px(cid),
                               "source_t": stamps[cid][1], "generation": stamps[cid][0]}
                        for cid in stamps},
        }
        if not self.probe._near_empty() or not self.original_probe._near_empty():
            raise RecaptureRejected("Board nicht sicher leer: Dart, Abdeckung oder Referenzabweichung erkannt.")
        return self.count >= self.MIN_FRAMES and self.probe.confirmed_empty
