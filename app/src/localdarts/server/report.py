"""Local derived reports. SQLite events remain the authoritative audit log."""

import json
import hashlib
import os
import re
from pathlib import Path
from uuid import uuid4

from localdarts.game import MatchConfig, EventType
from localdarts.game.state import GameState

from .serialize import state_json


def build_report(events) -> dict:
    game = GameState(MatchConfig.from_data(events[0].data))
    timeline = []
    acceptances = []
    ended_at = None
    for event in events:
        game.apply(event)
        view = game.view()
        if view.status.name in ("BEENDET", "ABGEBROCHEN"):
            if ended_at is None:
                ended_at = event.at
        else:
            ended_at = None
        timeline.append({"seq": event.seq, "at": event.at, "revision": view.revision,
                         "scores": dict(view.scores), "status": view.status.name,
                         "current_visit_id": view.current_visit_id})
        if event.type == EventType.VISIT_FINALIZED:
            acceptances.append({"seq": event.seq, "visit_id": event.data["visit_id"],
                                "via": event.data["via"], "kind": "user_acceptance",
                                "independent_ground_truth": False})
    final = state_json(game.view())
    return {"report_version": 1, "match_id": final["match_id"], "test_id": final["match_id"],
            "started_at": events[0].at,
            "ended_at": ended_at,
            "last_event_at": events[-1].at, "rules": events[0].to_dict()["data"],
            "result": final, "events": [event.to_dict() for event in events],
            "score_timeline": timeline, "acceptances": acceptances,
            "position_contract": {"position": "raw_board_mm", "corrected_position": "user_board_click_mm_or_null",
                                  "corrections_are_independent_ground_truth": False}}


def report_filename(match_id: str) -> str:
    """Older/internal matches need not obey the HTTP identifier restriction."""
    safe_id = match_id if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", match_id) else hashlib.sha256(match_id.encode()).hexdigest()
    return safe_id + ".json"


def save_report(directory: Path, report: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    filename = report_filename(report["match_id"])
    destination = directory / filename
    temporary = directory / (filename + "." + uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
