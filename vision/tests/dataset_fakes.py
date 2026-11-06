"""Synthetische Bildfolgen und Plan-Bausteine fuer die PK-11a-Tests (keine Hardware)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np

CAMS = ("S15", "S16", "S20")

T20 = {"x_mm": 0.0, "y_mm": 103.0, "field": "T20", "ring_zone": "triple", "boundary": None}
S20 = {"x_mm": 0.0, "y_mm": 130.0, "field": "S20", "ring_zone": "single_aussen", "boundary": None}
D20 = {"x_mm": 0.0, "y_mm": 166.0, "field": "D20", "ring_zone": "double", "boundary": None}


def make_scene(scene_id="P01", family="F01", split="dev", spec=None, tags=None):
    """spec: Liste aus ("place", dart, target) und ("remove", [darts])."""
    if spec is None:
        spec = [("place", 1, T20), ("place", 2, S20), ("place", 3, D20), ("remove", [1, 2, 3])]
    steps = []
    for i, item in enumerate(spec, start=1):
        sid = f"{scene_id}-{i}"
        if item[0] == "place":
            steps.append({"step_id": sid, "action": "place", "dart": item[1],
                          "target": copy.deepcopy(item[2]), "occlusion_expected": False,
                          "instruction": f"Dart {item[1]} stecken"})
        else:
            steps.append({"step_id": sid, "action": "remove", "darts": list(item[1]),
                          "instruction": "Darts entnehmen"})
    return {"scene_id": scene_id, "family": family, "split": split, "tags": tags or [], "steps": steps}


def make_plan_dict(scenes=None, plan_id="test-v1"):
    return {"schema": "localdarts.dataset-plan/1", "plan_id": plan_id, "title": "Test",
            "scenes": scenes if scenes is not None else [make_scene()]}


def write_plan(path: Path, plan_dict: dict) -> Path:
    path.write_text(json.dumps(plan_dict, indent=1), encoding="utf-8")
    return path


class FakeRig:
    """Drei Fake-Kameras: Rauschen je Bild, Dart = dunkle Linie, Hand = grosses Rechteck."""

    def __init__(self, cameras=CAMS, seed=1):
        self.cameras = tuple(cameras)
        self.rng = np.random.default_rng(seed)
        self.darts: dict[int, set[str]] = {}
        self.hand = False
        self.blob = False          # dauerhafte grossflaechige Aenderung
        self.spots: set[tuple[int, int]] = set()  # klein: unter still_fraction, ueber min_change_px
        self.frozen: set[str] = set()
        self.missing: set[str] = set()
        self.stale: set[str] = set()   # Status != FRISCH bei weiterlaufenden Bildern
        self._last: dict[str, np.ndarray] = {}

    # --- Szene steuern
    def place(self, dart: int, cams=None):
        self.darts[dart] = set(cams) if cams else set(self.cameras)

    def remove(self, darts):
        for d in darts:
            self.darts.pop(d, None)

    # --- Rendern
    def _render(self, cam: str) -> np.ndarray:
        img = np.full((720, 1280, 3), 128, np.int16)
        idx = self.cameras.index(cam)
        for n, cams in self.darts.items():
            if cam in cams:
                x = 300 + 200 * n + 40 * idx
                img[100:600, x:x + 8] = 20
        if self.blob:
            img[100:600, 800:1200] = 40
        for x, y in self.spots:
            img[y:y + 16, x:x + 16] = 20
        if self.hand:
            img[100:600, 200:800] = 30
        img += self.rng.integers(-2, 3, size=img.shape, dtype=np.int16)
        return np.clip(img, 0, 255).astype(np.uint8)

    def frames(self, t: float) -> dict:
        out = {}
        for cam in self.cameras:
            if cam in self.missing:
                continue
            if cam in self.frozen and cam in self._last:
                img = self._last[cam].copy()
            else:
                img = self._render(cam)
                self._last[cam] = img
            out[cam] = (img, t)
        return out

    def health(self) -> dict:
        h = {}
        for cam in self.cameras:
            if cam in self.missing:
                h[cam] = {"status": "AUSGEFALLEN", "identity": True}
            elif cam in self.stale:
                h[cam] = {"status": "VERALTET", "identity": True}
            else:
                h[cam] = {"status": "FRISCH", "identity": True}
        return h


class Driver:
    def __init__(self, session, rig, t0=1000.0, dt=0.1):
        self.session, self.rig, self.t, self.dt = session, rig, t0, dt
        self.seen: list[str] = []

    def tick(self) -> str:
        self.t += self.dt
        self.session.update(self.rig.frames(self.t), self.rig.health(), self.t)
        phase = self.session.state()["phase"]
        self.seen.append(phase)
        return phase

    def run(self, seconds: float, dt: float | None = None) -> str:
        old = self.dt
        if dt:
            self.dt = dt
        n = max(1, int(round(seconds / self.dt)))
        phase = ""
        for _ in range(n):
            phase = self.tick()
        self.dt = old
        return phase

    def until(self, phases, max_s: float = 40.0) -> str:
        if isinstance(phases, str):
            phases = (phases,)
        for _ in range(int(max_s / self.dt)):
            phase = self.tick()
            if phase in phases:
                return phase
        raise AssertionError(f"Phase {phases} nicht erreicht, zuletzt {self.seen[-5:]}")


def confirm_current(session, **over):
    """Bestaetigt den aktuellen Schritt wie ein Nutzer (Feld ausdruecklich uebergeben)."""
    st = session.state()
    step = st["step"]
    if step["action"] == "place":
        payload = {"step_id": step["step_id"], "outcome": "bestaetigt",
                   "field": step["target"]["field"],
                   "position": {"x_mm": None, "y_mm": None, "method": "keine", "uncertainty_mm": None},
                   "occlusion": "keine", "note": ""}
    else:
        payload = {"step_id": step["step_id"], "outcome": "bestaetigt", "note": ""}
    payload.update(over)
    return session.confirm(payload)


class Env:
    pass


def make_env(tmp_path: Path, scenes=None, dataset_id="ds1", config=None, resume=False, plan_dict=None):
    """Plan, Store, Sitzung, Rig, Treiber. Datenstamm = tmp_path/data (ausserhalb des Repos)."""
    from localdarts_vision.dataset.plan import load_plan
    from localdarts_vision.dataset.session import CaptureConfig, CaptureSession
    from localdarts_vision.dataset.store import DatasetStore

    e = Env()
    e.root = tmp_path / "data"
    e.root.mkdir(exist_ok=True)
    e.plan_path = write_plan(tmp_path / "plan.json", plan_dict or make_plan_dict(scenes))
    e.plan = load_plan(e.plan_path)
    meta = {"light": "lichtring_an", "annotator": "test"}
    e.store = (DatasetStore.resume(e.root, dataset_id, e.plan) if resume
               else DatasetStore.create(e.root, dataset_id, e.plan, meta))
    e.ds = e.root / "datasets" / dataset_id
    e.rig = FakeRig()
    e.config = config or CaptureConfig()
    e.session = CaptureSession(e.plan, e.store, e.config, cameras=CAMS)
    e.drv = Driver(e.session, e.rig)
    return e


def state_dirs(ds: Path):
    out = []
    for sub in ("states", "states_holdout"):
        d = ds / sub
        if d.exists():
            out += [p for p in sorted(d.iterdir()) if p.is_dir() and (p / "state.json").exists()]
    return out


def state_jsons(ds: Path):
    return [json.loads((p / "state.json").read_text(encoding="utf-8")) for p in state_dirs(ds)]


def events_text(ds: Path) -> str:
    return (ds / "events.jsonl").read_text(encoding="utf-8")


def run_full_scene(e):
    """Faehrt die Standardszene komplett durch und bestaetigt jeden Schritt."""
    e.drv.until("BEREIT")
    for n in (1, 2, 3):
        e.rig.place(n)
        e.drv.until("BESTAETIGUNG")
        confirm_current(e.session)
    e.rig.remove([1, 2, 3])
    e.drv.until("BESTAETIGUNG")
    confirm_current(e.session)
    e.drv.until(("SZENE_ENDE", "PLAN_ENDE", "BEREIT"), max_s=10)
