"""Fruit Samurai mit Flächenwertung der abgeschnittenen Fruchtstücke."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from math import cos, hypot, sin, tau

from ._arcade import (
    BOARD_RADIUS, BULL_RADIUS, ArcadeRules, ArcadeThrow, Point, match_statistics, rounds_field, statistics_rows,
)
from .base import FinishExample, ModeSpec

type Polygon = tuple[Point, ...]

_FRUITS = ("orange", "kiwi", "dragonfruit", "lime")
_NAMES = {
    "orange": "Orange", "kiwi": "Kiwi", "dragonfruit": "Drachenfrucht",
    "lime": "Limette", "watermelon": "Wassermelone",
}
_SIDES = 120
_WHOLE = tuple((BOARD_RADIUS * cos(tau * i / _SIDES), BOARD_RADIUS * sin(tau * i / _SIDES))
               for i in range(_SIDES))
_EPSILON = 1e-8


def _area(polygon: Polygon) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in pairwise(polygon + polygon[:1])) / 2


_WHOLE_AREA = _area(_WHOLE)


def _inside(polygon: Polygon, point: Point) -> bool:
    x, y = point
    return all((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) >= -_EPSILON
               for a, b in pairwise(polygon + polygon[:1]))


def _separate(polygon: Polygon, point: Point, distance: float) -> tuple[Polygon, Polygon]:
    # Die Schnittgerade steht senkrecht zur Verbindung zwischen Dart und Bull.
    nx, ny = point[0] / distance, point[1] / distance
    offsets = tuple(nx * x + ny * y - distance for x, y in polygon)
    rest, piece = [], []
    for index, end in enumerate(polygon):
        begin = polygon[index - 1]
        before, after = offsets[index - 1], offsets[index]
        if before * after < 0:
            fraction = before / (before - after)
            crossing = (begin[0] + fraction * (end[0] - begin[0]), begin[1] + fraction * (end[1] - begin[1]))
            rest.append(crossing)
            piece.append(crossing)
        if after <= 0:
            rest.append(end)
        if after >= 0:
            piece.append(end)
    return tuple(rest), tuple(piece)


def _points_removed(rest: Polygon) -> int:
    return 1000 - round(1000 * _area(rest) / _WHOLE_AREA)


@dataclass(frozen=True)
class Fruit:
    kind: str
    rest: Polygon = _WHOLE
    pieces: tuple[Polygon, ...] = ()


class FruitSamuraiRules(ArcadeRules[Fruit]):
    def start_board(self, round_number: int) -> Fruit:
        kind = "watermelon" if round_number == self.config.rounds else _FRUITS[(round_number - 1) % len(_FRUITS)]
        return Fruit(kind)

    def score_throw(self, board: Fruit, point: Point | None, multiplier: int) -> ArcadeThrow[Fruit]:
        if point is None:
            return ArcadeThrow(board, "Luftschnitt")
        distance = hypot(*point)
        if distance >= BOARD_RADIUS or not _inside(board.rest, point):
            return ArcadeThrow(board, "Luftschnitt")
        bull = distance <= BULL_RADIUS
        rest, piece = ((), board.rest) if bull else _separate(board.rest, point, distance)
        if _area(piece) <= _EPSILON:
            return ArcadeThrow(board, "Luftschnitt")
        points = (_points_removed(rest) - _points_removed(board.rest)) * multiplier
        effect = "Bull" if bull else "Schnitt"
        next_board = Fruit(board.kind, rest, board.pieces + (piece,))
        return ArcadeThrow(next_board, f"{effect} · +{points} Punkte", points,
                           stop_effect="Nach Bull · ohne Wertung" if bull else None)

    def board_view(self) -> tuple[dict, str | None]:
        board = self.board
        arcade = {"type": "fruit-samurai", "fruit": board.kind, "rest": board.rest, "pieces": board.pieces}
        return arcade, _NAMES[board.kind] if board.rest else None


SPEC = ModeSpec(
    rules_version="fruit-samurai-v1", name="Fruit Samurai", status="freigegeben",
    fields=(rounds_field(5),), teams=False, bots=False,
    rules=FruitSamuraiRules, statistics=match_statistics, statistics_rows=statistics_rows,
    form_id="fruit-samurai", summary=("rounds",), report_fields=lambda config: {"rounds": config.rounds},
    help_sections=(
        ("Ablauf", "{rounds} Runden. Jede Aufnahme beginnt mit einer ganzen Frucht und bis zu drei Darts. "
                   "Ohne Position zählt die Feldmitte."),
        ("Wertung", "Jeder Dart schneidet auf seiner Seite ein Stück ab. Je größer das Stück, desto mehr "
                    "Punkte. Das innere Bull schneidet den ganzen Rest ab und sperrt die Aufnahme."),
        ("Spielende", "Die Wassermelone in der letzten Runde zählt doppelt. "
                      "Bei gleicher Höchstsumme gewinnt, wer zuerst wirft."),
    ),
    help_example=("Ein inneres Bull als erster Dart bekommt 1000 Punkte, im Finale 2000 Punkte.",),
    finish_example=FinishExample((("D25",),) + ((),) * 8 + (("MISS",),), correction="D25"),
)
