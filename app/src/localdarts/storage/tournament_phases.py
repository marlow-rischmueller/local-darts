"""Rekonstruiert den D1-Spielplan aus Aufstellung, Partieverknüpfungen und Spielergebnissen."""

import json
from collections import Counter, defaultdict
from itertools import combinations, zip_longest

from localdarts.game import MatchStatus
from localdarts.game.modes.registry import mode_for
from .store import CorruptDatabaseError
from .tournaments import initial_starter


_PHASE_STRIDE = 10_000  # höchstens 120 Gruppenspiele; Ausbullen beginnt bei 5.001
_THIRD_PLACE = 16  # Der K.-o.-Baum benutzt höchstens die Nummern 1 bis 15.
_SETTLED = ("finished", "bye", "forfeit")


def group_standings(seeds, games):
    rows = {seed: {"seed": seed, "played": 0, "wins": 0, "leg_difference": 0} for seed in seeds}
    for game in games:
        first, second = game["seeds"]
        difference = game["score"][0] - game["score"][1]
        rows[first]["leg_difference"] += difference
        rows[second]["leg_difference"] -= difference
        rows[first]["played"] += 1
        rows[second]["played"] += 1
        if game["winner"] is not None:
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
    def __init__(self, load_result, setup, index, entrants, attempts, statistics, withdrawn, walkovers):
        self.load_result = load_result
        self.setup = setup
        self.index = index
        self.entrants = entrants
        self.attempts = attempts
        self.statistics = statistics
        self.withdrawn = withdrawn
        self.walkovers = walkovers
        self.spec = setup["phases"][index]
        self.offset = index * _PHASE_STRIDE
        self.pairings = []
        self.groups = []
        self.qualifiers = []
        self.winner = None

    def result(self, number, seeds, best_of, *, cohort=None, slots_ready=True, **details):
        pair_id = self.offset + number
        matches = self.attempts.pop(pair_id, [])
        row = {
            "pair_id": pair_id, "phase_index": self.index, "seeds": seeds, "best_of": best_of,
            "match_id": None, "winner": None, "locked": False, "result_changed": False, "score": (0, 0),
            "status": "waiting" if None in seeds else "ready", **details,
        }
        wins = Counter()
        rule = self.spec.get("starter") if best_of and None not in seeds else None
        starter = initial_starter(rule, self.setup["tournament_id"], pair_id, seeds) if rule else None
        for match_id, started_with, started_best_of, absent in matches:
            expected = seeds if cohort is None else tuple(seed for seed in cohort if seed not in absent)
            if (tuple(started_with) != tuple(expected) or started_best_of != best_of
                    or any(seed is None or seed in absent for seed in started_with)):
                raise CorruptDatabaseError(f"Turnierpartie {match_id}: Aufstellung oder Best of weicht ab")
            names = {self.setup["participants"][seed - 1]["name"]: seed for seed in started_with}
            state = self.load_result(match_id)
            if rule and starter is None:
                starter = names.get(state.players[0])
            ordered = list(names)
            if rule and starter == started_with[1]:
                ordered.reverse()
            if state.players != tuple(ordered):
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
                row.update(status="finished", winner=winner, seeds=tuple(started_with),
                           order=[names[name] for name in state.order])
            elif state.legs is not None:
                row.update(status="finished", winner=winner,
                           score=tuple(state.legs[ordered.index(name)] for name in names))
                for i, name in enumerate(ordered):
                    seed = names[name]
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
                    if rule:
                        starter = next(seed for seed in seeds if seed != starter)
        if rule:
            row.update(starter=rule, starter_seed=starter)
        if best_of and slots_ready and row["status"] not in ("running", "finished"):
            present = [seed for seed in seeds if seed is not None and seed not in self.withdrawn]
            if pair_id in self.walkovers:
                status, winner = self.walkovers[pair_id]
                row.update(status=status, winner=winner)
            elif self.withdrawn.intersection(seeds):
                row.update(status="forfeit", winner=present[0] if len(present) == 1 else None)
            elif None in seeds:
                row.update(status="bye" if present else "forfeit", winner=present[0] if present else None)
            if row["status"] == "forfeit":
                winner = row["winner"]
                score = tuple(best_of // 2 + 1 if seed is not None and seed == winner else 0 for seed in seeds)
                row["score"] = score
        if best_of and row["status"] in ("finished", "forfeit") and row["winner"] is not None:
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
                ready = round_number == 1 or all(rows[child]["status"] in _SETTLED
                                                 for child in (number * 2, number * 2 + 1))
                if None in seeds and round_number == 1:
                    # Ursprüngliche Freilose bleiben Teil des Baums. Eine Aufgabe wirkt in der Folgepartie.
                    row = self.result(number, seeds, best_of, slots_ready=False, round=round_number)
                    row.update(status="bye", winner=next(seed for seed in seeds if seed is not None))
                else:
                    row = self.result(number, seeds, best_of, slots_ready=ready, round=round_number)
                rows[number] = row
            width //= 2
            round_number += 1
        self.winner = rows[1]["winner"]
        if self.spec.get("third_place") and 3 in rows:
            semifinals = (rows[2], rows[3])
            if all(row["status"] in _SETTLED for row in semifinals):
                losers = [loser(row) for row in semifinals]
                if None not in losers:
                    bronze = self.result(_THIRD_PLACE, tuple(losers), self.spec["best_of"],
                                         round=round_number - 1, third_place=True)
                    return rows[1]["status"] in _SETTLED and bronze["status"] in _SETTLED
        return rows[1]["status"] in _SETTLED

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
            finished = [row for row in games if row["status"] in _SETTLED]
            standings, ties = group_standings(seeds, finished)
            for row in standings:
                if row["seed"] in self.withdrawn:
                    row["withdrawn"] = True
            group = {"number": index + 1, "standings": standings, "complete": False}
            self.groups.append(group)
            if len(finished) != len(games):
                standings.sort(key=lambda row: row.get("withdrawn", False))
                complete = False
                continue
            pending = False
            for tied in ties:
                cohort = tuple(sorted(tied))
                eligible = tuple(seed for seed in cohort if seed not in self.withdrawn)
                number = 5000 + min(tied)
                if len(eligible) < 2 and self.offset + number not in self.attempts:
                    continue
                decision = self.result(number, eligible, 0, cohort=cohort, group=index + 1)
                if decision["status"] == "finished":
                    ranks = {seed: place for place, seed in enumerate(decision["order"])}
                    start = next(i for i, row in enumerate(standings) if row["seed"] in cohort)
                    end = start + len(tied)
                    standings[start:end] = sorted(standings[start:end], key=lambda row: ranks.get(row["seed"], len(tied)))
                    for row in standings[start:end]:
                        if row["seed"] in ranks:
                            row["decided_by"] = "bull_off"
                elif len(eligible) < 2:
                    decision["status"] = "cancelled"
                else:
                    pending = True
                    for row in standings:
                        if row["seed"] in eligible:
                            row.update(tied=True, decided_by="bull_off_needed")
            standings.sort(key=lambda row: row.get("withdrawn", False))
            if pending:
                complete = False
                continue
            group["complete"] = True
            self.qualifiers.append([row["seed"] for row in standings[:self.spec["advance"]]])
        if complete and count == 1:
            candidate = self.qualifiers[0][0]
            self.winner = candidate if candidate not in self.withdrawn else None
        return complete

    def project(self):
        complete = self.knockout() if self.spec["kind"] == "knockout" else self.round_robin()
        if self.attempts:
            raise CorruptDatabaseError(f"Turnier {self.setup['tournament_id']}: unbekannte Paarungen")
        return {
            **self.spec, "entrants": self.entrants, "pairings": self.pairings, "groups": self.groups,
            "status": "finished" if complete else "active",
        }

    def withdrawable(self):
        if self.spec["kind"] == "groups":
            return [seed for seed in self.entrants if seed not in self.withdrawn]
        pending = {seed for row in self.pairings if row["status"] not in _SETTLED for seed in row["seeds"]}
        if (self.spec.get("third_place") and len(self.entrants) >= 4
                and not any(row.get("third_place") for row in self.pairings)):
            pending.update(loser(row) for row in self.pairings
                           if row["pair_id"] - self.offset in (2, 3) and row["status"] in _SETTLED)
        return [seed for seed in self.entrants if seed in pending and seed not in self.withdrawn]


def loser(row):
    if row["winner"] is None:
        return None
    return next((seed for seed in row["seeds"] if seed != row["winner"]), None)


def placements(phases, statistics, withdrawn):
    tiers = []
    placed = set(withdrawn)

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
    if withdrawn:
        tiers.append(withdrawn)
    rows = []
    for tier in tiers:
        place = len(rows) + 1
        for seed in sorted(tier):
            stats = statistics[seed]
            average = round(3 * stats["points"] / stats["darts"], 2) if stats["darts"] else None
            rows.append({"seed": seed, "place": place, "wins": stats["wins"], "legs": stats["legs"], "average": average})
    return rows


def overview(setup, journal, load_result, withdrawals=()):
    exits = {}
    walkovers = {}
    after = 0
    for seed, position in withdrawals:
        if type(seed) is not int or type(position) is not int or not after <= position <= len(journal):
            raise CorruptDatabaseError(f"Turnier {setup['tournament_id']}: ungültiger Zeitpunkt der Aufgabe")
        previous = _project(setup, journal[:position], load_result, exits, walkovers)
        if seed not in previous["withdrawable"]:
            raise CorruptDatabaseError(f"Turnier {setup['tournament_id']}: ungültige Aufgabe von Setzplatz {seed}")
        # Fortschritt durch ein Freilos oder eine bereits gewertete Aufgabe ist am Journalanker verbindlich.
        for phase in previous["phases"]:
            walkovers.update((row["pair_id"], (row["status"], row["winner"]))
                             for row in phase["pairings"] if row["status"] in ("bye", "forfeit"))
        exits[seed] = (previous["current_phase"], position)
        after = position
    return _project(setup, journal, load_result, exits, walkovers)


def _project(setup, journal, load_result, exits, walkovers):
    attempts = defaultdict(lambda: defaultdict(list))
    aborted = False
    latest = None
    for position, (index, pair_id, match_id, seeds_json, best_of) in enumerate(journal):
        if match_id is None:
            aborted = True
        else:
            absent = {seed for seed, (_, after) in exits.items() if after <= position}
            attempts[index][pair_id].append((match_id, json.loads(seeds_json), best_of, absent))
            latest = match_id

    entrants = list(range(1, len(setup["participants"]) + 1))
    statistics = defaultdict(Counter)
    phases = []
    for index, spec in enumerate(setup["phases"]):
        withdrawn = {seed for seed, (phase_index, _) in exits.items() if phase_index <= index}
        phase = Phase(load_result, setup, index, entrants, attempts.pop(index, {}), statistics, withdrawn, walkovers)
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

    latest_locked = bool(exits and next(reversed(exits.values()))[1] == len(journal))
    for item in phases:
        for row in item["pairings"]:
            row["locked"] = bool(row["match_id"] and (latest_locked or row["match_id"] != latest))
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
        "standings": placements(phases, statistics, exits) if status == "finished" else [],
        "withdrawn": list(exits),
        "withdrawable": phase.withdrawable() if status == "active" and not active_match_id else [],
    }
