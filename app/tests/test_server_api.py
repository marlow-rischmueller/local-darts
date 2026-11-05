"""PK-06: API-Ablauf, Statuscodes, Duplikate, Resume (EVT-02, EVT-04)."""
from __future__ import annotations

import pytest

from test_server_support import (  # noqa: F401
    DART_KEYS, SAME, STATE_KEYS, client, clock, command, dart, get_state, make_app,
    make_client, new_match, next_visit, ok, unwrap,
)


# --- Ablauf ---------------------------------------------------------------

def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "write_failed": False}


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
    assert new_match(client)["match_id"] != new_match(client)["match_id"]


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
    {"players": ["A", "B", "C", "D", "E"]}, {"players": ["A", "A"]},
    {"players": ["A"], "start_score": 502}, {"players": ["A"], "start_score": "501"},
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

    def boom(self, match_id, events):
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
