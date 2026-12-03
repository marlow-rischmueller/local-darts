"""Vorschauregeln für Fruit Samurai einschließlich Korrektur der Schnittfolge."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.state import VisitPhase
from test_server_support import SAME, client, clock, command, ok  # noqa: F401


VERSION = "fruit-samurai-v1"


def fruit(players=("A",), **options):
    return GameDriver(MatchConfig("arcade-fruit", players, rules_version=VERSION, **options))


def board(game):
    return game.view.presentation["arcade"]


def test_example_slice_air_then_bull_removes_rest_and_stops_visit():
    game = fruit()
    assert board(game)["fruit"] == "orange"
    first = game.play("S20", position=(0.0, 85.0))
    assert first.effect == "Schnitt · +195 Punkte"
    after_cut = board(game)["rest"]
    assert len(board(game)["pieces"]) == 1
    assert max(y for _, y in after_cut) == pytest.approx(85)
    assert game.play("S20", position=(0.0, 100.0)).effect == "Luftschnitt"
    assert board(game)["rest"] == after_cut
    assert game.play("D25").effect == "Bull · +805 Punkte"
    assert game.view.scores == {"A": 1000}
    assert not board(game)["rest"]
    assert len(board(game)["pieces"]) == 2
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.record("S20").reason == "visit_locked"


def test_position_beats_segment_and_geometry_boundary_includes_635_mm():
    distant, close = fruit(), fruit()
    distant.play("D25", position=(0.0, 166.0))
    close.play("S20", position=(0.0, 20.0))
    assert 0 < distant.view.scores["A"] < close.view.scores["A"] < 1000
    game = fruit()
    rest = board(game)["rest"]
    assert game.play("MISS", position=(0.0, 170.1)).effect == "Luftschnitt"
    assert game.play("MISS", position=(170.0, 0.0)).effect == "Luftschnitt"
    assert board(game)["rest"] == rest
    assert game.play("S25", position=(0.0, 6.35)).effect == "Bull · +1000 Punkte"


def test_fallback_uses_outer_single_center_and_manual_miss_has_no_position():
    manual, positioned = fruit(), fruit()
    assert manual.play("S20").effect == positioned.play("S20", position=(0.0, 134.7)).effect
    assert 0 < manual.view.scores["A"] < 195
    assert board(manual) == board(positioned)
    assert manual.play("MISS").effect == "Luftschnitt"
    assert board(manual) == board(positioned)


def test_correction_rescores_existing_darts_after_bull_without_changing_assignments():
    game = fruit(("A", "B"))
    first = game.play("S20", position=(0.0, 85.0))
    follow = game.play("S3", position=(0.0, -85.0))
    game.advance()
    game.play("D25")
    game.advance()
    identity = [(d.dart_id, d.visit_id, d.player, d.slot) for d in game.view.darts]
    assert game.correct(first.dart_id, "D25").status == "ACCEPTED"
    assert game.view.darts[1].dart_id == follow.dart_id
    assert game.view.darts[1].voided and game.view.darts[1].effect == "Nach Bull · ohne Wertung"
    assert game.view.scores == {"A": 1000, "B": 1000}
    assert [(d.dart_id, d.visit_id, d.player, d.slot) for d in game.view.darts] == identity
    assert game.view.current_player == "A"
    assert game.correct(first.dart_id, "S20", position=(0.0, 85.0)).status == "ACCEPTED"
    assert not game.view.darts[1].voided and game.view.darts[1].effect == follow.effect
    assert game.view.scores == {"A": 391, "B": 1000}
    assert Match.replay(game.match.events).state() == game.view


def test_open_visit_unlocks_on_correction_and_uses_the_corrected_position():
    game = fruit()
    dart = game.play("D25")
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert game.correct(dart.dart_id, "D25", position=(0.0, 85.0)).status == "ACCEPTED"
    assert game.view.phase is VisitPhase.OFFEN
    assert game.view.scores == {"A": 195}
    assert game.view.darts[0].effect == "Schnitt · +195 Punkte"


def test_fruit_resets_for_each_player_and_watermelon_is_doubled():
    game = fruit(("A", "B"), rounds=5)
    for name in ("orange", "kiwi", "dragonfruit", "lime"):
        assert board(game)["fruit"] == name
        full = board(game)["rest"]
        game.play("MISS")
        game.advance()
        assert board(game)["rest"] == full
        game.advance()
    assert board(game)["fruit"] == "watermelon"
    bull = game.play("D25")
    assert bull.effect == "Bull · +2000 Punkte"
    game.advance()
    assert board(game)["fruit"] == "watermelon" and board(game)["rest"]
    assert game.view.status is MatchStatus.LAEUFT
    final = game.play("MISS")
    game.advance()
    assert game.view.status is MatchStatus.BEENDET
    assert game.view.winner == "A"
    assert game.correct(final.dart_id, "D25").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.scores == {"A": 2000, "B": 2000}
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "A"
    assert game.correct(bull.dart_id, "D25", position=(0.0, 85.0)).status == "ACCEPTED"
    assert game.view.status is MatchStatus.BEENDET and game.view.winner == "B"
    assert game.view.scores == {"A": 390, "B": 2000}


@pytest.mark.parametrize("rounds", [4, 6, 9, 11, 5.0, True, "5"])
def test_invalid_round_choices(rounds):
    with pytest.raises(ValueError):
        fruit(rounds=rounds)


def test_fruit_api_choices_and_lineup_limits(client):
    spec = next((mode for mode in client.get("/api/modes").json()["modes"] if mode["rules_version"] == VERSION), None)
    assert spec is not None
    assert (spec["name"], spec["status"], spec["teams"], spec["bots"]) == ("Fruit Samurai", "freigegeben", False, False)
    assert spec["fields"] == [{
        "name": "rounds", "label": "Runden", "default": 5, "type": "integer",
        "choices": [{"value": count, "label": str(count)} for count in (5, 8, 10)],
    }]
    for players in ([], list("ABCDE")):
        assert client.post("/api/matches", headers=SAME, json={
            "players": players, "rules_version": VERSION,
        }).status_code == 422
    for players, rounds in [(["A"], 8), (list("ABCD"), 10)]:
        state = client.post("/api/matches", headers=SAME, json={
            "players": players, "rules_version": VERSION, "rounds": rounds,
        })
        assert state.status_code == 201
        assert state.json()["scores"] == dict.fromkeys(players, 0)
        ok(command(client, state.json()["match_id"], "abort"))
