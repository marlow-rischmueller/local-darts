"""F3.10d: Reihenfolge, Segmentgewichtung und Trefferquote je Ziel."""

import csv
import io

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.server.report import statistics_from_events
from test_server_support import SAME, client, clock, dart, new_match, next_visit, ok  # noqa: F401


MODE = "target-training-v1"


def game(players=("A", "B"), **options):
    return GameDriver(MatchConfig("target-training", players, rules_version=MODE, **options))


def test_two_targets_weighted_then_final_correction_changes_winner():
    match = game(targets="7, bull", rounds_per_target=1)
    assert match.view.presentation["goal"] == "7"
    assert [dart.effect for dart in match.throws("S7", "D7", "T7")] == [1, 2, 3]
    match.advance()
    assert match.view.presentation["goal"] == "7" and match.view.current_player == "B"
    match.throws("T7", "T7", "MISS")
    match.advance()
    assert match.view.presentation["goal"] == "Bull"
    assert [dart.effect for dart in match.throws("S25", "MISS", "T7")] == [1, 0, 0]
    match.advance()
    final = match.play("D25")
    match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (
        MatchStatus.BEENDET, "B", {"A": 7, "B": 8},
    )
    assert match.correct(final.dart_id, "MISS").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    match.advance()
    assert (match.view.winner, match.view.scores) == ("A", {"A": 7, "B": 6})
    stats = statistics_from_events(match.match.events)["match"]
    assert stats["A"]["targets"]["7"] == {"points": 6, "hits": 3, "darts": 3, "hit_rate": 100.0}
    assert stats["A"]["targets"]["Bull"] == {"points": 1, "hits": 1, "darts": 3, "hit_rate": 33.33}
    assert stats["B"]["targets"]["Bull"]["hit_rate"] == 0.0
    assert Match.replay(match.match.events).state() == match.view


@pytest.mark.parametrize(("options", "targets", "rounds"), [
    ({}, ("20", "19", "18", "Bull"), 3),
    ({"targets": "1", "rounds_per_target": 33}, ("1",), 33),
    ({"targets": ", ".join((*map(str, range(1, 21)), "25")), "rounds_per_target": 1},
     (*map(str, range(1, 21)), "Bull"), 1),
])
def test_targets_run_in_order_and_empty_visits_have_no_rate(options, targets, rounds):
    match = game(("A",), **options)
    for target in targets:
        for _ in range(rounds):
            assert match.view.presentation["goal"] == target
            match.advance()
    assert match.view.status is MatchStatus.BEENDET
    stats = statistics_from_events(match.match.events)["match"]["A"]
    assert stats["targets"] == dict.fromkeys(targets, {"points": 0, "hits": 0, "darts": 0, "hit_rate": None})


@pytest.mark.parametrize("options", [
    {"targets": ""}, {"targets": "7,7"}, {"targets": "25,Bull"}, {"targets": "21"}, {"targets": "7,"},
    {"targets": ["7"]}, {"rounds_per_target": 0}, {"rounds_per_target": 34}, {"rounds_per_target": True},
])
def test_invalid_options(client, options):
    with pytest.raises(ValueError):
        game(**options)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, **options,
    }).status_code == 422


def test_preview_and_statistics_api(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["status"], spec["teams"], spec["bots"]) == ("freigegeben", False, False)
    targets, rounds = spec["fields"]
    assert (targets["name"], targets["type"], targets["default"]) == ("targets", "string", "20, 19, 18, Bull")
    assert (rounds["name"], rounds["default"], rounds["minimum"], rounds["maximum"]) == (
        "rounds_per_target", 3, 1, 33,
    )

    match_id = new_match(client, players=["A"], rules_version=MODE, targets="25, 1",
                         rounds_per_target=1)["match_id"]
    for segment in ("S25", "D25", "MISS"):
        ok(dart(client, match_id, segment))
    ok(next_visit(client, match_id))
    stats_api = f"/api/matches/{match_id}/stats"
    targets = client.get(stats_api).json()["match"]["A"]["targets"]
    assert [targets[target]["hit_rate"] for target in ("Bull", "1")] == [66.67, None]
    rows = list(csv.DictReader(io.StringIO(client.get(stats_api + ".csv").text)))
    assert [(row["player"], row["target"], row["hit_rate"]) for row in rows] == [
        ("A", "Bull", "66.67"), ("A", "1", ""),
    ]
