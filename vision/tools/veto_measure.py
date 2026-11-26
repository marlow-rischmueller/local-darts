"""P1.2b Messwerkzeug für das Objektveto (REPLAY, nur lesend, wiederaufnehmbar).

Läuft die reine Funktion ``detection.object_veto`` über eine Fallliste realer Bildsätze und erzeugt Tabellen:
Fehlablehnungen leerer Bildsätze, Erkennungen belegter Bildsätze, Abstand zur Schwelle, Laufzeit.

Fallliste (JSON-Liste) im Format der PK-18e-Vorqualifizierung (``cases-corrected.json``): je Fall ``case``, ``kind``
(live|dataset), ``label`` (LEER|OBJEKT|UNBEKANNT), ``tags``, ``paths`` {Kamera: Bild}, ``expected`` {Kamera: sha256}.
Optionale Annotationen (``visual-audit.json``: {case: {label, reason}}) überschreiben das Label. Die Labels sind lokale
Daten, nicht Teil des Repos. ``states_holdout`` wird verweigert (Holdout nie zur Abstimmung).

Aufruf (aus ``vision``):
  .venv\\Scripts\\python.exe -B tools\\veto_measure.py --cases <cases.json> [--audit <audit.json>]
      --calibration %USERPROFILE%\\LocalDartsData\\calibration\\2026-11-06_abend --out <Ausgabeordner>
Ausgaben: ``rows.jsonl`` (je Kamerazeile, Fortsetzung überspringt Vorhandenes), ``progress.txt``, ``summary.json``,
``tables.md``. Ein Prozess, OpenCV/BLAS je ein Thread.
"""
from __future__ import annotations

import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse
import hashlib
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from localdarts_vision.calibration import load_calibrations  # noqa: E402
from localdarts_vision.detection import object_veto as ov  # noqa: E402

CAMS = ("S15", "S16", "S20")
LIVE_KEY_RUN = "2026-11-21T173819"  # Live-Test 1 mit Capture 2/5/52/54/56


def _read_image(path: str, expected: str | None) -> tuple[np.ndarray, str]:
    data = Path(path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if expected and digest != expected:
        raise SystemExit(f"Hash weicht ab (Quelle verändert?): {path}")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"Bild nicht dekodierbar: {path}")
    return img, digest


def _row(camera: ov.CameraVeto) -> dict:
    return dict(veto=camera.veto, reason=camera.reason, detail=camera.detail,
                zones={k: [v.n, v.l] for k, v in camera.zones.items()}, drift_px=camera.drift_px,
                color_bounds_ok=camera.color_bounds_ok, invalid_board_px=camera.invalid_board_px)


def load_cases(cases_path: Path, audit_path: Path | None) -> list[dict]:
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path else {}
    for c in cases:
        if any("states_holdout" in p.replace("\\", "/") for p in c["paths"].values()):
            raise SystemExit(f"Holdout-Pfad verweigert: {c['case']}")
        if c["case"] in audit:
            c["label"] = audit[c["case"]]["label"]
            c["tags"] = list(c.get("tags", [])) + ["sichtpruefung"]
    return cases


def measure(cases: list[dict], calibration: Path, out: Path) -> None:
    cv2.setNumThreads(1)
    out.mkdir(parents=True, exist_ok=True)
    rows_path = out / "rows.jsonl"
    done: dict[tuple[str, str], dict] = {}
    if rows_path.exists():
        lines = rows_path.read_text(encoding="utf-8").splitlines()
        good = []
        for i, line in enumerate(lines):
            try:
                good.append(json.loads(line))
            except json.JSONDecodeError:
                if i != len(lines) - 1:
                    raise SystemExit("rows.jsonl: beschädigte Zeile mitten in der Datei")
        if len(good) != len(lines):
            rows_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in good), encoding="utf-8")
        done = {(r["case"], r["camera"]): r for r in good}
    cache = {(r["camera"], r["sha256"]): r for r in done.values()}
    cals = load_calibrations(calibration)
    refs = {cid: cv2.imread(str(calibration / cid / "board_reference.png"), cv2.IMREAD_COLOR) for cid in cals}
    t0 = time.perf_counter()
    contexts = ov.prepare_contexts(cals, refs)
    prepare_s = time.perf_counter() - t0
    (out / "prepare.json").write_text(json.dumps(dict(prepare_s=prepare_s, rois={k: v.roi for k, v in contexts.items()},
                                                      calibration=str(calibration))), encoding="utf-8")
    start = time.time()
    with rows_path.open("a", encoding="utf-8") as f:
        for i, c in enumerate(cases):
            for cam in CAMS:
                if (c["case"], cam) in done:
                    continue
                img, digest = _read_image(c["paths"][cam], c.get("expected", {}).get(cam))
                hit = cache.get((cam, digest))
                if hit:
                    result, seconds = {k: hit[k] for k in ("veto", "reason", "detail", "zones", "drift_px",
                                                          "color_bounds_ok", "invalid_board_px")}, None
                else:
                    t = time.perf_counter()
                    result = _row(ov.check_camera(contexts[cam], img))
                    seconds = time.perf_counter() - t
                rec = dict(case=c["case"], camera=cam, sha256=digest, seconds=seconds, **result)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                done[(c["case"], cam)] = rec
                cache[(cam, digest)] = rec
            if i % 10 == 0:
                (out / "progress.txt").write_text(f"{i + 1}/{len(cases)} Fälle, {round(time.time() - start)} s\n",
                                                  encoding="utf-8")
    (out / "progress.txt").write_text(f"FERTIG {len(cases)}/{len(cases)} Fälle\n", encoding="utf-8")


def _category(c: dict) -> str:
    case = c["case"]
    if LIVE_KEY_RUN in case:
        for seq, phase, name in ((52, "after", "Hand Capture 52"), (54, "after", "Hand Capture 54"),
                                 (5, "after", "Dart Capture 5"), (2, "before", "Farbstich Capture 2"),
                                 (56, "after", "Leer Capture 56")):
            if case.endswith(f"-seq-{seq}/{phase}"):
                return name
    if c["kind"] == "dataset":
        return "Datensatz " + ("leer" if c["label"] == "LEER" else "belegt" if c["label"] == "OBJEKT" else "?")
    if "confirmed105" in c.get("tags", []) and case.endswith("/after"):
        field = c["tags"][2] if len(c["tags"]) > 2 else "?"
        zone = "MISS" if field == "MISS" else "Double" if field.startswith("D") else "Board innen"
        return f"Live bestätigt nachher ({zone})"
    if "sichtpruefung" in c.get("tags", []):
        return "Live sichtgeprüft belegt"
    return f"Live sonstige {c['label']}"


def summarize(cases: list[dict], out: Path) -> dict:
    rows = defaultdict(dict)
    for line in (out / "rows.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        rows[r["case"]][r["camera"]] = r
    missing = [c["case"] for c in cases if len(rows.get(c["case"], {})) != 3]
    if missing:
        raise SystemExit(f"{len(missing)} Fälle unvollständig; erst messen")
    thr = ov.VETO_MIN_COMPONENT_PX

    def board_l(c):  # stärkste Kamera im Prüfraum ≤170 mm
        return max(rows[c["case"]][cam]["zones"].get("board", [0, -1])[1] for cam in CAMS)

    def band_l(c):
        return max(rows[c["case"]][cam]["zones"].get("ring170_230", [0, -1])[1] for cam in CAMS)

    def vetoed(c):
        return any(rows[c["case"]][cam]["veto"] for cam in CAMS)

    def reasons(c):
        return sorted({f"{cam}:{rows[c['case']][cam]['reason']}" for cam in CAMS if rows[c["case"]][cam]["veto"]})

    table = []
    groups = defaultdict(list)
    for c in cases:
        groups[(c["kind"], c["label"])].append(c)
    for (kind, label), cs in sorted(groups.items()):
        ls = sorted(board_l(c) for c in cs)
        bs = sorted(band_l(c) for c in cs)
        unique = len({tuple(c["expected"][cam] for cam in CAMS) for c in cs})
        table.append(dict(kind=kind, label=label, sets=len(cs), unique_sets=unique, veto=sum(vetoed(c) for c in cs),
                          reasons=dict(Counter(r.split(":")[1] for c in cs for r in reasons(c))),
                          board_L_min=ls[0], board_L_median=ls[len(ls) // 2], board_L_max=ls[-1],
                          band_L_min=bs[0], band_L_max=bs[-1], band_veto_hypothetical=sum(b >= thr for b in bs)))
    cats = defaultdict(list)
    for c in cases:
        cats[_category(c)].append(c)
    cat_table = []
    for name, cs in sorted(cats.items()):
        ls = sorted(board_l(c) for c in cs)
        cat_table.append(dict(category=name, label=Counter(c["label"] for c in cs).most_common(1)[0][0], sets=len(cs),
                              veto=sum(vetoed(c) for c in cs), veto_by_board=sum(any(
                                  rows[c["case"]][cam]["reason"] == "objekt_im_board" for cam in CAMS) for c in cs),
                              board_L_min=ls[0], board_L_max=ls[-1]))
    # Schwellenwahl offenlegen: Abstimmung auf Live, Prüfung auf Datensätzen.
    live_empty = max((board_l(c) for c in groups[("live", "LEER")]), default=None)
    live_obj = min((board_l(c) for c in groups[("live", "OBJEKT")]), default=None)
    ds_empty = max((board_l(c) for c in groups[("dataset", "LEER")]), default=None)
    ds_obj = min((board_l(c) for c in groups[("dataset", "OBJEKT")]), default=None)
    tuning = dict(rule="Schwelle fest (VETO_MIN_COMPONENT_PX); Kennzahlen: max. L leer / min. L belegt / geometrisches Mittel (Live)",
                  live_empty_max_L=live_empty, live_object_min_L=live_obj,
                  geometric_mean=(math.sqrt(max(live_empty, 1) * live_obj) if live_empty is not None and live_obj else None),
                  threshold=thr, dataset_empty_max_L=ds_empty, dataset_object_min_L=ds_obj)
    false_rejections = [dict(case=c["case"], reasons=reasons(c), board_L=board_l(c))
                        for c in cases if c["label"] == "LEER" and vetoed(c)]
    misses = [dict(case=c["case"], category=_category(c), board_L=board_l(c))
              for c in cases if c["label"] == "OBJEKT" and not vetoed(c)]
    secs = [r["seconds"] for rr in rows.values() for r in rr.values() if r["seconds"] is not None]
    summary = dict(threshold=thr, max_radius_mm=ov.VETO_MAX_RADIUS_MM, groups=table, categories=cat_table,
                   tuning=tuning, false_rejections=false_rejections, misses=misses,
                   camera_seconds=dict(n=len(secs), median=float(np.median(secs)) if secs else None,
                                       p95=float(np.percentile(secs, 95)) if secs else None,
                                       max=max(secs) if secs else None))
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    md = [f"# Objektveto – Tabellen (REPLAY), Schwelle L ≥ {thr} px im Board ≤ {ov.VETO_MAX_RADIUS_MM:g} mm", "",
          "| Art | Label | Bildsätze | eindeutig | Veto | Gründe | L≤170 min/med/max | L 170–230 min/max | hyp. Veto 170–230 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for t in table:
        md.append(f"| {t['kind']} | {t['label']} | {t['sets']} | {t['unique_sets']} | {t['veto']} | {t['reasons']} | "
                  f"{t['board_L_min']}/{t['board_L_median']}/{t['board_L_max']} | {t['band_L_min']}/{t['band_L_max']} | "
                  f"{t['band_veto_hypothetical']} |")
    md += ["", "| Kategorie | Label | Bildsätze | Veto | davon Objekt ≤170 | L≤170 min/max |", "|---|---|---|---|---|---|"]
    for t in cat_table:
        md.append(f"| {t['category']} | {t['label']} | {t['sets']} | {t['veto']} | {t['veto_by_board']} | "
                  f"{t['board_L_min']}/{t['board_L_max']} |")
    md += ["", f"Schwellenwahl: {json.dumps(tuning, ensure_ascii=False)}", "",
           f"Laufzeit je Kamera (s): {json.dumps(summary['camera_seconds'])}", "",
           f"Fehlablehnungen leer: {len(false_rejections)}; übersehene Objektfälle: {len(misses)}"]
    md += [f"- übersehen: {m['category']} {m['case']} L={m['board_L']}" for m in misses]
    (out / "tables.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cases", type=Path, required=True)
    ap.add_argument("--audit", type=Path)
    ap.add_argument("--calibration", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--summary-only", action="store_true")
    args = ap.parse_args(argv)
    cases = load_cases(args.cases, args.audit)
    if not args.summary_only:
        measure(cases, args.calibration, args.out)
    s = summarize(cases, args.out)
    print(json.dumps(dict(groups=s["groups"], tuning=s["tuning"], seconds=s["camera_seconds"]), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
