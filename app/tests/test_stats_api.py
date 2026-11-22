"""F3.3: Statistik-Endpunkte, CSV, Bericht und Wiederherstellung."""

import csv
import io

from test_server_support import SAME, clock, client, command, dart, get_state, make_app, make_client, new_match, next_visit, ok  # noqa: F401

CSV_HEADER = [
    "scope", "leg", "set", "player", "average", "first9_average", "darts", "points", "visits",
    "highest_visit", "count_100", "count_140", "count_180", "legs_won", "highest_finish",
    "best_leg_darts", "checkout_chances", "checkout_rate",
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
    assert stats["stats_version"] == 1 and stats["match_id"] == mid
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
        assert before["stats_version"] == 1
        before_csv = first.get(f"/api/matches/{mid}/stats.csv").text
    with make_client(make_app(tmp_path, clock)) as second:
        assert second.get(f"/api/matches/{mid}/stats").json() == before
        assert second.get(f"/api/matches/{mid}/stats.csv").text == before_csv
