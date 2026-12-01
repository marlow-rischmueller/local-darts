"""Statistik und Zeitverlauf aus dem Eventlog, mit Auswertung durch den Spielmodus."""

from .config import MatchConfig
from .state import GameState, MatchStatus, OperatingMode


def match_statistics(state, **options) -> dict:
    return state.config.spec.statistics(state, **options)


def _overlap(start: float, end: float, intervals: list[tuple[float, float]]) -> float:
    return sum(max(0.0, min(end, b) - max(start, a)) for a, b in intervals)


def match_timing(events) -> dict:
    """Spieldauer, Pause und aktive Zeit je Match und Wertungsabschnitt aus den Events (`Event.at`, Sekunden)."""
    return replay_with_timing(events)[1]


def replay_with_timing(events) -> tuple[GameState, dict]:
    """Liefert den korrigierten Endzustand und seine Zeiten aus demselben Replay."""
    events = list(events)
    state = GameState(MatchConfig.from_data(events[0].data))
    started_at = events[0].at
    ended_at = None
    pauses: list[tuple[float, float | None]] = []
    open_since = None
    milestones: list[float] = []
    won_count = 0
    for event in events:
        state.apply(event)
        if state.mode is OperatingMode.PAUSE:
            if open_since is None:
                open_since = event.at
        elif open_since is not None:
            pauses.append((open_since, event.at))
            open_since = None
        status = state.status()
        if status in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN):
            if ended_at is None:
                ended_at = event.at
        else:
            ended_at = None
        wins = sum(1 for visit in state.visits if visit.closed and visit.won)
        if wins > won_count:
            milestones.append(event.at)
        elif wins < won_count:
            del milestones[wins:]
        won_count = wins
    end = ended_at if ended_at is not None else events[-1].at
    if open_since is not None:
        pauses.append((open_since, end))
    clipped = [(min(a, end), min(b, end)) for a, b in pauses]
    paused = _overlap(started_at, end, clipped)
    duration = end - started_at
    timed_sections = state.config.spec.timed_sections
    sections = timed_sections(state, milestones, started_at, lambda a, b: _overlap(a, b, clipped)) if timed_sections else {}
    return state, {"started_at": started_at, "ended_at": ended_at, "duration_s": duration,
                   "paused_s": paused, "active_s": duration - paused, **sections}
