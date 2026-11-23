"""F3.3: Basisstatistik als reine Funktion des Spielzustands (Tabelle bekannter Spiele)."""

from helpers import ACCEPTED, REJECTED, driver, solo_at_rest
from localdarts.game.commands import RemoveDart
from localdarts.game.config import InRule, MatchConfig
from localdarts.game.state import GameState

METRIC_KEYS = {
    "average", "first9_average", "darts", "points", "visits", "highest_visit",
    "count_100", "count_140", "count_180", "legs_won", "highest_finish",
    "best_leg_darts", "checkout_chances", "checkout_rate",
    # F3.3c (additiv)
    "first12_average", "first15_average", "single_dart_average", "checkout_attempts", "checkout_hits",
    "checkout_dart_rate", "checkout_targets", "segment_counts",
}


def fold(game) -> GameState:
    events = game.match.events
    state = GameState(MatchConfig.from_data(events[0].data))
    for event in events:
        state.apply(event)
    return state


def stats_of(game):
    from localdarts.game.stats import match_statistics

    return match_statistics(fold(game))


def test_metric_shape_and_structure():
    game = driver(("A", "B"))
    game.throws("T20", "T20", "T20")
    stats = stats_of(game)
    assert stats["stats_version"] == 3
    assert stats["match_id"] == "m-1"
    assert stats["players"] == ["A", "B"]
    assert set(stats["match"]) == {"A", "B"}
    assert set(stats["match"]["A"]) == METRIC_KEYS
    assert [leg["leg"] for leg in stats["legs"]] == [1]
    assert set(stats["legs"][0]["players"]["B"]) == METRIC_KEYS


def test_empty_match_has_no_average():
    stats = stats_of(driver(("A", "B")))
    assert stats["legs"] == []
    for name in ("A", "B"):
        metrics = stats["match"][name]
        assert metrics["darts"] == 0 and metrics["points"] == 0
        assert metrics["average"] is None and metrics["first9_average"] is None
        assert metrics["checkout_rate"] is None


def test_two_players_average_and_counters():
    game = driver(("A", "B"))
    game.throws("T20", "T20", "T20"); game.advance()          # A 180
    game.throws("S20", "S20", "S20"); game.advance()          # B 60
    game.throws("T20", "T20", "S1"); game.advance()           # A 121
    game.throws("T19", "T19", "S5"); game.advance()           # B 119
    stats = stats_of(game)["match"]
    a, b = stats["A"], stats["B"]
    assert (a["darts"], a["points"], a["visits"]) == (6, 301, 2)
    assert a["average"] == 150.5 and a["first9_average"] == 150.5
    assert a["highest_visit"] == 180
    assert (a["count_100"], a["count_140"], a["count_180"]) == (2, 1, 1)
    assert (b["darts"], b["points"]) == (6, 179)
    assert b["average"] == 89.5 and b["highest_visit"] == 119
    assert (b["count_100"], b["count_140"], b["count_180"]) == (1, 0, 0)
    assert a["legs_won"] == b["legs_won"] == 0


def test_open_visit_darts_count():
    game = driver(("A",))
    game.throws("T20", "S20")
    a = stats_of(game)["match"]["A"]
    assert (a["darts"], a["points"], a["visits"]) == (2, 80, 1)
    assert a["average"] == 120.0


def test_bust_counts_darts_but_no_points_and_checkout():
    game = solo_at_rest(40)
    base = stats_of(game)["match"]["A"]
    assert (base["darts"], base["points"]) == (10, 461)       # 7x T20, S20, S20, S1
    game.throws("S20", "S20"); game.advance()                  # Bust: Rest 0 ohne Double
    after_bust = stats_of(game)["match"]["A"]
    assert (after_bust["darts"], after_bust["points"]) == (12, 461)
    assert after_bust["legs_won"] == 0
    game.throws("D20"); game.advance()
    final = stats_of(game)
    a = final["match"]["A"]
    assert (a["darts"], a["points"]) == (13, 501)
    assert a["average"] == round(3 * 501 / 13, 2)
    # First 9: Visits 1-3 = 180 + 180 + (T20+S20+S20 = 100) in 9 Darts.
    assert a["first9_average"] == round(3 * 460 / 9, 2)
    assert (a["count_100"], a["count_140"], a["count_180"]) == (3, 2, 2)
    assert a["highest_visit"] == 180
    assert a["legs_won"] == 1 and a["highest_finish"] == 40 and a["best_leg_darts"] == 13
    # Visits ab Rest 141, 41, 40 (Bust), 40 (Checkout) hatten eine Finish-Moeglichkeit.
    assert a["checkout_chances"] == 4
    assert a["checkout_rate"] == 0.25
    assert final["legs"][0]["winner"] == "A"


def test_double_in_points_before_open_count_zero():
    game = driver(("A",), in_rule=InRule.DOUBLE)
    game.throws("S20", "MISS", "D20"); game.advance()
    first = stats_of(game)["match"]["A"]
    assert (first["darts"], first["points"], first["highest_visit"]) == (3, 40, 40)
    game.throws("T20", "T20", "T20"); game.advance()
    a = stats_of(game)["match"]["A"]
    assert (a["darts"], a["points"]) == (6, 220)
    assert a["average"] == 110.0
    assert a["highest_visit"] == 180


def test_double_in_never_opened_scores_zero():
    game = driver(("A",), in_rule=InRule.DOUBLE)
    game.throws("S20", "T20", "S5")
    a = stats_of(game)["match"]["A"]
    assert (a["darts"], a["points"], a["average"]) == (3, 0, 0.0)


def test_correction_changes_statistics():
    game = driver(("A",))
    darts = game.throws("T20", "T20", "T20")
    assert stats_of(game)["match"]["A"]["count_180"] == 1
    assert game.correct(darts[2].dart_id, "S20").status == ACCEPTED
    a = stats_of(game)["match"]["A"]
    assert (a["points"], a["average"], a["count_180"], a["count_140"], a["count_100"]) == (140, 140.0, 0, 1, 1)


def test_removed_dart_does_not_count():
    game = driver(("A",))
    game.throws("T20", "S5")
    dart_id = game.view.darts[-1].dart_id
    outcome = game.send(RemoveDart(command_id=game.new_id("rem"), at=99.0, dart_id=dart_id,
                                   base_revision=game.view.revision))
    assert outcome.status == ACCEPTED
    a = stats_of(game)["match"]["A"]
    assert (a["darts"], a["points"], a["average"]) == (1, 60, 180.0)


def test_legs_across_sets():
    game = driver(("A", "B"), legs_to_win_set=2, sets_to_win_match=2)
    for _ in range(4):
        game.win_leg("A")
    assert game.view.status.name == "BEENDET"
    stats = stats_of(game)
    assert [(leg["leg"], leg["set"], leg["leg_in_set"], leg["winner"]) for leg in stats["legs"]] == [
        (1, 1, 1, "A"), (2, 1, 2, "A"), (3, 2, 1, "A"), (4, 2, 2, "A"),
    ]
    a, b = stats["match"]["A"], stats["match"]["B"]
    assert (a["darts"], a["points"], a["average"]) == (36, 2004, 167.0)
    assert a["legs_won"] == 4 and a["highest_finish"] == 141 and a["best_leg_darts"] == 9
    assert (b["darts"], b["points"], b["average"], b["legs_won"]) == (30, 0, 0.0, 0)
    assert b["best_leg_darts"] is None and b["highest_finish"] is None
    leg2 = stats["legs"][1]["players"]
    assert (leg2["A"]["darts"], leg2["A"]["legs_won"], leg2["A"]["average"]) == (9, 1, 167.0)
    assert (leg2["B"]["darts"], leg2["B"]["legs_won"]) == (9, 0)
    assert leg2["A"]["best_leg_darts"] == 9


def test_statistics_are_pure_and_deterministic():
    from localdarts.game.stats import match_statistics

    game = driver(("A", "B"))
    game.throws("T20", "T20", "T20"); game.advance()
    state = fold(game)
    before = state.view()
    assert match_statistics(state) == match_statistics(state)
    assert state.view() == before
    assert stats_of(game) == stats_of(game)


# --- F3.3b: Spieldauer und Heatmap -------------------------------------------------------------

def timing_of(game):
    from localdarts.game.stats import match_timing

    return match_timing(game.match.events)


def jump(game, to):
    """Setzt die Testuhr; das nächste Kommando trägt `to + 1`."""
    game._clock = to


def test_timing_event_timestamps_are_float_seconds():
    game = driver(("A",))
    assert isinstance(game.match.events[0].at, float)


def test_timing_shape_and_match_without_events_beyond_start():
    timing = timing_of(driver(("A",)))
    assert set(timing) == {"started_at", "ended_at", "duration_s", "paused_s", "active_s", "legs"}
    assert timing["started_at"] == 1.0 and timing["ended_at"] is None
    assert (timing["duration_s"], timing["paused_s"], timing["active_s"]) == (0.0, 0.0, 0.0)
    assert timing["legs"] == []


def test_timing_without_pause_and_without_end_uses_last_event():
    game = driver(("A",))
    jump(game, 59)
    game.throws("T20", "S20")           # at 60, 61
    timing = timing_of(game)
    assert timing["started_at"] == 1.0 and timing["ended_at"] is None
    assert timing["duration_s"] == 60.0 and timing["paused_s"] == 0.0 and timing["active_s"] == 60.0


def test_timing_closed_pause_is_subtracted():
    from localdarts.game.state import OperatingMode

    game = driver(("A",))
    jump(game, 99)
    assert game.set_mode(OperatingMode.PAUSE).status == ACCEPTED           # at 100
    jump(game, 399)
    assert game.set_mode(OperatingMode.MANUELL).status == ACCEPTED         # at 400
    game.play("T20")                                                       # at 401
    timing = timing_of(game)
    assert (timing["duration_s"], timing["paused_s"], timing["active_s"]) == (400.0, 300.0, 100.0)
    assert timing["ended_at"] is None


def test_timing_open_pause_runs_to_last_event():
    from localdarts.game.state import OperatingMode

    game = driver(("A",))
    jump(game, 99)
    assert game.set_mode(OperatingMode.PAUSE).status == ACCEPTED           # at 100
    jump(game, 299)
    assert game.record("T20").status == REJECTED                           # Audit-Event at 300
    timing = timing_of(game)
    assert timing["ended_at"] is None
    assert (timing["duration_s"], timing["paused_s"], timing["active_s"]) == (299.0, 200.0, 99.0)


def test_timing_aborted_match_ends_at_abort_and_closes_open_pause():
    from localdarts.game.state import OperatingMode

    game = driver(("A",))
    jump(game, 99)
    game.set_mode(OperatingMode.PAUSE)                                     # at 100
    jump(game, 399)
    assert game.abort().status == ACCEPTED                                 # at 400
    timing = timing_of(game)
    assert timing["ended_at"] == 400.0
    assert (timing["duration_s"], timing["paused_s"], timing["active_s"]) == (399.0, 300.0, 99.0)


def test_timing_finished_match_ended_at_is_first_end_event():
    game = driver(("A",))
    game.win_leg("A")
    assert game.view.status.name == "BEENDET"
    timing = timing_of(game)
    assert timing["ended_at"] == game.match.events[-1].at
    assert timing["duration_s"] == timing["ended_at"] - timing["started_at"]
    assert len(timing["legs"]) == 1 and timing["legs"][0]["active_s"] == timing["active_s"]


def test_timing_legs_split_at_won_visits_with_pause_inside_leg():
    from localdarts.game.state import OperatingMode

    game = driver(("A", "B"), legs_to_win_set=2, sets_to_win_match=1)
    jump(game, 9)
    game.throws("MISS")                                                    # at 10
    jump(game, 99)
    game.set_mode(OperatingMode.PAUSE)                                     # at 100
    jump(game, 199)
    game.set_mode(OperatingMode.MANUELL)                                   # at 200
    game.throws("MISS", "MISS"); game.advance()
    game.win_leg("A")
    leg1_end = game.match.events[-1].at
    jump(game, 999)
    game.win_leg("A")
    timing = timing_of(game)
    assert game.view.status.name == "BEENDET"
    assert [(item["leg"], item["set"]) for item in timing["legs"]] == [(1, 1), (2, 1)]
    assert timing["legs"][0]["active_s"] == leg1_end - 1.0 - 100.0
    assert timing["legs"][1]["active_s"] == timing["ended_at"] - leg1_end
    assert timing["paused_s"] == 100.0
    assert sum(item["active_s"] for item in timing["legs"]) == timing["active_s"]


def test_timing_is_pure():
    game = driver(("A",))
    game.throws("T20")
    assert timing_of(game) == timing_of(game)


def point(x, y, leg, segment):
    return {"x": x, "y": y, "leg": leg, "segment": segment}


def heat(game):
    return stats_of(game)["heatmap"]


def test_heatmap_shape_for_all_players():
    stats = stats_of(driver(("A", "B")))
    assert stats["heatmap"] == {"A": {"points": [], "without_position": 0},
                                "B": {"points": [], "without_position": 0}}


def test_heatmap_points_and_without_position():
    game = driver(("A", "B"))
    game.play("T20", position=(1.5, 2.5))
    game.play("S5")
    game.play("D20", position=(-3.0, 4.0))
    game.advance()
    game.play("S1", position=(7.0, 8.0))
    heatmap = heat(game)
    assert heatmap["A"] == {"points": [point(1.5, 2.5, 1, "T20"), point(-3.0, 4.0, 1, "D20")],
                            "without_position": 1}
    assert heatmap["B"] == {"points": [point(7.0, 8.0, 1, "S1")], "without_position": 0}


def test_heatmap_corrected_position_replaces_raw_position():
    game = driver(("A",))
    darts = game.throws("T20", "T20")
    first = game.play("S5", position=(10.0, 10.0))
    assert game.correct(first.dart_id, "S20", position=(20.0, 30.0)).status == ACCEPTED
    points = heat(game)["A"]["points"]
    assert points == [point(20.0, 30.0, 1, "S20")]
    assert heat(game)["A"]["without_position"] == 2 and len(darts) == 2


def test_heatmap_correction_without_new_position_keeps_raw_position():
    game = driver(("A",))
    dart = game.play("S5", position=(10.0, 10.0))
    assert game.correct(dart.dart_id, "S20").status == ACCEPTED
    assert heat(game)["A"]["points"] == [point(10.0, 10.0, 1, "S20")]


def test_heatmap_removed_dart_is_missing():
    game = driver(("A",))
    game.play("T20", position=(1.0, 1.0))
    removed = game.play("S5", position=(2.0, 2.0))
    outcome = game.send(RemoveDart(command_id=game.new_id("rem"), at=99.0, dart_id=removed.dart_id,
                                   base_revision=game.view.revision))
    assert outcome.status == ACCEPTED
    assert heat(game)["A"] == {"points": [point(1.0, 1.0, 1, "T20")], "without_position": 0}


def test_heatmap_leg_number_and_open_visit():
    game = driver(("A", "B"), legs_to_win_set=2, sets_to_win_match=1)
    game.win_leg("A")
    game.play("T20", position=(5.0, 6.0))
    heatmap = heat(game)
    assert sum((heatmap[name]["points"] for name in ("A", "B")), []) == [point(5.0, 6.0, 2, "T20")]


def test_heatmap_is_json_serialisable_and_pure():
    import json

    game = driver(("A",))
    game.play("T20", position=(1.0, 2.0))
    stats = stats_of(game)
    json.dumps(stats, allow_nan=False)
    assert stats == stats_of(game)
