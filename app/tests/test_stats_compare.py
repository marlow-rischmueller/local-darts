"""STAT2: erweiterte Kennzahlen, Zeitraum-Voreinstellung, Vergleich und Head-to-Head (handgerechnet, 301 Double-Out)."""

import pytest

from localdarts.game import Match, MatchConfig
from localdarts.game.commands import AbortMatch
from test_profile_statistics import accept, booked_visit, save
from test_server_support import SAME, client, clock  # noqa: F401


UNKNOWN = "00000000-0000-4000-8000-000000000000"


def create_profile(client, name):
    response = client.post("/api/profiles", headers=SAME, json={"name": name})
    assert response.status_code == 201
    return response.json()["profile_id"]


@pytest.fixture
def ids(client):
    return create_profile(client, "Anna"), create_profile(client, "Ben"), create_profile(client, "Cleo")


def duel(match_id, a, b, at, script, second="Ben", **fields):
    """Anna/Ben abwechselnd (Anna beginnt); script = Segmentlisten je Aufnahme in Spielreihenfolge."""
    config = MatchConfig(match_id, ("Anna", second), profiles={"Anna": a, second: b}, start_score=301, **fields)
    match = Match.start(config, at)
    for index, segments in enumerate(script):
        booked_visit(match, at + 10 * (index + 1), segments)
    return config, match


# Spiel 1: Anna 121,120,60(D20-Finish in 2 Darts) = 301 in 8 Darts; Ben 60 + 140 = 200 in 6 Darts.
G1 = [("T20", "T20", "S1"), ("S20", "S20", "S20"), ("T20", "T20", "MISS"), ("T20", "T20", "S20"), ("S20", "D20")]
# Spiel 2: Anna 180, Bust (T20,T20 -> Rest 1), dann 121-Finish T20,S11,D25; Ben nur Fehlwuerfe.
G2 = [("T20", "T20", "T20"), ("MISS", "MISS", "MISS"), ("T20", "T20"), ("MISS", "MISS", "MISS"), ("T20", "S11", "D25")]
# Spiel 3: Anna 3 + 3 Punkte; Ben 180 + 121-Finish (T20,S11,D25) -> Ben gewinnt.
G3 = [("S1", "S1", "S1"), ("T20", "T20", "T20"), ("S1", "S1", "S1"), ("T20", "S11", "D25")]


@pytest.fixture
def played(client, ids):
    a, b, _ = ids
    save(client, *_finish(duel("g1", a, b, 100, G1)))
    save(client, *_finish(duel("g2", a, b, 300, G2)))
    save(client, *_finish(duel("g3", a, b, 500, G3)))
    return ids


def _finish(pair):
    config, match = pair
    assert match.status().name == "BEENDET", match.status()
    return config, match.events


def stats(client, pid, **query):
    response = client.get(f"/api/profiles/{pid}/stats", params=query)
    assert response.status_code == 200, response.text
    return response.json()


def test_extended_hand_calculated(client, played):
    a, b, _ = played
    ext = stats(client, a)["extended"]
    # Anna: G1 W (121,120,60), G2 W (180,0 Bust,121), G3 L (3,3)
    assert ext["results"] == {"matches": 3, "wins": 2, "losses": 1, "win_rate": 0.6667}
    assert ext["legs"] == {"won": 2, "lost": 1, "win_rate": 0.6667}
    assert ext["sets"] == {"won": 2, "lost": 1}
    scores = ext["visit_scores"]
    # Visitpunkte Anna: 121,120,60,180,0,121,3,3 -> 60+: 5, 100+: 4, 140+: 1, 180: 1
    assert (scores["count_60_plus"], scores["count_100_plus"], scores["count_140_plus"], scores["count_180"]) == (5, 4, 1, 1)
    assert scores["buckets"] == {"60_99": 1, "100_139": 3, "140_179": 0, "180": 1}
    assert ext["bull"]["outer"] == 0 and ext["bull"]["inner"] == 1
    assert ext["average_history"]["axis"]["y"] == "3-Dart-Average (Punkte)"
    assert [p["match_id"] for p in ext["average_history"]["points"]] == ["g1", "g2", "g3"]
    assert [p["won"] for p in ext["average_history"]["points"]] == [True, True, False]
    segments = {row["segment"]: row["count"] for row in ext["distribution"]["segments"]}
    assert segments["T20"] == 10 and segments["D20"] == 1 and segments["D25"] == 1 and segments["MISS"] == 1
    assert ext["distribution"]["rings"]["inner_bull"] == 1


def test_bust_counts_zero_points(client, played):
    a, _, _ = played
    x01 = stats(client, a)["modes"]["x01-v1"]["metrics"]
    assert x01["busts"] == 1
    assert x01["points"] == 301 + 301 + 6  # G3: 3 + 3


def test_empty_profile_has_clear_message(client, ids):
    ext = stats(client, ids[2])["extended"]
    assert ext["message"] == "Noch keine Spiele im Zeitraum"
    assert ext["results"]["matches"] == 0 and ext["results"]["win_rate"] is None
    assert ext["average_history"]["points"] == []


def test_period_presets(client, clock, played):
    a = played[0]  # Spiele enden bei 150 s, 350 s und 540 s nach Epoche
    clock.now = 500 + 100 * 86400
    assert stats(client, a, period="all")["totals"]["matches"] == 3
    assert stats(client, a, period="365d")["totals"]["matches"] == 3
    assert stats(client, a, period="90d")["totals"]["matches"] == 0
    assert stats(client, a, period="90d")["extended"]["message"] == "Noch keine Spiele im Zeitraum"
    for period, days in (("7d", 7), ("30d", 30)):
        clock.now = 348 + days * 86400  # Die Uhr zaehlt je Aufruf +1 -> Untergrenze 349 s: nur g2, g3
        assert stats(client, a, period=period)["totals"]["matches"] == 2, period


@pytest.mark.parametrize("query", [
    {"period": "2y"}, {"period": "30d", "from": "1970-01-01"}, {"period": "7d", "to": "1970-01-02"}, {"period": ""}, {"period": "all", "from": "x"},
])
def test_invalid_period_is_422(client, ids, query):
    for path in (f"/api/profiles/{ids[0]}/stats", f"/api/stats/compare?profiles={ids[0]},{ids[1]}",
                 f"/api/stats/h2h?a={ids[0]}&b={ids[1]}"):
        assert client.get(path, params=query).status_code == 422, path


def test_compare_side_by_side(client, played):
    a, b, c = played
    response = client.get("/api/stats/compare", params={"profiles": f"{a},{b},{c}"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert [p["name"] for p in body["profiles"]] == ["Anna", "Ben", "Cleo"]
    anna, ben, cleo = body["profiles"]
    assert anna["metrics"]["count_180"] == 1 and ben["metrics"]["count_180"] == 1
    assert anna["results"]["win_rate"] == 0.6667 and ben["results"]["wins"] == 1
    assert anna["metrics"]["highest_finish"] == 121
    # Ben: 200 + 0 + 301 = 501 Punkte in 6 + 6 + 6 = 18 Darts -> 3 * 501 / 18 = 83.5; Anna 3 * 608 / 22
    assert ben["metrics"]["average"] == 83.5 and ben["metrics"]["highest_finish"] == 121
    assert anna["metrics"]["average"] == pytest.approx(82.91, abs=0.005)
    assert cleo["totals"]["matches"] == 0 and cleo["metrics"]["average"] is None
    assert body["message"] is None
    assert {m["key"] for m in body["metrics"]} >= {"average", "win_rate", "checkout_rate"}
    assert client.get("/api/stats/compare", params={"profiles": f"{a},{b}"}).json() == \
        client.get("/api/stats/compare", params={"profiles": f"{a},{b}"}).json()


def test_compare_validation(client, ids):
    a, b, _ = ids
    bad = ["", a, f"{a},{a}", f"{a},nope"]
    for value in bad:
        assert client.get("/api/stats/compare", params={"profiles": value}).status_code == 422, value
    assert client.get("/api/stats/compare", params={"profiles": f"{a},{b}", "mode": "bad"}).status_code == 422
    assert client.get("/api/stats/compare", params={"profiles": f"{a},{UNKNOWN}"}).status_code == 404


def test_h2h_only_shared_games(client, played):
    a, b, c = played
    # Spiel gegen Cleo, abgebrochenes Spiel gegen Ben und Gastspiel zaehlen nicht.
    save(client, *_finish(duel("vs-cleo", a, c, 700, G2, second="Cleo")))
    config = MatchConfig("aborted", ("Anna", "Ben"), profiles={"Anna": a, "Ben": b}, start_score=301)
    match = Match.start(config, 800)
    accept(match, AbortMatch("abort", 810))
    save(client, config, match.events)
    body = client.get("/api/stats/h2h", params={"a": a, "b": b}).json()
    assert body["matches"] == {"total": 3, "a_wins": 2, "b_wins": 1, "other": 0}
    assert body["legs"] == {"a": 2, "b": 1} and body["x01_matches"] == 3
    assert body["statistics"]["a"]["count_180"] == 1 and body["statistics"]["b"]["count_180"] == 1
    assert body["statistics"]["a"]["highest_finish"] == 121
    assert [m["match_id"] for m in body["recent"]] == ["g3", "g2", "g1"]
    assert body["recent"][0]["winner"] == "b" and body["recent"][0]["result"]["legs"] == {"a": 0, "b": 1}
    assert body["recent"][0]["date"].startswith("1970-01-01T")
    assert body["average_history"]["axis"]["x"] == "Spiel (Datum)"
    assert len(body["average_history"]["series"]["a"]) == 3
    # Seitenwechsel spiegelt das Ergebnis.
    swapped = client.get("/api/stats/h2h", params={"a": b, "b": a}).json()
    assert swapped["matches"]["a_wins"] == 1 and swapped["matches"]["b_wins"] == 2
    limited = client.get("/api/stats/h2h", params={"a": a, "b": b, "limit": 1}).json()
    assert [m["match_id"] for m in limited["recent"]] == ["g3"]


def test_h2h_empty_and_validation(client, ids):
    a, b, c = ids
    body = client.get("/api/stats/h2h", params={"a": a, "b": b}).json()
    assert body["matches"]["total"] == 0 and body["message"] == "Noch keine gemeinsamen Spiele im Zeitraum"
    assert body["recent"] == []
    for query in ({"a": a, "b": a}, {"a": a, "b": "x"}, {"a": a, "b": b, "limit": 0}, {"a": a}):
        assert client.get("/api/stats/h2h", params=query).status_code == 422, query
    assert client.get("/api/stats/h2h", params={"a": a, "b": UNKNOWN}).status_code == 404


def test_h2h_teams_same_team_is_no_encounter(client, ids):
    a, b, c = ids
    teams = [{"name": "Rot", "players": ["Anna", "Ben"]}, {"name": "Blau", "players": ["Cleo", "Dora"]}]
    config = MatchConfig("team", ("Anna", "Ben", "Cleo", "Dora"), start_score=301, teams=teams,
                         profiles={"Anna": a, "Ben": b, "Cleo": c, "Dora": None})
    match = Match.start(config, 100)
    for index, segments in enumerate([("T20", "T20", "S1"), ("MISS", "MISS", "MISS"), ("T20", "T20", "S20"),
                                      ("MISS", "MISS", "MISS"), ("D20",)]):
        booked_visit(match, 100 + 10 * (index + 1), segments)
    config, events = _finish((config, match))
    save(client, config, events)
    assert client.get("/api/stats/h2h", params={"a": a, "b": b}).json()["matches"]["total"] == 0
    versus = client.get("/api/stats/h2h", params={"a": a, "b": c}).json()
    assert versus["matches"] == {"total": 1, "a_wins": 1, "b_wins": 0, "other": 0}
    assert versus["recent"][0]["players"] == {"a": "Anna", "b": "Cleo"}


def test_compare_and_head_to_head_filter_x01_handicap(client, played):
    a, b, _ = played
    save(client, *_finish(duel("handicap", a, b, 800, [("D1",)], start_scores=[2, 301])))
    compare = client.get("/api/stats/compare", params={"profiles": f"{a},{b}"}).json()
    assert [row["results"]["matches"] for row in compare["profiles"]] == [3, 3]
    h2h = client.get("/api/stats/h2h", params={"a": a, "b": b}).json()
    assert [row["match_id"] for row in h2h["recent"]] == ["g3", "g2", "g1"]


def test_ghost_and_bot_matches_flagged(client, ids):
    a, _, _ = ids
    config = MatchConfig("bot", ("Anna", "Bot"), profiles={"Anna": a, "Bot": None}, start_score=301,
                         bots={"Bot": {"level": 60, "seed": 1}})
    match = Match.start(config, 100)
    for index, segments in enumerate([("T20", "T20", "S1"), ("MISS", "MISS", "MISS"), ("T20", "T20", "MISS"),
                                      ("MISS", "MISS", "MISS"), ("S20", "D20")]):
        booked_visit(match, 100 + 10 * (index + 1), segments)
    save(client, config, match.events)
    ext = stats(client, a)["extended"]
    assert ext["matches_vs_bots"] == 1 and ext["results"]["matches"] == 1


def test_corrections_are_used_and_unfinished_ignored(client, ids):
    a, b, _ = ids
    # Anna: S10 -> S11 korrigiert (11), dann 60 + 100 ... Ben nur Fehlwuerfe; Anna beendet mit 301 in 3 Aufnahmen.
    config = MatchConfig("corr", ("Anna", "Ben"), profiles={"Anna": a, "Ben": b}, start_score=301)
    match = Match.start(config, 100)
    booked_visit(match, 110, ("S10", "MISS", "MISS"), correction="S11")   # 11 -> 290
    booked_visit(match, 120, ("MISS", "MISS", "MISS"))
    booked_visit(match, 130, ("T20", "T20", "T20"))                       # 180 -> 110
    booked_visit(match, 140, ("MISS", "MISS", "MISS"))
    booked_visit(match, 150, ("T20", "S10", "D20"))                       # 60 + 10 + 40 = 110 -> Ende
    save(client, *_finish((config, match)))
    unfinished = MatchConfig("open", ("Anna", "Ben"), profiles={"Anna": a, "Ben": b}, start_score=301)
    open_match = Match.start(unfinished, 200)
    booked_visit(open_match, 210, ("T20", "T20", "T20"))
    save(client, unfinished, open_match.events)
    aborted = MatchConfig("abort", ("Anna", "Ben"), profiles={"Anna": a, "Ben": b}, start_score=301)
    aborted_match = Match.start(aborted, 300)
    accept(aborted_match, AbortMatch("abort", 310))
    save(client, aborted, aborted_match.events)
    ext = stats(client, a)["extended"]
    assert ext["results"]["matches"] == 1
    segments = {row["segment"]: row["count"] for row in ext["distribution"]["segments"]}
    assert "S10" in segments and segments["S11"] == 1 and segments["S10"] == 1  # S10 nur im Finish
    assert ext["visit_scores"]["count_180"] == 1
    assert stats(client, a)["modes"]["x01-v1"]["metrics"]["points"] == 301
