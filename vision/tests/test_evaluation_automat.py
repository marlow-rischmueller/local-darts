"""PK-14 automat.py (CLI --modus automat): ganze Szenen durch die echte DetectionMachine (Sim-Bilder)."""
from __future__ import annotations

import pytest

from evaluation_fakes import Place, Scene, build_dataset, read_rows, run_cli
from machine_helpers import EMPTY, S6, S20, Scene as VisibleScene, make_calibrations, render_all

SEED = 3
DARTS = {1: (S20,), 2: (S20, S6)}


def images(role, scene, place, cam, frame):
    """Sichtbare Szene je Rolle; Szene P02 zeigt den Dart nie (Gegenfall)."""
    if scene.scene_id == "P02" or role in ("empty", "removed"):
        visible = EMPTY
    elif role == "before":
        visible = VisibleScene(DARTS[place.marker][:-1]) if place.marker > 1 else EMPTY
    else:
        visible = VisibleScene(DARTS[place.marker])
    return render_all(visible, SEED, frame)[cam]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("automat")
    scenes = [Scene("P01", [Place(1, (S20.x, S20.y)), Place(2, (S6.x, S6.y))]),
              Scene("P02", [Place(1, (S20.x, S20.y))])]
    built = build_dataset(tmp, scenes, images=images, calibrations=make_calibrations())
    out = tmp / "out"
    code = run_cli(built, out, locator="pk05", modus="automat")
    return code, out, built


def test_automat_run_succeeds_and_writes_the_outputs(run):
    code, out, _ = run
    assert code == 0
    for name in ("results.jsonl", "summary.json", "summary.md", "timing.json"):
        assert (out / name).is_file(), name


def test_both_visible_darts_are_matched_to_their_placement_in_order(run):
    _, out, _ = run
    rows = [r for r in read_rows(out) if r["scene_id"] == "P01"]
    assert [r["step_id"] for r in rows] == ["P01-1", "P01-2"]
    # Jede Platzierung erhaelt hoechstens ein Ereignis; beide Darts liegen im richtigen Feld.
    assert all(r["outcome"].startswith("korrekt") for r in rows), [r["outcome"] for r in rows]


def test_a_dart_that_never_appears_is_nicht_erkannt(run):
    # Gegenfall: Szene P02 zeigt nur das leere Board, der Automat darf nichts erfinden.
    _, out, _ = run
    (row,) = [r for r in read_rows(out) if r["scene_id"] == "P02"]
    assert row["outcome"] == "nicht_erkannt"


def test_each_scene_starts_with_a_fresh_machine(run):
    # P01 hinterlaesst zwei Darts im Automaten; P02 (leer) darf davon nichts erben.
    _, out, _ = run
    p02 = [r for r in read_rows(out) if r["scene_id"] == "P02"]
    assert len(p02) == 1 and p02[0]["outcome"] == "nicht_erkannt"


def test_automat_results_are_deterministic(tmp_path_factory, run):
    _, out, built = run
    again = tmp_path_factory.mktemp("automat2") / "out"
    assert run_cli(built, again, locator="pk05", modus="automat") == 0
    assert (again / "results.jsonl").read_bytes() == (out / "results.jsonl").read_bytes()
