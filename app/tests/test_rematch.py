"""Revanche-Start aus der gespeicherten Partie (R1)."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from test_ghost_bots import config_for, source
from test_profiles import finish, patch, profile
from test_server_support import (  # noqa: F401
    SAME, client, clock, command, make_app, make_client, new_match, ok,
)
from test_tournaments import FINISH_VISITS, create, start


def rematch(client, match_id):
    return client.post(f"/api/matches/{match_id}/rematch", headers=SAME, json={})


def test_rematch_preserves_config_and_rotates_players_with_handicap_and_best_of(client):
    anna = profile(client, "Anna")["profile_id"]
    mid = new_match(
        client, players=["Anna", "Ben", "Cleo"], profiles={"Anna": anna, "Ben": None, "Cleo": None}, start_score=301,
        start_scores=[40, 50, 60], in_rule="DOUBLE", out_rule="MASTER", sets_to_win_match=2,
    )["match_id"]
    finish(client, mid, [("D20",), (), (), ("D20",)])
    result = rematch(client, mid)
    assert result.status_code == 201, result.text
    state = result.json()
    assert state["current_player"] == "Ben"
    assert state["scores"] == {"Anna": 40, "Ben": 50, "Cleo": 60}
    assert config_for(client, state["match_id"]) == {
        **config_for(client, mid), "match_id": state["match_id"],
        "players": ["Ben", "Cleo", "Anna"], "start_scores": [50, 60, 40],
    }


def test_rematch_rotates_teams_and_keeps_members_in_order(client):
    teams = [{"name": "Rot", "players": ["Anna", "Ben"]}, {"name": "Blau", "players": ["Cleo", "Dirk"]},
             {"name": "Gruen", "players": ["Eva"]}]
    mid = new_match(client, players=["Anna", "Cleo", "Eva", "Ben", "Dirk"],
                    teams=teams, start_scores=[40, 50, 60])["match_id"]
    finish(client, mid, [("D20",)])
    result = rematch(client, mid)
    assert result.status_code == 201, result.text
    state = result.json()
    assert state["current_player"] == "Cleo"
    assert state["scores"] == {"Rot": 40, "Blau": 50, "Gruen": 60}
    assert config_for(client, state["match_id"]) == {
        **config_for(client, mid), "match_id": state["match_id"],
        "teams": teams[1:] + teams[:1], "start_scores": [50, 60, 40],
    }


def test_rematch_preserves_non_x01_mode_and_options(client):
    mid = new_match(client, rules_version="count-up-v1", rounds=1)["match_id"]
    finish(client, mid, [("T20", "T20", "T20"), ("S1", "S1", "S1")])
    result = rematch(client, mid)
    assert result.status_code == 201, result.text
    created = result.json()["match_id"]
    assert config_for(client, created) == {
        **config_for(client, mid), "match_id": created, "players": ["Ben", "Anna"],
    }


def test_rematch_preserves_bots_and_frozen_ghost(client):
    pid = profile(client, "Anna")["profile_id"]
    store = client.app.state.matches.store
    legs = [[("T20", "T20", "T20"), ("T20", "T11", "D14")]]
    source(store, "ghost-source", pid, legs, at=100)
    response = client.post("/api/matches", headers=SAME, json={
        "lineup": [{"slot": 1, "guest_name": "Ben"}, {"slot": 2, "bot_level": 40},
                   {"slot": 3, "ghost_profile_id": pid, "ghost_legs": 1}],
        "start_scores": [40, 301, 301],
    })
    assert response.status_code == 201, response.text
    mid = response.json()["match_id"]
    finish(client, mid, [("D20",)])
    source(store, "better-ghost-source", pid, legs, at=200)
    result = rematch(client, mid)
    assert result.status_code == 201, result.text
    created = result.json()
    assert config_for(client, created["match_id"]) == {
        **config_for(client, mid), "match_id": created["match_id"],
        "players": ["Bot 40", "Ghost von Anna", "Ben"], "start_scores": [301, 301, 40],
    }


@pytest.mark.parametrize("test_mode", [False, True])
def test_rematch_carries_test_mode_without_other_annotations(client, test_mode):
    mid = new_match(client, start_scores=[40, 50])["match_id"]
    if test_mode:
        response = client.post(f"/api/matches/{mid}/confirmation", headers=SAME, json={
            "type": "meta", "annotation_id": "test-mode", "confirmation_mode": True, "dart_model": "Testdarts",
        })
        assert response.status_code == 200, response.text
    finish(client, mid, [("D20",)])
    result = rematch(client, mid)
    assert result.status_code == 201, result.text
    created = result.json()["match_id"]
    confirmation = client.get(f"/api/matches/{created}/confirmation")
    assert confirmation.status_code == 200, confirmation.text
    assert confirmation.json()["meta"] == {"confirmation_mode": test_mode, "dart_model": None, "throw_mode": None}


def test_simultaneous_rematches_share_one_persistent_match(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as client:
        mid = new_match(client, start_scores=[40, 50])["match_id"]
        finish(client, mid, [("D20",)])
        barrier = Barrier(2, timeout=5)

        def tap():
            barrier.wait()
            return rematch(client, mid)

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: tap(), range(2)))
        assert sorted(r.status_code for r in responses) == [200, 201], [r.text for r in responses]
        created = responses[0].json()["match_id"]
        assert responses[1].json()["match_id"] == created
        ok(command(client, created, "abort"))
    with make_client(make_app(tmp_path, clock)) as client:
        retried = rematch(client, mid)
        assert retried.status_code == 200, retried.text
        assert retried.json()["match_id"] == created
        assert len(client.get("/api/matches").json()["matches"]) == 2


def test_rematch_blocks_running_aborted_and_tournament_matches(client):
    running = new_match(client)["match_id"]
    assert rematch(client, running).status_code == 409
    ok(command(client, running, "abort"))
    assert rematch(client, running).status_code == 409
    tournament_match = start(client, create(client))
    finish(client, tournament_match, FINISH_VISITS)
    assert rematch(client, tournament_match).status_code == 409
    assert len(client.get("/api/matches").json()["matches"]) == 2


def test_rematch_does_not_replace_a_running_match(client):
    mid = new_match(client, start_scores=[40, 50])["match_id"]
    finish(client, mid, [("D20",)])
    running = new_match(client)["match_id"]
    refused = rematch(client, mid)
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == "match_in_progress"
    assert [m["match_id"] for m in client.get("/api/matches?unfinished=true").json()["matches"]] == [running]


def test_rematch_revalidates_current_profiles(client):
    pid = profile(client, "Anna")["profile_id"]
    mid = new_match(client, profiles={"Anna": pid, "Ben": None}, start_scores=[40, 50])["match_id"]
    finish(client, mid, [("D20",)])
    assert patch(client, pid, archived=True).status_code == 200
    refused = rematch(client, mid)
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == "profile_unavailable"
    assert len(client.get("/api/matches").json()["matches"]) == 1
