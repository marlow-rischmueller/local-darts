"""PK-14 score.py: Einstufung und Aggregate (rein funktional)."""
from __future__ import annotations

import json
import math

import pytest

from evaluation_fakes import (
    S20_POS,
    Place,
    Scene,
    build_dataset,
    make_result,
)
from localdarts_vision.evaluation import score, truth


@pytest.fixture
def placement(tmp_path):
    """Wahrheit S20 (Einzelfeld Mitte)."""
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    (p,) = truth.load_placements(built.path, "dev")
    assert p.field == "S20"
    return p


def test_classify_kein_treffer_is_nicht_erkannt(placement):
    assert score.classify(placement, make_result("KEIN_TREFFER")) == "nicht_erkannt"


@pytest.mark.parametrize("verdict,field,expected", [
    ("SICHER", "S20", "korrekt_sicher"),
    ("UNSICHER", "S20", "korrekt_unsicher"),
    ("SICHER", "S5", "falsch_sicher"),
    ("UNSICHER", "S5", "falsch_unsicher"),
    ("SICHER", "T20", "falsch_sicher"),        # richtige Zahl, falscher Ring
    ("UNSICHER", "D20", "falsch_unsicher")])
def test_classify_compares_the_field_exactly(placement, verdict, field, expected):
    assert score.classify(placement, make_result(verdict, field, 0.0, 130.0)) == expected


def test_classify_does_not_use_position_only_the_field(placement):
    # Position stimmt nahezu, Feld ist aber ein anderes: falsch.
    assert score.classify(placement, make_result("SICHER", "T20", 0.0, 130.0)) == "falsch_sicher"
    # Position weit weg, Feld gleich: korrekt (die Position ist keine Wahrheit).
    assert score.classify(placement, make_result("SICHER", "S20", 50.0, 50.0)) == "korrekt_sicher"


# --- Wilson-Intervall ---------------------------------------------------------------------------


def test_wilson_known_values():
    low, high = score.wilson_interval(5, 10)
    assert low == pytest.approx(0.2366, abs=1e-3)
    assert high == pytest.approx(0.7634, abs=1e-3)
    low, high = score.wilson_interval(0, 10)
    assert low == pytest.approx(0.0, abs=1e-9)
    assert high == pytest.approx(0.2775, abs=1e-3)
    low, high = score.wilson_interval(10, 10)
    assert high == pytest.approx(1.0, abs=1e-9)
    assert low == pytest.approx(0.7225, abs=1e-3)


def test_wilson_is_not_the_normal_approximation():
    # Normalnaeherung bei 0 von 20 waere (0, 0); Wilson hat eine echte obere Grenze.
    _, high = score.wilson_interval(0, 20)
    assert high > 0.1


def test_wilson_with_no_observations_is_none():
    assert score.wilson_interval(0, 0) is None


# --- aggregate -----------------------------------------------------------------------------------


def rows_of(**counts):
    rows = []
    for outcome, n in counts.items():
        rows += [{"outcome": outcome, "ring": "single", "truth_class": "feld_sicher"}] * n
    return rows


def test_aggregate_counts_and_shares():
    rows = rows_of(korrekt_sicher=4, falsch_sicher=1, korrekt_unsicher=2, falsch_unsicher=1,
                   nicht_erkannt=2)
    agg = score.aggregate(rows)
    assert agg["n"] == 10
    for key, count in dict(korrekt_sicher=4, falsch_sicher=1, korrekt_unsicher=2,
                           falsch_unsicher=1, nicht_erkannt=2).items():
        assert agg[key] == count
    assert agg["feld_korrekt_anteil"] == pytest.approx(0.6)
    assert agg["sicher_anteil"] == pytest.approx(0.5)
    assert agg["unsicher_anteil"] == pytest.approx(0.3)
    assert agg["nicht_erkannt_anteil"] == pytest.approx(0.2)
    # falsch sicher bezogen auf SICHER (nicht auf alle): 1 von 5
    assert agg["falsch_sicher_anteil_von_sicher"] == pytest.approx(0.2)


def test_aggregate_reports_the_population_and_a_wilson_interval():
    agg = score.aggregate(rows_of(korrekt_sicher=5, falsch_sicher=5))
    assert agg["n"] == 10
    assert "wilson" in json.dumps(agg, default=str).lower()


def test_aggregate_empty_gives_none_never_zero():
    agg = score.aggregate([])
    assert agg["n"] == 0
    for key in ("feld_korrekt_anteil", "sicher_anteil", "unsicher_anteil", "nicht_erkannt_anteil",
                "falsch_sicher_anteil_von_sicher"):
        assert agg[key] is None


def test_falsch_sicher_share_is_none_when_nothing_is_sicher():
    agg = score.aggregate(rows_of(korrekt_unsicher=3, falsch_unsicher=1, nicht_erkannt=1))
    assert agg["n"] == 5
    assert agg["sicher_anteil"] == pytest.approx(0.0)       # echte 0, weil n > 0
    assert agg["falsch_sicher_anteil_von_sicher"] is None   # Nenner 0: nie 0 melden


def test_zero_share_with_population_is_zero_not_none():
    agg = score.aggregate(rows_of(korrekt_sicher=2))
    assert agg["nicht_erkannt_anteil"] == 0.0
    assert agg["falsch_sicher_anteil_von_sicher"] == 0.0


def test_aggregate_by_group_keeps_each_population():
    rows = ([{"outcome": "korrekt_sicher", "ring": "single"}] * 3
            + [{"outcome": "falsch_sicher", "ring": "double"}] * 2
            + [{"outcome": "nicht_erkannt", "ring": "double"}])
    groups = score.aggregate(rows, by="ring")
    assert groups["single"]["n"] == 3
    assert groups["double"]["n"] == 3
    assert groups["single"]["falsch_sicher_anteil_von_sicher"] == 0.0
    assert groups["double"]["falsch_sicher_anteil_von_sicher"] == 1.0
    assert "triple" not in groups


def test_falsch_sicher_is_split_by_truth_class():
    rows = ([{"outcome": "falsch_sicher", "truth_class": "grenznah"}] * 2
            + [{"outcome": "falsch_sicher", "truth_class": "feld_sicher"}]
            + [{"outcome": "korrekt_sicher", "truth_class": "feld_sicher"}] * 3)
    groups = score.aggregate(rows, by="truth_class")
    assert groups["grenznah"]["falsch_sicher"] == 2
    assert groups["feld_sicher"]["falsch_sicher"] == 1
    assert groups["feld_sicher"]["falsch_sicher_anteil_von_sicher"] == pytest.approx(0.25)
    assert groups["grenznah"]["falsch_sicher_anteil_von_sicher"] == 1.0


def test_aggregate_does_not_mutate_rows():
    rows = rows_of(korrekt_sicher=1)
    snapshot = json.dumps(rows, sort_keys=True)
    score.aggregate(rows)
    score.aggregate(rows, by="ring")
    assert json.dumps(rows, sort_keys=True) == snapshot


def test_wilson_interval_is_ordered_and_contains_the_share():
    for k, n in ((0, 5), (1, 5), (3, 7), (7, 7), (50, 300)):
        low, high = score.wilson_interval(k, n)
        assert 0.0 <= low <= k / n <= high <= 1.0
        assert not math.isnan(low) and not math.isnan(high)

