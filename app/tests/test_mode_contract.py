"""Gemeinsamer Vertrag für alle Einträge der Spielmodus-Registry."""

import json
from contextlib import closing

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.modes.registry import DEFAULT_MODE, all_modes
from localdarts.server.serialize import state_json
from localdarts.storage import EventStore, GameSession
from test_server_support import SAME, client, clock  # noqa: F401


@pytest.fixture(params=all_modes(), ids=lambda spec: spec.rules_version)
def spec(request):
    return request.param


def config(spec, **options):
    return MatchConfig("mode-contract", ("A", "B"), rules_version=spec.rules_version, **options)


def finish_x01(game):
    return game.win_leg("A")[-1]


def finish_count_up(game):
    dart = game.play("T20")
    for _ in range(game.view.rounds * 2):
        game.advance()
    return dart


FINISH_EXAMPLES = {"x01-v1": finish_x01, "count-up-v1": finish_count_up}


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


def test_deterministic_replay_serialization_end_and_reopening(spec, tmp_path):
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
        dart = FINISH_EXAMPLES[spec.rules_version](game)
        assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
        assert game.record("S20").reason == "match_finished"
        assert game.correct(dart.dart_id, "MISS").status == "ACCEPTED"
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
