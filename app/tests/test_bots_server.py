"""F3.9: persistierte Bot-Darts, Wiederherstellung und Buchungssperren."""
import time

import pytest

from localdarts.game import BoardState, EventType, Match, MatchConfig, ObserveBoard, RecordDart, Source, parse_segment
from localdarts.storage import EventStore
from test_server_support import SAME, client, clock, command, get_state, make_app, make_client, next_visit, ok  # noqa: F401


def _start(client, *, bot_first=False):
    lineup = [{"slot": 1, "guest_name": "Anna"}, {"slot": 2, "bot_level": 80}]
    if bot_first:
        lineup[0]["slot"], lineup[1]["slot"] = 2, 1
    response = client.post("/api/matches", json={"lineup": lineup, "start_score": 301}, headers=SAME)
    assert response.status_code == 201, response.text
    return response.json()


def _wait_state(client, mid, predicate):
    deadline = time.monotonic() + 10
    while True:
        state = get_state(client, mid)
        if predicate(state):
            return state
        assert time.monotonic() < deadline, state
        time.sleep(0.01)


def _finish_with_human_passing(client, mid):
    for _ in range(100):
        state = _wait_state(client, mid, lambda view: view["current_player"] == "Anna" or view["status"] == "BEENDET")
        if state["status"] == "BEENDET":
            return state
        ok(next_visit(client, mid, visit_id=state["current_visit_id"]))
    pytest.fail("Bot beendet das Spiel nicht")


def test_bot_versus_human_via_api_through_finish_and_replay_after_two_darts(tmp_path, clock):
    original, restored = tmp_path / "original", tmp_path / "restored"
    with make_client(make_app(original, clock, bot_interval=0)) as client:
        initial = _start(client)
        mid = initial["match_id"]
        assert initial["bot_levels"] == {"Bot 80": 80}
        finished = _finish_with_human_passing(client, mid)
        events = client.app.state.matches.store.load_events(mid)
        assert finished["winner"] == "Bot 80"
        assert all(d["player"] == "Bot 80" and d["source"] == "BOT" and len(d["position"]) == 2
                   for d in finished["darts"])
        assert finished["darts"][-1]["checkout"]
        assert finished["darts"][-1]["segment"].startswith("D")
        assert all(event.data["via"] == "MANUAL_NEXT"
                   for event in events if event.type == EventType.VISIT_FINALIZED)
        assert client.get(f"/api/matches/{mid}/stats").json()["match"]["Bot 80"]["darts"] == len(finished["darts"])

    assert events[0].data["bots"]["Bot 80"]["level"] == 80
    assert type(events[0].data["bots"]["Bot 80"]["seed"]) is int
    second_dart = [event.seq for event in events if event.type == EventType.DART_RECORDED][1]
    for prefix in (1, second_dart):
        directory = restored / str(prefix)
        store = EventStore(directory / "localdarts.db")
        try:
            config = MatchConfig.from_data(events[0].data)
            store.create_match(config, events[:prefix])
        finally:
            store.close()
        with make_client(make_app(directory, clock, bot_interval=0)) as client:
            before = get_state(client, mid)
            assert len(before["darts"]) == (0 if prefix == 1 else 2)
            assert len(get_state(client, mid)["darts"]) == len(before["darts"])
            assert client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME).status_code == 200
            resumed = _finish_with_human_passing(client, mid)
            assert resumed["darts"] == finished["darts"]
            assert resumed["scores"] == finished["scores"]


def test_camera_cannot_book_or_finalize_bot_visit_and_manual_correction_works(tmp_path, clock):
    with make_client(make_app(tmp_path, clock, bot_interval=60)) as client:
        initial = _start(client, bot_first=True)
        matches = client.app.state.matches
        match = matches.store.load_match(initial["match_id"])
        visit = initial["current_visit_id"]
        match.handle(ObserveBoard("empty", 10, BoardState.LEER_VERIFIZIERT, visit))
        before = match.state()
        assert before.armed
        outcome = match.handle(RecordDart("auto", 11, visit, parse_segment("T20"), Source.AUTOMATISCH))
        assert outcome.status == "CONFLICT"
        assert match.state() == before

        mid = initial["match_id"]
        manual = ok(command(client, mid, "record_dart", visit_id=visit, segment="S1"))
        changed = ok(command(client, mid, "correct_dart", dart_id=manual["darts"][0]["dart_id"],
                             base_revision=manual["revision"], segment="T20"))
        assert changed["scores"]["Bot 80"] == 241
        assert match.handle(RecordDart("manual", 12, visit, parse_segment("S1"), Source.MANUELL)).status == "ACCEPTED"
        match.handle(ObserveBoard("occupied", 13, BoardState.BELEGT_VERIFIZIERT, visit))
        match.handle(ObserveBoard("empty_again", 14, BoardState.LEER_VERIFIZIERT, visit))
        assert match.state().current_visit_id == visit
        assert match.state().scores["Bot 80"] == 300


def test_removed_bot_dart_does_not_reuse_a_random_slot_even_after_resume(tmp_path, clock):
    original, restored = tmp_path / "original", tmp_path / "restored"
    with make_client(make_app(original, clock, bot_interval=60)) as client:
        initial = _start(client, bot_first=True)
        mid = initial["match_id"]
        matches = client.app.state.matches
        for _ in range(3):
            assert matches.play_bot() == mid
        before = get_state(client, mid)
        ok(command(client, mid, "remove_dart", dart_id=before["darts"][0]["dart_id"],
                   base_revision=before["revision"]))
        events = matches.store.load_events(mid)
        assert matches.play_bot() == mid
        darts = get_state(client, mid)["darts"]
        assert darts[-1]["position"] not in [d["position"] for d in before["darts"]]
        assert [d["slot"] for d in darts if not d["removed"]] == [1, 2, 3]

    store = EventStore(restored / "localdarts.db")
    try:
        store.create_match(MatchConfig.from_data(events[0].data), events)
    finally:
        store.close()
    with make_client(make_app(restored, clock, bot_interval=60)) as client:
        ok(client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME))
        assert client.app.state.matches.play_bot() == mid
        assert get_state(client, mid)["darts"] == darts


def test_bot_tick_respects_human_pause_and_match_end(tmp_path, clock):
    with make_client(make_app(tmp_path, clock, bot_interval=60)) as client:
        initial = _start(client)
        mid = initial["match_id"]
        matches = client.app.state.matches
        assert matches.play_bot() is None
        assert get_state(client, mid) == initial

        current = ok(next_visit(client, mid))
        assert current["current_player"] == "Bot 80"
        paused = ok(command(client, mid, "set_mode", mode="PAUSE"))
        assert matches.play_bot() is None
        assert get_state(client, mid) == paused

        ok(command(client, mid, "set_mode", mode="MANUELL"))
        assert matches.play_bot() == mid
        assert len(get_state(client, mid)["darts"]) == 1
        while get_state(client, mid)["status"] != "BEENDET":
            view = get_state(client, mid)
            if view["current_player"] == "Anna":
                ok(next_visit(client, mid))
            else:
                assert matches.play_bot() == mid
                assert get_state(client, mid)["revision"] < 1000
        done = get_state(client, mid)
        assert matches.play_bot() is None
        assert get_state(client, mid) == done


def test_old_match_event_without_bots_keeps_human_behavior():
    old = Match.start(MatchConfig("old", ("Anna", "Bot 40")), 0)
    assert "bots" not in old.events[0].data
    restored = Match.replay(old.events)
    assert restored.state() == old.state()
    visit = restored.state().current_visit_id
    restored.handle(ObserveBoard("empty", 1, BoardState.LEER_VERIFIZIERT, visit))
    assert restored.handle(RecordDart("auto", 2, visit, parse_segment("T20"), Source.AUTOMATISCH)).status == "ACCEPTED"


@pytest.mark.parametrize("level", [0, 21, 110, "40", True, None])
def test_invalid_bot_levels_return_422(client, level):
    response = client.post("/api/matches", json={"lineup": [{"slot": 1, "bot_level": level}]}, headers=SAME)
    assert response.status_code == 422


def test_two_bots_at_same_level_get_distinct_names_and_seeds(client):
    response = client.post("/api/matches", json={"lineup": [
        {"slot": 1, "bot_level": 40}, {"slot": 2, "guest_name": "Bot 40"}, {"slot": 3, "bot_level": 40},
    ]}, headers=SAME)
    assert response.status_code == 201, response.text
    state = response.json()
    assert list(state["scores"]) == ["Bot 40 (2)", "Bot 40", "Bot 40 (3)"]
    assert state["bot_levels"] == {"Bot 40 (2)": 40, "Bot 40 (3)": 40}
    config = client.get(f"/api/matches/{state['match_id']}/config").json()
    assert len({bot["seed"] for bot in config["bots"].values()}) == 2
