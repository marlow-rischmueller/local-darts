"""Append-only Turnieraufstellung und Verknüpfungen zu normalen Partien."""

import json
from hashlib import sha256
import re
from dataclasses import dataclass
from random import Random
from uuid import uuid4

from localdarts.game import MatchConfig, MatchStatus, MatchView
from localdarts.game.config import reject_unfinishable_start
from localdarts.game.modes.bull_off import VERSION as BULL_OFF
from localdarts.game.modes.registry import DEFAULT_MODE, mode_for
from localdarts.game.modes.x01 import START_SCORE_FIELD

from .profiles import resolve_lineup

TOURNAMENT_MODES = (DEFAULT_MODE, "gotcha-v1", "elimination-v1")
SEED_LIMIT = 2 ** 53
BEST_OF_MAX = 39
_GUEST_NAME_EDGES = re.compile(r"^[\s\ufeff]+|[\s\ufeff]+$")

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS tournaments (
        tournament_id TEXT NOT NULL PRIMARY KEY,
        created_at REAL NOT NULL,
        setup_json TEXT NOT NULL CHECK(json_valid(setup_json) AND json_type(setup_json) = 'object'))""",
    """CREATE TABLE IF NOT EXISTS tournament_log (
        log_id INTEGER PRIMARY KEY,
        tournament_id TEXT NOT NULL REFERENCES tournaments(tournament_id),
        pair_id INTEGER,
        match_id TEXT UNIQUE REFERENCES matches(match_id),
        first_seed INTEGER,
        second_seed INTEGER,
        CHECK((match_id IS NULL AND pair_id IS NULL AND first_seed IS NULL AND second_seed IS NULL)
           OR (match_id IS NOT NULL AND pair_id IS NOT NULL AND pair_id BETWEEN 1 AND 7
               AND first_seed IS NOT NULL AND first_seed BETWEEN 1 AND 8
               AND second_seed IS NOT NULL AND second_seed BETWEEN 1 AND 8 AND first_seed <> second_seed)))""",
    """CREATE INDEX IF NOT EXISTS tournament_history ON tournament_log(tournament_id, log_id)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS tournament_abort ON tournament_log(tournament_id) WHERE match_id IS NULL""",
    *(
        f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
            BEGIN SELECT RAISE(ABORT, '{table} ist append-only'); END"""
        for table in ("tournaments", "tournament_log")
        for action in ("UPDATE", "DELETE")
    ),
    """CREATE TRIGGER IF NOT EXISTS tournaments_no_replace BEFORE INSERT ON tournaments
        WHEN EXISTS (SELECT 1 FROM tournaments WHERE tournament_id=NEW.tournament_id)
        BEGIN SELECT RAISE(ABORT, 'tournaments ist append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS tournament_log_no_replace BEFORE INSERT ON tournament_log
        WHEN EXISTS (SELECT 1 FROM tournament_log WHERE log_id=NEW.log_id OR match_id=NEW.match_id
                     OR (tournament_id=NEW.tournament_id AND match_id IS NULL AND NEW.match_id IS NULL))
        BEGIN SELECT RAISE(ABORT, 'tournament_log ist append-only'); END""",
)

SCHEMA_V5 = (
    """CREATE TABLE IF NOT EXISTS tournament_phase_log (
        log_id INTEGER PRIMARY KEY,
        tournament_id TEXT NOT NULL REFERENCES tournaments(tournament_id),
        phase_index INTEGER,
        pair_id INTEGER,
        match_id TEXT UNIQUE REFERENCES matches(match_id),
        seeds_json TEXT,
        best_of INTEGER,
        CHECK((match_id IS NULL AND phase_index IS NULL AND pair_id IS NULL AND seeds_json IS NULL
                   AND best_of IS NULL)
           OR (match_id IS NOT NULL AND phase_index IS NOT NULL AND phase_index >= 0
                   AND pair_id IS NOT NULL AND pair_id >= 1 AND seeds_json IS NOT NULL
                   AND json_valid(seeds_json) AND json_type(seeds_json) = 'array'
                   AND best_of IS NOT NULL AND (best_of = 0 OR best_of BETWEEN 1 AND 39 AND best_of % 2 = 1))))""",
    """CREATE INDEX IF NOT EXISTS tournament_phase_history ON tournament_phase_log(tournament_id, log_id)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS tournament_phase_abort ON tournament_phase_log(tournament_id)
        WHERE match_id IS NULL""",
    *(
        f"""CREATE TRIGGER IF NOT EXISTS tournament_phase_log_no_{action.lower()} BEFORE {action}
            ON tournament_phase_log BEGIN SELECT RAISE(ABORT, 'tournament_phase_log ist append-only'); END"""
        for action in ("UPDATE", "DELETE")
    ),
    """CREATE TRIGGER IF NOT EXISTS tournament_phase_log_no_replace BEFORE INSERT ON tournament_phase_log
        WHEN EXISTS (SELECT 1 FROM tournament_phase_log WHERE log_id=NEW.log_id OR match_id=NEW.match_id
                     OR (tournament_id=NEW.tournament_id AND match_id IS NULL AND NEW.match_id IS NULL))
        BEGIN SELECT RAISE(ABORT, 'tournament_phase_log ist append-only'); END""",
)

SCHEMA_V6 = (
    """CREATE TABLE IF NOT EXISTS tournament_withdrawals (
        withdrawal_id INTEGER PRIMARY KEY,
        tournament_id TEXT NOT NULL REFERENCES tournaments(tournament_id),
        seed INTEGER NOT NULL CHECK(seed BETWEEN 1 AND 16),
        after_entries INTEGER NOT NULL CHECK(after_entries >= 0),
        UNIQUE(tournament_id, seed))""",
    *(
        f"""CREATE TRIGGER IF NOT EXISTS tournament_withdrawals_no_{action.lower()} BEFORE {action}
            ON tournament_withdrawals BEGIN SELECT RAISE(ABORT, 'tournament_withdrawals ist append-only'); END"""
        for action in ("UPDATE", "DELETE")
    ),
    """CREATE TRIGGER IF NOT EXISTS tournament_withdrawals_no_replace BEFORE INSERT ON tournament_withdrawals
        WHEN EXISTS (SELECT 1 FROM tournament_withdrawals WHERE withdrawal_id=NEW.withdrawal_id
                     OR (tournament_id=NEW.tournament_id AND seed=NEW.seed))
        BEGIN SELECT RAISE(ABORT, 'tournament_withdrawals ist append-only'); END""",
)


@dataclass(frozen=True)
class TournamentMatch:
    tournament_id: str
    pair_id: int
    seeds: tuple[int, ...]
    phase_index: int | None = None
    best_of: int = 1  # 0 kennzeichnet eine Ausbullen-Entscheidung.


@dataclass(frozen=True)
class TournamentResult:
    players: tuple[str, ...]
    status: MatchStatus
    winner: str | None
    legs: tuple[int, ...] | None = None
    order: tuple[str, ...] = ()
    points: tuple[int, ...] = ()
    darts: tuple[int, ...] = ()

    @classmethod
    def from_view(cls, view: MatchView, statistics=None):
        players = tuple(view.scores)
        if view.status is MatchStatus.BEENDET:
            if view.rules_version == DEFAULT_MODE:
                totals = statistics()["match"] if statistics is not None else {}
                return cls(players, view.status, view.winner, legs=tuple(view.legs[name] for name in players),
                           points=tuple(totals[name]["points"] for name in players) if totals else (),
                           darts=tuple(totals[name]["darts"] for name in players) if totals else ())
            if view.rules_version == BULL_OFF:
                return cls(players, view.status, view.winner, order=tuple(view.presentation["bull_off"]["order"]))
        return cls(players, view.status, view.winner)


def normalize_guest_name(name: str) -> str:
    """Unicode-Leerraum einschließlich des von der UI getrimmten BOM."""
    return _GUEST_NAME_EDGES.sub("", name)


def create(conn, slots, rules: dict, seed: int | None, at: float, start_scores=None, *, phases=None,
           seeding="input", averages=None) -> str:
    assignments, _ = resolve_lineup(conn, slots)
    participants = [{"name": name, "profile_id": pid} for name, pid in assignments.items()]
    for (slot, _, _), participant in zip(sorted(slots), participants, strict=True):
        if start_scores and slot in start_scores:
            participant["start_score"] = start_scores[slot]
    if seed is not None:
        Random(seed).shuffle(participants)
    if seeding == "profile_average":
        for participant in participants:
            participant["average"] = averages.get(participant["profile_id"])
        participants.sort(key=lambda place: (place["average"] is None, -(place["average"] or 0)))
    setup = {"participants": participants, "rules": rules, "seed": seed}
    if phases is not None:
        setup.update(phases=phases, seeding=seeding, snake=True)
    tournament_id = uuid4().hex
    conn.execute("INSERT INTO tournaments VALUES (?, ?, ?)",
                 (tournament_id, at, json.dumps(setup, ensure_ascii=False, allow_nan=False)))
    return tournament_id


def get(read, tournament_id: str) -> dict | None:
    rows = read("SELECT created_at, setup_json FROM tournaments WHERE tournament_id=?", (tournament_id,))
    if not rows:
        return None
    at, setup = rows[0]
    return {"tournament_id": tournament_id, "created_at": at, **json.loads(setup)}


def journal(read, tournament_id: str) -> list:
    return read(
        "SELECT pair_id, match_id, first_seed, second_seed FROM tournament_log WHERE tournament_id=? ORDER BY log_id",
        (tournament_id,),
    )


def initial_starter(rule, tournament_id, pair_id, seeds):
    if rule == "seeded":
        return min(seeds)
    if rule == "random":
        key = f"{tournament_id}:{pair_id}".encode("ascii")
        return seeds[sha256(key).digest()[0] % 2]
    return None


def pairing_config(setup: dict, seeds: tuple[int, ...], *, phase_index=None, best_of=1) -> dict:
    participants = [setup["participants"][seed - 1] for seed in seeds]
    rules = setup["rules"] if phase_index is None else setup["phases"][phase_index]["rules"]
    if best_of == 0:
        rules = {"rules_version": BULL_OFF}
    elif phase_index is not None and rules["rules_version"] == DEFAULT_MODE:
        rules = {**rules, "legs_to_win_set": best_of // 2 + 1, "sets_to_win_match": 1}
    data = {
        **rules,
        "players": [place["name"] for place in participants],
        "profiles": {place["name"]: place["profile_id"] for place in participants},
    }
    if rules["rules_version"] == DEFAULT_MODE and any("start_score" in place for place in participants):
        data["start_scores"] = [place.get("start_score", data["start_score"]) for place in participants]
    return data


def rule_data(rules: dict) -> dict:
    version = rules.get("rules_version", DEFAULT_MODE)
    if version not in TOURNAMENT_MODES:
        raise ValueError("Spielmodus ohne Siegerpflicht im Turnier")
    spec = mode_for(version)
    options = {name: value for name, value in rules.items() if name != "rules_version"}
    return {"rules_version": version, **spec.encode(spec.validate(options))}


def valid_best_of(value) -> bool:
    return type(value) is int and 1 <= value <= BEST_OF_MAX and value % 2 == 1


def validate_phase_rules(phase, starts=()) -> None:
    rules = phase["rules"]
    if rules != rule_data(rules) or not valid_best_of(phase["best_of"]):
        raise ValueError("Ungültige Phasenregeln oder Best of")
    if "starter" in phase and phase["starter"] not in ("seeded", "bull_off", "random"):
        raise ValueError("Ungültige Anwurfregel")
    if rules["rules_version"] == DEFAULT_MODE:
        reject_unfinishable_start(rules, {rules["start_score"], *starts})
        if rules["legs_to_win_set"] != 1 or rules["sets_to_win_match"] != 1:
            raise ValueError("In Turnierphasen bestimmt Best of die Anzahl der Legs")


def validate_swiss(phase, count):
    from .swiss import default_target

    wins = phase.get("win_target", default_target(count))
    losses = phase.get("loss_limit", default_target(count))
    if any(type(n) is not int or not 1 <= n <= 16 for n in (wins, losses)):
        raise ValueError("Swiss benötigt 1 bis 16 Siege und Niederlagen als Grenzen")
    draw = phase["first_round"]
    seed = phase.get("draw_seed")
    if not ((draw == "random" and type(seed) is int and 0 <= seed < SEED_LIMIT)
            or (draw == "seeded" and "draw_seed" not in phase)):
        raise ValueError("Ungültige Auslosung für die erste Swiss-Runde")
    allowed = {f"{w}-{l}" for w in range(wins) for l in range(losses)}
    if any(key not in allowed or not valid_best_of(value) for key, value in phase["record_best_of"].items()):
        raise ValueError("Ungültiges Best of für diese Swiss-Bilanz")


def validate_double(phase, rounds):
    for key, limit in (("round_best_of", rounds), ("loser_round_best_of", 2 * rounds - 2)):
        if any(round_number not in {str(n) for n in range(1, limit + 1)} or not valid_best_of(value)
               for round_number, value in phase[key].items()):
            raise ValueError("Ungültiges Best of für diese Double-Elimination-Runde")
    if "final_best_of" in phase and not valid_best_of(phase["final_best_of"]):
        raise ValueError("Ungültiges Best of für das Grand Final")


def validate_phases(phases, count, starts, *, new=False) -> None:
    if not phases:
        raise ValueError("Mindestens eine Phase ist erforderlich")
    after_swiss = False
    for index, phase in enumerate(phases):
        validate_phase_rules(phase, starts)
        if phase["kind"] == "knockout":
            rounds = (count - 1).bit_length()
            if index != len(phases) - 1 or count < 2:
                raise ValueError("K.-o. benötigt mindestens zwei Teilnehmer und schließt das Turnier ab")
            if type(phase.get("third_place", False)) is not bool:
                raise ValueError("Ungültige Vorgabe für das Spiel um Platz 3")
            for key, value in phase["round_best_of"].items():
                if key not in {str(n) for n in range(1, rounds + 1)} or not valid_best_of(value):
                    raise ValueError("Ungültiges Best of für diese K.-o.-Runde")
        elif phase["kind"] == "double_elimination":
            if index != len(phases) - 1 or count < 3:
                raise ValueError("Double Elimination benötigt mindestens drei Teilnehmer und schließt das Turnier ab")
            validate_double(phase, (count - 1).bit_length())
        elif phase["kind"] == "groups":
            groups, advance = phase["group_count"], phase["advance"]
            if type(groups) is not int or type(advance) is not int or not (
                1 <= groups <= count // 2 and 1 <= advance <= count // groups
            ):
                raise ValueError("Gruppenzahl oder Anzahl Weiterkommender ist ungültig")
            if "group_size" in phase:
                size = phase["group_size"]
                if type(size) is not int or not 2 <= size <= 16 or groups != (count + size - 1) // size:
                    raise ValueError("Ungültige Gruppengröße")
                # Bestehende Journale mit dieser Einstellung behalten ihre damalige Einteilung.
                if new and after_swiss and size == 2:
                    raise ValueError("Nach Swiss muss die maximale Gruppengröße mindestens drei betragen")
            count = groups * advance
            if count < 2 and index < len(phases) - 1:
                raise ValueError("Mindestens zwei Spieler müssen in die nächste Phase weiterkommen")
        elif phase["kind"] == "swiss":
            if count < 3:
                raise ValueError("Swiss benötigt mindestens drei Teilnehmer")
            validate_swiss(phase, count)
            after_swiss = True
            # Die genaue Anzahl der Weiterkommenden steht erst später fest.
        else:
            raise ValueError("Unbekannte Turnierphase")


def link_match(conn, link: TournamentMatch, match_id: str) -> None:
    if link.phase_index is not None:
        conn.execute(
            "INSERT INTO tournament_phase_log (tournament_id,phase_index,pair_id,match_id,seeds_json,best_of) "
            "VALUES (?,?,?,?,?,?)",
            (link.tournament_id, link.phase_index, link.pair_id, match_id, json.dumps(link.seeds), link.best_of),
        )
        return
    conn.execute(
        "INSERT INTO tournament_log (tournament_id, pair_id, match_id, first_seed, second_seed) VALUES (?, ?, ?, ?, ?)",
        (link.tournament_id, link.pair_id, match_id, *link.seeds),
    )


def phase_journal(read, tournament_id: str) -> list:
    return read(
        "SELECT phase_index,pair_id,match_id,seeds_json,best_of FROM tournament_phase_log "
        "WHERE tournament_id=? ORDER BY log_id", (tournament_id,),
    )


def withdrawals(read, tournament_id: str) -> list:
    return read("SELECT seed, after_entries FROM tournament_withdrawals WHERE tournament_id=? ORDER BY withdrawal_id",
                (tournament_id,))


def withdraw(conn, tournament_id: str, seed: int) -> None:
    conn.execute(
        "INSERT INTO tournament_withdrawals (tournament_id, seed, after_entries) "
        "SELECT ?, ?, COUNT(*) FROM tournament_phase_log WHERE tournament_id=?", (tournament_id, seed, tournament_id),
    )


def abort(conn, tournament_id: str) -> None:
    setup = get(lambda sql, params: conn.execute(sql, params).fetchall(), tournament_id)
    table = "tournament_phase_log" if "phases" in setup else "tournament_log"
    conn.execute(f"INSERT INTO {table} (tournament_id) VALUES (?)", (tournament_id,))


def check_tournaments(conn, version, results: dict[str, TournamentResult]) -> list[str]:
    """Prüft Aufstellungen und Verknüpfungen in einem bereits geöffneten Backup."""
    from .store import CorruptDatabaseError
    from .tournament_phases import overview

    profile_ids = {row[0] for row in conn.execute("SELECT profile_id FROM profiles")}
    problems = []
    for tournament_id, raw in conn.execute("SELECT tournament_id, setup_json FROM tournaments"):
        try:
            setup = json.loads(raw)
            participants, rules, seed = setup["participants"], setup["rules"], setup["seed"]
            phases = setup.get("phases") if version >= 5 else None
            read = lambda sql, args: conn.execute(sql, args).fetchall()
            exits = withdrawals(read, tournament_id) if version >= 6 else []
            if exits and phases is None:
                raise ValueError("Aufgabe ohne Turnierphasen")
            if version >= 5:
                table = "tournament_log" if "phases" in setup else "tournament_phase_log"
                if conn.execute(f"SELECT 1 FROM {table} WHERE tournament_id=? LIMIT 1", (tournament_id,)).fetchone():
                    raise ValueError("Turnierverknüpfungen verwenden das falsche Format")
                if "phases" in setup and not isinstance(phases, list):
                    raise ValueError("Ungültige Phasenliste")
            names = [entry["name"] for entry in participants]
            ids = [entry["profile_id"] for entry in participants if entry["profile_id"] is not None]
            empty_name = any(
                not isinstance(place["name"], str) or not (
                    normalize_guest_name(place["name"]) if place["profile_id"] is None else place["name"].strip()
                )
                for place in participants
            )
            if (not (3 <= len(names) <= 16 if phases is not None else 4 <= len(names) <= 8) or empty_name
                    or len(set(names)) != len(names) or len(set(ids)) != len(ids) or set(ids) - profile_ids):
                raise ValueError("ungültige Teilnehmerliste oder fehlendes Profil")
            if seed is not None and (type(seed) is not int or not 0 <= seed < SEED_LIMIT):
                raise ValueError("ungültiger Seed")
            if rules["rules_version"] not in TOURNAMENT_MODES:
                raise ValueError("Spielmodus ohne Siegerpflicht")
            for place in participants:
                if "start_score" in place:
                    if not any(item["rules_version"] == DEFAULT_MODE
                               for item in ([rules] if phases is None else [p["rules"] for p in phases])):
                        raise ValueError("Handicap ist nur in X01 verfügbar")
                    START_SCORE_FIELD.value(place["start_score"])
            if phases is not None:
                if "snake" in setup and setup["snake"] is not True:
                    raise ValueError("Ungültige Gruppenverteilung")
                seeding = setup["seeding"]
                if seeding not in ("input", "random", "profile_average") or (seeding == "random") != (seed is not None):
                    raise ValueError("Ungültige Setzliste")
                validate_phases(phases, len(names), [p["start_score"] for p in participants if "start_score" in p])
                if phases[0]["rules"] != rules:
                    raise ValueError("Erste Phase und Turnierregeln weichen ab")
                for index, match_id, seeds_json, best_of, started in conn.execute(
                    "SELECT l.phase_index,l.match_id,l.seeds_json,l.best_of,e.data_json FROM tournament_phase_log l "
                    "LEFT JOIN events e ON e.match_id=l.match_id AND e.seq=1 "
                    "WHERE l.tournament_id=? AND l.match_id IS NOT NULL", (tournament_id,),
                ):
                    seeds = json.loads(seeds_json)
                    if (len(seeds) < 2 or (best_of != 0 and len(seeds) != 2) or len(set(seeds)) != len(seeds)
                            or any(type(s) is not int or not 1 <= s <= len(names) for s in seeds)):
                        raise ValueError("Ungültige Setzplätze für Partie " + match_id)
                    # Die Projektion prüft den Anwurf in Journalreihenfolge. Hier werden
                    # die zur gespeicherten Spielreihenfolge gehörenden Regeln und Profile geprüft.
                    actual = json.loads(started)
                    ordered = sorted(seeds, key=lambda s: actual["players"].index(participants[s - 1]["name"]))
                    config = pairing_config(setup, ordered, phase_index=index, best_of=best_of)
                    expected = MatchConfig(match_id, **config).to_data()
                    if actual != expected:
                        raise ValueError("Aufstellung oder Regeln von Partie " + match_id + " weichen ab")
                entries = phase_journal(read, tournament_id)
                overview({**setup, "tournament_id": tournament_id}, entries, results.__getitem__, exits)
                continue
            sample = pairing_config(setup, (1, 2))
            if MatchConfig(tournament_id, **sample).to_data() != {"match_id": tournament_id, **sample}:
                raise ValueError("ungültige Turnierregeln")
            for match_id, first, second, started in conn.execute(
                "SELECT l.match_id, l.first_seed, l.second_seed, e.data_json FROM tournament_log l "
                "LEFT JOIN events e ON e.match_id=l.match_id AND e.seq=1 "
                "WHERE l.tournament_id=? AND l.match_id IS NOT NULL", (tournament_id,),
            ):
                expected = {"match_id": match_id, **pairing_config(setup, (first, second))}
                if json.loads(started) != expected:
                    raise ValueError(f"Aufstellung oder Regeln von Partie {match_id} weichen ab")
        except (CorruptDatabaseError, IndexError, KeyError, TypeError, ValueError) as exc:
            problems.append(f"Turnier {tournament_id}: {exc}")
    return problems
