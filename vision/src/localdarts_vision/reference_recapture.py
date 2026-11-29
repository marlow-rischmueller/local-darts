"""Fresh, identified camera sets and uninterrupted quiet before startup compensation.

The user confirms that the board is empty, just as at worker startup. Pixel
similarity to an aged reference cannot establish that fact or permit recovery.
"""
from __future__ import annotations

import copy
import math
import time

from .reference_recapture_motion import RecaptureMotion


class RecaptureRejected(ValueError):
    pass


class ReferenceRecapture:
    TIMEOUT_S = 12.0
    MIN_FRAMES = 3

    def __init__(self, machine, metadata, at, *, base_calibrations=None):
        self.started = time.monotonic()
        if len(machine._calibrations) != 3:
            raise RecaptureRejected("Leerbild benötigt genau drei Kameras.")
        self.probe = copy.deepcopy(machine)
        self.motion = RecaptureMotion(self.probe, base_calibrations=base_calibrations)
        self.current = None
        self.quiet_since = None
        self.quiet_times = []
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

    def ensure_unchanged(self, metadata):
        """Validate the final quiet set after blocking archive I/O.

        Its age grows while the worker cannot feed new frames. The worker checks
        camera health and the overall timeout separately before installation.
        """
        self.measurements["last_metadata"] = metadata
        for cid in self.probe._calibrations:
            info = metadata.get(cid, {})
            stamp, generation = info.get("source_t"), info.get("generation")
            if (type(stamp) not in (int, float) or not math.isfinite(stamp)
                    or type(generation) is not int or info.get("identity_valid") is not True
                    or (generation, stamp) != self.previous[cid]):
                raise RecaptureRejected(f"Kamera {cid}: Kameradaten während Archivierung geändert oder ungültig; Leerbild abgebrochen.")

    def observe_freshness(self, metadata, at, *, processing_s=0.0):
        # E-83 allows subtracting worker processing time from the inter-set gap.
        # Camera timestamp checks and the final set's age at installation still apply.
        if at <= self.last_at or at - self.last_at - processing_s > self.probe._config.max_frame_gap_s:
            raise RecaptureRejected("Bildlücke oder ungültige Zeitfolge; Leerbild abgebrochen.")
        stamps = self._stamps(metadata, at)
        for cid, (generation, stamp) in stamps.items():
            previous_generation, previous_stamp = self.previous[cid]
            if generation != previous_generation or stamp <= previous_stamp:
                raise RecaptureRejected(f"Kamera {cid}: eingefrorene Daten oder Kamerawechsel.")
        self.last_at, self.previous = at, stamps
        return stamps

    def feed(self, frames, metadata, at):
        if not self.probe._complete(frames):
            raise RecaptureRejected("Bildsatz unvollständig: drei frische Kamerabilder erforderlich.")
        stamps = self.observe_freshness(metadata, at)
        if self.current is None or self.motion.moving_cameras(self.motion.measure(self.current, frames)):
            self.quiet_since = at
            self.quiet_times = []
        self.quiet_times.append(at)
        self.current = {cid: frames[cid].copy() for cid in stamps}
        self.count += 1
        self.measurements = {
            "frames": self.count, "started_at": self.started_at, "last_at": at,
            "quiet_s": at - self.quiet_since,
            "required_quiet_s": max(1.0, self.probe._config.empty_confirm_s),
            "cameras": {cid: {"source_t": stamps[cid][1], "generation": stamps[cid][0]}
                        for cid in stamps},
        }
        return (len(self.quiet_times) >= self.MIN_FRAMES
                and at - self.quiet_since >= self.measurements["required_quiet_s"])
