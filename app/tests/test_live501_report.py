"""Derived report provenance and visible failures; no camera access."""

import json

import pytest

from helpers import driver
from localdarts.game import CorrectDart, Match, parse_segment
from localdarts.server import Settings, create_app
from localdarts.server import report as report_module
from test_live_bridge import Spawner
from test_server_support import client, clock, command, dart, make_client, new_match, next_visit, ok, wait_for_export  # noqa: F401


def test_segment_only_correction_clears_previous_click_position():
    game = driver()
    recorded = game.play("S20", position=(2.0, 130.0), uncertain=True)
    for cid, segment, position in [("click", "T20", (1.0, 103.0)), ("field", "D20", None)]:
        result = game.send(CorrectDart(cid, game._tick(), recorded.dart_id,
                                      parse_segment(segment), game.view.revision, position))
        assert result.status == "ACCEPTED"
    corrected = game.view.darts[-1]
    assert corrected.position == (2.0, 130.0)
    assert corrected.corrected_position is None
    assert corrected.uncertain and corrected.corrected
    assert Match.replay(game.match.events).state() == game.view


def test_report_download_preserves_raw_corrected_and_append_only_audit(client, tmp_path):
    state = new_match(client, players=["A"], match_id="report501")
    state = ok(dart(client, state["match_id"], "S20", position=[2.0, 130.0], uncertain=True))
    state = ok(command(client, "report501", "correct_dart", dart_id=state["darts"][0]["dart_id"],
                       segment="T20", position=[1.0, 103.0], base_revision=state["revision"]))
    next_visit(client, "report501")
    response = client.get("/api/matches/report501/report")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="report501.json"'
    report = response.json()
    assert report["match_id"] == report["test_id"] == "report501"
    assert report["result"]["darts"][0]["position"] == [2.0, 130.0]
    assert report["result"]["darts"][0]["corrected_position"] == [1.0, 103.0]
    assert report["result"]["darts"][0]["uncertain"]
    assert report["acceptances"][0] == {
        "seq": 4, "visit_id": "v0001", "via": "MANUAL_NEXT",
        "kind": "user_acceptance", "independent_ground_truth": False,
    }
    assert [x["scores"]["A"] for x in report["score_timeline"]] == [501, 481, 441, 441]
    wait_for_export(client, "report501", "report")
    stored = json.loads((tmp_path / "reports" / "report501.json").read_text(encoding="utf-8"))
    assert stored == report
    assert client.get("/api/matches/missing/report").status_code == 404


@pytest.mark.parametrize("assignment", ["missing", "present", "present_equals", "invalid", "deeply_nested"])
def test_report_references_worker_camera_assignment_in_download_and_export(tmp_path, assignment):
    app_dir = tmp_path / "app"
    target = tmp_path / "camera_assignment.json"
    timestamp = "2026-11-30T10:00:00+00:00"
    if assignment.startswith("present"):
        target.write_text(json.dumps({"cameras": {"A": {"device_index": 1, "device_name": None,
                                                         "source": "identity", "at": timestamp}}}), encoding="utf-8")
    elif assignment == "invalid":
        target.write_text("{", encoding="utf-8")
    elif assignment == "deeply_nested":
        payload = "[" * 10_000 + "0" + "]" * 10_000
        with pytest.raises(RecursionError):
            json.loads(payload)
        target.write_text(payload, encoding="utf-8")
    captures = tmp_path / "captures"
    worker = ["fake-worker", f"--test-data-dir={captures}"] if assignment == "present_equals" else [
        "fake-worker", "--test-data-dir", str(captures)]
    app = create_app(Settings(data_dir=app_dir, live_worker=worker), live_spawn=Spawner())
    with make_client(app) as client:
        match_id = new_match(client, players=["A"], match_id="assignment")["match_id"]
        response = client.get(f"/api/matches/{match_id}/report")
        assert response.status_code == 200
        report = response.json()
        if assignment.startswith("present"):
            assert report["camera_assignment"] == {"file": str(target), "at": timestamp}
        elif assignment == "missing":
            assert "camera_assignment" not in report
        else:
            assert report["camera_assignment"] == {"file": str(target), "error": "unlesbar"}
        wait_for_export(client, match_id, "report")
        saved = json.loads((app_dir / "reports" / f"{match_id}.json").read_text(encoding="utf-8"))
        assert saved["match_id"] == match_id
        assert saved.get("camera_assignment") == report.get("camera_assignment")


def test_report_failure_does_not_claim_game_storage_failed(client, monkeypatch):
    state = new_match(client, players=["A"])
    wait_for_export(client, state["match_id"], "report")
    def fail(*_args, **_kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(report_module, "save_report", fail)
    response = dart(client, state["match_id"], "T20")
    assert response.status_code == 200
    assert response.json()["status"] == "ACCEPTED"
    assert response.json()["state"]["scores"] == {"A": 441}
    assert response.headers["X-LocalDarts-Report"] in {"pending", "not_saved"}
    wait_for_export(client, state["match_id"], "report", "not_saved")
    report = client.get(f'/api/matches/{state["match_id"]}/report').json()
    assert report["events"][-1]["type"] == "DART_RECORDED"


def test_end_time_is_terminal_transition_not_later_rejection(client):
    state = new_match(client, players=["A"])
    ok(command(client, state["match_id"], "abort"))
    command(client, state["match_id"], "manual_next", visit_id=state["current_visit_id"])
    report = client.get(f'/api/matches/{state["match_id"]}/report').json()
    assert report["ended_at"] == report["events"][1]["at"]
    assert report["last_event_at"] > report["ended_at"]
    assert report["events"][-1]["type"] == "COMMAND_REJECTED"


def test_end_test_requires_persisted_terminal_match_and_new_match_still_works(client):
    state = new_match(client, players=["A"])
    path = f'/api/matches/{state["match_id"]}/end-test'
    from test_server_support import SAME
    assert client.post(path, json={}, headers=SAME).status_code == 409
    ok(command(client, state["match_id"], "abort"))
    assert client.post(path, json={}, headers=SAME).json()["status"] == "stopped"
    next_match = new_match(client, players=["A"])
    assert next_match["match_id"] != state["match_id"]
    assert next_match["scores"] == {"A": 501}
