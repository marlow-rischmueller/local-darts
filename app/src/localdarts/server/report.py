"""Local derived reports. SQLite events remain the authoritative audit log."""

import csv
import io
import json
import hashlib
import os
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from localdarts.game import MatchConfig, EventType, MatchStatus
from localdarts.game.modes.base import ModeSpec
from localdarts.game.modes.registry import DEFAULT_MODE, mode_for
from localdarts.game.events import thaw
from localdarts.game.state import GameState
from localdarts.game.stats import match_statistics, match_timing

from .serialize import state_json


def statistics_from_events(events) -> dict:
    return _statistics(_game_from_events(events), events)


def _game_from_events(events) -> GameState:
    game = GameState(MatchConfig.from_data(events[0].data))
    for event in events:
        game.apply(event)
    return game


def profile_statistics(store, profile_id: str) -> dict:
    aggregate = mode_for(DEFAULT_MODE).profile_statistics
    if aggregate is None:
        return {"profile_id": profile_id}

    def rows(reader):
        for match_id, player in reader.profile_matches(profile_id):
            game = _game_from_events(reader.load_events(match_id))
            if game.config.spec.profile_statistics is aggregate and game.status() is MatchStatus.BEENDET:
                yield match_statistics(game, include_first9_totals=True)["match"][player]

    with store.read_snapshot() as reader:
        return {"profile_id": profile_id, **aggregate(rows(reader))}


def _statistics(game, events) -> dict:
    return {**match_statistics(game), "timing": match_timing(events)}


def camera_assignment_path(command: list[str] | None) -> Path | None:
    args = command or []
    for index in range(len(args) - 1, -1, -1):
        name, separator, value = args[index].partition("=")
        if name == "--test-data-dir":
            if not separator and index + 1 < len(args):
                value = args[index + 1]
            if value:
                return Path(value).absolute().parent / "camera_assignment.json"
    return None


def camera_assignment_reference(path: Path | None) -> dict | None:
    if path is None:
        return None
    try:
        cameras = json.loads(path.read_text(encoding="utf-8"))["cameras"]
        timestamps = [entry["at"] for entry in cameras.values()]
        at = max(timestamps, key=datetime.fromisoformat)
    except FileNotFoundError:
        return None
    except Exception:  # Die optionale Diagnose darf den Bericht auch bei defektem JSON nicht verhindern.
        return {"file": str(path), "error": "unlesbar"}
    return {"file": str(path), "at": at}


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
            "result": final, "statistics": _statistics(game, events), "events": [event.to_dict() for event in events],
            "score_timeline": timeline, "acceptances": acceptances,
            **({"calibration": thaw(game.calibration)} if game.calibration is not None else {}),
            "position_contract": {"position": "raw_board_mm", "corrected_position": "user_board_click_mm_or_null",
                                  "corrections_are_independent_ground_truth": False}}


_FORMULA_START = ("=", "+", "-", "@", chr(9), chr(13))


def _cell(value) -> str:
    if value is None:
        return ""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True) if isinstance(value, dict) else str(value)
    return "'" + text if text[:1] in _FORMULA_START else text  # CSV-Formelinjektion


def statistics_csv(stats: dict, spec: ModeSpec | None = None) -> str:
    """Schreibt die vom Modus gelieferten Zeilen, standardmäßig im bisherigen Format."""
    rows = (spec.statistics_rows if spec else None) or mode_for(DEFAULT_MODE).statistics_rows
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerows(map(_cell, row) for row in rows(stats))
    return out.getvalue()


def report_filename(match_id: str) -> str:
    """Gemeinsamer Dateiname für Bericht und Bestätigung auf Windows."""
    if re.fullmatch(r"[a-z0-9_-]{1,64}", match_id):
        return match_id + ".json"
    return "h." + hashlib.sha256(match_id.encode("utf-8")).hexdigest() + ".json"


def save_report(directory: Path, report: dict, *, cancelled: Callable[[], bool]) -> bool:
    """Ersetzt die Zieldatei atomar, solange der Export noch veröffentlicht werden darf."""
    if cancelled():
        return False
    directory.mkdir(parents=True, exist_ok=True)
    filename = report_filename(report["match_id"])
    destination = directory / filename
    temporary = directory / (filename + "." + uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        if cancelled():
            return False
        # Ab hier lässt sich ein bereits laufender Dateiaustausch nicht mehr abbrechen.
        os.replace(temporary, destination)
        return True
    finally:
        temporary.unlink(missing_ok=True)
