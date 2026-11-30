"""SIMULIERT: retain raw worker diagnostics and correlation before game filtering."""
import json

import pytest

from localdarts.server import Settings, create_app
from test_live_bridge import Spawner, env, wait_for
from test_server_support import (
    EVIL_ORIGIN, OWN_ORIGIN, SAME, command, dart, get_state, make_client, new_match, next_visit, ok, wait_for_export,
)


CAPTURES = "/api/settings/diagnostic-captures"


def _client(tmp_path, *, available=True):
    spawner = Spawner()
    worker = ["fake-worker", f"--test-data-dir={tmp_path / 'captures'}"] if available else ["fake-worker"]
    app = create_app(Settings(data_dir=tmp_path / "app", live_worker=worker), live_spawn=spawner)
    return make_client(app), spawner


def _binding(proc, after=0):
    wait_for(lambda: proc.bindings() and proc.bindings()[-1]["binding"] > after, what="neue Bindung")
    return proc.bindings()[-1]


def _settings(client, enabled):
    return client.put(CAPTURES, json={"diagnostic_captures": enabled}, headers=SAME)


def _confirmation(client, mid, enabled):
    return client.post(f"/api/matches/{mid}/confirmation", headers=SAME,
                       json={"type": "meta", "annotation_id": f"mode-{enabled}", "confirmation_mode": enabled})


def _line(client, proc, message):
    before = client.get("/api/live").json()["counters"]["lines"]
    proc.feed(message)
    wait_for(lambda: client.get("/api/live").json()["counters"]["lines"] == before + 1,
             what=f"Worker-Zeile verarbeitet: {message['type']}")


def _ready_worker(client, spawner):
    wait_for(lambda: spawner.procs)
    proc = spawner.procs[0]
    initial = _binding(proc)
    _line(client, proc, {"type": "hello", "protocol": 1, "worker": "test"})
    _line(client, proc, {"type": "status", "ready": True})
    return proc, initial["binding"]


def test_settings_are_applied_at_the_next_visit_and_reported(tmp_path):
    connection, spawner = _client(tmp_path)
    with connection as client:
        assert client.get(CAPTURES).json() == {"diagnostic_captures": False, "available": True}
        mid = new_match(client, players=["A"])["match_id"]
        wait_for(lambda: spawner.procs)
        proc = spawner.procs[0]
        initial = _binding(proc)
        assert initial["context"]["captures"] is False
        report_url = f"/api/matches/{mid}/report"
        assert client.get(report_url).json()["diagnostic_captures"] == "off"

        assert _settings(client, True).json() == {"diagnostic_captures": True, "available": True}
        assert dart(client, mid, "S20").status_code == 200
        same_visit = _binding(proc, initial["binding"])
        assert same_visit["type"] == "bind"
        assert same_visit["context"]["captures"] is False
        assert client.get(report_url).json()["diagnostic_captures"] == "off"

        assert next_visit(client, mid).status_code == 200
        next_bind = _binding(proc, same_visit["binding"])
        assert next_bind["type"] == "reset_visit"
        assert next_bind["context"]["captures"] is True
        assert client.get(report_url).json()["diagnostic_captures"] == "on"
        wait_for_export(client, mid, "report")
        saved = json.loads((tmp_path / "app" / "reports" / f"{mid}.json").read_text(encoding="utf-8"))
        assert saved["diagnostic_captures"] == "on"
        assert [(row["visit_id"], row["mode"]) for row in saved["diagnostic_capture_history"]] == [
            (initial["visit_id"], "off"), (next_bind["visit_id"], "on"),
        ]

        assert _settings(client, False).status_code == 200
        assert dart(client, mid, "S20").status_code == 200
        assert _binding(proc, next_bind["binding"])["context"]["captures"] is True
        assert client.get(report_url).json()["diagnostic_captures"] == "on"


def test_confirmation_forces_capture_on_activation_and_resume(tmp_path):
    connection, spawner = _client(tmp_path)
    with connection as client:
        mid = new_match(client, players=["A"])["match_id"]
        wait_for(lambda: spawner.procs)
        proc = spawner.procs[0]
        initial = _binding(proc)
        assert initial["context"]["captures"] is False
        report_url = f"/api/matches/{mid}/report"
        assert _confirmation(client, mid, True).status_code == 200
        flag = {"type": "captures", "enabled": True}
        wait_for(lambda: flag in proc.sent, what="Capture-Flag ohne neue Bindung")
        assert proc.bindings() == [initial]
        assert client.get(report_url).json()["diagnostic_captures"] == "forced_by_test_mode"
        assert _settings(client, True).status_code == 200

    connection, spawner = _client(tmp_path)
    with connection as client:
        assert client.get(CAPTURES).json()["diagnostic_captures"] is True
        assert _settings(client, False).status_code == 200
        assert client.post(f"/api/matches/{mid}/resume", json={}, headers=SAME).status_code == 200
        wait_for(lambda: spawner.procs)
        proc = spawner.procs[0]
        resumed = _binding(proc)
        assert resumed["context"]["captures"] is True
        assert client.get(report_url).json()["diagnostic_captures"] == "forced_by_test_mode"

        assert _confirmation(client, mid, False).status_code == 200
        assert dart(client, mid, "S20").status_code == 200
        same_visit = _binding(proc, resumed["binding"])
        assert same_visit["context"]["captures"] is True
        assert next_visit(client, mid).status_code == 200
        assert _binding(proc, same_visit["binding"])["context"]["captures"] is False


@pytest.mark.parametrize("already_on", [False, True])
def test_confirmation_preserves_in_flight_dart_and_only_sends_flag_if_needed(tmp_path, already_on):
    connection, spawner = _client(tmp_path)
    with connection as client:
        if already_on:
            assert _settings(client, True).status_code == 200
        mid = new_match(client, players=["A"])["match_id"]
        proc, binding = _ready_worker(client, spawner)
        _line(client, proc, {"type": "board", "binding": binding, "seq": 1, "board": "LEER", "evidence": "test"})
        # Der Worker hat den Dart schon erkannt, die Bridge hat die Zeile noch nicht gelesen.
        detected = {"type": "dart", "seq": 2, "quality": "SICHER", "segment": "T20",
                    "x_mm": 1.5, "y_mm": -2.5, "spread_mm": 1.0, "wire_distance_mm": 3.0,
                    "cameras": ["c0", "c1"], "binding": binding}
        assert _confirmation(client, mid, True).status_code == 200
        _line(client, proc, detected)
        state = get_state(client, mid)
        assert state["scores"] == {"A": 441}
        assert state["darts"][0]["source"] == "AUTOMATISCH"
        # Ein regulärer Bind nach manueller Änderung synchronisiert den Fake-Worker-Schreiber.
        ok(dart(client, mid, "S20"))
        later = _binding(proc, binding)
        assert later["binding"] == binding + 1 and later["context"]["captures"] is True
        assert [m["binding"] for m in proc.bindings()] == [binding, binding + 1]
        assert [m for m in proc.sent if m["type"] == "captures"] == (
            [] if already_on else [{"type": "captures", "enabled": True}])


def test_confirmation_does_not_interrupt_reference_check(tmp_path):
    connection, spawner = _client(tmp_path)
    with connection as client:
        view = new_match(client, players=["A"])
        mid = view["match_id"]
        proc, _ = _ready_worker(client, spawner)
        live = client.get("/api/live").json()
        response = client.post(f"/api/matches/{mid}/reference-recapture", headers=SAME,
                               json={"confirmed": True, "base_revision": view["revision"],
                                     "reference_context_id": live["reference_context_id"]})
        assert response.status_code == 202
        request = response.json()
        assert request["state"] == "checking"
        wait_for(lambda: any(m["type"] == "reference_recapture" for m in proc.sent))
        assert _confirmation(client, mid, True).status_code == 200
        wait_for(lambda: {"type": "captures", "enabled": True} in proc.sent, what="Capture-Flag während Prüfung")
        assert client.get("/api/live").json()["reference_recapture"] == request
        assert proc.binding() == request["binding"]
        _line(client, proc, {"type": "reference_recapture", "request_id": request["request_id"],
                             "binding": request["binding"], "state": "succeeded", "message": "Leerbild geprüft"})
        assert client.get("/api/live").json()["reference_recapture"]["state"] == "succeeded"


def test_report_records_capture_mode_when_correction_reopens_an_earlier_visit(tmp_path):
    connection, spawner = _client(tmp_path)
    with connection as client:
        mid = new_match(client, players=["A"], start_score=301, legs_to_win_set=2)["match_id"]
        wait_for(lambda: spawner.procs)
        proc = spawner.procs[0]
        first = _binding(proc)
        for segment in ("T20", "T20", "T20"):
            ok(dart(client, mid, segment))
        ok(next_visit(client, mid))
        for segment in ("T20", "T7", "D20"):
            checkout = ok(dart(client, mid, segment))
        assert checkout["current_visit_id"] == "v0002"
        assert _settings(client, True).status_code == 200
        continued = ok(next_visit(client, mid))
        assert continued["current_visit_id"] == "v0003"
        wait_for(lambda: proc.bindings()[-1]["context"]["visit_id"] == "v0003")
        third = proc.bindings()[-1]
        assert third["context"]["captures"] is True

        reopened = ok(command(client, mid, "correct_dart", dart_id="v0002-d3", segment="S20",
                              base_revision=continued["revision"]))
        assert reopened["current_visit_id"] == "v0002"
        rebound = _binding(proc, third["binding"])
        assert rebound["context"]["captures"] is False
        report = client.get(f"/api/matches/{mid}/report").json()
        assert report["diagnostic_captures"] == "off"
        assert [(row["visit_id"], row["mode"]) for row in report["diagnostic_capture_history"]] == [
            (first["visit_id"], "off"), ("v0002", "off"), ("v0003", "on"), ("v0002", "off"),
        ]


@pytest.mark.parametrize(("headers", "body", "status"), [
    ({}, '{"diagnostic_captures":true}', 403),
    ({**SAME, "Origin": EVIL_ORIGIN}, '{"diagnostic_captures":true}', 403),
    ({**SAME, "Host": "evil.example"}, '{"diagnostic_captures":true}', 403),
    ({**SAME, "Content-Type": "text/plain"}, '{"diagnostic_captures":true}', 403),
    (SAME, '{"diagnostic_captures":"true"}', 422),
    (SAME, '{"diagnostic_captures":true,"available":true}', 422),
    (SAME, " " * 16385, 413),
])
def test_capture_setting_put_uses_existing_security_and_strict_json(tmp_path, headers, body, status):
    connection, _ = _client(tmp_path)
    with connection as client:
        response = client.put(CAPTURES, content=body, headers={"Content-Type": "application/json", **headers})
        assert response.status_code == status
        assert client.get(CAPTURES).json()["diagnostic_captures"] is False
        assert client.put(CAPTURES, json={"diagnostic_captures": True}, headers=OWN_ORIGIN).status_code == 200


def test_capture_setting_cannot_enable_storage_without_worker_path(tmp_path):
    connection, spawner = _client(tmp_path, available=False)
    with connection as client:
        assert client.get(CAPTURES).json() == {"diagnostic_captures": False, "available": False}
        assert _settings(client, True).status_code == 409
        mid = new_match(client, players=["A"])["match_id"]
        wait_for(lambda: spawner.procs)
        assert _binding(spawner.procs[0])["context"]["captures"] is False
        assert client.get(f"/api/matches/{mid}/report").json()["diagnostic_captures"] == "off"


def test_binding_context_correlates_worker_capture_with_match(env):
    env.start()
    reset = [m for m in env.proc.sent if m.get("type") == "reset_visit"][-1]
    assert reset["context"] == {
        "match_id": env.mid, "visit_id": env.view().current_visit_id,
        "command_prefix": f"live:{env.boot_id}:1:", "captures": True,
    }


def test_raw_diagnostics_preserved_for_stale_and_no_hit_lines(env):
    env.start()
    env.ready()
    capture = {"run_id": "capture-run", "capture_id": "binding-1-seq-2", "binding": 1, "seq": 2}
    debug = {"reason": "too_close", "observations": [{"camera_id": "S15", "tip_px": [12, 34]}]}
    env.dart(2, binding=0, capture_ref=capture, debug=debug)
    detection = env.bridge.status()["last_detection"]
    assert detection["capture_ref"] == capture and detection["debug"] == debug
    assert detection["command_id"] == f"live:{env.boot_id}:1:2"
    assert detection["match_id"] == env.mid and detection["binding"] == 0
    assert detection["visit_id"] is None
    assert env.counters["stale"] == 1
    assert not env.view().darts
    env.dart(3, segment=None, quality="KEIN_TREFFER", capture_ref=capture, debug=debug)
    assert env.bridge.status()["last_detection"]["seq"] == 3
    assert env.counters["no_hit"] == 1
