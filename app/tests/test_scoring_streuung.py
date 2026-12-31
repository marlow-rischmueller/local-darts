"""Streuung vermessen – Zielgeometrie, Aufnahmefolge, Ereignisse und API."""

import csv
import io
from contextlib import closing

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.commands import RemoveDart, RestoreDart
from localdarts.server.report import statistics_from_events
from localdarts.storage import EventStore, GameSession
from test_server_support import SAME, client, clock, dart, next_visit, ok  # noqa: F401


MODE = "streuung-vermessen-v1"


def config(players=("A",), **options):
    return MatchConfig("streuung", players, rules_version=MODE, **options)


def test_normalization_and_geometry_in_board_mm():
    from localdarts.game.modes.streuung import parse_targets

    cfg = config(targets=" t20,d16, p( +12 ; -45 ) , bULL ")
    assert cfg.targets == "T20, D16, P(12;-45), Bull"
    targets = parse_targets("T20,D6,s3,Bull,P(12;-45),P(-170;0),P(102;136)")
    assert isinstance(targets, tuple)
    for target, label, x, y, field in zip(targets, ("T20", "D6", "S3", "Bull", "P(12;-45)", "P(-170;0)", "P(102;136)"),
                                          (0, 166, 0, 0, 12, -170, 102), (103.4, 0, -134.7, 0, -45, 0, 136),
                                          (True, True, True, True, False, False, False), strict=True):
        assert (target.label, target.field) == (label, field)
        assert (target.x, target.y) == pytest.approx((x, y))
    assert len(parse_targets(",".join(f"S{i}" for i in range(1, 11)))) == 10
    assert config(darts_per_target=150).darts_per_target == 150


@pytest.mark.parametrize("players", [("A",), ("A", "B"), ("A", "B", "C", "D")])
def test_visit_schedule_even_with_empty_and_partial_visits(players):
    from localdarts.game.modes.streuung import target_of

    cfg = config(players, targets="T20,Bull,P(-12;45)", darts_per_target=6, alternate_targets=0)
    game = GameDriver(cfg)
    for index, player in enumerate(players * 6):
        goal = ("T20", "Bull", "P(-12;45)")[index // (2 * len(players))]
        assert target_of(cfg, index).label == goal
        view = game.view
        assert view.current_player == player and view.status is MatchStatus.LAEUFT
        assert view.presentation["goal"] == goal
        assert view.presentation["progress"] == (
            f"Ziel {index // (2 * len(players)) + 1} von 3 · Aufnahme {index // len(players) % 2 + 1} von 2"
        )
        if player == "A" and index % (2 * len(players)) == 0:
            game.play("MISS")
        game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner is None
    assert game.view.presentation["goal"] == "P(-12;45)"
    assert game.view.presentation["arcade"] == {"type": "aim", "x": -12, "y": 45, "label": "P(-12;45)", "field": False}
    assert game.view.presentation["draw_label"] == "Vermessung abgeschlossen"
    assert game.view.presentation["restart_label"] == "Neue Vermessung"
    assert game.view.scores == {name: 3 if name == "A" else 0 for name in players}


def test_old_event_log_is_blockwise():
    from localdarts.game.events import Event

    game = GameDriver(config(targets="T20,Bull", darts_per_target=6, alternate_targets=0))
    for goal in ("T20", "Bull", "Bull"):
        game.play("S2")
        game.advance()
        raw = [event.to_dict() for event in game.match.events]
        raw[0]["data"].pop("alternate_targets")
        replay = Match.replay([Event.from_dict(row) for row in raw])
        assert replay.state() == game.view
        assert replay.state().presentation["goal"] == goal


def test_alternate_after_round_and_edit_across_targets():
    game = GameDriver(config(("A", "B"), targets="T20,Bull", darts_per_target=6))
    for index, goal in enumerate(("T20", "Bull", "T20", "Bull")):
        for player in ("A", "B"):
            assert game.view.current_player == player
            assert game.view.presentation["goal"] == goal
            assert game.view.presentation["progress"].endswith(f"Aufnahme {index // 2 + 1} von 2")
            dart = game.play("MISS")
            if not index:
                first = dart
            game.advance()
    assert game.view.status is MatchStatus.BEENDET
    assert game.correct(first.dart_id, "T20").status == "ACCEPTED"
    assert game.view.presentation["goal"] == "Bull"
    assert Match.replay(game.match.events).state() == game.view
    for edit in (RemoveDart, RestoreDart):
        assert game.send(edit(game.new_id(), game._tick(), dart.dart_id, game.view.revision)).status == "ACCEPTED"
        assert game.view.presentation["goal"] == "Bull"
        assert Match.replay(game.match.events).state() == game.view
    game.advance()
    assert game.view.status is MatchStatus.BEENDET
    assert game.view.scores == {"A": 4, "B": 4}


def test_correction_removal_restore_and_reopening_keep_counts_and_goal():
    game = GameDriver(config(("A", "B"), targets="D16", darts_per_target=3))
    first, second, _ = game.throws("T20", "MISS", "S3")
    assert game.record("T20").status == "REJECTED"
    for edit, count in ((RemoveDart, 2), (RestoreDart, 3)):
        assert game.send(edit(game.new_id(), game._tick(), first.dart_id, game.view.revision)).status == "ACCEPTED"
        assert game.view.presentation["cards"]["A"] == {"value": count, "detail": "von 3 Darts"}
        assert statistics_from_events(game.match.events)["match"]["A"] == {"darts": count, "planned": 3}
    game.advance()
    game.play("S2")
    game.advance()
    final_visit = game.view.current_visit_id
    assert game.view.status is MatchStatus.BEENDET and game.view.winner is None
    assert game.correct(second.dart_id, "D16").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.current_visit_id == final_visit
    assert game.view.current_player == "B" and game.view.presentation["goal"] == "D16"
    assert game.view.scores == {"A": 3, "B": 1}
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner is None
    assert Match.replay(game.match.events).state() == game.view


def test_takeout_abort_and_recovery_from_event_store(tmp_path):
    cfg = config(targets="Bull, T20", darts_per_target=3)
    game = GameDriver(cfg)
    path = tmp_path / "streuung.db"
    with closing(EventStore(path)) as store:
        session = GameSession.start(store, cfg, 1)

        def persist(command, outcome):
            assert session.handle(command) == outcome

        game.after_send = persist
        game.arm()
        game.play_auto("S20", position=(0.0, 120.0))
        game.takeout()
        assert game.view.presentation["goal"] == "T20"
        game.play("MISS")
        assert game.abort().status == "ACCEPTED"
        assert game.view.status is MatchStatus.ABGEBROCHEN
    with closing(EventStore(path)) as store:
        restored = store.load_match(cfg.match_id)
        assert restored.state() == Match.replay(game.match.events).state() == game.view
        assert statistics_from_events(restored.events)["match"]["A"] == {"darts": 2, "planned": 6}


@pytest.mark.parametrize("text", [
    None, [], 2, "", " ", "20", "S0", "D21", "T25", "Bull,", ",Bull", "S1,,T2", "T20,t20", "Bull,bull",
    "P(12;-45),p(+12;-045)", "P(1,2)", "P(1;2;3)", "P(1;)", "P(;2)", "P(+-1;0)", "P(1.5;2)",
    "P(170;1)", "P(-121;-121)", "P(1e1;2)", "P(0;0)T20", "P(1;2", "P(1;2),", "P(1;2);Bull",
    ",".join(f"T{i}" for i in range(1, 12)), pytest.param("P(" + "9" * 5000 + ";0)", id="huge-number"),
    pytest.param("T" * 100000, id="huge-string"),
])
def test_invalid_targets(text):
    from localdarts.game.modes.streuung import parse_targets

    with pytest.raises(ValueError):
        parse_targets(text)
    with pytest.raises(ValueError):
        config(targets=text)


@pytest.mark.parametrize("number", [None, False, 0, -3, 1, 4, 149, 151, 153, 3.0, "3", [], {}])
def test_invalid_darts_per_target(number):
    from localdarts.game.modes.streuung import SPEC

    with pytest.raises(ValueError):
        SPEC.fields[1].value(number, for_profile=True)
    with pytest.raises(ValueError):
        config(darts_per_target=number)


@pytest.mark.parametrize("options", [{"darts_per_target": 4}, {"targets": "P(120;121)"}, {"targets": "Bull,BULL"}])
def test_api_rejects_invalid_match_and_profile(client, options):
    prefs = {"rules_version": MODE, **options}
    assert client.post("/api/matches", headers=SAME, json={"players": ["A"], **prefs}).status_code == 422
    assert client.post("/api/profiles", headers=SAME, json={"name": "Anna", "prefs": prefs}).status_code == 422


def test_api_profile_start_stats_csv_and_rematch(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["name"], spec["form_id"], spec["status"]) == ("Streuung vermessen", "streuung-vermessen", "vorschau")
    assert (spec["max_players"], spec["teams"], spec["bots"]) == (4, False, False)
    assert {field["name"]: field["default"] for field in spec["fields"]} == {
        "targets": "T20, D16, Bull", "darts_per_target": 30, "alternate_targets": 1,
    }
    prefs = {"rules_version": MODE, "targets": "p(12;-45),bull", "darts_per_target": 3}
    profile = client.post("/api/profiles", headers=SAME, json={"name": "Anna", "prefs": prefs})
    assert profile.status_code == 201
    response = client.post("/api/matches", headers=SAME, json={
        "use_profile_prefs": True, "lineup": [{"slot": 1, "profile_id": profile.json()["profile_id"]}],
    })
    assert response.status_code == 201
    state = response.json()
    api = f"/api/matches/{state['match_id']}"
    saved = client.get(api + "/config").json()
    assert saved["targets"] == "P(12;-45), Bull" and saved["darts_per_target"] == 3
    for segment in ("S1", "MISS"):
        ok(dart(client, state["match_id"], segment))
        ok(next_visit(client, state["match_id"]))
    assert client.get(api + "/stats").json()["match"] == {"Anna": {"darts": 2, "planned": 6}}
    assert list(csv.DictReader(io.StringIO(client.get(api + "/stats.csv").text))) == [
        {"player": "Anna", "darts": "2", "planned": "6"},
    ]
    rematch = client.post(api + "/rematch", headers=SAME, json={})
    assert rematch.status_code == 201
    again = client.get(f"/api/matches/{rematch.json()['match_id']}/config").json()
    assert all(again[key] == saved[key] for key in prefs)
    assert rematch.json()["presentation"]["goal"] == "P(12;-45)"


@pytest.mark.parametrize("index", [None, 1.0, True, "0", -1, 10_000])
def test_target_of_rejects_invalid_visit_index(index):
    from localdarts.game.modes.streuung import target_of

    cfg = MatchConfig("index", ("A",), rules_version="streuung-vermessen-v1")
    with pytest.raises(ValueError):
        target_of(cfg, index)
