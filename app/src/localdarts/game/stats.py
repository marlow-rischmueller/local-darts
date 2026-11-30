"""Basisstatistik (F3.3): reine Funktion des gefalteten Spielzustands.

Keine Uhr, kein I/O, keine neuen Events. Quelle sind `GameState.visits`; Korrekturen,
entfernte und entwertete Darts sind dort bereits berücksichtigt. Gezählt werden
geschlossene Visits sowie die Darts des offenen Visits.

Definitionen:
- Dart zählt, wenn er weder `removed` noch `voided` ist.
- Visit-Punkte = Startrest minus Rest nach dem letzten gezählten Dart. Bust-Visit: 0
  Punkte, Darts zählen; Punkte vor erfülltem Double-In: 0.
- Average = 3 * Punkte / Darts (2 Nachkommastellen); First 9 = erste drei Visits des
  Spielers im Leg.
- count_100 / count_140 zählen kumulativ (Visit >= 100 bzw. >= 140), count_180 genau 180.
- Finish-Möglichkeit: Visit mit Startrest <= 170, der laut `checkout_hint` mit drei Darts
  lösbar ist (oder tatsächlich zum Leg-Sieg führte); Checkout-Quote = gewonnene Legs / Möglichkeiten.

F3.3c (Version 3): erweiterte Kennzahlen je Spieler.
- First 12 / First 15: wie First 9 mit den ersten 4 bzw. 5 Visits je Leg; Single-Dart-Average = Punkte / Darts.
- Checkout-Versuch: gezählter Dart, vor dem der Rest mit genau einem Dart beendbar ist
  (`checkout_hint(rest, 1, out_rule)`); Treffer = Dart, der das Leg gewinnt; Quote = Treffer / Versuche.
- `checkout_targets`: {Zielfeld: {"attempts", "hits"}}; `segment_counts`: gezählte Darts je Feldcode.

F3.3b (Version 2): Heatmap und Spieldauer.
- Heatmap je Spieler: Board-Lage (mm) jedes gezählten Darts, korrigierte Lage vor erkannter; Darts ohne
  Lage zählen in `without_position`.
- `match_timing(events)`: Dauer aus `Event.at` (Sekunden als float). Keine Uhr: ohne Spielende zählt das
  letzte Event. Pause = Intervall zwischen MODE_CHANGED nach PAUSE und dem nächsten Moduswechsel (offene
  Pause läuft bis Ende bzw. letztem Event). Leg-Grenze = Event, das einen Visit mit Sieg schließt;
  nur abgeschlossene Legs werden aufgeführt.
"""

from collections.abc import Iterable
from itertools import accumulate

from .checkout_hint import checkout_hint
from .config import COUNT_UP_VERSION, MatchConfig
from .scoring import SLOTS_PER_VISIT
from .state import GameState, MatchStatus, OperatingMode

STATS_VERSION = 3
_MAX_FINISH = 170
_FIRST_NINE_VISITS = 3
_FIRST_TWELVE_VISITS = 4
_FIRST_FIFTEEN_VISITS = 5


def _counted(visit) -> list:
    return [dart for dart in visit.darts if not dart.removed and not dart.voided]


def _visit_points(visit, counted: list) -> int:
    return visit.start_score - counted[-1].score_after if counted else 0


def _average(points: int, darts: int) -> float | None:
    return round(3 * points / darts, 2) if darts else None


def _checkout_rate(won: int, chances: int) -> float | None:
    return round(won / chances, 4) if chances else None


def _extended(entries: list[dict]) -> dict:
    darts = sum(entry["darts"] for entry in entries)
    points = sum(entry["points"] for entry in entries)
    targets: dict[str, dict] = {}
    counts: dict[str, int] = {}
    for entry in entries:
        for code in entry["segments"]:
            counts[code] = counts.get(code, 0) + 1
        for target, hit in entry["attempts"]:
            item = targets.setdefault(target, {"attempts": 0, "hits": 0})
            item["attempts"] += 1
            item["hits"] += int(hit)
    attempts = sum(item["attempts"] for item in targets.values())
    hits = sum(item["hits"] for item in targets.values())
    return {
        "first12_average": _first_average(entries, _FIRST_TWELVE_VISITS),
        "first15_average": _first_average(entries, _FIRST_FIFTEEN_VISITS),
        "single_dart_average": round(points / darts, 2) if darts else None,
        "checkout_attempts": attempts,
        "checkout_hits": hits,
        "checkout_dart_rate": round(hits / attempts, 4) if attempts else None,
        "checkout_targets": dict(sorted(targets.items())),
        "segment_counts": dict(sorted(counts.items())),
    }


def _first_average(entries: list[dict], visits: int) -> float | None:
    chosen = entries_first_visits(entries, visits)
    return _average(sum(e["points"] for e in chosen), sum(e["darts"] for e in chosen))


def _dart_facts(visit, counted: list, out_rule) -> tuple[list[str], list[tuple[str, bool]]]:
    """Feldcodes der gezählten Darts und Ein-Dart-Checkout-Versuche (Zielfeld, Treffer)."""
    attempts = []
    rest = visit.start_score
    for dart in counted:
        hint = checkout_hint(rest, 1, out_rule)
        if hint is not None:
            attempts.append((hint[0], bool(dart.checkout)))
        rest = dart.score_after
    return [dart.segment.code for dart in counted], attempts


def _metrics(entries: list[dict], out_rule, *, include_first9_totals: bool = False) -> dict:
    """Kennzahlen aus den Visit-Einträgen eines Spielers (Wurfreihenfolge) in einem Umfang."""
    darts = sum(entry["darts"] for entry in entries)
    points = sum(entry["points"] for entry in entries)
    first = entries_first_nine(entries)
    first_points = sum(entry["points"] for entry in first)
    first_darts = sum(entry["darts"] for entry in first)
    won = [entry for entry in entries if entry["won"]]
    chances = sum(
        1 for entry in entries
        if entry["won"] or (entry["start"] <= _MAX_FINISH
                            and checkout_hint(entry["start"], SLOTS_PER_VISIT, out_rule) is not None)
    )
    leg_darts = {}
    for entry in entries:
        leg_darts[entry["leg"]] = leg_darts.get(entry["leg"], 0) + entry["darts"]
    metrics = {
        "average": _average(points, darts),
        "first9_average": _average(first_points, first_darts),
        "darts": darts,
        "points": points,
        "visits": len(entries),
        "highest_visit": max((entry["points"] for entry in entries), default=0),
        "count_100": sum(entry["points"] >= 100 for entry in entries),
        "count_140": sum(entry["points"] >= 140 for entry in entries),
        "count_180": sum(entry["points"] == 180 for entry in entries),
        "legs_won": len(won),
        "highest_finish": max((entry["points"] for entry in won), default=None),
        "best_leg_darts": min((leg_darts[entry["leg"]] for entry in won), default=None),
        "checkout_chances": chances,
        "checkout_rate": _checkout_rate(len(won), chances),
        **_extended(entries),
    }
    if include_first9_totals:
        metrics.update(first9_points=first_points, first9_darts=first_darts)
    return metrics


def entries_first_nine(entries: list[dict]) -> list[dict]:
    """Die ersten drei Visits je Leg (Einträge eines Spielers, Wurfreihenfolge)."""
    return entries_first_visits(entries, _FIRST_NINE_VISITS)


def entries_first_visits(entries: list[dict], visits: int) -> list[dict]:
    """Die ersten `visits` Visits je Leg (Einträge eines Spielers, Wurfreihenfolge)."""
    seen: dict[int, int] = {}
    chosen = []
    for entry in entries:
        seen[entry["leg"]] = seen.get(entry["leg"], 0) + 1
        if seen[entry["leg"]] <= visits:
            chosen.append(entry)
    return chosen


def _count_up_statistics(state: GameState) -> dict:
    config = state.config
    visits_by_player = {name: [] for name in config.players}
    visits_by_team = {name: [] for name in config.team_names}
    for visit in state.visits:
        counted = _counted(visit)
        if visit.closed or counted:
            points = counted[-1].score_after - visit.start_score if counted else 0
            visits_by_player[visit.player].append(points)
            visits_by_team[config.team_for(visit.player)].append(points)

    def scope(visits):
        return {
            name: {"average": round(sum(points) / len(points), 2) if points else None,
                   "progress": list(accumulate(points))}
            for name, points in visits.items()
        }

    result = {
        "stats_version": STATS_VERSION,
        "match_id": config.match_id,
        "players": list(config.players),
        "match": scope(visits_by_player),
        "legs": [],
    }
    if config.teams is not None:
        result["teams"] = scope(visits_by_team)
    return result


def match_statistics(state, *, include_first9_totals: bool = False) -> dict:
    """Statistik für Match und je Leg aus einem `GameState`; verändert den Zustand nicht."""
    config = state.config
    if config.rules_version == COUNT_UP_VERSION:
        return _count_up_statistics(state)
    players = list(config.players)
    leg, set_number, leg_in_set = 1, 1, 1
    set_legs = dict.fromkeys(config.team_names, 0)
    entries: list[dict] = []
    heatmap = {name: {"points": [], "without_position": 0} for name in players}
    leg_info: dict[int, dict] = {}
    for visit in state.visits:
        team = config.team_for(visit.player)
        counted = _counted(visit)
        for dart in counted:
            _heat_dart(heatmap[visit.player], dart, leg)
        if counted:
            info = leg_info.setdefault(leg, {"leg": leg, "set": set_number, "leg_in_set": leg_in_set,
                                             "winner": None})
            segments, attempts = _dart_facts(visit, counted, config.out_rule)
            entries.append({
                "segments": segments, "attempts": attempts,
                "player": visit.player, "team": team, "leg": leg, "start": visit.start_score,
                "darts": len(counted), "points": _visit_points(visit, counted),
                "won": visit.closed and visit.won,
            })
            if visit.closed and visit.won:
                info["winner"] = visit.player
        if visit.closed and visit.won:
            leg_info.setdefault(leg, {"leg": leg, "set": set_number, "leg_in_set": leg_in_set,
                                      "winner": visit.player})
            set_legs[team] += 1
            leg += 1
            if set_legs[team] >= config.legs_to_win_set:
                set_legs = dict.fromkeys(config.team_names, 0)
                set_number += 1
                leg_in_set = 1
            else:
                leg_in_set += 1

    def scope(selected: list[dict], key, names, *, first9_totals: bool = False) -> dict:
        return {
            name: _metrics([e for e in selected if e[key] == name], config.out_rule,
                           include_first9_totals=first9_totals)
            for name in names
        }

    legs = []
    for info in leg_info.values():
        selected = [entry for entry in entries if entry["leg"] == info["leg"]]
        row = {**info, "players": scope(selected, "player", players)}
        if config.teams is not None:
            row["teams"] = scope(selected, "team", config.team_names)
        legs.append(row)
    result = {
        "stats_version": STATS_VERSION,
        "match_id": config.match_id,
        "players": players,
        "match": scope(entries, "player", players, first9_totals=include_first9_totals),
        "legs": legs,
        "heatmap": heatmap,
    }
    if config.teams is not None:
        result["teams"] = scope(entries, "team", config.team_names, first9_totals=include_first9_totals)
    return result


def aggregate_profile_statistics(matches: Iterable[dict]) -> dict:
    """Addiert die Rohzähler der Matchstatistiken und rundet erst die Quoten der Summe."""
    totals = dict.fromkeys(("points", "darts", "first9_points", "first9_darts", "legs_won",
                            "checkout_chances", "count_180"), 0)
    count = 0
    for row in matches:
        for key in totals:
            totals[key] += row[key]
        count += 1
    return {
        **totals,
        "matches": count,
        "average": _average(totals["points"], totals["darts"]),
        "first9_average": _average(totals["first9_points"], totals["first9_darts"]),
        "checkout_rate": _checkout_rate(totals["legs_won"], totals["checkout_chances"]),
    }


def _heat_dart(entry: dict, dart, leg: int) -> None:
    position = dart.corrected_position if dart.corrected_position is not None else dart.position
    if position is None or len(position) < 2:
        entry["without_position"] += 1
    else:
        entry["points"].append({"x": float(position[0]), "y": float(position[1]), "leg": leg,
                                "segment": dart.segment.code})


def _overlap(start: float, end: float, intervals: list[tuple[float, float]]) -> float:
    return sum(max(0.0, min(end, b) - max(start, a)) for a, b in intervals)


def match_timing(events) -> dict:
    """Spieldauer, Pause und aktive Zeit je Match und Leg aus den Events (`Event.at`, Sekunden)."""
    events = list(events)
    state = GameState(MatchConfig.from_data(events[0].data))
    started_at = events[0].at
    ended_at = None
    pauses: list[tuple[float, float | None]] = []
    open_since = None
    leg_ends: list[float] = []
    won_count = 0
    for event in events:
        state.apply(event)
        if state.mode is OperatingMode.PAUSE:
            if open_since is None:
                open_since = event.at
        elif open_since is not None:
            pauses.append((open_since, event.at))
            open_since = None
        status = state.view().status
        if status in (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN):
            if ended_at is None:
                ended_at = event.at
        else:
            ended_at = None
        wins = sum(1 for visit in state.visits if visit.closed and visit.won)
        if wins > won_count:
            leg_ends.append(event.at)
        elif wins < won_count:
            del leg_ends[wins:]
        won_count = wins
    end = ended_at if ended_at is not None else events[-1].at
    if open_since is not None:
        pauses.append((open_since, end))
    clipped = [(min(a, end), min(b, end)) for a, b in pauses]
    paused = _overlap(started_at, end, clipped)
    duration = end - started_at
    legs = []
    previous = started_at
    set_number = 1
    set_legs: dict[str, int] = {}
    won_visits = [visit for visit in state.visits if visit.closed and visit.won]
    for index, leg_end in enumerate(leg_ends):
        winner = state.config.team_for(won_visits[index].player)
        legs.append({"leg": index + 1, "set": set_number,
                     "active_s": (leg_end - previous) - _overlap(previous, leg_end, clipped)})
        previous = leg_end
        set_legs[winner] = set_legs.get(winner, 0) + 1
        if set_legs[winner] >= state.config.legs_to_win_set:
            set_legs = {}
            set_number += 1
    return {"started_at": started_at, "ended_at": ended_at, "duration_s": duration,
            "paused_s": paused, "active_s": duration - paused, "legs": legs}
