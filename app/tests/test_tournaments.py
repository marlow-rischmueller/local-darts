"""K.-o.-Turniere über dieselben Partien und Befehle wie der Einzelspielstart."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone

import pytest

from localdarts.game import CorrectDart, ManualNext, RecordDart, Source, parse_segment
from localdarts.game.modes.registry import mode_for
from localdarts.storage import EventStore, GameSession, create_backup, restore_backup, verify_backup
from localdarts.storage import store as storage
from localdarts.storage.backup import changed_since_backup
from test_backup import refresh_checksum
from test_profiles import finish, patch, profile
from test_server_support import (  # noqa: F401
    SAME, client, clock, command, dart, get_state, make_app, make_client, new_match, next_visit, ok,
)


ROOT = "/api/tournaments"
CHECKOUT = ("T20", "T11", "D14")
FINISH_VISITS = (("T20", "T20", "T20"), (), CHECKOUT)


def lineup(count=4):
    return [{"guest_name": f"Spieler {seed}"} for seed in range(1, count + 1)]


def create(client, **options):
    response = client.post(ROOT, headers=SAME, json={
        "participants": lineup(), "rules": {"rules_version": "x01-v1", "start_score": 301}, **options,
    })
    assert response.status_code == 201, response.text
    return response.json()


def detail(client, tournament):
    response = client.get(f"{ROOT}/{tournament['tournament_id']}")
    assert response.status_code == 200, response.text
    return response.json()


def start_request(client, tournament, pair_id):
    return client.post(f"{ROOT}/{tournament['tournament_id']}/start", headers=SAME, json={"pair_id": pair_id})


def start(client, tournament):
    snapshot = detail(client, tournament)
    response = start_request(client, snapshot, snapshot["next_pairing_id"])
    assert response.status_code == 201, response.text
    return response.json()["match_id"]


def pair(tournament, pair_id):
    return next(row for row in tournament["pairings"] if row["pair_id"] == pair_id)


@pytest.mark.parametrize(("count", "expected"), [
    (4, [[1, 4], [2, 3]]),
    (5, [[1, None], [4, 5], [2, None], [3, None]]),
    (6, [[1, None], [4, 5], [2, None], [3, 6]]),
    (7, [[1, None], [4, 5], [2, 7], [3, 6]]),
    (8, [[1, 8], [4, 5], [2, 7], [3, 6]]),
])
def test_seeded_bracket_and_byes(client, count, expected):
    tournament = create(client, participants=lineup(count))
    assert [row["name"] for row in tournament["participants"]] == [row["guest_name"] for row in lineup(count)]
    first_round = [row for row in tournament["pairings"] if row["round"] == 1]
    assert [row["seeds"] for row in first_round] == expected
    assert [row["winner"] for row in first_round if row["status"] == "bye"] == [
        seeds[0] for seeds in expected if seeds[1] is None
    ]
    assert len(tournament["pairings"]) == 2 * len(first_round) - 1
    assert client.get("/api/matches").json()["matches"] == []


def test_random_seed_round_trips_and_reproduces_lineup(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as client:
        original = create(client, participants=lineup(8), seeding="random")
        seed = original["seed"]
        assert isinstance(seed, int)
    with make_client(make_app(tmp_path, clock)) as client:
        assert detail(client, original) == original
        repeat = create(client, participants=lineup(8), seeding="random", seed=seed)
        assert repeat["participants"] == original["participants"]
        assert repeat["pairings"] == original["pairings"]


def test_progression_uses_standard_match_rules_and_profile_assignment(client):
    anna = profile(client, "Anna", prefs={"start_score": 701})
    tournament = create(client, participants=[{"profile_id": anna["profile_id"]}, *lineup()[1:]])
    first = start(client, tournament)
    assert detail(client, tournament)["next_pairing_id"] is None
    config = client.get(f"/api/matches/{first}/config").json()
    assert config["players"] == ["Anna", "Spieler 4"]
    assert config["profiles"] == {"Anna": anna["profile_id"], "Spieler 4": None}
    assert config["start_score"] == 301
    finish(client, first, FINISH_VISITS)
    second = start(client, tournament)
    finish(client, second, FINISH_VISITS)
    final = start(client, tournament)
    for mid in (first, second, final):
        config = client.get(f"/api/matches/{mid}/config").json()
        assert (config["start_score"], config["rules_version"]) == (301, "x01-v1")
    assert list(get_state(client, final)["scores"]) == ["Anna", "Spieler 2"]
    finish(client, final, FINISH_VISITS)
    completed = detail(client, tournament)
    assert completed["status"] == "finished" and completed["winner"] == 1
    assert completed["next_pairing_id"] is None
    assert [row["match_id"] for row in completed["pairings"]] == [first, second, final]


@pytest.mark.parametrize("version", ["gotcha-v1", "elimination-v1"])
def test_winner_required_preview_modes_advance(client, version):
    tournament = create(client, rules={"rules_version": version, "target_score": 301})
    assert version in {mode["rules_version"] for mode in client.get(ROOT).json()["modes"]}
    mid = start(client, tournament)
    finish(client, mid, mode_for(version).finish_example.visits)
    assert pair(detail(client, tournament), 2)["winner"] == 1


@pytest.mark.parametrize("final_started", [False, True])
def test_corrected_winner_updates_only_until_the_next_round(client, final_started):
    tournament = create(client)
    finish(client, start(client, tournament), FINISH_VISITS)
    second = start(client, tournament)
    finish(client, second, (FINISH_VISITS[0], FINISH_VISITS[0], CHECKOUT))
    ended = get_state(client, second)
    assert ended["winner"] == "Spieler 2"
    dart_id = ended["darts"][-1]["dart_id"]
    if final_started:
        final = start(client, tournament)
        assert list(get_state(client, final)["scores"]) == ["Spieler 1", "Spieler 2"]
        response = command(client, second, "correct_dart", dart_id=dart_id, segment="MISS",
                           base_revision=ended["revision"])
        assert response.status_code == 409 and response.json()["reason"] == "match_reopen_blocked"
        # Der Server sperrt das Wiederöffnen einer älteren Partie. Für die Projektion
        # dieselbe gültige Korrekturfolge über eine Testsitzung im EventStore speichern.
        matches = client.app.state.matches
        session = GameSession(matches.store, matches.store.load_match(second))
        assert session.handle(CorrectDart("adjust", matches.clock(), dart_id, parse_segment("MISS"),
                                          base_revision=ended["revision"])).status == "ACCEPTED"
        assert session.handle(ManualNext("pass", matches.clock(), session.state().current_visit_id)).status == "ACCEPTED"
        for i, segment in enumerate(CHECKOUT):
            outcome = session.handle(RecordDart(f"checkout-{i}", matches.clock(),
                                                session.state().current_visit_id, parse_segment(segment), Source.MANUELL))
            assert outcome.status == "ACCEPTED"
        assert session.handle(ManualNext("win", matches.clock(), session.state().current_visit_id)).status == "ACCEPTED"
        assert session.state().winner == "Spieler 3"
    else:
        correction = ok(command(client, second, "correct_dart", dart_id=dart_id, segment="MISS",
                                base_revision=ended["revision"]))
        assert correction["winner"] is None and pair(detail(client, tournament), 3)["winner"] is None
        ok(next_visit(client, second))
        finish(client, second, (CHECKOUT,))
        assert get_state(client, second)["winner"] == "Spieler 3"
    bracket = detail(client, tournament)
    assert pair(bracket, 3)["winner"] == (2 if final_started else 3)
    assert pair(bracket, 3)["locked"] is final_started
    assert pair(bracket, 3)["result_changed"] is final_started
    assert pair(bracket, 1)["seeds"] == [1, 2 if final_started else 3]
    if final_started:
        ok(command(client, final, "abort"))
        retry = start(client, tournament)
        assert retry != final and list(get_state(client, retry)["scores"]) == ["Spieler 1", "Spieler 2"]


@pytest.mark.parametrize("restart", [False, True])
def test_older_semifinal_can_reopen_after_other_semifinal_has_finished(tmp_path, clock, monkeypatch, restart):
    with make_client(make_app(tmp_path, clock)) as browser:
        tournament = create(browser)
        first = start(browser, tournament)
        finish(browser, first, (FINISH_VISITS[0], FINISH_VISITS[0], CHECKOUT))
        ended = get_state(browser, first)
        second = start(browser, tournament)
        saved = browser.app.state.matches.store.load_events(first)
        correction = {"dart_id": ended["darts"][-1]["dart_id"], "segment": "MISS", "base_revision": ended["revision"]}

        blocked = command(browser, first, "correct_dart", **correction)
        assert blocked.status_code == 409 and blocked.json()["reason"] == "match_reopen_blocked"
        assert browser.app.state.matches.store.load_events(first) == saved
        finish(browser, second, FINISH_VISITS)
        assert pair(detail(browser, tournament), 1)["seeds"] == [1, 2]
        if not restart:
            change_semifinal_winner(browser, tournament, first, second, correction, monkeypatch)

    if restart:
        with make_client(make_app(tmp_path, clock)) as browser:
            change_semifinal_winner(browser, tournament, first, second, correction, monkeypatch)


def change_semifinal_winner(browser, tournament, first, second, correction, monkeypatch):
    attached = []
    monkeypatch.setattr(browser.app.state.live, "attach", attached.append)
    other_result = get_state(browser, second)
    assert ok(command(browser, first, "correct_dart", **correction))["status"] == "LAEUFT"
    assert attached == [first]
    bracket = detail(browser, tournament)
    assert bracket["active_match_id"] == first and bracket["next_pairing_id"] is None
    assert pair(bracket, 1)["seeds"] == [None, 2]
    ok(next_visit(browser, first))
    finish(browser, first, (CHECKOUT,))
    assert get_state(browser, second) == other_result
    assert pair(detail(browser, tournament), 2)["winner"] == 4
    assert list(get_state(browser, start(browser, tournament))["scores"]) == ["Spieler 4", "Spieler 2"]


def test_older_normal_match_still_cannot_reopen_after_newer_match_finished(client):
    first = new_match(client, start_score=301)["match_id"]
    finish(client, first, FINISH_VISITS)
    ended = get_state(client, first)
    second = new_match(client, start_score=301)["match_id"]
    finish(client, second, FINISH_VISITS)
    response = command(client, first, "correct_dart", dart_id=ended["darts"][-1]["dart_id"], segment="MISS",
                       base_revision=ended["revision"])
    assert response.status_code == 409 and response.json()["reason"] == "match_reopen_blocked"
    assert get_state(client, first) == ended


def test_aborted_match_can_be_replayed_and_aborted_tournament_is_retained(client):
    tournament = create(client)
    first = start(client, tournament)
    ok(command(client, first, "abort"))
    snapshot = detail(client, tournament)
    assert pair(snapshot, 2)["status"] == "aborted"
    assert pair(snapshot, 2)["winner"] is None and snapshot["next_pairing_id"] == 2
    retry = start(client, tournament)
    assert retry != first and get_state(client, first)["status"] == "ABGEBROCHEN"
    finish(client, retry, FINISH_VISITS)
    response = client.post(f"{ROOT}/{tournament['tournament_id']}/abort", headers=SAME, json={})
    assert response.status_code == 200
    snapshot = detail(client, tournament)
    assert snapshot["status"] == "aborted" and snapshot["next_pairing_id"] is None
    assert pair(snapshot, 2)["match_id"] == retry and pair(snapshot, 2)["winner"] == 1
    assert start_request(client, tournament, 3).status_code == 409
    assert len(client.get("/api/matches").json()["matches"]) == 2


def test_running_tournament_match_recovers_normally(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as client:
        tournament = create(client)
        mid = start(client, tournament)
        played = ok(dart(client, mid, "T20"))
    with make_client(make_app(tmp_path, clock)) as client:
        snapshot = detail(client, tournament)
        assert pair(snapshot, 2)["match_id"] == mid and pair(snapshot, 2)["status"] == "running"
        assert snapshot["next_pairing_id"] is None
        assert start_request(client, tournament, 2).status_code == 409
        state = ok(client.post(f"/api/matches/{mid}/resume", headers=SAME, json={}))
        assert state["mode"] == "RECOVERY_PRUEFUNG" and state["scores"] == played["scores"]


def test_aborting_tournament_leaves_running_match_available(client):
    tournament = create(client)
    mid = start(client, tournament)
    response = client.post(f"{ROOT}/{tournament['tournament_id']}/abort", headers=SAME, json={})
    assert response.status_code == 200 and response.json()["status"] == "aborted"
    assert response.json()["active_match_id"] == mid
    finish(client, mid, FINISH_VISITS)
    assert pair(detail(client, tournament), 2)["winner"] == 1
    assert detail(client, tournament)["next_pairing_id"] is None


def test_profiles_are_snapshotted_and_remain_linked_after_rename_and_archive(client):
    anna = profile(client, "Anna")
    pid = anna["profile_id"]
    tournament = create(client, participants=[{"profile_id": pid}, *lineup()[1:]])
    assert patch(client, pid, name="Annika", archived=True).status_code == 200
    assert client.request("DELETE", f"/api/profiles/{pid}", headers=SAME, json={}).status_code == 409
    mid = start(client, tournament)
    config = client.get(f"/api/matches/{mid}/config").json()
    assert config["profiles"] == {"Anna": pid, "Spieler 4": None}
    assert detail(client, tournament)["participants"][0]["name"] == "Anna"


def test_start_is_atomic_on_write_failure_and_duplicate_requests(client):
    tournament = create(client)
    store = client.app.state.matches.store
    from test_storage_store import ConnProxy

    def fail_link(kind, sql, _):
        if kind == "execute" and sql.startswith("INSERT INTO tournament_log"):
            raise sqlite3.OperationalError("disk full")

    original = store._conn
    store._conn = ConnProxy(original, fail_link)
    try:
        assert start_request(client, tournament, 2).status_code == 503
    finally:
        store._conn = original
    assert detail(client, tournament) == tournament
    assert store.match_ids() == ()
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(lambda _: start_request(client, tournament, 2).status_code, range(2)))
    assert statuses == [201, 409]
    assert store.match_ids() == (pair(detail(client, tournament), 2)["match_id"],)


def test_unrelated_open_match_remains_untouched(client):
    tournament = create(client)
    normal = new_match(client)
    assert start_request(client, tournament, 2).status_code == 409
    assert get_state(client, normal["match_id"]) == normal
    assert detail(client, tournament) == tournament


@pytest.mark.parametrize("options", [
    {"participants": lineup(3)}, {"participants": lineup(9)},
    {"participants": [{"guest_name": "A"}, {"guest_name": " A "}, *lineup()[2:]]},
    {"participants": [{"guest_name": "  "}, *lineup()[1:]]},
    {"participants": [{"bot_level": 1}, *lineup()[1:]]},
    {"participants": [{"guest_name": "A", "profile_id": None}, *lineup()[1:]]},
    {"participants": [{"profile_id": "ungueltig"}, *lineup()[1:]]},
    {"rules": {"rules_version": "count-up-v1"}}, {"rules": {"rules_version": "unbekannt"}},
    {"rules": {"start_score": 100002}}, {"rules": {"start_score": "301"}},
    {"rules": {"teams": []}}, {"rules": {"replace_match_ids": ["m"]}},
    {"seed": 1}, {"seeding": "random", "seed": True}, {"seeding": "random", "seed": -1},
    {"teams": []}, {"seeding": "other"},
])
def test_invalid_create_leaves_no_tournament_or_match(client, options):
    response = client.post(ROOT, headers=SAME, json={"participants": lineup(), **options})
    assert response.status_code == 422, response.text
    assert client.get(ROOT).json()["tournaments"] == []
    assert client.get("/api/matches").json()["matches"] == []


@pytest.mark.parametrize("guest_name", ["\u0085", "\u2003\u0085", "\u00a0\u3000", "\ufeff\u0085\ufeff"])
def test_unicode_whitespace_only_guests_are_rejected_before_save(client, guest_name):
    response = client.post(ROOT, headers=SAME, json={
        "participants": [{"guest_name": guest_name}, *lineup()[1:]],
    })
    assert response.status_code == 422 and response.json() == {"detail": "empty_guest_name", "slot": 1}
    assert client.get(ROOT).json()["tournaments"] == []


def test_normalized_unicode_guest_name_is_used_by_match_and_backup(client, tmp_path):
    tournament = create(client, participants=[{"guest_name": "\ufeff\u0085\u2003Anna\u0085\ufeff"}, *lineup()[1:]])
    assert tournament["participants"][0]["name"] == "Anna"
    mid = start(client, tournament)
    assert list(get_state(client, mid)["scores"]) == ["Anna", "Spieler 4"]
    saved = create_backup(tmp_path / "localdarts.db", tmp_path / "backups",
                          now=datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert verify_backup(saved.path).ok


def test_api_security_missing_id_and_stale_start(client):
    assert client.post(ROOT, json={"participants": lineup()}).status_code == 403
    assert client.get(f"{ROOT}/unbekannt").status_code == 404
    response = client.post(f"{ROOT}/unbekannt/start", headers=SAME, json={"pair_id": 2})
    assert response.status_code == 404
    tournament = create(client)
    for invalid in ("2", 0, 8, None):
        assert start_request(client, tournament, invalid).status_code == 422
    assert start_request(client, tournament, 3).status_code == 409
    assert detail(client, tournament) == tournament


def test_unknown_and_archived_profiles_cannot_enter(client):
    pid = profile(client, "Anna")["profile_id"]
    assert patch(client, pid, archived=True).status_code == 200
    for rejected in (pid, "1162e9be-ca0f-40f3-8217-300c07f8459b"):
        result = client.post(ROOT, headers=SAME, json={"participants": [{"profile_id": rejected}, *lineup()[1:]]})
        assert result.status_code == 409 and result.json()["detail"] == "profile_unavailable"
    assert client.get(ROOT).json()["tournaments"] == []


def test_backup_detects_tournament_only_changes_and_restores_bracket(tmp_path, clock):
    source = tmp_path / "source"
    db = source / "localdarts.db"
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    with make_client(make_app(source, clock)) as client:
        initial = create_backup(db, tmp_path / "initial", now=now)
        tournament = create(client)
        assert changed_since_backup(db, initial.path, {})
        mid = start(client, tournament)
        finish(client, mid, FINISH_VISITS)
        before_abort = create_backup(db, tmp_path / "before-abort", now=now)
        assert not changed_since_backup(db, before_abort.path, {})
        assert client.post(f"{ROOT}/{tournament['tournament_id']}/abort", headers=SAME, json={}).status_code == 200
        assert changed_since_backup(db, before_abort.path, {})
        expected = detail(client, tournament)
        before_hide = create_backup(db, tmp_path / "before-hide", now=now)
        assert not changed_since_backup(db, before_hide.path, {})
        assert client.post(f"{ROOT}/{tournament['tournament_id']}/hide", headers=SAME, json={}).status_code == 204
        assert changed_since_backup(db, before_hide.path, {})
        saved = create_backup(db, tmp_path / "backups", now=now)
        assert verify_backup(saved.path).ok
    restored = tmp_path / "restored"
    restore_backup(saved.path, restored)
    with make_client(make_app(restored, clock)) as client:
        assert client.get(ROOT).json()["tournaments"] == []
        assert detail(client, tournament) == expected
        assert get_state(client, mid)["winner"] == "Spieler 1"


def test_only_closed_tournaments_can_be_hidden_and_played_data_stays_intact(client):
    pids = [profile(client, name)["profile_id"] for name in ("Anna", "Ben")]
    tournament = create(client, participants=[{"profile_id": pid} for pid in pids] + lineup()[2:])
    tid = tournament["tournament_id"]
    hide_url = f"{ROOT}/{tid}/hide"
    assert client.post(f"{ROOT}/unbekannt/hide", headers=SAME, json={}).status_code == 404
    assert client.post(hide_url, headers=SAME, json={}).status_code == 409
    for _ in range(3):
        mid = start(client, tournament)
        finish(client, mid, FINISH_VISITS)
    closed = detail(client, tournament)
    assert closed["status"] == "finished"
    stats_url = f"/api/profiles/{pids[0]}/stats"
    stats = client.get(stats_url).json()
    assert stats["matches"] > 0 and "elo" in stats
    assert client.post(hide_url, headers=SAME, json={}).status_code == 204
    assert client.post(hide_url, headers=SAME, json={}).status_code == 204
    assert client.get(ROOT).json()["tournaments"] == []
    assert client.get(f"{ROOT}/by-match/{mid}").json()["tournament_id"] == tid
    assert detail(client, tournament) == closed
    assert client.get(stats_url).json() == stats
    assert tid in client.app.state.matches.store.tournament_ids()


def test_unhide_removes_the_store_marker_idempotently(tmp_path):
    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        tid = store.create_tournament(
            [(i, f"Spieler {i}", None) for i in range(1, 5)],
            {"rules_version": "x01-v1", "start_score": 301}, None, 1.0,
        )
        store.hide_tournament(tid)
        assert store.tournament_ids(include_hidden=False) == ()
        for _ in range(2):
            store.unhide_tournament(tid)
            assert store.tournament_ids(include_hidden=False) == (tid,)
        with sqlite3.connect(tmp_path / "localdarts.db") as conn:
            assert conn.execute("SELECT value FROM schema_meta WHERE key = ?",
                                (storage.HIDDEN_TOURNAMENT_PREFIX + tid,)).fetchone() is None


def test_list_hidden_and_unhide_tournament(client):
    tid = create(client)["tournament_id"]
    visible = create(client)["tournament_id"]
    url = f"{ROOT}/{tid}"
    assert client.post(f"{url}/abort", headers=SAME, json={}).status_code == 200
    assert client.post(f"{url}/hide", headers=SAME, json={}).status_code == 204

    def listed(query=""):
        response = client.get(ROOT + query)
        assert response.status_code == 200
        return {row["tournament_id"]: row["hidden"] for row in response.json()["tournaments"]}

    assert listed() == {visible: False}
    assert listed("?hidden=0") == {visible: False}
    assert listed("?hidden=1") == {visible: False, tid: True}
    for _ in range(2):
        response = client.post(f"{url}/unhide", headers=SAME, json={})
        assert response.status_code == 204 and response.content == b""
        assert listed() == {visible: False, tid: False}
    assert client.post(f"{ROOT}/unbekannt/unhide", headers=SAME, json={}).status_code == 404


def test_unhide_checks_origin_and_body_before_mutating(client):
    tid = create(client)["tournament_id"]
    url = f"{ROOT}/{tid}"
    assert client.post(f"{url}/abort", headers=SAME, json={}).status_code == 200
    assert client.post(f"{url}/hide", headers=SAME, json={}).status_code == 204
    assert client.post(f"{url}/unhide", json={}).status_code == 403
    assert client.post(f"{url}/unhide", headers={**SAME, "Origin": "http://example.test"}, json={}).status_code == 403
    assert client.post(f"{url}/unhide", headers=SAME, content="{}").status_code == 403
    assert client.post(f"{url}/unhide", headers=SAME, json={"unexpected": True}).status_code == 422
    assert client.post(f"{url}/unhide", headers=SAME, json={"padding": "x" * (1024 * 1024)}).status_code == 413
    assert client.get(ROOT).json()["tournaments"] == []


def test_backup_rejects_partie_link_with_other_players(tmp_path, clock):
    source = tmp_path / "source"
    with make_client(make_app(source, clock)) as client:
        tournament = create(client)
        mid = new_match(client, players=["Anna", "Dana"])["match_id"]
    saved = create_backup(source / "localdarts.db", tmp_path / "backups",
                          now=datetime(2026, 12, 1, tzinfo=timezone.utc))
    with closing(sqlite3.connect(saved.path / "localdarts.db", isolation_level=None)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute(
            "INSERT INTO tournament_log (tournament_id, pair_id, match_id, first_seed, second_seed) VALUES (?,2,?,1,4)",
            (tournament["tournament_id"], mid),
        )
    refresh_checksum(saved.path, "localdarts.db")
    verdict = verify_backup(saved.path)
    assert not verdict.ok and any("Aufstellung oder Regeln von Partie" in item for item in verdict.problems)


def test_v3_migrates_additively_and_old_backup_remains_valid(tmp_path, clock):
    source = tmp_path / "source"
    source.mkdir()
    db = source / "localdarts.db"
    with closing(sqlite3.connect(db)) as conn, conn:
        for statement in (*storage._SCHEMA_V1, *storage._SCHEMA_V2, *storage._SCHEMA_V3):
            conn.execute(statement)
        conn.executemany("INSERT INTO schema_meta VALUES (?, ?)", [
            ("schema_version", "3"), ("setting:diagnostic_captures", "true"),
        ])
    saved = create_backup(db, tmp_path / "backups", now=datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert verify_backup(saved.path).schema_version == 3
    with closing(EventStore(db)) as store:
        assert store.schema_version() == 6 and store.diagnostic_captures()
    with make_client(make_app(source, clock)) as client:
        assert client.get(ROOT).json()["tournaments"] == []
        create(client)


@pytest.mark.parametrize("handicap", [False, True])
def test_tournament_rejects_unfinishable_start_three(client, handicap):
    """Review X-2: Startwert 3 mit Double-In/Double-Out darf nicht erst beim Paarungsstart scheitern."""
    rules = {"in_rule": "DOUBLE", "out_rule": "DOUBLE"} | ({} if handicap else {"start_score": 3})
    participants = [{"guest_name": name} for name in "ABCD"]
    if handicap:
        participants[0]["start_score"] = 3
    response = client.post("/api/tournaments", headers=SAME, json={"participants": participants, "rules": rules})
    assert response.status_code == 422, response.text
