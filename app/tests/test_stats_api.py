"""F3.3: Statistik-Endpunkte, CSV, Bericht und Wiederherstellung."""

import csv
import io

from test_server_support import SAME, clock, client, command, dart, get_state, make_app, make_client, new_match, next_visit, ok  # noqa: F401

CSV_HEADER = [
    "scope", "leg", "set", "player", "average", "first9_average", "darts", "points", "visits",
    "highest_visit", "count_100", "count_140", "count_180", "legs_won", "highest_finish",
    "best_leg_darts", "checkout_chances", "checkout_rate", "active_s",
    # F3.3c (am Ende ergänzt)
    "first12_average", "first15_average", "single_dart_average", "checkout_attempts", "checkout_hits",
    "checkout_dart_rate", "checkout_targets", "segment_counts",
]


def play(client, mid):
    for segment in ("T20", "T20", "S1"):
        ok(dart(client, mid, segment))
    ok(next_visit(client, mid))
    for segment in ("S20", "S5"):
        ok(dart(client, mid, segment))


def test_stats_json_shape(client):
    mid = new_match(client)["match_id"]
    play(client, mid)
    r = client.get(f"/api/matches/{mid}/stats")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/json")
    assert r.headers["cache-control"] == "no-store"
    stats = r.json()
    assert stats["stats_version"] == 3 and stats["match_id"] == mid
    assert stats["players"] == ["Anna", "Ben"]
    assert stats["match"]["Anna"]["darts"] == 3 and stats["match"]["Anna"]["points"] == 121
    assert stats["match"]["Ben"]["points"] == 25
    assert stats["legs"][0]["leg"] == 1


def test_stats_unknown_match_is_404(client):
    assert client.get("/api/matches/nope/stats").status_code == 404
    assert client.get("/api/matches/nope/stats.csv").status_code == 404


def test_stats_csv_shape(client):
    mid = new_match(client)["match_id"]
    play(client, mid)
    r = client.get(f"/api/matches/{mid}/stats.csv")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert f"{mid}-statistik.csv" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store"
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0] == CSV_HEADER
    body = rows[1:]
    assert [(row[0], row[1], row[3]) for row in body] == [
        ("leg", "1", "Anna"), ("leg", "1", "Ben"), ("match", "", "Anna"), ("match", "", "Ben"),
    ]
    anna = dict(zip(CSV_HEADER, body[2]))
    assert anna["points"] == "121" and anna["darts"] == "3" and anna["average"] == "121.0"
    assert dict(zip(CSV_HEADER, body[3]))["highest_finish"] == ""


def test_csv_neutralises_formula_names(client):
    mid = new_match(client, players=["=cmd", "Ben"])["match_id"]
    ok(dart(client, mid, "S1"))
    rows = list(csv.reader(io.StringIO(client.get(f"/api/matches/{mid}/stats.csv").text)))
    assert rows[1][3] == "'=cmd"


def test_report_contains_statistics(client):
    mid = new_match(client)["match_id"]
    play(client, mid)
    report = client.get(f"/api/matches/{mid}/report").json()
    assert report["statistics"] == client.get(f"/api/matches/{mid}/stats").json()


def test_stats_identical_after_restart(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as first:
        mid = new_match(first)["match_id"]
        play(first, mid)
        before = first.get(f"/api/matches/{mid}/stats").json()
        assert before["stats_version"] == 3
        before_csv = first.get(f"/api/matches/{mid}/stats.csv").text
    with make_client(make_app(tmp_path, clock)) as second:
        assert second.get(f"/api/matches/{mid}/stats").json() == before
        assert second.get(f"/api/matches/{mid}/stats.csv").text == before_csv


def test_stats_contain_timing_and_heatmap(client, clock):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20", position=[10.5, -20.25]))
    ok(dart(client, mid, "S5"))
    stats = client.get(f"/api/matches/{mid}/stats").json()
    timing = stats["timing"]
    assert set(timing) == {"started_at", "ended_at", "duration_s", "paused_s", "active_s", "legs"}
    assert timing["ended_at"] is None and timing["paused_s"] == 0
    assert timing["duration_s"] >= 0 and timing["active_s"] == timing["duration_s"]
    assert stats["heatmap"]["Anna"] == {
        "points": [{"x": 10.5, "y": -20.25, "leg": 1, "segment": "T20"}], "without_position": 1}
    assert stats["heatmap"]["Ben"] == {"points": [], "without_position": 0}


def test_training_heatmap_from_stored_events(client):
    mid = new_match(client, rules_version="streuung-vermessen-v1", targets="Bull", darts_per_target=3)["match_id"]
    ok(dart(client, mid, "S1", position=[2, -3]))
    ok(dart(client, mid, "S5"))
    ok(next_visit(client, mid))
    ok(next_visit(client, mid))
    stats = client.get(f"/api/matches/{mid}/stats").json()
    assert stats["heatmap"] == {
        "Anna": {"points": [{"x": 2, "y": -3, "leg": 1, "segment": "S1"}], "without_position": 1},
        "Ben": {"points": [], "without_position": 0},
    }
    assert client.get(f"/api/matches/{mid}/report").json()["statistics"] == stats
    assert "heatmap" not in client.get(f"/api/matches/{mid}/stats.csv").text


def test_csv_has_active_seconds_only_on_match_rows(client):
    mid = new_match(client)["match_id"]
    play(client, mid)
    rows = list(csv.reader(io.StringIO(client.get(f"/api/matches/{mid}/stats.csv").text)))
    body = [dict(zip(CSV_HEADER, row)) for row in rows[1:]]
    stats = client.get(f"/api/matches/{mid}/stats").json()
    assert [row["active_s"] for row in body if row["scope"] == "leg"] == ["", ""]
    assert [row["active_s"] for row in body if row["scope"] == "match"] == [
        str(stats["timing"]["active_s"])] * 2


def test_report_statistics_contain_timing_and_heatmap(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20", position=[1.0, 2.0]))
    report = client.get(f"/api/matches/{mid}/report").json()
    assert report["statistics"]["heatmap"]["Anna"]["points"][0]["segment"] == "T20"
    assert report["statistics"]["timing"]["started_at"] == report["started_at"]


NEW_CSV_COLUMNS = [
    "first12_average", "first15_average", "single_dart_average", "checkout_attempts", "checkout_hits",
    "checkout_dart_rate", "checkout_targets", "segment_counts",
]


def test_extended_stats_in_json_csv_and_after_restart(tmp_path, clock):
    import json

    with make_client(make_app(tmp_path, clock)) as first:
        mid = new_match(first)["match_id"]
        play(first, mid)
        stats = first.get(f"/api/matches/{mid}/stats").json()
        assert stats["stats_version"] == 3
        anna = stats["match"]["Anna"]
        assert anna["segment_counts"] == {"S1": 1, "T20": 2}
        assert anna["single_dart_average"] == round(121 / 3, 2)
        assert (anna["checkout_attempts"], anna["checkout_hits"], anna["checkout_dart_rate"]) == (0, 0, None)
        rows = list(csv.reader(io.StringIO(first.get(f"/api/matches/{mid}/stats.csv").text)))
        assert rows[0][-len(NEW_CSV_COLUMNS):] == NEW_CSV_COLUMNS
        row = dict(zip(rows[0], rows[-2]))
        assert json.loads(row["segment_counts"]) == {"S1": 1, "T20": 2}
        assert json.loads(row["checkout_targets"]) == {}
        before_csv = first.get(f"/api/matches/{mid}/stats.csv").text
    with make_client(make_app(tmp_path, clock)) as second:
        assert second.get(f"/api/matches/{mid}/stats").json() == stats
        assert second.get(f"/api/matches/{mid}/stats.csv").text == before_csv
