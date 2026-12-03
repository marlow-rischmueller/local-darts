"""Reproduzierbare Swiss-Auslosung für höchstens 16 Teilnehmer."""

from collections import defaultdict
from functools import cache
from hashlib import sha256


def default_target(count):
    return max(1, (count - 1).bit_length() - 1)


def pair_round(records, had_bye, history, draw_seed=None):
    """Paarungen nach Freilosen, Wiederholungen, Bilanzabstand und Setzliste."""
    groups = defaultdict(list)
    if draw_seed is None:
        ordered = sorted(records, key=lambda p: (-records[p][0], records[p][1], p))
    else:
        ordered = sorted(records, key=lambda p: (sha256(f"{draw_seed}:{p}".encode("ascii")).digest(), p))
    for seed in ordered:
        groups[records[seed]].append(seed)
    byes = []
    players = []
    for group in groups.values():
        if len(group) % 2:
            bye = max((seed for seed in group if seed not in had_bye), default=max(group))
            group.remove(bye)
            byes.append((bye, None))
        players.extend(group)

    def cost(a, b):
        repeat = history.get(tuple(sorted((a, b))), 0)
        wa, la = records[a]
        wb, lb = records[b]
        distance = abs(wa - wb) + abs(la - lb)
        return (int(bool(repeat)), int(bool(distance)), distance, repeat)

    edge = [[cost(a, b) for b in players] for a in players]

    @cache
    def best(mask):
        if not mask:
            return (0, 0, 0, 0), ()
        first_bit = mask & -mask
        first = first_bit.bit_length() - 1
        rest = mask ^ first_bit
        options = rest
        selected = None
        while options:
            bit = options & -options
            second = bit.bit_length() - 1
            tail_cost, tail = best(rest ^ bit)
            total = tuple(a + b for a, b in zip(edge[first][second], tail_cost, strict=True))
            if selected is None or total < selected[0]:
                selected = total, ((players[first], players[second]), *tail)
                if total == (0, 0, 0, 0):
                    break
            options ^= bit
        return selected

    _, pairs = best((1 << len(players)) - 1)
    best.cache_clear()
    return [*pairs, *byes]
