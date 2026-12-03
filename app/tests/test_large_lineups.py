"""F3.11 C: Modusgrenzen, Aufstellung, Spielablauf und Wiederherstellung."""

from contextlib import closing
from time import perf_counter

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.modes.bull_off import VERSION as BULL_OFF
from localdarts.game.modes.registry import all_modes, mode_for
from localdarts.game.stats import match_statistics, replay_with_timing
from localdarts.storage import EventStore, GameSession
from test_server_support import SAME, client, clock, get_state  # noqa: F401


LARGE_MODES = {
    "x01-v1", "cricket-standard-v1", "cricket-cut-throat-v1", "cricket-no-score-v1",
    "cricket-tactics-v1", "cricket-random-v1", "cricket-hidden-v1",
    "elimination-v1", "gotcha-v1", "shanghai-v1", "halve-it-v1",
    "bermuda-v1", "count-up-v1", "highscore-v1", "bull-off-v1",  # Ausbullen: Gruppen-Gleichstand im Turnier (D1)
}


def names(count):
    return tuple(f"Spieler {i}" for i in range(1, count + 1))


def lineup(players):
    return [{"slot": i, "guest_name": name} for i, name in enumerate(players, 1)]


@pytest.mark.parametrize("spec", (*all_modes(), mode_for(BULL_OFF)), ids=lambda spec: spec.rules_version)
def test_mode_limits_are_enforced_by_core_and_api(client, spec):
    version = spec.rules_version
    maximum = 20 if version == "killer-v1" else 100 if version in LARGE_MODES else 4
    players = names(maximum)
    if spec.selectable:
        catalog = {mode["rules_version"]: mode for mode in client.get("/api/modes").json()["modes"]}
        assert catalog[version]["max_players"] == maximum
    assert spec.max_players == maximum
    game = GameDriver(MatchConfig("full", players, rules_version=version))
    assert game.view.current_player == players[0]
    assert tuple(game.view.scores) == players

    over = names(maximum + 1)
    with pytest.raises(ValueError):
        Match.start(MatchConfig("overflow", over, rules_version=version), 1)
    previous = None
    for field, values, too_many in (
        ("players", players, over), ("lineup", lineup(players), lineup(over)),
    ):
        replace = [previous["match_id"]] if previous else []
        response = client.post("/api/matches", headers=SAME, json={
            "rules_version": version, field: too_many, "replace_match_ids": replace,
        })
        assert response.status_code == 422, response.text
        if previous:
            assert get_state(client, previous["match_id"]) == previous
        response = client.post("/api/matches", headers=SAME, json={
            "rules_version": version, field: values, "match_id": f"full-{field}",
            "replace_match_ids": replace,
        })
        assert response.status_code == 201, response.text
        previous = response.json()
        config = client.get(f"/api/matches/full-{field}/config").json()
        assert tuple(config["players"]) == players


@pytest.mark.parametrize("bot", [
    {"bot_level": 40}, {"ghost_profile_id": "00000000-0000-0000-0000-000000000001"},
])
def test_bot_parties_keep_their_four_player_limit(client, bot):
    players = names(5)
    with pytest.raises(ValueError):
        MatchConfig("bots", players, bots={players[0]: {"level": 40, "seed": 1}})
    places = lineup(players)
    places[0] = {"slot": 1, **bot}
    response = client.post("/api/matches", headers=SAME, json={"lineup": places})
    assert response.status_code == 422
    assert response.json()["detail"] == "invalid_request"


@pytest.mark.parametrize("count", (8, 20, 100))
def test_x01_rotation_checkout_statistics_and_recovery(count, tmp_path):
    players = names(count)
    cfg = MatchConfig("large-x01", players, start_score=301)
    game = GameDriver(cfg)
    path = tmp_path / "large.db"
    with closing(EventStore(path)) as store:
        session = GameSession.start(store, cfg, 1)
        game.after_send = lambda command, outcome: check_saved(session, command, outcome)
        for winner_darts in (("T20", "T20", "T20"), ("T20", "T19", "MISS")):
            for player in players:
                assert game.view.current_player == player
                game.throws(*(winner_darts if player == players[-1] else ("S1",) * 3))
                game.advance()
        before = game.view
        assert before.scores == dict.fromkeys(players[:-1], 295) | {players[-1]: 4}

    with closing(EventStore(path)) as store:
        start = perf_counter()
        restored = store.load_match(cfg.match_id)
        elapsed = perf_counter() - start
        print(f"SQLite und Replay, {count} Spieler, {len(restored.events)} Events: {elapsed:.3f} s")
        assert elapsed < 2
        assert restored.state() == before and restored.events == game.match.events
        session = GameSession.resume(store, cfg.match_id, game._tick())
        game.match = store.load_match(cfg.match_id)
        game.after_send = lambda command, outcome: check_saved(session, command, outcome)
        for player in players:
            assert game.view.current_player == player
            game.throws(*(("D2",) if player == players[-1] else ("S1",) * 3))
            game.advance()
        assert game.view.status is MatchStatus.BEENDET and game.view.winner == players[-1]
        assert store.load_match(cfg.match_id).state() == game.view
        replay, _ = replay_with_timing(store.load_events(cfg.match_id))
        stats = match_statistics(replay)
        assert tuple(stats["players"]) == players
        assert stats["match"][players[0]]["average"] == 3
        assert stats["match"][players[-1]]["average"] == 129


def check_saved(session, command, outcome):
    assert session.handle(command) == outcome


def test_killer_uses_twenty_distinct_doubles_and_rejects_twenty_one():
    players = names(20)
    game = GameDriver(MatchConfig("killer-large", players, rules_version="killer-v1", lives=1))
    cards = game.view.presentation["cards"]
    targets = {name: cards[name]["detail"].split(" · ")[0] for name in players}
    assert len(set(targets.values())) == 20
    game.play(targets[players[0]])
    game.play(targets[players[-1]])
    assert game.view.scores[players[0]] == 1
    assert game.view.scores[players[-1]] == 0
    game.advance()
    assert Match.replay(game.match.events).state() == game.view
    with pytest.raises(ValueError):
        Match.start(MatchConfig("killer-overflow", names(21), rules_version="killer-v1"), 1)


def test_game_state_exposes_numeric_guests_in_throwing_order(client):
    players = ["5", "4", "3", "2", "1"]
    response = client.post("/api/matches", headers=SAME, json={"lineup": lineup(players)})
    assert response.status_code == 201, response.text
    assert get_state(client, response.json()["match_id"])["player_order"] == players
