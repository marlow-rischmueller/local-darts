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


# --- Review Runde 1 -------------------------------------------------------------------------------


def late_images(role, scene, place, cam, frame):
    """Dart erst im dritten Burstbild sichtbar; bei der Entnahme erst dort leer."""
    if role == "after":
        visible = VisibleScene(DARTS[1]) if frame == 2 else EMPTY
    elif role == "removed":
        visible = EMPTY if frame == 2 else VisibleScene(DARTS[1])
    else:
        visible = EMPTY
    return render_all(visible, SEED, frame)[cam]


@pytest.fixture(scope="module")
def late(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("automat_late")
    built = build_dataset(tmp, [Scene("P01", [Place(1, (S20.x, S20.y))])], images=late_images,
                          calibrations=make_calibrations())
    out = tmp / "out"
    code = run_cli(built, out, locator="pk05", modus="automat")
    return code, out


def summary_of(out):
    import json
    return json.loads((out / "summary.json").read_text(encoding="utf-8"))


def test_a_dart_visible_only_in_the_third_burst_image_is_assigned_to_its_placement(late):
    code, out = late
    assert code == 0
    (row,) = read_rows(out)
    assert row["outcome"].startswith("korrekt"), row["outcome"]
    assert row["zusatz_ereignis"] == 0
    assert summary_of(out)["ereignisse_ohne_platzierung"] == 0


def test_an_empty_board_visible_only_in_the_third_burst_image_is_reported(late):
    _, out = late
    assert summary_of(out)["entnahme"] == {"erwartet": 1, "leer_gemeldet": 1}


def test_scenes_without_an_evaluable_placement_still_count_their_removal(tmp_path):
    def empty_images(role, scene, place, cam, frame):
        return render_all(EMPTY, SEED, frame)[cam]

    scene = Scene("P01", [Place(1, (S20.x, S20.y), outcome="unbestimmt")])
    built = build_dataset(tmp_path, [scene], images=empty_images, calibrations=make_calibrations())
    out = tmp_path / "out"
    assert run_cli(built, out, locator="pk05", modus="automat") == 0
    assert summary_of(out)["entnahme"]["erwartet"] == 1


def test_removal_counter_covers_every_scene(run):
    _, out, _ = run
    assert summary_of(out)["entnahme"]["erwartet"] == 2
    assert summary_of(out)["entnahme"]["leer_gemeldet"] <= 2


def _walk(node):
    yield node
    if isinstance(node, dict):
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def test_automat_timing_reports_feed_time_for_every_state_and_marks_camera_and_fusion_null(run):
    import json

    _, out, built = run
    timing = json.loads((out / "timing.json").read_text(encoding="utf-8"))
    nodes = [n for n in _walk(timing) if isinstance(n, dict)]
    fed = {n["state_id"]: n["feed_s"] for n in nodes if "state_id" in n and "feed_s" in n}
    expected = set()
    for state_file in built.path.glob("states/*/state.json"):
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if state["kind"] != "empty":                       # before, after und removed
            expected.add(state["state_id"])
    assert {json.loads(f.read_text(encoding="utf-8"))["kind"] for f in built.path.glob("states/*/state.json")} >= {
        "before", "after", "removed"}
    assert set(fed) == expected
    assert all(isinstance(v, float) and v > 0 for v in fed.values())
    assert any(isinstance(n.get("init_s"), float) and n["init_s"] >= 0 for n in nodes)
    # Kamera- und Fusionszeit gibt es im Automaten nicht: ausdruecklich null, nie 0 und nie ein Platzhalter.
    cams = [n["kamera"] for n in nodes if "kamera" in n]
    fusions = [n["fusion"] for n in nodes if "fusion" in n]
    assert cams and fusions
    assert all(v is None for v in cams + fusions)
    assert not [k for n in nodes for k in n if k.startswith("kamera_")]
    assert any(isinstance(v, str) and v for n in nodes for k, v in n.items()
               if k in ("vermerk", "hinweis")), "Vermerk zu null-Zeiten fehlt"


def test_scene_calibration_does_not_depend_on_evaluability(tmp_path, monkeypatch):
    """Runde 2: Szene ohne bewertbare Platzierung bekommt dieselbe Lagekorrektur (SIFT je Kamera)."""
    import cv2

    from test_evaluation_lage import board_image, shifted_images

    calls = []
    real = cv2.SIFT_create
    monkeypatch.setattr(cv2, "SIFT_create", lambda *a, **k: calls.append(1) or real(*a, **k))
    references = {cam: board_image(None) for cam in ("S15", "S16", "S20")}
    scene = Scene("P01", [Place(1, (S20.x, S20.y), outcome="unbestimmt")])
    built = build_dataset(tmp_path, [scene], images=shifted_images, references=references)
    assert run_cli(built, tmp_path / "out", locator="pk05", modus="automat", lage="szene") == 0
    assert len(calls) == 3


def test_scene_sum_includes_the_empty_reference_decoding(tmp_path, monkeypatch):
    """Runde 2: Referenz lesen 5 s, Init 2 s, zwei Zustaende je 3 s -> summe_s = 13."""
    import json
    from types import SimpleNamespace

    from localdarts_vision.evaluation import runner

    now = [0.0]
    monkeypatch.setattr(runner, "time", SimpleNamespace(perf_counter=lambda: now[0]))

    def fake_reader_factory(prep):
        cams = len(prep.base)

        def reader(state_id, cam, frame):
            now[0] += 5.0 / cams
            return render_all(EMPTY, SEED, 0)[cam]
        return reader

    def fake_replay(calibrations, empty_images, infos, load_frames, config, timing):
        now[0] += 2.0
        timing["init_s"] = 2.0
        return [SimpleNamespace(state_id=i.state_id, kind=i.kind, seconds=3.0, darts=[],
                                expects_empty=False, reported_empty=0) for i in infos[:2]]

    monkeypatch.setattr(runner, "_reader", fake_reader_factory)
    monkeypatch.setattr(runner, "replay_scene", fake_replay)
    scene = Scene("P01", [Place(1, (S20.x, S20.y), outcome="unbestimmt")])
    built = build_dataset(tmp_path, [scene], images=lambda *a: render_all(EMPTY, SEED, a[4])[a[3]],
                          calibrations=make_calibrations())
    out = tmp_path / "out"
    assert run_cli(built, out, locator="pk05", modus="automat") == 0
    timing = json.loads((out / "timing.json").read_text(encoding="utf-8"))
    sums = [n["summe_s"] for n in _walk(timing) if isinstance(n, dict) and "summe_s" in n]
    assert sums == [pytest.approx(13.0)]


def test_scene_sum_includes_scene_calibration_time_without_evaluable_placement(tmp_path, monkeypatch):
    """Runde 3: --lage szene, Lagekorrektur 7 s, Referenz 5 s, Init 2 s, Replay 3 s -> summe_s = 17."""
    import json
    from types import SimpleNamespace

    from localdarts_vision.evaluation import lage, runner

    now = [0.0]
    monkeypatch.setattr(runner, "time", SimpleNamespace(perf_counter=lambda: now[0]))

    def fake_scene_calibrations(self, dataset_id, scene_id, empty_state_id, reader):
        now[0] += 7.0
        return make_calibrations(), 7.0

    def fake_reader_factory(prep):
        cams = len(prep.base)

        def reader(state_id, cam, frame):
            now[0] += 5.0 / cams
            return render_all(EMPTY, SEED, 0)[cam]
        return reader

    def fake_replay(calibrations, empty_images, infos, load_frames, config, timing):
        now[0] += 2.0
        timing["init_s"] = 2.0
        return [SimpleNamespace(state_id=i.state_id, kind=i.kind, seconds=3.0, darts=[],
                                expects_empty=False, reported_empty=0) for i in infos[:1]]

    monkeypatch.setattr(lage.LageProvider, "scene_calibrations", fake_scene_calibrations)
    monkeypatch.setattr(runner, "_reader", fake_reader_factory)
    monkeypatch.setattr(runner, "replay_scene", fake_replay)
    from test_evaluation_lage import board_image

    references = {cam: board_image(None) for cam in ("S15", "S16", "S20")}
    scene = Scene("P01", [Place(1, (S20.x, S20.y), outcome="unbestimmt")])
    built = build_dataset(tmp_path, [scene], images=lambda *a: render_all(EMPTY, SEED, a[4])[a[3]],
                          calibrations=make_calibrations(), references=references)
    out = tmp_path / "out"
    assert run_cli(built, out, locator="pk05", modus="automat", lage="szene") == 0
    timing = json.loads((out / "timing.json").read_text(encoding="utf-8"))
    sums = [n["summe_s"] for n in _walk(timing) if isinstance(n, dict) and "summe_s" in n]
    assert sums == [pytest.approx(17.0)]
