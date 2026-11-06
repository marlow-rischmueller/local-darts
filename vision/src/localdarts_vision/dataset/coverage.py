"""Read-only coverage of assessed dev/probe placements; holdout uses only the plan."""
from __future__ import annotations

from pathlib import Path
from collections.abc import Sequence

from .store import StoreError, open_dataset


def _counts() -> dict:
    return {"n": 0, "sets": {"1": 0, "2": 0},
            "sektoren": dict.fromkeys([*(str(i) for i in range(1, 21)), "bull", "miss"], 0),
            "ringe": dict.fromkeys(["single", "double", "triple", "bull", "miss"], 0),
            "tags": {}}


def _field(field: str) -> tuple[str, str]:
    if field == "MISS":
        return "miss", "miss"
    if field in ("S25", "D25"):
        return "bull", "bull"
    if len(field) > 1 and field[0] in "SDT" and field[1:] in {str(i) for i in range(1, 21)}:
        return field[1:], {"S": "single", "D": "double", "T": "triple"}[field[0]]
    raise StoreError(f"Coverage: unbekanntes Feld {field!r}")


def coverage(paths: Sequence[str | Path]) -> dict:
    result = {"datasets": {}, "gesamt": _counts(), "nur_holdout_sektoren": []}
    planned = {"holdout": set(), "other": set()}
    for path in paths:
        view = open_dataset(path)
        dataset_id = view.meta["dataset_id"]
        counts = result["datasets"].setdefault(dataset_id, _counts())
        scenes = {s["scene_id"]: s for s in view.plan["scenes"]}
        for scene in scenes.values():
            for step in scene["steps"]:
                if step["action"] == "place":
                    sector, _ = _field(step["target"]["field"])
                    if sector.isdigit():
                        planned["holdout" if scene["split"] == "holdout" else "other"].add(int(sector))
        for state in view.states("dev") + view.states("probe"):
            confirmed = state.get("confirmed") or {}
            if (state.get("kind") != "after" or (state.get("planned") or {}).get("action") != "place"
                    or confirmed.get("outcome") not in ("bestaetigt", "korrigiert")
                    or not confirmed.get("field")):
                continue
            sector, ring = _field(confirmed["field"])
            for target in (counts, result["gesamt"]):
                target["n"] += 1
                target["sets"][str(state["effective_dart_set"])] += 1
                target["sektoren"][sector] += 1
                target["ringe"][ring] += 1
                for tag in set(scenes[state["scene_id"]].get("tags", [])):
                    target["tags"][tag] = target["tags"].get(tag, 0) + 1
    result["nur_holdout_sektoren"] = sorted(planned["holdout"] - planned["other"])
    return result
