"""Statistik abgeschlossener Profilpartien aus einer lesenden Datenbanksicht."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time

from localdarts.game import MatchStatus
from localdarts.game.modes.base import counted_darts
from localdarts.game.modes.registry import DEFAULT_MODE, mode_for
from localdarts.game.stats import match_statistics, replay_with_timing
from localdarts.training_goals import TRAINING_METRICS


def time_bound(value: str, *, end: bool = False) -> float:
    if not value:
        return float("inf") if end else float("-inf")
    if len(value) == 10:
        midnight = datetime.combine(date.fromisoformat(value), time(), UTC)
        return midnight.timestamp() + (86400 if end else 0)
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        raise ValueError("Zeitzone fehlt")
    return timestamp.timestamp()


def _ratio(numerator, denominator, digits=2):
    return round(numerator / denominator, digits) if denominator else None


def _top_fields(counts, limit):
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [{"field": field, "count": count} for field, count in ranked[:limit]]


class _X01Metrics:
    def __init__(self):
        self.busts = 0
        self.doubles = 0
        self.double_misses = 0
        self.checkout_doubles = Counter()
        self.fields = Counter()
        self.index_points = Counter()
        self.index_darts = Counter()
        self.scoring_points = 0
        self.scoring_darts = 0
        self.won_leg_darts = []
        self.rows = []

    def add(self, visits, match, player):
        row = match["match"][player]
        self.rows.append(row)
        self.fields.update(row["segment_counts"])
        self.won_leg_darts.extend(leg["players"][player]["darts"] for leg in match["legs"]
                                  if leg["winner"] == player)
        for visit, darts in visits:
            if darts:
                self._visit(visit.start_score, darts)
        return row["average"]

    def _visit(self, rest, darts):
        bust = darts[-1].bust
        before_170 = rest > 170
        self.busts += bust
        for dart in darts:
            points = 0 if bust else rest - dart.score_after
            self.index_points[dart.slot] += points
            self.index_darts[dart.slot] += 1
            if before_170:
                self.scoring_points += points
                self.scoring_darts += 1
            if dart.segment.multiplier == 2:
                self.doubles += 1
                if dart.checkout:
                    self.checkout_doubles[dart.segment.code] += 1
            elif dart.segment.multiplier == 0 and (rest == 50 or 0 < rest <= 40 and rest % 2 == 0):
                self.double_misses += 1
            rest = dart.score_after
            if not bust:
                before_170 = rest > 170

    def metrics(self, base, legs):
        attempts = self.doubles + self.double_misses
        visits = sum(row["visits"] for row in self.rows)
        finishes = (row["highest_finish"] for row in self.rows if row["highest_finish"] is not None)
        return {
            **base,
            "single_dart_averages": {index: _ratio(self.index_points[index], self.index_darts[index])
                                     for index in (1, 2, 3)},
            "average_to_170": _ratio(3 * self.scoring_points, self.scoring_darts),
            "darts_per_leg": _ratio(base["darts"], legs),
            "best_leg_darts": min(self.won_leg_darts, default=None),
            "worst_leg_darts": max(self.won_leg_darts, default=None),
            "highest_finish": max(finishes, default=None),
            "top_checkout_doubles": _top_fields(self.checkout_doubles, 3),
            "count_100": sum(row["count_100"] for row in self.rows),
            "count_140": sum(row["count_140"] for row in self.rows),
            "busts": self.busts,
            "bust_rate": _ratio(self.busts, visits, 4),
            "double_estimate": {"attempts": attempts, "hits": self.doubles,
                                "rate": _ratio(self.doubles, attempts, 4)},
            "top_fields": _top_fields({key: count for key, count in self.fields.items() if key != "MISS"}, 10),
        }


def _numeric_metrics(row, prefix=""):
    for key, value in row.items():
        name = f"{prefix}{key}"
        if type(value) in (int, float):
            yield name, value
        elif isinstance(value, dict):
            yield from _numeric_metrics(value, f"{name}.")


class _Totals:
    def __init__(self):
        self.matches = self.wins = self.legs = self.darts = 0
        self.match_seconds = self.leg_seconds = 0.0

    def add(self, timing, darts, won):
        self.matches += 1
        self.wins += won
        self.darts += darts
        self.match_seconds += timing["active_s"]
        legs = timing.get("legs", ())
        self.legs += len(legs)
        self.leg_seconds += sum(leg["active_s"] for leg in legs)

    def result(self):
        return {
            "matches": self.matches, "wins": self.wins, "legs": self.legs, "darts": self.darts,
            "match_seconds": {"sum": round(self.match_seconds, 2),
                              "average": _ratio(self.match_seconds, self.matches)},
            "leg_seconds": {"sum": round(self.leg_seconds, 2),
                            "average": _ratio(self.leg_seconds, self.legs)},
        }


def _utc_iso(at):
    return datetime.fromtimestamp(at, UTC).isoformat().replace("+00:00", "Z")


def _trend(points, metric):
    return {"metric": metric, "points": [
        {"date": _utc_iso(at), "value": row[metric]}
        for at, row in sorted(points, key=lambda match: match[0]) if row.get(metric) is not None
    ]}


def _mode_metrics(points):
    values = defaultdict(list)
    for _, row in points:
        for key, value in row.items():
            values[key].append(value)
    metric = next((key for key in ("average", "marks", "points", "best", "success_rate", "targets", "lives")
                   if key in values),
                  next(iter(values), None))
    metrics = {}
    for key, items in values.items():
        total = sum(items)
        metrics[key] = {"sum": round(total, 2), "average": _ratio(total, len(items)), "best": max(items)}
    return metrics, _trend(points, metric)


def _goal_progress(goal, matches):
    if goal is None:
        return None
    values = [row[goal["metric"]] for _, _, _, row in matches if row.get(goal["metric"]) is not None]
    if not values:
        return None
    target = goal["target"]
    if goal["direction"] == "gte":
        best = max(values)
        gap = target - best
    else:
        best = min(values)
        gap = best - target
    fraction = 1 if gap <= 0 else max(0, 1 - gap / max(abs(target), 1))
    return {"latest": values[-1], "best": best, "fraction": round(fraction, 4), "achieved": gap <= 0}


def _training_result(metrics, matches, goal):
    ordered = sorted(matches, key=lambda match: match[0])
    primary = next(iter(metrics))
    return {
        "history": [
            {"match_id": match_id, "ended_at": _utc_iso(at), "active_s": round(active_s, 2),
             "metric": primary, "value": row.get(primary)}
            for at, match_id, active_s, row in reversed(ordered)
        ],
        "goal_metrics": {name: {"min": minimum, "max": maximum, "step": step}
                         for name, (minimum, maximum, step) in metrics.items()},
        "goal": goal,
        "progress": _goal_progress(goal, ordered),
    }


def profile_statistics(store, profile_id: str, mode: str, lower: float, upper: float) -> dict:
    total = _Totals()
    totals = defaultdict(_Totals)
    points = defaultdict(list)
    training_matches = defaultdict(list)
    x01 = _X01Metrics()
    with store.read_snapshot() as reader:
        goals = reader.profile_prefs(profile_id).get("training_goals", {})
        for match_id, player in reader.profile_matches(profile_id):
            events = reader.load_events(match_id)
            version = events[0].data.get("rules_version", DEFAULT_MODE)
            if mode != "all" and version != mode:
                continue
            game, timing = replay_with_timing(events)
            if (game.status() is not MatchStatus.BEENDET or player in (game.config.bots or {})
                    or not lower <= timing["ended_at"] < upper):
                continue
            visits = [(visit, counted_darts(visit)) for visit in game.visits if visit.player == player]
            darts = sum(len(darts) for _, darts in visits)
            won = game.scoreboard.winner == game.config.team_for(player)
            total.add(timing, darts, won)
            totals[version].add(timing, darts, won)
            if version == DEFAULT_MODE:
                match = match_statistics(game, include_first9_totals=True)
                row = {"average": x01.add(visits, match, player)}
            else:
                match_row = match_statistics(game)["match"][player]
                row = dict(_numeric_metrics(match_row))
                if version in TRAINING_METRICS:
                    training_row = row
                    if version == "highscore-v1":
                        progress = match_row["progress"]
                        training_row = {**row, "points": progress[-1] if progress else None}
                    training_matches[version].append(
                        (timing["ended_at"], match_id, timing["active_s"], training_row)
                    )
            points[version].append((timing["ended_at"], row))

    base = mode_for(DEFAULT_MODE).profile_statistics(x01.rows)
    modes = {}
    for version, mode_points in points.items():
        if version == DEFAULT_MODE:
            metrics, trend = x01.metrics(base, totals[version].legs), _trend(mode_points, "average")
        else:
            metrics, trend = _mode_metrics(mode_points)
        modes[version] = {"totals": totals[version].result(), "metrics": metrics, "trend": trend}
    training = {
        version: _training_result(metrics, training_matches[version], goals.get(version))
        for version, metrics in TRAINING_METRICS.items() if mode in ("all", version)
    }
    # Die bisherigen Felder bleiben als X01-Kurzstatistik verfügbar.
    return {"profile_id": profile_id, **base, "totals": total.result(), "modes": modes, "training": training}
