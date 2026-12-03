"""X01-Spielstärke und Handicap aus dem aktuellen Ereignisstand."""

from time import perf_counter

import pytest

from localdarts.game import Match, MatchConfig
from localdarts.game.commands import AbortMatch, CorrectDart
from localdarts.game.dart import parse_segment
from localdarts.game.elo import RatedMatch, rate_matches
from localdarts.server.elo import X01History
from test_profile_statistics import accept, booked_visit, save, stats
from test_server_support import SAME, client, clock  # noqa: F401


def fixture_profiles(client, names):
    return {name: client.post("/api/profiles", headers=SAME, json={"name": name}).json()["profile_id"] for name in names}


def duel(client, names, match_id, *, at=100, **options):
    config = MatchConfig(match_id, tuple(names), profiles=names, start_score=40, **options)
    match = Match.start(config, at)
    booked_visit(match, at + 10, ("S5", "MISS", "MISS"))
    booked_visit(match, at + 20, ("D20",))
    save(client, config, match.events)
    return match


def test_duel_known_result_and_k_factor():
    matches = [RatedMatch(str(i), i, ((1, ("a",)), (2, ("b",)))) for i in range(11)]
    ratings = rate_matches(reversed(matches))
    assert ratings["a"].history[0][1] == 1020
    expected = 1 / (1 + 10 ** ((ratings["b"].history[9][1] - ratings["a"].history[9][1]) / 400))
    assert ratings["a"].value - ratings["a"].history[9][1] == pytest.approx(32 * (1 - expected))
    assert len(ratings["a"].history) == 11


def test_multiplayer_ties_and_team_distribution_use_pre_match_ratings():
    match = RatedMatch("a", 1, ((1, ("a", "b")), (2, ("c",)), (2, ("d",)), (4, ("e",))))
    ratings = rate_matches([match])
    assert {pid: rating.value for pid, rating in ratings.items()} == pytest.approx({
        "a": 1010, "b": 1010, "c": 1000, "d": 1000, "e": 980,
    })


def test_same_end_time_uses_match_id_as_tiebreaker():
    first = RatedMatch("a", 1, ((1, ("a",)), (2, ("b",))))
    second = RatedMatch("b", 1, ((2, ("a",)), (1, ("b",))))
    assert rate_matches([second, first])["a"].value == pytest.approx(997.7075346495)


def test_profile_comparison_and_automatic_correction(client):
    names = fixture_profiles(client, ("Anna", "Ben"))
    a, b = names.values()
    match = duel(client, names, "first")
    duel(client, names, "second", at=200)
    assert stats(client, a)["elo"]["value"] < 980
    assert stats(client, b, period="7d")["elo"]["matches"] == 2
    comparison = client.get("/api/stats/compare", params={"profiles": f"{a},{b}"}).json()
    direct = client.get("/api/stats/h2h", params={"a": a, "b": b}).json()
    assert [p["elo"]["value"] for p in comparison["profiles"]] == [direct[s]["elo"]["value"] for s in ("a", "b")]

    state = match.state()
    outcome = match.handle(CorrectDart("after-end", 300, state.darts[-1].dart_id, parse_segment("MISS"), state.revision))
    assert outcome.status == "ACCEPTED"
    client.app.state.matches.store.append("first", outcome.events, match_status=match.status())
    assert stats(client, a)["elo"]["value"] == 980
    assert stats(client, b)["elo"]["points"] == [{"date": "1970-01-01T00:03:40Z", "value": 1020}]


def test_exclusions_include_test_mode_even_after_switching_it_off(client):
    names = fixture_profiles(client, ("Anna", "Ben"))
    a = names["Anna"]
    duel(client, {"Anna": a, "Gast": None}, "guest")
    duel(client, {"Anna": a, "Bot": None}, "bot", bots={"Bot": {"level": 20, "seed": 1}})
    duel(client, {"Anna": a, "Ghost": None}, "ghost", bots={"Ghost": {
        "profile_id": names["Ben"], "limit": 1, "legs": [{"match_id": "source", "leg": 1, "visits": [["D20"]]}],
    }})
    for mode in ("open", "aborted", "count-up"):
        config = MatchConfig(mode, tuple(names), profiles=names, **(
            {"rules_version": "count-up-v1", "rounds": 1} if mode == "count-up" else {}))
        match = Match.start(config, 400)
        if mode == "aborted":
            accept(match, AbortMatch("abort", 410))
        if mode == "count-up":
            booked_visit(match, 410, ("T20", "T20", "T20"))
            booked_visit(match, 420, ("S1", "S1", "S1"))
        save(client, config, match.events)
    duel(client, names, "test")
    assert stats(client, a)["elo"]["matches"] == 1
    store = client.app.state.matches.store
    for enabled in (True, False):
        store.add_annotation("test", annotation_id=str(enabled), kind="session_meta", key="", at=500,
                             data={"confirmation_mode": enabled})
    assert stats(client, a)["elo"] == {"value": 1000, "matches": 0, "provisional": True, "points": []}


def test_x01_team_placement_is_distributed_to_members(client):
    names = fixture_profiles(client, ("Anna", "Ben", "Clara", "David"))
    config = MatchConfig("teams", tuple(names), profiles=names, start_score=40, legs_to_win_set=2, teams=[
        {"name": "Rot", "players": ["Anna", "Clara"]}, {"name": "Blau", "players": ["Ben", "David"]},
    ])
    match = Match.start(config, 100)
    booked_visit(match, 110, ("D20",))
    booked_visit(match, 120, ("MISS", "MISS", "MISS"))
    booked_visit(match, 130, ("D20",))
    save(client, config, match.events)
    assert {name: stats(client, pid)["elo"]["value"] for name, pid in names.items()} == {
        "Anna": 1010, "Clara": 1010, "Ben": 990, "David": 990,
    }


def test_x01_placement_uses_remaining_share_when_legs_are_tied(client):
    names = fixture_profiles(client, ("Anna", "Ben", "Clara", "David"))
    config = MatchConfig("multi", tuple(names), profiles=names, start_score=40)
    match = Match.start(config, 200)
    booked_visit(match, 210, ("S5",))
    booked_visit(match, 220, ("S20",))
    booked_visit(match, 230, ("D20",))
    save(client, config, match.events)
    ratings = [stats(client, pid)["elo"]["value"] for pid in names.values()]
    assert ratings[2] > ratings[1] > ratings[0] > ratings[3]


def test_handicap_inputs_require_five_recent_games_with_darts(client):
    names = fixture_profiles(client, ("Anna", "Ben", "Clara"))
    ids = ",".join(names.values())
    for i in range(4):
        duel(client, {name: names[name] for name in ("Anna", "Ben")}, str(i), at=100 + i * 100)
    assert client.get("/api/stats/handicap-averages", params={"profiles": ids}).json() == {}
    duel(client, {name: names[name] for name in ("Anna", "Ben")}, "5", at=600)
    assert client.get("/api/stats/handicap-averages", params={"profiles": ids}).json() == {
        names["Anna"]: 5, names["Ben"]: 120,
    }


def test_handicap_uses_the_latest_ten_games_weighted_by_darts(client):
    names = fixture_profiles(client, ("Anna", "Ben"))
    duel(client, names, "old", at=100)
    for i in range(10):
        config = MatchConfig(f"recent{i}", tuple(names), profiles=names, start_score=40)
        match = Match.start(config, 200 + i * 100)
        booked_visit(match, 210 + i * 100, ("S20", "MISS") if i < 9 else ("S20",))
        booked_visit(match, 220 + i * 100, ("D20",))
        save(client, config, match.events)
    averages = client.get("/api/stats/handicap-averages", params={"profiles": ",".join(names.values())}).json()
    assert averages == pytest.approx({names["Anna"]: 3 * 200 / 19, names["Ben"]: 120})


def test_1000_matches_with_16_profiles_from_saved_events(client):
    names = fixture_profiles(client, [f"Spieler {i}" for i in range(16)])
    for i in range(1000):
        config = MatchConfig(f"m{i:04}", tuple(names), profiles=names, start_score=40)
        match = Match.start(config, i * 100)
        booked_visit(match, i * 100 + 10, ("D20",))
        save(client, config, match.events)
    history = X01History(client.app.state.matches.store)
    started = perf_counter()
    result = history.ratings(names.values())
    elapsed = perf_counter() - started
    assert len(result) == 16 and {rating["matches"] for rating in result.values()} == {1000}
    print(f"16 Profile × 1000 Partien (kalt, gespeichert): {elapsed:.3f} s")
    assert elapsed < 1.8
