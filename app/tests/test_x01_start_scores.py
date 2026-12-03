import pytest

from helpers import GameDriver, driver
from localdarts.game import Match, MatchConfig
from localdarts.game.config import InRule, OutRule
from localdarts.storage.ghosts import select_legs
from test_ghost_bots import FAST, booked_visit, client, clock, config_for, pid, post_ghost, source  # noqa: F401
from test_server_support import SAME


@pytest.mark.parametrize(("value", "status"), [
    (1, 422), (2, 201), (100001, 201), (100002, 422), (2.5, 422), (2.0, 422), ("2", 422), (True, 422),
])
def test_server_start_score(client, value, status):
    response = client.post("/api/matches", headers=SAME, json={"players": ["A"], "start_score": value})
    assert response.status_code == status, response.text
    if status == 201:
        assert response.json()["scores"] == {"A": value}


@pytest.mark.parametrize("values", [[], [501], [501, 301, 501], [501, 1], [501, 100002], [501, 301.5],
                                    [501, True], {"B": 301}, None])
def test_server_rejects_invalid_handicap(client, values):
    response = client.post("/api/matches", headers=SAME, json={"players": ["A", "B"], "start_scores": values})
    assert response.status_code == 422, response.text
    assert client.get("/api/matches").json()["matches"] == []


@pytest.mark.parametrize(("segment", "wins"), [("S1", False), ("S2", False), ("D1", True)])
def test_double_out_from_two(segment, wins):
    game = driver(start_score=2)
    assert game.view.checkout_hint == ("D1",)
    dart = game.play(segment)
    assert dart.checkout is wins and dart.bust is not wins
    game.advance()
    assert game.view.winner == ("A" if wins else None)


def test_handicap_501_301_and_persisted_restore(client):
    response = client.post("/api/matches", headers=SAME, json={
        "lineup": [{"slot": 4, "guest_name": "B"}, {"slot": 2, "guest_name": "A"}],
        "start_scores": [501, 301],
    })
    assert response.status_code == 201, response.text
    assert response.json()["scores"] == {"A": 501, "B": 301}
    mid = response.json()["match_id"]
    store = client.app.state.matches.store
    assert config_for(client, mid)["start_scores"] == [501, 301]
    assert store.load_match(mid).state().scores == {"A": 501, "B": 301}

    game = GameDriver(MatchConfig("m", ("A", "B"), start_scores=[501, 301]))
    for index, visit in enumerate([(), FAST[0], (), FAST[1]], 1):
        booked_visit(game.match, 10 * index, visit)
    assert game.view.winner == "B"
    assert game.view.scores == {"A": 501, "B": 0}
    assert Match.replay(game.match.events).state() == game.view


def test_team_handicap_bust_and_resets_at_legs_and_sets():
    game = GameDriver(MatchConfig("teams", ("A1", "B1", "A2", "B2"), teams=[
        {"name": "A", "players": ["A1", "A2"]}, {"name": "B", "players": ["B1", "B2"]},
    ], start_scores=[40, 2], legs_to_win_set=2, sets_to_win_match=2))
    assert not game.play("S2").bust
    game.advance()
    assert game.play("S2").bust
    assert game.view.scores == {"A": 38, "B": 2}
    game.advance()
    assert game.view.current_player == "A2"
    assert game.view.checkout_hint == ("D19",)
    game.play("D19")
    game.advance()
    assert game.view.legs == {"A": 1, "B": 0}
    assert game.view.scores == {"A": 40, "B": 2}
    for _ in range(10):
        if game.view.winner:
            break
        player = game.view.current_player
        game.play("D20" if player.startswith("A") else "MISS")
        game.advance()
        if game.view.winner is None:
            assert game.view.scores == {"A": 40, "B": 2}
    assert game.view.sets == {"A": 2, "B": 0}
    assert Match.replay(game.match.events).state() == game.view


@pytest.mark.parametrize("start", [301, 501, 701])
def test_old_event_shape_and_replay(start):
    game = driver(start_score=start)
    game.play("T20")
    game.advance()
    replayed = Match.replay(game.match.events)
    assert "start_scores" not in replayed.events[0].data
    assert replayed.state() == game.view
    assert replayed.state().scores == {"A": start - 60}


def test_ghost_matches_effective_source_and_target_start(client, pid):
    store = client.app.state.matches.store
    source(store, "same-default", pid, [FAST])
    source(store, "same-effective", pid, [FAST], start_scores=[301])
    source(store, "different-effective", pid, [[("D1",)]], start_scores=[2])
    store.load_unfinished_matches()
    with store.read_snapshot() as reader:
        legs = select_legs(reader, pid, {"start_score": 301, "in_rule": InRule.STRAIGHT, "out_rule": OutRule.DOUBLE}, 5)
        assert {leg["match_id"] for leg in legs} == {"same-default", "same-effective"}
    assert post_ghost(client, pid, start_score=501, start_scores=[2]).status_code == 201
    ghost = next(iter(config_for(client)["bots"].values()))
    assert [leg["match_id"] for leg in ghost["legs"]] == ["different-effective"]


def test_profile_aggregates_filter_unlike_start_conditions(client, pid):
    store = client.app.state.matches.store
    source(store, "standard", pid, [FAST])
    source(store, "custom", pid, [[("D1",)]], start_scores=[2])
    stats = client.get(f"/api/profiles/{pid}/stats").json()
    assert stats["extended"]["results"]["matches"] == 1
    assert stats["extended"]["distribution"]["darts"] == 6
    assert client.get("/api/matches/custom/stats").json()["match"]["Anna"]["darts"] == 1


def test_tournament_start_values_follow_participants_after_seeding(client):
    names = {"A": 2, "B": 301, "C": 701, "D": 100001}
    response = client.post("/api/tournaments", headers=SAME, json={
        "participants": [{"guest_name": name, "start_score": score} for name, score in names.items()],
        "seeding": "random", "seed": 7,
    })
    assert response.status_code == 201, response.text
    tournament = response.json()
    response = client.post(f"/api/tournaments/{tournament['tournament_id']}/start", headers=SAME,
                           json={"pair_id": tournament["next_pairing_id"]})
    assert response.status_code == 201, response.text
    scores = response.json()["scores"]
    assert len(scores) == 2
    assert scores == {name: names[name] for name in scores}


@pytest.mark.parametrize(("in_rule", "out_rule", "status"), [
    ("DOUBLE", "DOUBLE", 422), ("DOUBLE", "MASTER", 422), ("MASTER", "DOUBLE", 422),
    ("MASTER", "MASTER", 201), ("STRAIGHT", "DOUBLE", 201), ("DOUBLE", "STRAIGHT", 201),
])
@pytest.mark.parametrize("body", [{"players": ["A"], "start_score": 3},
                                  {"players": ["A", "B"], "start_score": 501, "start_scores": [501, 3]}])
def test_server_rejects_unfinishable_start_three(client, in_rule, out_rule, status, body):
    """Startwert 3 ist mit Double/Master-In und Double/Master-Out nie beendbar (außer Master/Master: T1)."""
    response = client.post("/api/matches", headers=SAME, json=body | {"in_rule": in_rule, "out_rule": out_rule})
    assert response.status_code == status, response.text
