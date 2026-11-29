"""PK-16a: read-only audit of live501 captures, journals, reports and SQLite WAL.

No detector replay, parameter tuning, hardware access or dataset traversal. SQLite
opens ONLY a disposable local copy (mode=ro + query_only), including the WAL.
All writes go to --out; source bytes are hashed before and after the audit.
Run with the existing vision venv and PYTHONPATH=vision/src; see the PK-16a report.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import platform
import shutil
import sqlite3
import tempfile

import cv2
import numpy as np

from localdarts_vision.live_capture import read_capture_journal


CLASSES = {1: "unabhängig bestätigt", 2: "vom Nutzer korrigiert",
           3: "ohne Korrektur akzeptiert (KEINE Ground Truth)", 4: "nicht überprüfbar"}


def inside(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"path outside source: {relative}")
    if any("holdout" in part.lower() for part in path.parts):
        raise ValueError(f"holdout path forbidden: {path}")
    return path


def hashed_board(source: Path, run: Path, run_data: dict, cid: str) -> Path:
    """Kalibrierdatei einer Kamera; geladen wird nur, was `run.json` mit Hash deckt und was dazu passt."""
    relative = f"calibration/{cid}/board.json"
    expected = run_data.get("calibration_files", {}).get(relative)
    if not expected:
        raise ValueError(f"calibration without manifest hash: {run.name}/{relative}")
    path = inside_folder(source, run, relative)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"calibration hash mismatch: {path}")
    return path


def inside_folder(source: Path, folder: Path, relative: str) -> Path:
    """Pfad aus einem Manifest: muss im Datenstamm UND im eigenen Ordner (Capture bzw. Lauf) bleiben."""
    path = inside(source, f"{folder.relative_to(source).as_posix()}/{relative}")
    if not path.is_relative_to(folder.resolve()):
        raise ValueError(f"path leaves its folder {folder.name}: {relative}")
    return path


def validate_roots(source: Path, output: Path) -> None:
    source, output = source.resolve(), output.resolve()
    if source.is_relative_to(output) or output.is_relative_to(source):
        raise ValueError("source/output overlap forbidden")
    if any("holdout" in part.lower() for part in source.parts):
        raise ValueError("holdout source forbidden")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def inventory(source: Path) -> dict:
    result = {}
    for area in ("captures", "app"):
        folder = inside(source, area)
        for path in sorted(folder.rglob("*")):
            inside(source, path.relative_to(source).as_posix())
            if path.is_file():
                result[path.relative_to(source).as_posix()] = {
                    "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return result


def read_journal(path: Path, source: Path) -> list[dict]:
    rows, previous = [], None
    for line_no, raw, row in read_capture_journal(path):
        evidence = f"{path.relative_to(source).as_posix()}:{line_no}"
        try:
            if row["event_seq"] != line_no:
                raise ValueError("journal sequence mismatch")
            if row["prev_sha256"] != previous:
                raise ValueError("journal hash chain mismatch")
            if not isinstance(row["message"], dict):
                raise ValueError("message must be object")
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"{evidence}: {exc}") from exc
        previous = hashlib.sha256(raw).hexdigest()
        rows.append({**row, "evidence": evidence})
    return rows


def read_database_snapshot(db: Path, output: Path) -> list[dict]:
    # Opening the original mode=ro may still create/update its SHM in WAL mode.
    # Copy bytes first, never call sqlite3.connect on the source path.
    with tempfile.TemporaryDirectory(prefix="sqlite-snapshot-", dir=output) as directory:
        copy = Path(directory) / db.name
        shutil.copyfile(db, copy)
        wal = db.with_name(db.name + "-wal")
        if wal.exists():
            shutil.copyfile(wal, copy.with_name(copy.name + "-wal"))
        conn = sqlite3.connect(copy.as_uri() + "?mode=ro", uri=True)
        try:
            conn.execute("PRAGMA query_only=ON")
            rows = conn.execute("SELECT match_id,seq,type,at,command_id,data_json FROM events ORDER BY match_id,seq")
            return [{"match_id": m, "seq": s, "type": t, "at": a, "command_id": c,
                     "data": json.loads(d), "evidence": f"app/localdarts.db:events[{m},{s}]"}
                    for m, s, t, a, c, d in rows]
        finally:
            conn.close()


def classify(dart: dict, confirmation: dict | None = None) -> int:
    # A separately assessed provenance reference is required. The CLI supplies no
    # confirmations: raw ground_truth fields / clicks / acceptance cannot mint GT.
    if (confirmation and confirmation.get("independent") is True
            and confirmation.get("reference") and confirmation.get("scope") in ("segment", "position")):
        return 1
    if dart.get("correction_count", 0):
        return 2
    if dart.get("accepted") and not dart.get("removed") and dart.get("source") == "AUTOMATISCH":
        return 3
    return 4


def reduce_darts(events: list[dict]) -> list[dict]:
    darts, sequences = {}, set()
    for event in sorted(events, key=lambda e: (e["match_id"], e["seq"])):
        match_id, seq, kind, data = event["match_id"], event["seq"], event["type"], event["data"]
        if (match_id, seq) in sequences:
            raise ValueError(f"duplicate event sequence: {match_id}/{seq}")
        sequences.add((match_id, seq))
        key = (match_id, data.get("dart_id"))
        if kind == "DART_RECORDED":
            if key in darts:
                raise ValueError(f"duplicate dart: {key}")
            darts[key] = {"match_id": match_id, "dart_id": data["dart_id"], "visit_id": data["visit_id"],
                          "source": data["source"], "record_seq": seq, "command_id": event["command_id"],
                          "raw_segment": data["segment"], "raw_position_mm": data.get("position"),
                          "effective_segment": data["segment"], "corrected_position_mm": None,
                          "removed": False, "accepted": False, "correction_count": 0, "history": []}
        elif kind in ("DART_CORRECTED", "DART_CORRECTION_RESET", "DART_REMOVED", "DART_RESTORED"):
            if key not in darts:
                raise ValueError(f"unknown dart: {key}")
            dart = darts[key]
            dart["history"].append(event)
            if kind == "DART_CORRECTED":
                dart["correction_count"] += 1
                dart["effective_segment"] = data["segment"]
                dart["corrected_position_mm"] = data.get("position")
            elif kind == "DART_CORRECTION_RESET":
                dart["effective_segment"] = dart["raw_segment"]
                dart["corrected_position_mm"] = None
            else:
                dart["removed"] = kind == "DART_REMOVED"
        elif kind == "VISIT_FINALIZED":
            for dart in darts.values():
                if dart["match_id"] == match_id and dart["visit_id"] == data["visit_id"]:
                    dart["accepted"] = True
                    dart["acceptance"] = event
    for dart in darts.values():
        dart["classification"] = classify(dart)
    return list(darts.values())


def capture_events(capture: dict, events: list[dict]) -> list[dict]:
    context = capture.get("context") or {}
    if unbound_capture_reason(capture):
        return []  # Deliberately no time/position fallback, including for throw captures.
    command_id = context["command_prefix"] + str(capture["seq"])
    return [e for e in events if e["match_id"] == context["match_id"] and e["command_id"] == command_id]


def unbound_capture_reason(capture: dict) -> str | None:
    if capture.get("detection", {}).get("kind") == "reference_recapture":
        return "reference_recapture"
    context = capture.get("context") or {}
    if not context.get("match_id") or not context.get("command_prefix"):
        return "capture_without_game_binding"
    return None


def timestamp(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def utc(value) -> str:
    return datetime.fromtimestamp(timestamp(value), timezone.utc).isoformat().replace("+00:00", "Z")


def board_intervals(rows: list[dict]) -> list[dict]:
    observations = []
    previous_empty_binding = None
    darts_since_empty = 0
    for row in rows:
        message = row["message"]
        if row["direction"] != "output":
            continue
        if message["type"] == "dart":
            darts_since_empty += 1
        if message["type"] != "board":
            continue
        board = message["board"]
        kind = "board_change"
        if board == "LEER":
            kind = ("initial_confirmation" if previous_empty_binding is None else
                    "automatic_return" if darts_since_empty else "binding_repeat")
            previous_empty_binding = message.get("binding")
            darts_since_empty = 0
        observations.append({"at": row["at"], "board": board, "kind": kind,
                             "binding": message.get("binding"), "evidence": row["evidence"],
                             "worker_evidence": message.get("evidence"), "until_next_empty_s": None})
    for i, item in enumerate(observations):
        if item["board"] == "TEILENTNAHME":
            following = next((r for r in observations[i+1:] if r["board"] == "LEER"), None)
            if following:
                item["until_next_empty_s"] = timestamp(following["at"]) - timestamp(item["at"])
                item["next_empty_evidence"] = following["evidence"]
    return observations


def image_metrics(before: np.ndarray, after: np.ndarray) -> dict:
    if before.shape != after.shape:
        raise ValueError("image shape mismatch")
    gray_b = cv2.cvtColor(before, cv2.COLOR_BGR2GRAY)
    gray_a = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY)
    delta = gray_a.astype(np.float32) - gray_b.astype(np.float32)
    color_diff = cv2.absdiff(before, after).max(axis=2)
    # Half resolution, windowed whole-image phase correlation; darts, occlusion,
    # light and background can influence it. This is NOT a board pose estimate.
    size = (before.shape[1] // 2, before.shape[0] // 2)
    b = cv2.resize(gray_b, size, interpolation=cv2.INTER_AREA).astype(np.float32)
    a = cv2.resize(gray_a, size, interpolation=cv2.INTER_AREA).astype(np.float32)
    window = cv2.createHanningWindow(size, cv2.CV_32F)
    shift, response = cv2.phaseCorrelate(b, a, window)
    return {"gray_mean_before": float(gray_b.mean()), "gray_mean_after": float(gray_a.mean()),
            "gray_mean_delta": float(delta.mean()), "gray_median_delta": float(np.median(delta)),
            "gray_mean_absdiff": float(np.abs(delta).mean()),
            "color_max_absdiff_ge25_fraction": float((color_diff >= 25).mean()),
            "phase_shift_px": [float(s * 2) for s in shift], "phase_response": float(response)}


def roi_geometry(calibration, shape, radius_mm: float) -> dict:
    # Geometric support only, mirroring the existing circle/horizon guard. No
    # detection is run and no MachineConfig value is set or modified.
    angles = np.linspace(0, 2 * np.pi, 180, endpoint=False)
    ring = radius_mm * np.column_stack((np.sin(angles), np.cos(angles)))
    scale = calibration.homography[2]
    fallback = bool(np.any((ring @ scale[:2] + scale[2]) * scale[2] <= 0))
    mask = np.full(shape, 255, np.uint8) if fallback else np.zeros(shape, np.uint8)
    if not fallback:
        cv2.fillPoly(mask, [np.round(calibration.to_image(ring)).astype(np.int32)], 255)
    return {"radius_mm": radius_mm, "horizon_full_image_fallback": fallback,
            "area_px": cv2.countNonZero(mask), "image_fraction": cv2.countNonZero(mask) / mask.size}


def empty_diagnostics(value, path="") -> dict:
    found = {}
    if isinstance(value, dict):
        for key, item in value.items():
            name = f"{path}.{key}" if path else key
            if any(token in key.lower() for token in ("empty", "leer", "deviating")):
                found[name] = item
            else:
                found.update(empty_diagnostics(item, name))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            found.update(empty_diagnostics(item, f"{path}[{i}]"))
    return found


def check_completeness(source: Path, events: list[dict]) -> dict:
    """Cross-check all evidence before permitting any capture-to-dart assignment."""
    findings, assignments, manifests = [], Counter(), {}
    automatic_count = sum(e["type"] == "DART_RECORDED" and e["data"].get("source") == "AUTOMATISCH"
                          for e in events)

    def fail(code, evidence, **details):
        findings.append(dict(code=code, evidence=evidence, **details))

    def compare(expected, actual, evidence, fields, *, required=False):
        for field in fields:
            if (required or field in actual) and (field not in actual or actual[field] != expected.get(field)):
                fail("identity_conflict", evidence, field=field,
                     expected=expected.get(field), actual=actual.get(field))

    report_matches = {read_json(p)["match_id"] for p in inside(source, "app/reports").glob("*.json")}
    for match in sorted({e["match_id"] for e in events} - report_matches):
        fail("missing_report", "app/reports", match_id=match)
    for run in sorted(inside(source, "captures").iterdir()):
        if not run.is_dir():
            continue
        run_data = read_json(run / "run.json")
        compare(dict(run_id=run.name), run_data, str(run / "run.json"), ("run_id",))
        rows = read_journal(run / "events.jsonl", source)
        contexts = {}
        for row in rows:
            message = row["message"]
            if row["direction"] == "input" and "binding" in message:
                contexts[message["binding"]] = message.get("context", message)
        paths = sorted(run.glob("*/capture.json"))
        by_id = {}
        for path in paths:
            cap = read_json(path)
            manifests[path.parent.resolve()] = cap
            by_id.setdefault(cap["capture_id"], []).append((path, cap))
        for folder in sorted(run.iterdir()):
            if folder.is_dir() and folder.name != "calibration" and not (folder / "capture.json").is_file():
                fail("missing_manifest", str(folder / "capture.json"))
        for row in rows:
            ref = row["message"].get("capture_ref")
            if ref is None:
                continue
            ref_path = Path(ref["path"]).resolve() if ref.get("path") else None
            if ref_path is None or not ref_path.is_relative_to(run.resolve()):
                fail("identity_conflict", row["evidence"], field="capture_ref.path",
                     expected=str(run), actual=ref.get("path"))
                continue
            inside(source, ref_path.relative_to(source).as_posix())
            if not (ref_path / "capture.json").is_file():
                fail("missing_manifest", row["evidence"], capture_ref=ref)
            compare(dict(run_id=run.name, capture_id=ref_path.name), ref,
                    row["evidence"], ("run_id", "capture_id"), required=True)
            candidates = by_id.get(ref.get("capture_id"), [])
            if len(candidates) != 1:
                fail("capture_reference_not_unique", row["evidence"],
                     capture_ref=ref, count=len(candidates))
            for path, cap in candidates:
                compare(cap, ref, row["evidence"], ("run_id", "capture_id", "binding", "seq"), required=True)
                if ref_path != path.parent.resolve():
                    fail("identity_conflict", row["evidence"], field="capture_ref.path",
                         expected=str(path.parent), actual=ref["path"])
                compare(cap, row["message"], row["evidence"], ("binding", "seq"))
                compare(cap["context"], row["message"].get("context", {}), row["evidence"],
                        ("match_id", "visit_id", "command_prefix"))
        for path in paths:
            cap = read_json(path)
            evidence = path.relative_to(source).as_posix()
            compare(dict(run_id=run.name, capture_id=path.parent.name), cap, evidence,
                    ("run_id", "capture_id"))
            expected_id = f"binding-{cap['binding']}-seq-{cap['seq']}"
            if cap["capture_id"] != expected_id:
                fail("identity_conflict", evidence, field="capture_id", expected=expected_id,
                     actual=cap["capture_id"])
            refs = [r for r in rows if r["message"].get("capture_ref", {}).get("capture_id") == cap["capture_id"]]
            if not refs:
                fail("capture_without_journal", evidence)
            if not unbound_capture_reason(cap):
                compare(cap["context"], contexts.get(cap["binding"], {}), evidence,
                        ("match_id", "visit_id", "command_prefix"))
            matches = capture_events(cap, events)
            for event in matches:
                compare(cap["context"], event["data"], event["evidence"], ("visit_id",))
                compare(cap, event["data"], event["evidence"], ("run_id", "binding", "capture_id"))
                db_ref = event["data"].get("capture_ref")
                if db_ref is not None:
                    compare(cap, db_ref, event["evidence"], ("run_id", "capture_id", "binding", "seq"))
                    if "path" in db_ref and Path(db_ref["path"]).resolve() != path.parent.resolve():
                        fail("identity_conflict", event["evidence"], field="capture_ref.path",
                             expected=str(path.parent), actual=db_ref["path"])
                if event["type"] == "DART_RECORDED" and event["data"]["source"] == "AUTOMATISCH":
                    assignments[(event["match_id"], event["seq"])] += 1
    for event in events:
        if event["type"] != "DART_RECORDED" or event["data"]["source"] != "AUTOMATISCH":
            continue
        count = assignments[(event["match_id"], event["seq"])]
        if count != 1:
            fail("automatic_dart_without_capture" if count == 0 else "multiple_capture_assignment",
                 event["evidence"], count=count)
    return dict(status="error" if findings else "ok", findings=findings,
                manifests=len(manifests), automatic_darts=automatic_count, assignments=sum(assignments.values()))


def audit(source: Path, output: Path) -> dict:
    from localdarts_vision.calibration import load_calibration

    source, output = source.resolve(), output.resolve()
    validate_roots(source, output)
    before_inventory = inventory(source)
    output.mkdir(parents=True, exist_ok=True)
    events = read_database_snapshot(inside(source, "app/localdarts.db"), output)
    completeness = check_completeness(source, events)
    if completeness["status"] != "ok":
        write_json(output / "summary.json", dict(status="error", completeness=completeness,
                   source_bytes_unchanged=before_inventory == inventory(source)))
        raise ValueError("audit evidence check failed; see summary.json completeness")
    darts = reduce_darts(events)
    dart_by_event = {(d["match_id"], d["record_seq"]): d for d in darts}
    reports = []
    for path in sorted(inside(source, "app/reports").glob("*.json")):
        report = read_json(path)
        db_events = [{k: e[k] for k in ("seq", "type", "at", "command_id", "data")}
                     for e in events if e["match_id"] == report["match_id"]]
        reports.append({"file": path.relative_to(source).as_posix(), "match_id": report["match_id"],
                        "events_equal_database": report["events"] == db_events,
                        "database_only_sequences": [e["seq"] for e in db_events
                                                    if e["seq"] not in {r["seq"] for r in report["events"]}],
                        "report_only_sequences": [e["seq"] for e in report["events"]
                                                  if e["seq"] not in {r["seq"] for r in db_events}],
                        "event_count": len(report["events"]), "result_status": report["result"]["status"]})
        write_json(output / "raw" / path.name, report)
    write_json(output / "raw/database_events.json", events)
    all_journal, captures, runs, timeline = [], [], [], []
    for run in sorted(inside(source, "captures").iterdir()):
        if not run.is_dir():
            continue
        run_data = read_json(inside(source, f"captures/{run.name}/run.json"))
        rows = read_journal(run / "events.jsonl", source)
        all_journal.extend(rows)
        boards = board_intervals(rows)
        run_captures = []
        for rel, expected in run_data["calibration_files"].items():
            path = inside_folder(source, run, rel)
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"calibration hash mismatch: {path}")
        paths = sorted(run.glob("*/capture.json"), key=lambda p: read_json(p)["seq"])
        for path in paths:
            cap = read_json(path)
            evidence = path.relative_to(source).as_posix()
            matches = capture_events(cap, events)
            recorded = [e for e in matches if e["type"] == "DART_RECORDED"]
            if len(recorded) > 1:
                raise ValueError(f"duplicate scoring for capture: {evidence}")
            dart = dart_by_event[(recorded[0]["match_id"], recorded[0]["seq"])] if recorded else None
            refs = [r for r in rows if r["message"].get("capture_ref", {}).get("capture_id") == cap["capture_id"]]
            output_rows = [r for r in refs if r["direction"] == "output" and r["message"]["type"] == "dart"]
            capture_rows = [r for r in refs if r["direction"] == "capture"]
            metrics, geometry = {}, {}
            for cid in sorted(cap["frames"]["before"]):
                images = {}
                for kind in ("before", "after"):
                    frame = cap["frames"][kind][cid]
                    image_path = inside_folder(source, path.parent, frame["file"])
                    raw = image_path.read_bytes()
                    if hashlib.sha256(raw).hexdigest() != frame["sha256"]:
                        raise ValueError(f"frame hash mismatch: {image_path}")
                    images[kind] = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    if images[kind] is None or list(images[kind].shape) != frame["shape"]:
                        raise ValueError(f"frame decode/shape mismatch: {image_path}")
                metrics[cid] = image_metrics(images["before"], images["after"])
                calibration = load_calibration(hashed_board(source, run, run_data, cid))
                if cid in cap["compensation"]:
                    calibration = replace(calibration, homography=np.asarray(cap["compensation"][cid]["homography"]))
                geometry[cid] = [roi_geometry(calibration, images["before"].shape[:2], radius)
                                 for radius in (190.0, 350.0)]
            start = timestamp(cap["captured_at"])
            next_dart = next((r for r in rows if r["direction"] == "output" and r["message"]["type"] == "dart"
                              and timestamp(r["at"]) > start and r not in output_rows), None)
            end = timestamp(next_dart["at"]) if next_dart else float("inf")
            record = {"run_id": cap["run_id"], "capture_id": cap["capture_id"], "evidence": evidence,
                      "captured_at": cap["captured_at"], "manifest": cap,
                      "classification": dart["classification"] if dart else 4,
                      "not_comparable_reason": unbound_capture_reason(cap),
                      "dart_id": dart["dart_id"] if dart else None, "dart_outcome": dart,
                      "game_events": matches, "journal_evidence": [r["evidence"] for r in refs],
                      "output_count": len(output_rows),
                      "dispositions": [r["message"].get("disposition") for r in capture_rows],
                      "following_boards_until_next_detection": [b for b in boards if start <= timestamp(b["at"]) < end],
                      "image_metrics": metrics, "roi_geometry_only": geometry,
                      "stored_empty_diagnostics": empty_diagnostics(cap)}
            captures.append(record)
            run_captures.append(record)
            timeline.append({"at": utc(cap["captured_at"]), "source": "capture", "evidence": evidence,
                             "run_id": run.name, "data": {"capture_id": cap["capture_id"], "seq": cap["seq"]}})
        metrics_summary = {}
        for cid in run_data["camera_ids"]:
            values = [c["image_metrics"][cid] for c in run_captures]
            if not values:
                continue
            brightness = [v["gray_mean_delta"] for v in values]
            shift = [np.linalg.norm(v["phase_shift_px"]) for v in values]
            metrics_summary[cid] = {"gray_mean_delta_min_median_max": [float(f(brightness))
                                                                    for f in (np.min, np.median, np.max)],
                                    "phase_shift_magnitude_median_max_px": [float(np.median(shift)), float(max(shift))],
                                    "phase_response_min": min(v["phase_response"] for v in values)}
        runs.append({"run_id": run.name, "manifest": run_data, "journal_lines": len(rows),
                     "captures": len(run_captures), "boards": boards,
                     "image_metrics_summary": metrics_summary,
                     "journal_types": dict(Counter(r["message"]["type"] for r in rows)),
                     "classifications": {k: sum(c["classification"] == k for c in run_captures) for k in CLASSES}})
    for row in all_journal:
        timeline.append({"at": utc(row["at"]), "source": "worker", "evidence": row["evidence"], "data": row})
    for event in events:
        timeline.append({"at": utc(event["at"]), "source": "database", "evidence": event["evidence"], "data": event})
    timeline.sort(key=lambda r: (timestamp(r["at"]), r["source"], r["evidence"]))
    # Compare semantic duplicate evidence; proximity alone never proves duplicate throws.
    duplicate_commands = Counter((e["match_id"], e["command_id"]) for e in events if e["type"] == "DART_RECORDED")
    after_inventory = inventory(source)
    if before_inventory != after_inventory:
        raise ValueError("source changed during audit; results must not be used")
    summary = {"schema": "localdarts.pk16-audit/1", "source": str(source), "classes": CLASSES,
               "status": "ok", "completeness": completeness,
               "source_files": len(before_inventory), "source_bytes_unchanged": True,
               "captures": len(captures),
               "unbound_capture_classes": dict(Counter(c["not_comparable_reason"] for c in captures
                                                        if c["not_comparable_reason"])),
               "capture_classifications": {k: sum(c["classification"] == k for c in captures) for k in CLASSES},
               "dart_classifications": {k: sum(d["classification"] == k for d in darts) for k in CLASSES},
               "database_event_types": dict(Counter(e["type"] for e in events)),
               "recorded_darts": len(darts), "manually_added_darts": sum(d["source"] == "MANUELL" for d in darts),
               "corrected_distinct_darts": sum(d["correction_count"] > 0 for d in darts),
               "removed_final": sum(d["removed"] for d in darts),
               "duplicate_recorded_commands": [{"match_id": m, "command_id": c, "count": n}
                                               for (m, c), n in duplicate_commands.items() if n > 1],
               "undetected_physical_throws": None, "physical_duplicate_throws": None,
               "reports": reports, "timeline_entries": len(timeline), "runs": runs,
               "environment": {"python": platform.python_version(), "platform": platform.platform(),
                               "opencv": cv2.__version__, "numpy": np.__version__,
                               "tool_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}}
    write_json(output / "source_manifest.json", before_inventory)
    write_json(output / "raw/worker_journals.json", all_journal)
    write_json(output / "captures.json", captures)
    write_json(output / "darts.json", darts)
    write_json(output / "summary.json", summary)
    with (output / "timeline.jsonl").open("w", encoding="utf-8") as stream:
        for item in timeline:
            stream.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path.home() / "LocalDartsData" / "live501")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[2] / ".local" / "pk16")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    summary = audit(args.source, args.out)
    print(f"PK-16a: {summary['captures']} Captures, {summary['recorded_darts']} gewertete Darts; "
          f"Klassen {summary['capture_classifications']}; Quellen unverändert. Ausgabe: {args.out.resolve()}")


if __name__ == "__main__":
    main()
