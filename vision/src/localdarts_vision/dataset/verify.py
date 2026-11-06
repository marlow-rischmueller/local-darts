"""Prüft einen Datensatz vollständig; liest und ändert nichts außer durch Lesen der Dateien.

Fehler machen den Datensatz ungültig, Warnungen sind bekannte Qualitätsmerkmale. Holdout-Zustände
werden nur gehasht und in Metadaten geprüft, nicht zur Auswertung geöffnet.
"""
from __future__ import annotations

import json
import struct
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .store import (
    DATASET_FILE,
    EVENTS_FILE,
    PLAN_FILE,
    STATE_FILE,
    STATES,
    STATES_HOLDOUT,
    check_chain,
    sha256_bytes,
    sha256_file,
    read_corrections,
    StoreError,
)

CAMERA_COUNT = 3
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_INFO_FLAGS = {"feld_weicht_von_soll"}
BOARD_ACCEPTED = "zustand_verschoben_bestaetigt"


@dataclass
class VerifyReport:
    path: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict:
        return {"ok": self.ok, **asdict(self)}


def _png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def verify_dataset(path: str | Path, *, include_holdout: bool = True) -> VerifyReport:
    """Prüft optional nur Probe/Dev, ohne den Holdout-Ordner anzufassen."""
    ds = Path(path)
    report = VerifyReport(str(ds))
    try:
        meta = json.loads((ds / DATASET_FILE).read_text(encoding="utf-8"))
        plan_bytes = (ds / PLAN_FILE).read_bytes()
        plan = json.loads(plan_bytes.decode("utf-8"))
        event_bytes = (ds / EVENTS_FILE).read_bytes()
    except (OSError, ValueError) as exc:
        report.errors.append(f"Grunddateien nicht lesbar: {exc}")
        return report
    if sha256_bytes(plan_bytes) != meta.get("plan_sha256"):
        report.errors.append("plan.json passt nicht zu plan_sha256")
    events, problems = check_chain(event_bytes)
    report.errors.extend(f"events.jsonl: {p}" for p in problems)

    scenes = {scene["scene_id"]: scene for scene in plan["scenes"]}
    excluded_steps = set()
    if not include_holdout:
        for scene in plan["scenes"]:
            if scene.get("split") == "holdout":
                excluded_steps.add(f"{scene['scene_id']}-empty")
                for step in scene["steps"]:
                    excluded_steps.update((step["step_id"], f"{step['step_id']}-before"))
    # Veröffentlichungsereignisse enthalten auch die künstlichen empty/before-Schritte.
    # Damit lässt sich Holdout zuordnen, ohne seine Zustandsordner zu untersuchen.
    excluded_states = {event["state_id"] for event in events
                       if event.get("state_id") is not None
                       and event.get("step_id") in excluded_steps}
    latest: dict[str, str] = {}
    skipped: set[str] = set()
    for event in events:
        if event.get("state_id") in excluded_states:
            continue
        name = event.get("event")
        if name in ("state_published", "confirmed"):
            latest[event["state_id"]] = event["state_sha256"]
        elif name == "verworfen":
            latest.pop(event["state_id"], None)
        elif name == "step_skipped":
            skipped.update(set(event["steps"]) - excluded_steps)

    burst = (meta.get("config") or {}).get("burst")
    states = _load_states(ds, latest, report, include_holdout=include_holdout)
    corrections = []
    try:
        corrections = read_corrections(ds)
    except (StoreError, ValueError, OSError) as exc:
        report.errors.append(f"korrekturen.jsonl: {exc}")
    if not include_holdout:
        corrections = [correction for correction in corrections
                       if correction.get("state_id") not in excluded_states
                       and scenes.get(correction.get("scene_id"), {}).get("split") != "holdout"]
    for correction in corrections:
        state_id = correction.get("state_id")
        scene_id = correction.get("scene_id")
        if state_id is not None and state_id not in states:
            report.errors.append(f"Korrektur: unbekannte state_id {state_id}")
        if scene_id is not None and scene_id not in scenes:
            report.errors.append(f"Korrektur: unbekannte scene_id {scene_id}")
        details = {key: correction[key] for key in
                   ("darts_on_board", "dart_set", "occlusion") if key in correction}
        report.warnings.append(f"Korrektur {correction['seq']}: {state_id or scene_id} -> "
                               f"{details} ({correction['by']}: {correction['reason']})")
    _check_images(ds, states, burst, report)
    _check_links(states, report)
    visible_plan = {**plan, "scenes": [scene for scene in plan["scenes"]
                                     if include_holdout or scene.get("split") != "holdout"]}
    _check_plan(visible_plan, states, skipped, report)
    _check_empty_basis(states, report, hidden=excluded_states if not include_holdout else frozenset())
    for state in states.values():
        for flag in state.get("flags", []):
            report.warnings.append(f"{state['state_id']}: Flag {flag}")
    if not meta.get("calibration"):
        report.warnings.append("Datensatz ohne Kalibrierung")
    report.stats = {"states": len(states), "events": len(events), "skipped_steps": len(skipped),
                    "corrections": len(corrections)}
    return report


def _load_states(ds: Path, latest: dict[str, str], report: VerifyReport,
                 *, include_holdout: bool = True) -> dict[str, dict]:
    found: dict[str, tuple[dict, Path]] = {}
    for sub in ((STATES, STATES_HOLDOUT) if include_holdout else (STATES,)):
        folder = ds / sub
        if not folder.is_dir():
            continue
        for state_dir in sorted(p for p in folder.iterdir() if p.is_dir()):
            file = state_dir / STATE_FILE
            if not file.is_file():
                report.errors.append(f"{state_dir.name}: state.json fehlt")
                continue
            try:
                state = json.loads(file.read_text(encoding="utf-8"))
            except ValueError as exc:
                report.errors.append(f"{state_dir.name}: state.json nicht lesbar: {exc}")
                continue
            if state.get("state_id") != state_dir.name:
                report.errors.append(f"{state_dir.name}: state_id passt nicht zum Ordner")
            if state_dir.name not in latest:
                report.errors.append(f"{state_dir.name}: Zustand ohne Ereignis")
            elif sha256_file(file) != latest[state_dir.name]:
                report.errors.append(f"{state_dir.name}: state.json weicht vom Ereignis ab")
            state["_dir"] = state_dir
            found[state_dir.name] = state
    for state_id in latest:
        if state_id not in found:
            report.errors.append(f"{state_id}: veröffentlichter Zustand fehlt")
    return dict(sorted(found.items()))


def _check_images(ds: Path, states: dict[str, dict], burst: int | None,
                  report: VerifyReport) -> None:
    sizes: set[tuple[int, int]] = set()
    for state_id, state in states.items():
        cameras = state.get("cameras") or {}
        if len(cameras) != CAMERA_COUNT:
            report.errors.append(f"{state_id}: {len(cameras)} statt {CAMERA_COUNT} Kameras")
        counts = {len(info.get("frames", [])) for info in cameras.values()}
        if len(counts) > 1:
            report.errors.append(f"{state_id}: unterschiedliche Burstgrößen {sorted(counts)}")
        for camera, info in cameras.items():
            frames = info.get("frames", [])
            if burst is not None and len(frames) != burst:
                report.errors.append(f"{state_id}/{camera}: {len(frames)} Bilder statt {burst}")
            hashes = [frame.get("sha256") for frame in frames]
            if len(set(hashes)) != len(hashes):
                report.errors.append(f"{state_id}/{camera}: Burst enthält gleiche Bilder")
            times = [frame.get("t") for frame in frames]
            if any(b <= a for a, b in zip(times, times[1:])):
                report.errors.append(f"{state_id}/{camera}: Zeiten nicht steigend")
            for frame in frames:
                file = state["_dir"] / frame["file"]
                if not file.is_file():
                    report.errors.append(f"{state_id}: {frame['file']} fehlt")
                    continue
                data = file.read_bytes()
                if sha256_bytes(data) != frame.get("sha256"):
                    report.errors.append(f"{state_id}: {frame['file']} Hash stimmt nicht")
                size = _png_size(data)
                if size is None:
                    report.errors.append(f"{state_id}: {frame['file']} ist kein PNG")
                else:
                    sizes.add(size)
    if len(sizes) > 1:
        report.errors.append(f"Unterschiedliche Bildgrößen: {sorted(sizes)}")


def _hashes(state: dict) -> dict[str, set[str]]:
    return {camera: {frame.get("sha256") for frame in info.get("frames", [])}
            for camera, info in (state.get("cameras") or {}).items()}


def _check_links(states: dict[str, dict], report: VerifyReport) -> None:
    for state_id, state in states.items():
        prev = state.get("prev_state_id")
        if state.get("kind") == "empty":
            if prev is not None:
                report.errors.append(f"{state_id}: empty mit prev_state_id")
            continue
        if prev not in states:
            report.errors.append(f"{state_id}: prev_state_id {prev} fehlt")
            continue
        if states[prev].get("scene_id") != state.get("scene_id"):
            report.errors.append(f"{state_id}: prev_state_id {prev} aus anderer Szene")
            continue
        before, after = _hashes(states[prev]), _hashes(state)
        for camera, values in after.items():
            if values & before.get(camera, set()):
                report.errors.append(f"{state_id}/{camera}: Nachher-Bilder gleichen dem Vorzustand")


def _check_empty_basis(states: dict[str, dict], report: VerifyReport,
                       hidden: set[str] | frozenset[str] = frozenset()) -> None:
    """Jede `empty`-Aufnahme nach der ersten muss gegen die jeweilige Leer-Basis geprüft sein."""
    basis: str | None = None
    for state_id, state in states.items():
        kind = state.get("kind")
        if kind == "empty":
            if basis is not None:
                check = state.get("leer_basis") or {}
                if check.get("state_id") in hidden:
                    basis = state_id
                    continue
                changed = check.get("changed_px") or {}
                limit = check.get("min_change_px", 0)
                if (check.get("state_id") != basis or len(changed) != CAMERA_COUNT
                        or set(changed) != set(state.get("cameras", {}))):
                    report.errors.append(f"{state_id}: Leer-Basis {check.get('state_id')}, "
                                         f"erwartet {basis}")
                elif max(changed.values()) >= limit and BOARD_ACCEPTED not in state.get("flags", []):
                    report.errors.append(f"{state_id}: weicht von der Leer-Basis {basis} ab")
            basis = state_id
        elif (kind == "removed" and state.get("confirmed") and state.get("leer_technisch_bestaetigt")
              and not state.get("darts_on_board")):
            basis = state_id


def _check_plan(plan: dict, states: dict[str, dict], skipped: set[str],
                report: VerifyReport) -> None:
    by_step: dict[str, dict] = {}
    for state in states.values():
        if state.get("kind") in ("after", "removed"):
            step_id = state["step_id"]
            if step_id in by_step:
                report.errors.append(f"{step_id}: mehrere gültige Aufnahmen")
            by_step[step_id] = state
    known_steps = {s["step_id"] for scene in plan["scenes"] for s in scene["steps"]}
    for step_id in by_step.keys() - known_steps:
        report.errors.append(f"{step_id}: Aufnahme ohne Planschritt")
    for scene in plan["scenes"]:
        _check_scene(scene, by_step, skipped, states, report)


def _check_scene(scene: dict, by_step: dict[str, dict], skipped: set[str],
                 states: dict[str, dict], report: VerifyReport) -> None:
    sid = scene["scene_id"]
    own = [s for s in states.values() if s.get("scene_id") == sid]
    steps = scene["steps"]
    if not own and not any(s["step_id"] in skipped for s in steps):
        report.warnings.append(f"Szene {sid}: nicht aufgenommen")
        return
    if not any(s.get("kind") == "empty" for s in own):
        report.errors.append(f"Szene {sid}: Leeraufnahme fehlt")
    _check_sequence(scene, own, by_step, skipped, report)
    for step in steps:
        step_id = step["step_id"]
        if step_id in skipped:
            report.warnings.append(f"{step_id}: übersprungen")
        elif step_id not in by_step:
            report.errors.append(f"{step_id}: Aufnahme fehlt")
        elif not by_step[step_id].get("confirmed"):
            report.errors.append(f"{step_id}: nicht bestätigt")


def _check_sequence(scene: dict, own: list[dict], by_step: dict[str, dict], skipped: set[str],
                    report: VerifyReport) -> None:
    """Spielt die Aufnahmen der Szene gegen die Planfolge durch: Vorgänger, Reihenfolge, Belegung."""
    steps = scene["steps"]
    index = {step["step_id"]: i for i, step in enumerate(steps)}
    board: list[int] = []
    prev: str | None = None
    done = -1
    for state in own:
        state_id, kind = state["state_id"], state.get("kind")
        if kind == "empty":
            if prev is not None:
                report.errors.append(f"{state_id}: Reihenfolge: Leeraufnahme nicht am Szenenanfang")
        elif state.get("prev_state_id") != prev:
            report.errors.append(f"{state_id}: prev_state_id {state.get('prev_state_id')}, "
                                 f"erwartet {prev}")
        prev = state_id
        expected = list(board)
        if kind == "before":
            position = index.get(state.get("for_step"), -1)
            if position <= done:
                report.errors.append(f"{state_id}: Reihenfolge: Referenz für {state.get('for_step')} "
                                     "nach dessen Aufnahme")
            if BOARD_ACCEPTED in state.get("flags", []):
                expected = state.get("darts_on_board", [])
                if not set(expected) <= set(board):
                    report.errors.append(f"{state_id}: darts_on_board {expected} enthält Darts, "
                                         f"die nicht stecken ({board})")
                board = list(expected)
        elif kind in ("after", "removed"):
            step_id = state.get("step_id")
            position = index.get(step_id)
            if position is None:
                report.errors.append(f"{state_id}: Reihenfolge: {step_id} gehört nicht zur Szene")
                continue
            step = steps[position]
            if (step_id in skipped or by_step.get(step_id) is not state or position <= done
                    or [s for s in steps[done + 1:position] if s["step_id"] not in skipped]):
                report.errors.append(f"{state_id}: Reihenfolge: {step_id} passt nicht zur Planfolge")
            done = position
            if ("place" if kind == "after" else "remove") != step["action"]:
                report.errors.append(f"{state_id}: Art {kind} passt nicht zu {step['action']}")
            confirmed = state.get("confirmed")
            if not confirmed:
                continue
            if step["action"] == "remove":
                remaining = [d for d in board if d not in step["darts"]]
                comparison = state.get("leer_vergleich") or {}
                changed = comparison.get("changed_px") or {}
                if comparison and (len(changed) != CAMERA_COUNT
                                   or set(changed) != set(state.get("cameras", {}))):
                    report.errors.append(f"{state_id}: Leer-Vergleich enthält nicht alle Kameras")
                looks_empty = bool(changed) and all(px < comparison.get("min_change_px", 0)
                                                     for px in changed.values())
                if remaining and looks_empty and "darts_on_board" not in confirmed:
                    report.errors.append(f"{state_id}: leer_statt_teilentnahme ohne bestätigte Belegung")
                if "leer_statt_teilentnahme" in state.get("flags", []) and "darts_on_board" not in confirmed:
                    report.errors.append(f"{state_id}: darts_on_board fehlt bei leer_statt_teilentnahme")
                if "darts_on_board" in confirmed:
                    named = confirmed["darts_on_board"]
                    if (not isinstance(named, list) or not all(type(d) is int for d in named)
                            or len(set(named)) != len(named) or not set(named) <= set(board)):
                        report.errors.append(f"{state_id}: korrigierte Belegung ist keine Teilmenge von {board}")
                    else:
                        if set(named) != set(remaining) and "belegung_korrigiert" not in state.get("flags", []):
                            report.errors.append(f"{state_id}: Flag belegung_korrigiert fehlt")
                        remaining = list(named)
                board = remaining
            elif confirmed.get("outcome") != "nicht_platziert":
                if step["dart"] in board:
                    report.errors.append(f"{state_id}: Dart {step['dart']} steckt bereits")
                board.append(step["dart"])
            expected = list(board)
        if sorted(state.get("darts_on_board", [])) != sorted(expected):
            report.errors.append(f"{state_id}: darts_on_board {state.get('darts_on_board')}, "
                                 f"erwartet {expected}")
    if board:
        report.errors.append(f"Szene {scene['scene_id']}: endet nicht leer, es stecken {board}")


def format_report(report: VerifyReport, lines: Iterable[str] = ()) -> str:
    out = [f"Datensatz: {report.path}", f"Ergebnis: {'OK' if report.ok else 'FEHLER'}",
           f"Zustände: {report.stats.get('states', 0)}, Ereignisse: {report.stats.get('events', 0)}",
           *lines]
    out += [f"FEHLER: {text}" for text in report.errors]
    out += [f"Warnung: {text}" for text in report.warnings]
    return "\n".join(out)
