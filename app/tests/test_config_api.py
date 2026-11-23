"""F3.8c: Spielkonfiguration für die Regelhilfe vom Server (E-75)."""

from test_server_support import clock, client, command, dart, make_app, make_client, new_match, ok  # noqa: F401

CFG = {"start_score": 301, "in_rule": "DOUBLE", "out_rule": "MASTER", "legs_to_win_set": 3, "sets_to_win_match": 2}


def test_config_of_running_match(client):
    mid = new_match(client, **CFG)["match_id"]
    ok(dart(client, mid, "T20"))
    r = client.get(f"/api/matches/{mid}/config")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/json")
    assert r.headers["cache-control"] == "no-store"
    data = r.json()
    assert data["match_id"] == mid and data["players"] == ["Anna", "Ben"]
    assert {k: data[k] for k in CFG} == CFG


def test_config_of_finished_match_is_start_config(client):
    mid = new_match(client, **CFG)["match_id"]
    ok(command(client, mid, "abort"))
    data = client.get(f"/api/matches/{mid}/config").json()
    assert {k: data[k] for k in CFG} == CFG


def test_config_unknown_match_is_404(client):
    assert client.get("/api/matches/nope/config").status_code == 404


def test_config_identical_after_restart(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as first:
        mid = new_match(first, **CFG)["match_id"]
        ok(dart(first, mid, "T20"))
        before = first.get(f"/api/matches/{mid}/config").json()
    with make_client(make_app(tmp_path, clock)) as second:
        again = second.get(f"/api/matches/{mid}/config")
        assert again.status_code == 200 and again.json() == before and before["start_score"] == 301


def test_config_does_not_change_state(client):
    mid = new_match(client, **CFG)["match_id"]
    state = client.get(f"/api/matches/{mid}").json()
    client.get(f"/api/matches/{mid}/config")
    assert client.get(f"/api/matches/{mid}").json() == state
