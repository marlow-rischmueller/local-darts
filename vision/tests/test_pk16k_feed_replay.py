"""Der Live-Standbildadapter benutzt den echten Zeitpfad und archivierten Versatz."""
from pathlib import Path

import pytest

from localdarts_vision.calibration import CameraCalibration
from test_pk16k_camera_outage import IDS, images, no_hardware
import numpy as np


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
def test_live_pair_adapter_feeds_monotone_times_and_retains_known_darts(monkeypatch, timed):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    from pk16k_feed_replay import FeedPairReplay
    from localdarts_vision.detection import DetectionMachine
    homography = np.array([[1., 0., 128.], [0., -1., 200.], [0., 0., 1.]])
    calibrations = {c: CameraCalibration(c, homography.copy(), (256, 256), "synthetic", 0., "synthetic") for c in IDS}
    seen = []
    feed = DetectionMachine.feed
    def checked(self, frames, at):
        stamps = self._input_times
        seen.append((at, dict(stamps) if stamps is not None else None))
        return feed(self, frames, at)
    monkeypatch.setattr(DetectionMachine, "feed", checked)
    adapter = FeedPairReplay(calibrations, timed=timed)
    cap = dict(binding=1, context={"match_id": "m", "visit_id": "v"},
               compensation={c: {"homography": homography.tolist()} for c in IDS},
               before_metadata={c: {"source_t": 10. - k * .01} for k, c in enumerate(IDS)},
               after_metadata={c: {"source_t": 17. - k * .015} for k, c in enumerate(IDS)})
    empty, first = images("empty", 0), images("dart", 1)
    result, _ = adapter.evaluate(empty, first, cap)
    assert result["feed_hit_count"] == 1 and result["feed_end_state"] == "RUHE"
    known = adapter.machine
    repeated, _ = adapter.evaluate(first, first, cap)
    assert repeated["feed_hit_count"] == 0 and adapter.machine is known
    assert len(seen) == 48 and all(a[0] < b[0] for a, b in zip(seen, seen[1:]))
    if timed:
        assert all(a[1][c] < b[1][c] for a, b in zip(seen, seen[1:]) for c in IDS)
        assert seen[6][1]["S20"] == pytest.approx(seen[6][0] - .03)
    else:
        assert all(stamps is None for _, stamps in seen)
    assert result["missing_source_times"] == []
    # Eine Änderung bereits zwischen vorigem after und nächstem before darf
    # im Modell-Replay nicht still verschwinden, auch wenn after unverändert ist.
    far = images("far_dart", 2)
    two = {cid: first[cid].copy() for cid in IDS}
    for cid in IDS:
        mask = np.any(far[cid] > empty[cid] + 25, axis=2)
        two[cid][mask] = far[cid][mask]
    boundary, _ = adapter.evaluate(two, two, cap)
    assert boundary["feed_hit_count"] == 0
    assert boundary["feed_before_hit_count"] == boundary["feed_total_hit_count"] == 1


@pytest.mark.parametrize("timed", (False, True), ids=("feed", "feed_timed"))
@pytest.mark.parametrize("skew", (.02, .2, .4))
def test_review4_offset_change_keeps_each_camera_time_advancing(monkeypatch, timed, skew):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    from pk16k_feed_replay import FeedPairReplay
    from localdarts_vision.detection import DetectionMachine
    homography = np.array([[1., 0., 128.], [0., -1., 200.], [0., 0., 1.]])
    calibrations = {c: CameraCalibration(c, homography.copy(), (256, 256), "synthetic", 0., "synthetic") for c in IDS}
    seen = []
    feed = DetectionMachine.feed
    def checked(self, frames, at):
        seen.append((at, dict(self._input_times) if self._input_times is not None else None))
        return feed(self, frames, at)
    monkeypatch.setattr(DetectionMachine, "feed", checked)
    adapter = FeedPairReplay(calibrations, timed=timed)
    cap = dict(binding=1, context={"match_id": "m", "visit_id": "v"},
               compensation={c: {"homography": homography.tolist()} for c in IDS},
               before_metadata={c: {"source_t": 10.} for c in IDS},
               after_metadata={c: {"source_t": 17. - (skew if c == "S20" else 0.)} for c in IDS})
    result, _ = adapter.evaluate(images("empty", 0), images("dart", 1), cap)
    assert result["feed_hit_count"] == 1 and result["feed_end_state"] == "RUHE"
    # Auch Rückwechsel des Offsets am nächsten Paar/Visit muss funktionieren.
    cap["context"]["visit_id"] = "next"
    again, _ = adapter.evaluate(images("empty", 2), images("dart", 3), cap)
    assert again["feed_hit_count"] == 1 and again["feed_end_state"] == "RUHE"
    assert all(a[0] < b[0] for a, b in zip(seen, seen[1:]))
    if timed:
        assert all(a[1][c] < b[1][c] for a, b in zip(seen, seen[1:]) for c in IDS)
        # Der gemeinsame Modellzeitsprung verändert die Originalabstände nicht.
        for begin in (6, 30):
            assert seen[begin][1]["S15"] - seen[begin][1]["S20"] == pytest.approx(skew)
        assert all(b[0] - a[0] == pytest.approx(.1) for i, (a, b) in
                   enumerate(zip(seen, seen[1:])) if i not in (5, 23, 29))
