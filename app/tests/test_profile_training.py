"""F3.10h2: korrigierte Trainingsergebnisse und dauerhafte Profilziele."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.commands import AbortMatch, CorrectDart, ManualNext
from localdarts.game.dart import parse_segment
from localdarts.storage import EventStore, create_backup, restore_backup, verify_backup
from localdarts.storage.profiles import check_profile_log
from test_profile_migration import legacy_v2, read_history
from test_profile_statistics import accept, booked_visit, save, stats
from test_profiles import audit, patch, profile, setup_info
from test_server_support import client, clock, make_app, make_client  # noqa: F401


BOBS = "bobs-27-v1"
COUNT = "count-up-v1"


def goal(metric="points", target=100, direction="gte"):
    return {"metric": metric, "target": target, "direction": direction}


def goals_patch(client, pid, changes):
    return patch(client, pid, prefs={"training_goals": changes})


def training(client, pid, mode, **filters):
    return stats(client, pid, mode=mode, **filters)["training"][mode]


def bobs(match_id, pid, at):
    return Match.start(MatchConfig(match_id, ("Anna",), rules_version=BOBS, include_bull=0,
                                   profiles={"Anna": pid} if pid else None), at)


def save_count(client, pid, match_id, at, segments):
    config = MatchConfig(match_id, ("Anna",), rules_version=COUNT, rounds=1, profiles={"Anna": pid})
    match = Match.start(config, at)
    booked_visit(match, at + 10, segments)
    assert match.status() is MatchStatus.BEENDET
    save(client, config, match.events)


def test_bobs_history_links_profile_and_confirmed_time_after_correction(client):
    pid = profile(client, "Anna")["profile_id"]
    match = bobs("corrected", pid, 100)
    for end in (110, 120, 130, 140, 150):
        booked_visit(match, end, ("MISS",))
    assert match.status() is MatchStatus.BEENDET
    last = match.state().darts[-1]
    accept(match, CorrectDart("reopen", 155, last.dart_id, parse_segment("D5"), match.state().revision))
    assert match.status() is not MatchStatus.BEENDET
    accept(match, ManualNext("confirm-correction", 156, match.state().current_visit_id))
    booked_visit(match, 160, ("MISS",))
    booked_visit(match, 170, ("MISS",))
    assert match.status() is MatchStatus.BEENDET

    second = bobs("later", pid, 200)
    guest = bobs("guest", None, 300)
    for session, start in ((second, 200), (guest, 300)):
        for offset in range(1, 21):
            booked_visit(session, start + 10 * offset, (f"D{offset}",))
        assert session.status() is MatchStatus.BEENDET
    active = bobs("open", pid, 500)
    aborted = bobs("aborted", pid, 600)
    accept(aborted, AbortMatch("stop", 610))
    for session in (second, match, guest, active, aborted):
        save(client, MatchConfig.from_data(session.events[0].data), session.events)
    assert patch(client, pid, name="Annika").status_code == 200

    row = {"match_id": "corrected", "ended_at": "1970-01-01T00:02:50Z",
           "active_s": 70, "metric": "points", "value": -9}
    filtered = stats(client, pid, mode=BOBS, **{"from": row["ended_at"], "to": "1970-01-01T00:06:40Z"})
    assert filtered["profile_id"] == pid
    assert filtered["training"][BOBS]["history"] == [row]
    assert training(client, pid, BOBS, to=row["ended_at"])["history"] == []
    assert training(client, pid, BOBS)["history"] == [
        {"match_id": "later", "ended_at": "1970-01-01T00:06:40Z",
         "active_s": 200, "metric": "points", "value": 447}, row,
    ]


def test_goals_create_change_delete_and_compare_last_and_best(client, tmp_path):
    pid = profile(client, "Anna")["profile_id"]
    save_count(client, pid, "lower", 100, ("S20",))
    save_count(client, pid, "higher", 200, ("T20", "S20"))
    assert training(client, pid, COUNT)["goal"] is None

    initial = goal("average", 100)
    assert goals_patch(client, pid, {COUNT: initial}).status_code == 200
    assert training(client, pid, COUNT)["goal"] == initial
    assert training(client, pid, COUNT)["progress"] == {
        "latest": 80, "best": 80, "fraction": 0.8, "achieved": False,
    }

    revised = goal("average", 40, "lte")
    assert goals_patch(client, pid, {COUNT: revised, BOBS: goal()}).status_code == 200
    assert training(client, pid, COUNT)["goal"] == revised
    assert training(client, pid, COUNT)["progress"] == {
        "latest": 80, "best": 20, "fraction": 1, "achieved": True,
    }
    assert training(client, pid, COUNT, **{"from": "1970-01-01T00:03:00Z"})["progress"] == {
        "latest": 80, "best": 80, "fraction": 0, "achieved": False,
    }
    assert training(client, pid, BOBS)["progress"] is None
    assert goals_patch(client, pid, {COUNT: None}).status_code == 200
    assert training(client, pid, COUNT)["goal"] is None
    assert training(client, pid, BOBS)["goal"] == goal()
    before = audit(tmp_path / "localdarts.db")
    assert goals_patch(client, pid, {COUNT: None}).status_code == 200
    assert audit(tmp_path / "localdarts.db") == before


@pytest.mark.parametrize(("mode", "invalid"), [
    (BOBS, goal("average")), (BOBS, goal(target=1438)), (BOBS, goal(target=-50)),
    (BOBS, goal(target=12.5)), (BOBS, goal(target="100")), (BOBS, goal(target=True)),
    (BOBS, goal(direction="up")), (BOBS, {**goal(), "extra": 1}),
    ("segment-training-v1", goal("hit_rate", 100.01)), ("unknown", None), ("x01-v1", goal()),
])
def test_invalid_goal_patch_leaves_all_modes_and_log_unchanged(client, tmp_path, mode, invalid):
    row = profile(client, "Anna")
    pid = row["profile_id"]
    response = goals_patch(client, pid, {COUNT: goal("average", 30), mode: invalid})
    assert response.status_code == 422, response.text
    assert setup_info(client)["profiles"] == [row]
    assert len(audit(tmp_path / "localdarts.db")) == 1


def test_goals_survive_migration_restart_and_backup_restore(tmp_path, clock):
    source = tmp_path / "source"
    source.mkdir()
    db = source / "localdarts.db"
    legacy_v2(db)
    with closing(sqlite3.connect(db)) as conn:
        before_matches = read_history(conn)

    with make_client(make_app(source, clock)) as client:
        row = profile(client, "Anna", prefs={"start_score": 701})
        pid = row["profile_id"]
        assert training(client, pid, BOBS)["history"] == []
        assert goals_patch(client, pid, {BOBS: goal(target=1437), COUNT: goal("average", 0)}).status_code == 200
        assert patch(client, pid, name="Annika", prefs={"start_score": 301}).status_code == 200
        assert goals_patch(client, pid, {BOBS: goal(target=-49, direction="lte"), COUNT: None}).status_code == 200
        snapshot = setup_info(client)["profiles"]

    with closing(EventStore(db)) as store:
        assert store.schema_version() == 4
    with closing(sqlite3.connect(db)) as conn:
        assert check_profile_log(conn) == []
        assert read_history(conn) == before_matches
    entries = audit(db)
    assert [entry[2] for entry in entries] == ["create", "update", "update", "update"]
    assert all(previous[4] == current[3] for previous, current in zip(entries, entries[1:]))
    assert entries[-1][4] == snapshot[0]
    assert snapshot[0]["prefs"]["start_score"] == 301
    assert snapshot[0]["prefs"]["training_goals"] == {BOBS: goal(target=-49, direction="lte")}

    with make_client(make_app(source, clock)) as client:
        assert training(client, pid, BOBS)["goal"] == goal(target=-49, direction="lte")
        assert training(client, pid, COUNT)["goal"] is None
        assert client.get(f"/api/profiles/{uuid4()}/stats", params={"mode": BOBS}).status_code == 404

    backup = create_backup(db, tmp_path / "backups", now=datetime(2026, 12, 1, tzinfo=UTC))
    assert verify_backup(backup.path).ok
    target = tmp_path / "restored"
    restored = restore_backup(backup.path, target)
    assert audit(restored.db_path) == entries
    with make_client(make_app(target, clock)) as client:
        assert setup_info(client)["profiles"] == snapshot
        assert training(client, pid, BOBS)["goal"] == goal(target=-49, direction="lte")
