"""PK-14 Ablauf eines Auswertungslaufs (Modi `einzeln` und `automat`).

Reihenfolge der Prüfungen: Optionen, Verfahren, Datensatz-Metadaten und Kalibrier-Hashes, Referenzbilder.
Erst danach werden Bilder gelesen. Der Ausgabeordner muss neu sein und entsteht erst am Ende.
"""
from __future__ import annotations

import hashlib
import math
import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..calibration import CameraCalibration, load_calibration
from ..dataset.store import open_dataset
from ..detection import DetectionConfig, MachineConfig
from ..recording.format import decode_png, detect_git_commit
from . import locator as locator_module
from . import report
from .automat import replay_scene
from .lage import MODES, LageProvider
from .locator import LocatorInput, LocatorResult, Pk05Locator, Verdict, result_from_fused
from .score import classify, fehlerart
from .truth import SPLITS, Placement, Truth, load_truth, read_frame, read_frames, state_dir

MODI = ("einzeln", "automat")


class EvaluationAbort(Exception):
    """Der Lauf wird vor oder während der Auswertung mit klarer Meldung abgebrochen."""


@dataclass
class Options:
    datasets: list[Path]
    calibration: Path
    out: Path
    split_of: dict[str, str] = field(default_factory=dict)
    locator: str = "pk05"
    lage: str = "keine"
    modus: str = "einzeln"
    frame: int = 0


@dataclass
class Prepared:
    path: Path
    dataset_id: str
    split: str
    plan_sha256: str
    calibration_sha256: dict[str, str]
    base: dict[str, CameraCalibration]
    truth: Truth


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_split_of(values: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        dataset_id, sep, split = value.partition("=")
        if not sep or not dataset_id:
            raise EvaluationAbort(f"--split-of erwartet <dataset_id>=<dev|probe>, bekam {value!r}")
        if split not in SPLITS:
            raise EvaluationAbort(f"--split-of {value}: Split {split!r} nicht erlaubt (nur dev, probe)")
        result[dataset_id] = split
    return result


def _choose_split(plan: Mapping[str, Any], dataset_id: str, folder: str, split_of: Mapping[str, str]) -> str:
    for key in (dataset_id, folder):
        if key in split_of:
            return split_of[key]
    splits = {scene["split"] for scene in plan["scenes"] if scene["split"] != "holdout"}
    if len(splits) == 1:
        return next(iter(splits))
    if not splits:
        raise EvaluationAbort(f"{dataset_id}: keine auswertbare Szene (nur Holdout im Plan)")
    raise EvaluationAbort(f"{dataset_id}: Split nicht eindeutig ({', '.join(sorted(splits))}); "
                          f"--split-of {dataset_id}=<dev|probe> angeben")


def _prepare(path: Path, options: Options, seen: set[str]) -> Prepared:
    view = open_dataset(path)
    meta = view.meta
    dataset_id = str(meta.get("dataset_id") or path.name)
    if dataset_id in seen:
        raise EvaluationAbort(f"Datensatz-ID {dataset_id} kommt doppelt vor")
    seen.add(dataset_id)
    plan_hash = _sha256(path / "plan.json")
    if meta.get("plan_sha256") != plan_hash:
        raise EvaluationAbort(f"{dataset_id}: plan.json weicht vom Hash in dataset.json ab")
    recorded = meta.get("calibration")
    if not isinstance(recorded, dict) or not recorded:
        raise EvaluationAbort(f"{dataset_id}: dataset.json enthält keine Kalibrierung, Hash nicht prüfbar")
    hashes: dict[str, str] = {}
    for camera in sorted(recorded):
        expected = (recorded[camera] or {}).get("sha256")
        for label, board in (("--calibration", options.calibration / camera / "board.json"),
                             ("Datensatzkopie", path / "calibration" / camera / "board.json")):
            if not board.is_file():
                raise EvaluationAbort(f"{dataset_id}/{camera}: board.json fehlt ({label}: {board})")
            if _sha256(board) != expected:
                raise EvaluationAbort(f"{dataset_id}/{camera}: board.json ({label}) weicht von der "
                                      "Kalibrierung der Aufnahme ab (sha256), Abbruch")
        hashes[camera] = expected
    split = _choose_split(view.plan, dataset_id, path.name, options.split_of)
    return Prepared(path, dataset_id, split, plan_hash, hashes, {}, None)  # type: ignore[arg-type]


def _load_references(calibration: Path, cameras: set[str]) -> dict[str, np.ndarray]:
    references = {}
    for camera in sorted(cameras):
        file = calibration / camera / "board_reference.png"
        if not file.is_file():
            raise EvaluationAbort(f"Referenzbild fehlt: {file}")
        image = decode_png(file.read_bytes())
        if image is None:
            raise EvaluationAbort(f"Referenzbild nicht lesbar: {file}")
        references[camera] = image
    return references


def _reader(prep: Prepared):
    return lambda state_id, camera, index: read_frame(state_dir(prep.path, state_id), camera, index)


def _distance(placement: Placement, result: LocatorResult) -> float | None:
    if (result.verdict == Verdict.KEIN_TREFFER or result.x_mm is None or placement.x_mm is None
            or placement.y_mm is None):
        return None
    return math.hypot(result.x_mm - placement.x_mm, result.y_mm - placement.y_mm)


def _row(placement: Placement, result: LocatorResult, lage, known_tips, extra=None) -> dict[str, Any]:
    outcome = classify(placement, result)
    kind = fehlerart(placement.field, result.field) if outcome.startswith("falsch") else None
    row = placement.to_dict()
    row.update({
        "ergebnis": {"verdict": result.verdict, "x_mm": result.x_mm, "y_mm": result.y_mm,
                     "field": result.field, "reason": result.reason,
                     "wire_distance_mm": result.wire_distance_mm, "spread_mm": result.spread_mm,
                     "used_cameras": list(result.used_cameras), "cameras": dict(result.cameras)},
        "outcome": outcome, "fehlerart": kind, "soll_abstand_mm": _distance(placement, result),
        "drift_px": lage.drift_px, "lage_versatz_mm": lage.versatz_mm, "lage_fehler": lage.fehler,
        "known_tips_mm": [list(tip) for tip in known_tips],
    })
    row.update(extra or {})
    return row


# --- Modus einzeln -----------------------------------------------------------------------------------


def _run_einzeln(prepared, locator, options, references):
    rows, timings = [], []
    for prep in prepared:
        reader = _reader(prep)
        provider = LageProvider(options.lage, prep.base, references)
        by_state = {p.state_id: p for p in prep.truth.placements}
        order = {p.state_id: i for i, p in enumerate(prep.truth.placements)}
        collected = []
        for infos in prep.truth.scenes.values():
            # Bekannte Spitzen: Ergebnisse früherer Platzierungen dieser Szene seit dem letzten removed/empty.
            tips: list[tuple[float, float]] = []
            for info in infos:
                if info.kind in ("removed", "empty"):
                    tips = []
                    continue
                placement = by_state.get(info.state_id)
                if placement is None:
                    continue
                started = time.perf_counter()
                before = {c: reader(placement.before_state_id, c, options.frame) for c in prep.base}
                after = {c: reader(placement.state_id, c, options.frame) for c in prep.base}
                decode_s = time.perf_counter() - started
                lage = provider.calibrations_for(placement, reader)
                known = tuple(tips)
                started = time.perf_counter()
                result = locator.locate(LocatorInput(before, after, dict(lage.calibrations), known))
                locate_s = time.perf_counter() - started
                if result.verdict != Verdict.KEIN_TREFFER and result.x_mm is not None:
                    tips.append((result.x_mm, result.y_mm))
                inner = getattr(locator, "last_timing", None) or {}
                timing = {"dataset_id": prep.dataset_id, "state_id": placement.state_id,
                          "bilddekodierung": decode_s, "lage": lage.seconds, "verfahren": locate_s,
                          "kameras": inner.get("kameras", {}), "fusion": inner.get("fusion"),
                          "summe": decode_s + lage.seconds + locate_s}
                collected.append((order[placement.state_id], _row(placement, result, lage, known), timing))
        collected.sort(key=lambda item: item[0])
        rows += [item[1] for item in collected]
        timings += [item[2] for item in collected]
    return rows, timings, {}


# --- Modus automat -----------------------------------------------------------------------------------


def _no_event_result() -> LocatorResult:
    return LocatorResult(Verdict.KEIN_TREFFER, None, None, None, "kein_ereignis", None, None, (), {})


def _run_automat(prepared, options, references, config):
    rows, timings, scenes_timing = [], [], []
    expected_empty = reported_empty = unassigned = 0
    for prep in prepared:
        reader = _reader(prep)
        provider = LageProvider(options.lage, prep.base, references)
        by_state = {p.state_id: p for p in prep.truth.placements}
        for scene_id, infos in prep.truth.scenes.items():
            scene_placements = [p for p in prep.truth.placements if p.scene_id == scene_id]
            ids = [info.state_id for info in infos]
            if scene_placements:
                empty_id = scene_placements[0].empty_state_id
            else:
                empty_id = next((i.state_id for i in infos if i.kind == "empty"), None)
            if empty_id is None or empty_id not in ids:
                raise EvaluationAbort(f"{prep.dataset_id}/{scene_id}: kein leerer Zustand als Referenz")
            lages = {p.state_id: provider.calibrations_for(p, reader) for p in scene_placements}
            scene_lage_s = 0.0
            if scene_placements:
                scene_calibrations = lages[scene_placements[0].state_id].calibrations
            else:
                scene_calibrations, scene_lage_s = provider.scene_calibrations(
                    prep.dataset_id, scene_id, empty_id, reader)
            decode_s: dict[str, float] = {}

            def load_frames(info, prep=prep, decode_s=decode_s):
                started = time.perf_counter()
                folder = state_dir(prep.path, info.state_id)
                frames = {c: read_frames(folder, c) for c in prep.base}
                decode_s[info.state_id] = time.perf_counter() - started
                return frames

            started = time.perf_counter()
            empty_images = {c: reader(empty_id, c, 0) for c in prep.base}
            empty_decode_s = time.perf_counter() - started
            scene_timing: dict[str, float] = {}
            replays = replay_scene(scene_calibrations, empty_images, infos[ids.index(empty_id) + 1:],
                                   load_frames, config, scene_timing)
            scene_sum = scene_timing.get("init_s", 0.0) + empty_decode_s + scene_lage_s
            for replay in replays:
                placement = by_state.get(replay.state_id)
                decode = decode_s.get(replay.state_id, 0.0)
                lage_s = lages[placement.state_id].seconds if placement is not None else 0.0
                state_sum = decode + lage_s + replay.seconds
                scene_sum += state_sum
                timings.append({"dataset_id": prep.dataset_id, "scene_id": scene_id,
                                "state_id": replay.state_id, "art": replay.kind,
                                "bilddekodierung": decode, "lage": lage_s, "feed_s": replay.seconds,
                                "summe": state_sum})
                if replay.kind == "removed" and replay.expects_empty:
                    expected_empty += 1
                    reported_empty += replay.reported_empty
                if placement is None:
                    unassigned += len(replay.darts)
                    continue
                lage = lages[placement.state_id]
                if replay.darts:
                    result = result_from_fused(replay.darts[0].dart)
                else:
                    result = _no_event_result()
                rows_extra = {"zusatz_ereignis": max(0, len(replay.darts) - 1)}
                rows.append((placement, _row(placement, result, lage, (), rows_extra)))
            scenes_timing.append({"dataset_id": prep.dataset_id, "scene_id": scene_id,
                                  "init_s": scene_timing.get("init_s", 0.0), "summe_s": scene_sum})
    order = {(p.dataset_id, p.state_id): i
             for i, p in enumerate(p for prep in prepared for p in prep.truth.placements)}
    rows.sort(key=lambda item: order[(item[0].dataset_id, item[0].state_id)])
    extra = {"entnahme": {"erwartet": expected_empty, "leer_gemeldet": reported_empty},
             "ereignisse_ohne_platzierung": unassigned,
             "hinweis": "Handplatzierte Darts ohne Wurfdynamik: kein Wurfnachweis."}
    return [row for _p, row in rows], {"zustaende": timings, "szenen": scenes_timing}, extra


# --- Lauf --------------------------------------------------------------------------------------------


def run(options: Options) -> int:
    if options.lage not in MODES:
        raise EvaluationAbort(f"--lage {options.lage!r} unbekannt ({', '.join(MODES)})")
    if options.modus not in MODI:
        raise EvaluationAbort(f"--modus {options.modus!r} unbekannt ({', '.join(MODI)})")
    if options.frame < 0:
        raise EvaluationAbort("--frame darf nicht negativ sein")
    if options.modus == "automat" and options.lage == "zustand":
        raise EvaluationAbort("Lage 'zustand' ist im Modus automat nicht sinnvoll "
                              "(eine Maschine hat eine feste Kalibrierung je Szene)")
    if options.out.exists():
        raise EvaluationAbort(f"Ausgabeordner existiert bereits: {options.out}")
    if not options.datasets:
        raise EvaluationAbort("Mindestens ein --dataset ist nötig")
    factory = locator_module.REGISTRY.get(options.locator)
    if factory is None:
        raise EvaluationAbort(f"Unbekanntes Verfahren {options.locator!r} "
                              f"(bekannt: {', '.join(sorted(locator_module.REGISTRY))})")
    locator = factory()
    if options.modus == "automat" and not isinstance(locator, Pk05Locator):
        raise EvaluationAbort("Der Automat verwendet die DetectionMachine; "
                              "fremde Verfahren laufen im Modus einzeln")

    seen: set[str] = set()
    prepared: list[Prepared] = []
    for path in options.datasets:
        prepared.append(_prepare(Path(path), options, seen))
    unknown = set(options.split_of) - {p.dataset_id for p in prepared} - {p.path.name for p in prepared}
    if unknown:
        raise EvaluationAbort(f"--split-of nennt unbekannte Datensätze: {', '.join(sorted(unknown))}")

    references = None
    if options.lage != "keine":
        references = _load_references(options.calibration, {c for p in prepared for c in p.calibration_sha256})

    for prep in prepared:
        prep.base = {c: load_calibration(prep.path / "calibration" / c / "board.json")
                     for c in prep.calibration_sha256}
        prep.truth = load_truth(prep.path, prep.split)

    if options.modus == "einzeln":
        rows, timings, extra = _run_einzeln(prepared, locator, options, references)
    else:
        machine_config = MachineConfig(detection=locator.config)
        rows, timings, extra = _run_automat(prepared, options, references, machine_config)

    excluded: Counter = Counter()
    for prep in prepared:
        excluded.update(prep.truth.excluded)
    config = getattr(locator, "config", None)
    config_source = "Verfahren"
    if config is None:
        config, config_source = DetectionConfig(), "Standard (das Verfahren meldet keine Konfiguration)"
    meta = {
        "git": detect_git_commit() or {"commit": None, "dirty": None},
        "verfahren": locator.name, "modus": options.modus, "lage": options.lage, "frame": options.frame,
        "detection_config": asdict(config), "detection_config_quelle": config_source,
        "datensaetze": [p.dataset_id for p in prepared],
        "splits": {p.dataset_id: p.split for p in prepared},
        "plan_sha256": {p.dataset_id: p.plan_sha256 for p in prepared},
        "kalibrier_hashes": {p.dataset_id: p.calibration_sha256 for p in prepared},
        "kalibrierordner": str(options.calibration),
        "ausgeschlossen_details": [item for p in prepared for item in p.truth.excluded_items],
    }
    if options.modus == "automat":
        meta["maschinen_config"] = asdict(machine_config)
    summary = report.build_summary(meta, rows, excluded, extra)
    options.out.mkdir(parents=True, exist_ok=False)
    (options.out / "results.jsonl").write_bytes(report.jsonl_bytes(rows))
    (options.out / "summary.json").write_bytes((report.dumps(summary, indent=2) + "\n").encode("utf-8"))
    (options.out / "summary.md").write_bytes(report.summary_markdown(report.clean(summary)).encode("utf-8"))
    (options.out / "timing.json").write_bytes(
        (report.dumps(report.automat_timing_document(timings) if options.modus == "automat"
                      else report.timing_document(timings), indent=2) + "\n").encode("utf-8"))
    print(f"{len(rows)} Platzierungen bewertet, Ausgabe: {options.out}")
    return 0
