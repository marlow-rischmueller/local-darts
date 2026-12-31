"""Streuung aus synthetischen Spielereignissen."""

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone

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
    profile = get(client, f"/api/profiles/{pid}/spread")
    assert profile.pop("sessions") == [{"match_id": "messung", "at": game.match.events[0].at,
                                       "targets": "Bull, T20, P(-10;5)", "used": 3, "player": "Anna", "dartset": ""}]
    assert profile == {"profile_id": pid, "period": "all", **expected}
    assert get(client, "/api/matches/messung/spread") == {
        "match_id": "messung", "players": [{"name": "Anna", "profile_id": pid, "dartset": "", **expected}]}
    assert before == (store.load_events("messung"), store.load_annotations("messung"))


def test_alternating_deviations(client, pid):
    game = GameDriver(MatchConfig("wechsel", ("Anna",), profiles={"Anna": pid},
                                  rules_version="streuung-vermessen-v1", targets="Bull,P(10;0)", darts_per_target=6))
    for x in (0, 10, 0, 10):
        game.arm()
        game.play_auto("S1", position=(x, 0))
        game.advance()
    save(client, game)
    assert get(client, f"/api/profiles/{pid}/spread")["deviations"] == [{"dx": 0, "dy": 0}] * 4


def test_dartsets_append_only_per_player_and_backup(client, pid, tmp_path):
    from localdarts.storage import EventStore
    from localdarts.storage.backup import create_backup, restore_backup

    game = game_for(pid, Gast=None)
    game.advance()
    game.advance()
    store = save(client, game)
    events = store.load_events("messung")
    path = "/api/matches/messung"
    for player, name in (("Anna", "  Alt "), ("Gast", "Gold"), ("Anna", "Ä" * 40)):
        response = client.post(path + "/dartset", headers=SAME, json={"player": player, "name": name})
        assert response.status_code == 200 and response.json()["name"] == name.strip()
    assert store.load_events("messung") == events
    assert [(a.kind, a.key, a.data["name"]) for a in store.load_annotations("messung")] == [
        ("dartset", "Anna", "Alt"), ("dartset", "Gast", "Gold"), ("dartset", "Anna", "Ä" * 40)]
    assert [p["dartset"] for p in get(client, path + "/spread")["players"]] == ["Ä" * 40, "Gold"]
    row = get(client, f"/api/profiles/{pid}/spread")["sessions"][0]
    assert row["dartset"] == "Ä" * 40 and row["player"] == "Anna"
    assert get(client, f"/api/profiles/{pid}/dartsets")["names"] == ["Ä" * 40, "Alt"]
    assert client.get(path + "/report").json()["dartsets"] == {"Anna": "Ä" * 40, "Gast": "Gold"}
    backup = create_backup(store, tmp_path / "sicherung", now=datetime.now(timezone.utc))
    with closing(EventStore(restore_backup(backup.path, tmp_path / "kopie").db_path)) as restored:
        assert restored.load_annotations("messung") == store.load_annotations("messung")
        assert restored.load_events("messung") == events
    assert client.post(path + "/dartset", headers=SAME, json={"player": "Anna", "name": "  "}).status_code == 200
    assert get(client, f"/api/profiles/{pid}/spread")["sessions"][0]["dartset"] == ""
    assert store.load_annotations("messung")[-1].data == {"name": ""}
    assert client.get(path + "/report").json()["dartsets"] == {"Gast": "Gold"}
    assert len(store.load_annotations("messung")) == 4
    assert client.request("DELETE", f"/api/profiles/{pid}", headers=SAME, json={}).status_code == 409


def test_dartset_validation(client, pid):
    store = save(client, game_for(pid))
    save(client, GameDriver(MatchConfig("x01", ("Anna",))))
    for mid, player, name in (("messung", "Anna", "x" * 41), ("messung", "Ben", "X"),
                              ("messung", "Anna", 42), ("x01", "Anna", "X"), ("messung", "Anna", "a\nb")):
        response = client.post(f"/api/matches/{mid}/dartset", headers=SAME, json={"player": player, "name": name})
        assert response.status_code == 422
    assert not store.load_annotations("messung") and not store.load_annotations("x01")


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
    data = get(client, path)
    assert data.pop("sessions")[0]["used"] == 0
    assert data == {"profile_id": pid, "period": "all", **result(corrected=1)}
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
    data = get(client, path + "?period=7d")
    assert [s["match_id"] for s in data.pop("sessions")] == ["ende"]
    assert data == {"profile_id": pid, "period": "7d", **result((1, 2))}
    for mid in ("alt", "test", "offen", "fremd", "unbekannt"):
        assert client.get(path + "?period=7d&match_ids=" + mid).status_code == 422
    assert get(client, path)["used"] == 3
    assert get(client, "/api/matches/test/spread")["players"][0]["used"] == 1
    assert get(client, path + "?period=30d")["used"] == 3


def test_selection(client, pid):
    for i in range(3):
        game = game_for(pid, f"m{i}")
        game.arm()
        game.play_auto("S1", position=(i, 1))
        game.play("S2")
        save(client, game)
    save(client, game_for(None, "fremd"))
    path = f"/api/profiles/{pid}/spread"
    data = get(client, path + "?match_ids=m0&match_ids=m2&match_ids=m2")
    assert len(data.pop("sessions")) == 3
    assert data == {"profile_id": pid, "period": "all", **result((0, 1), (2, 1), manual=2)}
    assert client.get(path + "?match_ids=m0&match_ids=fremd").status_code == 422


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
