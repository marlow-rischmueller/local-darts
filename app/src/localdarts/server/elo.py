"""Lesende X01-Auswertung für Profilstatistik und Handicap."""

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from threading import Lock

from localdarts.game import MatchStatus
from localdarts.game.elo import PROVISIONAL_MATCHES, RatedMatch, Rating, rate_matches
from localdarts.game.modes.base import counted_darts
from localdarts.game.stats import replay_with_timing

from .stats_extended import utc_iso

HANDICAP_WINDOW = 10
HANDICAP_MIN_MATCHES = 5


@dataclass(frozen=True)
class X01Result:
    rated_match: RatedMatch
    scoring: dict[str, tuple[int, int]]


def _x01_result(events) -> X01Result | None:
    game, timing = replay_with_timing(events)
    if game.status() is not MatchStatus.BEENDET:
        return None
    config = game.config
    board = game.scoreboard
    team_members = {team: [] for team in config.team_names}
    legs, points, darts = Counter(), Counter(), Counter()
    for player, pid in config.profiles.items():
        team_members[config.team_for(player)].append(pid)
    for visit in game.visits:
        if visit.closed and visit.won:
            legs[config.team_for(visit.player)] += 1
        counted = counted_darts(visit)
        if counted:
            points[visit.player] += visit.start_score - counted[-1].score_after
            darts[visit.player] += len(counted)
    starts = config.x01_start_by_team
    ranks = {team: (team != board.winner, -board.sets[team], -legs[team],
                    Fraction(board.scores[team], starts[team])) for team in team_members}
    places = {key: i for i, key in enumerate(sorted(set(ranks.values())), 1)}
    return X01Result(
        RatedMatch(config.match_id, timing["ended_at"],
                   tuple((places[ranks[team]], tuple(members)) for team, members in team_members.items())),
        {pid: (points[player], darts[player]) for player, pid in config.profiles.items() if darts[player]},
    )


class X01History:
    def __init__(self, store):
        self._store = store
        self._lock = Lock()
        self._matches: dict[str, tuple[int, X01Result | None]] = {}
        self._ratings: dict[str, Rating] = {}

    def _refresh(self):
        # Ereignisse sind append-only. Jede Korrektur erhöht seq. Test-Annotationen
        # werden bei jeder Abfrage im selben Snapshot wie die Ereignisse geprüft.
        with self._store.read_snapshot() as reader:
            versions = reader.competitive_x01_versions()
            cached = self._matches
            if len(cached) == len(versions) and all(mid in cached and cached[mid][0] == seq for mid, seq in versions):
                return
            matches = {}
            for mid, seq in versions:
                previous = cached.get(mid)
                matches[mid] = previous if previous is not None and previous[0] == seq else (
                    seq, _x01_result(reader.load_events(mid)))
        self._ratings = rate_matches(result.rated_match for _, result in matches.values() if result is not None)
        self._matches = matches

    def ratings(self, profile_ids, *, history=False) -> dict:
        with self._lock:
            self._refresh()
            result = {}
            for pid in profile_ids:
                rating = self._ratings.get(pid, Rating())
                count = len(rating.history)
                summary = {"value": round(rating.value), "matches": count, "provisional": count < PROVISIONAL_MATCHES}
                if history:
                    summary["points"] = [{"date": utc_iso(at), "value": round(value)} for at, value in rating.history]
                result[pid] = summary
            return result

    def recent_averages(self, profile_ids) -> dict[str, float]:
        with self._lock:
            self._refresh()
            results = sorted((result for _, result in self._matches.values() if result is not None),
                             key=lambda result: (result.rated_match.ended_at, result.rated_match.match_id), reverse=True)
        averages = {}
        for pid in profile_ids:
            points = darts = games = 0
            for result in results:
                if pid in result.scoring:
                    scored, counted = result.scoring[pid]
                    points += scored
                    darts += counted
                    games += 1
                    if games == HANDICAP_WINDOW:
                        break
            if games >= HANDICAP_MIN_MATCHES and points:
                averages[pid] = 3 * points / darts
        return averages
