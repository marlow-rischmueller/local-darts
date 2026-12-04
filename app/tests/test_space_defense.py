"""Weltraum-Abwehr am öffentlichen Spielvertrag."""

from math import hypot

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus


def space(players=("A", "B"), match_id="weltraum-beispiel"):
    return GameDriver(MatchConfig(match_id, players, rules_version="space-defense-v1"))


def attackers(game):
    return game.view.presentation["arcade"]["attackers"]


def result(game):
    return game.view.presentation["cooperative"]


def test_shared_attackers_move_once_per_round_and_triple_always_hits():
    game = space()
    assert [(a["segment"], a["stage"]) for a in attackers(game)] == [(18, 1), (5, 1)]
    assert 162 < hypot(attackers(game)[0]["x"], attackers(game)[0]["y"]) < 170
    assert game.play("S18").effect == "Daneben"
    assert game.play("T18").effect == "Angreifer zerstört · 10 Punkte"
    game.advance()
    assert game.view.current_player == "B"
    assert [(a["segment"], a["stage"]) for a in attackers(game)] == [(5, 1)]
    assert game.view.scores == {"A": 10, "B": 10}
    game.advance()
    assert [(a["segment"], a["stage"]) for a in attackers(game)] == [(5, 2), (14, 1), (16, 1), (15, 1)]
    assert game.play("S5").effect == "Angreifer zerstört · 20 Punkte"
    assert game.view.scores == {"A": 30, "B": 30}
    assert Match.replay(game.match.events).state() == game.view


def test_lives_limit_round_limit_and_survival():
    game = space(("A",))
    for _ in range(4):
        assert len(attackers(game)) <= 6
        game.advance()
    assert result(game) == {"points": 0, "lives": 1, "round": 5, "outcome": None}
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner is None
    assert result(game) == {"points": 0, "lives": 0, "round": 6, "outcome": "Basis verloren"}

    game = space(tuple("ABCD"))
    points = 0
    for number in range(1, 16):
        wave = attackers(game)
        assert len(wave) == min(number + 1, 6)
        for player in "ABCD":
            assert game.view.current_player == player
            for target in wave[:3]:
                game.play(f"T{target['segment']}")
                points += 10
            wave = wave[3:]
            game.advance()
    assert game.view.status is MatchStatus.BEENDET and game.view.winner is None
    assert result(game) == {"points": points, "lives": 3, "round": 15, "outcome": "Basis verteidigt"}
    assert game.record("T20").reason == "match_finished"


def test_historical_correction_moves_end_and_voids_later_darts_until_restored():
    game = space(("A",))
    game.advance()
    early, *_ = game.throws("D14", "D16", "D15")
    for _ in range(4):
        game.advance()
    assert result(game)["round"] == 6 and result(game)["lives"] == 1
    oldest = [a for a in attackers(game) if a["stage"] == 4]
    assert len(oldest) >= 2
    target = oldest[0]
    end = game.play(f"T{target['segment']}")
    assert end.effect == "Angreifer zerstört · 40 Punkte"
    final = game.view.current_visit_id
    game.advance()
    assert result(game) == {"points": 70, "lives": 0, "round": 7, "outcome": "Basis verloren"}
    assert game.correct(early.dart_id, "MISS").status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.current_visit_id == final
    assert game.view.darts[-1].voided and game.view.darts[-1].score_after == 20
    assert game.record("T20").status == "REJECTED"
    assert result(game) == {"points": 20, "lives": 0, "round": 6, "outcome": None}
    assert game.match.statistics()["cooperative"] == result(game)
    game.advance()
    assert game.view.status is MatchStatus.BEENDET and result(game)["round"] == 6
    assert game.correct(early.dart_id, "D14").status == "ACCEPTED"
    assert not game.view.darts[-1].voided
    game.advance()
    assert result(game)["points"] == 70 and result(game)["round"] == 7
    assert Match.replay(game.match.events).state() == game.view


def test_inner_single_position_can_reopen_finished_round():
    game = space(("A",))
    for _ in range(3):
        game.advance()
    miss = game.play("S18")
    assert miss.effect == "Daneben"
    location = next(a for a in attackers(game) if a["segment"] == 18)
    position = (location["x"], location["y"])
    game.advance()
    game.advance()
    final = game.view.current_visit_id
    assert game.view.status is MatchStatus.BEENDET
    assert game.correct(miss.dart_id, "S18", position=position).status == "ACCEPTED"
    assert game.view.status is MatchStatus.LAEUFT and game.view.current_visit_id == final
    assert game.view.darts[0].effect == "Angreifer zerstört · 40 Punkte"
    assert Match.replay(game.match.events).state() == game.view
