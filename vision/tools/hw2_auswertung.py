"""HW2-Bericht aus vorhandenen Live501-Daten erstellen.

Mit der Vision-Umgebung ausführen. Die Eingaben sind der Live501-Stamm, ein
Match und die eingefrorene Prüfmenge mit durchgänge[].durchgang und .ziele.

Für die Latenz muss der Worker den UTC-Zeitstempel des ausgewerteten Bildsatzes
als image_at in der Dart-Journalzeile (message) oder als after_at_utc im dort
referenzierten Capture-Manifest belegen. captured_at ist der Zeitpunkt der
Dateiveröffentlichung. Monotone after_at/source_t sind keine UTC-Bildzeiten.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
from math import ceil, isfinite
from pathlib import Path
import re
import sqlite3
from statistics import median
import sys
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pk16_live_auswertung import (
    inside, inventory, read_database_snapshot, read_journal, read_json, reduce_darts,
    validate_roots, write_json,
)


NOT_RUN = "NOT_RUN"
CLASSES = ("automatisch korrekt", "korrigiert", "nachgetragen-fehlend", "Fehlbuchung", "Bouncer")
TARGET_TYPES = ("S", "T", "D", "Bull", "Draht", "Außerhalb", "Frei")
LOCK_STATES = {"UNBEKANNT", "TEILENTNAHME"}
LIVE_COMMAND = re.compile(r"(live:[^:]+:)([1-9][0-9]*):([^:]*)")
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
OUTPUT_FILES = ("auswertung.json", "auswertung.html")


def utc_seconds(value):
    """Nur absolute Zeitstempel im angegebenen UTC-Feld umrechnen."""
    if type(value) in (int, float):
        return value if isfinite(value) else None
    if isinstance(value, str):
        try:
            stamp = datetime.fromisoformat(value)
            if stamp.tzinfo is not None:
                return stamp.timestamp()
        except ValueError:
            pass
    return None


def target_type(target):
    if not isinstance(target, str):
        raise ValueError(f"Ungültiges Ziel in der Prüfmenge: {target!r}")
    kind = target.split(":", 1)[0].upper()
    if re.fullmatch(r"[STD](?:[1-9]|1[0-9]|20)", kind):
        return kind[0]
    types = {"BULL": "Bull", "OUTER_BULL": "Bull", "DRAHT": "Draht",
             "AUSSERHALB": "Außerhalb", "FREI": "Frei"}
    if kind not in types:
        raise ValueError(f"Unbekanntes Ziel in der Prüfmenge: {target}")
    return types[kind]


def read_targets(raw):
    targets = {}
    seen = set()
    for visit in json.loads(raw)["durchgänge"]:
        number, codes = visit["durchgang"], visit["ziele"]
        if (type(number) is not int or number < 1 or number in seen
                or not isinstance(codes, list) or not 1 <= len(codes) <= 3):
            raise ValueError(f"Ungültiger oder wiederholter Durchgang in der Prüfmenge: {number}")
        seen.add(number)
        for slot, code in enumerate(codes, 1):
            targets[number, slot] = {"ziel": code, "zielart": target_type(code), "spieler_soll": visit.get("spieler")}
    if not targets:
        raise ValueError("Die Prüfmenge enthält keine Ziele.")
    return targets


def select_match(source, match, events):
    starts = [event for event in events if event["type"] == "MATCH_STARTED"]
    if match == "letztes":
        if starts:
            latest = max(starts, key=lambda event: (utc_seconds(event["at"]), event["match_id"]))
            match = latest["match_id"]
        else:
            exports = [read_json(inside(source, path.relative_to(source).as_posix()))
                       for path in inside(source, "app/confirmations").glob("*.json")]
            if not exports:
                raise ValueError("Kein Match im Ereignisspeicher oder in den Bestätigungsexporten gefunden.")
            match = max(exports, key=lambda doc: (utc_seconds(doc["match"]["started_at"]), doc["match_id"]))["match_id"]
    if not SAFE_ID.fullmatch(match):
        raise ValueError(f"Ungültige Match-ID: {match}")
    path = inside(source, f"app/confirmations/{match}.json")
    export = read_json(path) if path.is_file() else None
    if export is not None and export["match_id"] != match:
        raise ValueError(f"Match-ID im Bestätigungsexport stimmt nicht: {path}")
    selected = [event for event in events if event["match_id"] == match]
    if not selected and export is None and events:
        raise ValueError(f"Match nicht gefunden: {match}")
    return match, selected, export, path


def worker_evidence(source, match):
    detections = defaultdict(list)
    worker_runs, locks, files = [], [], set()
    for path in sorted(inside(source, "captures").glob("*/events.jsonl")):
        relative = path.relative_to(source).as_posix()
        rows = read_journal(inside(source, relative), source)
        binding_context = {}
        for row in rows:
            message = row["message"]
            binding = message.get("binding")
            if row["direction"] == "input" and binding is not None:
                context = message.get("context", message)
                if "command_prefix" in context:
                    binding_context[binding] = context
                    if context.get("match_id") == match:
                        files.add(relative)
                        worker_runs.append((row["at"], context["command_prefix"], row["evidence"],
                                            context.get("visit_id")))
            if row["direction"] != "output":
                continue
            context = binding_context.get(binding, {})
            prefix = context.get("command_prefix")
            seq = message.get("seq")
            if context.get("match_id") != match or not prefix or type(seq) is not int:
                continue
            command = prefix + str(seq)
            if message.get("type") == "dart":
                detections[command].append((row, context, path.parent.name))
            if message.get("type") == "board" and message.get("board") in LOCK_STATES:
                locks.append(dict(art="Sperre", zeit=row["at"], command_id=command,
                                  grund=message.get("evidence") or message["board"],
                                  beleg=row["evidence"], visit_id=context.get("visit_id")))
    return detections, worker_runs, locks, files


def image_time(source, row, context, run, files):
    message = row["message"]
    if "image_at" in message:
        return utc_seconds(message["image_at"]), row["evidence"]
    ref = message.get("capture_ref") or {}
    binding, seq = message["binding"], message["seq"]
    capture = f"binding-{binding}-seq-{seq}"
    identity = dict(run_id=run, capture_id=capture, binding=binding, seq=seq)
    if any(ref.get(key) != value for key, value in identity.items()):
        return None, None
    relative = f"captures/{run}/{capture}/capture.json"
    path = inside(source, relative)
    if not path.is_file():
        return None, None
    files.add(relative)
    manifest = read_json(path)
    if any(manifest.get(key) != value for key, value in identity.items()):
        return None, None
    if any((manifest.get("context") or {}).get(key) != context.get(key)
           for key in ("match_id", "visit_id", "command_prefix")):
        return None, None
    return utc_seconds(manifest.get("after_at_utc")), relative


def latency(source, record, detections, files):
    result = {"status": NOT_RUN, "ms": None}
    if record is None:
        return dict(result, grund="Buchungsereignis fehlt")
    result.update(buchungsbeleg=record["evidence"], gebucht_at=record["at"])
    data = record["data"]
    if data["source"] != "AUTOMATISCH":
        return dict(result, grund="Keine automatische Buchung")
    candidates = detections.get(record["command_id"], [])
    if len(candidates) != 1:
        return dict(result, grund="Worker-Dartmeldung fehlt oder ist nicht eindeutig")
    row, context, run = candidates[0]
    result["journalbeleg"] = row["evidence"]
    if context.get("visit_id") != data["visit_id"] or row["message"].get("segment") != data["segment"]:
        return dict(result, grund="Worker-Dartmeldung und Buchung widersprechen einander")
    image_at, evidence = image_time(source, row, context, run, files)
    booked_at = utc_seconds(record["at"])
    if image_at is None or booked_at is None:
        return dict(result, grund="UTC-Bildzeit oder Buchungszeit fehlt", bildbeleg=evidence)
    if image_at > booked_at:
        return dict(result, grund="Bildzeit liegt nach der Buchungszeit", bild_at=image_at, bildbeleg=evidence)
    return dict(result, status="REPLAY", ms=round((booked_at - image_at) * 1000, 3),
                bild_at=image_at, bildbeleg=evidence)


def visit_number(visit_id):
    match = re.fullmatch(r"v([0-9]+)", visit_id or "")
    return int(match[1]) if match else None


def dart_rows(source, events, export, detections, files):
    records = {e["seq"]: e for e in events if e["type"] == "DART_RECORDED"}
    confirmations = {dart["dart_id"]: dart for dart in export["darts"]} if export else {}
    if events:
        darts = reduce_darts(events)
    else:
        darts = [
            dict(dart, raw_segment=dart.get("detected_field"), effective_segment=dart.get("final_field"),
                 removed=dart.get("verdict") == "entfernt")
            for dart in confirmations.values()
        ]
    for dart in darts:
        record = records.get(dart.get("record_seq"))
        data = record["data"] if record else dart
        confirmation = confirmations.get(dart["dart_id"], {})
        corrected = dart.get("corrected", False)
        if record:
            history = dart["history"]
            last_edit = history[-1]["seq"] if history else record["seq"]
            correction = next((e["type"] for e in reversed(history)
                               if e["type"] in ("DART_CORRECTED", "DART_CORRECTION_RESET")), None)
            corrected = correction == "DART_CORRECTED"
            if confirmation.get("dart_rev", last_edit) != last_edit:
                # Wie im Bestätigungsexport bleibt „unklar“ über spätere Bearbeitungen bestehen.
                confirmation = {"verdict": "unklar"} if confirmation.get("verdict") == "unklar" else {}
        final = dart["effective_segment"]
        removed = dart["removed"]
        source_type = dart.get("source")
        truth = confirmation.get("confirmed_field")
        verdict = confirmation.get("verdict")
        bouncer = confirmation.get("bouncer") is True and final == "MISS"
        has_truth = bouncer or (truth == final and verdict in ("richtig", "korrigiert")) or (
            corrected and verdict != "unklar")
        ground_truth = final if not removed and has_truth else None
        classification = NOT_RUN
        if removed:
            if source_type == "AUTOMATISCH":
                classification = "Fehlbuchung"
        elif bouncer:
            classification = "Bouncer"
        elif source_type == "MANUELL":
            classification = "nachgetragen-fehlend"
        elif source_type == "AUTOMATISCH" and ground_truth is not None:
            classification = "korrigiert" if corrected or verdict == "korrigiert" else "automatisch korrekt"
        yield dict(durchgang=visit_number(data.get("visit_id")) or data.get("visit_no"), slot=data.get("slot"),
                   dart_id=dart["dart_id"], erkannt=dart["raw_segment"] if source_type == "AUTOMATISCH" else None,
                   gebucht=final, ground_truth=ground_truth, klasse=classification,
                   grund="Entfernte Buchung" if removed else "Ground Truth fehlt" if classification == NOT_RUN else None,
                   entfernt=removed, quelle=source_type, bestaetigungsurteil=verdict,
                   latenz=latency(source, record, detections, files))


def assign_targets(targets, observed):
    positions = defaultdict(list)
    for row in observed:
        if not row["entfernt"]:
            positions[row["durchgang"], row["slot"]].append(row)
    result = []
    for (visit, slot), target in sorted(targets.items()):
        candidates = positions.get((visit, slot), [])
        if len(candidates) == 1:
            result.append({**candidates[0], **target})
        else:
            reason = "Slot mehrfach belegt" if candidates else "Kein belegter Dart für diesen Slot"
            result.append(dict(durchgang=visit, slot=slot, **target, dart_id=None, erkannt=None,
                               gebucht=None, ground_truth=None, klasse=NOT_RUN, grund=reason,
                               latenz=dict(status=NOT_RUN, ms=None, grund=reason)))
    for row in observed:
        position = row["durchgang"], row["slot"]
        if row["entfernt"] or position not in targets or len(positions[position]) != 1:
            result.append(dict(row, ziel=None, zielart=None, spieler_soll=None))
    return sorted(result, key=lambda row: (row["durchgang"] or float("inf"),
                                           row["slot"] or float("inf"), row["ziel"] is None))


def timeline(events, worker_runs, locks):
    rows = []
    server_locks = set()
    runs = list(worker_runs)
    for event in events:
        command, data = event["command_id"], event["data"]
        live = LIVE_COMMAND.fullmatch(command)
        if live:
            runs.append((event["at"], f"{live[1]}{live[2]}:", event["evidence"], data.get("visit_id")))
        entry = dict(zeit=event["at"], command_id=command, beleg=event["evidence"], visit_id=data.get("visit_id"))
        if live and live[3] == "end":
            rows.append(dict(entry, art="Worker-Ende", grund="Worker beendet"))
        if ((event["type"] == "BOARD_OBSERVED" and data.get("board") in LOCK_STATES)
                or (event["type"] == "MODE_CHANGED" and data.get("mode") == "AUTOMATIK_GESPERRT")):
            rows.append(dict(entry, art="Sperre", grund=data.get("evidence") or data.get("board") or data["mode"]))
            server_locks.add(command)
    rows.extend(row for row in locks if row["command_id"] not in server_locks)
    known_runs = {}
    for at, prefix, evidence, visit_id in sorted(runs, key=lambda item: utc_seconds(item[0])):
        match = LIVE_COMMAND.fullmatch(prefix)
        if not match:
            continue
        boot, number = match[1], int(match[2])
        previous = known_runs.get(boot, number)
        if number > previous:
            rows.append(dict(art="Worker-Neustart", zeit=at, command_id=prefix, beleg=evidence, visit_id=visit_id,
                             grund=f"Worker-Lauf {previous} → {number}"))
        known_runs[boot] = max(previous, number)
    return sorted(rows, key=lambda item: utc_seconds(item["zeit"]))


def summarize(rows):
    def rates(subset):
        counts = Counter(row["klasse"] for row in subset)
        total = len(subset) - counts[NOT_RUN]
        return dict(ausgewertet=total, not_run=counts[NOT_RUN], klassen={
            name: dict(anzahl=counts[name], quote=counts[name] / total if total else None) for name in CLASSES
        })

    values = sorted(row["latenz"]["ms"] for row in rows if row["latenz"]["status"] == "REPLAY")
    return dict(
        **rates(rows), zielarten={kind: rates([row for row in rows if row["zielart"] == kind]) for kind in TARGET_TYPES},
        latenz=dict(status="REPLAY" if values else NOT_RUN, anzahl=len(values), not_run=len(rows) - len(values),
                    median_ms=median(values) if values else None,
                    p95_ms=values[ceil(.95 * len(values)) - 1] if values else None,
                    max_ms=values[-1] if values else None),
    )


def auswerten(source: Path, match: str, plan: Path, out: Path) -> dict:
    source, plan, out = source.resolve(), plan.resolve(), out.resolve()
    validate_roots(source, out)
    if not source.is_dir():
        raise ValueError(f"Live501-Ordner fehlt: {source}")
    if any((out / name).resolve() == plan for name in OUTPUT_FILES):
        raise ValueError("Ausgabedatei und Prüfmenge müssen verschiedene Pfade haben.")
    if any("holdout" in part.lower() for part in plan.parts):
        raise ValueError("Holdout als Prüfmenge ist unzulässig.")
    before = inventory(source)
    plan_raw = plan.read_bytes()
    out.mkdir(parents=True, exist_ok=True)
    try:
        targets = read_targets(plan_raw)
        db = inside(source, "app/localdarts.db")
        events = read_database_snapshot(db, out) if db.is_file() else []
        match, events, export, export_path = select_match(source, match, events)
        detections, runs, locks, files = worker_evidence(source, match)
        files.update(("app/localdarts.db", "app/localdarts.db-wal", export_path.relative_to(source).as_posix()))
        darts = assign_targets(targets, list(dart_rows(source, events, export, detections, files)))
        report = dict(schema="localdarts.hw2-auswertung/1", status="REPLAY", match_id=match,
                      darts=darts, zusammenfassung=summarize(darts), ereignisse=timeline(events, runs, locks))
    finally:
        if before != inventory(source) or plan_raw != plan.read_bytes():
            raise ValueError("Quelldaten oder Prüfmenge wurden während der Auswertung verändert.")
    report["quellen"] = dict(
        live501=str(source), unveraendert=True,
        pruefmenge=dict(pfad=str(plan), sha256=sha256(plan_raw).hexdigest()),
        inventar_sha256=sha256(json.dumps(before, sort_keys=True).encode()).hexdigest(),
        dateien={path: before[path] for path in sorted(files & before.keys())},
    )
    with TemporaryDirectory(prefix="hw2-", dir=out) as temp:
        staging = Path(temp)
        write_json(staging / OUTPUT_FILES[0], report)
        (staging / OUTPUT_FILES[1]).write_text(render_html(report), encoding="utf-8")
        for name in OUTPUT_FILES:
            (staging / name).replace(out / name)
    return report


# Verwendete Tokens aus app/src/localdarts/server/static/app.css.
STYLE = """
:root {
  color-scheme: dark;
  --font: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI Variable", "Segoe UI", system-ui, sans-serif;
  --type-large: 2.25em; --type-heading: 1.25em; --type-footnote: .875em;
  --space-1: 8px; --space-2: 16px; --space-3: 24px;
  --radius-card: 12px;
  --bg: #141518; --panel: #212328; --fg: #f5f6f8; --dim: #b7beca;
  --separator: #3a3e47; --accent: #83baff; --warn: #ffcc85;
  --shadow-card: 0 2px 8px rgb(0 0 0 / 18%);
}
@media (prefers-color-scheme: light) {
  :root {
    color-scheme: light;
    --bg: #f1f2f5; --panel: #fff; --fg: #181a20; --dim: #505763;
    --separator: #d6dae2; --accent: #004da8; --warn: #744711;
    --shadow-card: 0 2px 8px rgb(29 44 68 / 8%);
  }
}
* { box-sizing: border-box; }
body { background: var(--bg); color: var(--fg); font: 1rem/1.5 var(--font); margin: 0; }
main { max-width: 82rem; margin: auto; padding: var(--space-3) var(--space-2); }
h1 { font-size: var(--type-large); margin: 0; }
h2 { font-size: var(--type-heading); margin: 0 0 var(--space-1); }
section { background: var(--panel); border: 1px solid var(--separator); border-radius: var(--radius-card);
  box-shadow: var(--shadow-card); margin-block: var(--space-2); padding: var(--space-2); }
p { margin: 0 0 var(--space-1); }
.meta { color: var(--dim); font-size: var(--type-footnote); overflow-wrap: anywhere; }
.table { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { padding: var(--space-1); text-align: left; border-bottom: 1px solid var(--separator); }
.not-run { color: var(--warn); }
a { color: var(--accent); }
"""


def html_table(headers, rows):
    head = "".join(f'<th scope="col">{escape(header)}</th>' for header in headers)

    def cell(value):
        attr = ' class="not-run"' if value == NOT_RUN else ""
        return f"<td{attr}>{escape(str(value)) if value is not None else '–'}</td>"

    body = "".join("<tr>" + "".join(cell(value) for value in row) + "</tr>" for row in rows)
    return f'<div class="table" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def render_html(report):
    summary = report["zusammenfassung"]
    lat = summary["latenz"]

    def ms(value):
        return f"{value:g} ms" if value is not None else NOT_RUN

    def rate_row(label, rates):
        values = rates["klassen"]
        return [label, rates["ausgewertet"], rates["not_run"], *(
            f"{values[name]['anzahl']} ({values[name]['quote']:.1%})"
            if values[name]["quote"] is not None else None for name in CLASSES
        )]

    rates = html_table(("Zielart", "Ausgewertet", NOT_RUN, *CLASSES), [
        rate_row("Gesamt", summary),
        *(rate_row(kind, rates) for kind, rates in summary["zielarten"].items()),
    ])
    darts = html_table(("Durchgang", "Slot", "Dart-ID", "Ziel", "Erkannt", "Gebucht",
                        "Ground Truth", "Klasse", "Latenz", "Hinweis"), [
        (d["durchgang"], d["slot"], d["dart_id"], d["ziel"], d["erkannt"], d["gebucht"],
         d["ground_truth"], d["klasse"], ms(d["latenz"]["ms"]), d["grund"] or d["latenz"].get("grund"))
        for d in report["darts"]
    ])
    events = html_table(("Zeit (UTC)", "Art", "Durchgang", "Grund", "Beleg"), [
        (datetime.fromtimestamp(utc_seconds(e["zeit"]), timezone.utc).isoformat(),
         e["art"], visit_number(e.get("visit_id")), e["grund"], e["beleg"]) for e in report["ereignisse"]
    ]) if report["ereignisse"] else "<p>Keine belegten Ereignisse im ausgewählten Match.</p>"
    sources = report["quellen"]
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>HW2 · Live501-Auswertung</title><style>{STYLE}</style></head>
<body><main>
<h1>HW2 · Live501-Auswertung</h1>
<p class="meta">Match {escape(report['match_id'])} · {report['status']} · <a href="auswertung.json">JSON mit Belegen</a></p>
<section><h2>Erkennungsquote</h2>{rates}
<p class="meta">Nenner je Zeile sind die ausgewerteten Darts. Entfernte automatische Buchungen zählen als Fehlbuchungen zur Gesamtquote.</p></section>
<section><h2>Latenz vom Bild bis zur Serverbuchung</h2>
<p>{lat['anzahl']} gemessen · {lat['not_run']} {NOT_RUN}</p>
<p>Median {ms(lat['median_ms'])} · 95. Perzentil {ms(lat['p95_ms'])} · Max {ms(lat['max_ms'])}</p></section>
<section><h2>Darts</h2>{darts}</section>
<section><h2>Sperren und Worker-Neustarts</h2>{events}</section>
<p class="meta">Prüfmenge (SHA-256) {sources['pruefmenge']['sha256']}<br>
Live501 {escape(sources['live501'])} · Quellen unverändert</p>
</main></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("live501", type=Path)
    parser.add_argument("--match", required=True, metavar="ID|letztes")
    parser.add_argument("--pruefmenge", required=True, type=Path, metavar="JSON")
    parser.add_argument("--out", required=True, type=Path, metavar="ORDNER")
    args = parser.parse_args()
    try:
        report = auswerten(args.live501, args.match, args.pruefmenge, args.out)
    except (OSError, sqlite3.Error, ValueError, KeyError) as exc:
        parser.exit(1, f"HW2-Auswertung: {exc}\n")
    print(f"HW2 · {report['match_id']} · Bericht in {args.out.resolve()}")


if __name__ == "__main__":
    main()
