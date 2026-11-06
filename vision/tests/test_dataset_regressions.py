"""Regressionen aus Review 1 von PK-11a; je Befund der reproduzierte Fehlerfall."""
from __future__ import annotations

import json
import shutil
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

import localdarts_vision.dataset.__main__ as cli
import localdarts_vision.dataset.cameras as cams
import localdarts_vision.dataset.store as store_module
from dataset_fakes import (CAMS, S20, T20, confirm_current, events_text, make_env, make_scene,
                           make_plan_dict, state_dirs, state_jsons)
from localdarts_vision.calibration.model import load_calibrations
from localdarts_vision.cameras import CameraRig, IdentityStatus, load_references
from localdarts_vision.cameras.identity import REFERENCE_IMAGE, REFERENCE_POINTS
from localdarts_vision.dataset.cameras import CameraError, LiveCameras, Previews
from localdarts_vision.dataset.session import CaptureConfig, CaptureError, ConfirmError
from localdarts_vision.dataset.store import StoreError
from localdarts_vision.dataset.verify import verify_dataset
from localdarts_vision.recording.format import encode_png

TWO = [("place", 1, T20), ("place", 2, S20), ("remove", [1, 2])]
ONE = [("place", 1, T20), ("remove", [1])]
THREE = [("place", 1, T20), ("place", 2, S20), ("place", 3, S20), ("remove", [1, 2, 3])]


def _two(tmp_path, **kwargs):
    return make_env(tmp_path, scenes=[make_scene(spec=TWO)], **kwargs)


def _resume(tmp_path, **kwargs):
    return make_env(tmp_path, scenes=[make_scene(spec=TWO)], resume=True, **kwargs)


def _dart_one_confirmed(e):
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)


def _state(ds, step_id):
    return [s for s in state_jsons(ds) if s["step_id"] == step_id][0]


def _rewrite(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# --- Befund 1: Burst mit verschiedenen Boardzuständen -----------------------------------------------

def _spot_in_burst(e, wait=True):
    """Erstes Burstbild ohne, weitere mit kleiner Zusatzfläche (unter `still_fraction`)."""
    if wait:
        e.drv.until("AUFNAHME")
    e.drv.tick()
    e.rig.spots.add((640, 300))


def test_spot_is_below_still_fraction_and_above_min_change(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.spots.add((640, 300))
    e.drv.tick()
    cam = e.session.state()["cameras"]["S15"]
    assert e.config.min_change_px <= cam["changed_px"]
    assert cam["motion"] <= e.config.still_fraction


def test_mixed_after_burst_is_dropped(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    count = len(state_dirs(e.ds))
    e.rig.place(1)
    _spot_in_burst(e)
    assert e.drv.until(("RUHE_ABWARTEN", "BESTAETIGUNG")) == "RUHE_ABWARTEN"
    assert "burst_inkonsistent" in events_text(e.ds)
    assert len(state_dirs(e.ds)) == count


def test_mixed_empty_burst_is_dropped(tmp_path):
    e = _two(tmp_path)
    _spot_in_burst(e)
    assert e.drv.until(("REFERENZ_STABILISIERT", "BEREIT")) == "REFERENZ_STABILISIERT"
    assert "burst_inkonsistent" in events_text(e.ds)
    assert state_dirs(e.ds) == []


def test_mixed_before_burst_is_dropped(tmp_path):
    e = _two(tmp_path, config=CaptureConfig(reuse_before_s=-1.0))
    _dart_one_confirmed(e)
    _spot_in_burst(e)
    assert e.drv.until(("REFERENZ_STABILISIERT", "BEREIT")) == "REFERENZ_STABILISIERT"
    assert "burst_inkonsistent" in events_text(e.ds)
    assert not [s for s in state_jsons(e.ds) if s["kind"] == "before"]


def test_mixed_removed_burst_is_dropped(tmp_path):
    e = make_env(tmp_path, scenes=[make_scene(spec=ONE)])
    _dart_one_confirmed(e)
    e.rig.remove([1])
    _spot_in_burst(e)
    assert e.drv.until(("RUHE_ABWARTEN", "BESTAETIGUNG")) == "RUHE_ABWARTEN"
    assert "burst_inkonsistent" in events_text(e.ds)
    assert not [s for s in state_jsons(e.ds) if s["kind"] == "removed"]


def test_mixed_manual_burst_is_dropped(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.drv.run(2)
    count = len(state_dirs(e.ds))
    e.session.manual_capture(e.drv.t)
    _spot_in_burst(e, wait=False)
    assert e.drv.until(("RUHE_ABWARTEN", "BESTAETIGUNG")) == "RUHE_ABWARTEN"
    assert "burst_inkonsistent" in events_text(e.ds)
    assert len(state_dirs(e.ds)) == count


# --- Befund 2: Abweichung von der letzten bestätigten Aufnahme --------------------------------------

def test_resume_with_changed_board_saves_no_before(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    count = len(state_dirs(e.ds))
    del e.session, e.store

    e2 = _resume(tmp_path)  # Dart wurde während der Unterbrechung entfernt
    assert e2.drv.until("BOARD_ABWEICHUNG") == "BOARD_ABWEICHUNG"
    e2.drv.run(5)
    state = e2.session.state()
    assert state["phase"] == "BOARD_ABWEICHUNG"
    assert state["deviation"]["darts_on_board"] == [1]
    assert max(state["deviation"]["changed_px"].values()) >= e2.config.min_change_px
    assert len(state_dirs(e2.ds)) == count
    assert "board_abweichung" in events_text(e2.ds)


def test_deviation_clears_when_board_is_restored(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    del e.session, e.store
    e2 = _resume(tmp_path)
    e2.drv.until("BOARD_ABWEICHUNG")
    e2.rig.place(1)
    assert e2.drv.until("BEREIT") == "BEREIT"
    before = [s for s in state_jsons(e2.ds) if s["kind"] == "before"][-1]
    assert before["darts_on_board"] == [1] and before["flags"] == []
    assert e2.session.state()["deviation"] is None


def test_running_session_deviation_before_next_reference(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    e.rig.remove([1])  # Dart fällt vor der Bestätigung heraus
    e.drv.run(0.3)
    confirm_current(e.session)
    assert e.drv.until(("BOARD_ABWEICHUNG", "BEREIT")) == "BOARD_ABWEICHUNG"
    assert not [s for s in state_jsons(e.ds) if s["kind"] == "before"]


def test_accept_reference_takes_named_board_and_verify_passes(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    del e.session, e.store
    e2 = _resume(tmp_path)
    e2.drv.until("BOARD_ABWEICHUNG")
    e2.drv.run(2)
    e2.session.accept_reference({"reason": "Dart fiel heraus", "darts_on_board": []})
    e2.drv.until("BEREIT")
    before = [s for s in state_jsons(e2.ds) if s["kind"] == "before"][-1]
    assert before["darts_on_board"] == []
    assert {"zustand_verschoben", "zustand_verschoben_bestaetigt"} <= set(before["flags"])
    e2.rig.place(2)
    e2.drv.until("BESTAETIGUNG")
    confirm_current(e2.session)
    assert _state(e2.ds, "P01-2")["darts_on_board"] == [2]
    del e2.session, e2.store

    e3 = _resume(tmp_path)  # die genannte Belegung übersteht die Wiederaufnahme
    e3.rig.place(2)
    e3.drv.until("BEREIT")
    assert e3.session._board == [2]
    e3.rig.remove([2])
    e3.drv.until("BESTAETIGUNG")
    confirm_current(e3.session)
    report = verify_dataset(e3.ds)
    assert report.ok, report.errors


def test_accept_reference_skips_removal_without_darts(tmp_path):
    e = make_env(tmp_path, scenes=[make_scene(spec=ONE)])
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    e.rig.remove([1])
    e.drv.run(0.3)
    confirm_current(e.session)
    e.drv.until("BOARD_ABWEICHUNG")
    e.drv.run(2)
    e.session.accept_reference({"reason": "Dart fiel heraus", "darts_on_board": []})
    assert e.drv.until("PLAN_ENDE") == "PLAN_ENDE"
    report = verify_dataset(e.ds)
    assert report.ok, report.errors


@pytest.mark.parametrize("payload", [
    {"darts_on_board": []},
    {"reason": "  ", "darts_on_board": []},
    {"reason": "x"},
    {"reason": "x", "darts_on_board": [2]},
    {"reason": "x", "darts_on_board": [1, 1]},
    {"reason": "x", "darts_on_board": ["1"]},
    {"reason": "x", "darts_on_board": [True]},
])
def test_accept_reference_rejects_invalid_payload(tmp_path, payload):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    del e.session, e.store
    e2 = _resume(tmp_path)
    e2.drv.until("BOARD_ABWEICHUNG")
    e2.drv.run(2)
    with pytest.raises(ConfirmError):
        e2.session.accept_reference(payload)
    assert e2.session.state()["phase"] == "BOARD_ABWEICHUNG"


def test_accept_reference_only_in_deviation(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    with pytest.raises(CaptureError):
        e.session.accept_reference({"reason": "x", "darts_on_board": []})


def test_manual_capture_cannot_bypass_deviation(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    del e.session, e.store
    e2 = _resume(tmp_path)
    e2.drv.until("BOARD_ABWEICHUNG")
    count = len(state_dirs(e2.ds))
    with pytest.raises(CaptureError):
        e2.session.manual_capture(e2.drv.t)
    e2.drv.run(3)
    assert len(state_dirs(e2.ds)) == count


def test_manual_capture_in_reference_phase_cannot_bypass_deviation(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    del e.session, e.store
    e2 = _resume(tmp_path)
    e2.drv.run(0.3)  # noch keine Ruhe, Phase REFERENZ_STABILISIERT
    assert e2.session.state()["phase"] == "REFERENZ_STABILISIERT"
    with pytest.raises(CaptureError):
        e2.session.manual_capture(e2.drv.t)


def test_skip_step_leaves_deviation(tmp_path):
    e = make_env(tmp_path, scenes=[make_scene(spec=THREE)])
    _dart_one_confirmed(e)
    del e.session, e.store
    e2 = make_env(tmp_path, scenes=[make_scene(spec=THREE)], resume=True)
    e2.rig.place(1)
    e2.rig.place(2)  # zu früh gesteckt: weicht von der letzten Aufnahme ab
    e2.drv.until("BOARD_ABWEICHUNG")
    e2.session.skip_step("Schritt nicht möglich")
    assert e2.session.state()["step"]["step_id"] == "P01-3"
    assert "P01-2" in e2.store.skipped


# --- Befund 3: Hash-Abweichung ----------------------------------------------------------------------

def test_resume_rejects_changed_confirmed_state(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    state_id = _state(e.ds, "P01-1")["state_id"]
    _rewrite(e.ds / "states" / state_id / "state.json",
             lambda s: s["confirmed"].update(field="D20"))
    length = len(events_text(e.ds))
    del e.session, e.store
    with pytest.raises(StoreError):
        _resume(tmp_path)
    assert len(events_text(e.ds)) == length


def test_resume_rejects_confirmation_written_without_intent(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    state_id = _state(e.ds, "P01-1")["state_id"]
    _rewrite(e.ds / "states" / state_id / "state.json",
             lambda s: s.update(confirmed={"outcome": "bestaetigt", "field": "D20"}))
    del e.session, e.store
    with pytest.raises(StoreError):
        _resume(tmp_path)


def _fail_event(store, name, monkeypatch):
    real = store.log.append

    def append(event, **fields):
        if event == name:
            raise OSError("simulierter Absturz")
        return real(event, **fields)

    monkeypatch.setattr(store.log, "append", append)


def test_crash_between_replace_and_event_is_repaired(tmp_path, monkeypatch):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    _fail_event(e.store, "confirmed", monkeypatch)
    with pytest.raises(OSError):
        confirm_current(e.session)
    del e.session, e.store

    e2 = _resume(tmp_path)
    assert _state(e2.ds, "P01-1")["confirmed"]["field"] == "T20"
    assert '"nachgetragen": true' in events_text(e2.ds)
    assert "P01-1" in e2.session._confirmed
    assert not [x for x in verify_dataset(e2.ds).errors if "weicht" in x]


def test_crash_then_changed_file_still_aborts(tmp_path, monkeypatch):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    _fail_event(e.store, "confirmed", monkeypatch)
    with pytest.raises(OSError):
        confirm_current(e.session)
    state_id = _state(e.ds, "P01-1")["state_id"]
    _rewrite(e.ds / "states" / state_id / "state.json",
             lambda s: s["confirmed"].update(field="D20"))
    del e.session, e.store
    with pytest.raises(StoreError):
        _resume(tmp_path)


def test_crash_before_replace_leaves_capture_open(tmp_path, monkeypatch):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    with monkeypatch.context() as patch:
        def boom(path, data):
            raise OSError("simulierter Absturz")
        patch.setattr(store_module, "_replace_bytes", boom, raising=False)
        with pytest.raises(OSError):
            confirm_current(e.session)
    del e.session, e.store
    e2 = _resume(tmp_path)
    e2.rig.place(1)
    assert e2.drv.until("BESTAETIGUNG") == "BESTAETIGUNG"


# --- Befund 4 und Belichtung: Kameras ---------------------------------------------------------------

class _Handle:
    def __init__(self):
        self.rng = np.random.default_rng(3)

    def isOpened(self):  # noqa: N802
        return True

    def read(self):
        time.sleep(0.01)
        return True, self.rng.integers(0, 255, (48, 64, 3), dtype=np.uint8)

    def release(self):
        pass

    def get(self, _):
        return 0.0


def _live_rig(rig_class):
    rig = rig_class((0, 1, 2), lambda _: _Handle())
    rig.start()
    deadline = time.monotonic() + 5
    while rig.frames() is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert rig.frames() is not None
    for device in (0, 1, 2):
        assert rig.confirm_identity(device, rig.generation(device))
    source = LiveCameras({c: None for c in CAMS})
    source._rig = rig
    source._device_of = dict(zip(CAMS, (0, 1, 2)))
    source._identity = {c: {"method": "bildinhalt"} for c in CAMS}
    source._last_recheck = time.monotonic()
    return rig, source


class _RacingRig(CameraRig):
    """Lesefehler genau zwischen `snapshot()` und dem Bildzugriff."""

    def snapshot(self):
        result = super().snapshot()
        with self._lock:
            for reader in self._readers.values():
                reader.generation += 1
        return result


def test_poll_never_pairs_old_identity_with_new_generation():
    rig, source = _live_rig(_RacingRig)
    try:
        frames, health = source.poll()
        for camera, device in source.devices().items():
            if camera in frames and health[camera]["identity"]:
                assert rig.identity_valid(device)
    finally:
        rig.stop()


def test_rig_read_consistent_returns_frame_and_identity_together():
    rig, _ = _live_rig(CameraRig)
    try:
        entry = rig.read_consistent()[0]
        assert entry["frame"] is not None and entry["identity_valid"] is True
        assert entry["generation"] == entry["confirmed_generation"]
        with rig._lock:
            rig._readers[0].generation += 1
        entry = rig.read_consistent()[0]
        assert entry["frame"] is not None and entry["identity_valid"] is False
        assert entry["generation"] != entry["confirmed_generation"]
    finally:
        rig.stop()


class _ScriptRig:
    instances: list = []

    def __init__(self, devices, opener):
        self.devices = devices
        self.t = 0.0
        self.stopped = False
        _ScriptRig.instances.append(self)

    def start(self):
        pass

    def stop(self):
        self.stopped = True

    def generation(self, device):
        return 0

    def confirm_identity(self, device, generation):
        return True

    def frames(self):
        self.t += 1.0
        return {d: (np.full((4, 4, 3), int(self.t), np.uint8), self.t) for d in self.devices}

    def snapshot(self):
        return {}


ASSIGNMENT = {"S15": 0, "S16": 1, "S20": 2}


def _result(status, assignment=None):
    matches = tuple(SimpleNamespace(device=d, camera_id=c, inliers=30, runner_up=0, drift_px=1.0)
                    for c, d in ASSIGNMENT.items())
    return SimpleNamespace(status=status, assignment=assignment or {}, matches=matches)


@pytest.fixture
def scripted(monkeypatch):
    calls = []

    def install(results):
        def identify(frames, references):
            calls.append(int(next(iter(frames.values()))[0, 0, 0]))
            return results[min(len(calls) - 1, len(results) - 1)]
        monkeypatch.setattr(cams, "identify", identify)
        return calls

    _ScriptRig.instances = []
    monkeypatch.setattr(cams, "CameraRig", _ScriptRig)
    monkeypatch.setattr(cams, "FPS_SETTLE_S", 0.0)
    monkeypatch.setattr(cams, "IDENTITY_SETTLE_S", 0.3, raising=False)
    return install


def test_start_retries_uncertain_identity_with_new_frames(scripted):
    calls = scripted([_result(IdentityStatus.UNBEKANNT),
                      _result(IdentityStatus.EINDEUTIG, ASSIGNMENT)])
    source = LiveCameras({c: None for c in CAMS})
    source.start()
    assert len(calls) == 2 and calls[0] != calls[1]
    assert source.devices() == ASSIGNMENT


def test_start_aborts_when_identity_stays_uncertain(scripted):
    calls = scripted([_result(IdentityStatus.UNBEKANNT)])
    started = time.monotonic()
    with pytest.raises(CameraError):
        LiveCameras({c: None for c in CAMS}).start()
    assert time.monotonic() - started >= 0.3 and len(calls) >= 2
    assert _ScriptRig.instances[0].stopped


def test_assign_contradiction_aborts_immediately(scripted):
    calls = scripted([_result(IdentityStatus.EINDEUTIG, ASSIGNMENT)])
    source = LiveCameras({c: None for c in CAMS}, assign={0: "S16", 1: "S15", 2: "S20"})
    with pytest.raises(CameraError):
        source.start()
    assert len(calls) == 1


def test_assign_used_after_uncertain_window(scripted):
    calls = scripted([_result(IdentityStatus.UNBEKANNT)])
    source = LiveCameras({c: None for c in CAMS}, assign={0: "S15", 1: "S16", 2: "S20"})
    source.start()
    assert len(calls) >= 2
    assert source._identity["S15"]["method"] == "manuell_zugewiesen"


# --- Befund 5: Datensatzmodus -----------------------------------------------------------------------

class _NoSource:
    cameras = CAMS

    def __init__(self, *args, **kwargs):
        pass

    def start(self):
        pass

    def stop(self):
        pass

    def info(self):
        return {}

    def devices(self):
        return {}


@pytest.fixture
def no_serving(monkeypatch):
    monkeypatch.setattr(cli, "_serve", lambda *a, **k: 0)
    monkeypatch.setattr(cli, "SimCameras", _NoSource)
    monkeypatch.setattr(cli, "LiveCameras", _NoSource)
    monkeypatch.setattr(cli, "load_references", lambda *_: {})


def _mode_dataset(tmp_path, simulated):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.store.update_meta(simuliert=simulated)
    return e


def test_simulate_cannot_resume_real_dataset(tmp_path, no_serving):
    e = _mode_dataset(tmp_path, False)
    args = ["simulate", "--resume", "ds1", "--data-dir", str(e.root), "--no-calibration"]
    assert cli.main(args) == 2


def test_run_cannot_resume_simulated_dataset(tmp_path, no_serving):
    e = _mode_dataset(tmp_path, True)
    args = ["run", "--resume", "ds1", "--data-dir", str(e.root), "--no-calibration",
            "--references", str(tmp_path), "--light", "lichtring_an"]
    assert cli.main(args) == 2


def test_resume_without_mode_is_refused(tmp_path, no_serving):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    args = ["simulate", "--resume", "ds1", "--data-dir", str(e.root), "--no-calibration"]
    assert cli.main(args) == 2


def test_resume_with_same_mode_is_allowed(tmp_path, no_serving):
    e = _mode_dataset(tmp_path, True)
    args = ["simulate", "--resume", "ds1", "--data-dir", str(e.root), "--no-calibration"]
    assert cli.main(args) == 0


# --- Befund 9: Trefferfeld --------------------------------------------------------------------------

@pytest.mark.parametrize("field", ["INVALID", "t20", "S21", "D0", "T25", "S0", 20, ["T20"],
                                   {"a": 1}, True])
def test_confirm_rejects_unknown_field(tmp_path, field):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    with pytest.raises(ConfirmError):
        confirm_current(e.session, field=field)
    with pytest.raises(ConfirmError):
        confirm_current(e.session, field=field, outcome="unbestimmt")
    assert e.session.state()["phase"] == "BESTAETIGUNG"


@pytest.mark.parametrize("field", ["S1", "D20", "T7", "S25", "D25", "MISS"])
def test_confirm_accepts_known_fields(tmp_path, field):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session, field=field)


def test_confirm_uncertain_without_field(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session, field=None, outcome="unbestimmt")


# --- Befund 6: Vorgänger in verify ------------------------------------------------------------------

def _complete(e):
    e.rig.place(2)
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    e.drv.until("BEREIT")
    e.rig.remove([1, 2])
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    return verify_dataset(e.ds)


def test_verify_clean_with_before_states(tmp_path):
    e = _two(tmp_path, config=CaptureConfig(reuse_before_s=-1.0))
    _dart_one_confirmed(e)
    e.drv.until("BEREIT")
    report = _complete(e)
    assert report.ok, report.errors


def test_verify_rejects_wrong_predecessor(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    empty = [s for s in state_jsons(e.ds) if s["kind"] == "empty"][0]
    e.session._last.state_id = empty["state_id"]
    report = _complete(e)
    assert not report.ok
    assert any("prev_state_id" in text for text in report.errors)


def _patched_publish(e, monkeypatch, kind, **changes):
    real = e.store.publish

    def publish(record, bursts, devices=None):
        if record["kind"] == kind:
            record = {**record, **changes}
        return real(record, bursts, devices)

    monkeypatch.setattr(e.store, "publish", publish)


def test_verify_rejects_wrong_before_board(tmp_path, monkeypatch):
    e = _two(tmp_path, config=CaptureConfig(reuse_before_s=-1.0))
    _patched_publish(e, monkeypatch, "before", darts_on_board=[])
    _dart_one_confirmed(e)
    e.drv.until("BEREIT")
    report = _complete(e)
    assert not report.ok
    assert any("darts_on_board" in text for text in report.errors)


def test_verify_rejects_wrong_step_order(tmp_path, monkeypatch):
    e = _two(tmp_path, config=CaptureConfig(reuse_before_s=-1.0))
    _patched_publish(e, monkeypatch, "before", for_step="P01-1")
    _dart_one_confirmed(e)
    e.drv.until("BEREIT")
    report = _complete(e)
    assert not report.ok
    assert any("Reihenfolge" in text for text in report.errors)


def test_verify_rejects_non_empty_empty_state(tmp_path, monkeypatch):
    e = _two(tmp_path)
    _patched_publish(e, monkeypatch, "empty", darts_on_board=[1])
    _dart_one_confirmed(e)
    report = _complete(e)
    assert not report.ok
    assert any("darts_on_board" in text for text in report.errors)


# --- Befund 8: Absturz in `retake` ------------------------------------------------------------------

def test_resume_repairs_interrupted_retake(tmp_path, monkeypatch):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    state_id = e.session.state()["capture"]["state_id"]
    _fail_event(e.store, "verworfen", monkeypatch)
    with pytest.raises(OSError):
        e.session.retake()
    assert (e.ds / "verworfen" / state_id).is_dir()
    del e.session, e.store

    e2 = _resume(tmp_path)
    assert state_id not in {s["state_id"] for s in e2.store.states}
    last = [json.loads(x) for x in events_text(e2.ds).splitlines()
            if json.loads(x)["event"] == "verworfen"]
    assert last and last[-1]["state_id"] == state_id and last[-1]["nachgetragen"] is True
    assert not [x for x in verify_dataset(e2.ds).errors if state_id in x]


def test_resume_still_aborts_when_published_state_vanished(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    shutil.rmtree(e.ds / "states" / _state(e.ds, "P01-1")["state_id"])
    del e.session, e.store
    with pytest.raises(StoreError):
        _resume(tmp_path)


def test_resume_aborts_when_confirmed_state_sits_in_discarded(tmp_path):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    state_id = _state(e.ds, "P01-1")["state_id"]
    (e.ds / "states" / state_id).rename(e.ds / "verworfen" / state_id)
    del e.session, e.store
    with pytest.raises(StoreError):
        _resume(tmp_path)


# --- Befund 7: Vorschau -----------------------------------------------------------------------------

class _ImageSource:
    cameras = CAMS

    def image(self, camera):
        return np.zeros((48, 64, 3), np.uint8)


def test_preview_serves_only_current_capture(tmp_path):
    e = make_env(tmp_path, plan_dict=make_plan_dict([make_scene("H01", "F01", "holdout", spec=ONE),
                                                     make_scene("D01", "F02", "dev", spec=ONE)]))
    preview = Previews(_ImageSource(), e.store, threading.RLock(), e.session)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    holdout = e.session.state()["capture"]["state_id"]
    assert preview("S15", holdout)  # aktuell zu prüfen
    confirm_current(e.session)
    e.rig.remove([1])
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    e.drv.until("BEREIT", max_s=10)
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    current = e.session.state()["capture"]["state_id"]
    assert preview("S15", holdout) is None  # auch nicht aus dem Zwischenspeicher
    assert preview("S15", "unbekannt") is None
    assert preview("S15", current)
    assert preview("S15", "live")
    assert not (e.ds / "holdout_access.log").exists()


# --- Zusatz: Kalibrierordner als Referenzen ---------------------------------------------------------

def test_references_skip_internal_folders(tmp_path):
    camera = tmp_path / "S15"
    camera.mkdir()
    (camera / REFERENCE_IMAGE).write_bytes(encode_png(np.zeros((48, 64, 3), np.uint8)))
    (camera / REFERENCE_POINTS).write_text(json.dumps({"points": {"a": [1.0, 2.0]}}),
                                           encoding="utf-8")
    (tmp_path / "_leerbilder" / "S15").mkdir(parents=True)
    assert set(load_references(tmp_path)) == {"S15"}


def test_calibrations_skip_internal_folders(tmp_path):
    (tmp_path / "_leerbilder").mkdir()
    (tmp_path / "_leerbilder" / "board.json").write_text("kein json", encoding="utf-8")
    assert load_calibrations(tmp_path) == {}


# --- Review 2 --------------------------------------------------------------------------------------

def _accept_ready(tmp_path, spots):
    e = _two(tmp_path)
    _dart_one_confirmed(e)
    del e.session, e.store
    e2 = _resume(tmp_path)
    e2.rig.place(1)
    e2.rig.spots.update(spots)
    e2.drv.until("BOARD_ABWEICHUNG")
    e2.drv.run(2)
    return e2


def test_accepted_burst_must_match_accepted_image(tmp_path):
    kept, lost = (640, 300), (900, 300)
    e = _accept_ready(tmp_path, {kept, lost})
    count = len(state_dirs(e.ds))
    e.session.accept_reference({"reason": "Belichtung", "darts_on_board": [1]})
    e.rig.spots.discard(lost)  # Änderung nach der Akzeptanz, unter `still_fraction`
    assert e.drv.until(("BOARD_ABWEICHUNG", "BEREIT")) == "BOARD_ABWEICHUNG"
    assert len(state_dirs(e.ds)) == count
    assert "referenz_verworfen" in events_text(e.ds)


def test_accepted_state_records_comparison_basis(tmp_path):
    e = _accept_ready(tmp_path, {(640, 300)})
    e.session.accept_reference({"reason": "Belichtung", "darts_on_board": [1]})
    e.drv.until("BEREIT")
    before = [s for s in state_jsons(e.ds) if s["kind"] == "before"][-1]
    basis = before["abweichung"]["basis"]
    assert set(basis) == set(CAMS)
    for entry in basis.values():
        assert len(entry["sha256"]) == 64
        assert entry["changed_px"] < e.config.min_change_px


def _skip_keeps_dart(tmp_path, prepare):
    e = make_env(tmp_path, scenes=[make_scene(spec=THREE)])
    e.drv.until("BEREIT")
    e.rig.place(1)
    prepare(e)
    e.session.skip_step("Schritt nicht möglich")
    return e


def _retake_first(e):
    e.drv.until("BESTAETIGUNG")
    e.session.retake()


def _at_confirmation(e):
    e.drv.until("BESTAETIGUNG")


def _during_rest(e):
    e.drv.until("RUHE_ABWARTEN")


@pytest.mark.parametrize("prepare", [_retake_first, _at_confirmation, _during_rest])
def test_skip_step_never_keeps_old_reference(tmp_path, prepare):
    e = _skip_keeps_dart(tmp_path, prepare)
    assert e.drv.until(("BOARD_ABWEICHUNG", "BESTAETIGUNG")) == "BOARD_ABWEICHUNG"
    assert e.session.state()["step"]["step_id"] == "P01-2"
    assert not [s for s in state_jsons(e.ds) if s["step_id"] == "P01-2"]


def test_skip_step_recovers_when_dart_is_removed(tmp_path):
    e = _skip_keeps_dart(tmp_path, _retake_first)
    e.drv.until("BOARD_ABWEICHUNG")
    e.rig.remove([1])
    assert e.drv.until("BEREIT") == "BEREIT"
    e.rig.place(2)
    e.drv.until("BESTAETIGUNG")
    assert _state_pending(e)["darts_on_board"] == [2]


def _state_pending(e):
    return _state(e.ds, "P01-2")


class _LateRig(_ScriptRig):
    """Liefert erst nach `DELAY` Sekunden überhaupt Bilder."""

    DELAY = 0.5

    def __init__(self, devices, opener):
        super().__init__(devices, opener)
        self.ready_at = time.monotonic() + self.DELAY

    def frames(self):
        return None if time.monotonic() < self.ready_at else super().frames()


def test_identity_window_starts_after_first_fresh_frames(scripted, monkeypatch):
    monkeypatch.setattr(cams, "CameraRig", _LateRig)
    calls = scripted([_result(IdentityStatus.UNBEKANNT),
                      _result(IdentityStatus.EINDEUTIG, ASSIGNMENT)])
    source = LiveCameras({c: None for c in CAMS})
    source.start()
    assert len(calls) == 2


# --- Review 3 --------------------------------------------------------------------------------------

def _scenes():
    return [make_scene("P01", "F01", spec=ONE), make_scene("P02", "F02", spec=ONE)]


def _empty_of(ds, scene_id):
    return [s for s in state_jsons(ds) if s["kind"] == "empty" and s["scene_id"] == scene_id]


def _stray_dart(tmp_path):
    """Dart 1 aufnehmen, `retake`, überspringen; die Entnahme entfällt, der Dart bleibt stecken."""
    e = make_env(tmp_path, scenes=_scenes())
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    e.session.retake()
    e.session.skip_step("Schritt nicht möglich")
    return e


def test_stray_dart_blocks_empty_of_next_scene(tmp_path):
    e = _stray_dart(tmp_path)
    assert e.drv.until(("BOARD_ABWEICHUNG", "BEREIT")) == "BOARD_ABWEICHUNG"
    e.drv.run(3)
    state = e.session.state()
    assert state["scene"]["scene_id"] == "P02" and "Board ist nicht leer" in state["phase_text"]
    assert not _empty_of(e.ds, "P02")
    e.rig.remove([1])
    assert e.drv.until("BEREIT") == "BEREIT"
    first = _empty_of(e.ds, "P01")[0]
    empty = _empty_of(e.ds, "P02")[0]
    assert empty["flags"] == [] and empty["leer_basis"]["state_id"] == first["state_id"]


def test_resume_before_empty_runs_same_check(tmp_path):
    e = _stray_dart(tmp_path)
    e.drv.until(("BOARD_ABWEICHUNG", "BEREIT"))
    del e.session, e.store
    e2 = make_env(tmp_path, scenes=_scenes(), resume=True)
    e2.rig.place(1)
    assert e2.drv.until(("BOARD_ABWEICHUNG", "BEREIT")) == "BOARD_ABWEICHUNG"
    assert not _empty_of(e2.ds, "P02")


def test_reported_darts_keep_scene_locked_until_removed(tmp_path):
    e = _stray_dart(tmp_path)
    e.drv.until("BOARD_ABWEICHUNG")
    e.drv.run(2)
    e.session.accept_reference({"reason": "Dart steckt noch", "darts_on_board": [1]})
    e.drv.run(3)
    state = e.session.state()
    assert state["phase"] == "BOARD_ABWEICHUNG" and state["deviation"]["darts_on_board"] == [1]
    assert not _empty_of(e.ds, "P02")
    e.rig.remove([1])
    assert e.drv.until("BEREIT") == "BEREIT"
    assert _empty_of(e.ds, "P02")[0]["darts_on_board"] == []


def test_empty_accept_after_light_change_is_flagged(tmp_path):
    e = _stray_dart(tmp_path)
    e.drv.until("BOARD_ABWEICHUNG")
    e.drv.run(2)
    e.session.accept_reference({"reason": "Licht verändert, Board leer", "darts_on_board": []})
    assert e.drv.until("BEREIT") == "BEREIT"
    empty = _empty_of(e.ds, "P02")[0]
    assert "zustand_verschoben_bestaetigt" in empty["flags"] and empty["darts_on_board"] == []


def test_manual_capture_cannot_bypass_empty_check(tmp_path):
    e = _stray_dart(tmp_path)
    e.drv.until("REFERENZ_STABILISIERT")
    with pytest.raises(CaptureError):
        e.session.manual_capture(e.drv.t)


def test_empty_basis_follows_confirmed_empty_and_resume(tmp_path):
    e = make_env(tmp_path, scenes=_scenes())
    _dart_one_confirmed(e)
    e.rig.remove([1])
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    removed = _state(e.ds, "P01-2")
    assert removed["leer_technisch_bestaetigt"] is True
    del e.session, e.store
    e2 = make_env(tmp_path, scenes=_scenes(), resume=True)
    assert e2.drv.until("BEREIT") == "BEREIT"
    assert _empty_of(e2.ds, "P02")[0]["leer_basis"]["state_id"] == removed["state_id"]
    assert verify_dataset(e2.ds).errors == [x for x in verify_dataset(e2.ds).errors
                                            if "Leer-Basis" not in x]


def test_verify_finds_empty_without_basis_check(tmp_path):
    e = _stray_dart(tmp_path)
    e.session._empty_basis = None  # Sperre ausgeschaltet: `empty` entsteht mit steckendem Dart
    assert e.drv.until(("BOARD_ABWEICHUNG", "BEREIT")) == "BEREIT"
    assert any("Leer-Basis" in text for text in verify_dataset(e.ds).errors)


def test_verify_finds_empty_deviating_from_basis(tmp_path, monkeypatch):
    e = make_env(tmp_path, scenes=_scenes())
    real = e.store.publish

    def publish(record, bursts, devices=None):
        if record.get("leer_basis"):
            record["leer_basis"]["changed_px"]["S15"] = 500
        return real(record, bursts, devices)

    monkeypatch.setattr(e.store, "publish", publish)
    _dart_one_confirmed(e)
    e.rig.remove([1])
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    e.drv.until("BEREIT")
    assert any("Leer-Basis" in text for text in verify_dataset(e.ds).errors)


def _flicker_once(e):
    e.rig.spots.clear()
    e.drv.until("AUFNAHME")
    e.drv.tick()
    e.rig.spots.add((640, 300))
    assert e.drv.until(("RUHE_ABWARTEN", "BESTAETIGUNG")) == "RUHE_ABWARTEN"


def test_repeated_inconsistent_bursts_are_visible(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    _flicker_once(e)
    assert e.session.state()["notice"] == "Bild nicht ruhig, Aufnahme wiederholt, 1-mal"
    _flicker_once(e)
    state = e.session.state()
    assert state["notice"] == "Bild nicht ruhig, Aufnahme wiederholt, 2-mal"
    assert "burst_inkonsistent" in state["capture"]["flags"]
    assert e.drv.until("BESTAETIGUNG") == "BESTAETIGUNG"
    assert e.session.state()["notice"] is None
    assert "burst_inkonsistent" not in e.session.state()["capture"]["flags"]


def test_manual_inconsistent_burst_sets_flag_and_publishes_nothing(tmp_path):
    e = _two(tmp_path)
    e.drv.until("BEREIT")
    e.drv.run(2)
    count = len(state_dirs(e.ds))
    e.session.manual_capture(e.drv.t)
    _spot_in_burst(e, wait=False)
    assert e.drv.until(("RUHE_ABWARTEN", "BESTAETIGUNG")) == "RUHE_ABWARTEN"
    state = e.session.state()
    assert "burst_inkonsistent" in state["capture"]["flags"] and state["notice"]
    assert len(state_dirs(e.ds)) == count
