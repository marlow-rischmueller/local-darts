"""F3.10b1: Regelbeispiele, Trefferquote und Grenzen für Segmenttraining."""

import csv
import io

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.commands import RemoveDart, RestoreDart
from localdarts.server.report import statistics_from_events
from test_server_support import SAME, client, clock, dart, new_match, next_visit, ok  # noqa: F401


MODE = "segment-training-v1"


def game(players=("A", "B"), **options):
    return GameDriver(MatchConfig("segment-training", players, rules_version=MODE, **options))


def test_number_weights_and_highest_score_wins_then_correction_draws():
    match = game(rounds=1, target=7)
    assert match.view.presentation["goal"] == "7"
    assert match.view.presentation["progress"] == "Runde 1 von 1"
    assert [dart.effect for dart in match.throws("S7", "D7", "T7")] == [1, 2, 3]
    match.advance()
    darts = match.throws("T7", "D7", "T20")
    assert [dart.effect for dart in darts] == [3, 2, 0]
    assert match.view.status is MatchStatus.LAEUFT
    match.advance()
    assert (match.view.scores, match.view.status, match.view.winner) == ({"A": 6, "B": 5}, MatchStatus.BEENDET, "A")
    assert match.correct(darts[-1].dart_id, "S7").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert Match.replay(match.match.events).state() == match.view
    match.advance()
    assert (match.view.scores, match.view.status, match.view.winner) == ({"A": 6, "B": 6}, MatchStatus.BEENDET, None)


def test_bull_hit_rate_counts_attempts_including_miss_and_respects_remove_restore():
    match = game(("A",), rounds=2, target=25)
    assert match.view.presentation["goal"] == "Bull"
    hit, _, _ = match.throws("S25", "D25", "MISS")
    assert match.view.scores == {"A": 3}
    for edit, points, hits, attempts, rate in (
        (RemoveDart, 2, 1, 2, 50.0), (RestoreDart, 3, 2, 3, 66.67),
    ):
        command = edit(match.new_id(), match._tick(), hit.dart_id, match.view.revision)
        assert match.send(command).status == "ACCEPTED"
        stats = statistics_from_events(match.match.events)["match"]["A"]
        assert {k: stats[k] for k in ("points", "hits", "darts", "hit_rate")} == {
            "points": points, "hits": hits, "darts": attempts, "hit_rate": rate,
        }
    match.advance()
    match.advance()
    stats = statistics_from_events(match.match.events)["match"]["A"]
    assert (stats["points"], stats["hits"], stats["darts"], stats["hit_rate"]) == (3, 2, 3, 66.67)
    assert match.view.winner == "A"


@pytest.mark.parametrize(("options", "rounds"), [({}, 10), ({"rounds": 33}, 33)])
def test_default_and_maximum_number_of_visits(options, rounds):
    match = game(("A",), **options)
    assert match.view.presentation["goal"] == "20"
    for current in range(1, rounds + 1):
        assert match.view.status is MatchStatus.LAEUFT
        assert match.view.presentation["progress"] == f"Runde {current} von {rounds}"
        match.advance()
    assert match.view.status is MatchStatus.BEENDET
    assert statistics_from_events(match.match.events)["match"]["A"]["hit_rate"] is None


@pytest.mark.parametrize("options", [
    {"target": 0}, {"target": 21}, {"target": 26}, {"target": "20"}, {"target": True},
    {"rounds": 0}, {"rounds": 34}, {"rounds": 1.5}, {"rounds": False},
])
def test_invalid_target_or_rounds_rejected(client, options):
    with pytest.raises(ValueError):
        game(**options)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, **options,
    }).status_code == 422


def test_api_describes_preview_and_serves_hit_rate_as_json_and_csv(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["status"], spec["teams"], spec["bots"]) == ("freigegeben", False, False)
    fields = {field["name"]: field for field in spec["fields"]}
    assert [item["value"] for item in fields["target"]["choices"]] == [*range(1, 21), 25]
    assert (fields["target"]["default"], fields["rounds"]["default"]) == (20, 10)
    assert (fields["rounds"]["minimum"], fields["rounds"]["maximum"]) == (1, 33)

    match_id = new_match(client, players=["A"], rules_version=MODE, target=25, rounds=1)["match_id"]
    for segment in ("S25", "D25", "MISS"):
        ok(dart(client, match_id, segment))
    ok(next_visit(client, match_id))
    stats_api = f"/api/matches/{match_id}/stats"
    row = client.get(stats_api).json()["match"]["A"]
    assert (row["points"], row["hits"], row["darts"], row["hit_rate"]) == (3, 2, 3, 66.67)
    csv_row, = csv.DictReader(io.StringIO(client.get(stats_api + ".csv").text))
    assert (csv_row["player"], csv_row["hit_rate"]) == ("A", "66.67")
