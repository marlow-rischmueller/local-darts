"""D1+ mit gesetzten Partieergebnissen."""

import pytest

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
    from localdarts.storage.tournament_phases import overview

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
