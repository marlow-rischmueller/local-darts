"""Fortschreitende Replayzeit mit dem echten Kameraversatz jedes Burstindex."""
import json

from localdarts_vision.evaluation.truth import state_dir
from localdarts_vision.detection import DetectionMachine


class ReplayClock:
    def __init__(self, path, cameras):
        self.path, self.cameras = path, cameras

    def select(self, state_id):
        data = json.loads((state_dir(self.path, state_id) / "state.json").read_text(encoding="utf-8"))
        times = {cid: [f["t"] for f in data["cameras"][cid]["frames"]] for cid in self.cameras}
        self.offsets = [{cid: times[cid][i] - max(t[i] for t in times.values()) for cid in self.cameras}
                        for i in range(min(map(len, times.values())))]
        self.index = 0

    def times(self, at, *, cyclic=False):
        i = self.index % len(self.offsets) if cyclic else min(self.index, len(self.offsets) - 1)
        self.index += 1
        return {cid: round(at + offset, 9) for cid, offset in self.offsets[i].items()}

    def machine_type(self):
        clock = self
        class TimedMachine(DetectionMachine):
            def feed(self, frames, at):
                if self._input_times is not None:
                    return super().feed(frames, at)
                return self.feed_timed(frames, at, clock.times(at))
        return TimedMachine
