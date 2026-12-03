"""Paarweises Elo aus chronologisch geordneten Platzierungen."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import combinations

START_ELO = 1000
PROVISIONAL_MATCHES = 10


@dataclass(frozen=True)
class RatedMatch:
    match_id: str
    ended_at: float
    sides: tuple[tuple[int, tuple[str, ...]], ...]


@dataclass
class Rating:
    value: float = START_ELO
    history: list[tuple[float, float]] = field(default_factory=list)


def rate_matches(matches: Iterable[RatedMatch]) -> dict[str, Rating]:
    ratings: dict[str, Rating] = defaultdict(Rating)
    for match in sorted(matches, key=lambda match: (match.ended_at, match.match_id)):
        sides = [(place, [ratings[pid] for pid in profiles])
                 for place, profiles in match.sides]
        averages = [sum(rating.value for rating in members) / len(members) for _, members in sides]
        differences = [0.0] * len(sides)
        for i, j in combinations(range(len(sides)), 2):
            place_i, place_j = sides[i][0], sides[j][0]
            actual = 1 if place_i < place_j else 0.5 if place_i == place_j else 0
            expected = 1 / (1 + 10 ** ((averages[j] - averages[i]) / 400))
            differences[i] += actual - expected
            differences[j] -= actual - expected
        for (_, members), difference in zip(sides, differences):
            share = difference / ((len(sides) - 1) * len(members))
            for rating in members:
                k = 40 if len(rating.history) < PROVISIONAL_MATCHES else 32
                rating.value += k * share
                rating.history.append((match.ended_at, rating.value))
    return dict(ratings)
