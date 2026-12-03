"""Rekonstruiert den D1-Spielplan aus Aufstellung, Partieverknüpfungen und Spielergebnissen."""

import json
from collections import Counter, defaultdict
from itertools import combinations, zip_longest

from localdarts.game import MatchStatus
from localdarts.game.modes.registry import mode_for
from .store import CorruptDatabaseError


_PHASE_STRIDE = 10_000  # höchstens 120 Gruppenspiele; Ausbullen beginnt bei 5.001
_THIRD_PLACE = 16  # Der K.-o.-Baum benutzt höchstens die Nummern 1 bis 15.


def group_standings(seeds, games):
    rows = {seed: {"seed": seed, "played": 0, "wins": 0, "leg_difference": 0} for seed in seeds}
    for game in games:
        first, second = game["seeds"]
        difference = game["score"][0] - game["score"][1]
        rows[first]["leg_difference"] += difference
        rows[second]["leg_difference"] -= difference
        rows[first]["played"] += 1
        rows[second]["played"] += 1
        rows[game["winner"]]["wins"] += 1
    by_score = defaultdict(list)
    for row in rows.values():
        by_score[row["wins"], row["leg_difference"]].append(row["seed"])
    win_counts = Counter(row["wins"] for row in rows.values())
    clashes = []
    ordered = []
    for score in sorted(by_score, reverse=True):
        cohort = set(by_score[score])
        direct = Counter(game["winner"] for game in games if cohort.issuperset(game["seeds"]))
        ranks = defaultdict(list)
        for seed in by_score[score]:
            ranks[direct[seed]].append(seed)
        for rank in sorted(ranks, reverse=True):
            tied = ranks[rank]
            for seed in tied:
                if len(ranks) > 1:
                    rows[seed]["decided_by"] = "direct"
                elif len(cohort) == 1 and win_counts[score[0]] > 1:
                    rows[seed]["decided_by"] = "difference"
            ordered.extend(rows[seed] for seed in tied)
            if len(tied) > 1:
                clashes.append(tied)
    return ordered, clashes


class Phase:
    def __init__(self, load_result, setup, index, entrants, attempts, statistics):
        self.load_result = load_result
        self.setup = setup
        self.index = index
        self.entrants = entrants
        self.attempts = attempts
        self.statistics = statistics
        self.spec = setup["phases"][index]
        self.offset = index * _PHASE_STRIDE
        self.pairings = []
        self.groups = []
        self.qualifiers = []
        self.winner = None

    def result(self, number, seeds, best_of, **details):
        pair_id = self.offset + number
        matches = self.attempts.pop(pair_id, [])
        row = {
            "pair_id": pair_id, "phase_index": self.index, "seeds": seeds, "best_of": best_of,
            "match_id": None, "winner": None, "locked": False, "result_changed": False, "score": (0, 0),
            "status": "waiting" if None in seeds else "ready", **details,
        }
        names = {self.setup["participants"][seed - 1]["name"]: seed for seed in seeds if seed is not None}
        wins = Counter()
        for match_id, started_with, started_best_of in matches:
            if tuple(started_with) != tuple(seeds) or started_best_of != best_of:
                raise CorruptDatabaseError(f"Turnierpartie {match_id}: Aufstellung oder Best of weicht ab")
            state = self.load_result(match_id)
            if state.players != tuple(names):
                raise CorruptDatabaseError(f"Turnierpartie {match_id}: Spieler weichen ab")
            row["match_id"] = match_id
            if state.status is MatchStatus.ABGEBROCHEN:
                row["status"] = "aborted"
                continue
            if state.status is not MatchStatus.BEENDET:
                row["status"] = "running"
                continue
            if state.winner not in names:
                raise CorruptDatabaseError(f"Turnierpartie {match_id}: beendet ohne Sieger")
            winner = names[state.winner]
            if best_of == 0:
                if not state.order:
                    raise CorruptDatabaseError(f"Turnierpartie {match_id}: Ausbullen ohne Reihenfolge")
                row.update(status="finished", winner=winner, order=[names[name] for name in state.order])
            elif state.legs is not None:
                row.update(status="finished", winner=winner, score=state.legs)
                for i, seed in enumerate(seeds):
                    self.statistics[seed]["legs"] += state.legs[i]
                    if state.darts:
                        self.statistics[seed]["points"] += state.points[i]
                        self.statistics[seed]["darts"] += state.darts[i]
            else:
                wins[winner] += 1
                row["score"] = tuple(wins[seed] for seed in seeds)
                if wins[winner] > best_of // 2:
                    row.update(status="finished", winner=winner)
                else:
                    row["status"] = "ready"
        if best_of and row["status"] == "finished":
            self.statistics[row["winner"]]["wins"] += 1
        self.pairings.append(row)
        return row

    def knockout(self):
        leaves = [1, 2]
        while len(leaves) < len(self.entrants):
            leaves = [slot for seed in leaves for slot in (seed, len(leaves) * 2 + 1 - seed)]
        width = len(leaves) // 2
        rows = {}
        round_number = 1
        while width:
            for number in range(width, width * 2):
                if round_number == 1:
                    position = (number - width) * 2
                    seeds = tuple(self.entrants[seed - 1] if seed <= len(self.entrants) else None
                                  for seed in leaves[position:position + 2])
                else:
                    seeds = (rows[number * 2]["winner"], rows[number * 2 + 1]["winner"])
                best_of = self.spec["round_best_of"].get(str(round_number), self.spec["best_of"])
                row = self.result(number, seeds, best_of, round=round_number)
                if None in seeds and round_number == 1:
                    row.update(status="bye", winner=next(seed for seed in seeds if seed is not None))
                rows[number] = row
            width //= 2
            round_number += 1
        self.winner = rows[1]["winner"]
        if self.spec.get("third_place") and 3 in rows:
            semifinals = (rows[2], rows[3])
            if all(row["winner"] is not None for row in semifinals):
                losers = [loser(row) for row in semifinals]
                if None not in losers:
                    bronze = self.result(_THIRD_PLACE, tuple(losers), self.spec["best_of"],
                                         round=round_number - 1, third_place=True)
                    return self.winner is not None and bronze["winner"] is not None
        return self.winner is not None

    def round_robin(self):
        count = self.spec["group_count"]
        groups = [self.entrants[index::count] for index in range(count)]
        if self.setup.get("snake"):
            groups = [[] for _ in range(count)]
            for position, seed in enumerate(self.entrants):
                row, column = divmod(position, count)
                groups[column if row % 2 == 0 else count - 1 - column].append(seed)
        pair_number = 0
        complete = True
        for index, seeds in enumerate(groups):
            games = []
            for pair in combinations(seeds, 2):
                pair_number += 1
                games.append(self.result(pair_number, pair, self.spec["best_of"], group=index + 1))
            finished = [row for row in games if row["status"] == "finished"]
            standings, ties = group_standings(seeds, finished)
            group = {"number": index + 1, "standings": standings, "complete": False}
            self.groups.append(group)
            if len(finished) != len(games):
                complete = False
                continue
            pending = False
            for tied in ties:
                decision = self.result(5000 + min(tied), tuple(sorted(tied)), 0, group=index + 1)
                if decision["status"] == "finished":
                    ranks = {seed: place for place, seed in enumerate(decision["order"])}
                    start = next(i for i, row in enumerate(standings) if row["seed"] in ranks)
                    end = start + len(tied)
                    standings[start:end] = sorted(standings[start:end], key=lambda row: ranks[row["seed"]])
                    for row in standings[start:end]:
                        row["decided_by"] = "bull_off"
                else:
                    pending = True
                    for row in standings:
                        if row["seed"] in tied:
                            row.update(tied=True, decided_by="bull_off_needed")
            if pending:
                complete = False
                continue
            group["complete"] = True
            self.qualifiers.append([row["seed"] for row in standings[:self.spec["advance"]]])
        if complete and count == 1:
            self.winner = self.qualifiers[0][0]
        return complete

    def project(self):
        complete = self.knockout() if self.spec["kind"] == "knockout" else self.round_robin()
        if self.attempts:
            raise CorruptDatabaseError(f"Turnier {self.setup['tournament_id']}: unbekannte Paarungen")
        return {
            **self.spec, "entrants": self.entrants, "pairings": self.pairings, "groups": self.groups,
            "status": "finished" if complete else "active",
        }


def loser(row):
    return next((seed for seed in row["seeds"] if seed != row["winner"]), None)


def placements(phases, statistics):
    tiers = []
    placed = set()

    def add(seeds):
        tier = [seed for seed in seeds if seed is not None and seed not in placed]
        if tier:
            tiers.append(tier)
            placed.update(tier)

    for phase in reversed(phases):
        if phase["kind"] == "groups":
            for rank in zip_longest(*(group["standings"] for group in phase["groups"])):
                add(row["seed"] for row in rank if row is not None)
            continue
        by_round = defaultdict(list)
        for pair in phase["pairings"]:
            if pair.get("third_place") or pair["pair_id"] % _PHASE_STRIDE == 1:
                add((pair["winner"],))
                add((loser(pair),))
            else:
                by_round[pair["round"]].append(loser(pair))
        for round_number in sorted(by_round, reverse=True):
            add(by_round[round_number])
    rows = []
    for tier in tiers:
        place = len(rows) + 1
        for seed in sorted(tier):
            stats = statistics[seed]
            average = round(3 * stats["points"] / stats["darts"], 2) if stats["darts"] else None
            rows.append({"seed": seed, "place": place, "wins": stats["wins"], "legs": stats["legs"], "average": average})
    return rows


def overview(setup, journal, load_result):
    attempts = defaultdict(lambda: defaultdict(list))
    aborted = False
    latest = None
    for index, pair_id, match_id, seeds_json, best_of in journal:
        if match_id is None:
            aborted = True
        else:
            attempts[index][pair_id].append((match_id, json.loads(seeds_json), best_of))
            latest = match_id

    entrants = list(range(1, len(setup["participants"]) + 1))
    statistics = defaultdict(Counter)
    phases = []
    for index, spec in enumerate(setup["phases"]):
        phase = Phase(load_result, setup, index, entrants, attempts.pop(index, {}), statistics)
        current = phase.project()
        phases.append(current)
        if current["status"] == "active":
            phases.extend({**spec, "status": "waiting", "pairings": [], "groups": [], "entrants": []}
                          for spec in setup["phases"][index + 1:])
            break
        if phase.qualifiers:
            # Erst die Gruppenersten, dann die Gruppenzweiten usw.
            entrants = [seed for place in zip(*phase.qualifiers, strict=True) for seed in place]
    if attempts:
        raise CorruptDatabaseError(f"Turnier {setup['tournament_id']}: Partien in einer offenen Folgephase")

    for item in phases:
        for row in item["pairings"]:
            row["locked"] = bool(row["match_id"] and row["match_id"] != latest)
    pairings = current["pairings"]
    active_match_id = next((row["match_id"] for row in pairings if row["status"] == "running"), None)
    status = "aborted" if aborted else current["status"]
    next_pairing = next_tiebreak = None
    if status == "active" and not active_match_id:
        options = [row for row in pairings if row["status"] in ("ready", "aborted")]
        next_pairing = next((row["pair_id"] for row in options if row["best_of"]), None)
        if next_pairing is None:
            next_tiebreak = next((row["pair_id"] for row in options if not row["best_of"]), None)
    return {
        **setup, "phases": phases, "current_phase": index, "pairings": pairings, "status": status,
        "mode_name": mode_for(current["rules"]["rules_version"]).name,
        "winner": phase.winner if status == "finished" else None, "active_match_id": active_match_id,
        "next_pairing_id": next_pairing, "next_tiebreak_id": next_tiebreak,
        "standings": placements(phases, statistics) if status == "finished" else [],
    }
