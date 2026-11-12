"""PK-16c G: opt-in board evidence uses the existing immutable capture store."""
import hashlib
import json
from pathlib import Path

import pytest

from localdarts_vision.detection import BoardChanged, BoardObservation as B
from test_live_worker import (S20, Scene, SpyMachine, calibration_dir,
                              isolated, make_worker)


@pytest.mark.parametrize("board,evidence", [(B.TEILENTNAHME, "teilweise_rueckkehr"),
                                           (B.LEER, "referenz_bestaetigt"),
                                           (B.UNBEKANNT, "referenz_veraltet")])
def test_board_capture_is_journaled_with_original_images(make_worker, tmp_path, board, evidence):
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "captures")])
    worker.arm()
    worker.wait_ready()
    worker.bind(1)
    worker.show(Scene((S20,)), 1.0)
    worker.settle()
    debug = SpyMachine.instances[-1].board_debug
    assert set(debug["empty"]) == {"S15", "S16", "S20"}
    assert all(set(values) == {"total_px", "max_blob_px", "known_present"} for values in debug["empty"].values())
    SpyMachine.inject = [BoardChanged(worker.index * 0.1, board, evidence)]
    worker.show(Scene((S20,)), 0.1)
    worker.settle()
    worker.finish()
    messages = [m for m in worker.messages("board") if m.get("evidence") == evidence]
    assert messages
    message = messages[-1]
    assert message["debug"] == debug
    folder = Path(message["capture_ref"]["path"])
    data = json.loads((folder / "capture.json").read_text(encoding="utf8"))
    assert data["detection"]["board"] == board.name
    assert data["detection"]["evidence"] == evidence
    assert data["detection"]["debug"] == debug
    for kind in ("before", "after"):
        assert len(data["frames"][kind]) == 3
        for entry in data["frames"][kind].values():
            assert hashlib.sha256((folder / entry["file"]).read_bytes()).hexdigest() == entry["sha256"]
    records = [json.loads(line) for line in (folder.parent / "events.jsonl").read_text().splitlines()]
    assert any(r["direction"] == "capture" and r["message"]["capture_ref"] == message["capture_ref"] for r in records)
    assert any(r["direction"] == "output" and r["message"] == message for r in records)
