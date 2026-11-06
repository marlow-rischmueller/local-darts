from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import cv2
import pytest

from dataset_fakes import (confirm_current, events_text, make_env, make_scene, make_plan_dict, run_full_scene,
                           state_dirs, state_jsons, write_plan)
from localdarts_vision.dataset.plan import load_plan
from localdarts_vision.dataset.store import DatasetStore, HoldoutLocked, open_dataset
from localdarts_vision.dataset.verify import verify_dataset

REPO = Path(__file__).resolve().parents[2]


def test_data_root_inside_git_repo_rejected(tmp_path):
    plan = load_plan(write_plan(tmp_path / "p.json", make_plan_dict()))
    root = REPO / ".local" / "pk11a_test_root"
    try:
        with pytest.raises(Exception):
            DatasetStore.create(root, "ds1", plan, {})
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_atomic_publish_png_failure(tmp_path, monkeypatch):
    e = make_env(tmp_path)
    e.drv.until("BEREIT")
    before = len(state_dirs(e.ds))
    calls = {"n": 0}
    real_imencode, real_imwrite = cv2.imencode, cv2.imwrite

    def enc(*a, **k):
        calls["n"] += 1
        if calls["n"] >= 3:
            raise OSError("disk full")
        return real_imencode(*a, **k)

    def wr(*a, **k):
        calls["n"] += 1
        if calls["n"] >= 3:
            raise OSError("disk full")
        return real_imwrite(*a, **k)

    monkeypatch.setattr(cv2, "imencode", enc)
    monkeypatch.setattr(cv2, "imwrite", wr)
    e.rig.place(1)
    try:
        e.drv.run(15)
    except Exception:
        pass
    monkeypatch.undo()
    assert len(state_dirs(e.ds)) == before
    states = e.ds / "states"
    assert not [p for p in states.iterdir() if p.is_dir() and p.name[:4].isdigit() and "P01-1" in p.name]
    assert "BESTAETIGUNG" not in e.drv.seen


def test_event_hash_chain(tmp_path):
    e = make_env(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    lines = (e.ds / "events.jsonl").read_bytes().splitlines()
    assert len(lines) >= 3
    events = [json.loads(x) for x in lines]
    seqs = [ev["seq"] for ev in events]
    assert seqs == list(range(seqs[0], seqs[0] + len(seqs)))
    for prev, ev in zip(lines, events[1:]):
        assert hashlib.sha256(prev).hexdigest() in [v for v in ev.values() if isinstance(v, str)]
    text = events_text(e.ds)
    assert "state_published" in text and "confirmed" in text


def test_resume_after_crash(tmp_path):
    e = make_env(tmp_path)
    e.drv.until("BEREIT")
    e.rig.place(1)
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    e.rig.place(2)
    e.drv.until("BESTAETIGUNG")
    pending = e.session.state()["capture"]["state_id"]
    n = len(state_dirs(e.ds))
    del e.session, e.store  # simulierter Absturz

    e2 = make_env(tmp_path, resume=True)
    e2.rig.place(1)
    e2.rig.place(2)
    e2.drv.run(1)
    st = e2.session.state()
    assert st["phase"] == "BESTAETIGUNG"
    assert st["step"]["step_id"] == "P01-2"
    assert st["capture"]["state_id"] == pending
    assert len(state_dirs(e2.ds)) == n
    done = [s for s in state_jsons(e2.ds) if s["step_id"] == "P01-1" and s["kind"] == "after"][0]
    assert done["confirmed"]


def test_resume_aborts_when_plan_changed(tmp_path):
    e = make_env(tmp_path)
    e.drv.until("BEREIT")
    d = make_plan_dict([make_scene(), make_scene("P02", "F02", "probe")])
    plan2 = load_plan(write_plan(tmp_path / "plan2.json", d))
    with pytest.raises(Exception):
        DatasetStore.resume(e.root, "ds1", plan2)


def test_holdout_locked_and_logged(tmp_path):
    e = make_env(tmp_path, scenes=[make_scene(split="holdout")])
    run_full_scene(e)
    ds = open_dataset(e.ds)
    assert list(ds.states("dev")) == []
    with pytest.raises(HoldoutLocked):
        ds.states("holdout")
    assert not (e.ds / "holdout_access.log").exists() or (e.ds / "holdout_access.log").read_text().strip() == ""
    got = list(open_dataset(e.ds).states("holdout", allow_holdout=True))
    assert len(got) >= 5
    assert (e.ds / "holdout_access.log").read_text().strip() != ""
    assert (e.ds / "states_holdout").is_dir()


# ---- verify --------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def good_dataset(tmp_path_factory):
    base = tmp_path_factory.mktemp("good")
    e = make_env(base)
    run_full_scene(e)
    return e.ds


@pytest.fixture
def ds_copy(good_dataset, tmp_path):
    dst = tmp_path / "copy"
    shutil.copytree(good_dataset, dst)
    return dst


def _pngs(ds):
    return sorted((ds / "states").rglob("*.png"))


def test_verify_clean(good_dataset):
    rep = verify_dataset(good_dataset)
    assert rep.ok, rep.errors
    assert not rep.errors


def test_verify_tampered_png(ds_copy):
    p = _pngs(ds_copy)[3]
    b = bytearray(p.read_bytes())
    b[len(b) // 2] ^= 0xFF
    p.write_bytes(bytes(b))
    rep = verify_dataset(ds_copy)
    assert not rep.ok and rep.errors


def test_verify_deleted_camera_file(ds_copy):
    _pngs(ds_copy)[4].unlink()
    rep = verify_dataset(ds_copy)
    assert not rep.ok and rep.errors


def test_verify_tampered_event(ds_copy):
    path = ds_copy / "events.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    ev = json.loads(lines[1])
    ev["manipuliert"] = 1
    lines[1] = json.dumps(ev)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rep = verify_dataset(ds_copy)
    assert not rep.ok and rep.errors


def test_verify_unconfirmed_step(ds_copy):
    after = [d for d in state_dirs(ds_copy) if json.loads((d / "state.json").read_text())["kind"] == "after"][0]
    sj = json.loads((after / "state.json").read_text())
    sj.pop("confirmed")
    (after / "state.json").write_text(json.dumps(sj), encoding="utf-8")
    rep = verify_dataset(ds_copy)
    assert not rep.ok and rep.errors


def test_verify_before_equals_after(ds_copy):
    dirs = state_dirs(ds_copy)
    first = json.loads((dirs[0] / "state.json").read_text())
    second = json.loads((dirs[1] / "state.json").read_text())
    for cam, info in second["cameras"].items():
        for fr_new, fr_old in zip(info["frames"], first["cameras"][cam]["frames"]):
            data = (dirs[0] / fr_old["file"]).read_bytes()
            (dirs[1] / fr_new["file"]).write_bytes(data)
            fr_new["sha256"] = hashlib.sha256(data).hexdigest()
    (dirs[1] / "state.json").write_text(json.dumps(second), encoding="utf-8")
    rep = verify_dataset(ds_copy)
    assert not rep.ok and rep.errors
