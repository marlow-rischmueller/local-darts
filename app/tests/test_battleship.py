"""Flotten, Wertung und Korrekturen von Schiffe versenken."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.modes import battleship
from localdarts.game.modes._arcade import BOARD_SECTORS, ring_point
from localdarts.game.state import VisitPhase


VERSION = "battleship-v1"


def game(difficulty="EINFACH", players=("A", "B"), match_id="schiffe-beispiel"):
    return GameDriver(MatchConfig(match_id, players, rules_version=VERSION, difficulty=difficulty))


def fleet(g, player="B"):
    config = MatchConfig.from_data(g.match.events[0].to_dict()["data"])
    return battleship.BattleshipRules(config).fleets[player]


def board(g, player="B"):
    return next(fleet for fleet in g.view.presentation["battleship"]["fleets"] if fleet["owner"] == player)


def fields(g, player="B"):
    return {(field["segment"], field["stage"]): field["status"] for field in board(g, player)["fields"]}


def throw_at(g, field):
    number, stage = field
    return g.play(f"{'DSTS'[stage - 1]}{number}", position=ring_point(number, stage))


@pytest.mark.parametrize("level,sizes", [("EINFACH", [4, 3, 2]), ("SCHWER", [4, 3, 3, 2, 2]), ("EXPERTE", [4, 3, 3, 2, 2])])
def test_fleets_reproducible_hidden_and_without_overlap(level, sizes):
    g = game(level, players=("A", "B", "C", "D"))
    assert [entry["owner"] for entry in g.view.presentation["battleship"]["fleets"]] == list("ABCD")
    for player in "ABCD":
        ships = fleet(g, player)
        assert not fields(g, player) and not board(g, player)["sunk"]
        assert ships == fleet(game(level, players=(player,)), player)
        assert ships != fleet(game(level, players=(player,), match_id="andere-partie"), player)
        assert [len(ship) for ship in ships] == sizes
        assert len(set().union(*ships)) == sum(sizes)
        for ship in ships:
            numbers = {n for n, _ in ship}
            if level == "EINFACH":
                assert {ring for _, ring in ship} == {0}
                cycle = BOARD_SECTORS * 2
                assert any(set(cycle[i:i + len(ship)]) == numbers for i in range(20))
            else:
                assert len(numbers) == 1
                assert all(1 <= stage <= 4 for _, stage in ship)
        if level != "EINFACH":
            assert len({n for ship in ships for n, _ in ship}) == 5
    assert fleet(g, "B") != fleet(g, "A")


def test_default_and_target_order_including_solo():
    g = GameDriver(MatchConfig("standard", tuple("ABC"), rules_version=VERSION))
    assert MatchConfig.from_data(g.match.events[0].to_dict()["data"]).difficulty.name == "EINFACH"
    for target in "BCA":
        assert g.view.presentation["battleship"]["target"] == target
        g.advance()
    solo = game(players=("A",))
    assert solo.view.presentation["battleship"]["target"] == "A"


def test_easy_single_double_and_triple():
    g = game()
    ship = fleet(g)[0]
    all_cells = set().union(*fleet(g))
    number = min(n for n, _ in ship if n not in (20, 5))
    g.throws(f"S{number}", f"S{number}", f"D{number}")
    assert g.view.scores == {"A": 1, "B": 0}
    assert not fields(g, "A")
    index = BOARD_SECTORS.index(number)
    for adjacent in (BOARD_SECTORS[index - 1], BOARD_SECTORS[(index + 1) % 20]):
        assert fields(g)[adjacent, 0] == ("revealed" if (adjacent, 0) in all_cells else "water")
    g.advance()
    g.advance()
    g.play(f"T{number}")
    assert g.view.scores["A"] == 4
    assert all(fields(g)[cell] == "sunk" for cell in ship)
    assert board(g)["sunk"] == ["Schlachtschiff"]


@pytest.mark.parametrize("level", ["SCHWER", "EXPERTE"])
def test_split_rings_use_field_and_position_and_require_each_part(level):
    g = game(level)
    number = min(fleet(g)[0])[0]
    inner = g.play(f"S{number}", position=ring_point(number, 4))
    g.play(f"T{number}", position=ring_point(number, 1))
    g.play(f"S{number}")
    assert fields(g) == {(number, stage): "hit" for stage in (2, 3, 4)}
    assert g.view.scores["A"] == 1 and not board(g)["sunk"]
    assert g.correct(inner.dart_id, f"S{number}").status == "ACCEPTED"
    assert (number, 4) not in fields(g)
    assert g.correct(inner.dart_id, f"S{number}", position=ring_point(number, 4)).status == "ACCEPTED"
    g.advance()
    g.advance()
    g.play(f"D{number}")
    assert g.view.scores["A"] == 1 and board(g)["sunk"] == ["Schlachtschiff"]


@pytest.mark.parametrize("level", ["SCHWER", "EXPERTE"])
def test_only_hard_sights_a_ship_and_only_hard_has_bull_help(level):
    g = game(level)
    ship = fleet(g)[-1]
    number = next(iter(ship))[0]
    free = next(stage for stage in range(1, 5) if (number, stage) not in ship)
    sighting = throw_at(g, (number, free))
    assert sighting.effect == ("Schiff gesichtet" if level == "SCHWER" else "Wasser")
    assert fields(g).get((number, 0)) == ("sighted" if level == "SCHWER" else None)
    assert fields(g)[number, free] == "water"
    g.throws("S25", "D25")
    revealed = {cell for cell, status in fields(g).items() if status == "revealed"}
    assert len(revealed) == (2 if level == "SCHWER" else 0)
    assert revealed <= set().union(*fleet(g))
    assert g.view.scores["A"] == 0
    assert Match.replay(g.match.events).state() == g.view


def test_easy_bull_reveals_distinct_fields_without_scoring_and_miss_changes_nothing():
    g = game()
    g.throws("S25", "D25", "MISS")
    assert len(fields(g)) == 2 and set(fields(g).values()) == {"revealed"}
    assert fields(g).keys() <= set().union(*fleet(g))
    assert g.view.scores["A"] == 0
    assert Match.replay(g.match.events).state() == g.view


def test_easy_double_reveals_neighbours_across_the_twenty_boundary():
    g = game(match_id="mode-contract")
    g.play("D20")
    assert fields(g) == {(20, 0): "hit", (5, 0): "revealed", (1, 0): "revealed"}
    assert g.view.scores["A"] == 1


def test_win_moved_within_a_visit_voids_the_later_dart_and_adjusts_solo_count():
    g = game(players=("A",))
    attacks = [f"T{min(ship)[0]}" for ship in fleet(g, "A")]
    g.throws(*attacks[:2])
    g.advance()
    miss, last = g.throws("MISS", attacks[-1])
    g.advance()
    assert g.view.presentation["battleship"]["darts_to_sink"] == 4
    assert g.correct(miss.dart_id, attacks[-1]).status == "ACCEPTED"
    assert g.view.darts[-1].dart_id == last.dart_id and g.view.darts[-1].voided
    g.advance()
    assert g.view.presentation["battleship"]["darts_to_sink"] == 3
    assert Match.replay(g.match.events).state() == g.view


@pytest.mark.parametrize("level", ["EINFACH", "SCHWER", "EXPERTE"])
@pytest.mark.parametrize("earlier,winner", [(True, "B"), (False, "A")])
def test_round_limit_prefers_first_to_reach_tied_score(level, earlier, winner):
    g = game(level)
    g.advance()
    if earlier:
        target = min(fleet(g, "A")[0])
        if level == "EINFACH":
            g.play(f"S{target[0]}")
        else:
            throw_at(g, target)
    g.advance()
    if earlier:
        target = min(fleet(g)[0])
        if level == "EINFACH":
            g.play(f"S{target[0]}")
        else:
            throw_at(g, target)
    g.advance()
    for _ in range(36):
        g.advance()
    assert g.view.status is MatchStatus.LAEUFT and g.view.current_player == "B"
    g.advance()
    assert g.view.status is MatchStatus.BEENDET and g.view.winner == winner


def test_earlier_win_voids_later_darts_and_correction_can_restore_them():
    g = game()
    attacks = [[f"T{min(ship)[0]}" for ship in fleet(g, player)] for player in ("B", "A")]
    last = g.throws(*attacks[0][:2], "MISS")[-1]
    g.advance()
    g.throws(*attacks[1])
    assert g.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    g.advance()
    assert g.view.winner == "B"
    assert g.correct(last.dart_id, attacks[0][-1]).status == "ACCEPTED"
    assert g.view.status is MatchStatus.LAEUFT and all(dart.voided for dart in g.view.darts[3:])
    assert g.view.scores == {"A": 9, "B": 0} and not fields(g, "A")
    g.advance()
    assert g.view.winner == "A" and Match.replay(g.match.events).state() == g.view
    assert g.correct(last.dart_id, "MISS").status == "ACCEPTED"
    assert not any(dart.voided for dart in g.view.darts)
    g.advance()
    assert g.view.winner == "B" and Match.replay(g.match.events).state() == g.view


def test_easy_example_and_position_only_correction_keeps_result():
    g = game()
    _, _, last = g.throws("T9", "T1", "T3")
    assert g.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    g.advance()
    assert g.view.winner == "A" and g.view.scores == {"A": 9, "B": 0}
    assert g.correct(last.dart_id, "T3", position=ring_point(3, 4)).status == "ACCEPTED"
    assert g.view.status is MatchStatus.BEENDET and g.view.winner == "A"


@pytest.mark.parametrize("level", ["SCHWER", "EXPERTE"])
def test_solo_finish_counts_darts_and_reopens_when_corrected_to_other_single(level):
    g = game(level, players=("A",))
    cells = set().union(*fleet(g, "A"))
    final = next(field for field in sorted(cells) if field[1] == 4 and (field[0], 2) in cells)
    for index, field in enumerate([*sorted(cells - {final}), final]):
        last = throw_at(g, field)
        if index % 3 == 2:
            g.advance()
    assert g.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    g.advance()
    assert g.view.winner == "A" and g.view.presentation["battleship"]["darts_to_sink"] == 14
    assert "14 Darts" in g.view.presentation["cards"]["A"]["detail"]
    assert g.correct(last.dart_id, f"S{final[0]}").status == "ACCEPTED"
    assert g.view.status is MatchStatus.LAEUFT and g.view.winner is None
    assert g.view.presentation["battleship"]["darts_to_sink"] is None
    assert Match.replay(g.match.events).state() == g.view
