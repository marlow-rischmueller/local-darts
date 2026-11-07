"""SIMULIERT: a full 501 game through worker JSONL, HTTP corrections and persistence.

The worker transport alone is replaced. The real bridge, server, engine, reports
and SQLite store run together. This is not a hardware or detection-accuracy test.
"""

import json

from localdarts.server import Settings, create_app
from localdarts.storage import EventStore
from test_live_bridge import Spawner, Tick, wait_for
from test_server_support import SAME, command, get_state, make_client, new_match


def test_complete_automatic_501_with_correction_takeout_checkout_and_new_game(tmp_path):
    spawner = Spawner()
    application = create_app(Settings(data_dir=tmp_path, live_worker=["fake-jsonl-worker"]),
                             clock=Tick(), live_spawn=spawner)
    bridge = application.state.live
    with make_client(application) as client:
        start = new_match(client, players=["A"])
        mid = start["match_id"]
        wait_for(lambda: spawner.procs and spawner.procs[-1].bindings(), what="initial match binding")
        proc = spawner.procs[-1]

        def line(message):
            if message["type"] in ("dart", "board"):
                message = {**message, "binding": proc.binding()}
            previous = bridge.status()["counters"]["lines"]
            proc.feed(message)
            wait_for(lambda: bridge.status()["counters"]["lines"] == previous + 1,
                     what="worker JSONL handled")

        def board(seq, state):
            line({"type": "board", "seq": seq, "board": state, "evidence": "synthetic-stable-state"})

        def dart(seq, segment, *, quality="SICHER", position=(0.0, 103.0)):
            line({"type": "dart", "seq": seq, "segment": segment, "quality": quality,
                  "x_mm": position[0], "y_mm": position[1], "spread_mm": 1.0,
                  "wire_distance_mm": 5.0, "cameras": ["S15", "S16", "S20"],
                  "debug": {"reason": "synthetic"}})

        line({"type": "hello", "protocol": 1, "worker": "full-game-fixture"})
        line({"type": "status", "ready": True, "reason": "synthetic source",
              "cameras": {cid: {"status": "ONLINE", "fps": 30.0} for cid in ("S15", "S16", "S20")},
              "calibration": "synthetic"})
        board(1, "LEER")
        assert get_state(client, mid)["armed"]

        # Visit 1: UNSICHER is booked immediately; correcting uses the HTTP engine command.
        dart(2, "S20", quality="UNSICHER", position=(0.0, 130.0))
        current = get_state(client, mid)
        assert current["scores"]["A"] == 481 and current["darts"][0]["uncertain"]
        first_id = current["darts"][0]["dart_id"]
        corrected = command(client, mid, "correct_dart", dart_id=first_id, segment="T20",
                            position=[0.0, 103.0], base_revision=current["revision"])
        assert corrected.status_code == 200
        assert corrected.json()["state"]["scores"]["A"] == 441
        dart(3, "T20", position=(2.0, 103.0))
        dart(4, "T20", position=(-2.0, 104.0))
        duplicates = bridge.status()["counters"]["duplicates"]
        dart(4, "T20")
        assert bridge.status()["counters"]["duplicates"] == duplicates + 1
        current = get_state(client, mid)
        assert current["scores"]["A"] == 321 and len(current["darts"]) == 3
        first_visit = current["current_visit_id"]
        board(5, "TEILENTNAHME")
        assert get_state(client, mid)["current_visit_id"] == first_visit
        board(6, "LEER")
        second_visit = get_state(client, mid)["current_visit_id"]
        assert second_visit != first_visit
        board(6, "LEER")  # repeated takeout must not create another visit
        board(7, "LEER")  # stable empty board also must not create another visit
        assert get_state(client, mid)["current_visit_id"] == second_visit

        # Visit 2: three automatic T20s, then full takeout.
        for seq in (8, 9, 10):
            dart(seq, "T20")
        assert get_state(client, mid)["scores"]["A"] == 141
        board(11, "LEER")
        assert get_state(client, mid)["current_visit_id"] != second_visit

        # Visit 3: checkout stays provisional, can be revoked, then reset to the raw hit.
        dart(12, "T20")
        dart(13, "T19", position=(-31.8, -97.9))
        dart(14, "D12", position=(-97.5, 134.2))
        current = get_state(client, mid)
        assert current["provisional_checkout"] and current["winner"] is None
        last_id = current["darts"][-1]["dart_id"]
        result = command(client, mid, "correct_dart", dart_id=last_id, segment="S12",
                         base_revision=current["revision"])
        assert result.status_code == 200
        revised = result.json()["state"]
        assert revised["scores"]["A"] == 12 and not revised["provisional_checkout"]
        reset = command(client, mid, "reset_dart_correction", dart_id=last_id,
                        base_revision=revised["revision"])
        assert reset.status_code == 200 and reset.json()["state"]["provisional_checkout"]
        board(15, "LEER")
        final = get_state(client, mid)
        assert final["status"] == "BEENDET" and final["winner"] == "A"
        assert final["scores"]["A"] == 0

        report = client.get(f"/api/matches/{mid}/report").json()
        assert len(report["acceptances"]) == 3
        assert all(item["via"] == "TAKEOUT" and not item["independent_ground_truth"]
                   for item in report["acceptances"])
        original = report["result"]["darts"][0]
        assert original["raw_segment"] == "S20" and original["segment"] == "T20"
        assert original["position"] == [0.0, 130.0]
        assert original["corrected_position"] == [0.0, 103.0] and original["uncertain"]
        snapshot = json.loads((tmp_path / "reports" / f"{mid}.json").read_text(encoding="utf-8"))
        assert snapshot["result"] == final

        stopped = client.post(f"/api/matches/{mid}/end-test", json={}, headers=SAME)
        assert stopped.status_code == 200 and not stopped.json()["live"]["running"]
        assert proc.poll() is not None
        fresh = new_match(client, players=["A"])
        assert fresh["match_id"] != mid and fresh["scores"] == {"A": 501}
        assert get_state(client, mid) == final

    # Closing/reopening the real store preserves the completed match and raw events.
    reopened = EventStore(tmp_path / "localdarts.db")
    try:
        stored = reopened.load_match(mid)
        assert stored.state().winner == "A"
        assert len([event for event in stored.events if event.type == "VISIT_FINALIZED"]) == 3
        assert len([event for event in stored.events if event.type == "DART_RECORDED"]) == 9
    finally:
        reopened.close()
