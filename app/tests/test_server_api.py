"""PK-06: API-Ablauf, Statuscodes, Duplikate, Resume (EVT-02, EVT-04)."""
from __future__ import annotations

import pytest

from test_server_support import (  # noqa: F401
    DART_KEYS, OWN_ORIGIN, SAME, STATE_KEYS, WS_BASE, client, clock, command, dart, get_state, make_app,
    make_client, new_match, next_visit, ok, unwrap,
)
import asyncio
import importlib.metadata
import importlib.util
import json
import socket
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from time import perf_counter


# --- Ablauf ---------------------------------------------------------------

def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "write_failed": False, "backup_failed": False}


def test_create_returns_201_with_state(client):
    r = client.post("/api/matches", json={"players": ["Anna", "Ben"]}, headers=SAME)
    assert r.status_code == 201
    state = r.json()
    assert state["status"] == "LAEUFT"
    assert state["current_player"] == "Anna"


def test_defaults_of_new_match(client):
    state = new_match(client)
    assert state["scores"] == {"Anna": 501, "Ben": 501}
    assert state["rules_version"] == "x01-v1"
    assert state["match_id"]
    assert state["mode"] == "AUTOMATIK_FREI"
    assert state["board"] == "UNBEKANNT"
    assert state["armed"] is False


def test_default_in_rule_is_straight(client):
    mid = new_match(client)["match_id"]
    assert ok(dart(client, mid, "S5"))["scores"]["Anna"] == 496


def test_default_out_rule_is_double(client):
    mid = new_match(client, start_score=301)["match_id"]
    for segment in ("T20", "T20", "T20"):
        ok(dart(client, mid, segment))
    ok(next_visit(client, mid))
    ok(dart(client, mid, "MISS"))
    ok(next_visit(client, mid))
    ok(dart(client, mid, "T20"))
    state = ok(dart(client, mid, "T20"))  # Rest 1 ist bei Double-Out ein Bust
    assert state["provisional_bust"] is True
    assert state["scores"]["Anna"] == 121


def test_default_single_leg_ends_match(client):
    mid = new_match(client, players=["Anna"], start_score=301, out_rule="STRAIGHT")["match_id"]
    for segment in ("T20", "T20", "T20"):
        ok(dart(client, mid, segment))
    ok(next_visit(client, mid))
    for segment in ("T20", "T20", "S1"):
        ok(dart(client, mid, segment))
    assert ok(next_visit(client, mid))["status"] == "BEENDET"


def test_explicit_settings_and_match_id(client):
    state = new_match(
        client, players=["Anna"], start_score=301, in_rule="DOUBLE", out_rule="STRAIGHT",
        legs_to_win_set=2, sets_to_win_match=3, match_id="m-1",
    )
    assert state["match_id"] == "m-1"
    assert state["scores"] == {"Anna": 301}
    assert state["in_open"] is False
    assert ok(dart(client, "m-1", "S5"))["scores"]["Anna"] == 301  # Double-In greift


def test_generated_match_ids_differ(client):
    first = new_match(client)["match_id"]
    ok(command(client, first, "abort"))
    assert first != new_match(client)["match_id"]


def test_start_requires_confirmation_and_persists_abort_before_start(tmp_path, clock):
    from localdarts.game import EventType
    from localdarts.storage import EventStore

    with make_client(make_app(tmp_path, clock)) as client:
        mid = new_match(client)["match_id"]
        before = ok(dart(client, mid, "T20"))
        body = {"lineup": [{"slot": 1, "guest_name": "Cleo"}]}
        refused = client.post("/api/matches", json=body, headers=SAME)
        assert refused.status_code == 409, refused.text
        assert refused.json() == {"detail": "match_in_progress", "matches": [
            {"match_id": mid, "players": ["Anna", "Ben"], "scores": {"Anna": 441, "Ben": 501}},
        ]}
        assert get_state(client, mid) == before
        assert len(client.get("/api/matches").json()["matches"]) == 1

        with client.websocket_connect(f"{WS_BASE}/ws/matches/{mid}", headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()["state"] == before
            assert ws.receive_json()["type"] == "live"
            created = client.post("/api/matches", json={**body, "replace_match_ids": [mid]}, headers=SAME)
            assert created.status_code == 201, created.text
            current = created.json()
            assert current["status"] == "LAEUFT"
            assert current["scores"] == {"Cleo": 501}
            stopped = ws.receive_json()["state"]
            assert stopped["status"] == "ABGEBROCHEN"
            assert stopped["scores"] == before["scores"]
            assert stopped["revision"] == before["revision"] + 1

    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        old_events = store.load_events(mid)
        new_events = store.load_events(current["match_id"])
        assert [event.type for event in old_events] == [
            EventType.MATCH_STARTED, EventType.DART_RECORDED, EventType.MATCH_ABORTED,
        ]
        assert old_events[-1].at < new_events[0].at

    with make_client(make_app(tmp_path, clock)) as restarted:
        assert get_state(restarted, mid) == stopped
        assert get_state(restarted, current["match_id"]) == current
        refused = restarted.post(f"/api/matches/{mid}/resume", json={}, headers=SAME)
        assert refused.status_code == 409
        assert refused.json()["reason"] == "match_finished"


def test_resume_list_and_start_check_skip_thousand_indexed_legacy_matches(tmp_path, clock, monkeypatch):
    from helpers import GameDriver, config
    from localdarts.game import MatchStatus
    from localdarts.server.exports import Exports
    from localdarts.storage import EventStore, GameSession

    game = GameDriver(config())
    for _ in range(36):
        game.throws("MISS", "MISS", "MISS")
        game.advance()
    game.reach_rest(40)
    game.play("D20")
    game.advance()
    assert game.view.status is MatchStatus.BEENDET
    assert game.record("MISS").reason == "match_finished"

    path = tmp_path / "localdarts.db"
    with closing(EventStore(path)) as store:
        GameSession.start(store, config(("Anna", "Ben"), match_id="running"), clock())
    started = game.match.events[0].to_dict()["data"]
    tail = [(e.seq, str(e.type), e.at, e.command_id, json.dumps(e.to_dict()["data"])) for e in game.match.events[1:]]
    with closing(sqlite3.connect(path)) as conn, conn:
        for i in range(1_000):
            mid = f"archive-{i}"
            config_json = json.dumps({**started, "match_id": mid})
            conn.execute("INSERT INTO matches VALUES (?, ?)", (mid, config_json))
            conn.execute("INSERT INTO events VALUES (?, 1, 'MATCH_STARTED', 0.0, ?, ?)", (mid, f"start:{mid}", config_json))
            conn.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)", ((mid, *row) for row in tail))

    # Der freiwillige Berichtsexport läuft getrennt von der Startprüfung.
    monkeypatch.setattr(Exports, "_drain", lambda self: None)
    loaded = []
    load_match = EventStore.load_match

    def track_replay(store, mid):
        loaded.append(mid)
        return load_match(store, mid)

    monkeypatch.setattr(EventStore, "load_match", track_replay)
    expected = {"matches": [{"match_id": "running", "players": ["Anna", "Ben"], "status": "LAEUFT"}]}
    resume_list = "/api/matches?unfinished=true"
    startup = perf_counter()
    with make_client(make_app(tmp_path, clock)) as client:
        print(f"Serverstart mit 1000 Altpartien à {len(tail) + 1} Ereignissen: {perf_counter() - startup:.3f} s")
        assert loaded == []
        started_at = perf_counter()
        response = client.get(resume_list)
        print(f"Erste Fortsetzen-Liste mit Nachtrag: {perf_counter() - started_at:.3f} s")
        assert response.status_code == 200, response.text
        assert response.json() == expected
        assert len({mid for mid in loaded if mid.startswith("archive-")}) == 1_000

        loaded.clear()
        start = perf_counter()
        response = client.post("/api/matches", json={"players": ["Cleo"]}, headers=SAME)
        elapsed = perf_counter() - start
        print(f"Startprüfung mit 1000 regulär abgeschlossenen Altpartien: {elapsed:.3f} s")
        assert response.status_code == 409, response.text
        assert response.json() == {"detail": "match_in_progress", "matches": [
            {"match_id": "running", "players": ["Anna", "Ben"], "scores": {"Anna": 501, "Ben": 501}},
        ]}
        assert elapsed < 1.5
        assert set(loaded) <= {"running"}

    loaded.clear()
    with make_client(make_app(tmp_path, clock)) as restarted:
        assert loaded == []
        started_at = perf_counter()
        response = restarted.get(resume_list)
        elapsed = perf_counter() - started_at
        print(f"Fortsetzen-Liste mit 1000 nachgetragenen Altpartien nach Neustart: {elapsed:.3f} s")
        assert response.status_code == 200, response.text
        assert response.json() == expected
        assert elapsed < 1.5
        assert set(loaded) <= {"running"}


def test_unplayable_legacy_match_warns_on_start_and_other_match_remains_resumable(tmp_path, clock, caplog):
    from helpers import config
    from localdarts.game import Event, EventType
    from localdarts.storage import EventStore, GameSession

    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        GameSession.start(store, config(match_id="broken"), clock())
        store.append("broken", [Event(2, EventType.MODE_CHANGED, clock(), "old-mode", {"mode": "INVALID"})])
        good = GameSession.start(store, config(("Anna",), match_id="good"), clock()).state()

    with make_client(make_app(tmp_path, clock)) as client:
        assert client.get("/api/health").status_code == 200
        assert get_state(client, "good")["scores"] == dict(good.scores)
        assert client.get("/api/matches/missing").status_code == 404
        resumed = ok(client.post("/api/matches/good/resume", json={}, headers=SAME))
        assert resumed["mode"] == "RECOVERY_PRUEFUNG"
        response = client.get("/api/matches?unfinished=true")
        assert response.status_code == 200, response.text
        assert response.json() == {"matches": [{"match_id": "good", "players": ["Anna"], "status": "LAEUFT"}]}

        for confirmation in ({}, {"replace_match_ids": ["broken", "good"]}):
            result = client.post("/api/matches", json={"players": ["Ben"], **confirmation}, headers=SAME)
            assert result.status_code == 409, result.text
            assert result.json() == {"detail": "match_status_unknown", "matches": [
                {"match_id": "broken", "status": "STATUS_UNKLAR"},
            ]}
            assert get_state(client, "good") == resumed
        assert client.app.state.matches.store.match_ids() == ("broken", "good")
        assert any("Status unklar" in record.message and "broken" in record.message for record in caplog.records)


@pytest.mark.parametrize("replace", [False, True], ids=["first-start", "confirmed-replacement"])
def test_two_concurrent_starts_leave_only_one_running_match(client, replace):
    body = {}
    if replace:
        body["replace_match_ids"] = [new_match(client)["match_id"]]
    gate = threading.Barrier(2, timeout=5)

    def start(name):
        gate.wait()
        return client.post("/api/matches", json={**body, "players": [name]}, headers=SAME)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start, ["Cleo", "Dirk"]))
    refused, created = sorted(results, key=lambda r: -r.status_code)
    assert (refused.status_code, created.status_code) == (409, 201), [r.text for r in results]
    mid = created.json()["match_id"]
    assert refused.json()["matches"][0]["match_id"] == mid
    assert [m["match_id"] for m in client.get("/api/matches").json()["matches"] if m["status"] != "ABGEBROCHEN"] == [mid]


def test_legacy_unfinished_matches_remain_resumable_and_are_replaced_together(tmp_path, clock):
    from localdarts.game import EventType, MatchConfig
    from localdarts.storage import EventStore, GameSession

    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        GameSession.start(store, MatchConfig(match_id="anna", players=("Anna",)), clock())
        GameSession.start(store, MatchConfig(match_id="ben", players=("Ben",)), clock())

    with make_client(make_app(tmp_path, clock)) as client:
        assert [(m["match_id"], m["status"]) for m in client.get("/api/matches").json()["matches"]] == [
            ("anna", "LAEUFT"), ("ben", "LAEUFT"),
        ]
        state = ok(client.post("/api/matches/anna/resume", json={}, headers=SAME))
        assert state["mode"] == "RECOVERY_PRUEFUNG"
        assert state["scores"] == {"Anna": 501}
        body = {"players": ["Cleo"]}
        for confirmation in ({}, {"replace_match_ids": ["anna"]}):
            refused = client.post("/api/matches", json={**body, **confirmation}, headers=SAME)
            assert refused.status_code == 409, refused.text
            assert {m["match_id"] for m in refused.json()["matches"]} == {"anna", "ben"}
            assert get_state(client, "anna") == state
            assert get_state(client, "ben")["status"] == "LAEUFT"
        new = new_match(client, **body, replace_match_ids=["ben", "anna"])
        assert new["status"] == "LAEUFT"

    with closing(EventStore(tmp_path / "localdarts.db")) as store:
        assert store.unfinished_matches() == (new["match_id"],)
        assert [event.type for event in store.load_events("anna")] == [
            EventType.MATCH_STARTED, EventType.MODE_CHANGED, EventType.MATCH_ABORTED,
        ]
        assert [event.type for event in store.load_events("ben")] == [EventType.MATCH_STARTED, EventType.MATCH_ABORTED]


def test_invalid_confirmed_lineup_keeps_running_match(client):
    before = new_match(client)
    result = client.post("/api/matches", json={
        "lineup": [{"slot": 1, "guest_name": "Anna"}, {"slot": 2, "guest_name": "Anna"}],
        "replace_match_ids": [before["match_id"]],
    }, headers=SAME)
    assert result.status_code == 422, result.text
    assert result.json()["detail"] == "duplicate_players"
    assert get_state(client, before["match_id"]) == before


def test_replacement_does_not_start_if_abort_cannot_be_saved(client, monkeypatch):
    from localdarts.storage import StorageError

    before = new_match(client)

    def fail_append(*_args, **_kwargs):
        raise StorageError("Schreibfehler im Test")

    monkeypatch.setattr(client.app.state.matches.store, "append", fail_append)
    result = client.post("/api/matches", json={"players": ["Cleo"],
                         "replace_match_ids": [before["match_id"]]}, headers=SAME)
    assert result.status_code == 503, result.text
    assert get_state(client, before["match_id"]) == before
    assert len(client.get("/api/matches").json()["matches"]) == 1


def test_create_rejects_match_id_differing_only_in_case_after_restart(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as first:
        original = new_match(first, match_id="SpielA", players=["Anna"])
    with make_client(make_app(tmp_path, clock)) as second:
        response = second.post("/api/matches", json={"match_id": "spiela", "players": ["Ben"]}, headers=SAME)
        assert response.status_code == 409
        assert response.json()["detail"] == "match_id_case_conflict"
        assert get_state(second, "SpielA") == original
        assert second.get("/api/matches/spiela").status_code == 404


def test_list_contains_created_match(client):
    mid = new_match(client)["match_id"]
    r = client.get("/api/matches")
    assert r.status_code == 200
    assert mid in r.text


def test_three_darts_correction_next(client):
    mid = new_match(client)["match_id"]
    revision = get_state(client, mid)["revision"]
    state = None
    for offset, segment in enumerate(("T20", "T20", "T20"), start=1):
        state = ok(dart(client, mid, segment))
        assert state["revision"] == revision + offset
    assert state["scores"]["Anna"] == 321
    assert [d["slot"] for d in state["darts"]] == [1, 2, 3]
    assert state["current_player"] == "Anna"

    target = state["darts"][1]
    state = ok(command(client, mid, "correct_dart", dart_id=target["dart_id"], segment="S20",
                       base_revision=state["revision"]))
    assert state["scores"]["Anna"] == 361
    corrected = state["darts"][1]
    assert corrected["corrected"] is True
    assert corrected["raw_segment"] == target["raw_segment"]
    assert corrected["segment"] != corrected["raw_segment"]

    state = ok(next_visit(client, mid))
    assert state["current_player"] == "Ben"
    assert state["scores"] == {"Anna": 361, "Ben": 501}
    assert get_state(client, mid) == state


def test_501_to_checkout(client):
    mid = new_match(client)["match_id"]
    visits = [("T20", "T20", "T20"), ("MISS", "MISS", "MISS"),
              ("T20", "T20", "T20"), ("MISS", "MISS", "MISS")]
    for visit in visits:
        for segment in visit:
            ok(dart(client, mid, segment))
        ok(next_visit(client, mid))
    assert get_state(client, mid)["scores"] == {"Anna": 141, "Ben": 501}

    ok(dart(client, mid, "T20"))
    ok(dart(client, mid, "T19"))
    state = ok(dart(client, mid, "D12"))
    assert state["scores"]["Anna"] == 0
    assert state["provisional_checkout"] is True
    assert state["status"] == "LAEUFT"

    state = ok(next_visit(client, mid))
    assert state["status"] == "BEENDET"
    assert state["winner"] == "Anna"

    r = dart(client, mid, "S1", visit_id="any")
    assert r.status_code == 409
    assert r.json()["status"] == "REJECTED"


def test_state_json_form(client):
    mid = new_match(client)["match_id"]
    state = ok(dart(client, mid, "T20"))
    assert STATE_KEYS <= set(state)
    assert DART_KEYS <= set(state["darts"][0])
    assert state["status"] == "LAEUFT"
    assert state["mode"] == "AUTOMATIK_FREI"
    assert state["board"] == "UNBEKANNT"
    assert state["phase"] == "OFFEN"
    assert state["darts"][0]["source"] == "MANUELL"
    assert isinstance(state["revision"], int)
    assert isinstance(state["scores"], dict)
    assert isinstance(state["darts"], list)


def test_state_contains_no_python_repr(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20"))
    text = client.get(f"/api/matches/{mid}").text
    for marker in ("OperatingMode.", "VisitPhase.", "BoardState.", "MatchStatus.", "Source.", "Segment("):
        assert marker not in text


def test_response_envelope(client):
    mid = new_match(client)["match_id"]
    body = dart(client, mid, "S5").json()
    assert set(body) == {"status", "reason", "state"}
    assert body["status"] == "ACCEPTED"


def test_clock_supplies_time(client, clock):
    before = clock.calls
    mid = new_match(client)["match_id"]
    after_create = clock.calls
    assert after_create > before
    ok(dart(client, mid, "S5"))
    assert clock.calls > after_create


def test_set_mode_pause_blocks_dart(client):
    mid = new_match(client)["match_id"]
    state = ok(command(client, mid, "set_mode", mode="PAUSE"))
    assert state["mode"] == "PAUSE"
    r = dart(client, mid, "S5")
    assert r.status_code == 409
    assert r.json()["status"] == "REJECTED"
    assert get_state(client, mid)["darts"] == []


def test_abort(client):
    mid = new_match(client)["match_id"]
    assert ok(command(client, mid, "abort"))["status"] == "ABGEBROCHEN"
    assert dart(client, mid, "S5").status_code == 409


# --- Statuscodes ----------------------------------------------------------

def test_get_unknown_match_404(client):
    assert client.get("/api/matches/nope").status_code == 404


def test_command_unknown_match_404(client):
    assert command(client, "nope", "abort").status_code == 404


def test_rejected_409_with_state(client):
    mid = new_match(client)["match_id"]
    ok(command(client, mid, "set_mode", mode="MANUELL"))
    r = command(client, mid, "set_mode", mode="MANUELL")
    assert r.status_code == 409
    body = r.json()
    assert body["status"] == "REJECTED"
    assert body["reason"] == "mode_unchanged"
    assert body["state"]["match_id"] == mid


def test_fourth_dart_rejected(client):
    mid = new_match(client)["match_id"]
    for _ in range(3):
        ok(dart(client, mid, "S1"))
    r = dart(client, mid, "S1")
    assert r.status_code == 409
    assert len(get_state(client, mid)["darts"]) == 3


def test_stale_base_revision_on_record_dart_409(client):
    mid = new_match(client)["match_id"]
    stale = get_state(client, mid)["revision"]
    ok(dart(client, mid, "S1"))
    r = dart(client, mid, "S1", base_revision=stale)
    assert r.status_code == 409
    assert r.json()["status"] == "CONFLICT"
    assert len(get_state(client, mid)["darts"]) == 1


def test_evt04_second_correction_on_old_revision_conflicts(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "S1"))
    state = ok(dart(client, mid, "S2"))
    r2 = state["revision"]
    d1, d2 = (d["dart_id"] for d in state["darts"])

    after_k1 = ok(command(client, mid, "correct_dart", dart_id=d1, segment="S10", base_revision=r2))
    assert after_k1["revision"] == r2 + 1

    k2 = command(client, mid, "correct_dart", dart_id=d2, segment="S11", base_revision=r2)
    assert k2.status_code == 409
    assert k2.json()["status"] == "CONFLICT"
    now = get_state(client, mid)
    assert now == after_k1
    assert now["darts"][0]["corrected"] is True
    assert now["darts"][1]["corrected"] is False

    again = ok(command(client, mid, "correct_dart", dart_id=d2, segment="S11", base_revision=r2 + 1))
    assert again["scores"]["Anna"] == 501 - 21


@pytest.mark.parametrize("fields", [
    {"segment": "T25"}, {"segment": "S21"}, {"segment": "D0"}, {"segment": "S0"}, {"segment": ""},
    {"segment": "x" * 200}, {"segment": 20}, {"segment": None}, {"segment": ["T20"]},
    {"command_id": 123}, {"command_id": None}, {"base_revision": "eins"},
    {"visit_id": ["v"]},
], ids=repr)
def test_invalid_record_dart_422(client, fields):
    mid = new_match(client)["match_id"]
    before = get_state(client, mid)
    body = {"type": "record_dart", "command_id": "c1", "visit_id": before["current_visit_id"],
            "segment": "S1", "source": "MANUELL", **fields}
    r = client.post(f"/api/matches/{mid}/commands", json=body, headers=SAME)
    assert r.status_code == 422, r.text
    assert get_state(client, mid) == before


@pytest.mark.parametrize("type_", ["record_dart", "correct_dart", "manual_next", "set_mode", "abort"])
def test_missing_command_id_422(client, type_):
    mid = new_match(client)["match_id"]
    before = get_state(client, mid)
    body = {"type": type_, "visit_id": before["current_visit_id"], "segment": "S1",
            "source": "MANUELL", "dart_id": "d", "base_revision": 0, "mode": "PAUSE"}
    r = client.post(f"/api/matches/{mid}/commands", json=body, headers=SAME)
    assert r.status_code == 422, r.text
    assert get_state(client, mid) == before


@pytest.mark.parametrize("body", [
    {"type": "boom", "command_id": "c"}, {"command_id": "c"}, {"type": 5, "command_id": "c"},
    {"type": "set_mode", "command_id": "c"}, {"type": "set_mode", "command_id": "c", "mode": "NOPE"},
    {"type": "correct_dart", "command_id": "c", "segment": "S1", "base_revision": 0},
    {"type": "resolve_conflict", "command_id": "c"},
    [], "text", 5,
], ids=repr)
def test_invalid_command_shape_422(client, body):
    mid = new_match(client)["match_id"]
    r = client.post(f"/api/matches/{mid}/commands", json=body, headers=SAME)
    assert r.status_code == 422, r.text


@pytest.mark.parametrize("raw", [b"{", b"", b"\xff\xfe", b"[" * 8000],
                         ids=["cut", "empty", "bytes", "deep"])
def test_malformed_json_422(client, raw):
    mid = new_match(client)["match_id"]
    r = client.post(f"/api/matches/{mid}/commands", content=raw,
                    headers={**SAME, "Content-Type": "application/json"})
    assert r.status_code == 422, r.text


@pytest.mark.parametrize("body", [
    {}, {"players": []}, {"players": "Anna"}, {"players": [1, 2]},
    {"players": [f"P{i}" for i in range(101)]}, {"players": ["A", "A"]},
    {"players": ["A"], "start_score": 100002}, {"players": ["A"], "start_score": "501"},
    {"players": ["A"], "in_rule": "NOPE"}, {"players": ["A"], "out_rule": 1},
    {"players": ["A"], "legs_to_win_set": 0}, {"players": ["A"], "sets_to_win_match": -1},
    {"players": ["A"], "legs_to_win_set": "x"},
], ids=repr)
def test_invalid_create_422(client, body):
    r = client.post("/api/matches", json=body, headers=SAME)
    assert r.status_code == 422, r.text
    assert client.get("/api/matches").json() in ([], {"matches": []})


def test_existing_match_id_is_not_overwritten(client):
    new_match(client, match_id="m-1", players=["Anna"])
    ok(dart(client, "m-1", "S5"))
    r = client.post("/api/matches", json={"match_id": "m-1", "players": ["Ben"]}, headers=SAME)
    assert 400 <= r.status_code < 500
    assert get_state(client, "m-1")["scores"] == {"Anna": 496}


# --- Schreibfehler --------------------------------------------------------

def test_not_saved_503_without_effect(client, monkeypatch):
    from localdarts.storage import EventStore, StorageError

    mid = new_match(client)["match_id"]
    before = get_state(client, mid)

    def boom(self, match_id, events, **_kwargs):
        raise StorageError("disk full at C:/geheim/pfad/darts.sqlite")

    with monkeypatch.context() as m:
        m.setattr(EventStore, "append", boom)
        r = dart(client, mid, "T20", command_id="c1")
        assert r.status_code == 503
        assert r.json()["status"] == "NOT_SAVED"
        assert "geheim" not in r.text
        assert get_state(client, mid) == before
        assert client.get("/api/health").json()["write_failed"] is True

    state = ok(dart(client, mid, "T20", command_id="c1"))
    assert state["scores"]["Anna"] == 441
    assert client.get("/api/health").json()["write_failed"] is False


# --- Doppelte command_id (EVT-02) -----------------------------------------

def test_duplicate_dart_has_no_effect(client):
    mid = new_match(client)["match_id"]
    first = ok(dart(client, mid, "T20", command_id="c1"))
    r = dart(client, mid, "T20", command_id="c1")
    assert r.status_code == 200
    assert r.json()["status"] == "DUPLICATE"
    assert r.json()["state"] == first
    assert get_state(client, mid) == first


def test_duplicate_manual_next_keeps_following_player(client):
    mid = new_match(client)["match_id"]
    visit = get_state(client, mid)["current_visit_id"]
    ok(dart(client, mid, "S1"))
    first = ok(next_visit(client, mid, visit_id=visit, command_id="n1"))
    r = next_visit(client, mid, visit_id=visit, command_id="n1")
    assert (r.status_code, r.json()["status"]) == (200, "DUPLICATE")
    assert get_state(client, mid) == first


def test_second_click_new_id_old_visit_rejected(client):
    mid = new_match(client)["match_id"]
    visit = get_state(client, mid)["current_visit_id"]
    ok(dart(client, mid, "S1"))
    first = ok(next_visit(client, mid, visit_id=visit))
    r = next_visit(client, mid, visit_id=visit)
    assert (r.status_code, r.json()["status"]) == (409, "REJECTED")
    assert get_state(client, mid) == first
    assert first["current_player"] == "Ben"


def test_dart_with_old_visit_not_booked_on_next_player(client):
    mid = new_match(client)["match_id"]
    visit = get_state(client, mid)["current_visit_id"]
    ok(dart(client, mid, "S1"))
    state = ok(next_visit(client, mid, visit_id=visit))
    assert dart(client, mid, "T20", visit_id=visit).status_code == 409
    assert get_state(client, mid) == state


# --- Nur manuelle Quelle ---------------------------------------------------

@pytest.mark.parametrize("source", ["AUTOMATISCH", "BOT", "manuell", "", None, 1])
def test_source_other_than_manual_refused(client, source):
    mid = new_match(client)["match_id"]
    before = get_state(client, mid)
    r = dart(client, mid, "T20", source=source)
    assert 400 <= r.status_code < 500, r.text
    assert get_state(client, mid) == before


@pytest.mark.parametrize("board", ["LEER_VERIFIZIERT", "BELEGT_VERIFIZIERT", "UNBEKANNT"])
def test_observe_board_refused(client, board):
    mid = new_match(client)["match_id"]
    before = get_state(client, mid)
    r = command(client, mid, "observe_board", board=board, visit_id=before["current_visit_id"])
    assert 400 <= r.status_code < 500, r.text
    assert get_state(client, mid) == before


# --- Resume ---------------------------------------------------------------

def test_resume_after_restart(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as first:
        mid = new_match(first)["match_id"]
        ok(dart(first, mid, "T20"))
        before = ok(dart(first, mid, "S5"))

    with make_client(make_app(tmp_path, clock)) as second:
        assert mid in second.get("/api/matches").text
        r = second.post(f"/api/matches/{mid}/resume", json={}, headers=SAME)
        assert r.status_code == 200, r.text
        state = unwrap(r.json())
        assert state["mode"] == "RECOVERY_PRUEFUNG"
        assert state["scores"] == before["scores"]
        assert [d["dart_id"] for d in state["darts"]] == [d["dart_id"] for d in before["darts"]]
        assert state["armed"] is False
        assert get_state(second, mid) == state

        continued = ok(dart(second, mid, "S1"))
        assert len(continued["darts"]) == 3


def test_team_lineup_recovers_shared_rest_and_rotation_after_restart(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as first:
        profile = first.post("/api/profiles", json={"name": "Anna"}, headers=SAME).json()
        response = first.post("/api/matches", headers=SAME, json={
            "lineup": [{"slot": 1, "profile_id": profile["profile_id"]},
                       {"slot": 3, "guest_name": "Ben"}, {"slot": 8, "guest_name": "Cem"}],
            "teams": [{"name": "Rot", "players": [1]}, {"name": "Blau", "players": [3, 8]}],
        })
        assert response.status_code == 201, response.text
        mid = response.json()["match_id"]
        ok(dart(first, mid, "T20"))
        ok(next_visit(first, mid))
        ok(dart(first, mid, "S20"))
        ok(next_visit(first, mid))
        ok(dart(first, mid, "S1"))
        before = ok(next_visit(first, mid))
        assert before["current_player"] == "Cem"
        assert before["visit_start_score"] == 481
        assert before["scores"] == {"Rot": 440, "Blau": 481}

    with make_client(make_app(tmp_path, clock)) as second:
        assert get_state(second, mid) == before
        assert second.get(f"/api/matches/{mid}/config").json()["teams"] == [
            {"name": "Rot", "players": ["Anna"]}, {"name": "Blau", "players": ["Ben", "Cem"]},
        ]
        resumed = second.post(f"/api/matches/{mid}/resume", json={}, headers=SAME)
        assert resumed.status_code == 200, resumed.text
        assert unwrap(resumed.json())["mode"] == "RECOVERY_PRUEFUNG"
        continued = ok(dart(second, mid, "T20"))
        assert continued["darts"][-1]["player"] == "Cem"
        assert continued["scores"] == {"Rot": 440, "Blau": 421}
        assert ok(next_visit(second, mid))["current_player"] == "Anna"


def test_four_teams_accept_eight_players(client):
    players = [f"P{i}" for i in range(8)]
    teams = [{"name": f"T{i}", "players": players[2 * i:2 * i + 2]} for i in range(4)]
    state = new_match(client, players=players, teams=teams)
    assert state["teams"] == teams
    assert state["scores"] == dict.fromkeys((team["name"] for team in teams), 501)
    assert client.get("/api/matches?unfinished=true").json()["matches"][0]["players"] == players


@pytest.mark.parametrize("teams", [
    [], [{"name": "Rot", "players": ["A", "B"]}],
    [{"name": "Rot", "players": ["A"]}, {"name": "Rot", "players": ["B"]}],
    [{"name": "Rot", "players": ["A", "B"]}, {"name": "Blau", "players": ["B"]}],
    [{"name": "Rot", "players": ["A"]}, {"name": "Blau", "players": ["C"]}],
])
def test_invalid_teams_do_not_replace_running_match(client, teams):
    existing = new_match(client)
    response = client.post("/api/matches", headers=SAME, json={
        "players": ["A", "B"], "teams": teams, "replace_match_ids": [existing["match_id"]],
    })
    assert response.status_code == 422, response.text
    assert get_state(client, existing["match_id"]) == existing


def test_duplicate_is_recognised_after_restart(tmp_path, clock):
    with make_client(make_app(tmp_path, clock)) as first:
        mid = new_match(first)["match_id"]
        ok(dart(first, mid, "T20", command_id="c1"))

    with make_client(make_app(tmp_path, clock)) as second:
        assert second.post(f"/api/matches/{mid}/resume", json={}, headers=SAME).status_code == 200
        r = dart(second, mid, "T20", command_id="c1")
        assert (r.status_code, r.json()["status"]) == (200, "DUPLICATE")
        assert len(get_state(second, mid)["darts"]) == 1


def test_resume_unknown_match_404(client):
    assert client.post("/api/matches/nope/resume", json={}, headers=SAME).status_code == 404


# ==== aus test_server_review1.py (Review 1, PK-06) ====================
# PK-06: Regressionstests aus Review 1 (EVT-04, Namensräume, Abbruch, Telemetrie).

# --- base_revision bei Korrekturen ------------------------------------------

@pytest.mark.parametrize("fields", [{}, {"base_revision": None}], ids=["fehlt", "null"])
def test_correction_requires_base_revision(client, fields):
    mid = new_match(client)["match_id"]
    state = ok(dart(client, mid, "S1"))
    r = command(client, mid, "correct_dart", dart_id=state["darts"][0]["dart_id"], segment="S2", **fields)
    assert r.status_code == 422, r.text
    assert get_state(client, mid) == state


# --- Reservierte Namensräume ------------------------------------------------

@pytest.mark.parametrize("command_id", ["resume:r:3", "resume:", "sys:x"])
@pytest.mark.parametrize("type_, fields", [
    ("record_dart", {"visit_id": "v0001", "segment": "S1"}),
    ("correct_dart", {"dart_id": "d", "segment": "S1", "base_revision": 0}),
    ("manual_next", {"visit_id": "v0001"}),
    ("set_mode", {"mode": "PAUSE"}),
    ("abort", {}),
], ids=["record", "correct", "next", "mode", "abort"])
def test_reserved_command_id_422(client, type_, fields, command_id):
    state = new_match(client)
    mid = state["match_id"]
    r = command(client, mid, type_, command_id=command_id, **fields)
    assert r.status_code == 422, r.text
    assert get_state(client, mid) == state


def test_reserved_word_elsewhere_in_id_is_allowed(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "S1", command_id="my-resume:1"))


def test_resume_without_recovery_mode_is_500_without_success(tmp_path, clock):
    """Review-Gegenfall: Altbestand im Store enthält schon die interne Resume-ID."""
    from localdarts.game import MatchConfig, RecordDart, Source, parse_segment
    from localdarts.storage import EventStore, GameSession

    store = EventStore(tmp_path / "localdarts.db")
    session = GameSession.start(store, MatchConfig("r", ("Anna",)), 1.0)
    command_ = RecordDart("resume:r:3", 2.0, "v0001", parse_segment("S1"), Source.MANUELL)
    assert session.handle(command_).status == "ACCEPTED"
    store.close()

    with make_client(make_app(tmp_path, clock)) as c:
        r = c.post("/api/matches/r/resume", json={}, headers=SAME)
        assert r.status_code == 500
        assert r.json() == {"detail": "internal_error"}
        assert c.get("/api/health").json()["write_failed"] is False
        refused = dart(c, "r", "S1", visit_id="v0001")
        assert (refused.status_code, refused.json()["reason"]) == (409, "resume_required")


# --- WebSocket-Abbruch ------------------------------------------------------

class FakeWebSocket:
    def __init__(self) -> None:
        self.sent = asyncio.Event()

    async def accept(self) -> None:
        pass

    async def send_json(self, _message) -> None:
        self.sent.set()

    async def close(self, code: int) -> None:
        pass

    async def receive(self) -> dict:
        await asyncio.Event().wait()
        return {}


def endpoint(app):
    return next(r.endpoint for r in app.routes if r.path == "/ws/matches/{match_id}")


async def finish(task: asyncio.Task) -> None:
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


def test_cancel_during_subscribe_leaves_no_subscription(tmp_path, clock):
    app = make_app(tmp_path, clock)
    with make_client(app) as c:
        mid = new_match(c)["match_id"]
        matches = app.state.matches
        real, entered, release = matches.subscribe, threading.Event(), threading.Event()

        def slow(subscription):
            entered.set()
            release.wait(5)
            return real(subscription)

        matches.subscribe = slow

        async def scenario():
            task = asyncio.create_task(endpoint(app)(FakeWebSocket(), mid))
            assert await asyncio.to_thread(entered.wait, 5)
            task.cancel()
            await asyncio.sleep(0)
            release.set()
            await asyncio.gather(task, return_exceptions=True)

        asyncio.run(scenario())
        assert matches.hub._subscribers == {}


def test_late_worker_cannot_register_closed_subscription():
    from localdarts.server.hub import Hub, Subscription

    hub = Hub()
    subscription = Subscription("m", None)
    hub.unsubscribe(subscription)
    hub.subscribe(subscription)
    assert hub._subscribers == {}


def test_cancel_during_stream_leaves_no_task_or_subscription(tmp_path, clock):
    app = make_app(tmp_path, clock)
    with make_client(app) as c:
        mid = new_match(c)["match_id"]

        async def scenario():
            ws = FakeWebSocket()
            task = asyncio.create_task(endpoint(app)(ws, mid))
            await asyncio.wait_for(ws.sent.wait(), 5)
            await asyncio.sleep(0)
            await finish(task)
            return asyncio.all_tasks() - {asyncio.current_task()}

        assert asyncio.run(scenario()) == set()
        assert app.state.matches.hub._subscribers == {}


# --- Telemetrie -------------------------------------------------------------

def test_telemetry_is_disabled_even_with_env(tmp_path, clock, monkeypatch):
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    app = make_app(tmp_path, clock)
    config = app._telemetry
    assert config["auto_configure"] is False
    for signal in ("tracing", "metrics", "logs", "operation_spans"):
        assert config[signal] is False, signal
    assert not app._native_telemetry.enabled()


def test_no_outbound_connection_on_start_and_requests(tmp_path, clock, monkeypatch):
    attempts: list = []
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_create = socket.create_connection

    def outward(address) -> bool:
        host = address[0] if isinstance(address, tuple) else address
        return host not in ("127.0.0.1", "::1", "localhost")

    def connect(self, address):
        if outward(address):
            attempts.append(address)
            raise OSError("Netzwerk im Test verboten")
        return real_connect(self, address)

    def connect_ex(self, address):
        if outward(address):
            attempts.append(address)
            return 1
        return real_connect_ex(self, address)

    def create_connection(address, *args, **kwargs):
        if outward(address):
            attempts.append(address)
            raise OSError("Netzwerk im Test verboten")
        return real_create(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "create_connection", create_connection)

    with make_client(make_app(tmp_path, clock)) as c:
        mid = new_match(c)["match_id"]
        ok(dart(c, mid, "T20"))
        assert c.get("/api/health").status_code == 200
        assert c.get("/gibt/es/nicht").status_code == 404
    assert attempts == []


def test_opentelemetry_sdk_is_not_installed():
    assert importlib.util.find_spec("opentelemetry.sdk") is None
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        importlib.metadata.version("opentelemetry-sdk")
