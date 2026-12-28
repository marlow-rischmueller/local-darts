"""Streuung aus synthetischen Spielereignissen."""

from dataclasses import replace

import pytest

from helpers import GameDriver
from localdarts.game import MatchConfig
from localdarts.game.commands import RemoveDart, Source
from test_server_support import SAME, client, clock  # noqa: F401


@pytest.fixture
def pid(client):
    return client.post("/api/profiles", headers=SAME, json={"name": "Anna"}).json()["profile_id"]


def game_for(pid, mid="messung", targets="Bull", **others):
    profiles = {"Anna": pid, **others}
    return GameDriver(MatchConfig(mid, tuple(profiles), profiles=profiles, rules_version="streuung-vermessen-v1",
                                  targets=targets, darts_per_target=3))


def save(client, game, **options):
    store = client.app.state.matches.store
    store.create_match(MatchConfig.from_data(game.match.events[0].data), game.match.events, **options)
    return store


def get(client, path):
    response = client.get(path)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def result(*points, **excluded):
    counts = dict.fromkeys(("bot", "manual", "corrected", "removed", "no_position"), 0)
    return {"used": len(points), "excluded": counts | excluded,
            "deviations": [{"dx": x, "dy": y} for x, y in points]}


def test_filters_and_read_only(client, pid):
    game = game_for(pid, targets="Bull,T20,P(-10;5)")
    game.arm()
    game.play_auto("MISS", position=(180, -10), uncertain=True)
    game.play_auto("S1")
    game.play("S2", position=(3, 5))
    game.advance()
    game.arm()
    removed = game.play_auto("T20", position=(0, 104))
    assert game.send(RemoveDart("remove", 15, removed.dart_id, game.view.revision)).status == "ACCEPTED"
    field = game.play_auto("S20", position=(3, 100))
    assert game.correct(field.dart_id, "T20").status == "ACCEPTED"
    game.play_auto("S20", position=(2, 104.4))
    game.advance()
    game.arm()
    game.play_auto("S5", position=(-8, 1))
    store = save(client, game)
    before = store.load_events("messung"), store.load_annotations("messung")
    expected = result((180, -10), (2, 1), (2, -4), manual=1, corrected=1, removed=1, no_position=1)
    assert get(client, f"/api/profiles/{pid}/spread") == {"profile_id": pid, "period": "all", **expected}
    assert get(client, "/api/matches/messung/spread") == {
        "match_id": "messung", "players": [{"name": "Anna", "profile_id": pid, **expected}]}
    assert before == (store.load_events("messung"), store.load_annotations("messung"))


def test_bot_and_voided_with_position():
    from localdarts.server.spread import exclusion

    game = game_for(None)
    dart = game.play("S1", position=(0, 1))

    assert exclusion(replace(dart, source=Source.BOT)) == "bot"
    assert exclusion(replace(dart, source=Source.AUTOMATISCH, voided=True)) is None


def test_players_guests_empty_visits_and_abort(client, pid):
    other = client.post("/api/profiles", headers=SAME, json={"name": "Ben"}).json()["profile_id"]
    game = game_for(pid, targets="D6,Bull", Gast=None, Ben=other)
    for pos in [(167, 0), None, (165, 0), (3, -2), (7, 9)]:
        if pos:
            game.arm()
            game.play_auto("D6", position=pos)
        game.advance()
    assert game.abort().status == "ACCEPTED"
    save(client, game)
    players = get(client, "/api/matches/messung/spread")["players"]
    assert [p["name"] for p in players] == ["Anna", "Gast", "Ben"]
    assert [p["profile_id"] for p in players] == [pid, None, other]
    assert players[1]["deviations"] == [{"dx": 7, "dy": 9}]
    for profile_id, points in [(pid, [(1, 0), (3, -2)]), (other, [(-1, 0)])]:
        data = get(client, f"/api/profiles/{profile_id}/spread")
        assert data["used"] == len(points)
        for actual, expected in zip(data["deviations"], points, strict=True):
            assert (actual["dx"], actual["dy"]) == pytest.approx(expected)


def test_position_correction_after_finish(client, pid):
    game = game_for(pid)
    game.arm()
    dart = game.play_auto("S1", position=(4, 9))
    game.advance()
    store = save(client, game)
    path = f"/api/profiles/{pid}/spread"
    assert get(client, path)["used"] == 1
    edit = game.correct(dart.dart_id, "S1", position=(5, 9))
    assert edit.status == "ACCEPTED"
    store.append("messung", edit.events, match_status=game.match.status())
    assert get(client, path) == {"profile_id": pid, "period": "all", **result(corrected=1)}
    assert get(client, "/api/matches/messung/spread")["players"][0]["used"] == 0


def test_period_and_test_mode(client, pid, clock):
    for mid in ("alt", "ende", "offen", "test"):
        game = game_for(pid, mid)
        game.arm()
        game.play_auto("S1", position=(1, 2))
        if mid == "ende":
            game._clock = 100
            game.advance()
        if mid == "alt":
            game.abort()
        store = save(client, game, test_mode=mid == "test")
    assert get(client, f"/api/profiles/{pid}/spread")["used"] == 3
    store.add_annotation("test", annotation_id="aus", kind="session_meta", key="", at=20,
                         data={"confirmation_mode": False})
    clock.now = 7 * 86400 + 50
    path = f"/api/profiles/{pid}/spread"
    assert get(client, path + "?period=7d") == {"profile_id": pid, "period": "7d", **result((1, 2))}
    assert get(client, path)["used"] == 3
    assert get(client, "/api/matches/test/spread")["players"][0]["used"] == 1
    assert get(client, path + "?period=30d")["used"] == 3


def test_open_match_uses_start_and_empty_visits_count(client, pid, clock):
    game = game_for(pid, targets="Bull,T20")
    game.advance()
    game.arm()
    game.play_auto("T20", position=(4, 103.4))
    save(client, game)
    path = f"/api/profiles/{pid}/spread?period=7d"
    clock.now = 7 * 86400
    assert get(client, path)["deviations"] == [{"dx": 4, "dy": 0}]
    clock.now = 7 * 86400 + 1
    assert get(client, path)["used"] == 0


def test_errors_and_security(client, pid):
    game = GameDriver(MatchConfig("x01", ("Anna",), profiles={"Anna": pid}))
    save(client, game)
    path = f"/api/profiles/{pid}/spread"
    assert get(client, path)["used"] == 0
    assert client.get(path + "?period=1d").status_code == 422
    assert client.get("/api/profiles/unbekannt/spread").status_code == 404
    assert client.get("/api/matches/unbekannt/spread").status_code == 404
    assert client.get("/api/matches/x01/spread").status_code == 422
    for url in (path, "/api/matches/x01/spread"):
        assert client.get(url, headers={"Host": "evil.example"}).status_code == 403
        assert client.post(url, headers=SAME, json={}).status_code == 405
