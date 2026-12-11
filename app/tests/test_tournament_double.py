"""Double Elimination mit gesetzten Ergebnissen und über das Turnierjournal."""

import json
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from random import Random

import pytest

from localdarts.game import MatchStatus
from localdarts.storage import EventStore, create_backup, restore_backup, verify_backup
from localdarts.storage.tournament_phases import loser, overview
from localdarts.storage.tournaments import TournamentResult, rule_data
from test_server_support import SAME, client, clock, make_app, make_client  # noqa: F401
from test_tournament_builder import build, phase, win_leg
from test_tournaments import ROOT, detail, lineup, start


@pytest.mark.parametrize("count", range(3, 17))
def test_double_projection(count):
    setup = {
        "tournament_id": "double",
        "participants": [{"name": str(seed)} for seed in range(1, count + 1)],
        "phases": [phase("double_elimination", rules=rule_data({"start_score": 2}), best_of=1,
                         round_best_of={}, loser_round_best_of={})],
    }
    for seed in range(12):
        rng = Random(seed)
        journal, results, losses = [], {}, Counter()
        for _ in range(2 * count - 1):
            state = overview(setup, journal, results.__getitem__)
            if state["status"] == "finished":
                break
            row = next(p for p in state["pairings"] if p["pair_id"] == state["next_pairing_id"])
            first, second = row["seeds"]
            expected_losses = {"winner": (0, 0), "loser": (1, 1), "final": (0, 1)}
            assert (losses[first], losses[second]) == expected_losses[row["bracket"]]
            i = rng.getrandbits(1)
            mid = str(row["pair_id"])
            names = tuple(map(str, row["seeds"]))
            results[mid] = TournamentResult(names, MatchStatus.BEENDET, names[i], legs=(1 - i, i))
            journal.append((0, row["pair_id"], mid, json.dumps(row["seeds"]), 1))
            losses[row["seeds"][1 - i]] += 1
        assert state["status"] == "finished"
        assert len(journal) == 2 * count - 2
        final, = [p for p in state["pairings"] if p["bracket"] == "final"]
        rows = state["standings"]
        assert sorted(row["seed"] for row in rows) == list(range(1, count + 1))
        assert [row["seed"] for row in rows[:2]] == [final["winner"], loser(final)]
        assert [row["place"] for row in rows[:2]] == [1, 2]
        assert state["winner"] == final["winner"]
        assert losses[state["winner"]] in (0, 1)
        assert all(losses[row["seed"]] == 2 for row in rows[2:])
        # Ohne Reset kann der Sieger des Winner Brackets im Finale erstmals verlieren.
        assert losses[loser(final)] == (1 if final["winner"] == final["seeds"][1] else 2)
        losing_round = {loser(p): p["round"] for p in state["pairings"] if p["bracket"] == "loser" and loser(p)}
        rounds = [losing_round[row["seed"]] for row in rows[2:]]
        assert rounds == sorted(rounds, reverse=True)
        assert [row["place"] for row in rows[2:]] == [3 + rounds.index(number) for number in rounds]


def test_double_crosses_second_round_drops(client):
    tournament = build(client, 8, phase("double_elimination"))
    state = tournament
    for _ in range(12):
        pair = next(p for p in state["pairings"] if p["pair_id"] == state["next_pairing_id"])
        if pair["bracket"] == "final":
            break
        win_leg(client, start(client, state))
        state = detail(client, tournament)
    upper_round = [p for p in state["pairings"] if p["bracket"] == "winner" and p["round"] == 2]
    lower_round = [p for p in state["pairings"] if p["bracket"] == "loser" and p["round"] == 2]
    assert [row["sources"] for row in lower_round] == [
        [[17, "winner"], [3, "loser"]], [[18, "winner"], [2, "loser"]],
    ]
    assert [row["seeds"][1] for row in lower_round] == [loser(row) for row in reversed(upper_round)]
    for row in state["pairings"]:
        if row["bracket"] == "loser" and row["round"] == 2:
            assert set(row["seeds"]).isdisjoint({None})
            previous = [p for p in state["pairings"] if p["bracket"] == "winner" and p["status"] == "finished"]
            assert set(row["seeds"]) not in [set(p["seeds"]) for p in previous]


def test_double_rejects_stale_displayed_seeds(client):
    tournament = build(client, 3, phase("double_elimination"))
    win_leg(client, start(client, tournament))
    state = detail(client, tournament)
    pair_id = state["next_pairing_id"]
    seeds = next(p["seeds"] for p in state["pairings"] if p["pair_id"] == pair_id)
    url = f"{ROOT}/{tournament['tournament_id']}/start"
    assert client.post(url, headers=SAME, json={
        "pair_id": pair_id, "expected_seeds": seeds[::-1],
    }).status_code == 409
    assert client.post(url, headers=SAME, json={
        "pair_id": pair_id, "expected_seeds": seeds,
    }).status_code == 201


def test_two_swiss_qualifiers_play_one_grand_final_without_reset(client):
    tournament = build(client, 4, phase("swiss", first_round="seeded", win_target=1, loss_limit=1),
                       phase("double_elimination"))
    for _ in range(2):
        win_leg(client, start(client, tournament))
    state = detail(client, tournament)
    assert state["current_phase"] == 1
    assert state["phases"][1]["entrants"] == [1, 3]
    win_leg(client, start(client, state))
    state = detail(client, tournament)
    final = next(row for row in state["pairings"] if row["pair_id"] == state["next_pairing_id"])
    assert (final["phase_index"], final["bracket"], final["seeds"]) == (1, "final", [1, 3])
    win_leg(client, start(client, state), player="Spieler 3")
    state = detail(client, tournament)
    assert (state["status"], state["winner"], state["next_pairing_id"]) == ("finished", 3, None)
    assert [(row["seed"], row["place"]) for row in state["standings"][:2]] == [(3, 1), (1, 2)]


def test_double_template_keeps_round_settings(client):
    options = dict(starter="random", round_best_of={"4": 3}, loser_round_best_of={"6": 5}, final_best_of=7)
    url = "/api/tournament-templates"
    response = client.post(url, headers=SAME, json={"name": "Freitag", "phases": [phase("double_elimination", **options)]})
    assert response.status_code == 201, response.text
    saved = client.get(f"{url}/{response.json()['id']}").json()["phases"][0]
    assert saved == phase("double_elimination", rules=rule_data({"start_score": 2}), **options)
    tournament = build(client, 16, saved)
    assert next(row for row in tournament["pairings"] if row["bracket"] == "final")["best_of"] == 7


@pytest.mark.parametrize("phases", [
    [phase("double_elimination"), phase("groups")],
    [phase("double_elimination", round_best_of={"4": 3})],
    [phase("double_elimination", loser_round_best_of={"3": 3})],
    [phase("double_elimination", final_best_of=2)],
    [phase("double_elimination", third_place=True)],
])
def test_rejects_invalid_double_setup(client, phases):
    assert client.post(ROOT, headers=SAME, json={"participants": lineup(4), "phases": phases}).status_code == 422


def test_double_withdrawal_bull_off_and_backup(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as client:
        tournament = build(client, 5, phase("double_elimination", starter="bull_off",
                                            round_best_of={"2": 3}, loser_round_best_of={"2": 5},
                                            final_best_of=7))
        url = f"{ROOT}/{tournament['tournament_id']}"
        initial = next(row for row in tournament["pairings"] if row["pair_id"] == tournament["next_pairing_id"])
        first, second = initial["seeds"]
        assert client.post(f"{url}/start", headers=SAME, json={"pair_id": initial["pair_id"]}).status_code == 409
        response = client.post(f"{url}/start", headers=SAME, json={
            "pair_id": initial["pair_id"], "expected_seeds": [first, second], "starter_seed": second,
        })
        assert response.status_code == 201
        assert win_leg(client, response.json()["match_id"])["winner"] == f"Spieler {second}"
        assert client.post(f"{url}/withdraw", headers=SAME, json={"seed": first}).status_code == 200
        before = detail(client, tournament)
        assert before["withdrawn"] == [first]
        assert before["status"] == "active"
        assert {p["best_of"] for p in before["pairings"] if p["bracket"] == "winner" and p["round"] == 2} == {3}
        assert {p["best_of"] for p in before["pairings"] if p["bracket"] == "loser" and p["round"] == 2} == {5}
        assert next(p for p in before["pairings"] if p["bracket"] == "final")["best_of"] == 7
    with make_client(make_app(tmp_path, clock)) as client:
        assert detail(client, tournament) == before
    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        assert store.schema_version() == 6
    bundle = create_backup(tmp_path / "localdarts.db", tmp_path / "double-backup",
                           now=datetime.now(timezone.utc), reason="manual").path
    assert verify_backup(bundle).ok
    target = tmp_path / "restored"
    target.mkdir()
    restore_backup(bundle, target)
    with make_client(make_app(target, clock)) as client:
        assert detail(client, tournament) == before
