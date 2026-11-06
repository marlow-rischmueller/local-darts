"""PK-14 Wahrheit: Platzierungen mit bestätigtem Feld aus einem Datensatz (Format `localdarts.dataset/1`).

Nur die Splits `dev` und `probe` sind erreichbar. Jeder andere Wert, auch `holdout`, scheitert mit
`ValueError`, bevor der Datensatz geöffnet wird. Bilder werden nie beim Laden gelesen, sondern erst von
`read_frame` / `read_frames` (mit Hashprüfung gegen `state.json`).
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from dataclasses import field as dc_field
from pathlib import Path
from typing import Any

import numpy as np

from ..calibration import wire_distance_mm
from ..dataset.store import STATE_FILE, STATES, open_dataset
from ..recording.format import decode_png

SPLITS = ("dev", "probe")
VALID_OUTCOMES = ("bestaetigt", "korrigiert")
DEFAULT_UNCERTAINTY_MM = 3.0
DEFAULT_DART_SET = 1
_FIELD_RE = re.compile(r"^(MISS|S25|D25|[SDT](?:[1-9]|1[0-9]|20))$")


@dataclass(frozen=True)
class Placement:
    dataset_id: str
    state_id: str
    scene_id: str
    step_id: str
    dart: int
    before_state_id: str
    empty_state_id: str | None
    field: str
    x_mm: float | None
    y_mm: float | None
    uncertainty_mm: float | None
    position_method: str | None
    ring: str
    darts_on_board: int
    tags: tuple[str, ...]
    dart_set: int
    occlusion: dict[str, Any]
    flags: tuple[str, ...]
    wire_distance_mm: float | None
    truth_class: str

    def to_dict(self) -> dict[str, Any]:
        return {"dataset_id": self.dataset_id, "state_id": self.state_id, "scene_id": self.scene_id,
                "step_id": self.step_id, "dart": self.dart, "before_state_id": self.before_state_id,
                "empty_state_id": self.empty_state_id, "field": self.field, "x_mm": self.x_mm,
                "y_mm": self.y_mm, "uncertainty_mm": self.uncertainty_mm,
                "position_method": self.position_method, "ring": self.ring,
                "darts_on_board": self.darts_on_board, "tags": list(self.tags),
                "dart_set": self.dart_set, "occlusion": dict(self.occlusion),
                "flags": list(self.flags), "wire_distance_mm": self.wire_distance_mm,
                "truth_class": self.truth_class}


@dataclass(frozen=True)
class StateInfo:
    """Kurzbeschreibung eines Zustands (für den Automaten und die Belegung)."""
    state_id: str
    kind: str
    step_id: str
    darts: tuple[int, ...]       # effektive Belegung (mit Korrekturen)
    action: str | None


@dataclass
class Truth:
    dataset_id: str
    path: Path
    split: str
    placements: list[Placement] = dc_field(default_factory=list)
    excluded: Counter = dc_field(default_factory=Counter)
    excluded_items: list[dict[str, str]] = dc_field(default_factory=list)
    scenes: dict[str, list[StateInfo]] = dc_field(default_factory=dict)
    occupancy: dict[str, tuple[int, ...]] = dc_field(default_factory=dict)


def ring_of(field_name: str) -> str:
    if field_name == "MISS":
        return "miss"
    if field_name in ("S25", "D25"):
        return "bull"
    return {"S": "single", "D": "double", "T": "triple"}[field_name[0]]


def _check_split(split: Any) -> str:
    if not isinstance(split, str) or split not in SPLITS:
        raise ValueError(f"Split {split!r} ist nicht erlaubt; nur {', '.join(SPLITS)}")
    return split


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def load_truth(path: str | Path, split: str) -> Truth:
    _check_split(split)
    view = open_dataset(path)
    dataset_id = str(view.meta.get("dataset_id") or Path(path).name)
    scenes_plan = {scene["scene_id"]: scene for scene in view.plan["scenes"]}
    states = view.states(split=split)
    known = {state["state_id"] for state in states}
    truth = Truth(dataset_id, Path(path), split)
    last_empty: dict[str, str] = {}
    last_empty_any: str | None = None

    for state in states:
        scene_id = state["scene_id"]
        kind = state["kind"]
        planned = state.get("planned") or {}
        darts = tuple(int(d) for d in state.get("effective_darts_on_board", state["darts_on_board"]))
        truth.occupancy[state["state_id"]] = darts
        truth.scenes.setdefault(scene_id, []).append(
            StateInfo(state["state_id"], kind, state["step_id"], darts, planned.get("action")))
        if kind == "empty":
            last_empty[scene_id] = state["state_id"]
            last_empty_any = state["state_id"]
            continue
        if kind != "after" or planned.get("action") != "place":
            continue

        def exclude(reason: str) -> None:
            truth.excluded[reason] += 1
            truth.excluded_items.append({"dataset_id": dataset_id, "state_id": state["state_id"],
                                         "step_id": state["step_id"], "grund": reason})

        confirmed = state.get("confirmed")
        if not confirmed:
            exclude("nicht_bestaetigt")
            continue
        outcome = confirmed.get("outcome")
        if outcome not in VALID_OUTCOMES:
            exclude(str(outcome))
            continue
        field_name = confirmed.get("field")
        if not field_name:
            exclude("ohne_feld")
            continue
        if not isinstance(field_name, str) or not _FIELD_RE.match(field_name):
            exclude("feld_ungueltig")
            continue
        before_id = state.get("prev_state_id")
        if before_id not in known:
            exclude("vorgaenger_fehlt")
            continue

        scene = scenes_plan.get(scene_id, {})
        position = confirmed.get("position") or {}
        x_mm, y_mm = _number(position.get("x_mm")), _number(position.get("y_mm"))
        method = position.get("method")
        uncertainty = _number(position.get("uncertainty_mm"))
        if method == "keine" or x_mm is None or y_mm is None:
            wire, truth_class = None, "ohne_position"
        else:
            wire = wire_distance_mm(x_mm, y_mm)
            limit = DEFAULT_UNCERTAINTY_MM if uncertainty is None else uncertainty
            truth_class = "grenznah" if wire <= limit else "feld_sicher"

        dart_set = state.get("effective_dart_set")
        if dart_set is None:
            dart_set = state.get("dart_set")
        if dart_set is None:
            dart_set = scene.get("dart_set")
        if dart_set is None:
            dart_set = DEFAULT_DART_SET
        occlusion = state.get("effective_occlusion")
        if occlusion is None:
            occlusion = {"value": "erwartet" if planned.get("occlusion_expected") else "unbekannt",
                         "source": "plan"}

        truth.placements.append(Placement(
            dataset_id=dataset_id, state_id=state["state_id"], scene_id=scene_id,
            step_id=state["step_id"], dart=int(planned.get("dart", 0)), before_state_id=before_id,
            empty_state_id=last_empty.get(scene_id, last_empty_any), field=field_name,
            x_mm=x_mm, y_mm=y_mm, uncertainty_mm=uncertainty, position_method=method,
            ring=ring_of(field_name), darts_on_board=len(darts), tags=tuple(scene.get("tags") or ()),
            dart_set=int(dart_set), occlusion=dict(occlusion), flags=tuple(state.get("flags") or ()),
            wire_distance_mm=wire, truth_class=truth_class))
    return truth


def load_placements(path: str | Path, split: str) -> list[Placement]:
    return load_truth(path, split).placements


# --- Bilder (lazy, mit Hashprüfung) ------------------------------------------------------------------


def state_dir(dataset_path: str | Path, state_id: str) -> Path:
    """Ordner eines Zustands. Nur `states/`; zurückgehaltene Daten sind hier nicht erreichbar."""
    if (not isinstance(state_id, str) or state_id in ("", ".", "..") or "/" in state_id or "\\" in state_id
            or ":" in state_id or "\x00" in state_id):
        raise ValueError(f"Ungültige state_id {state_id!r}: genau ein Pfadsegment unter states/ erlaubt")
    root = (Path(dataset_path) / STATES).resolve()
    folder = (root / state_id).resolve()
    if folder.parent != root:
        raise ValueError(f"state_id {state_id!r} verlässt states/")
    return Path(dataset_path) / STATES / state_id


def _frame_entries(folder: Path, camera: str) -> list[dict[str, Any]]:
    state = json.loads((folder / STATE_FILE).read_text(encoding="utf-8"))
    try:
        return list(state["cameras"][camera]["frames"])
    except KeyError as exc:
        raise ValueError(f"{folder.name}: Kamera {camera} fehlt im Zustand") from exc


def _read_entry(folder: Path, entry: dict[str, Any]) -> np.ndarray:
    name = entry["file"]
    if not isinstance(name, str) or not name:
        raise ValueError(f"{folder.name}: ungültiger Bilddateiname {name!r}")
    base = folder.resolve()
    target = (base / name).resolve()
    if Path(name).is_absolute() or base not in target.parents:
        raise ValueError(f"{folder.name}: Bildpfad {name!r} liegt außerhalb des Zustandsordners")
    data = target.read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError(f"{folder.name}/{entry['file']}: sha256 weicht von state.json ab")
    image = decode_png(data)
    if image is None:
        raise ValueError(f"{folder.name}/{entry['file']}: PNG nicht lesbar")
    return image


def read_frames(folder: str | Path, camera: str) -> list[np.ndarray]:
    """Alle Bilder des Bursts in Reihenfolge; Hash-Abweichung: `ValueError`."""
    folder = Path(folder)
    return [_read_entry(folder, entry) for entry in _frame_entries(folder, camera)]


def read_frame(folder: str | Path, camera: str, index: int) -> np.ndarray:
    """Ein Bild des Bursts (nur diese Datei wird gelesen und geprüft)."""
    folder = Path(folder)
    entries = _frame_entries(folder, camera)
    if not 0 <= index < len(entries):
        raise ValueError(f"{folder.name}/{camera}: Bild {index} gibt es nicht (Burst hat {len(entries)})")
    return _read_entry(folder, entries[index])
