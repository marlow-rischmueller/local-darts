"""M1-Objektveto auf archivierten Live501-Bildsätzen. Quellen werden nur gelesen."""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from time import perf_counter

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"

from veto_measure import CAMS, _read_image, _row, cv2, load_calibrations, load_cases, ov
from pk16j_replay import associate, digest, load_rules, read_json, safe_child, truth_for, write_json
from localdarts_vision.calibration import CalibrationError, compensate
from localdarts_vision.detection.machine import DetectionMachine, MachineConfig
from localdarts_vision.live import REFERENCE_SETTLE_S
from localdarts_vision.reference_recapture import ReferenceRecapture

CONFIG = MachineConfig()
QUIET_S = max(1.0, CONFIG.empty_confirm_s)
MIN_FRAMES = ReferenceRecapture.MIN_FRAMES
UNKNOWN = "unklar"
ZONE_NAMES = ("≤170 mm", "170–230 mm", ">230 mm", UNKNOWN)


@dataclass(frozen=True)
class Label:
    state: str = UNKNOWN
    basis: str = "Keine unabhängige Bildbelegung"
    zone: str = UNKNOWN
    rank: int = 0


@dataclass
class Point:
    at: float
    times: tuple[float, ...]
    generations: tuple[int, ...]
    files: dict
    utc: str = ""
    copies: list[str] = field(default_factory=list)
    bindings: set[int] = field(default_factory=set)
    labels: list[Label] = field(default_factory=list)
    quiet_evidence: list[dict] = field(default_factory=list)
    label: Label = Label()

    @property
    def hashes(self):
        return tuple(m["sha256"] for _, m in self.files.values())


class Sources:
    def __init__(self):
        self.hashes = {}

    def record(self, path, sha256=None):
        path = Path(path).resolve()
        actual = sha256 or digest(path)
        previous = self.hashes.setdefault(str(path), actual)
        if previous != actual:
            raise ValueError(f"Quelle hat sich während des Lesens geändert: {path}")
        return actual

    def verify(self):
        after = {}
        for path in sorted(self.hashes):
            try:
                after[path] = digest(path)
            except OSError:
                after[path] = None
        return after


def radius_zone(position):
    if not isinstance(position, (tuple, list)) or len(position) != 2:
        return UNKNOWN
    if any(type(value) not in (float, int) or not math.isfinite(value) for value in position):
        return UNKNOWN
    radius = math.hypot(*position)
    if radius <= ov.VETO_MAX_RADIUS_MM:
        return ZONE_NAMES[0]
    return ZONE_NAMES[1] if radius <= ov.DIAG_MAX_RADIUS_MM else ZONE_NAMES[2]


def field_zone(segment):
    fields = {"BULL", "DBULL", "SB", "DB", "SBULL"}
    fields.update(f"{ring}{number}" for ring in "SDT" for number in range(1, 21))
    return ZONE_NAMES[0] if segment in fields else UNKNOWN


def draw_label(case, cap, phase, existing, confirmed, association, rule):
    label = existing.get(case)
    dart = confirmed.get(case.rsplit("/", 1)[0]) if phase == "after" else None
    if label is not None:
        tags = label.get("tags", [])
        basis = label["label_basis"]
        if "sichtpruefung" in tags:
            basis += f". {label.get('audit_reason', 'Sichtprüfung')}"
        if "Hand/Arm" in basis:
            return Label("Hand", basis, rank=3)
        if label["label"] == "LEER":
            explicit = "Auftrag Capture" in basis or "sichtpruefung" in tags
            return Label("leer", basis, rank=3 if explicit else 1)
        if label["label"] == "OBJEKT":
            zone = UNKNOWN
            if "bouncer" not in tags and dart and dart.get("verdict") in {"richtig", "korrigiert"}:
                zone = radius_zone(dart.get("tip_position_mm") or dart.get("corrected_position_mm"))
                if zone == UNKNOWN:
                    zone = field_zone(dart.get("confirmed_field"))
            visible = "bildlich belegt" in basis or "sichtpruefung" in tags or "bouncer" in tags
            return Label("belegt", basis, zone, 3 if visible else 2)
        if label.get("held_unknown"):
            return Label(basis=basis)
    if phase == "after" and dart and dart.get("verdict") in {"richtig", "korrigiert"}:
        segment = dart.get("confirmed_field")
        zone = radius_zone(dart.get("tip_position_mm") or dart.get("corrected_position_mm"))
        if zone == UNKNOWN:
            zone = field_zone(segment)
        if zone != UNKNOWN:
            return Label("belegt", f"Bestätigung {dart['dart_id']} ({segment}), steckend angenommen", zone, 2)
    if phase == "after" and "final_report_dart" in association:
        truth = truth_for(association["final_report_dart"], rule)["truth"]
        if truth and truth["segment"] != "MISS":
            zone = radius_zone(truth["position_mm"])
            if zone == UNKNOWN:
                zone = field_zone(truth["segment"])
            return Label("belegt", f"Spielbericht {association['dart_id']} ({truth['segment']}), steckend angenommen",
                         zone, 2)
    if phase == "after" and cap.get("detection", {}).get("board") == "LEER":
        return Label("leer", "Worker-Label LEER, ohne unabhängige Bestätigung", rank=1)
    return Label()


def combine_labels(labels):
    best = max((label.rank for label in labels), default=0)
    choices = {label for label in labels if label.rank == best}
    if not choices:
        return Label()
    if len({label.state for label in choices}) > 1:
        return Label(basis="Widersprüchliche Labels gleicher Evidenzstufe")
    zones = {label.zone for label in choices} - {UNKNOWN}
    label = min(choices, key=lambda rival: rival.basis)
    return replace(label, zone=next(iter(zones)) if len(zones) == 1 else UNKNOWN)


def read_journal(path, sources):
    sources.record(path)
    events = defaultdict(list)
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            ref = item.get("message", {}).get("capture_ref") or {}
            if ref.get("run_id") == path.parent.name and ref.get("capture_id"):
                events[ref["capture_id"]].append(item)
    return events


def historical_quiet(cap, point, events):
    """Tie the historical worker's motion decision to the archived after set."""
    detection = cap["detection"]
    if detection.get("kind") == "reference_recapture":
        m = detection.get("measurements", {})
        if (m.get("last_at") != point.at or m.get("quiet_s", 0) < QUIET_S or m.get("frames", 0) < MIN_FRAMES
                or any(m.get("cameras", {}).get(cid) != {"source_t": stamp, "generation": gen}
                       for cid, stamp, gen in zip(CAMS, point.times, point.generations))):
            return None
        for item in events:
            msg = item["message"]
            if (item["direction"] == "prepared_output" and msg.get("type") == "reference_recapture"
                    and msg.get("at") == point.at and msg.get("measurements") == m):
                return dict(kind="historische Referenz-Ruheprüfung", line=item["event_seq"],
                            capture=cap["capture_id"], quiet_s=m["quiet_s"], frames=m["frames"])
    if (detection.get("board"), detection.get("evidence"), detection.get("at")) == (
            "LEER", "referenz_bestaetigt", point.at):
        for item in events:
            msg = item["message"]
            if item["direction"] == "capture" and msg.get("type") == "capture" and msg.get("detection") == detection:
                return dict(kind="historischer Automat LEER nach Ruhefenster", line=item["event_seq"],
                            capture=cap["capture_id"])
    return None


def collect_points(session, captures, sources, journal, existing, confirmed, reports, rules):
    points, problems, images = {}, [], set()
    for path in captures:
        try:
            sources.record(path)
            cap = read_json(path)
            if cap["run_id"] != session.name or cap["capture_id"] != path.parent.name:
                raise ValueError("Capture-ID stimmt nicht mit Pfad überein")
            association = associate(cap, reports)
            match_rule = rules["matches"].get(association["match_id"], {}).get("rule", rules["default"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(f"{path}: {exc}")
            continue
        for phase in ("before", "after"):
            case = f"{session.name}/{path.parent.name}/{phase}"
            try:
                files = {cid: (safe_child(path.parent, cap["frames"][phase][cid]["file"]),
                               cap["frames"][phase][cid]) for cid in CAMS}
                images.update(f for f, _ in files.values())
                at = cap[f"{phase}_at"]
                meta = cap[f"{phase}_metadata"]
                times = tuple(meta[c]["source_t"] for c in CAMS)
                gens = tuple(meta[c]["generation"] for c in CAMS)
                if (type(at) not in (int, float) or not math.isfinite(at)
                        or any(type(t) not in (int, float) or not math.isfinite(t) for t in times)
                        or any(type(g) is not int or meta[c]["identity_valid"] is not True
                               for c, g in zip(CAMS, gens))):
                    raise ValueError("Keine vollständigen, identifizierten Kamerazeiten")
                utc = (datetime.fromisoformat(cap["captured_at"]) -
                       timedelta(seconds=cap["after_at"] - min(times))).isoformat()
                point = Point(at, times, gens, files, utc=utc)
                key = (times, gens)
                evidence = historical_quiet(cap, point, journal.get(cap["capture_id"], [])) if phase == "after" else None
                label = existing.get(case)
                if label and point.hashes != tuple(label["expected"][cid] for cid in CAMS):
                    problems.append(f"{case}: Label-SHA256 weicht von Capture-Metadaten ab")
                    label = None
                label = draw_label(case, cap, phase, {case: label}, confirmed, association, match_rule)
                old = points.get(key)
                if old is not None:
                    if old.hashes != point.hashes:
                        raise ValueError("Gleiche Kamerazeiten mit unterschiedlichen Originalbildern")
                    if old.at <= at:
                        point = old
                    else:
                        point.copies, point.labels, point.bindings = old.copies, old.labels, old.bindings
                        point.quiet_evidence = old.quiet_evidence
                points[key] = point
                point.copies.append(case)
                point.bindings.add(cap["binding"])
                point.labels.append(label)
                if evidence:
                    point.quiet_evidence.append(evidence)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                problems.append(f"{case}: {exc}")
    for path in sorted(images):
        try:
            sources.record(path)
        except OSError as exc:
            problems.append(f"{path}: {exc}")
    by_hash = defaultdict(list)
    for point in points.values():
        by_hash[point.hashes].extend(point.labels)
    for point in points.values():
        direct = combine_labels(point.labels)
        if direct.rank or "Widersprüchliche" in direct.basis:
            point.label = direct
        else:
            duplicate = combine_labels(by_hash[point.hashes])
            point.label = replace(duplicate, basis=f"Bytegleicher Bildsatz: {duplicate.basis}") if duplicate.rank else direct
    return sorted(points.values(), key=lambda p: (p.at, p.times)), problems


def read_frames(point, sources):
    frames = {}
    for cid, (path, meta) in point.files.items():
        image, sha256 = _read_image(str(path), None)
        sources.record(path, sha256)
        if sha256 != meta["sha256"] or list(image.shape) != meta["shape"]:
            raise ValueError(f"Capture-SHA256 oder Bildform weicht ab: {path}")
        frames[cid] = image
    return frames


class Timeline:
    def __init__(self, machine):
        self.machine = machine
        self.previous = None
        self.frames = None
        self.warmup_since = None
        self.generation = None
        self.strict_since = self.proxy_since = None
        self.strict_frames = 0

    def step(self, point, frames):
        fresh = all(0 <= point.at - t <= CONFIG.max_frame_gap_s for t in point.times)
        if frames is None or not fresh:
            self.previous = self.frames = None
            self.strict_since = self.proxy_since = None
            self.strict_frames = 0
            self.machine._reduced = None
            return dict(usable=False, reason="bild_unlesbar" if frames is None else "historisch_nicht_frisch")
        if point.generations != self.generation:
            self.warmup_since = max(point.times)
            self.generation = point.generations
        previous = self.previous
        continuous = (previous is not None and previous.generations == point.generations
                      and previous.at < point.at and all(a < b for a, b in zip(previous.times, point.times)))
        gap = point.at - previous.at if continuous else None
        source_gap = max(b - a for a, b in zip(previous.times, point.times)) if continuous else None
        changed = self.machine._moving_cameras(self.frames, frames) if continuous else set()
        if not continuous or changed:
            self.proxy_since = max(point.times)
        if not continuous or changed or max(gap, source_gap) > CONFIG.max_frame_gap_s:
            self.strict_since = max(point.times)
            self.strict_frames = 0
        self.strict_frames += 1
        self.previous, self.frames = point, frames
        strict_s = max(0.0, min(point.times) - self.strict_since)
        proxy_s = max(0.0, min(point.times) - self.proxy_since)
        settled = min(point.times) - self.warmup_since >= REFERENCE_SETTLE_S
        reconstructed = settled and strict_s >= QUIET_S and self.strict_frames >= MIN_FRAMES
        historical = settled and bool(point.quiet_evidence)
        return dict(usable=True, settled=settled, gap_s=gap, source_gap_s=source_gap,
                    moved=sorted(changed), strict_s=strict_s, proxy_s=proxy_s,
                    strict=reconstructed or historical, reconstructed=reconstructed, historical=historical,
                    proxy=settled and proxy_s >= QUIET_S)


def verdict(record):
    state, ok = record["label"]["state"], record["veto"] == "ok"
    if state in {"belegt", "Hand"} and ok:
        return "Fehlannahme"
    if state == "leer" and not ok:
        return "Fehlablehnung"
    if state == UNKNOWN:
        return "Unklar/ok" if ok else "Unklar/Veto"
    return "Leer/ok" if ok else "Objekt/Veto"


def physical_free_mib():
    if os.name != "nt":
        return None
    # MEMORYSTATUSEX: two DWORDs followed by seven DWORDLONGs.
    buffer = (ctypes.c_uint64 * 8)()
    ctypes.cast(buffer, ctypes.POINTER(ctypes.c_uint32))[0] = ctypes.sizeof(buffer)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(buffer)):
        return buffer[2] // (1024 * 1024)
    return None


def closing_gate(index, points, timeline, candidate, seconds, cal, refs, sources):
    """Earliest archived post-veto set with an uninterrupted, stable observed feed."""
    point = points[index]
    for later, timing in zip(points[index + 1:], timeline[index + 1:]):
        if (not timing["usable"] or timing["gap_s"] is None or timing["moved"]
                or max(timing["gap_s"], timing["source_gap_s"]) > CONFIG.max_frame_gap_s
                or not point.bindings.intersection(later.bindings)):
            return {"status": "Folgebeobachtung unterbrochen"}
        if later.at < point.at + seconds or min(later.times) <= point.at + seconds:
            continue
        if later.at - point.at > ReferenceRecapture.TIMEOUT_S:
            break
        try:
            compensated = {cid: replace(cal[cid], homography=compensate(cal[cid], refs[cid], candidate[cid]).homography)
                           for cid in CAMS}
            machine = DetectionMachine(compensated)
            machine.set_empty_reference(candidate)
            # Keep the synthetic priming samples within the machine's permitted inter-frame gap.
            for at in (0.0, CONFIG.settle_s, CONFIG.settle_s + QUIET_S / 2, CONFIG.settle_s + QUIET_S + 1e-6):
                machine.feed(candidate, at)
            ok = machine.refresh_confirmed_empty(read_frames(later, sources), later.at)
        except (CalibrationError, cv2.error, OSError, ValueError, SystemExit) as exc:
            return {"status": "Schlussvergleich nicht prüfbar", "detail": str(exc)}
        return {"status": "Archiv-Schlussvergleich ok" if ok else "Vollbildvergleich lehnt ab",
                "at": later.at, "cases": later.copies}
    return {"status": "Kein späterer frischer Bildsatz"}


def replay_session(session, captures, sources, context, labels, journal, out):
    cal, refs, veto_contexts = context
    points, problems = collect_points(session, captures, sources, journal, *labels)
    tracker = Timeline(DetectionMachine(cal))
    time_rows, attempts, free = [], [], []
    for point in points:
        try:
            frames = read_frames(point, sources)
        except (OSError, ValueError, cv2.error, SystemExit) as exc:
            problems.append(f"{point.copies[0]}: {exc}")
            frames = None
        timing = tracker.step(point, frames)
        time_rows.append(dict(session=session.name, at=point.at, utc_approx=point.utc, source_t=point.times,
                              generations=point.generations, bindings=sorted(point.bindings), cases=point.copies,
                              sha256=point.hashes, label=asdict(point.label), quiet_evidence=point.quiet_evidence,
                              **timing))
    for index, (point, record) in enumerate(zip(points, time_rows)):
        if not (record.get("strict") or record.get("proxy")):
            continue
        frames = read_frames(point, sources)
        start = perf_counter()
        cameras = {}
        for cid in CAMS:
            try:
                cameras[cid] = _row(ov.check_camera(veto_contexts[cid], frames[cid]))
            except (RuntimeError, ValueError, cv2.error) as exc:
                cameras[cid] = _row(ov.CameraVeto(cid, True, "pruefung_fehlgeschlagen", str(exc)))
        elapsed = perf_counter() - start
        veto = "veto" if any(row["veto"] for row in cameras.values()) else "ok"
        attempt = dict(record, veto=veto, veto_s=elapsed, cameras=cameras)
        attempt["verdict"] = verdict(attempt)
        if record["strict"] and veto == "ok":
            attempt["closing_gate"] = closing_gate(index, points, time_rows, frames, elapsed, cal, refs, sources)
        attempts.append(attempt)
        value = physical_free_mib()
        if value is not None:
            free.append(value)
        if len(attempts) % 10 == 0:
            print(f"{session.name[:19]}: {len(attempts)} Veto-Versuche, RAM frei {value} MiB", flush=True)
    for key, rows in (("ZEITPUNKTE", time_rows), ("VERSUCHE", attempts)):
        with (out / f"{key}.jsonl").open("a", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    return dict(session=session.name, captures=len(captures), points=len(points),
                aliases=sum(len(p.copies) - 1 for p in points), attempts=attempts,
                usable=sum(r["usable"] for r in time_rows),
                max_gap=sum(r.get("gap_s") is not None and
                            max(r["gap_s"], r["source_gap_s"]) > CONFIG.max_frame_gap_s for r in time_rows),
                states=dict(Counter(p.label.state for p in points)), problems=problems,
                free_mib_min=min(free, default=physical_free_mib()))


def latency(rows, strict):
    empty = [r for r in rows if r["label"]["state"] == "leer"]
    if not empty:
        return None
    first = empty[0]["at"]
    if strict:
        finishes = [r["closing_gate"]["at"] for r in empty
                    if r.get("closing_gate", {}).get("status") == "Archiv-Schlussvergleich ok"]
    else:
        finishes = [r["at"] + r["veto_s"] for r in empty if r["veto"] == "ok"]
    return min(finishes) - first if finishes else None


def timing_stats(values):
    if not values:
        return {}
    ordered = sorted(values)
    return dict(min=ordered[0], median=statistics.median(ordered),
                p95=ordered[math.ceil(0.95 * len(ordered)) - 1], max=ordered[-1], n=len(ordered))


def number(value):
    return "—" if value is None else f"{value:.3f}".replace(".", ",")


def zone_counts(rows, result=None):
    counts = Counter(r["label"]["zone"] for r in rows if r["label"]["state"] == "belegt"
                     and (result is None or r["verdict"] == result))
    return {zone: counts[zone] for zone in ZONE_NAMES}


def attempt_mode(row):
    modes = []
    if row["historical"]:
        modes.append("belegte historische Ruhe")
    if row["reconstructed"]:
        modes.append("Bildfolge")
    if row["proxy"]:
        modes.append("Proxy")
    return " + ".join(modes)


def write_report(out, results, sources, after, cal_differences, prepare_s, wall_s, peak_mib):
    attempts = [r for s in results for r in s["attempts"]]
    strict = [r for r in attempts if r["strict"]]
    proxy = [r for r in attempts if r["proxy"]]
    errors = [item for s in results for item in s["problems"]]
    mutated = sorted(path for path in sources.hashes if sources.hashes[path] != after[path])
    totals = Counter(r["verdict"] for r in proxy)
    strict_totals = Counter(r["verdict"] for r in strict)
    gate = Counter(r["closing_gate"]["status"] for r in strict if "closing_gate" in r)
    quiet = Counter(e["kind"] for r in strict for e in r["quiet_evidence"])
    strict_delays = timing_stats([d for s in results
                                 if (d := latency([r for r in s["attempts"] if r["strict"]], False)) is not None])
    performance = timing_stats([r["veto_s"] for r in attempts])
    memory = [session["free_mib_min"] for session in results if session["free_mib_min"] is not None]
    write_json(out / "QUELLEN_SHA256.json", dict(before=sources.hashes, after=after, changed=mutated))
    write_json(out / "KENNZAHLEN.json", dict(sessions=[
        dict(s, attempts=len(s["attempts"]), strict=sum(r["strict"] for r in s["attempts"]),
             strict_latency_s=latency([r for r in s["attempts"] if r["strict"]], True),
             strict_veto_latency_s=latency([r for r in s["attempts"] if r["strict"]], False),
             proxy_latency_s=latency([r for r in s["attempts"] if r["proxy"]], False)) for s in results],
        strict=dict(strict_totals), proxy=dict(totals), strict_attempts=len(strict), proxy_attempts=len(proxy),
        historical_quiet=dict(quiet), reconstructed_attempts=sum(r["reconstructed"] for r in attempts),
        strict_object_zones=zone_counts(strict), strict_false_accept_zones=zone_counts(strict, "Fehlannahme"),
        proxy_object_zones=zone_counts(proxy), proxy_false_accept_zones=zone_counts(proxy, "Fehlannahme"),
        strict_veto_latency_s=strict_delays,
        closing_gate=dict(gate), veto_s=performance, prepare_s=prepare_s, wall_s=wall_s,
        min_free_mib=min(memory, default=None), peak_working_set_mib=peak_mib,
        source_files=len(after), changed=mutated, input_issues=errors, calibration_differences=cal_differences))
    lines = [
        "# A1 – Leerbild-Auto-Freigabe per Objektveto",
        "",
        "**Status REPLAY** · Live501 vom 07., 12., 13. und 21.11. · drei Kameras S15, S16, S20",
        "",
        f"{len(results)} Sitzungen, {sum(s['captures'] for s in results)} Capture-Paare und "
        f"{sum(s['points'] for s in results)} unterschiedliche Aufnahmezeitpunkte. "
        f"{sum(s['usable'] for s in results)} Zeitpunkte waren vollständig, prüfsummenpassend und kamerafrisch. "
        f"{sum(s['max_gap'] for s in results)} messbare Übergänge überschritten die Bildlückengrenze.",
        "",
        f"**Replay mit belegter Ruhe.** {len(strict)} Versuche, {strict_totals['Fehlannahme']} "
        f"Fehlannahmen und {strict_totals['Fehlablehnung']} Fehlablehnungen nach vorhandenen Labels. "
        f"Ruheevidenz aus Bildfolgen bei {sum(r['reconstructed'] for r in strict)} und aus zugeordneten "
        f"historischen Prüfungen bei {sum(r['historical'] for r in strict)} dieser Zeitpunkte. "
        f"Archiv-Schlussvergleich ok bei {gate['Archiv-Schlussvergleich ok']} Versuchen. "
        + ("Die Nullzähler haben keinen beobachteten Nenner." if not strict else
           f"{strict_totals['Unklar/ok']} von Veto akzeptierte Versuche hatten unklare Bildbelegung."),
        "",
        f"**Archiv-Proxy über Bildlücken.** {len(proxy)} Versuche mit {totals['Fehlannahme']} "
        f"Fehlannahmen und {totals['Fehlablehnung']} Fehlablehnungen nach Labels. "
        f"{totals['Unklar/ok']} von Veto akzeptierte Versuche hatten unklare Bildbelegung. "
        "Das Ergebnis ist bedingt durch die Annahme, dass zwischen den geprüften Archivbildern keine "
        "zusätzliche Bewegung vorlag.",
        "",
        "| Belegung laut Label | Belegte Ruhe Veto ok | Belegte Ruhe Veto | Proxy Veto ok | Proxy Veto |",
        "|---|---:|---:|---:|---:|",
    ]
    for state in ("leer", "belegt", "Hand", UNKNOWN):
        counts = [Counter(r["veto"] for r in group if r["label"]["state"] == state) for group in (strict, proxy)]
        lines.append(f"| {state} | {counts[0]['ok']} | {counts[0]['veto']} | {counts[1]['ok']} | {counts[1]['veto']} |")
    lines += ["", "| Zone des belegten Boards | Belegte Ruhe Versuche | Fehlannahmen | Proxy-Versuche | Fehlannahmen |",
              "|---|---:|---:|---:|---:|"]
    for zone in ZONE_NAMES:
        lines.append(f"| {zone} | {zone_counts(strict)[zone]} | {zone_counts(strict, 'Fehlannahme')[zone]} | "
                     f"{zone_counts(proxy)[zone]} | {zone_counts(proxy, 'Fehlannahme')[zone]} |")
    lines += ["", "Die Zonen beziehen sich auf den belegten Dart laut annotierter Spitze, Nutzerkorrektur oder "
              "bestätigtem Trefferfeld. Ein MISS ohne belastbare Position, undatierte weitere Darts und nicht "
              "lokalisierte Objekte bleiben geometrisch unklar. Eine Veto-Restkomponente dient nur der Diagnose. "
              "Hand ist eine eigene Belegungsklasse.",
              "",
              "## Sitzungen",
              "",
              "| Sitzung (UTC-Kennung) | Capture-Paare | Zeitpunkte (nutzbar) | Versuche mit belegter Ruhe | "
              "Proxy-Versuche | Ruhe belegt bis Veto-ok ab leer (s) | Proxy bis Veto-ok ab leer (s) | "
              "Bis Archiv-Schlussvergleich ok ab leer (s) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for s in results:
        strict_rows = [r for r in s["attempts"] if r["strict"]]
        sparse_rows = [r for r in s["attempts"] if r["proxy"]]
        lines.append(f"| `{s['session']}` | {s['captures']} | {s['points']} ({s['usable']}) | "
                     f"{len(strict_rows)} | {len(sparse_rows)} | {number(latency(strict_rows, False))} | "
                     f"{number(latency(sparse_rows, False))} | "
                     f"{number(latency(strict_rows, True))} |")
    delays = timing_stats([d for s in results
                           if (d := latency([r for r in s["attempts"] if r["proxy"]], False)) is not None])
    lines += ["", "Die Zeit beginnt beim ersten als leer gelabelten, versuchsfähigen Bildsatz der Sitzung. "
              "Sie endet beim frühesten Veto-ok eines leeren Bildsatzes einschließlich gemessener Veto-Zeit "
              "bzw. beim beobachtbaren Archiv-Schlussvergleich. — bedeutet fehlendes leeres Startbild "
              "oder fehlenden erfolgreichen Endpunkt. "
              + (f"Mit belegter Ruhe über {strict_delays['n']} Sitzungen: Median {number(strict_delays['median'])} s. "
                 if strict_delays else "")
              + (f"Proxy über {delays['n']} Sitzungen: Median {number(delays['median'])} s, "
                 f"Spanne {number(delays['min'])}–{number(delays['max'])} s." if delays else ""),
              "", "## Veto-Rechenzeit auf diesem Rechner", ""]
    if performance:
        lines.append(f"{performance['n']} seriell und ohne Ergebniscache gemessene Versuche mit je drei Kameras. "
                     f"Min/Median/p95/Max in s: {number(performance['min'])} / {number(performance['median'])} / "
                     f"{number(performance['p95'])} / {number(performance['max'])}. "
                     f"K-Kontext einmalig {number(prepare_s)} s. Die Einzelzeiten stehen in `VERSUCHE.jsonl`.")
    else:
        lines.append("Kein versuchsfähiger Bildsatz für eine Veto-Zeitmessung.")
    lines += ["", f"OpenCV {cv2.__version__}, ein Python-Lauf und OpenCV/BLAS mit einem Thread. "
              f"Gesamtlauf inklusive SHA256-Abgleich {number(wall_s)} s. "
              f"Niedrigster beobachteter freier physischer RAM {min(memory, default='—')} MiB. "
              f"Peak Working Set des Python-Prozesses {number(peak_mib)} MiB.",
              "", "## Vollständige Liste der Fehlannahmen nach vorhandenen Labels", ""]
    misses = [r for r in attempts if r["verdict"] == "Fehlannahme"]
    if misses:
        lines += ["| Sitzung / Bildphase | Quellzeit (monoton, s) | UTC ca. | Zustand / Zone | "
                  "Veto-Grund je Kamera (Board-L / Randband-L, px) | Labelbasis | Modus |",
                  "|---|---:|---|---|---|---|---|"]
        for r in misses:
            reasons = ", ".join(f"{c} {v['reason']} ({v['zones']['board'][1]}/{v['zones']['ring170_230'][1]})"
                                for c, v in r["cameras"].items())
            lines.append(f"| `{' / '.join(r['cases'])}` | {number(min(r['source_t']))} | {r['utc_approx']} | "
                         f"{r['label']['state']} / {r['label']['zone']} | {reasons} | "
                         f"{r['label']['basis']} | {attempt_mode(r)} |")
        lines += ["", f"Das unveränderte Veto wertet im Board die größte Restkomponente ab "
                  f"{ov.VETO_MIN_COMPONENT_PX} px als Objekt. Die Randband-Restkomponente beeinflusst das Urteil nicht. "
                  "Die Werte erklären das Veto-Urteil. Für eine nicht annotierte räumliche Fehlerursache "
                  "reichen diese Werte allein nicht aus."]
    else:
        lines.append("Keine nach vorhandenen Labels. Akzeptierte Bildsätze mit unklarer Belegung sind "
                     "in `VERSUCHE.jsonl` als `Unklar/ok` einzeln nachvollziehbar.")
    rejections = [r for r in attempts if r["verdict"] == "Fehlablehnung"]
    if rejections:
        lines += ["", "## Fehlablehnungen nach vorhandenen Labels", ""]
        for r in rejections:
            reasons = ", ".join(f"{c} {v['reason']} {v['detail']}" for c, v in r["cameras"].items() if v["veto"])
            lines.append(f"- `{' / '.join(r['cases'])}` bei {number(min(r['source_t']))} s. "
                         f"{reasons}. Labelbasis {r['label']['basis']}. {attempt_mode(r)}.")
    lines += ["", "## Methode und Grenzen", "",
              "- Zeitlich sortiert nach Worker-Empfangszeit, mit drei individuellen Aufnahmezeiten und "
              "Kameragenerationen. Mehrfach archivierte Originale desselben Kamerazeitpunktes zählen einmal. "
              "Denselbe Bildinhalt zu einem anderen Zeitpunkt zählt erneut. Die UTC-Anzeige stammt näherungsweise "
              "aus dem Capture-Schreibzeitpunkt und der monotonen Zeitdifferenz. Maßgeblich ist die monotone Quellzeit.",
              f"- Die Einregelzeit von {REFERENCE_SETTLE_S:g} s beginnt konservativ beim ersten gültigen "
              "archivierten Satz der jeweiligen Kamerageneration. Der wirkliche Start der Einregelzeit kann früher "
              "liegen. Bewegung mit dem unveränderten `DetectionMachine._moving_cameras`. "
              f"Strikte Ruhe braucht {MIN_FRAMES} Bildsätze, ≥{QUIET_S:g} s Quellzeit und "
              f"Bildlücken ≤{CONFIG.max_frame_gap_s:g} s in der Worker- und jeder Kamerazeit. Der Proxy benötigt "
              "mindestens einen bewegungsarmen Vergleich und lässt dazwischen größere Archivlücken zu. "
              "Nach beobachteter Bewegung, Generationswechsel oder ungültigem Bild beginnt die Ruhe erneut.",
              "- Archivierte manuelle Ruheprüfungen zählen bei ≥1 s und passendem Journal, "
              "gleicher Empfangszeit sowie exakt passenden drei Kamera-Einzelzeiten und Generationen. "
              "Archivierte Board-Ereignisse `LEER / referenz_bestaetigt` belegen das historische "
              "≥1-s-Ruhefenster des Automaten bei exakter Zuordnung zu Nachherbild und Journal. "
              "Dieses Worker-Urteil ist zugleich ein schwaches Belegungslabel. "
              + (f"{quiet['historische Referenz-Ruheprüfung']} manuelle Ruheprüfungen und "
                 f"{quiet['historischer Automat LEER nach Ruhefenster']} Automatenereignisse gingen ein." if quiet else ""),
              "- Die Captures sind ereignisgebundene Einzelbildpaare. Das Journal protokolliert Ereignisse "
              "und Statusmeldungen. Dazwischen fehlt ein kontinuierlicher Bildstrom, insbesondere im Standby und "
              "während sehr kurzer Handbewegungen. Aus identischen Endpunkten lässt sich Zwischenruhe nicht nachweisen.",
              "- Je qualifiziertem Archivzeitpunkt ein unabhängiger Probeversuch. Keine Sperrzeit oder "
              "Wiederholungsregel und kein Fortschreiben einer automatisch übernommenen Referenz. Für strikte Veto-ok-Fälle "
              "sucht der Archiv-Schlussvergleich nach der gemessenen Veto-Zeit einen neuen frischen Satz derselben "
              "beobachteten Bindung und Generation und vergleicht in Vollauflösung. Das Archiv kann E-83/E-84 zur "
              "tatsächlichen Abschlusszeit nach Archivierung, Journal, Installations-Lock und Stop nicht vollständig "
              "reproduzieren. Die Proxy-Zeit bis Veto-ok ist eine bedingte Latenz, keine Übernahmezeit.",
              "- Labels aus der korrigierten PK-18e-Fallliste und Sichtprüfung wie in veto_measure.py, "
              "ergänzt um eindeutige Zuordnungen aus Nutzerbestätigungen und Spielberichten. Worker-LEER, "
              "Vorherbasis und manuelle Leeraufnahme sind schwächere Belege (in den Einzelzeilen gekennzeichnet). "
              "Widersprüche gleicher Stufe bleiben unklar. Akzeptierte unklare Fälle verhindern "
              "einen vollständigen Nachweis der realen Fehlannahmerate. Die Werte werden nach Labels gezählt.",
              "- Die Boardfläche bis 170 mm entscheidet das Veto. Die Auswertung verwendet keine "
              "Veto-Ausgabe als Ground Truth. Randband und Außenbereich sind nur bei belastbarer Ortsannotation "
              "zuordenbar. Ein bestätigter Wurf bedeutet nicht immer, dass ein Dart noch steckt, etwa beim Bouncer.",
              "- Keine geplante Messreihe zu Lichtwechseln (Tageslicht, Lampen oder Schatten) im Material. "
              "Der dokumentierte Farbstich in Capture 2 ist ein historischer Einzelfall. Kein Hardwarelauf.",
              "",
              "## Quellen und Prüfsummen",
              "",
              "- `LocalDartsData/live501/captures/<Sitzung>/{run.json,events.jsonl,*/capture.json,*.png}` "
              "inklusive archivierter K-Dateien, soweit lesbar. `app/reports/*.json` und "
              "`app/confirmations/*.json` liefern die ergänzenden Labels. Reine Datensatzbilder ohne "
              "Live501-Zeitfolge und Holdout-Dateien wurden nicht eingelesen.",
              "- K aus `LocalDartsData/calibration/2026-11-06_abend/<Kamera>/{board.json,board_reference.png}`. "
              "Vergleich mit dem K-Manifest jeder Sitzung.",
              "- `.local/pk18e-quali/{cases-corrected.json,visual-audit.json,audit-corrections.json}` und "
              "`vision/tools/pk16j_truth_rules.json`. Die Prüfsummenliste enthält außerdem die verwendeten "
              "Mess- und Produktfunktionen für die Nachvollziehbarkeit des Laufs.",
              f"- `QUELLEN_SHA256.json` enthält {len(after)} SHA256-Paare vor und nach Replay, "
              f"davon {len(mutated)} Abweichungen. `ZEITPUNKTE.jsonl` und `VERSUCHE.jsonl` verknüpfen "
              "Zeit, Bild-SHA256, Labelbasis, Bewegung, Entscheidung und Laufzeit.",
              ""]
    lines.append(f"K-Manifestabweichungen: {len(cal_differences)}. Eingabeprobleme: {len(errors)}.")
    if cal_differences or errors or mutated:
        lines += [""] + [f"- {issue}" for issue in cal_differences + errors + mutated]
    (out / "BERICHT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_label_sources(live, label_dir, rules_path, sources):
    cases = label_dir / "cases-corrected.json"
    audit = label_dir / "visual-audit.json"
    corrections = label_dir / "audit-corrections.json"
    for path in (cases, audit, corrections, rules_path):
        sources.record(path)
    visual = read_json(audit)
    held_unknown = {row["case"] for row in read_json(corrections)}
    existing = {c["case"]: dict(c, audit_reason=visual.get(c["case"], {}).get("reason"),
                              held_unknown=c["case"] in held_unknown) for c in load_cases(cases, audit)
                if c["kind"] == "live"}
    reports, confirmed = {}, {}
    errors = []
    duplicate_match = False
    for folder in ("reports", "confirmations"):
        first_paths = {}
        for path in sorted((live / "app" / folder).glob("*.json")):
            try:
                sources.record(path)
                raw = read_json(path)
                match_id = raw["match_id"]
                if match_id in first_paths:
                    first_path = first_paths[match_id]
                    errors.append(f"{path}: Doppelte match_id {match_id!r} in {first_path.name} und {path.name}")
                    duplicate_match = True
                    continue
                first_paths[match_id] = path
                if folder == "reports":
                    reports[match_id] = raw
                else:
                    for dart in raw["darts"]:
                        if dart.get("capture"):
                            confirmed[dart["capture"]["row_id"]] = dart
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(f"{path}: {exc}")
    if duplicate_match:
        return None, errors
    return (existing, confirmed, reports, load_rules(rules_path)), errors


def peak_working_set_mib():
    if os.name != "nt":
        return None
    # PROCESS_MEMORY_COUNTERS: two DWORDs followed by eight SIZE_T fields.
    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                    ("values", ctypes.c_size_t * 8)]

    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(kernel.GetCurrentProcess())
    if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.size):
        return counters.values[0] / (1024 * 1024)
    return None


def run(live, calibration, label_dir, out):
    start = perf_counter()
    live, calibration, label_dir, out = (p.resolve() for p in (live, calibration, label_dir, out))
    for source in (live, calibration, label_dir):
        if out.is_relative_to(source) or source.is_relative_to(out):
            raise ValueError(f"Ausgabe überlappt die Quelle {source}")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError(f"Ausgabeordner muss leer sein: {out}")
    cv2.setNumThreads(1)
    sources = Sources()
    repo = Path(__file__).parent
    for path in (Path(__file__), repo / "veto_measure.py", repo / "pk16j_replay.py",
                 Path(ov.__file__), Path(sys.modules[DetectionMachine.__module__].__file__),
                 Path(sys.modules[ReferenceRecapture.__module__].__file__),
                 Path(sys.modules["localdarts_vision.live"].__file__)):
        sources.record(path)
    labels, label_errors = read_label_sources(live, label_dir, repo / "pk16j_truth_rules.json", sources)
    if labels is None:
        raise SystemExit("\n".join(label_errors))
    for cid in CAMS:
        sources.record(calibration / cid / "board.json")
    cal = load_calibrations(calibration)
    if set(cal) != set(CAMS):
        raise ValueError(f"K enthält nicht genau die erwarteten Kameras {CAMS}")
    refs = {}
    for cid in CAMS:
        path = calibration / cid / "board_reference.png"
        refs[cid], sha256 = _read_image(str(path), None)
        sources.record(path, sha256)
    before_prepare = perf_counter()
    context = cal, refs, ov.prepare_contexts(cal, refs)
    prepare_s = perf_counter() - before_prepare
    results, cal_differences = [], []
    for session in sorted((live / "captures").iterdir()):
        if not session.is_dir():
            continue
        findings = []
        journal = {}
        try:
            journal = read_journal(session / "events.jsonl", sources)
        except (OSError, ValueError) as exc:
            findings.append(f"{session.name}: {exc}")
        try:
            manifest = session / "run.json"
            sources.record(manifest)
            archive = read_json(manifest).get("calibration_files", {})
            for cid in CAMS:
                for name in ("board.json", "board_reference.png"):
                    relative = f"{cid}/{name}"
                    archived_path = safe_child(session, f"calibration/{relative}")
                    archived = sources.record(archived_path)
                    selected = sources.hashes[str((calibration / relative).resolve())]
                    if archived != archive.get(f"calibration/{relative}") or archived != selected:
                        cal_differences.append(f"{session.name}/{relative} weicht vom Manifest oder Mess-K ab")
        except (OSError, KeyError, ValueError) as exc:
            findings.append(f"{session.name}: {exc}")
        for partial in sorted(session.glob("*.partial")):
            findings.append(f"{partial}: nicht abgeschlossener Capture-Ordner")
        captures = sorted(session.glob("binding-*/capture.json"))
        result = replay_session(session, captures, sources, context, labels, journal, out)
        result["problems"].extend(findings + (label_errors if not results else []))
        results.append(result)
        print(f"{session.name[:19]}: {result['captures']} Captures, {result['points']} Zeitpunkte, "
              f"{len(result['attempts'])} Versuche, RAM frei {physical_free_mib()} MiB", flush=True)
    if not results:
        raise ValueError(f"Keine Live501-Sitzungen unter {live / 'captures'}")
    after = sources.verify()
    write_report(out, results, sources, after, cal_differences, prepare_s, perf_counter() - start,
                 peak_working_set_mib())
    if sources.hashes != after:
        raise SystemExit("SHA256-Abweichungen im Bericht, Lauf nicht als unverändert werten.")
    print(f"FERTIG: {out / 'BERICHT.md'}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, type=Path, help="LocalDartsData/live501")
    parser.add_argument("--calibration", required=True, type=Path)
    parser.add_argument("--labels", required=True, type=Path, help="PK-18e-Falllistenordner")
    parser.add_argument("--out", required=True, type=Path, help="Neuer oder leerer Ausgabeordner")
    args = parser.parse_args()
    run(args.live, args.calibration, args.labels, args.out)


if __name__ == "__main__":
    main()
