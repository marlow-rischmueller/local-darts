"""Gemeinsamer Vertrag für alle Einträge der Spielmodus-Registry."""

import json
from contextlib import closing

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.modes.registry import DEFAULT_MODE, all_modes
from localdarts.server.serialize import state_json
from localdarts.storage import EventStore, GameSession
from test_server_support import (  # noqa: F401
    SAME, client, clock, command, dart, get_state, make_app, make_client, new_match, next_visit, ok,
)


@pytest.mark.parametrize("version, form_id, max_players, field, label, default, minimum, maximum", [
    ("killer-v1", "killer", 16, "lives", "Leben", 3, 1, 5),
    ("gotcha-v1", "gotcha", 16, "target_score", "Zielpunktzahl", 301, 101, 501),
    ("elimination-v1", "elimination", 16, "target_score", "Zielpunktzahl", 301, 101, 501),
])
def test_party_modes_are_registered_with_their_player_limits(
    client, version, form_id, max_players, field, label, default, minimum, maximum,
):
    modes = client.get("/api/modes").json()["modes"]
    spec = next((mode for mode in modes if mode["rules_version"] == version), None)
    assert spec is not None, f"{version} fehlt in /api/modes"
    assert spec["status"] == "freigegeben" and spec["form_id"] == form_id
    assert spec["minimum_players"] == 2 and not spec["teams"] and not spec["bots"]
    assert spec["max_players"] == max_players
    assert spec["fields"] == [{
        "name": field, "label": label, "default": default, "type": "integer",
        "minimum": minimum, "maximum": maximum,
    }]
    existing = new_match(client, match_id="existing", players=["A"])
    for count in sorted({1, max_players + 1, 24}):
        players = [f"P{i}" for i in range(count)]
        response = client.post("/api/matches", headers=SAME, json={
            "players": players, "rules_version": version, "replace_match_ids": ["existing"],
        })
        assert response.status_code == 422
        assert get_state(client, "existing") == existing
    for players in (("A", "B"), ("A", "B", "C", "D"), tuple("ABCDEFGH")):
        game = GameDriver(MatchConfig("party-lineup", players, rules_version=version))
        for player in players * 2:
            assert game.view.current_player == player
            game.advance()


@pytest.fixture(params=all_modes(), ids=lambda spec: spec.rules_version)
def spec(request):
    return request.param


@pytest.fixture(params=[
    (mode, feature)
    for mode in all_modes()
    for feature in ("bots", "teams")
    if not getattr(mode, feature)
], ids=lambda case: f"{case[0].rules_version}-{case[1]}")
def unsupported_lineup(request):
    return request.param


def config(spec, **options):
    return MatchConfig("mode-contract", ("A", "B"), rules_version=spec.rules_version, **options)


@pytest.fixture
def finish_example(spec):
    example = getattr(spec, "finish_example", None)
    if example is None:
        pytest.fail(f"{spec.rules_version}: Abschlussbeispiel als ModeSpec.finish_example ergänzen", pytrace=False)
    return example


def finish_via_api(client, match_id, example):
    last_dart = None
    for visit in example.visits:
        for segment in visit:
            state = ok(dart(client, match_id, segment))
            last_dart = state["darts"][-1]
        state = ok(next_visit(client, match_id))
    assert last_dart is not None, "Das Abschlussbeispiel benötigt einen korrigierbaren Dart"
    assert state["status"] == "BEENDET" and state["winner"] == example.winner
    return last_dart, state


def test_mode_description_and_api_defaults(spec, client):
    response = client.get("/api/modes")
    assert response.status_code == 200
    data = response.json()
    assert data["default"] == DEFAULT_MODE
    assert [mode["rules_version"] for mode in data["modes"]] == [mode.rules_version for mode in all_modes()]
    descr = next(mode for mode in data["modes"] if mode["rules_version"] == spec.rules_version)
    assert descr["name"]
    assert descr["status"] in {"vorschau", "freigegeben"}
    assert descr["teams"] is spec.teams and descr["bots"] is spec.bots
    options = {field["name"]: field["default"] for field in descr["fields"]}
    assert options == spec.defaults()
    response = client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "rules_version": spec.rules_version, **options,
    })
    assert response.status_code == 201
    assert response.json()["rules_version"] == spec.rules_version


def test_configuration_validates_described_fields_and_roundtrips(spec, client):
    cfg = config(spec)
    assert MatchConfig.from_data(cfg.to_data()) == cfg
    for field in spec.fields:
        with pytest.raises(ValueError):
            config(spec, **{field.name: []})
        assert client.post("/api/matches", headers=SAME, json={
            "players": ["A", "B"], "rules_version": spec.rules_version, field.name: [],
        }).status_code == 422
    with pytest.raises(ValueError, match="Feld"):
        config(spec, nonexistent_field=1)


@pytest.mark.parametrize("difficulty", [None, "EINFACH", "MITTEL", "SCHWER"])
def test_bingo_difficulty_is_selectable_and_persisted_in_report(client, difficulty):
    catalog = client.get("/api/modes").json()
    mode, = [mode for mode in catalog["modes"] if mode["form_id"] == "bingo"]
    assert mode["rules_version"] == "bingo-v2"
    assert mode["summary"] == ["variant", "difficulty"]
    field, = [field for field in mode["fields"] if field["name"] == "difficulty"]
    assert field["label"] == "Schwierigkeit" and field["default"] == "EINFACH"
    assert field["choices"] == [
        {"value": "EINFACH", "label": "Einfach"}, {"value": "MITTEL", "label": "Mittel"},
        {"value": "SCHWER", "label": "Schwer"},
    ]
    assert catalog["legacy_modes"][0]["rules_version"] == "bingo-v1"
    options = {} if difficulty is None else {"difficulty": difficulty}
    new_match(client, match_id="bingo-contract", players=["A", "B"], rules_version="bingo-v2", **options)
    saved = client.get("/api/matches/bingo-contract/config").json()
    assert saved["difficulty"] == (difficulty or "EINFACH")
    assert client.get("/api/matches/bingo-contract/report").json()["rules"] == saved


def test_new_bingo_with_old_api_version_uses_v2_with_old_card_style(client):
    started = new_match(client, match_id="bingo-old-client", players=["A"], rules_version="bingo-v1",
                        variant="VOLLE_KARTE")
    assert started["rules_version"] == "bingo-v2"
    saved = client.get("/api/matches/bingo-old-client/config").json()
    assert saved["difficulty"] == "SCHWER" and saved["variant"] == "VOLLE_KARTE"


def test_bingo_rematch_upgrades_saved_v1_without_changing_original(client):
    match_id = "mode-contract"
    store = client.app.state.matches.store
    legacy = MatchConfig(match_id, ("A", "B"), rules_version="bingo-v1")
    GameSession.start(store, legacy, 1)
    assert client.post(f"/api/matches/{match_id}/resume", headers=SAME, json={}).status_code == 200
    _, finished = finish_via_api(client, match_id, legacy.spec.finish_example)
    response = client.post(f"/api/matches/{match_id}/rematch", headers=SAME, json={})
    assert response.status_code == 201
    rematch = response.json()
    assert rematch["rules_version"] == "bingo-v2" and rematch["current_player"] == "B"
    assert client.get(f"/api/matches/{rematch['match_id']}/config").json()["difficulty"] == "SCHWER"
    assert get_state(client, match_id) == finished
    assert client.get(f"/api/matches/{match_id}/config").json() == legacy.to_data()


def test_bingo_legacy_profile_preference_starts_v2(client):
    response = client.post("/api/profiles", headers=SAME, json={
        "name": "Bingo", "prefs": {"rules_version": "bingo-v1", "variant": "VOLLE_KARTE"},
    })
    assert response.status_code == 201
    profile = response.json()
    response = client.post("/api/matches", headers=SAME, json={
        "match_id": "bingo-profile", "use_profile_prefs": True,
        "lineup": [{"slot": 1, "profile_id": profile["profile_id"]}],
    })
    assert response.status_code == 201
    assert response.json()["rules_version"] == "bingo-v2"
    config = client.get("/api/matches/bingo-profile/config").json()
    assert config["variant"] == "VOLLE_KARTE" and config["difficulty"] == "SCHWER"


def test_api_rejects_lineup_features_reported_as_unsupported(unsupported_lineup, client):
    spec, feature = unsupported_lineup
    base = {"rules_version": spec.rules_version,
            "lineup": [{"slot": 1, "guest_name": "A"}, {"slot": 2, "guest_name": "B"}]}
    if feature == "bots":
        base["lineup"][1] = {"slot": 2, "bot_level": 60}
    else:
        base["teams"] = [{"name": "Rot", "players": [1]}, {"name": "Blau", "players": [2]}]
    response = client.post("/api/matches", headers=SAME, json=base)
    assert response.status_code == 422
    assert response.json()["detail"] == "invalid_request"
    assert client.get("/api/matches").json()["matches"] == []


def test_deterministic_replay_serialization_end_and_reopening(spec, finish_example, tmp_path):
    cfg = config(spec)
    game = GameDriver(cfg)
    path = tmp_path / "mode-contract.db"
    with closing(EventStore(path)) as store:
        session = GameSession.start(store, cfg, 1)

        def persist(command, outcome):
            assert session.handle(command) == outcome
            assert session.state() == game.view
            assert Match.replay(game.match.events).state() == game.view

        game.after_send = persist
        assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
        dart = None
        for visit in finish_example.visits:
            for segment in visit:
                dart = game.play(segment)
            game.advance()
        assert dart is not None, "Das Abschlussbeispiel benötigt einen korrigierbaren Dart"
        assert game.view.status is MatchStatus.BEENDET and game.view.winner == finish_example.winner
        assert game.record("S20").reason == "match_finished"
        assert game.correct(dart.dart_id, finish_example.correction).status == "ACCEPTED"
        assert game.view.status is MatchStatus.LAEUFT and game.view.winner is None
        snapshot = state_json(game.view)
        assert json.loads(json.dumps(snapshot, allow_nan=False)) == snapshot
        assert snapshot["scores"] == game.view.scores

    with closing(EventStore(path)) as store:
        restored = store.load_match(cfg.match_id)
        assert restored.events == game.match.events
        assert state_json(restored.state()) == snapshot
        resumed = GameSession.resume(store, cfg.match_id, 200)
        assert resumed.state().scores == game.view.scores
        assert resumed.state().current_visit_id == game.view.current_visit_id


@pytest.mark.parametrize("other_match", ["none", "new-open", "new-ended", "older-open"])
def test_finished_match_reopens_only_as_latest_with_no_other_open_match(client, spec, finish_example, other_match):
    store = client.app.state.matches.store
    match_id = "mode-contract"
    if other_match == "older-open":
        GameSession.start(store, MatchConfig("other", ("C",)), 1)
        GameSession.start(store, config(spec), 2)
        assert client.post(f"/api/matches/{match_id}/resume", json={}, headers=SAME).status_code == 200
    else:
        new_match(client, match_id=match_id, players=["A", "B"], rules_version=spec.rules_version)
    target, finished = finish_via_api(client, match_id, finish_example)
    saved = store.load_events(match_id)
    if other_match.startswith("new-"):
        new_match(client, match_id="other", players=["C"])
        if other_match == "new-ended":
            assert ok(command(client, "other", "abort"))["status"] == "ABGEBROCHEN"

    response = command(client, match_id, "correct_dart", dart_id=target["dart_id"],
                       segment=finish_example.correction, base_revision=finished["revision"])
    if other_match == "none":
        assert ok(response)["status"] == "LAEUFT"
        assert store.unfinished_matches() == (match_id,)
    else:
        assert response.status_code == 409
        assert response.json()["reason"] == "match_reopen_blocked"
        assert response.json()["message"].startswith("Die Partie kann nicht wieder geöffnet werden.")
        assert response.json()["state"] == finished == get_state(client, match_id)
        assert store.load_events(match_id) == saved
        assert store.unfinished_matches() == (() if other_match == "new-ended" else ("other",))
        if other_match == "new-open":
            position_only = command(client, match_id, "correct_dart", dart_id=target["dart_id"],
                                    segment=target["segment"], position=[1.0, 2.0], base_revision=finished["revision"])
            assert ok(position_only)["status"] == "BEENDET"
            assert store.unfinished_matches() == ("other",)


def test_finished_match_correction_after_server_restart_keeps_existing_restriction(spec, finish_example, tmp_path, clock):
    match_id = "mode-contract"
    with make_client(make_app(tmp_path, clock)) as browser:
        new_match(browser, match_id=match_id, players=["A", "B"], rules_version=spec.rules_version)
        target, finished = finish_via_api(browser, match_id, finish_example)

    with make_client(make_app(tmp_path, clock)) as browser:
        response = command(browser, match_id, "correct_dart", dart_id=target["dart_id"],
                           segment=finish_example.correction, base_revision=finished["revision"])
        assert response.status_code == 409 and response.json()["reason"] == "resume_required"
        resume = browser.post(f"/api/matches/{match_id}/resume", json={}, headers=SAME)
        assert resume.status_code == 409 and resume.json()["reason"] == "match_finished"
        assert get_state(browser, match_id) == finished
