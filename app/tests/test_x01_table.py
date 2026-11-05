"""Vertragstabelle §3, Zeile für Zeile (Z01…Z16), zugleich X01-01…X01-16.

Jede Zeile läuft manuell und automatisch, weil Spielregeln nicht am Kamerastatus hängen
(§1), und wird per `Nächster Spieler` und per Entnahme finalisiert.
"""

from dataclasses import dataclass

import pytest

from helpers import ACCEPTED, driver, solo_at_rest
from localdarts.game.commands import Source
from localdarts.game.config import InRule, OutRule
from localdarts.game.state import MatchStatus, VisitPhase

OPEN = VisitPhase.OFFEN
LOCKED = VisitPhase.VORLAEUFIG_GESPERRT
STRAIGHT, DOUBLE, MASTER = InRule.STRAIGHT, InRule.DOUBLE, InRule.MASTER
O_STRAIGHT, O_DOUBLE, O_MASTER = OutRule.STRAIGHT, OutRule.DOUBLE, OutRule.MASTER


@dataclass(frozen=True)
class Row:
    label: str
    in_rule: InRule
    out_rule: OutRule
    rest: int | None  # None: ungeöffnet ab Startwert
    darts: tuple[str, ...]
    expected: tuple[int, ...]
    phases: tuple[VisitPhase, ...]
    result: str  # "REST", "CHECKOUT" oder "BUST"


ROWS = [
    Row("Z01-X01-01", STRAIGHT, O_DOUBLE, None, ("S20", "T20", "S1"), (481, 421, 420), (OPEN, OPEN, LOCKED), "REST"),
    Row("Z02-X01-02", DOUBLE, O_DOUBLE, None, ("S20", "D20", "T20"), (501, 461, 401), (OPEN, OPEN, LOCKED), "REST"),
    Row("Z03-X01-03", MASTER, O_STRAIGHT, None, ("S20", "T20", "S1"), (501, 441, 440), (OPEN, OPEN, LOCKED), "REST"),
    Row("Z04-X01-04", STRAIGHT, O_DOUBLE, 40, ("D20",), (0,), (LOCKED,), "CHECKOUT"),
    Row("Z05-X01-05", STRAIGHT, O_DOUBLE, 40, ("S20", "D10"), (20, 0), (OPEN, LOCKED), "CHECKOUT"),
    Row("Z06-X01-06", STRAIGHT, O_DOUBLE, 40, ("S20", "S20"), (20, 40), (OPEN, LOCKED), "BUST"),
    Row("Z07-X01-07", STRAIGHT, O_DOUBLE, 40, ("T20",), (40,), (LOCKED,), "BUST"),
    Row("Z08-X01-08", STRAIGHT, O_DOUBLE, 2, ("S1",), (2,), (LOCKED,), "BUST"),
    Row("Z09-X01-09", STRAIGHT, O_MASTER, 2, ("S1",), (2,), (LOCKED,), "BUST"),
    Row("Z10-X01-10", STRAIGHT, O_DOUBLE, 50, ("D25",), (0,), (LOCKED,), "CHECKOUT"),
    Row("Z11-X01-11", STRAIGHT, O_DOUBLE, 50, ("S25", "S25"), (25, 50), (OPEN, LOCKED), "BUST"),
    Row("Z12-X01-12", STRAIGHT, O_MASTER, 3, ("T1",), (0,), (LOCKED,), "CHECKOUT"),
    Row("Z13-X01-13", STRAIGHT, O_STRAIGHT, 40, ("S20", "S20"), (20, 0), (OPEN, LOCKED), "CHECKOUT"),
    Row("Z14-X01-16", DOUBLE, O_DOUBLE, None, ("S20", "MISS", "D20"), (501, 501, 461), (OPEN, OPEN, LOCKED), "REST"),
    Row("Z16-X01-15", STRAIGHT, O_DOUBLE, 40, ("S20", "D20"), (20, 40), (OPEN, LOCKED), "BUST"),
]
ROW_IDS = [row.label for row in ROWS]
SOURCES = [Source.MANUELL, Source.AUTOMATISCH]
SOURCE_IDS = ["manuell", "automatisch"]


def begin(row: Row, source: Source = Source.MANUELL, start_score: int = 501):
    kwargs = {"in_rule": row.in_rule, "out_rule": row.out_rule, "start_score": start_score}
    game = driver(("A",), **kwargs) if row.rest is None else solo_at_rest(row.rest, **kwargs)
    if source is Source.AUTOMATISCH:
        game.arm()
    return game


def play_row(game, row: Row, source: Source) -> list:
    return [game.play(segment, source=source) for segment in row.darts]


@pytest.mark.parametrize("source", SOURCES, ids=SOURCE_IDS)
@pytest.mark.parametrize("row", ROWS, ids=ROW_IDS)
def test_table_row_values_after_each_dart(row, source):
    """§3-Tabelle: Sollwert und Phase nach jedem Dart, Kennzeichen des letzten Darts."""
    game = begin(row, source)
    rest_at_begin = game.view.visit_start_score
    for segment, expected, phase in zip(row.darts, row.expected, row.phases, strict=True):
        dart = game.play(segment, source=source)
        assert dart.score_after == expected
        assert game.view.phase is phase
        assert game.view.visit_start_score == rest_at_begin

    view = game.view
    last = game.visit_darts()[-1]
    assert len(game.visit_darts()) == len(row.darts)
    assert [dart.slot for dart in game.visit_darts()] == list(range(1, len(row.darts) + 1))
    assert view.provisional_checkout is (row.result == "CHECKOUT")
    assert view.provisional_bust is (row.result == "BUST")
    assert last.checkout is (row.result == "CHECKOUT")
    assert last.bust is (row.result == "BUST")
    assert view.legs == {"A": 0}, "vor dem Abschluss darf kein Leg final sein"
    assert view.winner is None
    assert view.status is MatchStatus.LAEUFT


@pytest.mark.parametrize("closer", ["next", "takeout"])
@pytest.mark.parametrize("row", ROWS, ids=ROW_IDS)
def test_table_row_result_after_finalisation(row, closer):
    """§3-Tabelle, Spalte Folge: Rest bleibt, Bust fällt zurück, Checkout ergibt genau ein Leg."""
    game = begin(row)
    rest_at_begin = game.view.visit_start_score
    first_visit = game.view.current_visit_id
    play_row(game, row, Source.MANUELL)
    game.close_visit(closer)

    view = game.view
    if row.result == "CHECKOUT":
        assert view.legs == {"A": 1}
        assert view.winner == "A"
        assert view.status is MatchStatus.BEENDET
        return
    expected_rest = rest_at_begin if row.result == "BUST" else row.expected[-1]
    assert view.scores == {"A": expected_rest}
    assert view.legs == {"A": 0}
    assert view.winner is None
    assert view.status is MatchStatus.LAEUFT
    assert view.current_visit_id != first_visit
    assert view.phase is OPEN
    assert view.visit_start_score == expected_rest
    assert view.provisional_bust is False
    assert view.provisional_checkout is False


@pytest.mark.parametrize("start_score", [301, 701])
@pytest.mark.parametrize("row", ROWS, ids=ROW_IDS)
def test_table_row_identical_for_other_start_scores(row, start_score):
    """§3: Für 301/501/701 gelten die identischen Regeln; ungeöffnet verschiebt sich nur der Start."""
    game = begin(row, start_score=start_score)
    shift = start_score - 501 if row.rest is None else 0
    assert [dart.score_after for dart in play_row(game, row, Source.MANUELL)] == [
        value + shift for value in row.expected
    ]
    assert game.view.phase is row.phases[-1]


def test_z15_x01_14_correction_reopens_and_counts_one_win():
    """Z15 / X01-14 / GAME-BASE-001: D20 → Korrektur S20 → D10; 0, dann 20/OFFEN, dann 0; ein Sieg."""
    game = solo_at_rest(40)
    first = game.play("D20")
    assert first.score_after == 0
    assert game.view.phase is LOCKED
    assert game.view.provisional_checkout is True

    assert game.correct(first.dart_id, "S20").status == ACCEPTED
    view = game.view
    assert view.phase is OPEN
    assert view.provisional_checkout is False
    assert len(game.visit_darts()) == 1, "ungenutzte Plätze dürfen nicht als 0 zählen"
    assert game.visit_darts()[0].score_after == 20

    second = game.play("D10")
    assert second.score_after == 0
    assert second.slot == 2
    assert game.view.phase is LOCKED
    assert game.view.provisional_checkout is True
    assert game.view.legs == {"A": 0}, "Sieg erst beim Finale"

    game.close_visit("takeout")
    assert game.view.legs == {"A": 1}
    assert game.view.winner == "A"
