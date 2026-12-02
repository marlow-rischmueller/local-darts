"""STAT2: Vergleich mehrerer Profile und Head-to-Head zweier Profile (nur lesend, aus dem Ereignisverlauf)."""

from localdarts.game.modes.registry import DEFAULT_MODE
from localdarts.game.stats import match_statistics
from localdarts.storage.profiles import ProfileError

from .profile_stats import profile_statistics
from .stats_extended import AVERAGE_AXIS, EMPTY_MESSAGE, ratio, scan, utc_iso, x01_record

MAX_COMPARE = 8
H2H_LIMIT_MAX = 50

# Metadaten fuer die Oberflaeche: Beschriftung, Einheit, Richtung (hoeher/niedriger ist besser).
COMPARE_METRICS = [
    {"key": "average", "label": "3-Dart-Average", "unit": "Punkte", "better": "higher"},
    {"key": "first9_average", "label": "First-9-Average", "unit": "Punkte", "better": "higher"},
    {"key": "win_rate", "label": "Siegquote (Matches)", "unit": "Anteil 0-1", "better": "higher"},
    {"key": "leg_win_rate", "label": "Siegquote (Legs)", "unit": "Anteil 0-1", "better": "higher"},
    {"key": "checkout_rate", "label": "Checkout-Quote (Legs)", "unit": "Anteil 0-1", "better": "higher"},
    {"key": "checkout_dart_rate", "label": "Doppelquote (Checkout-Darts)", "unit": "Anteil 0-1", "better": "higher"},
    {"key": "highest_finish", "label": "Hoechstes Finish", "unit": "Punkte", "better": "higher"},
    {"key": "best_leg_darts", "label": "Bestes Leg", "unit": "Darts", "better": "lower"},
    {"key": "darts_per_leg", "label": "Darts je Leg", "unit": "Darts", "better": "lower"},
    {"key": "count_60_plus", "label": "60+", "unit": "Aufnahmen", "better": "higher"},
    {"key": "count_100_plus", "label": "100+", "unit": "Aufnahmen", "better": "higher"},
    {"key": "count_140_plus", "label": "140+", "unit": "Aufnahmen", "better": "higher"},
    {"key": "count_180", "label": "180er", "unit": "Aufnahmen", "better": "higher"},
    {"key": "bust_rate", "label": "Bust-Quote", "unit": "Anteil 0-1", "better": "lower"},
    {"key": "bull_rate", "label": "Bull-Quote", "unit": "Anteil 0-1", "better": "higher"},
    {"key": "playtime_s", "label": "Spielzeit", "unit": "Sekunden", "better": None},
]


def _names(store) -> dict[str, str]:
    return {row["profile_id"]: row["name"] for row in store.list_profiles(include_archived=True)}


def compare_statistics(store, profile_ids: list[str], mode: str, lower: float, upper: float) -> dict:
    names = _names(store)
    if any(pid not in names for pid in profile_ids):
        raise ProfileError("profile_not_found")
    profiles = []
    for pid in profile_ids:
        full = profile_statistics(store, pid, mode, lower, upper)
        ext = full["extended"]
        x01m = full["modes"].get(DEFAULT_MODE, {}).get("metrics") or {}
        profiles.append({
            "profile_id": pid, "name": names[pid],
            "totals": full["totals"],
            "metrics": {
                "average": full["average"], "first9_average": full["first9_average"],
                "win_rate": ext["results"]["win_rate"], "leg_win_rate": ext["legs"]["win_rate"],
                "checkout_rate": full["checkout_rate"], "checkout_dart_rate": ext["checkout"]["dart_rate"],
                "highest_finish": x01m.get("highest_finish"),
                "best_leg_darts": x01m.get("best_leg_darts"),
                "darts_per_leg": x01m.get("darts_per_leg"),
                "count_60_plus": ext["visit_scores"]["count_60_plus"],
                "count_100_plus": ext["visit_scores"]["count_100_plus"],
                "count_140_plus": ext["visit_scores"]["count_140_plus"],
                "count_180": ext["visit_scores"]["count_180"],
                "bust_rate": x01m.get("bust_rate"),
                "bull_rate": ext["bull"]["rate"],
                "playtime_s": full["totals"]["match_seconds"]["sum"],
            },
            "results": ext["results"], "legs": ext["legs"], "sets": ext["sets"],
            "average_history": ext["average_history"],
            "message": ext["message"] if not full["totals"]["matches"] else None,
        })
    return {"mode": mode, "metrics": COMPARE_METRICS, "profiles": profiles,
            "message": None if any(p["totals"]["matches"] for p in profiles) else EMPTY_MESSAGE}


def _side(records: list[dict]) -> dict:
    rows = [r["row"] for r in records]
    points, darts = sum(r["points"] for r in rows), sum(r["darts"] for r in rows)
    first_points, first_darts = sum(r["first9_points"] for r in rows), sum(r["first9_darts"] for r in rows)
    finishes = [r["highest_finish"] for r in rows if r["highest_finish"] is not None]
    return {"average": ratio(3 * points, darts), "first9_average": ratio(3 * first_points, first_darts),
            "darts": darts, "points": points, "count_180": sum(r["count_180"] for r in rows),
            "count_140_plus": sum(s >= 140 for r in records for s in r["visit_points"]),
            "highest_finish": max(finishes, default=None)}


def head_to_head(store, a: str, b: str, mode: str, lower: float, upper: float, limit: int = 10) -> dict:
    names = _names(store)
    if a not in names or b not in names:
        raise ProfileError("profile_not_found")
    matches = []
    with store.read_snapshot() as reader:
        for match_id, player_a, version, game, timing in scan(reader, a, mode, lower, upper):
            config = game.config
            player_b = next((name for name, pid in (config.profiles or {}).items() if pid == b), None)
            team_a = config.team_for(player_a)
            if player_b is None or config.team_for(player_b) == team_a:
                continue  # b nicht dabei oder im selben Team: keine Begegnung
            winner_team = game.scoreboard.winner
            winner = "a" if winner_team == team_a else "b" if winner_team == config.team_for(player_b) else "other"
            entry = {"match_id": match_id, "ended_at": timing["ended_at"], "mode": version, "winner": winner,
                     "a": None, "b": None, "players": {"a": player_a, "b": player_b}}
            if version == DEFAULT_MODE:
                stats = match_statistics(game, include_first9_totals=True)
                entry["a"] = x01_record(match_id, player_a, game, timing, stats)
                entry["b"] = x01_record(match_id, player_b, game, timing, stats)
            matches.append(entry)
    matches.sort(key=lambda m: (m["ended_at"], m["match_id"]))
    x01 = [m for m in matches if m["a"] is not None]
    recent = [{
        "match_id": m["match_id"], "date": utc_iso(m["ended_at"]), "mode": m["mode"], "winner": m["winner"],
        "players": m["players"],
        "result": None if m["a"] is None else {
            "legs": {"a": m["a"]["legs_won"], "b": m["b"]["legs_won"]},
            "sets": {"a": m["a"]["sets_won"], "b": m["b"]["sets_won"]},
            "average": {"a": m["a"]["row"]["average"], "b": m["b"]["row"]["average"]},
        },
    } for m in reversed(matches[-limit:])]
    return {
        "mode": mode, "a": {"profile_id": a, "name": names[a]}, "b": {"profile_id": b, "name": names[b]},
        "message": None if matches else "Noch keine gemeinsamen Spiele im Zeitraum",
        "matches": {"total": len(matches), "a_wins": sum(m["winner"] == "a" for m in matches),
                    "b_wins": sum(m["winner"] == "b" for m in matches),
                    "other": sum(m["winner"] == "other" for m in matches)},
        "legs": {"a": sum(m["a"]["legs_won"] for m in x01), "b": sum(m["b"]["legs_won"] for m in x01)},
        "sets": {"a": sum(m["a"]["sets_won"] for m in x01), "b": sum(m["b"]["sets_won"] for m in x01)},
        "x01_matches": len(x01),
        "statistics": {"a": _side([m["a"] for m in x01]), "b": _side([m["b"] for m in x01])},
        "average_history": {
            "metric": "average", "axis": AVERAGE_AXIS, "series": {
                side: [{"match_id": m["match_id"], "date": utc_iso(m["ended_at"]), "value": m[side]["row"]["average"]}
                       for m in x01 if m[side]["row"]["average"] is not None]
                for side in ("a", "b")},
            "message": None if x01 else "Noch keine gemeinsamen X01-Spiele im Zeitraum",
        },
        "recent": recent,
    }
