"""Lesende Meilensteine und Live-Bestwerte aus dem aktuellen Ereignisstand."""

from collections import Counter
from dataclasses import dataclass
from threading import Lock

from localdarts.game import MatchConfig, MatchStatus
from localdarts.game.events import EventType
from localdarts.game.modes.base import counted_darts
from localdarts.game.modes.registry import DEFAULT_MODE
from localdarts.game.state import GameState

from .stats_extended import utc_iso
from .tournaments import overview

LABELS = {
    'first_100': 'Erste 100+', 'first_140': 'Erste 140+', 'first_180': 'Erste 180',
    'first_finish_100': 'Erstes Finish 100+', 'highest_finish': 'Höchstes Finish',
    'best_leg': 'Bestes Leg (501)', 'nine_darter': '9-Darter (501)',
    'best_average': 'Bester Partie-Average', 'first_win': 'Erste gewonnene Partie',
    'first_tournament': 'Erstes gewonnenes Turnier',
    **{f'matches_{n}': f'{n} gewertete Partien' for n in (10, 50, 100, 500)},
}
BEST = {'highest_finish', 'best_average', 'best_leg'}


@dataclass
class MatchMilestones:
    match_id: str
    revision: int
    completed: bool
    ended_at: float
    profiles: tuple[str, ...]
    items: list[dict]


def match_milestones(events) -> MatchMilestones:
    """Ein Replay, anschließend persönliche Würfe und Einzel-Legs auswerten.

    Offene Aufnahmen zählen erst mit drei Darts, Stopp oder Checkout. Der
    Partie-Average und Siege zählen erst nach regulärem Partieabschluss.
    """
    config = MatchConfig.from_data(events[0].data)
    game = GameState(config)
    dart_times = {}
    ended_at = None
    for event in events:
        game.apply(event)
        if game.status() is MatchStatus.BEENDET:
            if ended_at is None:
                ended_at = event.at
        else:
            ended_at = None
        if event.type == EventType.DART_RECORDED:
            dart_times[event.data['dart_id']] = event.at
    completed = game.status() is MatchStatus.BEENDET
    result = MatchMilestones(config.match_id, game.revision, completed, ended_at or events[-1].at,
                             tuple(pid for pid in (config.profiles or {}).values() if pid), [])
    if (config.rules_version != DEFAULT_MODE or len(config.team_names) < 2 or config.bots
            or not config.profiles or any(not pid for pid in config.profiles.values())
            or game.status() not in (MatchStatus.LAEUFT, MatchStatus.BEENDET)):
        result.completed = False
        return result

    def add(pid, key, value, at, source, **extra):
        result.items.append({'profile_id': pid, 'key': key, 'value': value, 'at': at,
                             'match_id': config.match_id, 'source': source, **extra})

    points, darts, leg_darts = Counter(), Counter(), Counter()
    for visit in game.visits:
        counted = counted_darts(visit)
        pid = config.profiles[visit.player]
        team = config.team_for(visit.player)
        darts[pid] += len(counted)
        leg_darts[team] += len(counted)
        if counted:
            scored = visit.start_score - counted[-1].score_after
            points[pid] += scored
            at = dart_times[counted[-1].dart_id]
            settled = visit.closed or visit.stopped or visit.goal_reached or len(counted) == 3
            if settled:
                for threshold in (100, 140, 180):
                    if scored >= threshold:
                        add(pid, f'first_{threshold}', scored, at, counted[-1].dart_id)
            if visit.goal_reached:
                add(pid, 'highest_finish', scored, at, counted[-1].dart_id)
                if scored >= 100:
                    add(pid, 'first_finish_100', scored, at, counted[-1].dart_id)
                # Teamdarts ergeben keinen persönlichen Einzel-Leg-Rekord.
                members = [p for p in config.players if config.team_for(p) == team]
                if config.x01_start_by_team[team] == 501 and len(members) == 1:
                    add(pid, 'best_leg', leg_darts[team], at, counted[-1].dart_id, start_score=501)
                    if leg_darts[team] == 9:
                        add(pid, 'nine_darter', 9, at, counted[-1].dart_id, start_score=501)
        if visit.closed and visit.won:
            leg_darts.clear()
    if completed:
        for player, pid in config.profiles.items():
            if darts[pid]:
                add(pid, 'best_average', round(3 * points[pid] / darts[pid], 2), result.ended_at, 'match')
            if config.team_for(player) == game.scoreboard.winner:
                add(pid, 'first_win', 1, result.ended_at, 'match')
    return result


def _improves(item, previous):
    if previous is None:
        return True
    key = item['key']
    if key == 'best_leg':
        return item['value'] < previous['value']
    return key in BEST and item['value'] > previous['value']


def _select(items):
    chosen = {}
    for item in sorted(items, key=lambda row: (row['at'], row['match_id'], row['source'])):
        identity = (item['profile_id'], item['key'])
        if _improves(item, chosen.get(identity)):
            chosen[identity] = item
    return chosen


def _public(item):
    return {**{k: v for k, v in item.items() if k != 'at'},
            'label': LABELS[item['key']], 'date': utc_iso(item['at'])}


def _completed_items(matches):
    counts = Counter()
    items = []
    for result in sorted(matches, key=lambda row: (row.ended_at, row.match_id)):
        if not result.completed:
            continue
        items.extend(result.items)
        for pid in result.profiles:
            counts[pid] += 1
            count = counts[pid]
            if count in (10, 50, 100, 500):
                items.append({'profile_id': pid, 'key': f'matches_{count}', 'value': count,
                              'at': result.ended_at, 'match_id': result.match_id, 'source': 'match'})
    return items, counts


class MilestoneHistory:
    def __init__(self, store):
        self._store = store
        self._lock = Lock()
        self._matches = {}

    def _refresh(self, reader):
        versions = reader.competitive_x01_versions()
        self._matches = {
            mid: self._matches[mid] if mid in self._matches and self._matches[mid][0] == seq
            else (seq, match_milestones(reader.load_events(mid)))
            for mid, seq in versions
        }

    def _tournament_items(self, matches):
        items = []
        for tid in self._store.tournament_ids():
            tournament = overview(self._store, tid)
            participants = tournament['participants']
            if (tournament['status'] != 'finished' or not tournament['winner']
                    or not all(p.get('profile_id') for p in participants)):
                continue
            phases = tournament.get('phases', [tournament])
            played = [row for phase in phases for row in phase['pairings']
                      if row.get('match_id') and row.get('best_of', 1) != 0]
            if not played or any(row.get('result_changed') or row['match_id'] not in matches
                                 or not matches[row['match_id']].completed for row in played):
                continue
            last = max((matches[row['match_id']] for row in played), key=lambda r: (r.ended_at, r.match_id))
            pid = participants[tournament['winner'] - 1]['profile_id']
            items.append({'profile_id': pid, 'key': 'first_tournament', 'value': 1,
                          'at': last.ended_at, 'match_id': last.match_id, 'source': 'match', 'tournament_id': tid})
        return items

    def _items(self, *, exclude=None):
        matches = {mid: result for mid, (_, result) in self._matches.items() if mid != exclude}
        items, counts = _completed_items(matches.values())
        items.extend(self._tournament_items(matches))
        return _select(items), counts

    def profiles(self, profile_ids):
        with self._lock, self._store.lock:
            with self._store.read_snapshot() as reader:
                self._refresh(reader)
            chosen, counts = self._items()
            return {pid: {
                'matches': counts[pid],
                'achieved': [_public(chosen[pid, key]) for key in LABELS if (pid, key) in chosen],
                'next': [{'key': key, 'label': label} for key, label in LABELS.items() if (pid, key) not in chosen],
            } for pid in profile_ids}

    def live(self, match_id):
        with self._lock, self._store.lock:
            with self._store.read_snapshot() as reader:
                self._refresh(reader)
                current = self._matches.get(match_id)
                result = current[1] if current else match_milestones(reader.load_events(match_id))
            baseline, counts = self._items(exclude=match_id)
            eligible = current is not None
            items = list(result.items)
            # Meilensteine innerhalb der laufenden Partie sind vorläufig.
            if eligible and result.completed:
                for pid in result.profiles:
                    count = counts[pid] + 1
                    if count in (10, 50, 100, 500):
                        items.append({'profile_id': pid, 'key': f'matches_{count}', 'value': count,
                                      'at': result.ended_at, 'match_id': match_id, 'source': 'match'})
                all_matches = {mid: row for mid, (_, row) in self._matches.items()}
                items.extend(item for item in self._tournament_items(all_matches) if item['match_id'] == match_id)
            candidates = _select(items if eligible else [])
            return {'match_id': match_id, 'revision': result.revision, 'items': [
                _public(item) for identity, item in candidates.items() if _improves(item, baseline.get(identity))
            ]}
