"""Checkout-Vorschlag (PK-18c): reine, deterministische Anzeigehilfe.

Die Spielregeln (`scoring.py`) bleiben unberührt; dieses Modul liest nur `OutRule`.
Ein Vorschlag ist eine Folge von Segmentcodes ("T20", "D25"), deren Punktsumme
exakt dem Rest entspricht und deren letzter Dart die Out-Regel erfüllt.

Auswahl: 1. wenigste Darts, 2. wenigste Doubles als Setup-Darts, 3. wenigste unübliche
Setup-Darts (Triple unter 10, Outer Bull), 4. bevorzugtes
Abschlussfeld (D20, D16, D8, ...), 5. bevorzugte Setup-Darts in Wurfreihenfolge (Triple 20, 19, ... vor Bull vor Single vor Double).
"""

from functools import lru_cache
from itertools import product

from .config import OutRule
from .dart import Segment

MAX_DARTS = 3

_TRIPLES = tuple(Segment(n, 3) for n in range(20, 0, -1))
_SINGLES = tuple(Segment(n, 1) for n in range(20, 0, -1))
_DOUBLES = tuple(Segment(n, 2) for n in range(20, 0, -1))
_BULL, _OUTER = Segment(25, 2), Segment(25, 1)

# Setup-/Allgemeinreihenfolge: Triple, Bull, Single, Outer Bull, Double.
_ORDER = _TRIPLES + (_BULL,) + _SINGLES + (_OUTER,) + _DOUBLES
_RANK = {segment: index for index, segment in enumerate(_ORDER)}

# Übliche Abschlussdoppel (Reihenfolge: D20, D16, D8, dann gerade/ungerade nach Gebrauch).
_FINISH_DOUBLES = tuple(
    Segment(n, 2) for n in (20, 16, 8, 10, 12, 18, 4, 6, 14, 2, 1, 5, 9, 13, 15, 17, 3, 7, 11, 19)
) + (_BULL,)


def _finish_order(out_rule: OutRule) -> tuple[Segment, ...]:
    if out_rule is OutRule.DOUBLE:
        return _FINISH_DOUBLES
    if out_rule is OutRule.MASTER:
        return _FINISH_DOUBLES + _TRIPLES
    return _ORDER


@lru_cache(maxsize=None)
def _finals(out_rule: OutRule) -> dict[int, tuple[int, Segment]]:
    """Punktwert -> (Rang, bestes zulässiges Abschlussfeld)."""
    result: dict[int, tuple[int, Segment]] = {}
    for rank, segment in enumerate(_finish_order(out_rule)):
        result.setdefault(segment.points, (rank, segment))
    return result


@lru_cache(maxsize=None)
def _search(rest: int, darts: int, out_rule: OutRule) -> tuple[str, ...] | None:
    finals = _finals(out_rule)
    for count in range(1, darts + 1):
        best = None
        for setup in product(_ORDER, repeat=count - 1):
            remainder = rest - sum(segment.points for segment in setup)
            found = finals.get(remainder)
            if found is None:
                continue
            doubles = sum(segment.multiplier == 2 for segment in setup)
            odd = sum((seg.multiplier == 3 and seg.base < 10) or seg == _OUTER for seg in setup)
            key = (doubles, odd, found[0], tuple(_RANK[segment] for segment in setup))
            if best is None or key < best[0]:
                best = (key, setup + (found[1],))
        if best is not None:
            return tuple(segment.code for segment in best[1])
    return None


def checkout_hint(rest: int, darts_left: int, out_rule: OutRule) -> tuple[str, ...] | None:
    """Vorschlag für `rest` mit höchstens `darts_left` Darts oder None (kein Checkout)."""
    if not isinstance(rest, int) or isinstance(rest, bool) or rest < 1:
        return None
    darts = min(int(darts_left), MAX_DARTS)
    if darts < 1:
        return None
    return _search(rest, darts, out_rule)
