"""Killer mit festen Doubles und bestätigtem Sieg des letzten Überlebenden."""

from __future__ import annotations

from copy import copy
from dataclasses import replace
from hashlib import sha256
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, ModeSpec, RulesView, STATS_VERSION, Visit

if TYPE_CHECKING:
    from ..config import MatchConfig
    from ..dart import Segment


_MIN_PLAYERS = 2
_STATS_COLUMNS = [["Spieler", "name"], ["Double", "target"], ["Leben", "lives"], ["Status", "status"]]


class KillerRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        if len(config.players) < _MIN_PLAYERS:
            raise ValueError(f"{config.spec.name} benötigt mindestens {_MIN_PLAYERS} Spieler")
        self.config = config
        # Die Rangfolge hängt nur von der Match-ID ab, die Zuteilung nur vom Startplatz.
        numbers = sorted(range(1, 21), key=lambda number: sha256(
            f"killer-v1:{number}:{config.match_id}".encode("utf-8"),
        ).digest())
        # Ab 21 Spielern teilen sich mehrere Spieler ein Double (F3.11 C), Zuteilung reihum nach Startplatz.
        self.targets = {name: numbers[index % len(numbers)] for index, name in enumerate(config.players)}
        self.owners: dict[int, list[str]] = {}
        for name, number in self.targets.items():
            self.owners.setdefault(number, []).append(name)
        self.scores = dict.fromkeys(config.players, config.lives)
        self.killers: set[str] = set()
        self.turn = 0
        self.pending_winner: str | None = None
        self.winner: str | None = None

    def copy(self) -> Self:
        rules = copy(self)
        rules.scores = self.scores.copy()
        rules.killers = self.killers.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.winner is not None

    @property
    def current_player(self) -> str:
        return self.config.player_at(self.turn - int(self.finished))

    def _hit(self, player: str, segment: Segment) -> int | str:
        owners = [name for name in self.owners.get(segment.base, ()) if self.scores[name] > 0]
        if segment.multiplier != 2 or not owners:
            return 0
        if player not in self.killers:
            if player in owners:
                self.killers.add(player)
                return "Killer geworden"
            return 0
        # Teilt der Killer sein Double, treffen Doubles nur die anderen Inhaber.
        victims = [name for name in owners if name != player] or owners
        for victim in victims:
            self.scores[victim] -= 1
        survivors = [name for name, lives in self.scores.items() if lives > 0]
        if len(survivors) == 1:
            self.pending_winner = survivors[0]
        if victims == [player]:
            return "Eigenes Leben verloren"
        return ", ".join(f"{victim}: −1 Leben" for victim in victims)

    def play(self, visit: Visit) -> None:
        player = visit.player
        visit.start_score = self.scores[player]
        self.pending_winner = None
        # stopped bewahrt die bestätigte Wurfreihenfolge bei rückwirkenden Siegen.
        visit.stopped = self.finished or visit.start_score == 0
        slot = 0
        for index, dart in enumerate(visit.darts):
            slot += int(not dart.removed)
            voided = visit.stopped and not dart.removed
            effect = 0
            if not (dart.removed or voided):
                effect = self._hit(player, dart.segment)
                visit.stopped = self.pending_winner is not None or self.scores[player] == 0
            visit.darts[index] = replace(
                dart, slot=0 if dart.removed else slot, score_after=self.scores[player],
                effect=effect, voided=voided,
            )

    def close(self, visit: Visit) -> None:
        self.turn += 1
        if self.pending_winner is not None:
            self.winner = self.pending_winner

    def player_status(self, player: str) -> str:
        if self.scores[player] == 0:
            return "Ausgeschieden"
        return "Killer" if player in self.killers else "Anwärter"

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        player = visit.player
        provisional = None
        if show_hint and self.pending_winner is not None:
            provisional = {"kind": "KILLER_WIN", "text": f"{self.pending_winner} bleibt als Letzter im Spiel"}
        return RulesView(
            scores=self.scores.copy(),
            presentation={
                "cards": {
                    name: {"value": lives, "detail": f"D{self.targets[name]} · {self.player_status(name)}"}
                    for name, lives in self.scores.items()
                },
                "score_label": "Leben",
                "dart_unit": "Leben",
                "show_visit_sum": False,
                "goal": f"D{self.targets[player]}"
                if show_hint and self.scores[player] and player not in self.killers else None,
                "goal_label": "Killer werden",
                "turn_instruction": "Ausgeschieden. Mit „Nächster Spieler“ weitergeben."
                if show_hint and visit.start_score == 0 else None,
                "provisional": provisional,
                "can_correct_finished": self.reopen_on_correction,
                "restart_label": "Neues Spiel",
                "stats_columns": _STATS_COLUMNS,
            },
        )


def match_statistics(state, **_options) -> dict:
    rules = state.scoreboard
    return {
        "stats_version": STATS_VERSION, "match_id": state.config.match_id,
        "players": list(state.config.players), "legs": [],
        "match": {
            name: {"target": f"D{rules.targets[name]}", "lives": lives, "status": rules.player_status(name)}
            for name, lives in rules.scores.items()
        },
    }


def statistics_rows(stats: dict):
    yield ("player", "target", "lives", "status")
    for name, row in stats["match"].items():
        yield (name, row["target"], row["lives"], row["status"])


class _KillerSpec(ModeSpec):
    def describe(self) -> dict:
        return {**super().describe(), "minimum_players": _MIN_PLAYERS}


SPEC = _KillerSpec(
    rules_version="killer-v1", name="Killer", status="freigegeben",
    fields=(ConfigField("lives", "Leben", 3, minimum=1, maximum=5),), teams=False, bots=False, max_players=100,
    rules=KillerRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="killer", summary=("lives",),
    help_sections=(
        ("Ablauf", "Zwei bis 100 Einzelspieler werfen reihum. Die Anzeige zeigt für jeden sein festes Double."),
        ("Killer werden", "Alle starten mit {lives} Leben. Der erste Treffer auf das eigene Double macht zum Killer."),
        ("Leben", "Als Killer zieht jedes weitere Double auf einer vergebenen Zahl dem Besitzer ein Leben ab. "
                  "Das eigene Double kostet dann ein eigenes Leben."),
        ("Sieg", "Bei 0 Leben scheidet ein Spieler aus und gibt spätere Aufnahmen weiter. "
                 "Der letzte Überlebende gewinnt mit der Bestätigung der Aufnahme."),
    ),
    help_example=("A hat D12 und B hat D3. A wird mit D12 zum Killer. Ein anschließendes D3 kostet B ein Leben.",),
    finish_example=FinishExample((("D18", "D2", "D2"), (), ("D2",))),
)
