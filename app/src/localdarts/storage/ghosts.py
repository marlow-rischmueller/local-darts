"""Quell-Legs aus dem korrigierten Stand der gespeicherten X01-Partien auswählen."""

from localdarts.game import EventType, MatchConfig
from localdarts.game.modes.base import counted_darts
from localdarts.game.modes.registry import DEFAULT_MODE
from localdarts.game.state import GameState


class NoMatchingGhostLeg(Exception):
    pass


def select_legs(reader, profile_id: str, rules: dict, limit: int) -> list[dict]:
    candidates = []
    for match_id, player in reader.profile_matches(profile_id):
        events = reader.load_events(match_id)
        if events[0].data.get("rules_version", DEFAULT_MODE) != DEFAULT_MODE:
            continue
        config = MatchConfig.from_data(events[0].data)
        if any(config.options[key] != rules[key] for key in ("start_score", "in_rule", "out_rule")):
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
        teammate_darts = False
        team = config.team_for(player)
        for visit in state.visits:
            if not visit.closed:
                break
            if visit.player == player:
                visits.append([dart.segment.code for dart in counted_darts(visit)])
            elif config.teams is not None and config.team_for(visit.player) == team:
                teammate_darts |= bool(counted_darts(visit))
            if visit.won:
                if visit.player == player and not teammate_darts:
                    darts = sum(map(len, visits))
                    key = (darts, -finalized[visit.visit_id], match_id, -leg)
                    candidates.append((key, {"match_id": match_id, "leg": leg, "visits": visits}))
                leg += 1
                visits = []
                teammate_darts = False
    candidates.sort(key=lambda candidate: candidate[0])
    return [leg for _, leg in candidates[:limit]]
