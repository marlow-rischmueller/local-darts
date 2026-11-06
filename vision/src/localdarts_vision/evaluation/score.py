"""PK-14 Einstufung und Aggregate (rein funktional, ohne Dateizugriff).

Vergleichsgröße ist das Feld. Die bestätigte Position ist Augenmaß (±3 mm) und keine Millimeterwahrheit.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import numpy as np

OUTCOMES = ("korrekt_sicher", "korrekt_unsicher", "falsch_sicher", "falsch_unsicher", "nicht_erkannt")
WILSON_Z = 1.959963984540054   # 95 %
FEHLERARTEN = ("sektor", "ring", "bull", "miss", "beides")

SHARES = (
    ("feld_korrekt_anteil", ("korrekt_sicher", "korrekt_unsicher")),
    ("sicher_anteil", ("korrekt_sicher", "falsch_sicher")),
    ("unsicher_anteil", ("korrekt_unsicher", "falsch_unsicher")),
    ("nicht_erkannt_anteil", ("nicht_erkannt",)),
)


def wilson_interval(k: int, n: int, z: float = WILSON_Z) -> tuple[float, float] | None:
    """Wilson-Intervall (95 %) für k von n; bei n == 0 `None`."""
    if n <= 0:
        return None
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    margin = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    low = 0.0 if k == 0 else max(0.0, center - margin)
    high = 1.0 if k == n else min(1.0, center + margin)
    return (low, high)


# --- Einstufung --------------------------------------------------------------------------------------


def classify(placement: Any, result: Any) -> str:
    """Einstufung nach Feld. `KEIN_TREFFER` ist `nicht_erkannt`; sonst zählt allein das Feld."""
    verdict = str(getattr(result.verdict, "value", result.verdict))
    if verdict == "KEIN_TREFFER":
        return "nicht_erkannt"
    if verdict not in ("SICHER", "UNSICHER"):
        raise ValueError(f"Unbekanntes Urteil {verdict!r}")
    if result.field is None:
        raise ValueError("Verfahren meldet ein Urteil ohne Feld")
    suffix = "sicher" if verdict == "SICHER" else "unsicher"
    return f"{'korrekt' if result.field == placement.field else 'falsch'}_{suffix}"


def _parts(field_name: str) -> tuple[str, int | None]:
    if field_name == "MISS":
        return "miss", None
    if field_name in ("S25", "D25"):
        return "bull", None
    return {"S": "single", "D": "double", "T": "triple"}[field_name[0]], int(field_name[1:])


def fehlerart(truth_field: str, result_field: str) -> str | None:
    """Art des Fehlers bei abweichendem Feld, sonst `None`. MISS vor Bull vor Sektor und Ring."""
    if truth_field == result_field:
        return None
    ring_a, number_a = _parts(truth_field)
    ring_b, number_b = _parts(result_field)
    if (ring_a == "miss") != (ring_b == "miss"):
        return "miss"
    if ring_a == "bull" or ring_b == "bull":
        return "bull"
    if ring_a == ring_b:
        return "sektor"
    if number_a == number_b:
        return "ring"
    return "beides"


# --- Aggregate ---------------------------------------------------------------------------------------


def _share(count: int, n: int) -> tuple[float | None, list[float] | None]:
    if n <= 0:
        return None, None
    interval = wilson_interval(count, n)
    return count / n, list(interval)


def _lookup(row: Mapping[str, Any], path: str) -> Any:
    value: Any = row
    for part in path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            return None
        value = value[part]
    return value


def _aggregate(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    counts = Counter(row.get("outcome") for row in rows)
    n = len(rows)
    agg: dict[str, Any] = {"n": n}
    for outcome in OUTCOMES:
        agg[outcome] = counts.get(outcome, 0)
    for name, parts in SHARES:
        agg[name], agg[f"{name}_wilson"] = _share(sum(counts.get(p, 0) for p in parts), n)
    sicher = counts.get("korrekt_sicher", 0) + counts.get("falsch_sicher", 0)
    agg["sicher_n"] = sicher
    name = "falsch_sicher_anteil_von_sicher"
    agg[name], agg[f"{name}_wilson"] = _share(counts.get("falsch_sicher", 0), sicher)
    agg["falsch_sicher_nach_truth_class"] = dict(sorted(Counter(
        str(row.get("truth_class")) for row in rows if row.get("outcome") == "falsch_sicher").items()))
    agg["fehlerarten"] = dict(sorted(Counter(
        row["fehlerart"] for row in rows if row.get("fehlerart")).items()))
    return agg


def aggregate(rows: Iterable[Mapping[str, Any]], by: str | None = None) -> dict[str, Any]:
    """Zähler, Anteile (mit Wilson-Intervall) und `n`. Mit `by`: `{Gruppe: Aggregat}`.

    `by` ist ein Zeilenschlüssel (mit Punkt für Verschachtelung). Listenwerte (z. B. Tags) ordnen die Zeile
    jeder genannten Gruppe zu. Anteile sind bei `n == 0` oder Nenner 0 `None`, nie 0.
    """
    rows = list(rows)
    if by is None:
        return _aggregate(rows)
    groups: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        value = _lookup(row, by)
        keys = value if isinstance(value, (list, tuple)) else [value]
        for key in dict.fromkeys(("unbekannt" if k is None else str(k)) for k in keys):
            groups.setdefault(key, []).append(row)
    return {key: _aggregate(groups[key]) for key in sorted(groups)}


def distance_stats(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Median und P90 des Abstands Ergebnis zu bestätigter Position, nur für `feld_sicher`.

    Die bestätigte Position hat ±3 mm Augenmaß; das ist keine Positionswahrheit.
    """
    values = [float(row["soll_abstand_mm"]) for row in rows
              if row.get("truth_class") == "feld_sicher" and row.get("soll_abstand_mm") is not None]
    if not values:
        return {"n": 0, "median": None, "p90": None, "hinweis": DISTANCE_NOTE}
    return {"n": len(values), "median": float(np.median(values)),
            "p90": float(np.percentile(values, 90)), "hinweis": DISTANCE_NOTE}


DISTANCE_NOTE = "Abstand zur bestätigten Position (Augenmaß ±3 mm), keine Positionswahrheit"
