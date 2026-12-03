"""D1+ mit gesetzten Partieergebnissen."""

import pytest

from localdarts.game import MatchStatus
from localdarts.storage.tournament_phases import overview
from localdarts.storage.tournaments import TournamentResult
from test_server_support import client, clock  # noqa: F401
from test_tournament_builder import build, phase


def test_group_size_and_snake(client):
    tournament = build(client, 10, phase("groups", group_size=4, advance=1), phase())
    group_phase = tournament["phases"][0]
    assert group_phase["group_count"] == 3
    assert group_phase["group_size"] == 4
    assert [[row["seed"] for row in group["standings"]] for group in group_phase["groups"]] == [
        [1, 6, 7], [2, 5, 8], [3, 4, 9, 10],
    ]


def test_old_group_pairing_numbers_keep_their_meaning(client):
    tournament = build(client, 8, phase("groups", group_count=2, advance=2), phase())
    setup = client.app.state.matches.store.tournament_setup(tournament["tournament_id"])
    setup.pop("snake", None)
    old = overview(setup, [], {})
    assert old["pairings"][0]["seeds"] == (1, 3)
    assert tournament["pairings"][0]["seeds"] == [1, 4]


@pytest.mark.parametrize("count", range(3, 17))
def test_knockout_protects_top_seeds_and_gives_them_byes(client, count):
    tournament = build(client, count, phase())
    rows = tournament["pairings"]
    first = [row for row in rows if row["round"] == 1]
    byes = 2 ** (count - 1).bit_length() - count
    assert sorted(row["winner"] for row in first if row["status"] == "bye") == list(range(1, byes + 1))
    half = len(first) // 2
    assert any(1 in row["seeds"] for row in first[:half])
    assert any(2 in row["seeds"] for row in first[half:])


def test_group_table_names_the_deciding_criteria():
    from localdarts.storage.tournament_phases import group_standings

    games = [
        {"seeds": (1, 2), "score": (3, 2), "winner": 1},
        {"seeds": (1, 3), "score": (0, 3), "winner": 3},
        {"seeds": (2, 3), "score": (3, 0), "winner": 2},
    ]
    rows, _ = group_standings([1, 2, 3], games)
    assert [(row["seed"], row.get("decided_by")) for row in rows] == [(2, "difference"), (3, "difference"), (1, "difference")]


def test_third_place_controls_completion_and_statistics(client):
    tournament = build(client, 4, phase(third_place=True))
    store = client.app.state.matches.store
    setup = store.tournament_setup(tournament["tournament_id"])
    results = {}
    journal = []
    current = overview(setup, journal, results.__getitem__)
    for pair_id, winner, score, points, darts in [
        (2, 1, (1, 0), (60, 10), (3, 3)),
        (3, 2, (1, 0), (60, 20), (6, 3)),
        (1, 2, (0, 1), (45, 50), (3, 3)),
        (16, 3, (0, 1), (10, 60), (3, 3)),
    ]:
        assert current["next_pairing_id"] == pair_id
        pair = next(row for row in current["pairings"] if row["pair_id"] == pair_id)
        name = f"Spieler {winner}"
        names = tuple(f"Spieler {seed}" for seed in pair["seeds"])
        results[str(pair_id)] = TournamentResult(names, MatchStatus.BEENDET, name, legs=score,
                                                 points=points, darts=darts)
        journal.append((0, pair_id, str(pair_id), str(list(pair["seeds"])), 1))
        current = overview(setup, journal, results.__getitem__)
        if pair_id == 1:
            assert current["status"] == "active"
            assert current["winner"] is None
    assert current["status"] == "finished"
    assert current["winner"] == 2
    assert [(row["seed"], row["place"], row["wins"], row["legs"], row["average"])
            for row in current["standings"]] == [
        (2, 1, 2, 2, 36.67), (1, 2, 1, 1, 52.5), (3, 3, 1, 1, 40.0), (4, 4, 0, 0, 10.0),
    ]


def test_third_place_with_one_semifinal_loser(client):
    tournament = build(client, 3, phase(third_place=True))
    setup = client.app.state.matches.store.tournament_setup(tournament["tournament_id"])
    journal = [(0, 3, "semi", "[2,3]", 1), (0, 1, "final", "[1,2]", 1)]
    results = {
        "semi": TournamentResult(("Spieler 2", "Spieler 3"), MatchStatus.BEENDET, "Spieler 2", (1, 0)),
        "final": TournamentResult(("Spieler 1", "Spieler 2"), MatchStatus.BEENDET, "Spieler 1", (1, 0)),
    }
    current = overview(setup, journal, results.__getitem__)
    assert [(row["seed"], row["place"]) for row in current["standings"]] == [(1, 1), (2, 2), (3, 3)]
    assert not any(row.get("third_place") for row in current["pairings"])
