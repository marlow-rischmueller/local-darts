"""F3.3c: erweiterte X01-Statistik (First 12/15, Single-Dart-Average, Doppelversuche, Feldhäufigkeit)."""

import json

from helpers import ACCEPTED, driver, solo_at_rest
from localdarts.game.commands import RemoveDart
from localdarts.game.config import InRule, OutRule
from test_stats import fold, stats_of

NEW_KEYS = {
    "first12_average", "first15_average", "single_dart_average", "checkout_attempts", "checkout_hits",
    "checkout_dart_rate", "checkout_targets", "segment_counts",
}


def me(game, name="A"):
    return stats_of(game)["match"][name]


def test_version_and_new_keys_everywhere():
    game = driver(("A", "B"))
    game.throws("T20", "T20", "T20"); game.advance()
    stats = stats_of(game)
    assert stats["stats_version"] == 3
    for name in ("A", "B"):
        assert NEW_KEYS <= set(stats["match"][name])
        assert NEW_KEYS <= set(stats["legs"][0]["players"][name])


def test_empty_match_defaults():
    a = me(driver(("A",)))
    assert a["first12_average"] is None and a["first15_average"] is None
    assert a["single_dart_average"] is None
    assert (a["checkout_attempts"], a["checkout_hits"], a["checkout_dart_rate"]) == (0, 0, None)
    assert a["checkout_targets"] == {} and a["segment_counts"] == {}


def test_single_dart_average_and_segment_counts():
    game = driver(("A", "B"))
    game.throws("T20", "T20", "S1"); game.advance()
    game.throws("MISS", "D25", "S25"); game.advance()
    game.throws("T20", "S5", "S5")
    stats = stats_of(game)["match"]
    assert stats["A"]["single_dart_average"] == round(191 / 6, 2)
    assert stats["A"]["segment_counts"] == {"S1": 1, "S5": 2, "T20": 3}
    assert stats["B"]["segment_counts"] == {"D25": 1, "MISS": 1, "S25": 1}
    assert stats["B"]["single_dart_average"] == round(75 / 3, 2)


def test_segment_counts_ignore_removed_and_follow_correction():
    game = driver(("A",))
    first = game.play("S5")
    second = game.play("T20")
    assert game.correct(first.dart_id, "S20").status == ACCEPTED
    outcome = game.send(RemoveDart(command_id=game.new_id("rem"), at=99.0, dart_id=second.dart_id,
                                   base_revision=game.view.revision))
    assert outcome.status == ACCEPTED
    assert me(game)["segment_counts"] == {"S20": 1}


def test_first12_first15_over_leg_boundaries():
    game = driver(("A",), legs_to_win_set=2, sets_to_win_match=1)
    game.win_leg("A")                                  # Leg 1: 501 in 9 Darts (3 Visits)
    for _ in range(6):
        game.throws("S20", "S20", "S20"); game.advance()
    stats = stats_of(game)
    a = stats["match"]["A"]
    assert a["first12_average"] == round(3 * (501 + 240) / (9 + 12), 2)
    assert a["first15_average"] == round(3 * (501 + 300) / (9 + 15), 2)
    leg2 = stats["legs"][1]["players"]["A"]
    assert leg2["first12_average"] == 60.0 and leg2["first15_average"] == 60.0
    assert stats["legs"][0]["players"]["A"]["first12_average"] == round(3 * 501 / 9, 2)


def test_attempts_rest_40_three_misses_then_hit():
    game = solo_at_rest(40)
    assert me(game)["checkout_attempts"] == 0
    game.throws("MISS", "MISS", "MISS"); game.advance()
    a = me(game)
    assert (a["checkout_attempts"], a["checkout_hits"], a["checkout_dart_rate"]) == (3, 0, 0.0)
    assert a["checkout_targets"] == {"D20": {"attempts": 3, "hits": 0}}
    game.throws("D20")
    a = me(game)
    assert (a["checkout_attempts"], a["checkout_hits"], a["checkout_dart_rate"]) == (4, 1, 0.25)
    assert a["checkout_targets"] == {"D20": {"attempts": 4, "hits": 1}}


def test_attempts_rest_50_targets_bull():
    game = solo_at_rest(50)
    game.throws("MISS", "D25")
    a = me(game)
    assert (a["checkout_attempts"], a["checkout_hits"]) == (2, 1)
    assert a["checkout_targets"] == {"D25": {"attempts": 2, "hits": 1}}


def test_rest_41_counts_only_after_s1():
    game = solo_at_rest(41)
    game.throws("S1", "D20")
    a = me(game)
    assert (a["checkout_attempts"], a["checkout_hits"]) == (1, 1)
    assert a["checkout_targets"] == {"D20": {"attempts": 1, "hits": 1}}


def test_bust_after_attempt_counts_attempts_not_voided_dart():
    game = solo_at_rest(40)
    game.throws("S20", "S20")                           # S20 (Rest 20), S20 = Bust
    a = me(game)
    assert (a["checkout_attempts"], a["checkout_hits"]) == (2, 0)
    assert a["checkout_targets"] == {"D10": {"attempts": 1, "hits": 0}, "D20": {"attempts": 1, "hits": 0}}


def test_double_in_not_met_gives_no_attempts():
    game = driver(("A",), in_rule=InRule.DOUBLE, start_score=301)
    game.throws("S20", "T20", "MISS")
    assert me(game)["checkout_attempts"] == 0


def test_master_out_target_is_triple():
    game = solo_at_rest(60, out_rule=OutRule.MASTER)
    game.throws("MISS", "T20")
    a = me(game)
    assert (a["checkout_attempts"], a["checkout_hits"]) == (2, 1)
    assert a["checkout_targets"] == {"T20": {"attempts": 2, "hits": 1}}


def test_single_out_target_is_single():
    game = solo_at_rest(20, out_rule=OutRule.STRAIGHT)
    before = me(game)["checkout_targets"].get("S20", {"attempts": 0, "hits": 0})
    game.throws("MISS", "S20")
    a = me(game)
    assert a["checkout_targets"]["S20"] == {"attempts": before["attempts"] + 2, "hits": before["hits"] + 1}
    assert a["checkout_hits"] == 1


def test_correction_changes_attempts():
    game = solo_at_rest(40)
    dart = game.play("MISS")
    assert (me(game)["checkout_attempts"], me(game)["checkout_hits"]) == (1, 0)
    assert game.correct(dart.dart_id, "D20").status == ACCEPTED
    a = me(game)
    assert (a["checkout_attempts"], a["checkout_hits"]) == (1, 1)


def test_removed_dart_does_not_count_as_attempt():
    game = solo_at_rest(40)
    dart = game.play("S5")
    outcome = game.send(RemoveDart(command_id=game.new_id("rem"), at=99.0, dart_id=dart.dart_id,
                                   base_revision=game.view.revision))
    assert outcome.status == ACCEPTED
    assert me(game)["checkout_attempts"] == 0


def test_leg_scope_has_attempts_and_json_serialisable():
    game = solo_at_rest(40)
    game.throws("MISS", "D20")
    stats = stats_of(game)
    leg = stats["legs"][0]["players"]["A"]
    assert (leg["checkout_attempts"], leg["checkout_hits"]) == (2, 1)
    json.dumps(stats, allow_nan=False)
    assert stats == stats_of(game)
    assert fold(game).visits
