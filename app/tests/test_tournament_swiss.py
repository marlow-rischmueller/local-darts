"""Swiss mit gesetzten Ergebnissen und über die Turnier-API."""

from contextlib import closing
from datetime import datetime, timezone
from random import Random

import pytest

from localdarts.storage import EventStore, create_backup, restore_backup, verify_backup
from test_server_support import SAME, client, clock, make_app, make_client  # noqa: F401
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
        assert [p["best_of"] for p in state["pairings"] if p["round"] == 2] == [3, 3]
        match = start(client, state)
        assert win_leg(client, match)["status"] != "BEENDET"
        before = detail(client, tournament)
        assert before["active_match_id"] == match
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
