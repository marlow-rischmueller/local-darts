"""PK-18c: Checkout-Vorschläge (reine Funktion und Anzeigezustand)."""

import pytest

from helpers import driver, solo_at_rest
from localdarts.game.checkout_hint import checkout_hint
from localdarts.game.config import InRule, OutRule
from localdarts.game.dart import parse_segment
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


def test_121_is_three_darts_ending_on_d20():
    hint = checkout_hint(121, 3, OutRule.DOUBLE)
    assert len(hint) == 3 and hint[-1] == "D20" and points(hint) == 121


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
