"""Swiss mit gesetzten Ergebnissen und über die Turnier-API."""

import json
from contextlib import closing
from datetime import datetime, timezone
from random import Random

import pytest

from localdarts.game import MatchStatus
from localdarts.storage import CorruptDatabaseError, EventStore, create_backup, restore_backup, verify_backup
from localdarts.storage.tournament_phases import overview
from localdarts.storage.tournaments import TournamentResult, rule_data
from test_server_support import SAME, client, clock, command, make_app, make_client, next_visit, ok  # noqa: F401
from test_tournament_builder import build, phase, win_leg
from test_tournaments import ROOT, detail, lineup, start


def new_matching_possible(seeds, history):
    if not seeds:
        return True
    first, *rest = seeds
    return any(tuple(sorted((first, second))) not in history
               and new_matching_possible(rest[:i] + rest[i + 1:], history)
               for i, second in enumerate(rest))


@pytest.mark.parametrize("count", range(3, 17))
def test_swiss_rounds_complete_without_avoidable_rematches(count):
    from localdarts.storage.swiss import pair_round

    threshold = max(1, (count - 1).bit_length() - 1)
    for seed in range(40):
        rng = Random(seed)
        records = {player: (0, 0) for player in range(1, count + 1)}
        byes, history = set(), {}
        for number in range(1, 2 * threshold):
            active = {p: (w, l) for p, (w, l) in records.items() if max(w, l) < threshold}
            if not active:
                break
            pairs = pair_round(active, byes, history)
            assert sorted(p for pair in pairs for p in pair if p is not None) == sorted(active)
            for record in set(active.values()):
                group = [p for p in active if active[p] == record]
                expected = max([p for p in group if p not in byes] or group)
                assert [a for a, b in pairs if b is None and active[a] == record] == (
                    [expected] if len(group) % 2 else []
                )
            playing = [p for a, b in pairs if b is not None for p in (a, b)]
            if any(tuple(sorted((a, b))) in history for a, b in pairs if b is not None):
                assert not new_matching_possible(playing, history)
            for a, b in pairs:
                if b is None:
                    byes.add(a)
                    winner, loser = a, None
                else:
                    history[tuple(sorted((a, b)))] = number
                    winner, loser = (a, b) if rng.getrandbits(1) else (b, a)
                w, l = records[winner]
                records[winner] = w + 1, l
                if loser is not None:
                    w, l = records[loser]
                    records[loser] = w, l + 1
        assert all(max(record) == threshold for record in records.values())


def test_swiss_crosses_records_before_repeating_and_prefers_older_rematch():
    from localdarts.storage.swiss import pair_round

    assert pair_round({1: (1, 0), 2: (1, 0), 3: (0, 1), 4: (0, 1)}, set(), {(1, 2): 1}) == [
        (1, 3), (2, 4),
    ]
    history = {(1, 2): 3, (3, 4): 3, (1, 3): 1, (2, 4): 1, (1, 4): 2, (2, 3): 2}
    assert pair_round(dict.fromkeys(range(1, 5), (2, 2)), set(), history) == [(1, 3), (2, 4)]


@pytest.mark.parametrize("count", range(3, 17))
def test_swiss_projection_finishes_and_ranks_qualifiers(count):
    rules = rule_data({"start_score": 2})
    for seed in range(5):
        rng = Random(seed)
        setup = {
            "tournament_id": "swiss", "participants": [{"name": str(p)} for p in range(1, count + 1)],
            "phases": [phase("swiss", first_round="random", draw_seed=seed, rules=rules,
                             best_of=1, record_best_of={})],
        }
        results, journal = {}, []
        expected = max(1, (count - 1).bit_length() - 1)
        for _ in range((2 * expected - 1) * (count // 2) + 1):
            current = overview(setup, journal, results.__getitem__)
            swiss = current["phases"][0]
            assert swiss["win_target"] == swiss["loss_limit"] == expected
            if current["status"] == "finished":
                break
            pair = next(p for p in current["pairings"] if p["pair_id"] == current["next_pairing_id"])
            names = tuple(map(str, pair["seeds"]))
            index = rng.getrandbits(1)
            mid = str(pair["pair_id"])
            results[mid] = TournamentResult(names, MatchStatus.BEENDET, names[index], legs=(1 - index, index))
            journal.append((0, pair["pair_id"], mid, json.dumps(pair["seeds"]), 1))
        assert current["status"] == "finished"
        standings = swiss["swiss_standings"]
        keys = [(-r["wins"], r["losses"], -r["buchholz"], r["seed"]) for r in standings]
        assert keys == sorted(keys)
        assert current["winner"] == standings[0]["seed"]
        assert all(max(r["wins"], r["losses"]) == expected for r in standings)
        with pytest.raises(CorruptDatabaseError, match="Best of"):
            index, pair_id, mid, seeds, _ = journal[-1]
            overview(setup, [*journal[:-1], (index, pair_id, mid, seeds, 3)], results.__getitem__)


def test_seeded_swiss_withdrawal_preserves_round_and_hands_off(client):
    tournament = build(client, 5, phase("swiss", first_round="seeded", starter="seeded"), phase())
    assert tournament["phases"][0]["win_target"] == tournament["phases"][0]["loss_limit"] == 2
    assert [row["seeds"] for row in tournament["pairings"]] == [[1, 2], [3, 4], [5, None]]
    url = f"{ROOT}/{tournament['tournament_id']}"
    assert client.post(f"{url}/withdraw", headers=SAME, json={"seed": 2}).status_code == 200
    state = detail(client, tournament)
    assert [(row["status"], row["winner"]) for row in state["pairings"]] == [
        ("forfeit", 1), ("ready", None), ("bye", 5),
    ]
    mid = start(client, state)
    assert win_leg(client, mid)["winner"] == "Spieler 3"
    state = detail(client, tournament)
    assert not any(2 in row["seeds"] for row in state["pairings"] if row["round"] > 1)
    for _ in range(12):
        if state["current_phase"] != 0:
            break
        win_leg(client, start(client, state))
        state = detail(client, tournament)
    assert state["current_phase"] == 1
    swiss, knockout = state["phases"]
    assert knockout["entrants"] == [r["seed"] for r in swiss["swiss_standings"] if r["status"] == "qualified"]
    assert 2 not in knockout["entrants"]


def test_single_swiss_qualifier_gets_knockout_win(client):
    tournament = build(client, 4, phase("swiss", first_round="seeded"), phase())
    url = f"{ROOT}/{tournament['tournament_id']}"
    win_leg(client, start(client, tournament))
    for seed in (1, 3):
        response = client.post(f"{url}/withdraw", headers=SAME, json={"seed": seed})
        assert response.status_code == 200
    result = detail(client, tournament)
    assert result["phases"][0]["swiss_standings"][0]["seed"] == 4
    assert result["phases"][1]["entrants"] == [4]
    assert result["status"] == "finished" and result["winner"] == 4


def test_group_phase_after_swiss_uses_actual_qualifiers(client):
    tournament = build(client, 4, phase("swiss", first_round="seeded"),
                       phase("groups", group_count=2, advance=1), phase())
    win_leg(client, start(client, tournament))
    win_leg(client, start(client, detail(client, tournament)))
    state = detail(client, tournament)
    assert state["current_phase"] == 1
    assert state["phases"][1]["group_count"] == 1
    assert len(state["pairings"]) == 1 and state["pairings"][0]["seeds"] == [1, 3]
    win_leg(client, start(client, state))
    state = detail(client, tournament)
    assert state["status"] == "finished" and state["winner"] == 1


def test_swiss_rejects_maximum_group_size_two_in_followup(client):
    # Bei Bo1 mit einer Siegschwelle von 1 qualifizieren sich hier drei Spieler.
    phases = [phase("swiss", first_round="seeded", win_target=1, loss_limit=1),
              phase("groups", group_size=2, advance=1)]
    response = client.post(ROOT, headers=SAME, json={"participants": lineup(6), "phases": phases})
    assert response.status_code == 422


def test_template_rejects_maximum_group_size_two_after_swiss(client):
    phases = [phase("swiss"), phase("groups", group_size=2, advance=1)]
    url = "/api/tournament-templates"
    response = client.post(url, headers=SAME, json={"name": "Swiss", "phases": phases})
    assert response.status_code == 422
    assert response.json()["detail"] == "invalid_request"
    phases[1]["group_size"] = 3
    assert client.post(url, headers=SAME, json={"name": "Swiss", "phases": phases}).status_code == 201


def test_swiss_rejects_stale_round_after_result_correction(client):
    tournament = build(client, 4, phase("swiss", first_round="seeded", win_target=2, loss_limit=2))
    win_leg(client, start(client, tournament))
    mid = start(client, detail(client, tournament))
    ended = win_leg(client, mid)
    previous = detail(client, tournament)
    pair_id = previous["next_pairing_id"]
    ok(command(client, mid, "correct_dart", dart_id=ended["darts"][-1]["dart_id"], segment="MISS",
               base_revision=ended["revision"]))
    ok(next_visit(client, mid))
    assert win_leg(client, mid)["winner"] == "Spieler 4"
    assert detail(client, tournament)["next_pairing_id"] == pair_id
    url = f"{ROOT}/{tournament['tournament_id']}/start"
    response = client.post(url, headers=SAME, json={"pair_id": pair_id, "expected_seeds": [1, 3]})
    assert response.status_code == 409
    current = client.post(url, headers=SAME, json={"pair_id": pair_id, "expected_seeds": [1, 4]})
    assert current.status_code == 201


def test_swiss_accepts_manual_bull_off_for_starter(client):
    tournament = build(client, 4, phase("swiss", first_round="seeded", starter="bull_off"))
    url = f"{ROOT}/{tournament['tournament_id']}/start"
    pair_id = tournament["next_pairing_id"]
    assert client.post(url, headers=SAME, json={"pair_id": pair_id}).status_code == 409
    response = client.post(url, headers=SAME, json={
        "pair_id": pair_id, "expected_seeds": [1, 2], "starter_seed": 2,
    })
    assert response.status_code == 201
    assert win_leg(client, response.json()["match_id"])["winner"] == "Spieler 2"


def test_swiss_bo3_seed_restart_and_backup(tmp_path, clock):
    swiss = phase("swiss", first_round="random", draw_seed=42, win_target=2, loss_limit=2,
                  record_best_of={"1-0": 3, "0-1": 3}, starter="seeded")
    with make_client(make_app(tmp_path, clock)) as client:
        tournament = build(client, 4, swiss)
        twin = build(client, 4, swiss)
        assert [p["seeds"] for p in tournament["pairings"]] == [p["seeds"] for p in twin["pairings"]]
        assert tournament["phases"][0]["draw_seed"] == 42
        for _ in range(2):
            state = detail(client, tournament)
            assert win_leg(client, start(client, state))["status"] == "BEENDET"
        state = detail(client, tournament)
        second_round = [p for p in state["pairings"] if p["round"] == 2]
        assert [p["best_of"] for p in second_round] == [3, 3]
        dropout = second_round[1]["seeds"][0]
        response = client.post(f"{ROOT}/{tournament['tournament_id']}/withdraw", headers=SAME,
                               json={"seed": dropout})
        assert response.status_code == 200
        match = start(client, state)
        assert win_leg(client, match)["status"] != "BEENDET"
        before = detail(client, tournament)
        assert before["active_match_id"] == match
        assert before["withdrawn"] == [dropout]
    with make_client(make_app(tmp_path, clock)) as client:
        assert detail(client, tournament) == before
    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        assert store.schema_version() == 6
    bundle = create_backup(tmp_path / "localdarts.db", tmp_path / "swiss-backup",
                           now=datetime.now(timezone.utc), reason="manual").path
    assert verify_backup(bundle).ok
    target = tmp_path / "restored"
    target.mkdir()
    restore_backup(bundle, target)
    with make_client(make_app(target, clock)) as client:
        assert detail(client, tournament) == before


@pytest.mark.parametrize("options", [
    {"win_target": 0}, {"loss_limit": 17}, {"record_best_of": {"2-0": 3}, "win_target": 2},
    {"record_best_of": {"0-0": 2}}, {"first_round": "seeded", "draw_seed": 1},
])
def test_swiss_rejects_invalid_settings(client, options):
    response = client.post(ROOT, headers=SAME, json={"participants": lineup(5), "phases": [phase("swiss", **options)]})
    assert response.status_code == 422
