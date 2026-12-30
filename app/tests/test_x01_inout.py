import json
from contextlib import closing

import pytest

from helpers import ACCEPTED, GameDriver
from localdarts.game import Match, MatchConfig
from localdarts.game.config import InRule, OutRule
from localdarts.game.dart import parse_segment
from localdarts.game.events import Event
from localdarts.server.serialize import state_json
from localdarts.storage import EventStore
from test_stats import stats_of


TEAMS = [
    {"name": "Rot", "players": ["A", "C"]},
    {"name": "Blau", "players": ["B", "D"]},
]


@pytest.mark.parametrize("field", ["in_rules", "out_rules"])
@pytest.mark.parametrize("values", [[], ["STRAIGHT"], ["DOUBLE"] * 3, ["DOUBLE", "SINGLE"], ["DOUBLE", None],
                                    ["DOUBLE", 1], "DOUBLE", {"A": "DOUBLE", "B": "MASTER"}])
def test_config_rejects_bad_override_lists(field, values):
    with pytest.raises(ValueError):
        MatchConfig("m", ("A", "B"), **{field: values})


def test_only_x01_accepts_override_lists():
    with pytest.raises(ValueError):
        MatchConfig("m", ("A", "B"), rules_version="count-up-v1", out_rules=["STRAIGHT", "DOUBLE"])


@pytest.mark.parametrize(("starts", "in_rules", "out_rules", "valid"), [
    ([4, 3], ["DOUBLE", "MASTER"], ["DOUBLE", "MASTER"], True),
    ([3, 4], ["DOUBLE", "MASTER"], ["DOUBLE", "MASTER"], False),
    ([4, 3], ["DOUBLE", "MASTER"], ["DOUBLE", "DOUBLE"], False),
    ([3, 3], ["STRAIGHT", "DOUBLE"], ["DOUBLE", "STRAIGHT"], True),
])
def test_start_three_is_validated_per_team(starts, in_rules, out_rules, valid):
    def setup():
        return MatchConfig("m", ("A", "B", "C", "D"), teams=TEAMS, start_scores=starts,
                           in_rule="DOUBLE", out_rule="DOUBLE", in_rules=in_rules, out_rules=out_rules)

    if valid:
        assert setup().to_data()["start_scores"] == starts
    else:
        with pytest.raises(ValueError, match="Startwert 3"):
            setup()


def test_mixed_rules_apply_to_visits_of_both_team_members():
    game = GameDriver(MatchConfig("m", ("A", "B", "C", "D"), teams=TEAMS, start_scores=[4, 3],
                                  in_rules=["DOUBLE", "STRAIGHT"], out_rules=["DOUBLE", "STRAIGHT"]))
    assert game.view.checkout_hint == ("D2",)
    assert game.play("S2").score_after == 4
    assert not game.view.in_open
    assert game.play("D1").score_after == 2
    assert game.view.in_open
    assert game.play("S1").bust
    game.advance()
    assert game.view.scores == {"Rot": 4, "Blau": 3}
    assert game.play("S2").score_after == 1
    assert game.view.checkout_hint == ("S1",)
    game.advance()
    assert game.view.current_player == "C"
    assert not game.view.in_open
    assert not game.play("S4").checkout
    game.advance()
    assert game.view.current_player == "D"
    assert game.play("S1").checkout
    game.advance()
    assert game.view.winner == "Blau"


def test_single_with_exact_rest_busts_only_on_restricted_out():
    game = GameDriver(MatchConfig("m", ("A", "B"), start_score=3, out_rules=["STRAIGHT", "MASTER"]))
    game.advance()
    assert game.view.checkout_hint == ("T1",)
    assert game.play("S3").bust
    game.advance()
    assert game.play("S3").checkout
    game.advance()
    assert game.view.winner == "A"


def test_correction_rescores_with_rule_of_visit_player():
    game = GameDriver(MatchConfig("m", ("A", "B"), start_score=4,
                                  in_rules=["STRAIGHT", "DOUBLE"], out_rules=["STRAIGHT", "DOUBLE"]))
    dart = game.play("S1")
    game.advance()
    assert game.view.current_player == "B"
    assert game.correct(dart.dart_id, "S3").status == ACCEPTED
    assert game.view.scores == {"A": 1, "B": 4}
    corrected = next(d for d in game.view.darts if d.dart_id == dart.dart_id)
    assert corrected.score_after == 1 and not corrected.bust
    game.advance()
    assert game.view.current_player == "A"
    assert game.play("S1").checkout
    game.advance()
    assert game.view.winner == "A"


def test_start_event_roundtrip_and_replay_through_database(tmp_path):
    config = MatchConfig("m", ("A", "B"), start_score=3, in_rules=["STRAIGHT", "MASTER"],
                         out_rules=["STRAIGHT", "MASTER"])
    game = GameDriver(config)
    game.advance()
    assert game.view.checkout_hint == ("T1",)
    assert game.play("T1").checkout
    game.advance()
    events = tuple(Event.from_dict(json.loads(json.dumps(event.to_dict()))) for event in game.match.events)
    assert events[0].to_dict()["data"] == {
        "match_id": "m", "players": ["A", "B"], "rules_version": "x01-v1",
        "start_score": 3, "in_rule": "STRAIGHT", "out_rule": "DOUBLE",
        "legs_to_win_set": 1, "sets_to_win_match": 1,
        "in_rules": ["STRAIGHT", "MASTER"], "out_rules": ["STRAIGHT", "MASTER"],
    }
    assert Match.replay(events).state() == game.view
    with closing(EventStore(tmp_path / "events.sqlite3")) as store:
        store.create_match(config, events)
    with closing(EventStore(tmp_path / "events.sqlite3")) as store:
        restored = store.load_match("m")
        assert tuple(restored.events) == events
        assert restored.state() == game.view
        assert restored.state().winner == "B"


def test_standard_x01_start_event_and_view_json_match_base_revision():
    match = Match.start(MatchConfig("standard", ("A", "B")), 1.0)
    assert match.events[0].to_dict() == {
        "seq": 1, "type": "MATCH_STARTED", "at": 1.0, "command_id": "start:standard",
        "data": {"in_rule": "STRAIGHT", "legs_to_win_set": 1, "match_id": "standard", "out_rule": "DOUBLE",
                 "players": ["A", "B"], "rules_version": "x01-v1", "sets_to_win_match": 1, "start_score": 501},
    }
    expected = {
        "match_id": "standard", "status": "LAEUFT", "revision": 0, "rules_version": "x01-v1",
        "mode": "AUTOMATIK_FREI", "board": "UNBEKANNT", "armed": False, "current_player": "A",
        "current_visit_id": "v0001", "phase": "OFFEN", "visit_start_score": 501, "in_open": False, "darts": [],
        "scores": {"A": 501, "B": 501}, "legs": {"A": 0, "B": 0}, "sets": {"A": 0, "B": 0},
        "leg_number": 1, "set_number": 1, "winner": None, "provisional_checkout": False,
        "provisional_bust": False, "warnings": [], "conflict_visit_ids": [], "visit_phases": {"v0001": "OFFEN"},
        "out_rule": "DOUBLE", "checkout_hint": None,
    }
    assert json.dumps(state_json(match.state())) == json.dumps(expected)
    assert json.dumps(state_json(Match.replay(match.events).state())) == json.dumps(expected)


def test_bot_receives_own_in_and_out_rules(monkeypatch):
    config = MatchConfig("m", ("A", "Bot"), bots={"Bot": {"seed": 1, "level": 80}}, start_score=3,
                         in_rules=["STRAIGHT", "MASTER"], out_rules=["DOUBLE", "MASTER"])
    game = GameDriver(config)
    game.advance()

    def throw(seed, level, visit, slot, score, in_rule, opened, out_rule, *, draw_slot):
        assert (seed, level, slot, score, draw_slot) == (1, 80, 1, 3, 1)
        assert (in_rule, opened, out_rule) == (InRule.MASTER, False, OutRule.MASTER)
        return parse_segment("T1"), None

    monkeypatch.setattr("localdarts.bots.throw", throw)
    data = game.match.events[0].data
    segment, _ = config.spec.bot_throw(data, data["bots"]["Bot"], game.view, 1, 1)
    assert game.play(segment.code).checkout


def test_checkout_metrics_follow_player_and_team_out_rules():
    game = GameDriver(MatchConfig("m", ("A", "B", "C", "D"), teams=TEAMS, start_score=159,
                                  out_rules=["STRAIGHT", "DOUBLE"]))
    game.throws("T20", "T20", "D18")  # Rot hat Rest 3.
    game.advance()
    game.throws("T20", "T20", "D18")  # Blau hat Rest 3.
    game.advance()
    game.play("S3")
    game.advance()
    stats = stats_of(game)
    assert stats["match"]["A"]["checkout_chances"] == 1
    assert stats["match"]["B"]["checkout_chances"] == 0
    assert stats["match"]["B"]["checkout_attempts"] == 0
    assert stats["match"]["C"]["checkout_targets"] == {"S3": {"attempts": 1, "hits": 1}}
    assert stats["match"]["C"]["checkout_dart_rate"] == 1.0
    assert stats["teams"]["Rot"]["checkout_chances"] == 2
    assert stats["teams"]["Blau"]["checkout_chances"] == 0
    assert stats["legs"][0]["teams"]["Rot"]["checkout_rate"] == 0.5
