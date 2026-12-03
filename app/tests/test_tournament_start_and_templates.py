"""D1+b über die echten Turnier-, Partien- und Sicherungsschnittstellen."""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from localdarts.game.modes.registry import mode_for
from localdarts.storage import create_backup, restore_backup, verify_backup
from localdarts.storage.backup import changed_since_backup
from test_profiles import finish
from test_server_support import SAME, client, clock, command, dart, make_app, make_client, next_visit, ok  # noqa: F401
from test_tournament_builder import build, phase, win_leg
from test_tournaments import ROOT, detail, start


TEMPLATES = "/api/tournament-templates"
NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def next_pair(client, tournament):
    snapshot = detail(client, tournament)
    return next(row for row in snapshot["pairings"] if row["pair_id"] == snapshot["next_pairing_id"])


def start_with(client, tournament, pair, expected=201, **options):
    response = client.post(f"{ROOT}/{tournament['tournament_id']}/start", headers=SAME,
                           json={"pair_id": pair["pair_id"], **options})
    assert response.status_code == expected, response.text
    return response.json()


def test_seeded_starts_even_when_second_in_bracket_and_legs_alternate(client):
    tournament = build(client, 4, phase(starter="seeded", best_of=3))
    # Sieger der zweiten Baumhälfte kommt im Finale als besserer Setzplatz an die Reihe.
    win_leg(client, start(client, tournament), "Spieler 4")
    win_leg(client, detail(client, tournament)["active_match_id"], "Spieler 4")
    second = start(client, tournament)
    win_leg(client, second, "Spieler 2")
    win_leg(client, second, "Spieler 2")
    pair = next_pair(client, tournament)
    assert pair["seeds"] == [4, 2]
    started = start_with(client, tournament, pair)
    assert started["current_player"] == "Spieler 2"
    after = win_leg(client, started["match_id"])
    assert after["current_player"] == "Spieler 4"
    win_leg(client, started["match_id"], "Spieler 2")
    assert detail(client, tournament)["pairings"][-1]["score"] == [0, 2]


def test_random_start_survives_abort_and_restart(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as client:
        tournament = build(client, 3, phase(starter="random"))
        pair = next_pair(client, tournament)
        first = start_with(client, tournament, pair)
        ok(command(client, first["match_id"], "abort"))
    with make_client(make_app(tmp_path, clock)) as client:
        second = start_with(client, tournament, pair)
        assert second["current_player"] == first["current_player"]
        win_leg(client, second["match_id"])
        store = client.app.state.matches.store
        backup = create_backup(store, tmp_path / "out", now=NOW)
        assert verify_backup(backup.path).ok


def test_bull_off_required_once_and_starter_alternates_between_matches(client):
    tournament = build(client, 3, phase(starter="bull_off", best_of=3,
                                        rules={"rules_version": "gotcha-v1", "target_score": 301}))
    pair = next_pair(client, tournament)
    start_with(client, tournament, pair, expected=409)
    start_with(client, tournament, pair, expected=422, starter_seed=1, expected_seeds=pair["seeds"])
    player_a, player_b = pair["seeds"]
    start_with(client, tournament, pair, expected=409, starter_seed=player_b, expected_seeds=[1, player_b])
    first = start_with(client, tournament, pair, starter_seed=player_b, expected_seeds=pair["seeds"])
    assert first["current_player"] == f"Spieler {player_b}"
    ok(command(client, first["match_id"], "abort"))
    retry = start_with(client, tournament, pair)
    assert retry["current_player"] == first["current_player"]
    finish(client, retry["match_id"], mode_for("gotcha-v1").finish_example.visits)
    assert next_pair(client, tournament)["score"] == [0, 1]
    second = start_with(client, tournament, pair)
    assert second["current_player"] == f"Spieler {player_a}"


def test_camera_bull_off_result_does_not_count_and_must_match_revision(client):
    tournament = build(client, 3, phase(starter="bull_off"))
    pair = next_pair(client, tournament)
    response = client.post(f"{ROOT}/{tournament['tournament_id']}/starter-bull-off", headers=SAME,
                           json={"pair_id": pair["pair_id"]})
    assert response.status_code == 201, response.text
    bull_id = response.json()["match_id"]
    assert response.json()["rules_version"] == "bull-off-v1"
    ok(dart(client, bull_id, "S20", position=[25, 0]))
    ok(next_visit(client, bull_id))
    ok(dart(client, bull_id, "D25", position=[3, 0]))
    result = ok(next_visit(client, bull_id))
    assert next_pair(client, tournament)["score"] == [0, 0]
    reference = {"match_id": bull_id, "revision": result["revision"] - 1}
    assert start_with(client, tournament, pair, expected=409, bull_off_result=reference)["detail"] == "bull_off_result_changed"
    reference["revision"] = result["revision"]
    started = start_with(client, tournament, pair, bull_off_result=reference)
    assert started["current_player"] == f"Spieler {pair['seeds'][1]}"


def test_templates_round_trip_rename_delete_and_restore(tmp_path, clock):
    with make_client(make_app(tmp_path / "live", clock)) as client:
        store = client.app.state.matches.store
        db = tmp_path / "live" / "localdarts.db"
        before = create_backup(store, tmp_path / "out", now=NOW)
        body = {"name": "Freitag", "seeding": "profile_average", "phases": [
            phase("groups", group_size=4, starter="random", best_of=3),
            phase(starter="bull_off", round_best_of={"2": 5}, third_place=True),
        ]}
        saved = client.post(TEMPLATES, headers=SAME, json=body)
        assert saved.status_code == 201, saved.text
        url = f"{TEMPLATES}/{saved.json()['id']}"
        assert changed_since_backup(db, before.path, {})
        assert client.patch(url, headers=SAME, json={"name": "Liga"}).status_code == 200
        loaded = client.get(url).json()
        assert loaded["name"] == "Liga" and loaded["seeding"] == "profile_average"
        assert loaded["phases"][0]["group_size"] == 4 and "advance" not in loaded["phases"][0]
        assert loaded["phases"][1]["round_best_of"] == {"2": 5}
        assert "participants" not in loaded
        assert client.get(TEMPLATES).json()["templates"] == [{"id": saved.json()["id"], "name": "Liga"}]
        assert client.post(TEMPLATES, headers=SAME, json={**body, "participants": []}).status_code == 422
        backup = create_backup(store, tmp_path / "out", now=NOW)
        assert client.request("DELETE", url, headers=SAME, json={}).status_code == 204
        assert client.get(url).status_code == 404
        assert changed_since_backup(db, backup.path, {})
    restore_backup(backup.path, tmp_path / "restored")
    with make_client(make_app(tmp_path / "restored", clock)) as client:
        assert client.get(url).json() == loaded
        assert client.app.state.matches.store.schema_version() == 6


def test_invalid_saved_template_has_clear_error_and_can_be_deleted(client, tmp_path):
    with closing(sqlite3.connect(tmp_path / "localdarts.db")) as conn, conn:
        conn.execute("INSERT INTO schema_meta VALUES (?, ?)",
                     ("setting:tournament_template:bad", '{"name":"Defekt","phases":[{"kind":"falsch"}]}'))
    url = f"{TEMPLATES}/bad"
    response = client.get(url)
    assert response.status_code == 422
    assert response.json()["detail"] == "invalid_tournament_template"
    assert client.request("DELETE", url, headers=SAME, json={}).status_code == 204


def test_template_rejects_group_settings_that_cannot_fit_any_lineup(client):
    body = {"name": "Unspielbar", "phases": [phase("groups", group_count=8, advance=3)]}
    assert client.post(TEMPLATES, headers=SAME, json=body).status_code == 422
