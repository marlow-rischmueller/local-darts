from __future__ import annotations

import pytest

from dataset_fakes import (S20, T20, confirm_current, events_text, make_env, make_scene,
                           state_dirs, state_jsons)
from localdarts_vision.dataset.session import ConfirmError


@pytest.fixture
def env(tmp_path):
    e = make_env(tmp_path)
    e.drv.until("BEREIT")
    return e


def _flags(e):
    return e.session.state()["capture"]["flags"]


def _three_darts(e):
    e.drv.until("BEREIT")
    for n in (1, 2, 3):
        e.rig.place(n)
        e.drv.until("BESTAETIGUNG")
        confirm_current(e.session)


def test_full_scene_flow(tmp_path):
    e = make_env(tmp_path)
    assert e.drv.until("BEREIT") == "BEREIT"
    for n in (1, 2, 3):
        e.rig.place(n)
        e.drv.until("BESTAETIGUNG")
        assert e.session.state()["step"]["step_id"] == f"P01-{n}"
        confirm_current(e.session)
    e.rig.remove([1, 2, 3])
    e.drv.until("BESTAETIGUNG")
    assert e.session.state()["step"]["action"] == "remove"
    confirm_current(e.session)
    assert e.drv.until(("SZENE_ENDE", "PLAN_ENDE")) in ("SZENE_ENDE", "PLAN_ENDE")
    sj = state_jsons(e.ds)
    kinds = [s["kind"] for s in sj]
    assert kinds[0] == "empty" and kinds.count("after") == 3 and kinds[-1] == "removed"
    assert all(s.get("confirmed") for s in sj if s["kind"] in ("after", "removed"))
    assert [s["darts_on_board"] for s in sj if s["kind"] == "after"] == [[1], [1, 2], [1, 2, 3]]


def test_rest_alone_never_advances(env):
    n = len(state_dirs(env.ds))
    phase = env.drv.run(600, dt=5.0)
    assert phase == "BEREIT"
    assert set(env.drv.seen[-100:]) == {"BEREIT"}
    assert len(state_dirs(env.ds)) == n


def test_hand_passes_discarded(env):
    n = len(state_dirs(env.ds))
    env.rig.hand = True
    env.drv.run(0.8)
    env.rig.hand = False
    assert env.drv.run(6) == "BEREIT"
    assert "BESTAETIGUNG" not in env.drv.seen
    assert "aenderung_verworfen" in events_text(env.ds)
    assert len(state_dirs(env.ds)) == n


def test_frozen_camera_never_published(env):
    n = len(state_dirs(env.ds))
    env.rig.frozen.add("S16")
    env.drv.run(3)
    assert env.drv.seen[-1] == "KAMERA_FEHLER"
    assert env.session.state()["error"] is not None
    env.rig.place(1)
    env.drv.run(10)
    assert "BESTAETIGUNG" not in env.drv.seen
    assert len(state_dirs(env.ds)) == n


def test_non_fresh_status_is_camera_error(env):
    env.rig.stale.add("S15")
    env.drv.run(2)
    assert env.drv.seen[-1] == "KAMERA_FEHLER"
    assert env.session.state()["cameras"]["S15"]["status"] != "FRISCH"


def test_outage_during_rest(env):
    n = len(state_dirs(env.ds))
    env.rig.place(1)
    env.drv.until(("AENDERUNG_ERKANNT", "RUHE_ABWARTEN"))
    env.rig.missing.add("S20")
    env.drv.run(8)
    assert env.drv.seen[-1] == "KAMERA_FEHLER"
    assert "BESTAETIGUNG" not in env.drv.seen
    assert len(state_dirs(env.ds)) == n


def test_outage_during_burst(env):
    n = len(state_dirs(env.ds))
    env.rig.place(1)
    env.drv.until("AUFNAHME")
    env.rig.missing.add("S20")
    env.drv.run(8)
    assert "BESTAETIGUNG" not in env.drv.seen
    assert env.drv.seen[-1] in ("KAMERA_FEHLER", "RUHE_ABWARTEN")
    assert len(state_dirs(env.ds)) == n


def test_only_one_camera_changes(env):
    env.rig.place(1, cams={"S16"})
    env.drv.until("BESTAETIGUNG")
    assert "aenderung_nicht_in_allen_kameras" in _flags(env)


def test_large_area_change_flag(env):
    env.rig.blob = True
    env.drv.until("BESTAETIGUNG")
    assert "grossflaechige_aenderung" in _flags(env)


def test_manual_capture_flags(env):
    env.drv.run(0.5)
    env.session.manual_capture(env.drv.t)
    env.drv.until("BESTAETIGUNG", max_s=10)
    cap = env.session.state()["capture"]
    assert cap["ausloeser"] == "manuell"
    assert "keine_aenderung_gemessen" in cap["flags"]


def test_manual_capture_unstable_flag(env):
    env.rig.hand = True
    env.drv.run(0.3)
    env.session.manual_capture(env.drv.t)
    env.drv.until("BESTAETIGUNG", max_s=10)
    assert "nicht_stabil" in _flags(env)


def test_manual_capture_refused_without_three_cameras(env):
    n = len(state_dirs(env.ds))
    env.rig.missing.add("S20")
    env.drv.run(0.5)
    try:
        env.session.manual_capture(env.drv.t)
    except Exception:
        pass
    env.drv.run(5)
    assert "BESTAETIGUNG" not in env.drv.seen
    assert len(state_dirs(env.ds)) == n


def test_retake_moves_to_verworfen(env):
    env.rig.place(1)
    env.drv.until("BESTAETIGUNG")
    n = len(state_dirs(env.ds))
    env.session.retake()
    assert env.session.state()["phase"] == "BEREIT"
    assert len(state_dirs(env.ds)) == n - 1
    assert any((env.ds / "verworfen").rglob("*.png"))
    assert "verworfen" in events_text(env.ds)


def _at_confirmation(env, dart=1):
    env.rig.place(dart)
    env.drv.until("BESTAETIGUNG")
    return env.session.state()["step"]["step_id"]


def _pos(x, y, method, unc):
    return {"x_mm": x, "y_mm": y, "method": method, "uncertainty_mm": unc}


def test_confirm_requires_field_and_adopts_no_targets(env):
    sid = _at_confirmation(env)
    with pytest.raises(ConfirmError):
        env.session.confirm({"step_id": sid, "outcome": "bestaetigt", "position": _pos(None, None, "keine", None)})
    assert env.session.state()["phase"] == "BESTAETIGUNG"
    confirm_current(env.session, field="S20")
    sj = [s for s in state_jsons(env.ds) if s["step_id"] == sid][0]
    assert sj["confirmed"]["field"] == "S20"
    pos = sj["confirmed"]["position"]
    assert pos["x_mm"] is None and pos["y_mm"] is None and pos["uncertainty_mm"] is None


def test_conflict_requires_accept(env):
    sid = _at_confirmation(env)
    payload = {"step_id": sid, "outcome": "korrigiert", "field": "T20",
               "position": _pos(0.0, 130.0, "sicht_soll", 3.0), "occlusion": "keine", "note": ""}
    with pytest.raises(ConfirmError):
        env.session.confirm(dict(payload))
    assert env.session.state()["phase"] == "BESTAETIGUNG"
    env.session.confirm(dict(payload, accept_conflict=True))
    sj = [s for s in state_jsons(env.ds) if s["step_id"] == sid][0]
    assert "feld_position_widerspruch" in sj["flags"]


@pytest.mark.parametrize("method,unc", [("klick_grafik", 1.0), ("sicht_soll", 1.9), ("vermessen", 0.0),
                                         ("vermessen", None), ("keine", 3.0)])
def test_min_uncertainty(env, method, unc):
    sid = _at_confirmation(env)
    pos = _pos(None, None, "keine", unc) if method == "keine" else _pos(0.0, 103.0, method, unc)
    with pytest.raises(ConfirmError):
        env.session.confirm({"step_id": sid, "outcome": "bestaetigt", "field": "T20", "position": pos,
                             "occlusion": "keine", "note": ""})


def test_min_uncertainty_accepted(env):
    sid = _at_confirmation(env)
    env.session.confirm({"step_id": sid, "outcome": "bestaetigt", "field": "T20",
                         "position": _pos(0.0, 103.0, "sicht_soll", 2.0), "occlusion": "keine", "note": ""})


def test_removal_sets_empty_confirmed(tmp_path):
    e = make_env(tmp_path)
    _three_darts(e)
    e.rig.remove([1, 2, 3])
    e.drv.until("BESTAETIGUNG")
    assert "leer_nicht_bestaetigt" not in _flags(e)
    confirm_current(e.session)
    last = state_jsons(e.ds)[-1]
    assert last["kind"] == "removed" and last["leer_technisch_bestaetigt"] is True


def test_removal_incomplete_flag(tmp_path):
    e = make_env(tmp_path)
    _three_darts(e)
    e.rig.remove([1, 2])  # Dart 3 steckt noch
    e.drv.until("BESTAETIGUNG")
    assert "leer_nicht_bestaetigt" in _flags(e)
    confirm_current(e.session)
    assert state_jsons(e.ds)[-1].get("leer_technisch_bestaetigt") is not True


def test_prev_state_chain(tmp_path):
    e = make_env(tmp_path)
    e.drv.until("BEREIT")
    for n in (1, 2):
        e.rig.place(n)
        e.drv.until("BESTAETIGUNG")
        confirm_current(e.session)
    sj = state_jsons(e.ds)
    assert sj[0]["prev_state_id"] is None
    for a, b in zip(sj, sj[1:]):
        assert b["prev_state_id"] == a["state_id"]


def test_partial_removal(tmp_path):
    spec = [("place", 1, T20), ("place", 2, S20), ("remove", [1]), ("remove", [2])]
    e = make_env(tmp_path, scenes=[make_scene(spec=spec)])
    e.drv.until("BEREIT")
    for n in (1, 2):
        e.rig.place(n)
        e.drv.until("BESTAETIGUNG")
        confirm_current(e.session)
    e.rig.remove([1])
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    last = state_jsons(e.ds)[-1]
    assert last["kind"] == "removed" and last["darts_on_board"] == [2]
    assert last.get("leer_technisch_bestaetigt") is not True
