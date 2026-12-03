"""STAT2: erweiterte X01-Kennzahlen, Zeitraum-Voreinstellungen und Verlaufsreihen.

Alles wird aus dem Ereignisverlauf neu berechnet (STAT-010); es wird nichts zusätzlich gespeichert.
Formeln: docs/schnittstellen/STAT2-statistik.md (Quelle: Anforderungen v0.2, 08_Statistikformeln, Abschnitt 2).
"""

from collections import Counter
from datetime import UTC, datetime

from localdarts.game import MatchStatus
from localdarts.game.modes.base import counted_darts
from localdarts.game.modes.registry import DEFAULT_MODE
from localdarts.game.modes.x01 import START_SCORES
from localdarts.game.stats import replay_with_timing

PERIODS = {"all": None, "365d": 365, "90d": 90, "30d": 30, "7d": 7}
EMPTY_MESSAGE = "Noch keine Spiele im Zeitraum"
AVERAGE_AXIS = {"x": "Spiel (Datum)", "y": "3-Dart-Average (Punkte)",
                "x_unit": "Datum (UTC)", "y_unit": "Punkte je 3 Darts"}


def period_bounds(period: str, now: float) -> tuple[float, float]:
    """Voreinstellung -> (von inklusive, bis exklusive) in Sekunden; `now` kommt aus der Server-Uhr."""
    if period not in PERIODS:
        raise ValueError("Unbekannter Zeitraum")
    days = PERIODS[period]
    return (float("-inf") if days is None else now - days * 86400, float("inf"))


def ratio(numerator, denominator, digits=2):
    return round(numerator / denominator, digits) if denominator else None


def utc_iso(at: float) -> str:
    return datetime.fromtimestamp(at, UTC).isoformat().replace("+00:00", "Z")


def scan(reader, profile_id: str, mode: str, lower: float, upper: float):
    """Abgeschlossene, gefilterte Partien eines Profils: (match_id, Spielername, Modus, Spiel, Zeiten)."""
    for match_id, player in reader.profile_matches(profile_id):
        events = reader.load_events(match_id)
        version = events[0].data.get("rules_version", DEFAULT_MODE)
        if mode != "all" and version != mode:
            continue
        game, timing = replay_with_timing(events)
        if (game.status() is not MatchStatus.BEENDET or player in (game.config.bots or {})
                or not lower <= timing["ended_at"] < upper):
            continue
        if version == DEFAULT_MODE:
            starts = set(game.config.x01_start_by_team.values())
            if len(starts) != 1 or not starts <= set(START_SCORES):
                continue
        yield match_id, player, version, game, timing


def x01_record(match_id, player, game, timing, match, visits=None) -> dict:
    """Kennzahlen eines Spielers in einer beendeten X01-Partie (Rohwerte, aggregierbar)."""
    config = game.config
    team = config.team_for(player)
    if visits is None:
        visits = [(visit, counted_darts(visit)) for visit in game.visits if visit.player == player]
    decided = [config.team_for(leg["winner"]) for leg in match["legs"] if leg["winner"] is not None]
    sets = game.scoreboard.sets
    profiles = config.profiles or {}
    return {
        "match_id": match_id,
        "ended_at": timing["ended_at"],
        "won": game.scoreboard.winner == team,
        "legs_won": decided.count(team),
        "legs_lost": len(decided) - decided.count(team),
        "sets_won": sets.get(team, 0),
        "sets_lost": sum(count for name, count in sets.items() if name != team),
        # Netto-Visitpunkte: Bust zaehlt 0 (Formel-Spezifikation Abschnitt 2).
        "visit_points": [0 if darts[-1].bust else visit.start_score - darts[-1].score_after
                         for visit, darts in visits if darts],
        "vs_bots": bool(config.bots),
        "opponents": sorted(pid for name, pid in profiles.items()
                            if pid is not None and config.team_for(name) != team),
        "row": match["match"][player],
    }


def _board_key(code: str):
    if code == "MISS":
        return (9, 0, 0)
    kind = "SDT".index(code[0])
    number = int(code[1:])
    return (1 if number == 25 else 0, kind, number)


def _ring_counts(counts: Counter) -> dict:
    return {
        "single": sum(n for c, n in counts.items() if c[0] == "S" and c != "S25"),
        "double": sum(n for c, n in counts.items() if c[0] == "D" and c != "D25"),
        "triple": sum(n for c, n in counts.items() if c[0] == "T"),
        "outer_bull": counts["S25"], "inner_bull": counts["D25"], "miss": counts["MISS"],
    }


def aggregate(records: list[dict]) -> dict:
    """Aggregiert X01-Rekorde zu den erweiterten Kennzahlen eines Profils (leer -> Nullwerte mit Klartext)."""
    wins = sum(r["won"] for r in records)
    legs_won, legs_lost = sum(r["legs_won"] for r in records), sum(r["legs_lost"] for r in records)
    scores = [points for r in records for points in r["visit_points"]]
    counts, targets = Counter(), {}
    for r in records:
        counts.update(r["row"]["segment_counts"])
        for target, item in r["row"]["checkout_targets"].items():
            entry = targets.setdefault(target, {"attempts": 0, "hits": 0})
            entry["attempts"] += item["attempts"]
            entry["hits"] += item["hits"]
    darts = sum(counts.values())
    doubles = {code: {**item, "rate": ratio(item["hits"], item["attempts"], 4)}
               for code, item in sorted(targets.items(), key=lambda kv: _board_key(kv[0])) if code[0] == "D"}
    attempts, hits = sum(t["attempts"] for t in targets.values()), sum(t["hits"] for t in targets.values())
    bull_hits = counts["S25"] + counts["D25"]
    history = sorted(records, key=lambda r: (r["ended_at"], r["match_id"]))
    return {
        "message": None if records else EMPTY_MESSAGE,
        "results": {"matches": len(records), "wins": wins, "losses": len(records) - wins,
                    "win_rate": ratio(wins, len(records), 4)},
        "legs": {"won": legs_won, "lost": legs_lost, "win_rate": ratio(legs_won, legs_won + legs_lost, 4)},
        "sets": {"won": sum(r["sets_won"] for r in records), "lost": sum(r["sets_lost"] for r in records)},
        "matches_vs_bots": sum(r["vs_bots"] for r in records),
        "visit_scores": {
            "count_60_plus": sum(s >= 60 for s in scores), "count_100_plus": sum(s >= 100 for s in scores),
            "count_140_plus": sum(s >= 140 for s in scores), "count_180": sum(s == 180 for s in scores),
            "buckets": {"60_99": sum(60 <= s < 100 for s in scores), "100_139": sum(100 <= s < 140 for s in scores),
                        "140_179": sum(140 <= s < 180 for s in scores), "180": sum(s == 180 for s in scores)},
        },
        "checkout": {"dart_attempts": attempts, "dart_hits": hits, "dart_rate": ratio(hits, attempts, 4),
                     "doubles": doubles},
        "bull": {"darts": darts, "outer": counts["S25"], "inner": counts["D25"], "hits": bull_hits,
                 "rate": ratio(bull_hits, darts, 4)},
        "distribution": {
            "darts": darts, "rings": _ring_counts(counts),
            "segments": [{"segment": code, "count": n, "share": ratio(n, darts, 4)}
                         for code, n in sorted(counts.items(), key=lambda kv: _board_key(kv[0]))],
        },
        "average_history": {
            "metric": "average", "axis": AVERAGE_AXIS, "message": None if records else EMPTY_MESSAGE,
            "points": [{"match_id": r["match_id"], "date": utc_iso(r["ended_at"]), "value": r["row"]["average"],
                        "first9_average": r["row"]["first9_average"], "won": r["won"]}
                       for r in history if r["row"]["average"] is not None],
        },
    }
