"""PK-18c: Checkout-Vorschläge (reine Funktion und Anzeigezustand)."""

import hashlib
import json

import pytest

from helpers import driver, solo_at_rest
from localdarts.game.checkout_hint import checkout_hint
from localdarts.game.config import InRule, OutRule
from localdarts.game.dart import parse_segment
from localdarts.game.modes.x01 import opening_checkout
from localdarts.server.serialize import state_json

IMPOSSIBLE_DOUBLE = {159, 162, 163, 165, 166, 168, 169}


def points(hint):
    return sum(parse_segment(code).points for code in hint)


def reachable(rest, darts, rule):
    """Unabhängiges Orakel: gibt es überhaupt einen gültigen Weg mit <= darts Darts?"""
    segments = [parse_segment(c) for c in
                [f"{p}{n}" for p in "SDT" for n in range(1, 21)] + ["S25", "D25"]]

    def go(left, n):
        for s in segments:
            if s.points == left and rule.accepts(s):
                return True
            if n > 1 and s.points < left and go(left - s.points, n - 1):
                return True
        return False

    return go(rest, darts)


@pytest.mark.parametrize("darts", [1, 2, 3])
@pytest.mark.parametrize("rule", list(OutRule))
def test_all_rests_valid_minimal_and_complete(rule, darts):
    for rest in range(1, 181):
        hint = checkout_hint(rest, darts, rule)
        possible = reachable(rest, darts, rule)
        assert (hint is not None) == possible, (rest, darts, rule)
        if hint is None:
            continue
        assert 1 <= len(hint) <= darts
        assert points(hint) == rest
        assert rule.accepts(parse_segment(hint[-1]))
        # Minimalität: mit weniger Darts gibt es keinen Weg
        if len(hint) > 1:
            assert not reachable(rest, len(hint) - 1, rule)
        # Setup-Darts dürfen nie vorzeitig abschließen
        left = rest
        for code in hint[:-1]:
            left -= parse_segment(code).points
            assert left > 0


def test_double_out_known_impossible_rests():
    for rest in range(2, 171):
        hint = checkout_hint(rest, 3, OutRule.DOUBLE)
        assert (hint is None) == (rest in IMPOSSIBLE_DOUBLE), rest
    assert checkout_hint(1, 3, OutRule.DOUBLE) is None
    assert checkout_hint(171, 3, OutRule.DOUBLE) is None
    assert checkout_hint(501, 3, OutRule.DOUBLE) is None


def test_double_out_last_dart_always_double_or_bull():
    for rest in range(2, 171):
        hint = checkout_hint(rest, 3, OutRule.DOUBLE)
        if hint:
            assert hint[-1].startswith("D"), (rest, hint)


@pytest.mark.parametrize(
    ("rest", "expected"),
    [
        (170, ("T20", "T20", "D25")),
        (167, ("T20", "T19", "D25")),
        (164, ("T20", "T18", "D25")),
        (161, ("T20", "T17", "D25")),
        (160, ("T20", "T20", "D20")),
        (100, ("T20", "D20")),
        (60, ("S20", "D20")),
        (50, ("D25",)),
        (40, ("D20",)),
        (32, ("D16",)),
        (3, ("S1", "D1")),
        (2, ("D1",)),
    ],
)
def test_known_examples(rest, expected):
    assert checkout_hint(rest, 3, OutRule.DOUBLE) == expected


@pytest.mark.parametrize(
    ("rest", "expected"),
    [
        (43, ("S3", "D20")),
        (61, ("T15", "D8")),
        (103, ("T20", "S3", "D20")),
        (121, ("T17", "T10", "D20")),
        (122, ("T20", "T10", "D16")),
    ],
)
def test_common_rests_avoid_unusual_setup_darts(rest, expected):
    assert checkout_hint(rest, 3, OutRule.DOUBLE) == expected


def test_no_unusual_setup_dart_when_equal_length_alternative_exists():
    def unusual(code):
        seg = parse_segment(code)
        return (seg.multiplier == 3 and seg.base < 10) or code == "S25"

    for rest in range(2, 171):
        hint = checkout_hint(rest, 3, OutRule.DOUBLE)
        if not hint or not any(unusual(c) for c in hint[:-1]):
            continue
        n = len(hint)
        # Gegenprobe: gleich lange Wege ohne Doubles und unübliche Setup-Darts darf es nicht geben
        for rule_free in _paths(rest, n):
            assert not (all(not unusual(c) and not c.startswith("D") for c in rule_free[:-1])), (rest, hint, rule_free)


def _paths(rest, n):
    codes = [f"{p}{k}" for p in "SDT" for k in range(1, 21)] + ["S25", "D25"]

    def go(left, k):
        if k == 1:
            return [(c,) for c in codes if parse_segment(c).points == left and c.startswith("D")]
        out = []
        for c in codes:
            pts = parse_segment(c).points
            if pts < left:
                out += [(c,) + tail for tail in go(left - pts, k - 1)]
        return out

    return go(rest, n)


@pytest.mark.parametrize("darts", [2, 3])
@pytest.mark.parametrize("rule", list(OutRule))
def test_tail_consistency(rule, darts):
    """Trifft der Spieler den vorgeschlagenen Dart, ist der neue Vorschlag der Rest des alten."""
    for rest in range(2, 181):
        hint = checkout_hint(rest, darts, rule)
        if hint is None or len(hint) < 2:
            continue
        nxt = rest - parse_segment(hint[0]).points
        assert checkout_hint(nxt, darts - 1, rule) == hint[1:], (rest, hint)


def test_darts_left_limits_suggestion():
    assert checkout_hint(170, 2, OutRule.DOUBLE) is None
    assert checkout_hint(40, 1, OutRule.DOUBLE) == ("D20",)
    assert checkout_hint(60, 1, OutRule.DOUBLE) is None
    assert checkout_hint(60, 2, OutRule.DOUBLE) == ("S20", "D20")
    assert checkout_hint(40, 0, OutRule.DOUBLE) is None
    assert checkout_hint(40, -1, OutRule.DOUBLE) is None


def test_invalid_rest_has_no_hint():
    for rest in (0, -5):
        assert checkout_hint(rest, 3, OutRule.DOUBLE) is None


@pytest.mark.parametrize("rule, digest", [
    (OutRule.DOUBLE, "398d5a8e39d113033674c9bf152cdc5b3e2514572e8e2cd7867050be8b7fe0fe"),
    (OutRule.MASTER, "215c697f10278c14755f0cd6749f718e1dcf7e6aed18bdc8342f38f444f7093b"),
])
def test_unchanged_finish_routes(rule, digest):
    """Alle 540 Vorschläge je Regel aus dem Stand vor HW5-N1, einschließlich fehlender Wege."""
    hints = [checkout_hint(rest, darts, rule) for rest in range(1, 181) for darts in (1, 2, 3)]
    assert hashlib.sha256(json.dumps(hints).encode()).hexdigest() == digest


@pytest.mark.parametrize("rest, expected", [
    (15, ("S15",)), (25, ("S25",)), (30, ("D15",)), (50, ("D25",)),
    (70, ("T20", "S10")), (80, ("T20", "S20")), (130, ("T20", "T20", "S10")),
])
def test_straight_out_prefers_easy_finish_then_high_setup(rest, expected):
    assert checkout_hint(rest, 3, OutRule.STRAIGHT) == expected


def test_straight_opening_checkout_respects_in_rule():
    assert opening_checkout(15, InRule.STRAIGHT, OutRule.STRAIGHT).code == "S15"
    assert opening_checkout(15, InRule.MASTER, OutRule.STRAIGHT).code == "T5"
    assert opening_checkout(30, InRule.MASTER, OutRule.STRAIGHT).code == "D15"


def test_master_and_straight_examples():
    assert checkout_hint(60, 3, OutRule.MASTER) == ("T20",)
    assert checkout_hint(1, 3, OutRule.MASTER) is None
    assert checkout_hint(20, 1, OutRule.MASTER) == ("D10",)
    assert checkout_hint(1, 3, OutRule.STRAIGHT) == ("S1",)
    assert checkout_hint(180, 3, OutRule.STRAIGHT) == ("T20", "T20", "T20")
    assert checkout_hint(181, 3, OutRule.STRAIGHT) is None


def test_deterministic_and_pure():
    first = [checkout_hint(r, 3, OutRule.DOUBLE) for r in range(1, 200)]
    assert first == [checkout_hint(r, 3, OutRule.DOUBLE) for r in range(1, 200)]


# --- Anzeigezustand -----------------------------------------------------------

def test_view_hint_follows_rest_and_darts_left():
    game = solo_at_rest(170)
    assert game.view.checkout_hint == ("T20", "T20", "D25")
    assert game.view.out_rule is OutRule.DOUBLE
    game.play("T20")
    assert game.view.checkout_hint == ("T20", "D25")
    game.play("T20")
    assert game.view.checkout_hint == ("D25",)
    game.play("S1")  # Bust-frei? 170-60-60-1 = 49 -> offen, aber keine Darts mehr
    assert game.view.checkout_hint is None


def test_view_no_hint_on_bust_and_checkout_and_impossible():
    game = solo_at_rest(40)
    game.play("S20")
    assert game.view.checkout_hint == ("D10",)
    game.play("S19")  # Rest 1 -> Bust
    assert game.view.provisional_bust and game.view.checkout_hint is None

    game = solo_at_rest(40)
    game.play("D20")
    assert game.view.provisional_checkout and game.view.checkout_hint is None

    assert solo_at_rest(169).view.checkout_hint is None
    assert solo_at_rest(200).view.checkout_hint is None


def test_view_hint_after_correction_is_recomputed():
    game = solo_at_rest(100)
    dart = game.play("S20")
    assert game.view.checkout_hint == ("T16", "D16")
    assert game.correct(dart.dart_id, "T20").status == "ACCEPTED"
    assert game.view.scores["A"] == 40
    assert game.view.checkout_hint == ("D20",)
    assert game.correct(dart.dart_id, "S1").status == "ACCEPTED"
    assert game.view.scores["A"] == 99 and game.view.checkout_hint is None  # 2 Darts reichen nicht


def test_view_hint_with_double_in_waits_for_open():
    game = driver(("A",), in_rule=InRule.DOUBLE)
    assert game.view.checkout_hint is None  # noch nicht eröffnet
    game.play("D20")
    assert game.view.in_open and game.view.checkout_hint is None  # 461: kein Checkout


@pytest.mark.parametrize("start, in_rule, out_rule, finish", [
    (2, InRule.DOUBLE, OutRule.DOUBLE, "D1"),
    (2, InRule.MASTER, OutRule.STRAIGHT, "D1"),
    (3, InRule.MASTER, OutRule.STRAIGHT, "T1"),
    (50, InRule.DOUBLE, OutRule.DOUBLE, "D25"),
])
def test_view_hint_for_opening_checkout(start, in_rule, out_rule, finish):
    game = driver(start_score=start, in_rule=in_rule, out_rule=out_rule)
    assert not game.view.in_open
    assert state_json(game.view)["checkout_hint"] == [finish]
    game.throws("MISS", "MISS")
    assert game.view.checkout_hint == (finish,)
    assert game.play(finish).checkout
    assert game.view.checkout_hint is None


@pytest.mark.parametrize("start, in_rule, out_rule", [
    (5, InRule.MASTER, OutRule.DOUBLE),
    (5, InRule.DOUBLE, OutRule.MASTER),
    (41, InRule.DOUBLE, OutRule.DOUBLE),
])
def test_view_hint_requires_a_single_field_that_opens_and_finishes(start, in_rule, out_rule):
    game = driver(start_score=start, in_rule=in_rule, out_rule=out_rule)
    assert not game.view.in_open
    assert game.view.checkout_hint is None


def test_view_hint_for_opening_checkout_requires_an_available_dart():
    game = driver(start_score=2, in_rule=InRule.DOUBLE)
    game.throws("MISS", "MISS", "MISS")
    assert not game.view.in_open
    assert game.view.checkout_hint is None


def test_view_hint_uses_out_rule_and_is_json_ready():
    game = solo_at_rest(60, out_rule=OutRule.MASTER)
    assert game.view.out_rule is OutRule.MASTER
    assert state_json(game.view)["checkout_hint"] == ["T20"]
    assert state_json(game.view)["out_rule"] == "MASTER"
    assert state_json(solo_at_rest(169).view)["checkout_hint"] is None


def test_view_hint_only_for_current_player_and_after_next():
    game = driver(("A", "B"))
    assert game.view.checkout_hint is None  # 501 > 170
    game.throws("T20", "T20", "T20")
    assert game.view.checkout_hint is None  # keine Darts mehr im Durchgang
    game.advance()
    assert game.view.current_player == "B" and game.view.checkout_hint is None


def test_view_removed_and_restored_darts():
    from localdarts.game.commands import RemoveDart, RestoreDart

    game = solo_at_rest(100)
    first = game.play("S20")
    assert game.view.checkout_hint == ("T16", "D16")  # Rest 80, 2 Darts
    rev = game.view.revision
    assert game.send(RemoveDart(game.new_id("rm"), 99.0, first.dart_id, rev)).status == "ACCEPTED"
    assert game.view.scores["A"] == 100 and game.view.checkout_hint == ("T20", "D20")
    rev = game.view.revision
    assert game.send(RestoreDart(game.new_id("rs"), 100.0, first.dart_id, rev)).status == "ACCEPTED"
    assert game.view.checkout_hint == ("T16", "D16")


def test_view_no_hint_after_game_end_and_in_conflict():
    from test_corrections import conflict_game

    game = driver(("A",))
    game.win_leg("A")
    assert game.view.winner == "A" and game.view.checkout_hint is None

    game, _ = conflict_game()
    assert game.view.checkout_hint is None
