"""E-47: gepaarte echte Live-Captures zusätzlich durch feed/feed_timed einspielen.

Synthetischer 10-Hz-Modellstrom aus before/after, keine Daueraufnahme. Pausen
werden geschlossen, der aufgezeichnete relative Kameraversatz bleibt erhalten.
Ein neuer Automat pro Besuch wie beim räumlichen Replay, danach nur öffentliche
Feed-Aufrufe; keine direkte _evaluate-/Basis-Zuweisung. Quellen bleiben lesend.
"""
from __future__ import annotations

import argparse
import dataclasses
from functools import partial
from pathlib import Path
import time

import numpy as np

from localdarts_vision.detection import BoardChanged, DartDetected, DetectionMachine
import pk16j_replay as paired

DEVIATIONS = [
    "Paired live captures replayed through feed/feed_timed as a synthetic continuous 10-Hz stream; no real throw dynamics.",
    "Historical gaps collapsed; before held 0.6 s, after 1.8 s; per-camera source_t offsets preserved when available.",
    "Current empty = first before per visit; fixed detection reference = first before per session, as in paired replay.",
    "Known darts retained within visit; no forced base/current or direct _evaluate calls.",
    "Archived compensation restored; no camera, identity/driver/freshness proof or new ground truth.",
]


class FeedPairReplay:
    def __init__(self, calibrations, *, timed):
        self.calibrations, self.timed = calibrations, timed
        self.machine = self.visit = self.fixed_empty = None
        self.at = 1.
        self.last_times = {}

    def evaluate(self, before, after, cap):
        used = {cid: dataclasses.replace(calibration, homography=np.asarray(
            cap["compensation"][cid]["homography"], float)) for cid, calibration in self.calibrations.items()}
        context = cap.get("context") or {}
        visit = (context.get("match_id"), context.get("visit_id"), cap.get("binding"))
        if self.fixed_empty is None:
            self.fixed_empty = {c: f.copy() for c, f in before.items()}
        if self.machine is None or visit != self.visit:
            self.machine = DetectionMachine(used)
            self.machine.set_empty_reference(before)
            self.machine._detection_empty = self.fixed_empty
            self.visit = visit
        self.machine._calibrations = used
        started, events, before_events, missing = time.perf_counter(), [], [], []
        for kind, frames, count in (("before", before, 6), ("after", after, 18)):
            metadata = cap.get(kind + "_metadata") or {}
            stamps = {cid: metadata.get(cid, {}).get("source_t") for cid in used}
            if all(type(t) in (int, float) and np.isfinite(t) for t in stamps.values()):
                latest = max(stamps.values())
                offsets = {cid: t - latest for cid, t in stamps.items()}
            else:
                offsets = dict.fromkeys(used, 0.)
                missing.append(kind)
            for _ in range(count):
                # Ein gemeinsamer Sprung erhält alle relativen Originalabstände.
                # Bei neuem Offset muss auch die langsamste Einzelzeit weiterlaufen;
                # innerhalb einer Phase bleibt der 100-ms-Takt unverändert.
                at = round(max([self.at + .1, *(self.last_times[cid] + .1 - offset
                           for cid, offset in offsets.items() if cid in self.last_times)]), 6)
                times = {cid: at + offset for cid, offset in offsets.items()}
                self.at, self.last_times = at, times
                current = (self.machine.feed_timed(frames, at, times) if self.timed
                           else self.machine.feed(frames, at))
                (events if kind == "after" else before_events).extend(current)
        darts = [e.dart for e in events if isinstance(e, DartDetected)]
        result = (dict(paired.plain(darts[0]), emitted=True) if darts else
                  dict(x_mm=None, y_mm=None, segment=None, quality="KEIN_TREFFER", used_cameras=[],
                       emitted=False, reason="feed_no_dart"))
        result.update(position_mm=[result["x_mm"], result["y_mm"]] if darts else None,
                      feed_path="feed_timed" if self.timed else "feed", feed_hit_count=len(darts),
                      feed_before_hit_count=sum(isinstance(e, DartDetected) for e in before_events),
                      feed_total_hit_count=sum(isinstance(e, DartDetected) for e in before_events + events),
                      feed_end_state=self.machine.state, board_evidence=self.machine._board_evidence,
                      feed_before_board_events=[paired.plain(e) for e in before_events if isinstance(e, BoardChanged)],
                      feed_board_events=[paired.plain(e) for e in events if isinstance(e, BoardChanged)],
                      missing_source_times=missing)
        return result, (time.perf_counter() - started) * 1000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    for timed in (False, True):
        path = "feed_timed" if timed else "feed"
        summary = paired.run(args.source, args.calibration, args.out / path,
                             adapter_type=partial(FeedPairReplay, timed=timed),
                             deviations=[*DEVIATIONS, f"Feed path: {path}"])
        print(f"{path}: {summary['rows']} rows, {len(summary['replay_errors'])} input errors", flush=True)


if __name__ == "__main__":
    main()
