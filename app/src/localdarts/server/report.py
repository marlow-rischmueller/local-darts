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
from localdarts.game.config import X01_VERSION
from localdarts.game.events import thaw
from localdarts.game.state import GameState
from localdarts.game.stats import aggregate_profile_statistics, match_statistics, match_timing

from .serialize import state_json


def statistics_from_events(events) -> dict:
    return _statistics(_game_from_events(events), events)


def _game_from_events(events) -> GameState:
    game = GameState(MatchConfig.from_data(events[0].data))
    for event in events:
        game.apply(event)
    return game


def profile_statistics(store, profile_id: str) -> dict:
    def rows(reader):
        for match_id, player in reader.profile_matches(profile_id):
            game = _game_from_events(reader.load_events(match_id))
            if game.config.rules_version == X01_VERSION and game.status() is MatchStatus.BEENDET:
                yield match_statistics(game, include_first9_totals=True)["match"][player]

    with store.read_snapshot() as reader:
        return {"profile_id": profile_id, **aggregate_profile_statistics(rows(reader))}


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


STATS_CSV_COLUMNS = ("average", "first9_average", "darts", "points", "visits", "highest_visit", "count_100",
                     "count_140", "count_180", "legs_won", "highest_finish", "best_leg_darts",
                     "checkout_chances", "checkout_rate")
MATCH_ONLY_CSV_COLUMNS = ("active_s",)
# F3.3c: nur am Ende ergänzt; Objekte (Zielfelder, Feldhäufigkeit) als JSON-Text.
EXTENDED_CSV_COLUMNS = ("first12_average", "first15_average", "single_dart_average", "checkout_attempts",
                        "checkout_hits", "checkout_dart_rate", "checkout_targets", "segment_counts")
_JSON_CSV_COLUMNS = ("checkout_targets", "segment_counts")


def _extended_cells(row: dict) -> list[str]:
    return [json.dumps(row[key], ensure_ascii=False, sort_keys=True) if key in _JSON_CSV_COLUMNS
            and key in row else _cell(row.get(key)) for key in EXTENDED_CSV_COLUMNS]


_FORMULA_START = ("=", "+", "-", "@", chr(9), chr(13))


def _cell(value) -> str:
    if value is None:
        return ""
    text = str(value)
    return "'" + text if text[:1] in _FORMULA_START else text  # CSV-Formelinjektion


def statistics_csv(stats: dict) -> str:
    """Kennzahlen je Leg und Match mit zusätzlichen Zeilen für explizite Teams."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(("scope", "leg", "set", "player") + STATS_CSV_COLUMNS + MATCH_ONLY_CSV_COLUMNS + EXTENDED_CSV_COLUMNS)
    def write_rows(scope, leg, set_number, rows, active=None):
        for name, row in rows:
            writer.writerow([_cell(v) for v in (scope, leg, set_number, name)]
                            + [_cell(row.get(key)) for key in STATS_CSV_COLUMNS] + [_cell(active)] + _extended_cells(row))

    for leg in stats["legs"]:
        write_rows("leg", leg["leg"], leg["set"], ((name, leg["players"][name]) for name in stats["players"]))
        write_rows("team_leg", leg["leg"], leg["set"], leg.get("teams", {}).items())
    active = stats.get("timing", {}).get("active_s")
    write_rows("match", "", "", ((name, stats["match"][name]) for name in stats["players"]), active)
    write_rows("team_match", "", "", stats.get("teams", {}).items(), active)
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
