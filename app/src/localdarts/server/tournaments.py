"""K.-o.-Plan aus Turnieraufstellung und dauerhaft gespeicherten Partieergebnissen."""

import json
import secrets
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import AfterValidator, Field, StringConstraints, ValidationError, model_validator

from localdarts.game import MatchStatus
from localdarts.game.config import reject_unfinishable_start
from localdarts.game.modes.registry import DEFAULT_MODE, mode_for
from localdarts.game.modes.x01 import START_SCORE_FIELD
from localdarts.profile_fields import validate_profile_id
from localdarts.storage import CorruptDatabaseError, EventStore
from localdarts.storage.tournament_phases import overview as phase_overview
from localdarts.storage.tournaments import (
    SEED_LIMIT, normalize_guest_name, rule_data, valid_best_of, validate_double, validate_phase_rules,
    validate_phases, validate_swiss,
)

from .schemas import BullOffResult, _Body, _guest_name

# Setzplatzreihenfolge in den Blättern, von oben nach unten.
_BRACKETS = {4: (1, 4, 2, 3), 8: (1, 8, 4, 5, 2, 7, 3, 6)}


class Participant(_Body):
    start_score: int | None = None


class Guest(Participant):
    guest_name: str


class Profile(Participant):
    profile_id: Annotated[str, AfterValidator(validate_profile_id)]


class PhaseOptions(_Body):
    rules: dict = Field(default_factory=dict)
    best_of: int = 1
    starter: Literal["seeded", "bull_off", "random"] = "seeded"


class Knockout(PhaseOptions):
    kind: Literal["knockout"]
    round_best_of: dict[str, int] = Field(default_factory=dict)
    third_place: bool = False


class DoubleElimination(PhaseOptions):
    kind: Literal["double_elimination"]
    round_best_of: dict[str, int] = Field(default_factory=dict)
    loser_round_best_of: dict[str, int] = Field(default_factory=dict)
    final_best_of: int | None = None


class Groups(PhaseOptions):
    kind: Literal["groups"]
    group_count: Annotated[int, Field(ge=1, le=8)] = 1
    group_size: Annotated[int, Field(ge=2, le=16)] | None = None
    advance: Annotated[int, Field(ge=1, le=16)] = 1


class Swiss(PhaseOptions):
    kind: Literal["swiss"]
    first_round: Literal["random", "seeded"] = "random"
    draw_seed: Annotated[int, Field(ge=0, lt=SEED_LIMIT)] | None = None
    win_target: Annotated[int, Field(ge=1, le=16)] | None = None
    loss_limit: Annotated[int, Field(ge=1, le=16)] | None = None
    record_best_of: dict[str, int] = Field(default_factory=dict)

    def options(self, *, draw_seed=0):
        data = self.model_dump(exclude_none=True)
        if self.first_round == "random" and self.draw_seed is None:
            data["draw_seed"] = draw_seed
        return data


Phase = Annotated[Knockout | DoubleElimination | Groups | Swiss, Field(discriminator="kind")]
Seeding = Literal["input", "random", "profile_average"]


class NewTournament(_Body):
    participants: Annotated[list[Guest | Profile], Field(min_length=3, max_length=16)]
    rules: dict | None = None
    phases: list[Phase] | None = None
    seeding: Seeding = "input"
    seed: Annotated[int, Field(ge=0, lt=SEED_LIMIT)] | None = None

    @model_validator(mode="after")
    def validate_setup(self):
        if self.seeding != "random" and self.seed is not None:
            raise ValueError("Ein Zufallsseed erfordert zufällige Setzung")
        phases = self.phase_data()
        if phases is None:
            if ("phases" in self.model_fields_set or not 4 <= len(self.participants) <= 8
                    or self.seeding == "profile_average"):
                raise ValueError("Der Baukasten benötigt eine Phasenliste")
            if "rules" in self.model_fields_set and self.rules is None:
                raise ValueError("Ungültige Spielregeln")
            rules = self.rule_data()
            x01 = rules["rules_version"] == DEFAULT_MODE
        else:
            if "rules" in self.model_fields_set:
                raise ValueError("Spielregeln werden je Phase angegeben")
            validate_phases(phases, len(self.participants), self.start_scores_by_slot().values(), new=True)
            x01 = any(item["rules"]["rules_version"] == DEFAULT_MODE for item in phases)
        for place in self.participants:
            if "start_score" in place.model_fields_set:
                if not x01:
                    raise ValueError("Handicap ist nur in X01 verfügbar")
                START_SCORE_FIELD.value(place.start_score)
        if phases is None and x01:
            starts = {rules["start_score"], *self.start_scores_by_slot().values()}
            reject_unfinishable_start(rules, starts)
        return self

    def rule_data(self) -> dict:
        return rule_data(self.rules or {})

    def phase_data(self, *, create=False) -> list[dict] | None:
        if self.phases is None:
            return None
        count = len(self.participants)
        phases = []
        for phase in self.phases:
            if isinstance(phase, Swiss):
                seed = (secrets.randbelow(SEED_LIMIT)
                        if create and phase.first_round == "random" and phase.draw_seed is None else 0)
                data = phase.options(draw_seed=seed)
            else:
                data = phase.model_dump(exclude_none=True)
            data["rules"] = rule_data(phase.rules)
            if "starter" not in phase.model_fields_set:
                del data["starter"]
            if isinstance(phase, Groups):
                if "group_size" in phase.model_fields_set:
                    if phase.group_size is None or "group_count" in phase.model_fields_set:
                        raise ValueError("Gruppengröße oder Gruppenanzahl angeben")
                    data["group_count"] = (count + phase.group_size - 1) // phase.group_size
                count = data["group_count"] * phase.advance
            phases.append(data)
        return phases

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


class TemplateName(_Body):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class TemplateGroups(Groups):
    group_by: Literal["size", "count"] | None = None


class TournamentTemplate(TemplateName):
    seeding: Seeding = "input"
    phases: Annotated[list[Annotated[Knockout | DoubleElimination | TemplateGroups | Swiss,
                                     Field(discriminator="kind")]], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_phases(self):
        counts = set(range(3, 17))
        after_swiss = False
        for index, phase in enumerate(self.phases):
            validate_phase_rules(phase.model_dump() | {"rules": rule_data(phase.rules)})
            if isinstance(phase, TemplateGroups):
                if "group_size" in phase.model_fields_set and (
                    phase.group_size is None or "group_count" in phase.model_fields_set
                ):
                    raise ValueError("Gruppengröße oder Gruppenanzahl angeben")
                if (phase.group_by == "size" and "group_count" in phase.model_fields_set
                        or phase.group_by == "count" and "group_size" in phase.model_fields_set):
                    raise ValueError("Gruppeneinstellung passt nicht zur Einteilung")
                next_counts = set()
                size = phase.group_size or 4
                if after_swiss and size == 2:
                    raise ValueError("Nach Swiss muss die maximale Gruppengröße mindestens drei betragen")
                fixed_count = phase.group_count if "group_count" in phase.model_fields_set else None
                for count in counts:
                    groups = fixed_count or (count + size - 1) // size
                    if groups <= count // 2:
                        limit = count // groups
                        advances = (phase.advance,) if "advance" in phase.model_fields_set else range(1, limit + 1)
                        next_counts.update(groups * advance for advance in advances if advance <= limit)
                counts = next_counts if index == len(self.phases) - 1 else next_counts - {1}
                if not counts:
                    raise ValueError("Gruppenaufteilung passt zu keiner möglichen Teilnehmerzahl")
            elif isinstance(phase, Swiss):
                after_swiss = True
                counts = {count for count in counts if count >= 3}
                if not counts:
                    raise ValueError("Swiss benötigt mindestens drei Teilnehmer")
                validate_swiss(phase.options(), max(counts))
            elif isinstance(phase, DoubleElimination):
                if index != len(self.phases) - 1 or max(counts) < 3:
                    raise ValueError("Double Elimination muss das Turnier mit mindestens drei Teilnehmern abschließen")
                validate_double(phase.model_dump(exclude_none=True), 4)
            elif index != len(self.phases) - 1 or any(
                key not in ("1", "2", "3", "4") or not valid_best_of(value)
                for key, value in phase.round_best_of.items()
            ):
                raise ValueError("Ungültige K.-o.-Phase oder Rundenvorgabe")
        return self

    def data(self):
        # Fehlende Gruppenwerte bleiben Empfehlungen für die spätere Teilnehmerzahl.
        return {
            "name": self.name, "seeding": self.seeding,
            "phases": [phase.model_dump(exclude_unset=True) | {"rules": rule_data(phase.rules)}
                       for phase in self.phases],
        }


def template_list(store):
    items = []
    for template_id, raw in store.tournament_template_rows():
        try:
            name = TemplateName(name=json.loads(raw)["name"]).name
        except (ValueError, KeyError, TypeError):
            name = "Ungültige Vorlage"
        items.append({"id": template_id, "name": name})
    return sorted(items, key=lambda item: (item["name"].casefold(), item["id"]))


def load_template(store, template_id):
    raw = store.tournament_template_json(template_id)
    if raw is None:
        raise HTTPException(404, "tournament_template_not_found")
    try:
        return TournamentTemplate.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(422, "invalid_tournament_template") from None


def save_template(store, template, template_id=None):
    if any(item["name"].casefold() == template.name.casefold() and item["id"] != template_id
           for item in template_list(store)):
        raise HTTPException(409, "tournament_template_name_exists")
    template_id = template_id or uuid4().hex
    store.save_tournament_template(template_id, template.data())
    return {"id": template_id, **template.data()}


class StartPairing(_Body):
    pair_id: Annotated[int, Field(ge=1)]


class StartTournamentMatch(StartPairing):
    starter_seed: Annotated[int, Field(ge=1, le=16)] | None = None
    expected_seeds: Annotated[list[int], Field(min_length=2, max_length=2)] | None = None
    bull_off_result: BullOffResult | None = None


class AbortTournament(_Body):
    pass


class HideTournament(_Body):
    pass


class WithdrawParticipant(_Body):
    seed: Annotated[int, Field(ge=1, le=16)]


def overview(store: EventStore, tournament_id: str) -> dict:
    setup = store.tournament_setup(tournament_id)
    if setup is None:
        raise HTTPException(404, "tournament_not_found")
    if "phases" in setup:
        return phase_overview(setup, store.tournament_phase_journal(tournament_id), store.tournament_match_result,
                              store.tournament_withdrawals(tournament_id))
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
            if round_number > 1:
                rows[pair_id]["sources"] = ((pair_id * 2, "winner"), (pair_id * 2 + 1, "winner"))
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
    if "phases" in bracket:
        return not phase_match_locked(store, match_id, tournament_id)
    return bracket["status"] != "aborted" and any(
        pair["match_id"] == match_id and not pair["locked"] for pair in bracket["pairings"]
    )


def phase_match_locked(store: EventStore, match_id: str, tournament_id: str | None = None) -> bool:
    tournament_id = tournament_id or store.tournament_for_match(match_id)
    if tournament_id is None:
        return False
    journal = store.tournament_phase_journal(tournament_id)
    exits = store.tournament_withdrawals(tournament_id)
    return bool(journal and (journal[-1][2] != match_id or (exits and exits[-1][1] == len(journal))))
