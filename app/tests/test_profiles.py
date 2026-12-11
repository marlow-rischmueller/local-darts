"""F3.2a: Profile, Ereigniszuordnung, Schnellstart und Statistik über die HTTP-API."""
from __future__ import annotations

import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from uuid import UUID, uuid4

import pytest

from test_server_support import (  # noqa: F401
    SAME, client, clock, command, dart, get_state, make_app, make_client, new_match, next_visit, ok,
)


def profile(client, name, **fields):
    response = client.post("/api/profiles", json={"name": name, **fields}, headers=SAME)
    assert response.status_code == 201, response.text
    row = response.json()
    assert str(UUID(row["profile_id"])) == row["profile_id"]
    return row


def patch(client, pid, **fields):
    return client.patch(f"/api/profiles/{pid}", json=fields, headers=SAME)


def delete(client, pid):
    return client.request("DELETE", f"/api/profiles/{pid}", json={}, headers=SAME)


def setup_info(client, suffix=""):
    response = client.get(f"/api/profiles{suffix}")
    assert response.status_code == 200, response.text
    return response.json()


def audit(db):
    with closing(sqlite3.connect(db)) as conn:
        return [(pid, at, kind, json.loads(old), json.loads(new)) for pid, at, kind, old, new in conn.execute(
            "SELECT profile_id, at, kind, old_json, new_json FROM profile_log ORDER BY rowid"
        )]


def test_profile_defaults_unicode_uniqueness_and_append_only_audit(client, tmp_path):
    info = setup_info(client)
    assert info["profiles"] == []
    avatars = info["avatars"]
    assert len(avatars) == len({item["key"] for item in avatars}) == 12
    assert all(item["icon"] and item["label"] for item in avatars)
    anna = profile(client, "  Straße  ")
    pid = anna["profile_id"]
    assert anna["name"] == "Straße" and anna["archived"] is False
    assert anna["avatar"] in {item["key"] for item in avatars}
    assert anna["prefs"] == {"start_score": 501, "in_rule": "STRAIGHT", "out_rule": "DOUBLE",
                             "legs_to_win_set": 1, "sets_to_win_match": 1}
    assert client.post("/api/profiles", json={"name": "STRASSE"}, headers=SAME).status_code == 409
    ben = profile(client, "Ben")
    assert patch(client, ben["profile_id"], name="strasse").status_code == 409
    changed = patch(client, pid, name="Straße 🎯", avatar=avatars[-1]["key"], prefs={"start_score": 701})
    assert changed.status_code == 200, changed.text
    new = changed.json()
    assert new["name"] == "Straße 🎯" and new["avatar"] == avatars[-1]["key"]
    assert new["prefs"] == {**anna["prefs"], "start_score": 701}
    assert new["created_at"] == anna["created_at"]
    assert patch(client, pid, name=new["name"]).json() == new  # Wiederholung ohne Änderung
    assert patch(client, pid, archived=True).status_code == 200
    assert setup_info(client)["profiles"] == [ben]
    archived = {**new, "archived": True}
    assert archived in setup_info(client, "?include_archived=true")["profiles"]
    assert client.post("/api/profiles", json={"name": "Straße 🎯"}, headers=SAME).status_code == 409
    assert patch(client, pid, archived=False).json() == new
    assert delete(client, pid).status_code == 204
    assert client.delete(f"/api/profiles/{pid}", headers={**SAME, "Content-Type": "application/json"}).status_code == 404
    assert patch(client, pid, name="Weg").status_code == 404
    assert setup_info(client, "?include_archived=true")["profiles"] == [ben]

    db = tmp_path / "localdarts.db"
    rows = audit(db)
    assert [(p, k, old, latest) for p, _, k, old, latest in rows] == [
        (pid, "create", None, anna), (ben["profile_id"], "create", None, ben),
        (pid, "update", anna, new), (pid, "archive", new, archived),
        (pid, "unarchive", archived, new), (pid, "delete", new, None),
    ]
    assert [at for _, at, *_ in rows] == sorted({at for _, at, *_ in rows})
    with closing(sqlite3.connect(db)) as conn:
        for sql in ("UPDATE profile_log SET kind='x'", "DELETE FROM profile_log",
                    "INSERT OR REPLACE INTO profile_log SELECT * FROM profile_log"):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(sql)
    assert audit(db) == rows


@pytest.mark.parametrize("fields", [
    {"name": ""}, {"name": " "}, {"name": "x" * 25}, {"name": 42}, {"name": "\ud800"},
    {"avatar": "fremd"}, {"avatar": None}, {"prefs": None}, {"prefs": []},
    {"prefs": {"start_score": 1}}, {"prefs": {"start_score": "301"}},
    {"prefs": {"in_rule": "double"}}, {"prefs": {"out_rule": "fremd"}},
    {"prefs": {"legs_to_win_set": 0}}, {"prefs": {"legs_to_win_set": True}},
    {"prefs": {"sets_to_win_match": 21}}, {"prefs": {"sets_to_win_match": 2.5}},
    {"prefs": {"start_score": None}}, {"prefs": {"teams": []}}, {"profile_id": "fremd"},
])
def test_invalid_create_and_patch_do_not_change_profile_log(client, tmp_path, fields):
    row = profile(client, "Anna")
    headers = {**SAME, "Content-Type": "application/json"}
    for method, path, payload in (
        ("POST", "/api/profiles", {"name": "Ben", **fields}),
        ("PATCH", f"/api/profiles/{row['profile_id']}", fields),
    ):
        response = client.request(method, path, content=json.dumps(payload).encode("ascii"), headers=headers)
        assert response.status_code == 422
    assert setup_info(client)["profiles"] == [row]
    assert len(audit(tmp_path / "localdarts.db")) == 1


def test_concurrent_casefold_creation_has_one_winner_and_one_audit_entry(client, tmp_path):
    def create(name):
        return client.post("/api/profiles", json={"name": name}, headers=SAME).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, ["Özlem", "ÖZLEM"])) == [201, 409]
    assert len(setup_info(client)["profiles"]) == len(audit(tmp_path / "localdarts.db")) == 1


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/api/profiles", {"name": "Anna"}),
    ("PATCH", f"/api/profiles/{uuid4()}", {"archived": True}),
    ("DELETE", f"/api/profiles/{uuid4()}", {}),
])
def test_profile_writes_use_existing_security_middleware(client, method, path, body):
    for headers in ({}, {**SAME, "Origin": "http://evil.example"}, {**SAME, "Host": "evil.example"}):
        assert client.request(method, path, json=body, headers=headers).status_code == 403
    assert client.request(method, path, content=b"{}", headers=SAME).status_code == 403
    assert client.request(method, path, json={"name": "a" * 70000}, headers=SAME).status_code == 413


def test_two_profiles_guest_resume_and_rename_keep_historical_names(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as first:
        assert first.get("/api/match-setup/last").status_code == 404
        scope = first.get("/api/match-setup").json()
        assert scope["last_config"] is None
        anna = profile(first, "Anna")["profile_id"]
        ben = profile(first, "Ben")["profile_id"]
        players = ["Anna", "Gast", "Ben"]
        assignment = {"Anna": anna, "Gast": None, "Ben": ben}
        state = new_match(first, players=players, profiles=assignment, match_id="runde-z", start_score=701)
        assert state["profiles"] == assignment
        mid = state["match_id"]
        state = ok(dart(first, mid, "T20"))
        report = first.get(f"/api/matches/{mid}/report").json()
        assert report["events"][0]["type"] == "MATCH_STARTED"
        assert report["events"][0]["data"]["profiles"] == assignment
        config = first.get(f"/api/matches/{mid}/config").json()
        assert config["players"] == players and config["profiles"] == assignment
        assert first.get("/api/match-setup/last").json() == config
        assert first.get("/api/match-setup").json() == {**scope, "last_config": config}

    with make_client(make_app(tmp_path, clock)) as second:
        assert second.get("/api/match-setup/last").status_code == 404
        restarted = second.get("/api/match-setup").json()
        assert restarted["server_start_id"] != scope["server_start_id"]
        assert restarted["last_config"] is None
        assert get_state(second, mid) == state
        resumed = ok(second.post(f"/api/matches/{mid}/resume", json={}, headers=SAME))
        assert resumed["mode"] == "RECOVERY_PRUEFUNG"
        for key in ("current_player", "scores", "darts", "legs", "sets"):
            assert resumed[key] == state[key]
        assert second.get("/api/match-setup/last").status_code == 404
        assert patch(second, anna, name="Annika").status_code == 200
        assert second.get(f"/api/matches/{mid}/config").json() == config
        assert second.get(f"/api/matches/{mid}/report").json()["events"][0] == report["events"][0]
        assert delete(second, anna).status_code == 409
        assert patch(second, ben, archived=True).status_code == 200
        assert [p["profile_id"] for p in setup_info(second)["profiles"]] == [anna]
        assert second.get(f"/api/profiles/{ben}/stats").json()["matches"] == 0
        assert delete(second, ben).status_code == 409
        newer = new_match(second, players=["Gast"], match_id="last-config", replace_match_ids=[mid])
        assert second.get("/api/matches/last-config").json() == newer
        latest = second.get("/api/match-setup/last").json()
        assert latest["match_id"] == newer["match_id"] and latest["profiles"] == {"Gast": None}


def test_match_creation_rejects_wrong_associations_without_persisting(client):
    pid = profile(client, "Anna")["profile_id"]
    for players, assignment, code in (
        (["Anna", "Ben"], {"Anna": pid}, 422),
        (["Anna"], {"Anna": pid, "Ben": None}, 422),
        (["Anna", "Ben"], {"Anna": pid, "Ben": pid}, 422),
        (["Anna"], {"Anna": "falsch"}, 422),
        (["Anna"], {"Anna": str(uuid4())}, 409),
        (["Ben"], {"Ben": pid}, 409),
    ):
        response = client.post("/api/matches", json={"players": players, "profiles": assignment}, headers=SAME)
        assert response.status_code == code, response.text
    assert patch(client, pid, archived=True).status_code == 200
    assert client.post("/api/matches", json={"players": ["Anna"], "profiles": {"Anna": pid}},
                       headers=SAME).status_code == 409
    assert client.get("/api/matches").json()["matches"] == []
    assert delete(client, pid).status_code == 204


def test_concurrent_match_creation_and_deletion_cannot_leave_dangling_id(client):
    pid = profile(client, "Anna")["profile_id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        start = pool.submit(client.post, "/api/matches", json={"players": ["Anna"], "profiles": {"Anna": pid}},
                            headers=SAME)
        remove = pool.submit(delete, client, pid)
        result = (start.result().status_code, remove.result().status_code)
    assert result in {(201, 409), (409, 204)}
    assert bool(setup_info(client)["profiles"]) == bool(client.get("/api/matches").json()["matches"])


def post_lineup(client, lineup, **options):
    return client.post("/api/matches", json={"lineup": lineup, **options}, headers=SAME)


def test_lineup_resolves_latest_profile_name_and_preferences_in_slot_order(client):
    ana = profile(client, "Anna", prefs={"start_score": 301})
    ben = profile(client, "Ben", prefs={"start_score": 501})
    assert patch(client, ben["profile_id"], name="Benny", prefs={"start_score": 701}).status_code == 200
    started = post_lineup(client, [
        {"slot": 4, "profile_id": ana["profile_id"]},
        {"slot": 1, "guest_name": " Gast "},
        {"slot": 3, "profile_id": ben["profile_id"]},
    ], use_profile_prefs=True)
    assert started.status_code == 201, started.text
    config = client.get(f"/api/matches/{started.json()['match_id']}/config").json()
    assert config["players"] == ["Gast", "Benny", "Anna"]
    assert config["profiles"] == {"Gast": None, "Benny": ben["profile_id"], "Anna": ana["profile_id"]}
    assert config["start_score"] == 701


@pytest.mark.parametrize("mutation", ["archived", "missing"])
def test_stale_lineup_returns_409_for_exact_slot_without_creating_guest_game(client, mutation):
    pid = profile(client, "Anna")["profile_id"]
    if mutation == "archived":
        assert patch(client, pid, archived=True).status_code == 200
    else:
        assert delete(client, pid).status_code == 204
    stale = [{"slot": 1, "guest_name": "Gast"}, {"slot": 4, "profile_id": pid}]
    for preferred in (False, True):
        reply = post_lineup(client, stale, use_profile_prefs=preferred)
        assert reply.status_code == 409, reply.text
        assert reply.json() == {"detail": "profile_unavailable", "slot": 4, "reason": mutation}
        assert client.get("/api/matches").json()["matches"] == []


@pytest.mark.parametrize("lineup,options", [
    ([], {}),
    ([{"slot": 0, "guest_name": "Gast"}], {}),
    ([{"slot": 1, "guest_name": "A"}, {"slot": 1, "guest_name": "B"}], {}),
    ([{"slot": 1, "guest_name": "Gast", "profile_id": str(uuid4())}], {}),
    ([{"slot": 1, "profile_id": "keine UUID"}], {}),
    ([{"slot": 1, "guest_name": "Gast"}], {"players": ["Gast"]}),
    ([{"slot": 1, "guest_name": "Gast"}], {"use_profile_prefs": True}),
])
def test_invalid_lineup_is_rejected_without_fallback(client, lineup, options):
    assert post_lineup(client, lineup, **options).status_code == 422
    assert client.get("/api/matches").json()["matches"] == []


@pytest.mark.parametrize("body", [
    {"lineup": [{"slot": 1, "guest_name": "Anna"}, {"slot": 2, "guest_name": "   "}]},
    {"lineup": [{"slot": 1, "guest_name": "Anna "}, {"slot": 2, "guest_name": "Anna"}]},
    {"players": ["Anna", "   "]},
    {"players": ["Anna ", "Anna"]},
])
def test_empty_or_duplicate_guest_after_trim_is_rejected_by_server(client, body):
    result = client.post("/api/matches", json=body, headers=SAME)
    assert result.status_code == 422, result.text
    assert client.get("/api/matches").json()["matches"] == []


def test_trimmed_guest_cannot_duplicate_profile_name(client):
    pid = profile(client, "Anna")["profile_id"]
    result = post_lineup(client, [{"slot": 1, "profile_id": pid}, {"slot": 2, "guest_name": "Anna "}])
    assert result.status_code == 422 and result.json()["detail"] == "duplicate_players"
    assert client.get("/api/matches").json()["matches"] == []


@pytest.mark.parametrize("body", [
    {"lineup": [{"slot": 1, "guest_name": "\ufeff Anna "}, {"slot": 2, "guest_name": "anna"}]},
    {"players": ["\ufeff Anna ", "anna"], "profiles": {"\ufeff Anna ": None, "anna": None}},
])
def test_guest_trim_matches_browser_and_keeps_case_significant(client, body):
    result = client.post("/api/matches", json=body, headers=SAME)
    assert result.status_code == 201, result.text
    config = client.get(f"/api/matches/{result.json()['match_id']}/config").json()
    assert config["players"] == ["Anna", "anna"]
    assert config["profiles"] == {"Anna": None, "anna": None}


@pytest.mark.parametrize("name", ["", "   "])
def test_empty_guest_names_report_the_submitted_slot(client, name):
    reply = post_lineup(client, [{"slot": 1, "guest_name": "Anna"}, {"slot": 4, "guest_name": name}])
    assert reply.status_code == 422
    assert reply.json() == {"detail": "empty_guest_name", "slot": 4}
    legacy = client.post("/api/matches", json={"players": ["Anna", name, "Ben"]}, headers=SAME)
    assert legacy.status_code == 422
    assert legacy.json() == {"detail": "empty_guest_name", "slot": 2}
    assert client.get("/api/matches").json()["matches"] == []


@pytest.mark.parametrize("at", ["gestern", float("inf"), True])
def test_profile_writers_reject_invalid_times_without_replacing_valid_history(client, tmp_path, at):
    store = client.app.state.matches.store
    valid = profile(client, "Anna")
    with pytest.raises(ValueError, match="created_at"):
        store.create_profile({"name": "Ben", "avatar": "star", "prefs": {}}, at)
    with pytest.raises(ValueError, match="at"):
        store.update_profile(valid["profile_id"], {"avatar": "star"}, at)
    with pytest.raises(ValueError, match="at"):
        store.delete_profile(valid["profile_id"], at)
    assert setup_info(client)["profiles"] == [valid]
    assert len(audit(tmp_path / "localdarts.db")) == 1


def test_profile_writer_rejects_id_outside_api_uuid_format(client, tmp_path, monkeypatch):
    from localdarts.storage import profiles as profile_storage

    monkeypatch.setattr(profile_storage, "uuid4", lambda: "anna")
    store = client.app.state.matches.store
    with pytest.raises(ValueError, match="profile_id"):
        store.create_profile({"name": "Anna", "avatar": "star", "prefs": {}}, 1000.0)
    assert setup_info(client)["profiles"] == []
    assert audit(tmp_path / "localdarts.db") == []


@pytest.mark.parametrize("mutation", ["archive", "delete"])
@pytest.mark.parametrize("first_operation", ["start", "mutation"])
def test_lineup_start_and_profile_mutation_are_atomic(client, monkeypatch, mutation, first_operation):
    from test_storage_store import ConnProxy

    pid = profile(client, "Anna")["profile_id"]
    store = client.app.state.matches.store
    mutation_sql = "UPDATE profiles" if mutation == "archive" else "DELETE FROM profiles"
    first_sql = "INSERT INTO matches" if first_operation == "start" else mutation_sql
    at_write, attempted, release = (threading.Event() for _ in range(3))

    def hook(kind, sql, _):
        if kind == "execute" and sql.startswith(first_sql):
            at_write.set()
            assert release.wait(5)

    def start():
        return post_lineup(client, [{"slot": 1, "guest_name": "Gast"}, {"slot": 3, "profile_id": pid}])

    def change():
        return patch(client, pid, archived=True) if mutation == "archive" else delete(client, pid)

    first, second = (start, change) if first_operation == "start" else (change, start)
    second_entry = ({"archive": "update_profile", "delete": "delete_profile"}[mutation]
                    if first_operation == "start" else "match_id_ignoring_case")
    original = getattr(store, second_entry)

    def observe_second_request(*args):
        attempted.set()
        return original(*args)

    with monkeypatch.context() as changes:
        changes.setattr(store, "_conn", ConnProxy(store._conn, hook))
        changes.setattr(store, second_entry, observe_second_request)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first_result = pool.submit(first)
            try:
                assert at_write.wait(5), first_result.result().text
                second_result = pool.submit(second)
                assert attempted.wait(5)
            finally:
                release.set()
            lead, follow = first_result.result(), second_result.result()

    if first_operation == "mutation":
        assert lead.status_code == (200 if mutation == "archive" else 204)
        assert follow.status_code == 409, follow.text
        assert follow.json()["slot"] == 3
        assert client.get("/api/matches").json()["matches"] == []
    else:
        assert lead.status_code == 201, lead.text
        assert follow.status_code == (200 if mutation == "archive" else 409)
        mid = lead.json()["match_id"]
        assert client.get(f"/api/matches/{mid}/config").json()["profiles"] == {"Gast": None, "Anna": pid}


def finish(client, mid, visits):
    for visit in visits:
        for segment in visit:
            ok(dart(client, mid, segment))
        state = ok(next_visit(client, mid))
    assert state["status"] == "BEENDET"


def test_profile_statistics_weighted_from_three_finished_matches(client):
    pid = profile(client, "Anna")["profile_id"]
    rows = []
    first9_points = first9_darts = 0
    scenarios = [
        ([('T20', 'T20', 'T20'), ('T20', 'T20', 'S1')], 301, 6),
        ([('S20', 'S20', 'S20'), ('T20', 'T20', 'T20'), ('T20', 'S1')], 301, 8),
        ([('T20', 'T20', 'T20'), ('T20', 'T20', 'T20'), ('T20', 'T20', 'S20'),
          ('T20',), ('S1',)], 500, 9),
    ]
    for i, (visits, points, darts_counted) in enumerate(scenarios):
        name = f"Anna {i + 1}"
        assert patch(client, pid, name=name).status_code == 200
        score = 301 if i < 2 else 501
        mid = new_match(client, players=[name], profiles={name: pid}, start_score=score,
                        out_rule="STRAIGHT")["match_id"]
        finish(client, mid, visits)
        row = client.get(f"/api/matches/{mid}/stats").json()["match"][name]
        rows.append(row)
        first9_points += points
        first9_darts += darts_counted
        assert row["first9_average"] == round(3 * points / darts_counted, 2)

    name = "Anna 3"
    aborted = new_match(client, players=[name], profiles={name: pid})["match_id"]
    ok(dart(client, aborted, "T20"))
    ok(command(client, aborted, "abort"))
    guest = new_match(client, players=[name], start_score=301, out_rule="STRAIGHT")["match_id"]
    finish(client, guest, scenarios[0][0])
    new_match(client, players=[name], profiles={name: pid})
    assert patch(client, pid, archived=True).status_code == 200
    response = client.get(f"/api/profiles/{pid}/stats")
    assert response.status_code == 200, response.text
    stats = response.json()
    assert stats["profile_id"] == pid and stats["matches"] == 3
    for key in ("points", "darts", "legs_won", "count_180", "checkout_chances"):
        assert stats[key] == sum(row[key] for row in rows)
    assert stats["average"] == round(3 * stats["points"] / stats["darts"], 2)
    assert stats["first9_average"] == round(3 * first9_points / first9_darts, 2)
    assert stats["checkout_rate"] == round(stats["legs_won"] / stats["checkout_chances"], 4)
    assert client.get(f"/api/profiles/{uuid4()}/stats").status_code == 404


@pytest.mark.parametrize("mode, rounds", [("highscore-v1", 1), ("count-up-v1", 4)])
def test_short_rounds_from_previous_mode_do_not_block_switching_profile_mode(client, mode, rounds):
    created = client.post("/api/profiles", headers=SAME, json={
        "name": "Wechsel", "prefs": {"rules_version": mode, "rounds": rounds}})
    assert created.status_code == 201
    pid = created.json()["profile_id"]
    for target in ("x01-v1", "catch-40-v1"):
        changed = client.patch(f"/api/profiles/{pid}", headers=SAME, json={"prefs": {"rules_version": target}})
        assert changed.status_code == 200, changed.text
    bad = client.patch(f"/api/profiles/{pid}", headers=SAME, json={"prefs": {"rounds": 0}})
    assert bad.status_code == 422


def test_profile_switches_between_shanghai_fixed_party_modes_and_other_round_ranges(client):
    created = client.post("/api/profiles", headers=SAME, json={
        "name": "Party", "prefs": {"rules_version": "shanghai-v1", "rounds": 1},
    })
    assert created.status_code == 201
    url = f"/api/profiles/{created.json()['profile_id']}"
    for target, new_values, expected_rounds in (
        ("halve-it-v1", {}, 1),
        ("bermuda-v1", {}, 1),
        ("highscore-v1", {"rounds": 30}, 30),
        ("bermuda-v1", {}, 30),
        ("shanghai-v1", {"rounds": 20}, 20),
    ):
        changed = client.patch(url, headers=SAME, json={"prefs": {"rules_version": target, **new_values}})
        assert changed.status_code == 200, changed.text
        prefs = changed.json()["prefs"]
        assert (prefs["rules_version"], prefs["rounds"]) == (target, expected_rounds)
    assert client.patch(url, headers=SAME, json={"prefs": {"rounds": 21}}).status_code == 422


def test_profile_switches_between_killer_gotcha_elimination_and_x01(client):
    created = client.post("/api/profiles", headers=SAME, json={
        "name": "Party 2", "prefs": {"rules_version": "killer-v1", "lives": 5},
    })
    assert created.status_code == 201
    url = f"/api/profiles/{created.json()['profile_id']}"
    expected = {"lives": 5}
    for version, options in (
        ("gotcha-v1", {"target_score": 101}),
        ("elimination-v1", {}),
        ("elimination-v1", {"target_score": 501}),
        ("x01-v1", {}),
        ("killer-v1", {}),
        ("gotcha-v1", {}),
    ):
        changed = client.patch(url, headers=SAME, json={"prefs": {"rules_version": version, **options}})
        assert changed.status_code == 200, changed.text
        expected.update(rules_version=version, **options)
        prefs = changed.json()["prefs"]
        assert {name: prefs[name] for name in expected} == expected
    assert client.patch(url, headers=SAME, json={"prefs": {"target_score": 502}}).status_code == 422
