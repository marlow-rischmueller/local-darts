"""Target Training mit einem Segmenttraining je Ziel der gewählten Liste."""

from __future__ import annotations

from copy import copy
from typing import Self, TYPE_CHECKING

from .base import ConfigField, FinishExample, ModeSpec, RulesView, STATS_VERSION, Visit, counted_darts
from .segment_training import SPEC as SEGMENT_TRAINING, SegmentTrainingRules

if TYPE_CHECKING:
    from ..config import MatchConfig


_TARGETS = {**{str(number): str(number) for number in range(1, 21)}, "bull": "Bull", "25": "Bull"}


class TargetListField(ConfigField):
    def value(self, value, *, for_profile: bool = False) -> str:
        if isinstance(value, str):
            targets = [_TARGETS.get(part.strip().lower()) for part in value.split(",", maxsplit=21)]
            if None not in targets and len(targets) == len(set(targets)):
                return ", ".join(targets)
        raise ValueError("Zielliste benötigt unterschiedliche Ziele von 1 bis 20 oder Bull, mit Kommas getrennt")


class TargetTrainingRules:
    reopen_on_correction = True

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.targets = tuple(config.targets.split(", "))
        self.visits_per_target = config.rounds_per_target * len(config.players)
        self.target_index = 0
        self.completed_scores = dict.fromkeys(config.players, 0)
        self.stage = self._start_segment()

    def _start_segment(self) -> SegmentTrainingRules:
        from ..config import MatchConfig

        label = self.targets[self.target_index]
        target = 25 if label == "Bull" else int(label)
        segment = MatchConfig(self.config.match_id, self.config.players, rules_version=SEGMENT_TRAINING.rules_version,
                              rounds=self.config.rounds_per_target, target=target)
        return SegmentTrainingRules(segment)

    def copy(self) -> Self:
        rules = copy(self)
        rules.completed_scores = self.completed_scores.copy()
        rules.stage = self.stage.copy()
        return rules

    @property
    def finished(self) -> bool:
        return self.target_index == len(self.targets) - 1 and self.stage.finished

    @property
    def current_player(self) -> str:
        return self.stage.current_player

    @property
    def scores(self) -> dict[str, int]:
        return {name: points + self.stage.scores[name] for name, points in self.completed_scores.items()}

    @property
    def winner(self) -> str | None:
        if not self.finished:
            return None
        scores = self.scores
        highest = max(scores.values())
        leaders = [name for name, points in scores.items() if points == highest]
        return leaders[0] if len(leaders) == 1 else None

    def play(self, visit: Visit) -> None:
        self.stage.play(visit)

    def close(self, visit: Visit) -> None:
        self.stage.close(visit)
        if self.stage.finished and not self.finished:
            self.completed_scores = self.scores
            self.target_index += 1
            self.stage = self._start_segment()

    def view(self, visit: Visit, *, show_hint: bool) -> RulesView:
        segment = self.stage.view(visit, show_hint=show_hint)
        scores = self.scores
        presentation = segment.presentation
        presentation.update(
            cards={name: {"value": score, "detail": "Punkte gesamt"} for name, score in scores.items()},
            progress=f"Ziel {self.target_index + 1} von {len(self.targets)} · {presentation['progress']}",
            stats_columns=[["Spieler", "name"], ["Punkte", "points"], ["Trefferquote je Ziel", "target_rates"]],
        )
        return RulesView(scores=scores, presentation=presentation)


def match_statistics(state, **_options) -> dict:
    rules = state.scoreboard
    players = {
        name: {"points": score, "targets": {target: {"points": 0, "hits": 0, "darts": 0, "hit_rate": None}
                                          for target in rules.targets}}
        for name, score in rules.scores.items()
    }
    for index, visit in enumerate(state.visits):
        target = rules.targets[index // rules.visits_per_target]
        row = players[visit.player]["targets"][target]
        darts = counted_darts(visit)
        row["points"] += sum(dart.effect for dart in darts)
        row["hits"] += sum(bool(dart.effect) for dart in darts)
        row["darts"] += len(darts)

    for player in players.values():
        rates = []
        for target, row in player["targets"].items():
            rate = round(100 * row["hits"] / row["darts"], 2) if row["darts"] else None
            row["hit_rate"] = rate
            label = f"{rate:g} %".replace(".", ",") if rate is not None else "–"
            rates.append(f"{target}: {label}")
        player["target_rates"] = rates
    return {"stats_version": STATS_VERSION, "match_id": state.config.match_id,
            "players": list(state.config.players), "match": players, "legs": []}


def statistics_rows(stats: dict):
    yield ("player", "target", "points", "hits", "darts", "hit_rate")
    for name, player in stats["match"].items():
        for target, row in player["targets"].items():
            yield (name, target, row["points"], row["hits"], row["darts"], row["hit_rate"])


SPEC = ModeSpec(
    rules_version="target-training-v1", name="Target Training", status="freigegeben",
    fields=(
        TargetListField("targets", "Ziele (1–20 oder Bull, mit Kommas getrennt)", "20, 19, 18, Bull"),
        ConfigField("rounds_per_target", "Aufnahmen je Ziel", 3, minimum=1, maximum=33),
    ),
    teams=False, bots=False, rules=TargetTrainingRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="target-training", summary=("targets", "rounds_per_target"),
    help_sections=(
        ("Ablauf", "Die Ziele {targets} werden der Reihe nach gespielt. "
                   "Jeder Spieler hat pro Ziel {rounds_per_target} Aufnahmen."),
        *SEGMENT_TRAINING.help_sections[1:],
        ("Spielende", "Nach dem letzten Ziel gewinnt die höchste Summe über alle Ziele."),
    ),
    help_example=("Auf Ziel 7 ergeben S7, D7 und T7 zusammen 6 Punkte und 100 % Trefferquote.",),
    finish_example=FinishExample((("T20",),) + ((),) * 22 + (("MISS",),), correction="D25"),
)
