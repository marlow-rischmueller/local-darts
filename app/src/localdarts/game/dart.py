"""Felder eines Steel-Dartboards als unveränderliche Werte."""

from dataclasses import dataclass

_PREFIX = {1: "S", 2: "D", 3: "T"}


@dataclass(frozen=True)
class Segment:
    """Getroffenes Feld. `base` ist die Feldzahl, `multiplier` 1 bis 3; MISS ist 0/0."""

    base: int
    multiplier: int

    def __post_init__(self) -> None:
        regular = 1 <= self.base <= 20 and self.multiplier in _PREFIX
        bull = self.base == 25 and self.multiplier in (1, 2)
        miss = self.base == 0 and self.multiplier == 0
        if not (regular or bull or miss):
            raise ValueError(f"Ungültiges Segment: {self.base}/{self.multiplier}")

    @property
    def points(self) -> int:
        return self.base * self.multiplier

    @property
    def code(self) -> str:
        return f"{_PREFIX[self.multiplier]}{self.base}" if self.multiplier else "MISS"


def _all_segments() -> dict[str, Segment]:
    segments = [Segment(base, factor) for base in range(1, 21) for factor in _PREFIX]
    segments += [Segment(25, 1), Segment(25, 2), Segment(0, 0)]
    return {segment.code: segment for segment in segments}


_SEGMENTS = _all_segments()


def parse_segment(text: str) -> Segment:
    """Liest "S20", "D20", "T20", "S25", "D25" oder "MISS"; sonst ValueError."""
    try:
        return _SEGMENTS[text]
    except KeyError:
        raise ValueError(f"Ungültiges Segment: {text!r}") from None
