"""Read-only, paired-frame replay of live501 captures. See docs/m3/PK-16j-replay-werkzeug.md.

No camera access, database connection, detector tuning or writes to input directories.
The temporal worker gates cannot be replayed from two still images; _evaluate is
called on reconstructed state, with the current source tree's default MachineConfig.
"""
from __future__ import annotations

import argparse
from collections import Counter
import dataclasses
from enum import Enum
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import time

import cv2
import numpy as np

from localdarts_vision.calibration import load_calibration
from localdarts_vision.detection import DartDetected, DetectionMachine, MachineConfig
from localdarts_vision.detection.fuse import fuse

CAMERAS = ("S15", "S16", "S20")
FIELD = "bestaetigt_feld_korrigiert"
POSITION = "bestaetigt_lage_korrigiert"
IMPLICIT = "implizit_bestaetigt"
ACCEPTED = "akzeptiert_unbestaetigt"
NC = "nicht_vergleichbar"
CLASSES = (FIELD, POSITION, IMPLICIT, ACCEPTED, NC)
DEVIATIONS = [
    "Paired stills: no feed/motion/settle/freshness/identity/hand/takeout gates; calls DetectionMachine._evaluate.",
    "Initial fixed detection reference = first throw's before in session; current empty = first before per visit.",
    "Base = archived before; known darts retained within visit from replay, cleared at visit boundary.",
    "Compensation homography restored from capture, not re-estimated from possibly occupied stills.",
    "Ablation uses only selected calibrations/images in machine; omitted cameras are absent observations, never black images. "
    "Live feed with a missing configured camera locks (bilder_fehlen); this is detection ablation, not live outage simulation.",
]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def plain(value):
    if dataclasses.is_dataclass(value):
        return plain(dataclasses.asdict(value))
    if isinstance(value, Enum):
        return value.name
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, np.generic):
        return plain(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def write_json(path, value):
    Path(path).write_text(json.dumps(plain(value), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                          encoding="utf-8")


def safe_child(root, relative):
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or any("holdout" in p.lower() for p in path.parts):
        raise ValueError(f"unsafe input path: {path}")
    return path


def validate_output(output, *inputs):
    output = Path(output).resolve()
    for source in inputs:
        source = Path(source).resolve()
        if output.is_relative_to(source) or source.is_relative_to(output):
            raise ValueError("source/calibration/output overlap forbidden")
    if output.exists():
        raise ValueError(f"output must be a new directory: {output}")


def digest(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def inventory(root):
    root = Path(root).resolve()
    def fail(exc):
        raise exc
    result = {}
    for directory, _, files in os.walk(root, onerror=fail):
        for name in sorted(files):
            path = safe_child(root, Path(directory, name).relative_to(root))
            result[path.relative_to(root).as_posix()] = digest(path)
    return result


def camera_selection(value):
    cameras = value.split(",") if isinstance(value, str) else list(value)
    if not cameras or len(set(cameras)) != len(cameras) or set(cameras) - set(CAMERAS):
        raise ValueError("cameras must be a nonempty unique subset of S15,S16,S20")
    return tuple(c for c in CAMERAS if c in cameras)


def load_rules(path):
    rules = read_json(path)
    if rules.get("schema") != "localdarts.pk16j-truth-rules/1":
        raise ValueError("unsupported truth rules schema")
    for item in [rules.get("default"), *(v.get("rule") for v in rules.get("matches", {}).values())]:
        if item not in ("accepted_unconfirmed", "implicit_checked"):
            raise ValueError("invalid truth rule")
    for item in rules.get("matches", {}).values():
        if item["rule"] == "implicit_checked" and not item.get("evidence"):
            raise ValueError("implicit rule requires evidence")
    return rules


def truth_for(dart, rule):
    """Result state determines final correction; history alone is not final truth."""
    if dart.get("source") != "AUTOMATISCH":
        return dict(truth_class=NC, truth_reason="manuell_eingegeben", truth=None)
    if dart.get("removed"):
        return dict(truth_class=NC, truth_reason="dart_entfernt", truth=None)
    if dart.get("corrected"):
        cls = FIELD if dart["raw_segment"] != dart["segment"] else POSITION
        return dict(truth_class=cls, truth_reason=None,
                    truth=dict(segment=dart["segment"], position_mm=dart.get("corrected_position"),
                               position_kind="user_click", tolerance_mm=None))
    if rule == "implicit_checked":
        # Visual acceptance supplies a field reference, not a measured position.
        return dict(truth_class=IMPLICIT, truth_reason="sichtpruefung_toleranz_unbekannt",
                    truth=dict(segment=dart["segment"], position_mm=None,
                               position_kind="visual_acceptance", tolerance_mm=None))
    return dict(truth_class=ACCEPTED, truth_reason="unkorrigiert_ist_keine_wahrheit", truth=None)


def no_truth(reason):
    return dict(truth_class=NC, truth_reason=reason, truth=None)


def associate(cap, reports):
    """Only match+command_id then dart_id. Never time or position fallback."""
    context = cap.get("context") or {}
    base = dict(match_id=context.get("match_id"), visit_id=context.get("visit_id"), dart_id=None,
                join_method=None, report_evidence=None, correction_events=[])
    if cap.get("detection", {}).get("kind") == "reference_recapture":
        return dict(base, **no_truth("leerbild_neuaufnahme"))
    if "board" in cap.get("detection", {}):
        return dict(base, **no_truth("boardzustand_kein_wurf"))
    if not context.get("match_id") or not context.get("command_prefix"):
        return dict(base, **no_truth("capture_ohne_spielbindung_command_prefix"))
    report = reports.get(context["match_id"])
    if report is None:
        return dict(base, **no_truth("kein_bericht"))
    command = context["command_prefix"] + str(cap["seq"])
    events = [e for e in report.get("events", []) if e["type"] == "DART_RECORDED"
              and e.get("command_id") == command]
    if len(events) != 1:
        return dict(base, **no_truth("keine_eindeutige_command_zuordnung"))
    event = events[0]
    darts = [d for d in report["result"]["darts"] if d["dart_id"] == event["data"]["dart_id"]]
    if len(darts) != 1 or event["data"].get("visit_id") != context.get("visit_id"):
        return dict(base, **no_truth("dart_oder_visit_widerspruch"))
    dart = darts[0]
    if (dart.get("position") != event["data"].get("position")
            or dart.get("raw_segment") != event["data"].get("segment")):
        return dict(base, **no_truth("bericht_record_widerspruch"))
    base.update(dart_id=dart["dart_id"], join_method="match_id+command_id+dart_id",
                report_evidence=f"app/reports/{context['match_id']}.json:events[seq={event['seq']}]",
                record_event=event,
                correction_events=[e for e in report["events"] if e["data"].get("dart_id") == dart["dart_id"]
                                   and e["type"] in ("DART_CORRECTED", "DART_CORRECTION_RESET",
                                                     "DART_REMOVED", "DART_RESTORED")],
                live=dict(segment=dart["raw_segment"], position_mm=dart.get("position")),
                final_report_dart=dart)
    return base


def frames_for(source, folder, cap, cameras):
    frames = {}
    for kind in ("before", "after"):
        frames[kind] = {}
        for cid in cameras:
            meta = cap["frames"][kind][cid]
            path = safe_child(folder, meta["file"])
            safe_child(source, path.relative_to(source))
            if digest(path) != meta["sha256"]:
                raise ValueError(f"frame hash mismatch: {path}")
            image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            if image is None or list(image.shape) != meta["shape"]:
                raise ValueError(f"frame decode/shape mismatch: {path}")
            frames[kind][cid] = image
    return frames


class PairReplay:
    """Adapter around the current machine evaluation, intentionally no copied detector logic."""
    def __init__(self, calibrations):
        self.calibrations = calibrations
        self.machine = None
        self.visit = None
        self.fixed_empty = None

    def evaluate(self, before, after, cap):
        used = {}
        for cid, calibration in self.calibrations.items():
            entry = cap.get("compensation", {}).get(cid)
            if entry is None:
                raise ValueError(f"missing archived compensation: {cid}")
            used[cid] = dataclasses.replace(calibration, homography=np.asarray(entry["homography"], float))
        visit = ((cap.get("context") or {}).get("match_id"), (cap.get("context") or {}).get("visit_id"),
                 cap.get("binding"))
        if self.fixed_empty is None:
            self.fixed_empty = {c: f.copy() for c, f in before.items()}
        if self.machine is None or visit != self.visit:
            self.machine = DetectionMachine(used)
            self.machine.set_empty_reference(before)
            self.machine._detection_empty = self.fixed_empty
            self.visit = visit
        machine = self.machine
        machine._calibrations = used
        machine._base = before
        machine._base_bounds = {c: machine._bounds(c, image) for c, image in before.items()}
        machine._current = after
        machine._empty_masks = {}
        machine._empty_checks = {}
        machine._disturbed = False
        events = []
        start = time.perf_counter()
        machine._evaluate(float(cap.get("after_at", cap["seq"])), events)
        elapsed = (time.perf_counter() - start) * 1000
        darts = [event.dart for event in events if isinstance(event, DartDetected)]
        if darts:
            result = plain(darts[0])
            result["emitted"] = True
        else:
            # Observations remain useful when a machine gate suppresses the result;
            # keep diagnostic fusion explicitly separate from an emitted position.
            observations = tuple(machine._observe_remaining(c, after[c]) for c in used)
            diagnostic = plain(fuse(machine._agreeing_tips(observations), machine._config.detection))
            result = dict(x_mm=None, y_mm=None, segment=None, quality="KEIN_TREFFER", used_cameras=[],
                          spread_mm=None, reason="machine_no_dart", observations=diagnostic["observations"],
                          diagnostic_fusion=diagnostic, emitted=False,
                          board_evidence=machine._board_evidence)
        result["position_mm"] = [result["x_mm"], result["y_mm"]] if result["x_mm"] is not None else None
        return result, elapsed


def stats(values):
    return dict(n=len(values), median=float(np.median(values)) if values else None,
                p90=float(np.percentile(values, 90)) if values else None,
                max=max(values) if values else None)


def summarize(rows):
    result = {}
    for cls in CLASSES:
        selected = [r for r in rows if r["truth_class"] == cls]
        correct = wrong = secure = false_secure = gross = 0
        false_secure_ids, gross_ids = [], []
        errors, runtimes, no_position, no_field_truth, no_position_truth = [], [], [], [], []
        reasons, cameras = Counter(), Counter()
        for row in selected:
            prediction = row.get("replay") or {}
            truth = row.get("truth") or {}
            position = prediction.get("position_mm")
            segment = prediction.get("segment")
            is_secure = prediction.get("quality") == "SICHER"
            secure += is_secure
            if row.get("runtime_ms") is not None:
                runtimes.append(row["runtime_ms"])
            if truth.get("segment") is not None:
                correct += segment == truth["segment"]
                wrong += segment != truth["segment"]
                false_secure += is_secure and segment != truth["segment"]
                if is_secure and segment != truth["segment"]:
                    false_secure_ids.append(row["id"])
            else:
                no_field_truth.append(row["id"])
            if position is None:
                no_position.append(row["id"])
            if truth.get("position_mm") is None:
                no_position_truth.append(row["id"])
            elif position is not None:
                error = math.dist(position, truth["position_mm"])
                errors.append(error)
                gross += error > 50
                if error > 50:
                    gross_ids.append(row["id"])
            for observation in prediction.get("observations", []):
                reasons[f"{observation['camera_id']}:{observation['reason']}"] += 1
            for cid in prediction.get("used_cameras", []):
                cameras[cid] += 1
        result[cls] = dict(n=len(selected), field_correct=correct, field_wrong=wrong,
                           position_error_mm=stats(errors), gross_over_50mm=gross,
                           secure=secure, false_secure=false_secure, runtime_ms=stats(runtimes),
                           false_secure_ids=false_secure_ids, gross_over_50mm_ids=gross_ids,
                           used_cameras=dict(cameras), camera_reasons=dict(reasons),
                           missing_position=no_position, missing_field_truth=no_field_truth,
                           missing_position_truth=no_position_truth)
    return result


def live_difference(row):
    live, replay = row.get("live"), row.get("replay")
    if live is None or replay is None:
        return None
    old, new = live.get("position_mm"), replay.get("position_mm")
    distance = math.dist(old, new) if old is not None and new is not None else None
    field_changed = live["segment"] != replay["segment"]
    position_changed = (old is None) != (new is None) or (distance is not None and distance > 1e-6)
    archived = row.get("archived_detection") or {}
    old_observations = {o["camera_id"]: o for o in archived.get("observations", [])}
    deltas = []
    for observation in replay.get("observations", []):
        previous = old_observations.get(observation["camera_id"], {})
        deltas.append(dict(camera_id=observation["camera_id"],
                           area_delta_px=observation.get("area_px", 0) - previous.get("area_px", 0),
                           reason_live=previous.get("reason"), reason_replay=observation["reason"]))
    return dict(field_changed=field_changed, position_changed=position_changed, distance_mm=distance,
                camera_deltas=deltas,
                quality_live=archived.get("quality"), quality_replay=replay.get("quality"),
                explanation=("fixed_detection_empty/startup and renewed empty frames are not archived; "
                             "reconstructed references change vanished-pixel cleaning and known-dart masks"
                             if field_changed or position_changed else "reproduced_within_1e-6mm"))


def run(source, calibration, output, sessions=(), cameras=CAMERAS, rules_path=None, *,
        adapter_type=PairReplay, deviations=DEVIATIONS):
    source, calibration, output = map(lambda p: Path(p).resolve(), (source, calibration, output))
    validate_output(output, source, calibration)
    cameras = camera_selection(cameras)
    rules_path = Path(rules_path) if rules_path else Path(__file__).with_name("pk16j_truth_rules.json")
    rules = load_rules(rules_path)
    before_inventory, calibration_inventory = inventory(source), inventory(calibration)
    calibrations = {cid: load_calibration(safe_child(calibration, f"{cid}/board.json")) for cid in cameras}
    reports = {}
    for path in sorted(safe_child(source, "app/reports").glob("*.json")):
        report = read_json(path)
        if report["match_id"] in reports:
            raise ValueError("duplicate report match")
        reports[report["match_id"]] = report
    runs = [p for p in sorted(safe_child(source, "captures").iterdir()) if p.is_dir()
            and (not sessions or any(p.name.startswith(prefix) for prefix in sessions))]
    for prefix in sessions:
        if not any(p.name.startswith(prefix) for p in runs):
            raise ValueError(f"no session matches {prefix}")
    rows, covered, selected_matches, calibration_checks = [], set(), set(), []
    for session in runs:
        manifest_path = safe_child(session, "run.json")
        manifest = read_json(manifest_path) if manifest_path.exists() else {}
        calibration_checks.append(dict(session=session.name, cameras={cid: dict(
            configured_sha256=digest(calibration / cid / "board.json"),
            archived_sha256=manifest.get("calibration_files", {}).get(f"calibration/{cid}/board.json"),
            matches=digest(calibration / cid / "board.json") == manifest.get("calibration_files", {}).get(
                f"calibration/{cid}/board.json")) for cid in cameras}))
        adapter = adapter_type(calibrations)
        journal_path = session / "events.jsonl"
        journal = [dict(read_json_line=json.loads(line), line=i) for i, line in
                   enumerate(journal_path.read_text(encoding="utf-8").splitlines(), 1)] if journal_path.exists() else []
        paths = sorted(session.glob("*/capture.json"), key=lambda p: (read_json(p)["seq"], p.as_posix()))
        for path in paths:
            cap = read_json(path)
            association = associate(cap, reports)
            match = association["match_id"]
            if match:
                selected_matches.add(match)
            rule = rules["matches"].get(match, {"rule": rules["default"], "dataset": session.name})
            row = dict(id=f"{session.name}/{path.parent.name}", session=session.name,
                       capture_path=str(path.parent), capture_id=cap["capture_id"], seq=cap["seq"],
                       dataset=rule.get("dataset", session.name), **association)
            row["truth_rule"] = rule
            row["camera_inputs"] = {cid: "selected" if cid in cameras else "ablation_omitted" for cid in CAMERAS}
            if "truth_class" not in row:
                row.update(truth_for(row["final_report_dart"], rule["rule"]))
                covered.add((match, row["dart_id"]))
            refs = [e for e in journal if e["read_json_line"].get("message", {}).get("capture_ref", {}).get(
                "capture_id") == cap["capture_id"]]
            row["journal_evidence"] = [f"captures/{session.name}/events.jsonl:{e['line']}" for e in refs]
            row["archived_detection"] = cap.get("detection")
            row["replay"], row["runtime_ms"] = None, None
            # Unbound throw captures still get detection replay; reference recapture is no throw.
            if cap.get("detection", {}).get("kind") != "reference_recapture" and "board" not in cap.get("detection", {}):
                try:
                    frames = frames_for(source, path.parent, cap, cameras)
                    row["replay"], row["runtime_ms"] = adapter.evaluate(frames["before"], frames["after"], cap)
                    row["replay"]["omitted_cameras"] = [c for c in CAMERAS if c not in cameras]
                except (ValueError, KeyError, OSError, cv2.error) as exc:
                    row["replay_error"] = f"{type(exc).__name__}: {exc}"
                    row["replay_status"] = "replay_input_error"
            row["live_difference"] = live_difference(row)
            rows.append(row)
        print(f"{session.name}: {len(paths)} captures", flush=True)
    # Report-only darts (including manual additions) must remain visible.
    for match, report in sorted(reports.items()):
        if sessions and match not in selected_matches:
            continue
        for dart in report.get("result", {}).get("darts", []):
            if (match, dart["dart_id"]) in covered:
                continue
            rows.append(dict(id=f"report/{match}/{dart['dart_id']}", session=None, match_id=match,
                             visit_id=dart.get("visit_id"), dart_id=dart["dart_id"], capture_path=None,
                             dataset=rules["matches"].get(match, {}).get("dataset", "report_only"),
                             replay=None, runtime_ms=None, final_report_dart=dart,
                             **no_truth("manuell_eingegeben" if dart.get("source") != "AUTOMATISCH"
                                        else "bericht_dart_ohne_capture")))
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate replay row identity")
    unchanged = before_inventory == inventory(source) and calibration_inventory == inventory(calibration)
    if not unchanged:
        raise ValueError("source/calibration changed during replay; refusing result")
    root = Path(__file__).resolve().parents[2]
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    code_files = [*sorted((root / "vision/src/localdarts_vision/detection").glob("*.py")),
                  root / "vision/src/localdarts_vision/live.py", Path(__file__)]
    summary = dict(schema="localdarts.pk16j-replay/1", source=str(source), calibration=str(calibration),
                   source_unchanged=unchanged, cameras=cameras, sessions=[p.name for p in runs],
                   git_head=git, code_sha256={p.relative_to(root).as_posix(): digest(p) for p in code_files},
                   environment=dict(python=platform.python_version(), opencv=cv2.__version__, numpy=np.__version__),
                   machine_config=plain(MachineConfig()), deviations=deviations, truth_rules=rules,
                   calibration_checks=calibration_checks,
                   rows=len(rows), by_truth_class=summarize(rows),
                   replay_errors=[dict(id=r["id"], error=r["replay_error"]) for r in rows if r.get("replay_error")],
                   by_dataset={d: summarize([r for r in rows if r["dataset"] == d])
                               for d in sorted({r["dataset"] for r in rows})},
                   non_comparable=[dict(id=r["id"], reason=r["truth_reason"]) for r in rows if r["truth_class"] == NC],
                   live_differences=[dict(id=r["id"], **r["live_difference"]) for r in rows
                                     if r.get("live_difference") and (r["live_difference"]["field_changed"]
                                                                      or r["live_difference"]["position_changed"])])
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "summary.json", summary)
    write_json(output / "source_manifest.json", dict(source=before_inventory, calibration=calibration_inventory))
    with (output / "darts.jsonl").open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(plain(row), ensure_ascii=False, allow_nan=False) + "\n")
    (output / "summary.md").write_text(markdown(summary["by_truth_class"]), encoding="utf-8")
    return summary


def markdown(classes):
    lines = ["| Wahrheitsklasse | n | Feld richtig | falsch/fehlend | Lage Median/P90/Max mm | SICHER | falsch SICHER | >50 mm | Laufzeit Median ms |",
             "|---|---:|---:|---:|---|---:|---:|---:|---:|"]
    fmt = lambda v: "–" if v is None else f"{v:.3f}"
    for cls, value in classes.items():
        pos = value["position_error_mm"]
        lines.append(f"| {cls} | {value['n']} | {value['field_correct']} | {value['field_wrong']} | "
                     f"{' / '.join(fmt(pos[k]) for k in ('median', 'p90', 'max'))} | {value['secure']} | "
                     f"{value['false_secure']} | {value['gross_over_50mm']} | {fmt(value['runtime_ms']['median'])} |")
    return "\n".join(lines) + "\n"


def load_rows(folder):
    rows = [json.loads(line) for line in (Path(folder) / "darts.jsonl").read_text(encoding="utf-8").splitlines()]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate dart identities in run")
    return {r["id"]: r for r in rows}


def compare_rows(a, b):
    """Compare replay A with replay B, never either replay with historical Live.

    Position presence and field changes are observable even without shared truth.
    Accuracy transitions require identical truth in both rows. Per-run statistics
    include each run's complete capture set under that run's own truth policy.
    """
    details = []
    for identity in sorted(a.keys() | b.keys()):
        old, new = a.get(identity), b.get(identity)
        pa, pb = (old or {}).get("replay") or {}, (new or {}).get("replay") or {}
        xa, xb = pa.get("position_mm"), pb.get("position_mm")
        fa, fb = pa.get("segment"), pb.get("segment")
        ta, tb = (old or {}).get("truth") or {}, (new or {}).get("truth") or {}
        same_truth = (old is not None and new is not None and old["truth_class"] == new["truth_class"]
                      and old.get("truth") == new.get("truth"))
        judged = same_truth and old["truth_class"] != NC and ta.get("segment") is not None
        field_changed = fa is not None and fb is not None and fa != fb
        item = dict(id=identity, truth_class_a=(old or {}).get("truth_class"),
                    truth_class_b=(new or {}).get("truth_class"), field_a=fa, field_b=fb,
                    field_changed=field_changed, field_change_judged=bool(judged),
                    lost=xa is not None and xb is None, additional=xa is None and xb is not None,
                    position_delta_mm=math.dist(xa, xb) if xa is not None and xb is not None else None,
                    error_a_mm=math.dist(xa, ta["position_mm"]) if xa is not None and ta.get("position_mm") else None,
                    error_b_mm=math.dist(xb, tb["position_mm"]) if xb is not None and tb.get("position_mm") else None)
        if old is None or new is None:
            item.update(status="fehlt_in_a" if old is None else "fehlt_in_b", truth_class=(old or new)["truth_class"])
        elif not same_truth:
            item.update(status="wahrheit_nicht_vergleichbar", truth_class=NC)
        else:
            cls, truth = old["truth_class"], ta
            if cls == NC:
                status = NC
            elif truth.get("segment") is None:
                status = "feldwechsel_unbestaetigt" if field_changed else "unveraendert_unbestaetigt"
            else:
                ca, cb = fa == truth["segment"], fb == truth["segment"]
                status = "repariert" if not ca and cb else "verschlechtert" if ca and not cb else "unveraendert"
            item.update(status=status, truth_class=cls)
        details.append(item)
    return dict(schema="localdarts.pk16j-compare/1", a=summarize(list(a.values())), b=summarize(list(b.values())),
                counts=dict(Counter(d["status"] for d in details)),
                by_truth_class={cls: dict(Counter(d["status"] for d in details if d["truth_class"] == cls)) for cls in CLASSES},
                lost=sum(d.get("lost", False) for d in details), additional=sum(d.get("additional", False) for d in details),
                lost_ids=[d["id"] for d in details if d["lost"]],
                additional_ids=[d["id"] for d in details if d["additional"]],
                field_change_ids=[d["id"] for d in details if d["field_changed"]],
                unjudged_field_change_ids=[d["id"] for d in details if d["field_changed"] and not d["field_change_judged"]],
                capture_sets=dict(a=len(a), b=len(b), shared=len(a.keys() & b.keys()),
                                  only_a=sorted(a.keys() - b.keys()), only_b=sorted(b.keys() - a.keys())),
                comparison_basis="replay_a_vs_replay_b",
                details=details)


def comparison_metadata(a, b):
    """Read provenance only from run artifacts; no access to the original source."""
    summaries, manifests, warnings = {}, {}, []
    for label, folder in (("a", a), ("b", b)):
        summary_path = Path(folder) / "summary.json"
        summaries[label] = read_json(summary_path) if summary_path.exists() else {}
        manifest_path = Path(folder) / "source_manifest.json"
        manifests[label] = read_json(manifest_path) if manifest_path.exists() else {}
        missing = [key for key in ("source", "calibration", "truth_rules", "cameras")
                   if key not in summaries[label]]
        if missing:
            warnings.append(dict(code="missing_metadata", message=f"Lauf {label.upper()}: fehlend {', '.join(missing)}"))
    for key in ("source", "calibration", "truth_rules"):
        left, right = summaries["a"].get(key), summaries["b"].get(key)
        if left != right:
            warnings.append(dict(code=f"different_{key}",
                                 message=f"Unterschiedliche {key} in Lauf A und B; Qualitätsänderungen nur eingeschränkt vergleichbar."))
    for key in ("source", "calibration"):
        left, right = manifests["a"].get(key), manifests["b"].get(key)
        if left != right:
            warnings.append(dict(code=f"different_{key}_content",
                                 message=f"Unterschiedliche oder einseitig fehlende {key}-Inhaltsmanifeste."))
    metadata = {label: dict(path=str(Path(folder).resolve()),
                            **{key: summaries[label].get(key) for key in
                               ("cameras", "source", "calibration", "truth_rules", "git_head")})
                for label, folder in (("a", a), ("b", b))}
    # Camera ordering is immaterial; different sets are a supported ablation.
    metadata["camera_selection_differs"] = (set(summaries["a"].get("cameras") or []) !=
                                             set(summaries["b"].get("cameras") or []))
    return metadata, warnings


def comparison_markdown(result):
    md = ("Vergleich ausschließlich Replay A → Replay B. Repariert/verschlechtert wird aus den beiden "
          "Replay-Feldern gegen gemeinsame Wahrheit berechnet; historische Live-Ergebnisse werden niemals verwendet.\n\n")
    md += "| Lauf | Kameras | Quelle | Kalibrierung |\n|---|---|---|---|\n"
    for label in ("a", "b"):
        meta = result["metadata"][label]
        md += f"| {label.upper()} | {','.join(meta['cameras'] or []) or 'unbekannt'} | {meta['source']} | {meta['calibration']} |\n"
    if result["metadata"]["camera_selection_differs"]:
        md += "\nUnterschiedliche Kameraauswahl (Ablationsvergleich).\n"
    for warning in result["warnings"]:
        md += f"\n**WARNUNG {warning['code']}:** {warning['message']}\n"
    sets = result["capture_sets"]
    md += (f"\nCapture-Mengen: A {sets['a']}, B {sets['b']}, gemeinsam {sets['shared']}, "
           f"nur A {len(sets['only_a'])}, nur B {len(sets['only_b'])}.\n\n")
    md += ("| Gesamtzähler | Anzahl |\n|---|---:|\n"
           f"| Verlorene Treffer | {result['lost']} |\n| Zusätzliche Treffer | {result['additional']} |\n"
           f"| Feldwechsel | {len(result['field_change_ids'])} |\n"
           f"| Feldwechsel ohne gemeinsame Wahrheit | {len(result['unjudged_field_change_ids'])} |\n")
    md += "\nStatistiken je Lauf über dessen vollständige Capture-Menge und eigene Wahrheit.\n"
    for label in ("a", "b"):
        classes = result[label]
        md += f"\nLauf {label.upper()}\n\n" + markdown(classes)
        md += "\n| Wahrheitsklasse | Kamerabeteiligung | Beobachtungsgründe |\n|---|---|---|\n"
        for cls, value in classes.items():
            counts = lambda values: ", ".join(f"{k}={v}" for k, v in sorted(values.items())) or "–"
            md += f"| {cls} | {counts(value['used_cameras'])} | {counts(value['camera_reasons'])} |\n"
        md += "\n| Beleg | Wahrheitsklasse | Dart-ID |\n|---|---|---|\n"
        for cls, value in classes.items():
            for kind, key in (("falsch SICHER", "false_secure_ids"), (">50 mm", "gross_over_50mm_ids")):
                for identity in value[key]:
                    md += f"| {kind} | {cls} | {identity} |\n"
    md += "\n| Dart | Klasse A | Klasse B | Ergebnis | Feld A → B | verloren | zusätzlich |\n|---|---|---|---|---|---|---|\n"
    for item in result["details"]:
        md += (f"| {item['id']} | {item['truth_class_a']} | {item['truth_class_b']} | {item['status']} | "
               f"{item['field_a']} → {item['field_b']} | {item['lost']} | {item['additional']} |\n")
    return md


def compare(a, b, output=None):
    if output:
        inputs = [a, b]
        for folder in (a, b):
            summary_path = Path(folder) / "summary.json"
            if summary_path.exists():
                summary = read_json(summary_path)
                inputs.extend(summary[key] for key in ("source", "calibration") if summary.get(key))
        validate_output(output, *inputs)
    result = compare_rows(load_rows(a), load_rows(b))
    result["metadata"], result["warnings"] = comparison_metadata(a, b)
    md = comparison_markdown(result)
    if output:
        Path(output).mkdir(parents=True, exist_ok=False)
        write_json(Path(output) / "compare.json", result)
        (Path(output) / "compare.md").write_text(md, encoding="utf-8")
    else:
        print(md)
        print(json.dumps(plain(result), ensure_ascii=False, allow_nan=False))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    replay = sub.add_parser("run")
    replay.add_argument("--source", type=Path, required=True)
    replay.add_argument("--calibration", type=Path, required=True)
    replay.add_argument("--out", type=Path, required=True)
    replay.add_argument("--session", action="append", default=[])
    replay.add_argument("--cameras", default=",".join(CAMERAS))
    replay.add_argument("--truth-rules", type=Path, default=Path(__file__).with_name("pk16j_truth_rules.json"))
    comparison = sub.add_parser("compare")
    comparison.add_argument("lauf_a", type=Path)
    comparison.add_argument("lauf_b", type=Path)
    comparison.add_argument("--out", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    if args.command == "run":
        summary = run(args.source, args.calibration, args.out, args.session, args.cameras, args.truth_rules)
        print(f"{summary['rows']} rows, {len(summary['live_differences'])} live differences; {args.out}")
    else:
        compare(args.lauf_a, args.lauf_b, args.out)


if __name__ == "__main__":
    main()
