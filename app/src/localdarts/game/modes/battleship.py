"""Schiffe versenken mit reproduzierbar platzierten, verdeckten Flotten."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from enum import Enum, auto
from typing import Self, TYPE_CHECKING

from ._arcade import BOARD_SECTORS, match_statistics, ring_stage, seeded_order, statistics_rows
from .base import ConfigField, DartView, FinishExample, ModeSpec, RulesView, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig


_ROUNDS = 20
_SHIP_NAMES = {4: "Schlachtschiff", 3: "Kreuzer", 2: "Zerstörer"}
type Field = tuple[int, int]  # Segment und Ringstufe. 0 steht für das gesamte Segment.
type Fleet = tuple[frozenset[Field], ...]


class Difficulty(Enum):
    EINFACH = auto()
    SCHWER = auto()
    EXPERTE = auto()


def _place_fleet(seed: bytes, simple: bool) -> Fleet:
    order = seeded_order(seed + b":segments:", list(BOARD_SECTORS))
    if not simple:
        return tuple(
            frozenset((number, ring) for ring in seeded_order(seed + f":rings:{number}:".encode(), [1, 2, 3, 4])[:size])
            for number, size in zip(order, (4, 3, 3, 2, 2))
        )

    cycle = BOARD_SECTORS * 2
    available = set(BOARD_SECTORS)
    ships = []
    starts = [BOARD_SECTORS.index(number) for number in order]
    for size in (4, 3, 2):
        ship = next(set(cycle[i:i + size]) for i in starts if available.issuperset(cycle[i:i + size]))
        ships.append(frozenset((number, 0) for number in ship))
        available.difference_update(ship)
    return tuple(ships)


def _correction_ring(config: MatchConfig, dart: DartView) -> int:
    return 0 if config.difficulty is Difficulty.EINFACH else ring_stage(dart)


class BattleshipRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.simple = config.difficulty is Difficulty.EINFACH
        self.fleets: dict[str, Fleet] = {}
        self.scan_order: dict[str, tuple[Field, ...]] = {}
        for owner in config.players:
            seed = f"{config.rules_version}:{config.match_id}:{owner}".encode("utf-8")
            ships = _place_fleet(seed, self.simple)
            self.fleets[owner] = ships
            self.scan_order[owner] = seeded_order(seed + b":bull:", sorted(set().union(*ships)))
        self.known: dict[str, dict[Field, str]] = {owner: {} for owner in config.players}
        self.scores = dict.fromkeys(config.players, 0)
        self.reached_at = dict.fromkeys(config.players, (0, 0))
        self.targets = {name: config.player_at(i + 1) for i, name in enumerate(config.players)}
        self.turn = 0
        self.confirmed = False
        self.completed_by: str | None = None
        self.dart_count = 0

    def copy(self) -> Self:
        rules = copy(self)
        # play ersetzt den Eintrag der Zielflotte durch eine neue Karte.
        rules.known = self.known.copy()
        rules.scores = self.scores.copy()
        rules.reached_at = self.reached_at.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.confirmed and (self.completed_by is not None or self.turn == _ROUNDS * len(self.config.players))

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    @property
    def winner(self) -> str | None:
        if not self.finished:
            return None
        return self.completed_by or min(self.config.players, key=lambda name: (-self.scores[name], self.reached_at[name]))

    def _throw(self, dart: DartView, target: str, known: dict[Field, str]) -> str:
        number, multiplier = dart.segment.base, dart.segment.multiplier
        if number == 0:
            return "Fehlwurf"
        if number == 25:
            if self.config.difficulty is Difficulty.EXPERTE:
                known[25, multiplier] = "water"
                return "Wasser"
            field = next((field for field in self.scan_order[target] if field not in known), None)
            if field is None:
                return "Bull · kein verdecktes Schiffsfeld"
            known[field] = "revealed"
            return "Bull · Schiffsfeld aufgedeckt"

        field = number, _correction_ring(self.config, dart)
        ships = self.fleets[target]
        ship = next((ship for ship in ships if field in ship), None)
        hit = ship is not None and known.get(field) != "hit"
        effect = "Treffer" if hit else "Bereits getroffen" if ship else "Wasser"
        known[field] = "hit" if ship else "water"
        if self.simple and multiplier == 2:
            index = BOARD_SECTORS.index(number)
            for offset in (-1, 1):
                neighbour = BOARD_SECTORS[(index + offset) % len(BOARD_SECTORS)], 0
                known.setdefault(neighbour, "revealed" if any(neighbour in ship for ship in ships) else "water")
            effect += " · Nachbarn aufgedeckt"
        if self.simple and multiplier == 3 and ship:
            hit = hit or any(known.get(cell) != "hit" for cell in ship)
            known.update(dict.fromkeys(ship, "hit"))
        if hit and all(known.get(cell) == "hit" for cell in ship):
            return f"{_SHIP_NAMES[len(ship)]} versenkt"
        if not ship and self.config.difficulty is Difficulty.SCHWER and any(n == number for n, _ in self.scan_order[target]):
            known[number, 0] = "sighted"
            return "Schiff gesichtet"
        return effect

    def play(self, visit: Visit) -> None:
        self.confirmed = False
        player = visit.player
        target = self.targets[player]
        known = self.known[target].copy()
        visit.start_score = score = self.scores[player]
        slot = 0
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            voided = self.completed_by is not None and not dart.removed
            effect = None
            if not (dart.removed or voided):
                self.dart_count += 1
                effect = self._throw(dart, target, known)
                hits = {field for field, status in known.items() if status == "hit"}
                count = len({number for number, _ in hits})
                if count > score:
                    score = count
                    self.reached_at[player] = self.turn, slot
                if len(hits) == len(self.scan_order[target]):
                    self.completed_by = player
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=score, effect=effect, voided=voided,
            )
        self.known[target] = known
        self.scores[player] = score
        # Ein rückwirkender Sieg lässt die alte Schlussaufnahme zur Bestätigung offen.
        visit.stopped = self.completed_by is not None

    def close(self, visit: Visit) -> None:
        self.turn += 1
        self.confirmed = True

    def _fleet_view(self, owner: str, attacker: str) -> dict:
        known = self.known[owner]
        sunk = [ship for ship in self.fleets[owner] if all(known.get(cell) == "hit" for cell in ship)]
        sunk_cells = set().union(*sunk)
        return {
            "owner": owner,
            "attacker": attacker,
            "fields": [
                {"segment": number, "stage": stage, "status": "sunk" if (number, stage) in sunk_cells else status}
                for (number, stage), status in sorted(known.items())
            ],
            "sunk": [_SHIP_NAMES[len(ship)] for ship in sunk],
        }

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        players = self.config.players
        fleets = {target: self._fleet_view(target, player) for player, target in self.targets.items()}
        solo = len(players) == 1
        darts_to_sink = self.dart_count if solo and self.finished and self.completed_by else None
        cards = {}
        for player, target in self.targets.items():
            sunk = len(fleets[target]["sunk"])
            total = len(self.fleets[target])
            label = "Eigene Flotte" if solo else f"Flotte {target}"
            detail = f"{label} · {sunk}/{total} Schiffe versenkt"
            if darts_to_sink is not None:
                detail += f" · {darts_to_sink} Darts"
            cards[player] = {"value": self.scores[player], "detail": detail}
        round_number = (self.turn - int(visit.closed)) // len(players) + 1
        target = self.targets[visit.player]
        return RulesView(scores=self.scores.copy(), presentation={
            "cards": cards, "score_label": "Getroffene Segmente", "progress": f"Runde {round_number} von {_ROUNDS}",
            "goal": target if show_hint and not solo else None, "goal_label": "Zielflotte",
            "visit_points": self.scores[visit.player] - visit.start_score, "can_correct_finished": True,
            "show_result_correction": True, "split_single_rings": not self.simple, "show_dart_feedback": True,
            "restart_label": "Neues Spiel", "stats_columns": [["Spieler", "name"], ["Getroffene Segmente", "points"]],
            "battleship": {"target": target, "fleets": [fleets[owner] for owner in players], "darts_to_sink": darts_to_sink},
        })


SPEC = ModeSpec(
    rules_version="battleship-v1", name="Schiffe versenken", status="freigegeben",
    fields=(ConfigField("difficulty", "Schwierigkeit", Difficulty.EINFACH,
                        tuple((level, level.name.capitalize()) for level in Difficulty)),),
    teams=False, bots=False, rules=BattleshipRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="battleship", summary=("difficulty",), report_fields=lambda config: config.spec.encode(config.options),
    correction_ring=_correction_ring,
    help_sections=(
        ("Ablauf", "Wirf auf die Flotte des nächsten Spielers, solo auf deine eigene. Bestätige nach bis zu drei Darts."),
        ("Einfach", "Single trifft ein Segment. Double deckt auch die Nachbarn auf. Triple versenkt das ganze Schiff."),
        ("Schwer", "Triff jedes Schiffsteil auf seinem Ring. Ein freier Ring am Schiff meldet „Schiff gesichtet“."),
        ("Experte", "Triff jedes Schiffsteil auf seinem Ring. Es gibt nur Treffer und Wasser."),
        ("Bull", "Auf Einfach und Schwer decken beide Bull-Felder ein Schiffsfeld auf. Es muss noch getroffen werden."),
        ("Spielende", "Wer eine Flotte versenkt, gewinnt mit der Bestätigung. Nach 20 Runden gewinnt, wer die meisten "
                       "Segmente zuerst getroffen hat. Sonst entscheidet die Wurfreihenfolge."),
    ),
    help_example=("Auf Einfach versenkt ein Triple auf einem Schiffssegment sofort das ganze Schiff.",),
    finish_example=FinishExample((("T20", "T14", "T15"),)),
)
