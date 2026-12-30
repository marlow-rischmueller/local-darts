"""X01-Wertung und ihre versionierten Fach- und Kompatibilitätsregeln."""

from __future__ import annotations

from collections.abc import Iterable
from copy import copy
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import lru_cache
from itertools import product
from typing import Self

from ..dart import Segment, parse_segment
from .base import (
    ConfigField, DartView, FinishExample, MAX_PLAYERS, MatchView, ModeSpec, RulesView, SLOTS_PER_VISIT, STATS_VERSION, Visit,
)
from .base import counted_darts as _counted

START_SCORES = (301, 501, 701)
START_SCORE_FIELD = ConfigField("start_score", "Startwert", 501, minimum=2, maximum=100001)


class _FieldRule(Enum):
    """Gemeinsame Feldprüfung: Straight jedes punktende Feld, Double, Master Double oder Triple."""

    def accepts(self, segment: Segment) -> bool:
        if self.name == "DOUBLE":
            return segment.multiplier == 2
        if self.name == "MASTER":
            return segment.multiplier >= 2
        return segment.multiplier >= 1


class InRule(_FieldRule):
    STRAIGHT = "STRAIGHT"
    DOUBLE = "DOUBLE"
    MASTER = "MASTER"


class OutRule(_FieldRule):
    STRAIGHT = "STRAIGHT"
    DOUBLE = "DOUBLE"
    MASTER = "MASTER"


IN_RULE_FIELD = ConfigField("in_rule", "Eingang", InRule.STRAIGHT,
                            ((InRule.STRAIGHT, "Straight In"), (InRule.DOUBLE, "Double In"), (InRule.MASTER, "Master In")))
OUT_RULE_FIELD = ConfigField("out_rule", "Ausgang", OutRule.DOUBLE,
                             ((OutRule.STRAIGHT, "Straight Out"), (OutRule.DOUBLE, "Double Out"), (OutRule.MASTER, "Master Out")))


MAX_DARTS = 3

_TRIPLES = tuple(Segment(n, 3) for n in range(20, 0, -1))
_SINGLES = tuple(Segment(n, 1) for n in range(20, 0, -1))
_DOUBLES = tuple(Segment(n, 2) for n in range(20, 0, -1))
_BULL, _OUTER = Segment(25, 2), Segment(25, 1)

# Setup-/Allgemeinreihenfolge: Triple, Bull, Single, Outer Bull, Double.
_ORDER = _TRIPLES + (_BULL,) + _SINGLES + (_OUTER,) + _DOUBLES
_RANK = {segment: index for index, segment in enumerate(_ORDER)}
_STRAIGHT_GROUPS = (_SINGLES, (_OUTER,), _DOUBLES, _TRIPLES, (_BULL,))
_STRAIGHT_RANK = {segment: rank for rank, group in enumerate(_STRAIGHT_GROUPS) for segment in group}

# Übliche Abschlussdoppel (Reihenfolge: D20, D16, D8, dann gerade/ungerade nach Gebrauch).
_FINISH_DOUBLES = tuple(
    Segment(n, 2) for n in (20, 16, 8, 10, 12, 18, 4, 6, 14, 2, 1, 5, 9, 13, 15, 17, 3, 7, 11, 19)
) + (_BULL,)


def _finish_order(out_rule: OutRule) -> tuple[Segment, ...]:
    if out_rule is OutRule.DOUBLE:
        return _FINISH_DOUBLES
    if out_rule is OutRule.MASTER:
        return _FINISH_DOUBLES + _TRIPLES
    return tuple(_STRAIGHT_RANK)


def opening_checkout(rest: int, in_rule: InRule, out_rule: OutRule) -> Segment | None:
    """Ein Feld, das den Eingang öffnet und zugleich das Leg beendet."""
    if rest > 60:
        return None
    return next(
        (segment for segment in _finish_order(out_rule) if segment.points == rest and in_rule.accepts(segment)),
        None,
    )


@lru_cache(maxsize=None)
def _finals(out_rule: OutRule) -> dict[int, tuple[int, Segment]]:
    """Punktwert -> (Rang, bestes zulässiges Abschlussfeld)."""
    result: dict[int, tuple[int, Segment]] = {}
    for rank, segment in enumerate(_finish_order(out_rule)):
        result.setdefault(segment.points, (rank, segment))
    return result


@lru_cache(maxsize=None)
def _search(rest: int, darts: int, out_rule: OutRule) -> tuple[str, ...] | None:
    finals = _finals(out_rule)
    for count in range(1, darts + 1):
        best = None
        for setup in product(_ORDER, repeat=count - 1):
            remainder = rest - sum(segment.points for segment in setup)
            found = finals.get(remainder)
            if found is None:
                continue
            doubles = sum(segment.multiplier == 2 for segment in setup)
            odd = sum((seg.multiplier == 3 and seg.base < 10) or seg == _OUTER for seg in setup)
            setup_rank = tuple(_RANK[segment] for segment in setup)
            if out_rule is OutRule.STRAIGHT:
                # Nur die Feldart entscheidet vor dem Setup, nicht die Zahl des Abschlussfelds.
                key = (_STRAIGHT_RANK[found[1]], doubles, odd, setup_rank)
            else:
                key = (doubles, odd, found[0], setup_rank)
            if best is None or key < best[0]:
                best = (key, setup + (found[1],))
        if best is not None:
            return tuple(segment.code for segment in best[1])
    return None


def checkout_hint(rest: int, darts_left: int, out_rule: OutRule) -> tuple[str, ...] | None:
    """Vorschlag für `rest` mit höchstens `darts_left` Darts oder None (kein Checkout)."""
    if not isinstance(rest, int) or isinstance(rest, bool) or rest < 1:
        return None
    darts = min(int(darts_left), MAX_DARTS)
    if darts < 1 or rest > 60 * darts:
        return None
    return _search(rest, darts, out_rule)


@dataclass(frozen=True, kw_only=True)
class X01MatchView(MatchView):
    in_open: bool = False
    legs: dict[str, int] = field(default_factory=dict)
    sets: dict[str, int] = field(default_factory=dict)
    leg_number: int = 1
    set_number: int = 1
    provisional_checkout: bool = False
    provisional_bust: bool = False
    out_rule: OutRule = OutRule.DOUBLE
    checkout_hint: tuple[str, ...] | None = None
    ghost_sources: dict[str, dict] | None = field(default=None, metadata={"omit_none": True})
    start_scores: dict[str, int] | None = field(default=None, metadata={"omit_none": True})
    in_rules: dict[str, str] | None = field(default=None, metadata={"omit_none": True})
    out_rules: dict[str, str] | None = field(default=None, metadata={"omit_none": True})
    _ghost_leg: int = 0
    _ghost_visit: int = 0

    wire_fields = (
        "match_id", "status", "revision", "rules_version", "mode", "board", "armed",
        "current_player", "current_visit_id", "phase", "visit_start_score", "in_open", "darts",
        "scores", "legs", "sets", "leg_number", "set_number", "winner", "provisional_checkout",
        "provisional_bust", "warnings", "conflict_visit_ids", "visit_phases", "out_rule", "checkout_hint",
        "profiles", "bot_levels", "teams", "ghost_sources", "player_order", "start_scores", "in_rules", "out_rules",
    )


@dataclass(frozen=True)
class X01DartView(DartView):
    bust: bool = False
    checkout: bool = False

    wire_fields = (
        "dart_id", "slot", "visit_id", "player", "raw_segment", "segment", "source", "position",
        "uncertain", "corrected", "score_after", "bust", "checkout", "voided", "corrected_position", "removed", "effect",
    )


class X01Visit(Visit):
    """Bisherige Namen für Aufrufer von scoring.Visit."""

    @property
    def checkout(self) -> bool:
        return self.goal_reached

    @checkout.setter
    def checkout(self, value: bool) -> None:
        self.goal_reached = value

    @property
    def bust(self) -> bool:
        return self.stopped

    @bust.setter
    def bust(self, value: bool) -> None:
        self.stopped = value


class X01Rules:
    """Spielstand beim Durchlaufen der Visits."""

    reopen_on_correction = False

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.scores = config.x01_start_by_team
        self.in_open = dict.fromkeys(config.team_names, False)
        self.legs = dict.fromkeys(config.team_names, 0)
        self.sets = dict.fromkeys(config.team_names, 0)
        self.leg_number = 1
        self.set_number = 1
        self.legs_played = 0
        self.turn = 0
        self.winner: str | None = None

    def copy(self) -> Self:
        scoreboard = copy(self)
        scoreboard.scores = self.scores.copy()
        scoreboard.in_open = self.in_open.copy()
        scoreboard.legs = self.legs.copy()
        scoreboard.sets = self.sets.copy()
        return scoreboard

    @property
    def finished(self) -> bool:
        return self.winner is not None

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn, self.legs_played)

    def play(self, visit: Visit) -> None:
        """Wertet alle Darts des Visits; Rest und In-Status gelten danach vorläufig."""
        team = self.config.team_for(visit.player)
        in_rule, out_rule = self.config.x01_rules_for_team(team)
        start_rest, start_open = self.scores[team], self.in_open[team]
        rest, opened = start_rest, start_open
        visit.start_score = start_rest
        visit.goal_reached = visit.stopped = False

        slot = 0
        for index, dart in enumerate(visit.darts):
            if dart.removed:
                visit.darts[index] = replace(dart, slot=0, score_after=rest,
                                            bust=False, checkout=False, voided=False)
                continue
            slot += 1
            dart = replace(dart, slot=slot)
            if visit.goal_reached or visit.stopped:
                visit.darts[index] = replace(
                    dart, score_after=rest, bust=False, checkout=False, voided=True
                )
                continue
            opened = opened or in_rule.accepts(dart.segment)
            left = rest - dart.segment.points if opened else rest
            visit.goal_reached = left == 0 and out_rule.accepts(dart.segment)
            visit.stopped = not visit.goal_reached and self._is_dead_rest(left, out_rule)
            rest = start_rest if visit.stopped else left
            if visit.stopped:
                opened = start_open
            visit.darts[index] = replace(
                dart, score_after=rest, bust=visit.stopped, checkout=visit.goal_reached, voided=False
            )

        self.scores[team], self.in_open[team] = rest, opened

    def close(self, visit: Visit) -> None:
        """Übernimmt einen finalisierten Visit: Leg-Sieg oder nächster Spieler."""
        if visit.won:
            self._win_leg(self.config.team_for(visit.player))
        else:
            self.turn += 1

    @staticmethod
    def _is_dead_rest(left: int, out_rule: OutRule) -> bool:
        needs_field = out_rule is not OutRule.STRAIGHT
        return left <= 0 or (left == 1 and needs_field)

    def _win_leg(self, team: str) -> None:
        self.legs[team] += 1
        self.legs_played += 1
        if self.legs[team] < self.config.legs_to_win_set:
            self.leg_number += 1
        else:
            self.sets[team] += 1
            if self.sets[team] >= self.config.sets_to_win_match:
                self.winner = team
                return
            self.legs = dict.fromkeys(self.config.team_names, 0)
            self.leg_number = 1
            self.set_number += 1
        self.scores = self.config.x01_start_by_team
        self.in_open = dict.fromkeys(self.config.team_names, False)
        self.turn = self.legs_played  # feste Startfolge, unabhängig vom Sieger

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        team = self.config.team_for(visit.player)
        in_rule, out_rule = self.config.x01_rules_for_team(team)
        opened = self.in_open[team]
        hint = None
        if show_hint and not (visit.closed or visit.stopped or visit.goal_reached):
            left = SLOTS_PER_VISIT - sum(not dart.removed for dart in visit.darts)
            if opened or in_rule is InRule.STRAIGHT:
                hint = checkout_hint(self.scores[team], left, out_rule)
            elif left > 0:
                finish = opening_checkout(self.scores[team], in_rule, out_rule)
                if finish is not None:
                    hint = (finish.code,)
        return RulesView(
            scores=dict(self.scores),
            fields=dict(in_open=opened, legs=dict(self.legs), sets=dict(self.sets),
                        leg_number=self.leg_number, set_number=self.set_number, out_rule=self.config.out_rule,
                        checkout_hint=hint, provisional_checkout=visit.goal_reached and not visit.closed,
                        provisional_bust=visit.stopped and not visit.closed,
                        start_scores=self.config.x01_start_by_team if self.config.start_scores is not None else None,
                        **self.config.x01_rule_overrides(),
                        **self._ghost_playback(team)),
            presentation={
                "cards": {name: {"value": score, "detail": f"Legs {self.legs[name]} · Sets {self.sets[name]}"}
                          for name, score in self.scores.items()},
                "goal": hint,
                "goal_label": "Checkout",
                "visit_points": visit.start_score - self.scores[team],
                "restart_label": "Neues 501",
            },
        )

    def _ghost_playback(self, team: str) -> dict:
        sources = {}
        leg_index = self.legs_played - int(self.finished)
        for name, bot in (self.config.bots or {}).items():
            if "legs" in bot:
                leg = bot["legs"][leg_index % len(bot["legs"])]
                sources[name] = {"match_id": leg["match_id"], "leg": leg["leg"]}
        if not sources:
            return {}
        members = 1 if self.config.teams is None else next(
            len(row["players"]) for row in self.config.teams if row["name"] == team
        )
        # Jede Mannschaft hat je Runde eine Aufnahme, ihre Mitglieder wechseln sich ab.
        visit_index = (self.turn - leg_index) // (len(self.config.team_names) * members)
        return {"ghost_sources": sources, "_ghost_leg": leg_index, "_ghost_visit": visit_index}


_MAX_FINISH = 170
_FIRST_NINE_VISITS = 3
_FIRST_TWELVE_VISITS = 4
_FIRST_FIFTEEN_VISITS = 5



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


def match_statistics(state, *, include_first9_totals: bool = False) -> dict:
    """Statistik für Match und je Leg aus einem `GameState`; verändert den Zustand nicht."""
    config = state.config
    players = list(config.players)
    leg, set_number, leg_in_set = 1, 1, 1
    set_legs = dict.fromkeys(config.team_names, 0)
    out_by_team = {team: config.x01_rules_for_team(team)[1] for team in config.team_names}
    out_by_player = {player: out_by_team[config.team_for(player)] for player in players}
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
            segments, attempts = _dart_facts(visit, counted, out_by_team[team])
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
        out_rules = out_by_player if key == "player" else out_by_team
        return {
            name: _metrics([e for e in selected if e[key] == name], out_rules[name],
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



def timed_sections(state, leg_ends, started_at, overlap):
    legs = []
    previous = started_at
    set_number = 1
    set_legs: dict[str, int] = {}
    won_visits = [visit for visit in state.visits if visit.closed and visit.won]
    for index, leg_end in enumerate(leg_ends):
        winner = state.config.team_for(won_visits[index].player)
        legs.append({"leg": index + 1, "set": set_number,
                     "active_s": (leg_end - previous) - overlap(previous, leg_end)})
        previous = leg_end
        set_legs[winner] = set_legs.get(winner, 0) + 1
        if set_legs[winner] >= state.config.legs_to_win_set:
            set_legs = {}
            set_number += 1
    return {"legs": legs}


def bot_throw(config, bot, view, slot, draw_slot):
    if "legs" in bot:
        visits = bot["legs"][view._ghost_leg % len(bot["legs"])]["visits"]
        if view._ghost_visit >= len(visits):
            return parse_segment("MISS"), None
        segments = visits[view._ghost_visit]
        # None lässt den Treiber auch kurze und leere Quell-Aufnahmen bestätigen.
        return (parse_segment(segments[draw_slot - 1]) if draw_slot <= len(segments) else None), None

    from localdarts.bots import throw

    team = view.current_team
    in_rule = InRule[(view.in_rules or {}).get(team, config["in_rule"])]
    out_rule = OutRule[(view.out_rules or {}).get(team, view.out_rule.name)]
    return throw(bot["seed"], bot["level"], int(view.current_visit_id[1:]), slot,
                 view.scores[team], in_rule, view.in_open, out_rule, draw_slot=draw_slot)


_CSV_METRICS = (
    "average", "first9_average", "darts", "points", "visits", "highest_visit", "count_100",
    "count_140", "count_180", "legs_won", "highest_finish", "best_leg_darts", "checkout_chances", "checkout_rate",
    "active_s", "first12_average", "first15_average", "single_dart_average", "checkout_attempts",
    "checkout_hits", "checkout_dart_rate", "checkout_targets", "segment_counts",
)


def statistics_rows(stats: dict):
    """Zeilen im veröffentlichten X01-CSV-Format."""
    yield ("scope", "leg", "set", "player", *_CSV_METRICS)

    def rows(scope, leg, set_number, players, active=None):
        for name, row in players:
            metrics = {**row, "active_s": active}
            yield (scope, leg, set_number, name, *(metrics.get(key) for key in _CSV_METRICS))

    for leg in stats.get("legs", ()):
        yield from rows("leg", leg["leg"], leg["set"], ((name, leg["players"][name]) for name in stats["players"]))
        yield from rows("team_leg", leg["leg"], leg["set"], leg.get("teams", {}).items())
    active = stats.get("timing", {}).get("active_s")
    yield from rows("match", "", "", ((name, stats["match"][name]) for name in stats["players"]), active)
    yield from rows("team_match", "", "", stats.get("teams", {}).items(), active)


_FIELDS = (
    START_SCORE_FIELD,
    IN_RULE_FIELD,
    OUT_RULE_FIELD,
    ConfigField("legs_to_win_set", "Legs je Set", 1, minimum=1, form_maximum=20),
    ConfigField("sets_to_win_match", "Sets", 1, minimum=1, form_maximum=20),
)

SPEC = ModeSpec(
    rules_version="x01-v1", name="X01", status="freigegeben", fields=_FIELDS,
    teams=True, bots=True, max_players=MAX_PLAYERS, rules=X01Rules, statistics=match_statistics, form_id="x01",
    summary=("start_score", "out_rule"), show_name_in_summary=False, view_type=X01MatchView, dart_view_type=X01DartView,
    required_event_fields=("in_rule", "out_rule"),
    bot_throw=bot_throw, statistics_rows=statistics_rows, profile_statistics=aggregate_profile_statistics,
    timed_sections=timed_sections, report_fields=lambda config: {
        "start_score": config.start_score,
        **({"start_scores": config.x01_start_by_team} if config.start_scores is not None else {}),
        **config.x01_rule_overrides(),
    },
    finish_example=FinishExample((("T20", "T20", "T20"), (), ("T20", "T20", "T20"), (), ("T17", "D25", "D20"))),
)
