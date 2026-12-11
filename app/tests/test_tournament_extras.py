"""D1+ mit gesetzten Partieergebnissen."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import pytest

from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.storage import EventStore, StorageError, create_backup, restore_backup, verify_backup
from localdarts.storage import backup, store as storage
from localdarts.storage.tournament_phases import overview
from localdarts.storage.tournaments import TournamentMatch, TournamentResult, pairing_config, rule_data
from test_server_support import SAME, client, clock, make_app, make_client  # noqa: F401
from test_tournament_builder import build, phase
from test_tournaments import ROOT, detail
from test_backup import refresh_checksum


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


def withdraw(client, tournament, seed):
    return client.post(f"{ROOT}/{tournament['tournament_id']}/withdraw", headers=SAME, json={"seed": seed})


def test_withdrawal_is_append_only_and_survives_restart_and_restore(tmp_path, clock):
    db = tmp_path / "live" / "localdarts.db"
    with make_client(make_app(db.parent, clock)) as client:
        tournament = build(client, 4, phase("groups", group_count=2, advance=1, best_of=3), phase())
        before = create_backup(db, tmp_path / "before", now=datetime.now(timezone.utc), reason="manual").path
        response = withdraw(client, tournament, 1)
        assert response.status_code == 200
        assert backup.changed_since_backup(db, before, {})
        assert response.json()["withdrawn"] == [1]
        assert withdraw(client, tournament, 1).json() == response.json()
        assert withdraw(client, tournament, 5).status_code == 422
        assert next(row for row in response.json()["pairings"] if row["group"] == 1)["score"] == [0, 2]
        mid = client.post(f"{ROOT}/{tournament['tournament_id']}/start", headers=SAME,
                          json={"pair_id": response.json()["next_pairing_id"]})
        assert mid.status_code == 201
        assert withdraw(client, tournament, 2).status_code == 409
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM tournament_withdrawals").fetchone() == (1,)
        for sql in ("UPDATE tournament_withdrawals SET seed=2", "DELETE FROM tournament_withdrawals",
                    "INSERT OR REPLACE INTO tournament_withdrawals SELECT * FROM tournament_withdrawals"):
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                conn.execute(sql)
    generation = create_backup(db, tmp_path / "backup", now=datetime.now(timezone.utc), reason="manual").path
    assert verify_backup(generation).ok
    restored = tmp_path / "restore"
    restore_backup(generation, restored)
    with make_client(make_app(restored, clock)) as client:
        assert detail(client, tournament)["withdrawn"] == [1]
    with closing(sqlite3.connect(generation / "localdarts.db")) as conn, conn:
        conn.execute("INSERT INTO tournament_withdrawals (tournament_id, seed, after_entries) VALUES (?, 2, 1)",
                     (tournament["tournament_id"],))
    refresh_checksum(generation, "localdarts.db")
    verdict = verify_backup(generation)
    assert not verdict.ok and any("ungültige Aufgabe" in problem for problem in verdict.problems)


def test_withdrawals_keep_settled_walkovers_and_later_phase_pairings(client):
    tournament = build(client, 4, phase("groups", group_count=2, advance=1), phase())
    one = withdraw(client, tournament, 1).json()
    assert one["pairings"][0]["winner"] == 4
    two = withdraw(client, tournament, 4).json()
    assert two["pairings"][0]["winner"] == 4
    assert all(row["withdrawn"] for row in two["phases"][0]["groups"][0]["standings"])
    three = withdraw(client, tournament, 2).json()
    assert three["current_phase"] == 1
    assert three["status"] == "finished"
    assert three["winner"] == 3
    assert three["phases"][0]["pairings"][0]["winner"] == 4


def test_withdrawal_after_aborted_tiebreak_keeps_previous_attempt(client):
    tournament = build(client, 3, phase("groups", advance=2), phase())
    setup = client.app.state.matches.store.tournament_setup(tournament["tournament_id"])
    journal = [(0, 1, "ab", "[1,2]", 1), (0, 2, "ac", "[1,3]", 1),
               (0, 3, "bc", "[2,3]", 1), (0, 5001, "bull", "[1,2,3]", 0)]
    results = {
        "ab": TournamentResult(("Spieler 1", "Spieler 2"), MatchStatus.BEENDET, "Spieler 1", (1, 0)),
        "ac": TournamentResult(("Spieler 1", "Spieler 3"), MatchStatus.BEENDET, "Spieler 3", (0, 1)),
        "bc": TournamentResult(("Spieler 2", "Spieler 3"), MatchStatus.BEENDET, "Spieler 2", (1, 0)),
        "bull": TournamentResult(("Spieler 1", "Spieler 2", "Spieler 3"), MatchStatus.ABGEBROCHEN, None),
        "retry": TournamentResult(("Spieler 2", "Spieler 3"), MatchStatus.BEENDET, "Spieler 3",
                                  order=("Spieler 3", "Spieler 2")),
    }
    after = overview(setup, journal, results.__getitem__, [(1, 4)])
    last = after["pairings"][-1]
    assert (last["match_id"], last["locked"], last["seeds"]) == ("bull", True, (2, 3))
    assert after["next_tiebreak_id"] == 5001
    journal.append((0, 5001, "retry", "[2,3]", 0))
    after = overview(setup, journal, results.__getitem__, [(1, 4)])
    assert after["current_phase"] == 1
    assert after["phases"][1]["entrants"] == [3, 2]


def test_finalists_cannot_withdraw_during_the_placement_match_window(client):
    tournament = build(client, 4, phase(third_place=True))
    setup = client.app.state.matches.store.tournament_setup(tournament["tournament_id"])
    journal = [(0, 2, "semi-a", "[1,4]", 1), (0, 3, "semi-b", "[2,3]", 1),
               (0, 1, "final", "[1,2]", 1)]
    results = {
        "semi-a": TournamentResult(("Spieler 1", "Spieler 4"), MatchStatus.BEENDET, "Spieler 1", (1, 0)),
        "semi-b": TournamentResult(("Spieler 2", "Spieler 3"), MatchStatus.BEENDET, "Spieler 2", (1, 0)),
        "final": TournamentResult(("Spieler 1", "Spieler 2"), MatchStatus.BEENDET, "Spieler 1", (1, 0)),
    }
    assert overview(setup, journal, results.__getitem__)["withdrawable"] == [3, 4]
    after = overview(setup, journal, results.__getitem__, [(3, 3)])
    assert after["winner"] == 1
    assert after["pairings"][-1]["winner"] == 4


def schema5_database(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        for schema in storage._schemas()[:5]:
            for statement in schema:
                conn.execute(statement)
        conn.execute("INSERT INTO schema_meta VALUES ('schema_version','5')")


def test_schema5_is_backed_up_before_migration(tmp_path, clock):
    db = tmp_path / "localdarts.db"
    schema5_database(db)
    rules = rule_data({"start_score": 2})
    setup = {
        "participants": [{"name": name, "profile_id": None} for name in "ABCD"],
        "rules": rules, "seed": None, "seeding": "input",
        "phases": [{"kind": "groups", "rules": rules, "best_of": 1, "group_count": 2, "advance": 1}],
    }
    config = MatchConfig("d1-match", **pairing_config(setup, (1, 3), phase_index=0))
    match = Match.start(config, 124)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("INSERT INTO tournaments VALUES (?, ?, ?)", ("d1", 123, json.dumps(setup)))
        EventStore._insert_match(conn, config.match_id, json.dumps(config.to_data()),
                                 EventStore._rows(config.match_id, match.events))
        storage.tournaments.link_match(conn, TournamentMatch("d1", 1, (1, 3), 0), config.match_id)
    with closing(EventStore(db)) as store:
        assert store.schema_version() == 6
        migrated = overview(store.tournament_setup("d1"), store.tournament_phase_journal("d1"),
                            store.tournament_match_result, store.tournament_withdrawals("d1"))
        assert migrated["active_match_id"] == "d1-match"
        assert migrated["pairings"][0]["seeds"] == (1, 3)
    manifest, = (tmp_path / backup.BACKUP_DIR).glob("*/manifest.json")
    assert json.loads(manifest.read_text(encoding="utf-8"))["reason"] == "pre-migration"
    verdict = verify_backup(manifest.parent)
    assert verdict.ok and verdict.schema_version == 5
    with make_client(make_app(tmp_path, clock)) as client:
        assert [row["tournament_id"] for row in client.get(ROOT).json()["tournaments"]] == ["d1"]
        assert client.post(f"{ROOT}/d1/abort", headers=SAME, json={}).status_code == 200
        assert client.post(f"{ROOT}/d1/hide", headers=SAME, json={}).status_code == 204
        assert client.get(ROOT).json()["tournaments"] == []
        assert client.get(f"{ROOT}/by-match/d1-match").json()["tournament_id"] == "d1"
    with closing(sqlite3.connect(db)) as conn:
        for table in ("tournaments", "tournament_phase_log"):
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                conn.execute(f"DELETE FROM {table}")


def test_backup_failure_leaves_schema5(tmp_path, monkeypatch):
    db = tmp_path / "matches.sqlite"
    schema5_database(db)

    def fail(*args, **kwargs):
        raise backup.BackupError("Sicherungsziel unerreichbar")

    monkeypatch.setattr(backup, "create_backup", fail)
    with pytest.raises(StorageError, match="Schema 6"):
        EventStore(db)
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone() == ("5",)
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='tournament_withdrawals'").fetchone() is None
