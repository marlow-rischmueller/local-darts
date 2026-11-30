"""F3.10a: Count-Up-Regeln, Änderungen und gespeicherter Spielzustand."""

import csv
import io
from contextlib import closing

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from localdarts.game.commands import RemoveDart, RestoreDart
from localdarts.server.report import statistics_csv, statistics_from_events
from localdarts.server.serialize import state_json
from localdarts.storage import EventStore, GameSession
from test_server_support import SAME, client, clock, next_visit  # noqa: F401


MODE = "count-up-v1"


def config(players=("A", "B"), **rules):
    return MatchConfig("count-up", players, rules_version=MODE, **rules)


def test_counts_all_darts_and_finishes_only_after_last_visit_is_confirmed():
    game = GameDriver(config(rounds=2))
    assert game.view.scores == {"A": 0, "B": 0}
    assert game.view.round_number == 1
    darts = game.throws("T20", "D25", "S25")
    assert [dart.score_after for dart in darts] == [60, 110, 135]
    assert [state_json(game.view)["darts"][i]["effect"] for i in range(3)] == [60, 50, 25]
    assert all(not dart.voided for dart in darts)
    assert all(not hasattr(dart, "bust") and not hasattr(dart, "checkout") for dart in darts)
    assert "checkout_hint" not in state_json(game.view)
    game.advance()
    game.play("MISS")
    game.advance()
    assert (game.view.current_player, game.view.round_number, game.view.rounds) == ("A", 2, 2)
    game.play("S5")
    game.advance()
    game.throws("T20", "T20", "T20")
    assert game.view.status is MatchStatus.LAEUFT
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    game.advance()
    state = game.view
    assert state.status is MatchStatus.BEENDET and state.winner == "B"
    assert state.scores == {"A": 140, "B": 180}
    assert state.round_number == 2
    assert not hasattr(state, "legs") and not hasattr(state, "sets")
    assert not {"legs", "sets", "leg_number", "set_number", "out_rule", "in_open",
                "provisional_bust", "provisional_checkout", "checkout_hint"} & state_json(state).keys()
    assert game.record("T20").reason == "match_finished"

    stats = statistics_from_events(game.match.events)
    assert stats["legs"] == []
    assert stats["match"]["A"] == {"average": 70.0, "progress": [135, 140]}
    rows = list(csv.DictReader(io.StringIO(statistics_csv(stats))))
    assert rows[0]["average"] == "70.0"
    assert rows[0]["legs_won"] == rows[0]["checkout_chances"] == ""


def test_default_is_eight_visits_per_player_and_zero_zero_is_a_draw():
    game = GameDriver(config())
    assert game.view.rounds == 8
    for round_number in range(1, 9):
        for player in ("A", "B"):
            assert game.view.status is MatchStatus.LAEUFT
            assert (game.view.round_number, game.view.current_player) == (round_number, player)
            game.advance()
    assert game.view.status is MatchStatus.BEENDET
    assert game.view.winner is None


def test_teams_share_scores_and_each_player_gets_a_visit_in_each_round():
    game = GameDriver(config(("A1", "A2", "B"), rounds=2, teams=[
        {"name": "Rot", "players": ["A1", "A2"]}, {"name": "Blau", "players": ["B"]},
    ]))
    for round_number in (1, 2):
        for player, segment in (("A1", "S20"), ("B", "D20"), ("A2", "S19")):
            assert (game.view.round_number, game.view.current_player) == (round_number, player)
            game.play(segment)
            game.advance()
    assert game.view.scores == {"Rot": 78, "Blau": 80}
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "Blau"


def test_correction_after_finish_reopens_last_visit_and_recalculates_winner():
    game = GameDriver(config(rounds=1))
    first = game.play("T20")
    game.advance()
    game.play("D20")
    game.advance()
    final_visit = game.view.current_visit_id
    assert game.view.winner == "A"
    assert game.correct(first.dart_id, "S20").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT
    assert game.view.winner is None and game.view.current_visit_id == final_visit
    assert game.view.scores == {"A": 20, "B": 40}
    assert game.view.phase is VisitPhase.OFFEN
    assert Match.replay(game.match.events).state() == game.view
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "B"


def test_remove_restore_and_reopen_survive_database_restart(tmp_path):
    cfg = config(("A",), rounds=1)
    game = GameDriver(cfg)
    db = tmp_path / "count-up.db"
    with closing(EventStore(db)) as store:
        session = GameSession.start(store, cfg, 1)

        def persist(command, outcome):
            assert session.handle(command) == outcome

        game.after_send = persist
        first, second = game.throws("T20", "D20")
        for edit, scores in ((RemoveDart, [0, 40]), (RestoreDart, [60, 100])):
            command = edit(game.new_id(), game._tick(), first.dart_id, game.view.revision)
            assert game.send(command).status == "ACCEPTED"
            assert [dart.score_after for dart in game.view.darts] == scores
        game.advance()
        assert game.correct(second.dart_id, "S20").status == "ACCEPTED"
        assert session.state() == game.view
    with closing(EventStore(db)) as store:
        assert store.load_match(cfg.match_id).state() == game.view
        assert store.unfinished_matches() == (cfg.match_id,)
        restored = GameSession.resume(store, cfg.match_id, 100)
        assert restored.state().mode.name == "RECOVERY_PRUEFUNG"
        assert restored.state().scores == {"A": 80}
        assert restored.handle(game.next_command()).status == "ACCEPTED"
        assert restored.state().status is MatchStatus.BEENDET


@pytest.mark.parametrize("rounds", [0, 21, True, 1.5, "8", None])
def test_invalid_rounds_rejected_by_game_and_api(client, rounds):
    with pytest.raises(ValueError, match="Runden"):
        config(rounds=rounds)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, "rounds": rounds,
    }).status_code == 422


def test_unknown_rules_fail_clearly_and_are_not_started(client):
    with pytest.raises(ValueError, match="unknown-v1"):
        Match.start(MatchConfig("unknown", ("A",), rules_version="unknown-v1"), 1)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": "unknown-v1",
    }).status_code == 422


def test_count_up_bots_are_rejected(client):
    with pytest.raises(ValueError, match="Bot"):
        config(bots={"B": {"level": 60, "seed": 1}})
    response = client.post("/api/matches", headers=SAME, json={
        "rules_version": MODE, "lineup": [{"slot": 1, "guest_name": "A"}, {"slot": 2, "bot_level": 60}],
    })
    assert response.status_code == 422
    assert client.get("/api/matches").json()["matches"] == []


def test_profile_preferences_and_last_setup_preserve_mode_and_rounds(client):
    profile = client.post("/api/profiles", headers=SAME, json={
        "name": "A", "prefs": {"rules_version": MODE, "rounds": 4},
    })
    assert profile.status_code == 201
    profile_id = profile.json()["profile_id"]
    response = client.post("/api/matches", headers=SAME, json={
        "match_id": "preferred", "lineup": [{"slot": 1, "profile_id": profile_id}],
        "use_profile_prefs": True,
    })
    assert response.status_code == 201
    assert response.json()["rounds"] == 4
    last = client.get("/api/match-setup/last").json()
    assert (last["rules_version"], last["rounds"]) == (MODE, 4)
    for _ in range(4):
        assert next_visit(client, "preferred").status_code == 200
    assert client.get(f"/api/profiles/{profile_id}/stats").json()["matches"] == 0


def test_empty_final_visit_still_allows_correcting_the_previous_visit():
    game = GameDriver(config(rounds=1))
    first = game.play("S1")
    game.advance()
    game.advance()  # B wirft nichts: leere Schlussaufnahme beendet das Spiel
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.correct(first.dart_id, "MISS").status == "ACCEPTED"
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner is None
