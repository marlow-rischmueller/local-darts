import pytest

from test_ghost_bots import FAST, config_for, pid, post_ghost, source  # noqa: F401
from test_profiles import finish
from test_rematch import rematch
from test_server_support import SAME, client, clock, new_match  # noqa: F401


@pytest.mark.parametrize("lineup", [False, True])
def test_api_keeps_rules_in_player_order_and_stores_them(client, lineup):
    places = {"lineup": [{"slot": 4, "guest_name": "B"}, {"slot": 2, "guest_name": "A"}]} if lineup else {
        "players": ["A", "B"],
    }
    response = client.post("/api/matches", headers=SAME, json={
        **places, "start_scores": [5, 3], "in_rules": ["STRAIGHT", "MASTER"], "out_rules": ["DOUBLE", "MASTER"],
    })
    assert response.status_code == 201, response.text
    state = response.json()
    mid = state["match_id"]
    assert state["scores"] == {"A": 5, "B": 3}
    config = config_for(client, mid)
    assert config["players"] == ["A", "B"]
    assert config["in_rules"] == ["STRAIGHT", "MASTER"]
    assert config["out_rules"] == ["DOUBLE", "MASTER"]
    finish(client, mid, [(), ("T1",)])
    restored = client.app.state.matches.store.load_match(mid)
    assert restored.state().winner == "B"
    assert restored.events[0].to_dict()["data"] == config


@pytest.mark.parametrize("field", ["in_rules", "out_rules"])
@pytest.mark.parametrize("value", [None, ["STRAIGHT"], ["DOUBLE", "single"], ["MASTER", None]])
def test_api_rejects_bad_lists_without_creating_match(client, field, value):
    response = client.post("/api/matches", headers=SAME, json={"players": ["A", "B"], field: value})
    assert response.status_code == 422, response.text
    assert client.get("/api/matches").json()["matches"] == []


def test_ghost_slot_uses_global_rules_when_human_has_override(client, pid):
    store = client.app.state.matches.store
    source(store, "compatible", pid, [FAST])
    source(store, "single-out-source", pid, [[("T20", "T20", "T20"), ("T20", "T20", "S1")]],
           out_rules=["STRAIGHT"])
    response = post_ghost(client, pid, lineup=[
        {"slot": 1, "guest_name": "Ben"}, {"slot": 2, "ghost_profile_id": pid},
    ], out_rules=["STRAIGHT", "DOUBLE"])
    assert response.status_code == 201, response.text
    config = config_for(client)
    ghost = next(iter(config["bots"].values()))
    assert [leg["match_id"] for leg in ghost["legs"]] == ["compatible"]
    assert config["out_rules"] == ["STRAIGHT", "DOUBLE"]


@pytest.mark.parametrize("field", ["in_rules", "out_rules"])
@pytest.mark.parametrize("team", [False, True])
def test_api_rejects_rule_override_on_ghost_including_ghost_team(client, pid, field, team):
    source(client.app.state.matches.store, "compatible", pid, [FAST])
    data = {"lineup": [{"slot": 1, "guest_name": "Ben"}, {"slot": 2, "ghost_profile_id": pid}],
            "start_score": 301, field: ["MASTER", "MASTER"]}
    if team:
        data["lineup"].append({"slot": 3, "guest_name": "Cleo"})
        data["teams"] = [{"name": "Rot", "players": [1]}, {"name": "Blau", "players": [2, 3]}]
    response = client.post("/api/matches", headers=SAME, json=data)
    assert response.status_code == 422, response.text
    assert client.get("/api/matches?unfinished=true").json()["matches"] == []


@pytest.mark.parametrize("team", [False, True])
def test_rematch_rotates_rules_with_starts(client, team):
    teams = [{"name": "Rot", "players": ["Anna"]}, {"name": "Blau", "players": ["Ben", "Cleo"]}]
    players = ["Anna", "Ben", "Cleo"] if team else ["Anna", "Ben"]
    mid = new_match(client, players=players, **({"teams": teams} if team else {}),
                    start_scores=[4, 3], in_rules=["DOUBLE", "MASTER"], out_rules=["DOUBLE", "MASTER"])["match_id"]
    finish(client, mid, [("D2",)])
    response = rematch(client, mid)
    assert response.status_code == 201, response.text
    assert response.json()["current_player"] == "Ben"
    assert response.json()["checkout_hint"] == ["T1"]
    config = config_for(client, response.json()["match_id"])
    assert config["start_scores"] == [3, 4]
    assert config["in_rules"] == ["MASTER", "DOUBLE"]
    assert config["out_rules"] == ["MASTER", "DOUBLE"]


@pytest.mark.parametrize("field", ["in_rules", "out_rules"])
def test_tournament_rejects_overrides_in_creation_and_pairing_start(client, field):
    body = {"participants": [{"guest_name": name} for name in "ABCD"]}
    values = ["DOUBLE", "STRAIGHT"]
    for fields in ({field: values}, {"rules": {field: values}},
                   {"phases": [{"kind": "knockout", "rules": {field: values}}]}):
        response = client.post("/api/tournaments", headers=SAME, json=body | fields)
        assert response.status_code == 422, response.text
    tournament = client.post("/api/tournaments", headers=SAME, json=body).json()
    response = client.post(f"/api/tournaments/{tournament['tournament_id']}/start", headers=SAME, json={
        "pair_id": tournament["next_pairing_id"], field: values,
    })
    assert response.status_code == 422, response.text
    assert client.get("/api/matches").json()["matches"] == []
