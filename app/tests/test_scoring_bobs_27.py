"""F3.10b1: Regelbeispiele, Ausscheiden und Korrekturen für Bob’s 27."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "bobs-27-v1"


def game(players=("A", "B"), **options):
    return GameDriver(MatchConfig("bobs", players, rules_version=MODE, **options))


def test_one_double_value_per_hit_and_no_hit_penalty():
    match = game()
    assert match.view.scores == {"A": 27, "B": 27}
    assert match.view.presentation["goal"] == "D1"
    darts = match.throws("S1", "T1", "D2")
    assert [dart.effect for dart in darts] == [0, 0, 0]
    match.advance()
    assert match.view.scores["A"] == 25
    for _ in range(3):
        match.advance()
    assert match.view.presentation["goal"] == "D3"
    darts = match.throws("D3", "D3", "MISS")
    assert [dart.effect for dart in darts] == [6, 6, 0]
    assert match.view.scores["A"] == 33
    match.advance()
    match.advance()
    for target in range(4, 7):
        assert match.view.presentation["goal"] == f"D{target}"
        match.advance()
        assert match.view.current_player == "B"
        match.advance()
    assert match.view.scores == {"A": 3, "B": -3}
    assert match.view.status is MatchStatus.LAEUFT and match.view.current_player == "A"
    assert match.view.presentation["goal"] == "D7"
    assert match.view.presentation["cards"]["B"]["detail"] == "Ausgeschieden"


def test_all_eliminated_has_no_winner_and_last_miss_is_correctable():
    match = game(("A",))
    for target in range(1, 7):
        if target == 5:
            match.play("D5")
        else:
            match.play("MISS")
        assert match.view.status is MatchStatus.LAEUFT
        match.advance()
    # 27 − 2 − 4 − 6 − 8 + 10 − 12 = 5; a miss on D7 then eliminates A.
    assert match.view.scores == {"A": 5}
    last = match.play("MISS")
    match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (MatchStatus.BEENDET, None, {"A": -9})
    assert match.correct(last.dart_id, "D7").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.scores == {"A": 19}
    match.advance()
    assert match.view.current_player == "A" and match.view.presentation["goal"] == "D8"


def test_twenty_rounds_and_highest_score_wins_then_correction_changes_winner():
    match = game(include_bull=0)
    for target in range(1, 21):
        match.play(f"D{target}")
        match.advance()
        last = match.play(f"D{target}")
        if target == 1:
            last = match.play("D1")
        assert match.view.status is MatchStatus.LAEUFT
        match.advance()
    assert match.view.scores == {"A": 447, "B": 449}
    assert match.view.status is MatchStatus.BEENDET and match.view.winner == "B"
    assert match.correct(last.dart_id, "MISS").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    assert match.view.scores["B"] == 409
    assert Match.replay(match.match.events).state() == match.view
    match.advance()
    assert match.view.scores == {"A": 447, "B": 369} and match.view.winner == "A"


def test_default_bull_round_counts_only_inner_bull_and_equal_scores_draw():
    match = game()
    for target in range(1, 21):
        for _ in range(2):
            match.play(f"D{target}")
            match.advance()
    assert match.view.presentation["goal"] == "Bull"
    for _ in range(2):
        darts = match.throws("S25", "D25", "D25")
        assert [dart.effect for dart in darts] == [0, 50, 50]
        match.advance()
    assert match.view.scores == {"A": 547, "B": 547}
    assert match.view.status is MatchStatus.BEENDET and match.view.winner is None


def test_correction_before_next_dart_reinstates_player_in_the_correct_round():
    match = game()
    for target in range(1, 5):
        match.advance()
        match.play(f"D{target}")
        match.advance()
    miss = match.play("MISS")
    match.advance()
    assert match.view.scores["A"] == -3 and match.view.current_player == "B"
    assert match.correct(miss.dart_id, "D5").status == "ACCEPTED"
    assert match.view.scores["A"] == 17 and match.view.current_player == "B"
    match.play("D5")
    match.advance()
    assert match.view.current_player == "A" and match.view.presentation["goal"] == "D6"


def test_correcting_elimination_preserves_confirmed_empty_visit_of_other_player():
    match = game()
    for target in range(1, 5):
        match.advance()
        if target == 1:
            match.play("D1")
        match.advance()
    miss = match.play("MISS")
    match.advance()
    b_visit = match.view.current_visit_id
    assert match.view.scores == {"A": -3, "B": 11}
    match.advance()
    a_visit = match.view.current_visit_id
    assert match.view.scores == {"A": -3, "B": 1}
    assert match.correct(miss.dart_id, "D5").status == "ACCEPTED"
    assert match.view.scores == {"A": 17, "B": 1}
    assert match.view.visit_phases[b_visit] is VisitPhase.FINAL
    assert match.view.current_visit_id == a_visit
    assert match.view.current_player == "A" and match.view.presentation["goal"] == "D6"
    assert Match.replay(match.match.events).state() == match.view
    match.advance()
    assert match.view.current_player == "B" and match.view.presentation["goal"] == "D6"


def test_eliminated_player_keeps_turn_and_only_own_darts_change_on_reinstatement():
    match = game()
    for target in range(1, 5):
        match.advance()
        match.play(f"D{target}")
        match.advance()
    miss = match.play("MISS")
    match.advance()
    match.play("D5")
    match.advance()
    assert match.view.current_player == "A"
    assert match.view.presentation["cards"]["A"]["detail"] == "Ausgeschieden"
    assert "Nächster Spieler" in match.view.presentation["turn_instruction"]
    ignored = match.play("D6")
    assert (ignored.effect, ignored.voided, ignored.score_after) == (0, True, -3)
    match.advance()
    assert match.view.scores["A"] == -3
    b_dart = match.play("D6")
    assert b_dart.effect == 12
    assert match.correct(miss.dart_id, "D5").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT
    rescored = next(dart for dart in match.view.darts if dart.dart_id == ignored.dart_id)
    assert (rescored.effect, rescored.voided, rescored.score_after) == (12, False, 29)
    assert match.view.darts[-1] == b_dart
    assert match.view.current_player == "B" and match.view.presentation["goal"] == "D6"
    assert Match.replay(match.match.events).state() == match.view
    assert match.correct(miss.dart_id, "MISS").status == "ACCEPTED"
    assert match.view.darts[-2:] == (ignored, b_dart)


@pytest.mark.parametrize("value", [-1, 2, True, "1", None])
def test_invalid_bull_option_rejected(client, value):
    with pytest.raises(ValueError):
        game(include_bull=value)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, "include_bull": value,
    }).status_code == 422


def test_api_describes_preview_and_bull_option(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["status"], spec["teams"], spec["bots"]) == ("freigegeben", False, False)
    assert spec["fields"][0]["name"] == "include_bull"
    assert spec["fields"][0]["default"] == 1
    assert [item["value"] for item in spec["fields"][0]["choices"]] == [0, 1]
