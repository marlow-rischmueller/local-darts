"""K.-o.-Plan aus Turnieraufstellung und dauerhaft gespeicherten Partieergebnissen."""

import secrets
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import AfterValidator, Field, model_validator

from localdarts.game import MatchStatus
from localdarts.game.config import reject_unfinishable_start
from localdarts.game.modes.registry import DEFAULT_MODE, mode_for
from localdarts.game.modes.x01 import START_SCORE_FIELD
from localdarts.profile_fields import validate_profile_id
from localdarts.storage import CorruptDatabaseError, EventStore
from localdarts.storage.tournaments import SEED_LIMIT, TOURNAMENT_MODES, normalize_guest_name

from .schemas import _Body, _guest_name

# Setzplatzreihenfolge in den Blättern, von oben nach unten.
_BRACKETS = {4: (1, 4, 2, 3), 8: (1, 8, 4, 5, 2, 7, 3, 6)}


class Participant(_Body):
    start_score: int | None = None


class Guest(Participant):
    guest_name: str


class Profile(Participant):
    profile_id: Annotated[str, AfterValidator(validate_profile_id)]


class NewTournament(_Body):
    participants: Annotated[list[Guest | Profile], Field(min_length=4, max_length=8)]
    rules: dict = Field(default_factory=dict)
    seeding: Literal["input", "random"] = "input"
    seed: Annotated[int, Field(ge=0, lt=SEED_LIMIT)] | None = None

    @model_validator(mode="after")
    def validate_setup(self):
        if self.seeding == "input" and self.seed is not None:
            raise ValueError("Ein Zufallsseed erfordert zufällige Setzung")
        rules = self.rule_data()
        for place in self.participants:
            if "start_score" in place.model_fields_set:
                if rules["rules_version"] != DEFAULT_MODE:
                    raise ValueError("Handicap ist nur in X01 verfügbar")
                START_SCORE_FIELD.value(place.start_score)
        if rules["rules_version"] == DEFAULT_MODE:
            starts = {rules["start_score"], *self.start_scores_by_slot().values()}
            reject_unfinishable_start(rules, starts)
        return self

    def rule_data(self) -> dict:
        version = self.rules.get("rules_version", DEFAULT_MODE)
        if version not in TOURNAMENT_MODES:
            raise ValueError("Spielmodus ohne Siegerpflicht im Turnier")
        spec = mode_for(version)
        options = {name: value for name, value in self.rules.items() if name != "rules_version"}
        return {"rules_version": version, **spec.encode(spec.validate(options))}

    def slots(self) -> list:
        return [
            (slot, _guest_name(normalize_guest_name(place.guest_name), slot), None) if isinstance(place, Guest)
            else (slot, None, place.profile_id)
            for slot, place in enumerate(self.participants, start=1)
        ]

    def random_seed(self) -> int | None:
        if self.seeding == "random":
            return self.seed if self.seed is not None else secrets.randbelow(SEED_LIMIT)
        return None

    def start_scores_by_slot(self) -> dict[int, int]:
        return {slot: place.start_score for slot, place in enumerate(self.participants, 1)
                if place.start_score is not None}


class StartPairing(_Body):
    pair_id: Annotated[int, Field(ge=1, le=7)]


class AbortTournament(_Body):
    pass


def overview(store: EventStore, tournament_id: str) -> dict:
    setup = store.tournament_setup(tournament_id)
    if setup is None:
        raise HTTPException(404, "tournament_not_found")
    participants = setup["participants"]
    leaves = _BRACKETS[4 if len(participants) == 4 else 8]
    journal = store.tournament_journal(tournament_id)
    attempts = {pair_id: (match_id, (first, second)) for pair_id, match_id, first, second in journal if match_id}
    locked = {
        child: seed
        for pair_id, (_, seeds) in attempts.items()
        if pair_id < len(leaves) // 2
        for child, seed in zip((pair_id * 2, pair_id * 2 + 1), seeds, strict=True)
    }

    rows = {}
    active_match_id = None
    width = len(leaves) // 2
    round_number = 1
    while width:
        for pair_id in range(width, width * 2):
            if round_number == 1:
                index = (pair_id - width) * 2
                seeds = tuple(seed if seed <= len(participants) else None for seed in leaves[index:index + 2])
            else:
                seeds = (rows[pair_id * 2]["winner"], rows[pair_id * 2 + 1]["winner"])

            match_id, winner = None, None
            result_changed = False
            if pair_id in attempts:
                match_id, started_with = attempts[pair_id]
                if started_with != seeds or any(seed is None for seed in seeds):
                    raise CorruptDatabaseError(f"Turnier {tournament_id}: Aufstellung in Paarung {pair_id} weicht ab")
                state = store.load_match(match_id).state()
                names = {participants[seed - 1]["name"]: seed for seed in started_with}
                if list(names) != list(state.scores):
                    raise CorruptDatabaseError(f"Turnier {tournament_id}: Spieler in Partie {match_id} weichen ab")
                if state.status is MatchStatus.BEENDET:
                    if state.winner not in names:
                        raise CorruptDatabaseError(f"Turnier {tournament_id}: Partie {match_id} beendet ohne Sieger")
                    winner = names[state.winner]
                    status = "finished"
                elif state.status is MatchStatus.ABGEBROCHEN:
                    status = "aborted"
                else:
                    status = "running"
                if pair_id in locked:
                    result_changed = winner != locked[pair_id]
                    winner = locked[pair_id]
                    status = "finished"
                if status == "running":
                    active_match_id = match_id
            elif None not in seeds:
                status = "ready"
            elif round_number == 1:
                status, winner = "bye", seeds[0]
            else:
                status = "waiting"
            rows[pair_id] = {
                "pair_id": pair_id, "round": round_number, "seeds": seeds, "match_id": match_id,
                "status": status, "winner": winner, "locked": pair_id in locked, "result_changed": result_changed,
            }
        round_number += 1
        width //= 2

    aborted = any(match_id is None for _, match_id, _, _ in journal)
    winner = None if aborted else rows[1]["winner"]
    status = "aborted" if aborted else "finished" if winner is not None else "active"
    next_pairing = None
    if status == "active" and active_match_id is None:
        next_pairing = next((row["pair_id"] for row in rows.values() if row["status"] in ("ready", "aborted")), None)
    return {
        **setup, "mode_name": mode_for(setup["rules"]["rules_version"]).name,
        "pairings": list(rows.values()), "status": status, "winner": winner,
        "active_match_id": active_match_id, "next_pairing_id": next_pairing,
    }


def can_reopen_pairing(store: EventStore, match_id: str) -> bool:
    tournament_id = store.tournament_for_match(match_id)
    if tournament_id is None:
        return False
    bracket = overview(store, tournament_id)
    return bracket["status"] != "aborted" and any(
        pair["match_id"] == match_id and not pair["locked"] for pair in bracket["pairings"]
    )
