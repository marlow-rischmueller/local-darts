"""PK-14 truth.py: Platzierungen und Wahrheit aus einem Datensatz (nur synthetisch)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import cv2
import numpy as np
import pytest

from evaluation_fakes import (
    D20_POS,
    D25_POS,
    MISS_POS,
    S5_POS,
    S20_POS,
    S25_POS,
    T20_POS,
    Place,
    Scene,
    build_dataset,
    marker_image,
    sha,
)
from localdarts_vision.dataset.store import DatasetView, correct_dataset
from localdarts_vision.evaluation import truth
from localdarts_vision.recording.format import encode_png


def three(scene_id="P01", **scene_kwargs) -> Scene:
    return Scene(scene_id, [Place(1, S20_POS), Place(2, T20_POS), Place(3, D20_POS)],
                 tags=("cluster",), **scene_kwargs)


# --- Holdout ------------------------------------------------------------------------------------


@pytest.mark.parametrize("split", ["holdout", "Holdout", "HOLDOUT", "all", "", "test", "dev ", None])
def test_other_splits_are_rejected_before_the_dataset_is_opened(tmp_path, split):
    # Der Pfad existiert nicht: ein FileNotFoundError waere ein Beleg, dass erst geoeffnet wurde.
    with pytest.raises(ValueError):
        truth.load_placements(tmp_path / "gibt_es_nicht", split)


def test_holdout_scenes_are_never_returned_and_leave_no_access_log(tmp_path):
    built = build_dataset(tmp_path, [three("P01"), Scene("H01", [Place(7, S20_POS)], split="holdout")])
    for split in ("dev", "probe"):
        got = truth.load_placements(built.path, split)
        assert all(p.scene_id != "H01" for p in got)
    assert not (built.path / "holdout_access.log").exists()


def test_evaluation_package_never_sets_allow_holdout():
    spec = importlib.util.find_spec("localdarts_vision.evaluation")
    assert spec is not None and spec.submodule_search_locations
    sources = [p for loc in spec.submodule_search_locations for p in Path(loc).rglob("*.py")]
    assert sources
    assert not [p.name for p in sources if "allow_holdout" in p.read_text(encoding="utf-8")]


def test_split_selects_scenes_of_that_split_only(tmp_path):
    built = build_dataset(tmp_path, [three("P01"), Scene("Q01", [Place(9, S5_POS)], split="probe")])
    assert {p.scene_id for p in truth.load_placements(built.path, "dev")} == {"P01"}
    assert {p.scene_id for p in truth.load_placements(built.path, "probe")} == {"Q01"}


# --- Felder einer Platzierung -------------------------------------------------------------------


def test_placement_fields_for_a_normal_scene(tmp_path):
    built = build_dataset(tmp_path, [three()], dataset_id="dsX")
    got = truth.load_placements(built.path, "dev")
    assert [p.step_id for p in got] == ["P01-1", "P01-2", "P01-3"]
    first, second, third = got
    assert first.dataset_id == "dsX"
    assert first.scene_id == "P01"
    assert (first.dart, second.dart, third.dart) == (1, 2, 3)
    assert (first.field, second.field, third.field) == ("S20", "T20", "D20")
    assert (first.x_mm, first.y_mm) == pytest.approx(S20_POS)
    assert first.uncertainty_mm == 3.0
    assert first.position_method == "klick_grafik"
    assert first.tags == ("cluster",) or list(first.tags) == ["cluster"]
    assert [p.darts_on_board for p in got] == [1, 2, 3]
    assert first.state_id == built.after_id(1)
    assert first.before_state_id == built.before_id(1)
    assert first.empty_state_id == built.empty_id("P01") == third.empty_state_id


def test_before_state_is_the_previous_state_when_no_before_burst_exists(tmp_path):
    # Gegenfall: ohne eigenen before-Zustand ist der Vorgaenger der vorige after-Zustand.
    scene = Scene("P01", [Place(1, S20_POS), Place(2, T20_POS, with_before=False)])
    built = build_dataset(tmp_path, [scene])
    first, second = truth.load_placements(built.path, "dev")
    assert first.before_state_id == built.before_id(1)
    assert second.before_state_id == built.after_id(1)
    assert second.before_state_id != built.empty_id("P01")


def test_empty_state_belongs_to_the_same_scene(tmp_path):
    built = build_dataset(tmp_path, [three("P01"), three("P02")])
    got = truth.load_placements(built.path, "dev")
    for p in got:
        assert p.empty_state_id == built.empty_id(p.scene_id)
    assert built.empty_id("P01") != built.empty_id("P02")


def test_flags_of_the_state_are_carried(tmp_path):
    scene = Scene("P01", [Place(1, S20_POS, flags=("feld_weicht_von_soll",)), Place(2, T20_POS)])
    built = build_dataset(tmp_path, [scene])
    first, second = truth.load_placements(built.path, "dev")
    assert "feld_weicht_von_soll" in first.flags
    assert "feld_weicht_von_soll" not in second.flags


@pytest.mark.parametrize("pos,field,ring", [
    (S20_POS, "S20", "single"), (T20_POS, "T20", "triple"), (D20_POS, "D20", "double"),
    (S25_POS, "S25", "bull"), (D25_POS, "D25", "bull"), (MISS_POS, "MISS", "miss")])
def test_ring_of_the_confirmed_field(tmp_path, pos, field, ring):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, pos)])])
    (p,) = truth.load_placements(built.path, "dev")
    assert p.field == field
    assert p.ring == ring


def test_confirmed_field_beats_the_plan_target(tmp_path):
    # Soll T20, bestaetigt S20 (korrigiert): die Wahrheit ist das bestaetigte Feld.
    scene = Scene("P01", [Place(1, T20_POS, pos=S20_POS, outcome="korrigiert")])
    built = build_dataset(tmp_path, [scene])
    (p,) = truth.load_placements(built.path, "dev")
    assert p.field == "S20"
    assert (p.x_mm, p.y_mm) == pytest.approx(S20_POS)


# --- nicht bewertbare Platzierungen -------------------------------------------------------------


def test_undetermined_and_unplaced_and_unconfirmed_are_excluded(tmp_path):
    scene = Scene("P01", [
        Place(1, S20_POS),                                       # gueltig
        Place(2, T20_POS, outcome="unbestimmt"),
        Place(3, D20_POS, outcome="nicht_platziert")])
    scene2 = Scene("P02", [Place(4, S5_POS, confirmed=False),     # nie bestaetigt
                           Place(5, T20_POS, field=None)])        # bestaetigt, aber ohne Feld
    scene3 = Scene("P03", [Place(6, S5_POS, outcome="korrigiert", pos=S20_POS)])  # gueltig
    built = build_dataset(tmp_path, [scene, scene2, scene3])
    got = truth.load_placements(built.path, "dev")
    assert sorted(p.step_id for p in got) == ["P01-1", "P03-1"]


def test_removed_and_before_states_are_no_placements(tmp_path):
    built = build_dataset(tmp_path, [three()])
    got = truth.load_placements(built.path, "dev")
    assert len(got) == 3
    assert {p.state_id for p in got} == {built.after_id(m) for m in (1, 2, 3)}


# --- Korrekturen -------------------------------------------------------------------------------


def test_corrections_flow_into_darts_on_board(tmp_path):
    built = build_dataset(tmp_path, [three()])
    before = truth.load_placements(built.path, "dev")
    assert [p.darts_on_board for p in before] == [1, 2, 3]
    correct_dataset(built.path, built.after_id(3), [1, 3], "Dart 2 war gefallen", "test")
    after = truth.load_placements(built.path, "dev")
    assert [p.darts_on_board for p in after] == [1, 2, 2]


# --- truth_class -------------------------------------------------------------------------------


@pytest.mark.parametrize("radius,unc,expected,distance", [
    (167.1, 3.0, "grenznah", 2.9),
    (167.0, 3.0, "grenznah", 3.0),       # genau auf der Grenze: <= uncertainty_mm
    (166.9, 3.0, "feld_sicher", 3.1),
    (166.9, 5.0, "grenznah", 3.1),       # die Unsicherheit der Platzierung zaehlt, keine feste 3
    (167.0, 2.5, "feld_sicher", 3.0)])
def test_truth_class_boundary_is_exactly_the_uncertainty(tmp_path, radius, unc, expected, distance):
    scene = Scene("P01", [Place(1, (0.0, radius), unc=unc)])
    built = build_dataset(tmp_path, [scene])
    (p,) = truth.load_placements(built.path, "dev")
    assert p.field == "D20"
    assert p.wire_distance_mm == pytest.approx(distance, abs=1e-9)
    assert p.truth_class == expected


def test_far_from_any_wire_is_feld_sicher(tmp_path):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    (p,) = truth.load_placements(built.path, "dev")
    assert p.truth_class == "feld_sicher"
    assert p.wire_distance_mm > 15.0


# --- dart_set und Verdeckung (Fallback und Vorrang vor PK-11f) ---------------------------------


def _strip_effective(monkeypatch):
    orig = DatasetView.states

    def stripped(self, *args, **kwargs):
        out = orig(self, *args, **kwargs)
        for state in out:
            state.pop("effective_dart_set", None)
            state.pop("effective_occlusion", None)
        return out

    monkeypatch.setattr(DatasetView, "states", stripped)


def _inject(monkeypatch, **fields):
    orig = DatasetView.states

    def injected(self, *args, **kwargs):
        out = orig(self, *args, **kwargs)
        for state in out:
            state.update(fields)
        return out

    monkeypatch.setattr(DatasetView, "states", injected)


@pytest.mark.parametrize("plan_set,state_set,expected", [
    (None, None, 1),      # weder Zustand noch Plan: Standardsatz
    (2, None, 2),         # Plan
    (1, 2, 2),            # Zustand schlaegt Plan
    (None, 2, 2)])
def test_dart_set_fallback_chain_without_effective_field(tmp_path, monkeypatch, plan_set, state_set,
                                                         expected):
    _strip_effective(monkeypatch)
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)], plan_dart_set=plan_set,
                                           state_dart_set=state_set)])
    (p,) = truth.load_placements(built.path, "dev")
    assert p.dart_set == expected


def test_effective_dart_set_has_priority(tmp_path, monkeypatch):
    _inject(monkeypatch, effective_dart_set=2)
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)], plan_dart_set=1,
                                           state_dart_set=1)])
    (p,) = truth.load_placements(built.path, "dev")
    assert p.dart_set == 2


def test_occlusion_fallback_comes_from_the_plan(tmp_path, monkeypatch):
    _strip_effective(monkeypatch)
    scene = Scene("P01", [Place(1, S20_POS, occlusion_expected=True),
                          Place(2, T20_POS, occlusion_expected=False)])
    built = build_dataset(tmp_path, [scene])
    first, second = truth.load_placements(built.path, "dev")
    assert dict(first.occlusion) == {"value": "erwartet", "source": "plan"}
    assert dict(second.occlusion) == {"value": "unbekannt", "source": "plan"}


def test_effective_occlusion_has_priority(tmp_path, monkeypatch):
    effective = {"value": "stark", "source": "bestaetigt"}
    _inject(monkeypatch, effective_occlusion=effective)
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS, occlusion_expected=True)])])
    (p,) = truth.load_placements(built.path, "dev")
    assert dict(p.occlusion) == effective


# --- Bilder lazy und mit Hashpruefung ----------------------------------------------------------


def test_images_are_not_read_while_placements_are_loaded(tmp_path, monkeypatch):
    built = build_dataset(tmp_path, [three()])
    reads = []
    real = cv2.imdecode
    monkeypatch.setattr(cv2, "imdecode", lambda *a, **k: reads.append(1) or real(*a, **k))
    monkeypatch.setattr(cv2, "imread", lambda *a, **k: reads.append(1) or None)
    truth.load_placements(built.path, "dev")
    assert reads == []


def test_read_frames_returns_the_burst_in_order(tmp_path):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])], shape=(24, 32))
    (p,) = truth.load_placements(built.path, "dev")
    frames = truth.read_frames(built.state_dir(p.state_id), "S16")
    assert len(frames) == 3
    for index, frame in enumerate(frames):
        assert np.array_equal(frame, marker_image(1, index, (24, 32)))


def test_read_frames_rejects_a_changed_image(tmp_path):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    (p,) = truth.load_placements(built.path, "dev")
    folder = built.state_dir(p.state_id)
    # Gegenfall: ein gueltiges PNG mit anderem Inhalt, kein kaputtes.
    (folder / "S16_0.png").write_bytes(encode_png(marker_image(99, 0, (24, 32))))
    with pytest.raises(Exception) as info:
        truth.read_frames(folder, "S16")
    assert not isinstance(info.value, (KeyError, AttributeError, TypeError))
    # Die unveraenderte Kamera bleibt lesbar.
    assert len(truth.read_frames(folder, "S15")) == 3



# --- Pfadausbruch (Review Runde 1) ---------------------------------------------------------------


@pytest.fixture
def read_guard(monkeypatch):
    """Meldet jeden Dateizugriff (open, Path.open, Path.read_bytes), dessen Pfad `states_holdout` nennt."""
    import builtins
    import io

    touched: list[str] = []

    def watch(path):
        text = str(path).replace("\\", "/")
        if "states_holdout" in text:
            touched.append(text)

    real_open, real_io_open = builtins.open, io.open
    real_path_open, real_read_bytes = Path.open, Path.read_bytes

    def guarded_open(file, *a, **k):
        watch(file)
        return real_open(file, *a, **k)

    def guarded_io_open(file, *a, **k):
        watch(file)
        return real_io_open(file, *a, **k)

    def guarded_path_open(self, *a, **k):
        watch(self)
        return real_path_open(self, *a, **k)

    def guarded_read_bytes(self):
        watch(self)
        return real_read_bytes(self)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(io, "open", guarded_io_open)
    monkeypatch.setattr(Path, "open", guarded_path_open)
    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)
    return touched


def _with_holdout(tmp_path):
    built = build_dataset(tmp_path, [three("P01"), Scene("H01", [Place(7, S20_POS)], split="holdout")])
    holdout_dir = built.state_dir(built.after_id(7))
    return built, holdout_dir


@pytest.mark.parametrize("state_id", [
    "../states_holdout/{holdout}", "..", ".", "", "a/../../states_holdout/{holdout}",
    "{holdout_abs}",
])
def test_state_dir_never_leaves_its_own_state_folder(tmp_path, read_guard, state_id):
    built, holdout_dir = _with_holdout(tmp_path)
    read_guard.clear()   # nur den Aufruf unten prüfen, nicht den Datensatzaufbau
    state_id = state_id.format(holdout=holdout_dir.name, holdout_abs=str(holdout_dir))
    with pytest.raises(ValueError):
        truth.state_dir(built.path, state_id)
    assert read_guard == []


def test_state_dir_still_resolves_a_regular_state(tmp_path):
    built, _ = _with_holdout(tmp_path)
    dev_id = built.after_id(1)
    assert truth.state_dir(built.path, dev_id) == built.path / "states" / dev_id


@pytest.mark.parametrize("how", ["relative", "absolute", "sibling_state", "subfolder_escape"])
def test_a_frame_entry_cannot_point_at_holdout_or_other_files(tmp_path, read_guard, how):
    import json

    built, holdout_dir = _with_holdout(tmp_path)
    secret = holdout_dir / "S15_0.png"
    dev_dir = built.state_dir(built.after_id(1))
    other_dir = built.state_dir(built.after_id(2))
    target = {"relative": f"../../states_holdout/{holdout_dir.name}/S15_0.png",
              "absolute": str(secret),
              "sibling_state": f"../{other_dir.name}/S15_0.png",
              "subfolder_escape": "sub/../../S15_1.png"}[how]
    state_file = dev_dir / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8"))
    entry = state["cameras"]["S15"]["frames"][0]
    # Hash passt zur Zieldatei: ein ungeprueftes Lesen wuerde also gelingen.
    path = secret if how in ("relative", "absolute") else (
        other_dir / "S15_0.png" if how == "sibling_state" else dev_dir.parent / "S15_1.png")
    if path.is_file():
        entry["sha256"] = sha(path.read_bytes())
    entry["file"] = target
    state_file.write_text(json.dumps(state), encoding="utf-8")
    read_guard.clear()
    with pytest.raises(ValueError):
        truth.read_frame(dev_dir, "S15", 0)
    with pytest.raises(ValueError):
        truth.read_frames(dev_dir, "S15")
    assert read_guard == []
