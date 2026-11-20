"""Gemeinsamer Replay: echte Burstzeiten, Aufzeichnungslücken und protokollierter Reset.

Der synthetische Ruhe-Nachlauf prüft das Rauschniveau des gespeicherten Zustands.
Er schließt keine Aufzeichnungslücke zum nächsten Burst. Annotationen/Plan-Darts
erzeugen weder Treffer noch einen Reset; nur accept_reference ist eine Steueraktion.
"""
import json

from localdarts_vision.evaluation.truth import state_dir
from localdarts_vision.detection import DartDetected, DetectionMachine


class ReplayClock:
    def __init__(self, path, cameras, audit=None):
        self.path, self.cameras = path, cameras
        self.previous_end = None
        self.last_at = 0.0
        self.audit = audit if audit is not None else []

    def _record(self, state_id):
        data = json.loads((state_dir(self.path, state_id) / "state.json").read_text(encoding="utf-8"))
        times = {cid: [f["t"] for f in data["cameras"][cid]["frames"]] for cid in self.cameras}
        return data, times

    def reference(self, state_id):
        """Zeitanker der tatsächlich gespeicherten Leerreferenz, ohne erfundene Liveframes."""
        _, times = self._record(state_id)
        self.previous_end = max(t[-1] for t in times.values())

    def select(self, state_id):
        data, times = self._record(state_id)
        start = min(t[0] for t in times.values())
        first = max(t[0] for t in times.values())
        self.gap_s = max(0.0, first - self.previous_end) if self.previous_end is not None else 0.0
        self.missing_span_s = max(0.0, start - self.previous_end) if self.previous_end is not None else 0.0
        self.previous_end = max(t[-1] for t in times.values())
        self.base_at = self.last_at + max(self.gap_s, 0.1)
        self.burst_at = [max(t[i] for t in times.values()) - first
                         for i in range(min(map(len, times.values())))]
        self.offsets = [{cid: times[cid][i] - max(t[i] for t in times.values()) for cid in self.cameras}
                        for i in range(min(map(len, times.values())))]
        self.index = 0
        self.pending = True
        self.accepted_reference = (data.get("kind") in ("before", "empty")
                                   and data.get("ausloeser") == "abweichung_bestaetigt"
                                   and "zustand_verschoben_bestaetigt" in data.get("flags", [])
                                   and isinstance(data.get("abweichung", {}).get("darts_on_board"), list))
        self.entry = dict(state=state_id, kind=data.get("kind"), gap_s=self.gap_s,
                          missing_span_s=self.missing_span_s,
                          capture_start=start, capture_end=self.previous_end,
                          loss=False, recorded_reset=self.accepted_reference, hits=0)
        self.audit.append(self.entry)

    def feed(self, machine, frames, *, timed, cyclic=False, raw_feed=None):
        raw_feed = raw_feed or machine.feed
        events = []
        reset = False
        if self.pending:
            self.pending = False
            if self.gap_s > machine._config.max_frame_gap_s:
                # Derselbe Maschinen-Eingang wie frames=None aus dem Live-Worker.
                events.extend(raw_feed(None, self.last_at + machine._config.max_frame_gap_s))
                self.entry["loss"] = True
            reset = self.accepted_reference
        i = self.index % len(self.offsets) if cyclic else min(self.index, len(self.offsets) - 1)
        if self.index < len(self.burst_at):
            at = self.base_at + self.burst_at[self.index]
        else:
            at = self.base_at + self.burst_at[-1] + (self.index - len(self.burst_at) + 1) * 0.1
        self.index += 1
        self.last_at = at
        times = {cid: at + offset for cid, offset in self.offsets[i].items()}
        events.extend(machine.feed_timed(frames, at, times) if timed else raw_feed(frames, at))
        if reset:
            # accept_reference bestätigt den eingehenden before-Burst, nicht
            # den alten Frame vor der Lücke. Öffentlicher Produktions-Resetpfad.
            machine.reset_visit()
        self.entry["hits"] += sum(isinstance(event, DartDetected) for event in events)
        self.entry["end_state"] = machine.state
        return events

    def machine_type(self, timed=True):
        clock = self
        class RecordedMachine(DetectionMachine):
            def feed(self, frames, at):
                if self._input_times is not None:
                    return super().feed(frames, at)
                return clock.feed(self, frames, timed=timed, raw_feed=super().feed)
        return RecordedMachine
