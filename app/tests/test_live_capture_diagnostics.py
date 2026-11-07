"""SIMULIERT: retain raw worker diagnostics and correlation before game filtering."""
from test_live_bridge import env


def test_binding_context_correlates_worker_capture_with_match(env):
    env.start()
    reset = [m for m in env.proc.sent if m.get("type") == "reset_visit"][-1]
    assert reset["context"] == {
        "match_id": env.mid, "visit_id": env.view().current_visit_id,
        "command_prefix": f"live:{env.boot_id}:1:",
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
