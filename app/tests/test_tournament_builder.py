"""D1 über die Turnier-API und eine echte Schema-4-Datenbank."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from itertools import combinations
from time import perf_counter

import pytest

from localdarts.game import ManualNext, Match, MatchConfig, MatchStatus, RecordDart, Source, parse_segment
from localdarts.game.modes.registry import mode_for
from localdarts.storage import BackupError, EventStore, StorageError, create_backup, restore_backup, verify_backup
from localdarts.storage import backup, store as storage, tournaments
from test_backup import refresh_checksum
from test_profiles import finish, profile
from test_tournaments import FINISH_VISITS, ROOT, detail, lineup, start, start_request
from test_server_support import (  # noqa: F401
    SAME, client, clock, command, dart, get_state, make_app, make_client, next_visit, ok,
)


def phase(kind="knockout", **options):
    return {"kind": kind, "rules": {"start_score": 2}, **options}


def build(client, count, *phases, **options):
    response = client.post(ROOT, headers=SAME, json={
        "participants": lineup(count), "phases": list(phases), **options,
    })
    assert response.status_code == 201, response.text
    return response.json()


def win_leg(client, match_id, player=None):
    if player is not None and get_state(client, match_id)["current_player"] != player:
        ok(next_visit(client, match_id))
    ok(dart(client, match_id, "D1"))
    return ok(next_visit(client, match_id))


def save_group_match(store, setup, pair_id, seeds):
    mid = f"group-{pair_id}"
    config = MatchConfig(mid, **tournaments.pairing_config(setup, seeds, phase_index=0, best_of=5))
    match = Match.start(config, 1)
    segments = tuple(map(parse_segment, ("S20", "S20", "S20")))
    checkout = tuple(map(parse_segment, ("S1", "D10")))
    for visit in range(5 * 17):
        visit_id = match.state().current_visit_id
        darts = checkout if visit % 17 == 16 else segments
        for index, segment in enumerate(darts):
            assert match.handle(RecordDart(f"{visit}-{index}", visit, visit_id, segment, Source.MANUELL)).events
        assert match.handle(ManualNext(f"{visit}-next", visit, visit_id)).events
    assert match.status() is MatchStatus.BEENDET
    link = tournaments.TournamentMatch(setup["tournament_id"], pair_id, seeds, 0, 5)
    store.create_match(config, match.events, tournament_match=link)


def test_large_group_overview_reuses_previous_results(client):
    tournament = build(client, 100, phase("groups", group_count=10, advance=2, best_of=5,
                                         rules={"start_score": 501}))
    store = client.app.state.matches.store
    setup = store.tournament_setup(tournament["tournament_id"])
    pairs = [seeds for group in range(1, 11) for seeds in combinations(range(group, 101, 10), 2)]
    for pair_id, seeds in enumerate(pairs[:448], 1):
        save_group_match(store, setup, pair_id, seeds)
    assert detail(client, tournament)["next_pairing_id"] == 449
    save_group_match(store, setup, 449, pairs[448])

    before = perf_counter()
    overview = detail(client, tournament)
    elapsed = perf_counter() - before
    assert overview["next_pairing_id"] == 450
    assert sum(row["status"] == "finished" for row in overview["pairings"]) == 449
    print(f"D1, 449 beendete Partien: {elapsed:.3f} s")
    assert elapsed < 2, f"Turnierabruf dauerte {elapsed:.3f} s"


def test_group_overview_updates_after_finished_match_is_reopened(client):
    tournament = build(client, 3, phase("groups"))
    mid = start(client, tournament)
    ended = win_leg(client, mid)
    assert detail(client, tournament)["pairings"][0]["status"] == "finished"

    ok(command(client, mid, "correct_dart", dart_id=ended["darts"][-1]["dart_id"], segment="MISS",
               base_revision=ended["revision"]))
    changed = detail(client, tournament)
    assert changed["active_match_id"] == mid
    assert changed["pairings"][0]["winner"] is None

    ok(next_visit(client, mid))
    assert win_leg(client, mid)["winner"] == "Spieler 2"
    assert detail(client, tournament)["pairings"][0]["winner"] == 2


def legacy_database(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        for statements in (storage._SCHEMA_V1, storage._SCHEMA_V2, storage._SCHEMA_V3, storage._SCHEMA_V4):
            for statement in statements:
                conn.execute(statement)
        conn.execute("INSERT INTO schema_meta VALUES ('schema_version', '4')")
        rules = tournaments.rule_data({"start_score": 2})
        tid = tournaments.create(conn, [(i, name, None) for i, name in enumerate("ABCD", 1)], rules, None, 123)
        config = MatchConfig("alt", ("A", "D"), profiles={"A": None, "D": None}, **rules)
        match = Match.start(config, 124)
        EventStore._insert_match(conn, "alt", json.dumps(config.to_data()), EventStore._rows("alt", match.events))
        tournaments.link_match(conn, tournaments.TournamentMatch(tid, 2, (1, 4)), "alt")
    return tid


def test_schema4_backup_before_migration_preserves_existing_tournament(tmp_path, clock):
    db = tmp_path / "localdarts.db"
    tid = legacy_database(db)
    with closing(EventStore(db)) as store:
        assert store.schema_version() == 5
    manifests = list((tmp_path / "backups").glob("*/manifest.json"))
    assert len(manifests) == 1
    verified = verify_backup(manifests[0].parent)
    assert verified.ok and verified.schema_version == 4
    assert json.loads(manifests[0].read_text(encoding="utf-8"))["reason"] == "pre-migration"
    with make_client(make_app(tmp_path, clock)) as client:
        old = client.get(f"{ROOT}/{tid}").json()
        assert old["status"] == "active" and old["active_match_id"] == "alt"
        assert client.post("/api/matches/alt/resume", headers=SAME, json={}).status_code == 200
        assert win_leg(client, "alt")["winner"] == "A"
        assert win_leg(client, start(client, old))["winner"] == "B"
    assert list((tmp_path / "backups").glob("*/manifest.json")) == manifests


def test_backup_failure_keeps_schema4(tmp_path, monkeypatch):
    db = tmp_path / "localdarts.db"
    legacy_database(db)

    def fail(*args, **kwargs):
        raise backup.BackupError("Test: Sicherungsordner ist nicht verfügbar")

    monkeypatch.setattr(backup, "create_backup", fail)
    with pytest.raises(StorageError, match="Sicherung vor Umstellung"):
        EventStore(db)
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone() == ("4",)
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='tournament_phase_log'").fetchone() is None


@pytest.mark.parametrize(("count", "groups", "advance", "byes"), [
    (3, 1, 3, 1), (5, 1, 3, 1), (8, 2, 2, 0), (17, 3, 1, 1),
])
def test_groups_advance_to_knockout(client, count, groups, advance, byes):
    tournament = build(client, count, phase("groups", group_count=groups, advance=advance), phase())
    snapshot = tournament
    assert snapshot["current_phase"] == 0
    games = 0
    while snapshot["current_phase"] == 0:
        win_leg(client, start(client, tournament))
        games += 1
        snapshot = detail(client, tournament)
    sizes = [len(group["standings"]) for group in snapshot["phases"][0]["groups"]]
    assert sum(sizes) == count and max(sizes) - min(sizes) <= 1
    assert games == sum(size * (size - 1) // 2 for size in sizes)
    assert sum(pair["status"] == "bye" for pair in snapshot["pairings"]) == byes
    while snapshot["status"] == "active":
        win_leg(client, start(client, tournament))
        snapshot = detail(client, tournament)
    assert snapshot["winner"] in snapshot["phases"][1]["entrants"]


def test_group_standings_and_manual_bull_off(client):
    tournament = build(client, 3, phase("groups", advance=2), phase())
    for seed in (1, 3, 2):
        state = win_leg(client, start(client, tournament), f"Spieler {seed}")
        assert state["winner"] == f"Spieler {seed}"
    tied = detail(client, tournament)
    rows = tied["phases"][0]["groups"][0]["standings"]
    assert [(row["wins"], row["leg_difference"]) for row in rows] == [(1, 0)] * 3
    assert tied["next_pairing_id"] is None
    decision = tied["next_tiebreak_id"]
    assert start_request(client, tournament, decision).status_code == 409
    response = client.post(f"{ROOT}/{tournament['tournament_id']}/bull-off", headers=SAME, json={"pair_id": decision})
    assert response.status_code == 201, response.text
    mid = response.json()["match_id"]
    assert client.get(f"/api/matches/{mid}/config").json()["rules_version"] == "bull-off-v1"
    for segment, radius in (("S25", 10), ("D25", 0), ("S1", 50)):
        ok(dart(client, mid, segment, position=[radius, 0]))
        ok(next_visit(client, mid))
    resolved = detail(client, tournament)
    assert resolved["phases"][1]["entrants"] == [2, 1]


def test_group_ranking_prioritizes_wins_then_legs_then_direct_comparison():
    from localdarts.storage.tournament_phases import group_standings

    def result(a, b, x, y):
        return {"seeds": (a, b), "score": (x, y), "winner": a if x > y else b}

    # 1 beats 2 directly, but 2 has a higher leg difference. 3 beats 4 with
    # the same leg difference, while 5 has more victories than either.
    games = [
        result(1, 2, 3, 2), result(1, 3, 3, 2), result(1, 4, 2, 3), result(1, 5, 0, 3),
        result(2, 3, 3, 0), result(2, 4, 3, 0), result(2, 5, 0, 3),
        result(3, 4, 3, 2), result(3, 5, 2, 3), result(4, 5, 2, 3),
    ]
    rows, ties = group_standings([1, 2, 3, 4, 5], games)
    assert [row["seed"] for row in rows] == [5, 2, 1, 3, 4]
    assert ties == []


def test_round_best_of_applies_to_legs_and_other_modes_use_match_series(client):
    ko = build(client, 3, phase(best_of=1, round_best_of={"2": 3}))
    win_leg(client, start(client, ko))
    final = start(client, ko)
    config = client.get(f"/api/matches/{final}/config").json()
    assert config["legs_to_win_set"] == 2 and config["sets_to_win_match"] == 1
    assert win_leg(client, final)["status"] != "BEENDET"
    assert win_leg(client, final, config["players"][0])["status"] == "BEENDET"

    series = build(client, 3, phase(best_of=3, rules={"rules_version": "gotcha-v1", "target_score": 301}))
    data = detail(client, series)
    visits = mode_for("gotcha-v1").finish_example.visits
    for index in range(2):
        finish(client, start(client, series), visits)
        new = detail(client, series)
        assert (new["next_pairing_id"] == data["next_pairing_id"]) is (index == 0)


def test_restart_abort_and_retry_mid_phase(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as client:
        tournament = build(client, 3, phase("groups", advance=2), phase())
        mid = start(client, tournament)
        ok(dart(client, mid, "MISS"))
        saved = detail(client, tournament)
    with make_client(make_app(tmp_path, clock)) as client:
        assert detail(client, tournament) == saved
        response = client.post(f"/api/matches/{mid}/resume", headers=SAME, json={})
        assert response.status_code == 200 and len(get_state(client, mid)["darts"]) == 1
        ok(command(client, mid, "abort"))
        other = start(client, tournament)
        assert mid != other
        route = f"{ROOT}/{tournament['tournament_id']}/abort"
        aborted = client.post(route, headers=SAME, json={}).json()
        assert aborted["status"] == "aborted" and aborted["next_pairing_id"] is None
        assert client.post(route, headers=SAME, json={}).json() == aborted
    with make_client(make_app(tmp_path, clock)) as client:
        assert detail(client, tournament) == aborted


def test_phase_log_is_append_only_and_backup_keeps_parties(client, tmp_path):
    tournament = build(client, 3, phase())
    mid = start(client, tournament)
    win_leg(client, mid)
    db = tmp_path / "localdarts.db"
    with closing(sqlite3.connect(db)) as conn:
        for statement in (
            "UPDATE tournament_phase_log SET pair_id=1",
            "DELETE FROM tournament_phase_log",
            "INSERT OR REPLACE INTO tournament_phase_log SELECT * FROM tournament_phase_log",
        ):
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                conn.execute(statement)
    saved = create_backup(db, tmp_path / "backups", now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    verified = verify_backup(saved.path)
    assert verified.ok and verified.schema_version == 5


@pytest.mark.parametrize(("field", "value"), [("pair_id", 9999), ("pair_id", 2), ("match_id", "fehlt")])
def test_backup_and_restore_reject_invalid_phase_pairing(client, tmp_path, field, value):
    tournament = build(client, 3, phase())
    mid = start(client, tournament)
    win_leg(client, mid)
    saved = create_backup(tmp_path / "localdarts.db", tmp_path / "backups",
                          now=datetime(2026, 12, 3, tzinfo=timezone.utc))
    with closing(sqlite3.connect(saved.path / "localdarts.db")) as conn, conn:
        trigger, = conn.execute("SELECT sql FROM sqlite_master WHERE name='tournament_phase_log_no_update'").fetchone()
        conn.execute("DROP TRIGGER tournament_phase_log_no_update")
        conn.execute(f"UPDATE tournament_phase_log SET {field}=? WHERE match_id=?", (value, mid))
        conn.execute(trigger)
    refresh_checksum(saved.path, "localdarts.db")

    verdict = verify_backup(saved.path)
    assert not verdict.ok
    assert any(tournament["tournament_id"] in problem for problem in verdict.problems)
    target = tmp_path / "restored"
    with pytest.raises(BackupError, match=tournament["tournament_id"]):
        restore_backup(saved.path, target)
    assert not target.exists()


def test_seeded_setup_is_deterministic(client):
    original = build(client, 17, phase(), seeding="random")
    repeated = build(client, 17, phase(), seeding="random", seed=original["seed"])
    assert repeated["participants"] == original["participants"]
    assert repeated["pairings"] == original["pairings"]
    assert build(client, 17, phase())["participants"][0]["name"] == "Spieler 1"


def test_profile_average_seeds_ranked_profiles_before_unknown_players(client):
    anna, ben = (profile(client, name)["profile_id"] for name in ("Anna", "Ben"))
    response = client.post("/api/matches", headers=SAME, json={
        "match_id": "stats", "lineup": [{"slot": 1, "profile_id": anna}, {"slot": 2, "profile_id": ben}],
        "start_score": 301,
    })
    assert response.status_code == 201, response.text
    finish(client, "stats", (FINISH_VISITS[0], ("S1",), FINISH_VISITS[2]))
    tournament = build(client, 3, phase(), seeding="profile_average", participants=[
        {"guest_name": "Cem"}, {"profile_id": ben}, {"profile_id": anna},
    ])
    assert [row["name"] for row in tournament["participants"]] == ["Anna", "Ben", "Cem"]


@pytest.mark.parametrize(("count", "phases", "status"), [
    (2, [phase()], 422), (3, [], 422), (3, [phase()], 201),
    (100, [phase()], 201), (101, [phase()], 422), (3, [phase(best_of=2)], 422),
    (3, [phase("groups", group_count=2, advance=2), phase()], 422),
])
def test_api_validation(client, count, phases, status):
    response = client.post(ROOT, headers=SAME, json={"participants": lineup(count), "phases": phases})
    assert response.status_code == status, response.text
