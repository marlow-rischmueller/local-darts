"""Synthetische Datensaetze und Fake-Verfahren fuer die PK-14-Tests (keine Hardware, kein LocalDartsData).

Datensaetze werden von Hand im Format `localdarts.dataset/1` geschrieben (dataset.json, plan.json,
states/<id>/state.json mit PNG-Burst, calibration/<Kamera>/board.json). So lassen sich
Wahrheit, Korrekturen und Holdout gezielt aufbauen.

Bildkennung der Standardbilder: Pixel [0,0] = Marker, Pixel [0,1] = Bildnummer im Burst.
  nach-Bild einer Platzierung : Marker = Place.marker (< 100)
  vor-Bild                    : Marker = 100 + Place.marker
  leer / entnommen            : 250 / 251
"""
from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from calib_helpers import tilted_homography, write_board_json
from detect_helpers import board_point
from localdarts_vision.calibration import save_calibration, segment_at
from localdarts_vision.recording.format import encode_png

CAMS = ("S15", "S16", "S20")
EMPTY_MARKER = 250
REMOVED_MARKER = 251

# Positionen mit bekannter Lage (Millimeter, Ursprung Bull, +y zur 20)
S20_POS = board_point(20, 130)      # grosses Einzelfeld, weit von jedem Draht
S5_POS = board_point(5, 130)
S1_POS = board_point(1, 130)
T20_POS = board_point(20, 103)      # Mitte des Triples
T5_POS = board_point(5, 103)
D20_POS = board_point(20, 166)
D1_POS = board_point(1, 166)
S25_POS = (10.0, 0.0)
D25_POS = (3.0, 0.0)
MISS_POS = (0.0, 200.0)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class Place:
    marker: int
    target: tuple[float, float]                  # Soll laut Plan
    pos: tuple[float, float] | None = None       # bestaetigte Position; None = Soll
    field: str | None = "AUTO"                   # bestaetigtes Feld; "AUTO" = Feld der Position; None = fehlt
    unc: float = 3.0
    outcome: str = "bestaetigt"
    occlusion: str = "keine"
    occlusion_expected: bool = False
    with_before: bool = True
    method: str = "klick_grafik"
    confirmed: bool = True                       # False: state.confirmed bleibt None
    flags: tuple[str, ...] = ()
    remove_before: bool = False                  # vor dieser Platzierung wird das Board geleert (Zwischenentnahme)


@dataclass
class Scene:
    scene_id: str
    places: list[Place]
    split: str = "dev"
    tags: tuple[str, ...] = ()
    plan_dart_set: int | None = None
    state_dart_set: int | None = None
    remove_at_end: bool = True


@dataclass
class Built:
    path: Path
    calib_dir: Path
    plan_path: Path
    dataset_id: str
    states: dict = field(default_factory=dict)       # (scene_id, role, marker) -> state_id

    def state_dir(self, state_id: str) -> Path:
        for sub in ("states", "states_holdout"):
            candidate = self.path / sub / state_id
            if candidate.is_dir():
                return candidate
        raise KeyError(state_id)

    def after_id(self, marker: int) -> str:
        return next(v for (s, r, m), v in self.states.items() if r == "after" and m == marker)

    def before_id(self, marker: int) -> str:
        return next(v for (s, r, m), v in self.states.items() if r == "before" and m == marker)

    def empty_id(self, scene_id: str) -> str:
        return self.states[(scene_id, "empty", 0)]


def marker_image(marker: int, frame: int, shape: tuple[int, int]) -> np.ndarray:
    img = np.full((shape[0], shape[1], 3), 100, np.uint8)
    img[0, 0, :] = marker
    img[0, 1, :] = frame
    return img


ImageFn = Callable[[str, "Scene", "Place | None", str, int], np.ndarray]


def build_dataset(tmp_path: Path, scenes: list[Scene], dataset_id: str = "dsA", *,
                  shape: tuple[int, int] = (24, 32), burst: int = 3,
                  images: ImageFn | None = None, cameras: tuple[str, ...] = CAMS,
                  calib_name: str | None = None, calibrations=None,
                  references: dict[str, np.ndarray] | None = None) -> Built:
    """Schreibt Datensatz `tmp_path/<dataset_id>` und eine Kalibrierkopie `tmp_path/<calib_name>`.

    `images(role, scene, place, camera, frame) -> BGR`; role: empty, before, after, removed.
    """
    ds = tmp_path / dataset_id
    for sub in ("states", "states_holdout", "verworfen", "calibration"):
        (ds / sub).mkdir(parents=True)
    calib_dir = tmp_path / (calib_name or f"calib_{dataset_id}")

    def default_images(role, scene, place, cam, frame):
        marker = {"empty": EMPTY_MARKER, "removed": REMOVED_MARKER,
                  "before": 100 + (place.marker if place else 0),
                  "after": place.marker if place else 0}[role]
        return marker_image(marker, frame, shape)

    image_fn = images or default_images

    plan_scenes = []
    for scene in scenes:
        steps = []
        for i, place in enumerate(scene.places, start=1):
            x, y = place.target
            if place.remove_before:
                steps.append({"step_id": f"{scene.scene_id}-{i}r", "action": "remove",
                              "darts": list(range(1, i)), "instruction": "zwischendurch entnehmen"})
            steps.append({"step_id": f"{scene.scene_id}-{i}", "action": "place", "dart": i,
                          "target": {"x_mm": x, "y_mm": y, "field": segment_at(x, y),
                                     "ring_zone": "x", "boundary": None},
                          "occlusion_expected": place.occlusion_expected, "instruction": "stecken"})
        if scene.remove_at_end:
            steps.append({"step_id": f"{scene.scene_id}-{len(scene.places) + 1}", "action": "remove",
                          "darts": list(range(1, len(scene.places) + 1)), "instruction": "entnehmen"})
        entry = {"scene_id": scene.scene_id, "family": f"F{scene.scene_id}", "split": scene.split,
                 "tags": list(scene.tags), "steps": steps}
        if scene.plan_dart_set is not None:
            entry["dart_set"] = scene.plan_dart_set
        plan_scenes.append(entry)
    plan = {"schema": "localdarts.dataset-plan/1", "plan_id": "test-v1", "title": "Test",
            "scenes": plan_scenes}
    plan_bytes = (json.dumps(plan, indent=1) + "\n").encode("utf-8")
    plan_path = ds / "plan.json"
    plan_path.write_bytes(plan_bytes)

    calibration_meta = {}
    cameras = tuple(calibrations) if calibrations else cameras
    for cam in cameras:
        if calibrations:
            board = ds / "calibration" / cam / "board.json"
            board.parent.mkdir(parents=True, exist_ok=True)
            save_calibration(board, calibrations[cam])
        else:
            board = write_board_json(ds / "calibration" / cam / "board.json", tilted_homography(), cam)
        calibration_meta[cam] = {"path": f"orig/{cam}", "sha256": sha(board.read_bytes()),
                                 "model": "homography", "cv_rms_mm": None}
        target = calib_dir / cam
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(board, target / "board.json")
        if references and cam in references:
            (target / "board_reference.png").write_bytes(encode_png(references[cam]))
    meta = {"schema": "localdarts.dataset/1", "art": "hand_platziert", "dataset_id": dataset_id,
            "plan_id": "test-v1", "plan_sha256": sha(plan_bytes), "cameras": None, "light": None,
            "config": None, "calibration": calibration_meta, "simuliert": True,
            "dart_sets": {"1": "Standard", "2": "kürzer"}}
    (ds / "dataset.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (ds / "events.jsonl").touch()

    built = Built(ds, calib_dir, plan_path, dataset_id)
    counter = [0]

    def write_state(scene: Scene, role: str, kind: str, step_id: str, place: Place | None,
                    marker: int, prev: str | None, darts: list[int], planned, confirmed):
        counter[0] += 1
        state_id = f"{counter[0]:04d}_{step_id}"
        parent = ds / ("states_holdout" if scene.split == "holdout" else "states") / state_id
        parent.mkdir(parents=True)
        cams = {}
        for cam in cameras:
            frames = []
            for f in range(burst):
                data = encode_png(image_fn(role, scene, place, cam, f))
                name = f"{cam}_{f}.png"
                (parent / name).write_bytes(data)
                frames.append({"file": name, "sha256": sha(data), "t": round(0.1 * f, 3),
                               "mean": 100.0, "saturated_fraction": 0.0, "sharpness": 0.0})
            cams[cam] = {"device": None, "frames": frames}
        state = {"state_id": state_id, "scene_id": scene.scene_id, "step_id": step_id,
                 "for_step": step_id.removesuffix("-before").removesuffix("-empty"),
                 "dart_set": scene.state_dart_set, "split": scene.split, "kind": kind,
                 "prev_state_id": prev, "darts_on_board": darts, "ausloeser": "test",
                 "flags": list(place.flags) if (place and kind == "after") else [],
                 "change": None, "planned": planned, "cameras": cams,
                 "captured_at": "2026-11-06T18:00:00+00:00", "confirmed": confirmed}
        (parent / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
        built.states[(scene.scene_id, role, marker if role != "empty" else 0)] = state_id
        return state_id

    for scene in scenes:
        prev = write_state(scene, "empty", "empty", f"{scene.scene_id}-empty", None, 0, None, [],
                           None, None)
        board: list[int] = []
        plan_steps = next(p for p in plan_scenes if p["scene_id"] == scene.scene_id)["steps"]
        by_id = {s_["step_id"]: s_ for s_ in plan_steps}
        for i, place in enumerate(scene.places, start=1):
            step = by_id[f"{scene.scene_id}-{i}"]
            if place.remove_before:
                prev = write_state(scene, "removed", "removed", f"{scene.scene_id}-{i}r", None, 0, prev,
                                   [], by_id[f"{scene.scene_id}-{i}r"],
                                   {"outcome": "bestaetigt", "note": "", "annotator": "test",
                                    "confirmed_at": "2026-11-06T18:00:30+00:00"})
                board = []
            if place.with_before:
                prev = write_state(scene, "before", "before", f"{step['step_id']}-before", place,
                                   place.marker, prev, list(board), None, None)
            placed = place.outcome != "nicht_platziert"
            board = board + [i] if placed else board
            pos = place.pos or place.target
            field_ = segment_at(*pos) if place.field == "AUTO" else place.field
            confirmed = None
            if place.confirmed:
                confirmed = {"outcome": place.outcome, "note": "", "annotator": "test",
                             "confirmed_at": "2026-11-06T18:01:00+00:00", "field": field_,
                             "position": {"x_mm": pos[0], "y_mm": pos[1], "method": place.method,
                                          "uncertainty_mm": place.unc},
                             "occlusion": place.occlusion}
            prev = write_state(scene, "after", "after", step["step_id"], place, place.marker, prev,
                               list(board), step, confirmed)
        if scene.remove_at_end:
            step = plan_steps[-1]
            confirmed = {"outcome": "bestaetigt", "note": "", "annotator": "test",
                         "confirmed_at": "2026-11-06T18:02:00+00:00"}
            write_state(scene, "removed", "removed", step["step_id"], None, 0, prev, [], step,
                        confirmed)
    return built


def single(marker: int, truth_pos, scene_id: str | None = None, **place_kwargs) -> Scene:
    """Eine Szene mit genau einer Platzierung (bequem fuer Matrizen)."""
    return Scene(scene_id or f"P{marker:02d}", [Place(marker, truth_pos, **place_kwargs)])


# --- Fake-Verfahren ----------------------------------------------------------------------------


def make_result(verdict: str, field_: str | None = None, x: float | None = None,
                y: float | None = None, reason: str = "test", wire: float | None = 10.0,
                spread: float | None = 1.0, cams: tuple[str, ...] = CAMS):
    from localdarts_vision.evaluation.locator import LocatorResult, Verdict

    v = Verdict(verdict)
    found = v is not Verdict.KEIN_TREFFER
    return LocatorResult(
        verdict=v, x_mm=x, y_mm=y, field=field_, reason=reason, wire_distance_mm=wire,
        spread_mm=spread, used_cameras=cams if found else (),
        cameras={c: {"found": found, "reason": "ok" if found else "kein_dart", "area_px": 500,
                     "tip_mm": (x, y) if found else None, "axis_mm": None} for c in CAMS})


class FakeLocator:
    """Antwortet je nach Marker des nach-Bilds (Pixel [0,0]); merkt sich jede Eingabe."""

    name = "fake"

    def __init__(self, answers):
        self.answers = answers      # marker -> LocatorResult oder Callable(LocatorInput)
        self.calls = []

    def locate(self, data):
        self.calls.append(data)
        marker = int(data.after[CAMS[0]][0, 0, 0])
        answer = self.answers[marker]
        return answer(data) if callable(answer) else answer

    def markers(self):
        return [(int(c.before[CAMS[0]][0, 0, 0]), int(c.after[CAMS[0]][0, 0, 0])) for c in self.calls]


# --- CLI-Hilfen --------------------------------------------------------------------------------


def run_cli(built, out: Path, *, locator: str = "fake", lage: str = "keine", modus: str = "einzeln",
            frame: int = 0, split_of: dict | None = None, extra: tuple = (), calib: Path | None = None) -> int:
    """Ruft `python -m localdarts_vision.evaluation run ...` in-process auf; Rueckgabe: Exitcode."""
    from localdarts_vision.evaluation.__main__ import main

    datasets = built if isinstance(built, (list, tuple)) else [built]
    args = ["run"]
    for b in datasets:
        args += ["--dataset", str(b.path)]
    for dataset_id, split in (split_of or {}).items():
        args += ["--split-of", f"{dataset_id}={split}"]
    args += ["--calibration", str(calib or datasets[0].calib_dir), "--locator", locator,
             "--lage", lage, "--modus", modus, "--frame", str(frame), "--out", str(out), *extra]
    try:
        code = main(args)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
    return 0 if code is None else code


def read_rows(out: Path) -> list[dict]:
    text = (out / "results.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def register(monkeypatch, fake) -> None:
    from localdarts_vision.evaluation.locator import REGISTRY

    monkeypatch.setitem(REGISTRY, fake.name, lambda: fake)
