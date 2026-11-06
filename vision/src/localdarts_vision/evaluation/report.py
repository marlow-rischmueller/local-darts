"""PK-14 Ausgabedateien: `results.jsonl`, `summary.json`, `summary.md`, `timing.json`."""
from __future__ import annotations

import json
import math
import os
import platform
from collections.abc import Iterable, Mapping, Sequence
from enum import Enum
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .score import DISTANCE_NOTE, OUTCOMES, aggregate, distance_stats

GROUPS = (
    ("ring", "ring"), ("darts_on_board", "darts_on_board"), ("truth_class", "truth_class"),
    ("dart_set", "dart_set"), ("dataset_id", "dataset_id"), ("verdeckung", "occlusion.value"),
    ("tag", "tags"), ("grund", "reason"), ("grund_kamera", "kamera_grund"),
)
TIMING_KEYS = ("bilddekodierung", "lage", "verfahren", "fusion", "summe")


def clean(obj: Any) -> Any:
    """JSON-fähig und deterministisch: numpy-Werte, Enums und Pfade umwandeln, NaN/Inf als `null`."""
    if isinstance(obj, Enum):
        return clean(obj.value)
    if isinstance(obj, Mapping):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return clean(obj.tolist())
    if isinstance(obj, np.generic):
        return clean(obj.item())
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, Path):
        return str(obj)
    return obj


def dumps(obj: Any, **kwargs: Any) -> str:
    return json.dumps(clean(obj), ensure_ascii=False, allow_nan=False, **kwargs)


def jsonl_bytes(rows: Iterable[Mapping[str, Any]]) -> bytes:
    return "".join(dumps(row) + "\n" for row in rows).encode("utf-8")


def flat_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """Ergebniszeile mit den Schlüsseln, nach denen gruppiert wird."""
    result = row.get("ergebnis") or {}
    flat = dict(row)
    flat["reason"] = result.get("reason")
    flat["kamera_grund"] = [f"{camera}:{entry.get('reason')}"
                            for camera, entry in sorted((result.get("cameras") or {}).items())]
    return flat


def build_summary(meta: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], excluded: Mapping[str, int],
                  extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    flat = [flat_row(row) for row in rows]
    failed = sum(1 for row in rows if row.get("lage_fehler"))
    summary: dict[str, Any] = {
        "meta": dict(meta),
        "n_platzierungen": len(rows),
        "ausgeschlossen": {"gesamt": sum(excluded.values()), "gruende": dict(sorted(excluded.items()))},
        "lage_fehler": {"anzahl": failed, "von": len(rows)},
        "gesamt": aggregate(flat),
        "falsch_sicher_nach_truth_class": aggregate(flat)["falsch_sicher_nach_truth_class"],
        "soll_abstand_mm": distance_stats(flat),
        "gruppen": {name: aggregate(flat, by=key) for name, key in GROUPS},
    }
    summary.update(extra or {})
    return summary


# --- Laufzeit ----------------------------------------------------------------------------------------


def stats(values: Sequence[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "median": None, "p95": None, "max": None}
    return {"n": len(values), "median": float(np.median(values)),
            "p95": float(np.percentile(values, 95)), "max": float(max(values))}


def environment() -> dict[str, Any]:
    return {"prozessor": platform.processor(), "maschine": platform.machine(), "system": platform.platform(),
            "python": platform.python_version(), "opencv": cv2.__version__,
            "opencv_threads": cv2.getNumThreads(), "cpu_zahl": os.cpu_count()}


def timing_document(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Getrennt: Bilddekodierung, Lage, jede Kamera, Fusion, Summe (je Platzierung, Sekunden)."""
    cameras = sorted({c for record in records for c in (record.get("kameras") or {})})
    overall = {key: stats([r[key] for r in records if r.get(key) is not None]) for key in TIMING_KEYS}
    overall.update({f"kamera_{c}": stats([r["kameras"][c] for r in records if c in (r.get("kameras") or {})])
                    for c in cameras})
    return {"einheit": "s", "n": len(records), "gesamt": overall,
            "umgebung": environment(), "je_platzierung": list(records)}


def automat_timing_document(timing: Mapping[str, Any]) -> dict[str, Any]:
    """Automat: `feed_s` je Zustand, `init_s` und `summe_s` je Szene.

    Kamera- und Fusionszeit sind ohne Eingriff in `detection/` nicht getrennt messbar: `null`.
    """
    states = list(timing["zustaende"])
    return {"einheit": "s", "modus": "automat", "kamera": None, "fusion": None,
            "vermerk": "Kamera- und Fusionszeit sind im Automaten nicht getrennt messbar (null); "
                       "ausgewiesen sind feed_s je Zustand sowie init_s und summe_s je Szene.",
            "n": len(states),
            "gesamt": {"feed_s": stats([s["feed_s"] for s in states]),
                       "bilddekodierung": stats([s["bilddekodierung"] for s in states]),
                       "summe": stats([s["summe"] for s in states])},
            "umgebung": environment(), "je_zustand": states, "je_szene": list(timing["szenen"])}


# --- Markdown ----------------------------------------------------------------------------------------


def _pct(share: float | None, interval: Sequence[float] | None) -> str:
    if share is None:
        return "-"
    text = f"{100 * share:.1f} %"
    return text if not interval else f"{text} [{100 * interval[0]:.1f}; {100 * interval[1]:.1f}]"


def _row(name: str, agg: Mapping[str, Any]) -> str:
    cells = [name, str(agg["n"]), *(str(agg[o]) for o in OUTCOMES),
             _pct(agg["feld_korrekt_anteil"], agg["feld_korrekt_anteil_wilson"]),
             _pct(agg["falsch_sicher_anteil_von_sicher"], agg["falsch_sicher_anteil_von_sicher_wilson"])]
    return "| " + " | ".join(cells) + " |"


def _table(title: str, groups: Mapping[str, Mapping[str, Any]]) -> list[str]:
    head = ["Gruppe", "n", *OUTCOMES, "Feld korrekt [95 % Wilson]", "falsch sicher von sicher [95 % Wilson]"]
    lines = [f"## {title}", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += [_row(name, agg) for name, agg in groups.items()]
    return lines + [""]


def summary_markdown(summary: Mapping[str, Any]) -> str:
    meta = summary["meta"]
    lines = ["# PK-14 Auswertung", "",
             f"- Verfahren: {meta['verfahren']}, Modus: {meta['modus']}, Lage: {meta['lage']}, "
             f"Bild: {meta['frame']}",
             f"- Datensätze: {', '.join(f'{k} ({v})' for k, v in meta['splits'].items())}",
             f"- Git: {meta['git'].get('commit')} (dirty: {meta['git'].get('dirty')})",
             f"- Platzierungen bewertet: {summary['n_platzierungen']}, ausgeschlossen: "
             f"{summary['ausgeschlossen']['gesamt']} {summary['ausgeschlossen']['gruende']}",
             f"- Lagefehler (Platzierung unkorrigiert gerechnet): {summary['lage_fehler']['anzahl']} "
             f"von {summary['lage_fehler']['von']}", ""]
    if "entnahme" in summary:
        lines += ["Hinweis: Handplatzierte Darts ohne Wurfdynamik. Das Ergebnis ist kein Wurfnachweis.",
                  f"- Entnahme: erwartet {summary['entnahme']['erwartet']}, "
                  f"leer gemeldet {summary['entnahme']['leer_gemeldet']}",
                  f"- Ereignisse ohne Platzierung: {summary.get('ereignisse_ohne_platzierung', 0)}", ""]
    lines += _table("Gesamt", {"gesamt": summary["gesamt"]})
    lines += [f"- falsch sicher nach truth_class: {summary['falsch_sicher_nach_truth_class']} "
              "(grenznah = bestätigtes Label, nicht als Millimeterwahrheit geprüft)", ""]
    distance = summary["soll_abstand_mm"]
    lines += [f"- Abstand zur bestätigten Position (nur feld_sicher, n={distance['n']}): "
              f"Median {distance['median']}, P90 {distance['p90']} mm. {DISTANCE_NOTE}.", ""]
    lines += [f"- Fehlerarten: {summary['gesamt']['fehlerarten']}", ""]
    for name, groups in summary["gruppen"].items():
        lines += _table(f"Gruppe {name}", groups)
    return "\n".join(lines) + "\n"
