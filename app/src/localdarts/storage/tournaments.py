"""Append-only Turnieraufstellung und Verknüpfungen zu normalen Partien."""

import json
import re
from dataclasses import dataclass
from random import Random
from uuid import uuid4

from localdarts.game import MatchConfig
from localdarts.game.modes.registry import DEFAULT_MODE
from localdarts.game.modes.x01 import START_SCORE_FIELD

from .profiles import resolve_lineup

TOURNAMENT_MODES = (DEFAULT_MODE, "gotcha-v1", "elimination-v1")
SEED_LIMIT = 2 ** 53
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


@dataclass(frozen=True)
class TournamentMatch:
    tournament_id: str
    pair_id: int
    seeds: tuple[int, int]


def normalize_guest_name(name: str) -> str:
    """Unicode-Leerraum einschließlich des von der UI getrimmten BOM."""
    return _GUEST_NAME_EDGES.sub("", name)


def create(conn, slots, rules: dict, seed: int | None, at: float, start_scores=None) -> str:
    assignments, _ = resolve_lineup(conn, slots)
    participants = [{"name": name, "profile_id": pid} for name, pid in assignments.items()]
    for (slot, _, _), participant in zip(sorted(slots), participants, strict=True):
        if start_scores and slot in start_scores:
            participant["start_score"] = start_scores[slot]
    if seed is not None:
        Random(seed).shuffle(participants)
    setup = {"participants": participants, "rules": rules, "seed": seed}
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


def pairing_config(setup: dict, seeds: tuple[int, int]) -> dict:
    participants = [setup["participants"][seed - 1] for seed in seeds]
    data = {
        **setup["rules"],
        "players": [place["name"] for place in participants],
        "profiles": {place["name"]: place["profile_id"] for place in participants},
    }
    if any("start_score" in place for place in participants):
        data["start_scores"] = [place.get("start_score", data["start_score"]) for place in participants]
    return data


def link_match(conn, link: TournamentMatch, match_id: str) -> None:
    conn.execute(
        "INSERT INTO tournament_log (tournament_id, pair_id, match_id, first_seed, second_seed) VALUES (?, ?, ?, ?, ?)",
        (link.tournament_id, link.pair_id, match_id, *link.seeds),
    )


def abort(conn, tournament_id: str) -> None:
    conn.execute("INSERT INTO tournament_log (tournament_id) VALUES (?)", (tournament_id,))


def check_tournaments(conn) -> list[str]:
    """Prüft Aufstellungen und Verknüpfungen in einem bereits geöffneten Backup."""
    profile_ids = {row[0] for row in conn.execute("SELECT profile_id FROM profiles")}
    problems = []
    for tournament_id, raw in conn.execute("SELECT tournament_id, setup_json FROM tournaments"):
        try:
            setup = json.loads(raw)
            participants, rules, seed = setup["participants"], setup["rules"], setup["seed"]
            names = [entry["name"] for entry in participants]
            ids = [entry["profile_id"] for entry in participants if entry["profile_id"] is not None]
            empty_name = any(
                not isinstance(place["name"], str) or not (
                    normalize_guest_name(place["name"]) if place["profile_id"] is None else place["name"].strip()
                )
                for place in participants
            )
            if (not 4 <= len(names) <= 8 or empty_name
                    or len(set(names)) != len(names) or len(set(ids)) != len(ids) or set(ids) - profile_ids):
                raise ValueError("ungültige Teilnehmerliste oder fehlendes Profil")
            if seed is not None and (type(seed) is not int or not 0 <= seed < SEED_LIMIT):
                raise ValueError("ungültiger Seed")
            if rules["rules_version"] not in TOURNAMENT_MODES:
                raise ValueError("Spielmodus ohne Siegerpflicht")
            for place in participants:
                if "start_score" in place:
                    if rules["rules_version"] != DEFAULT_MODE:
                        raise ValueError("Handicap ist nur in X01 verfügbar")
                    START_SCORE_FIELD.value(place["start_score"])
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
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            problems.append(f"Turnier {tournament_id}: {exc}")
    return problems
