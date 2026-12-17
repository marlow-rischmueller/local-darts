"""Quell-Legs aus dem korrigierten Stand der gespeicherten X01-Partien auswählen."""

from localdarts.game import EventType, MatchConfig
from localdarts.game.config import MAX_GHOST_DARTS_PER_LEG, MAX_GHOST_VISITS_PER_LEG
from localdarts.game.modes.base import counted_darts
from localdarts.game.modes.registry import DEFAULT_MODE
from localdarts.game.state import GameState

_MAX_SOURCE_MATCHES = 200


class NoMatchingGhostLeg(Exception):
    pass


def select_legs(reader, profile_id: str, rules: dict, limit: int) -> list[dict]:
    candidates = []
    for match_id, player in reader.recent_terminal_profile_matches(profile_id, _MAX_SOURCE_MATCHES):
        events = reader.load_events(match_id)
        started = events[0].data
        if started.get("rules_version", DEFAULT_MODE) != DEFAULT_MODE or "teams" in started:
            continue
        config = MatchConfig.from_data(started)
        if (config.x01_start_by_team[player] != rules["start_score"]
                or config.x01_rules_for_team(player) != (rules["in_rule"], rules["out_rule"])):
            continue
        state = GameState(config)
        finalized = {}
        for event in events:
            state.apply(event)
            if event.type == EventType.VISIT_FINALIZED:
                finalized[event.data["visit_id"]] = event.at
        if state.conflicts:
            continue

        leg = 1
        visits = []
        for visit in state.visits:
            if not visit.closed:
                break
            if visit.player == player and len(visits) <= MAX_GHOST_VISITS_PER_LEG:
                visits.append([dart.segment.code for dart in counted_darts(visit)])
            if visit.won:
                if visit.player == player and len(visits) <= MAX_GHOST_VISITS_PER_LEG:
                    darts = sum(map(len, visits))
                    if darts <= MAX_GHOST_DARTS_PER_LEG:
                        key = (darts, -finalized[visit.visit_id], match_id, -leg)
                        candidates.append((key, {"match_id": match_id, "leg": leg, "visits": visits}))
                leg += 1
                visits = []
    candidates.sort(key=lambda candidate: candidate[0])
    return [leg for _, leg in candidates[:limit]]
