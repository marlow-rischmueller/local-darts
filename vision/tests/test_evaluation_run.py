"""PK-14 CLI `run` (Modus einzeln): Eingaben der Verfahren, Ausgabedateien, Abbrueche."""
from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from evaluation_fakes import (
    CAMS,
    D20_POS,
    D25_POS,
    MISS_POS,
    S5_POS,
    S20_POS,
    S25_POS,
    T20_POS,
    Place,
    Scene,
    FakeLocator,
    build_dataset,
    make_result,
    read_rows,
    register,
    run_cli,
    sha,
)
from localdarts_vision.calibration import CameraCalibration
from localdarts_vision.dataset.store import correct_dataset
from localdarts_vision.evaluation.locator import LocatorInput


def sicher(field, pos=S20_POS):
    return make_result("SICHER", field, pos[0], pos[1])


def standard(tmp_path, **kwargs):
    scenes = [Scene("P01", [Place(1, S20_POS), Place(2, T20_POS), Place(3, D20_POS)], tags=("drei",))]
    return build_dataset(tmp_path, scenes, **kwargs)


# --- Ausgabe und Einstufung -------------------------------------------------------------------


def test_run_writes_all_outputs_and_one_row_per_placement(tmp_path, monkeypatch):
    built = standard(tmp_path)
    fake = FakeLocator({1: sicher("S20"), 2: make_result("UNSICHER", "T20", *T20_POS),
                        3: make_result("KEIN_TREFFER")})
    register(monkeypatch, fake)
    out = tmp_path / "out"
    assert run_cli(built, out) == 0
    for name in ("results.jsonl", "summary.json", "summary.md", "timing.json"):
        assert (out / name).is_file(), name
    rows = read_rows(out)
    assert [r["step_id"] for r in rows] == ["P01-1", "P01-2", "P01-3"]
    assert [r["outcome"] for r in rows] == ["korrekt_sicher", "korrekt_unsicher", "nicht_erkannt"]
    assert [r.get("fehlerart") for r in rows] == [None, None, None]
    assert all(r["dataset_id"] == "dsA" and r["scene_id"] == "P01" for r in rows)


def test_results_jsonl_is_byte_identical_between_two_runs(tmp_path, monkeypatch):
    built = standard(tmp_path)
    answers = {1: sicher("S20"), 2: make_result("UNSICHER", "T5", *T20_POS),
               3: make_result("KEIN_TREFFER")}
    register(monkeypatch, FakeLocator(answers))
    assert run_cli(built, tmp_path / "run1") == 0
    assert run_cli(built, tmp_path / "run2") == 0
    first = (tmp_path / "run1" / "results.jsonl").read_bytes()
    assert first and first == (tmp_path / "run2" / "results.jsonl").read_bytes()
    # Laufzeiten stehen nicht in den Ergebniszeilen (sonst waere die Datei nicht deterministisch).
    assert b"timing" not in first.lower() and b"laufzeit" not in first.lower()


def test_summary_carries_the_metadata(tmp_path, monkeypatch):
    built = standard(tmp_path, dataset_id="dsMeta")
    register(monkeypatch, FakeLocator({1: sicher("S20"), 2: sicher("T20", T20_POS),
                                       3: sicher("D20", D20_POS)}))
    out = tmp_path / "out"
    assert run_cli(built, out, lage="keine", frame=1) == 0
    text = (out / "summary.json").read_text(encoding="utf-8")
    assert isinstance(json.loads(text), dict)
    plan_hash = sha((built.path / "plan.json").read_bytes())
    board_hash = sha((built.calib_dir / "S16" / "board.json").read_bytes())
    for needle in ("dsMeta", plan_hash, board_hash, "fake", "keine", "dirty", "plan_sha256", "min_area_px"):
        assert needle in text, needle
    timing = (out / "timing.json").read_text(encoding="utf-8").lower()
    json.loads(timing)
    assert "median" in timing and "p95" in timing


FEHLERART_CASES = [
    # (Wahrheit-Position, Ergebnisfeld, Urteil, erwartete Fehlerart)
    (S20_POS, "S5", "SICHER", "sektor"),
    (D20_POS, "D1", "UNSICHER", "sektor"),
    (T20_POS, "T5", "SICHER", "sektor"),
    (S20_POS, "T20", "SICHER", "ring"),
    (D20_POS, "S20", "UNSICHER", "ring"),
    (T20_POS, "D20", "SICHER", "ring"),
    (S25_POS, "D25", "SICHER", "bull"),         # S25 gegen D25 ist eine Bull-Verwechslung
    (D25_POS, "S25", "UNSICHER", "bull"),
    (S20_POS, "S25", "SICHER", "bull"),
    (T20_POS, "D25", "UNSICHER", "bull"),
    (S25_POS, "T20", "SICHER", "bull"),
    (MISS_POS, "S20", "SICHER", "miss"),
    (S20_POS, "MISS", "UNSICHER", "miss"),
    (S20_POS, "T5", "SICHER", "beides"),
    (D20_POS, "S1", "UNSICHER", "beides"),
    (S20_POS, "S20", "SICHER", None),
    (S25_POS, "S25", "UNSICHER", None),
]


@pytest.fixture(scope="module")
def fehlerart_rows(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("fehlerart")
    scenes = [Scene(f"P{i:02d}", [Place(i, pos)]) for i, (pos, *_rest) in enumerate(FEHLERART_CASES, 1)]
    built = build_dataset(tmp, scenes)
    answers = {i: make_result(verdict, field, pos[0], pos[1])
               for i, (pos, field, verdict, _kind) in enumerate(FEHLERART_CASES, 1)}
    with pytest.MonkeyPatch.context() as mp:
        register(mp, FakeLocator(answers))
        assert run_cli(built, tmp / "out") == 0
    return read_rows(tmp / "out")


@pytest.mark.parametrize("index", range(len(FEHLERART_CASES)))
def test_fehlerart_matrix(fehlerart_rows, index):
    _pos, field, verdict, expected = FEHLERART_CASES[index]
    row = fehlerart_rows[index]
    assert row["scene_id"] == f"P{index + 1:02d}"
    assert row.get("fehlerart") == expected, (field, verdict)
    if expected is None:
        assert row["outcome"].startswith("korrekt")
    else:
        assert row["outcome"] == ("falsch_sicher" if verdict == "SICHER" else "falsch_unsicher")


def test_kein_treffer_has_no_fehlerart_and_no_distance(tmp_path, monkeypatch):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    register(monkeypatch, FakeLocator({1: make_result("KEIN_TREFFER")}))
    assert run_cli(built, tmp_path / "out") == 0
    (row,) = read_rows(tmp_path / "out")
    assert row["outcome"] == "nicht_erkannt"
    assert row.get("fehlerart") is None
    assert row.get("soll_abstand_mm") is None


def test_soll_abstand_is_the_distance_to_the_confirmed_position(tmp_path, monkeypatch):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    x, y = S20_POS
    register(monkeypatch, FakeLocator({1: make_result("SICHER", "S20", x + 3.0, y + 4.0)}))
    assert run_cli(built, tmp_path / "out") == 0
    (row,) = read_rows(tmp_path / "out")
    assert row["soll_abstand_mm"] == pytest.approx(5.0)


# --- Eingaben des Verfahrens -------------------------------------------------------------------


def test_locator_receives_images_and_calibrations_but_never_plan_or_truth(tmp_path, monkeypatch):
    built = standard(tmp_path)
    fake = FakeLocator({1: sicher("S20"), 2: sicher("T20", T20_POS), 3: sicher("D20", D20_POS)})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out") == 0
    assert len(fake.calls) == 3
    for data, truth in zip(fake.calls, (S20_POS, T20_POS, D20_POS)):
        assert type(data) is LocatorInput
        assert set(data.before) == set(CAMS) == set(data.after) == set(data.calibrations)
        assert all(isinstance(c, CameraCalibration) for c in data.calibrations.values())
        assert all(isinstance(img, np.ndarray) and img.ndim == 3 for img in data.after.values())
        for x, y in data.known_tips_mm:      # Vorlauf-Darts, nie die Wahrheit der aktuellen Platzierung
            assert (round(x, 1), round(y, 1)) != (round(truth[0], 1), round(truth[1], 1))
    assert fake.calls[0].known_tips_mm == ()   # erster Dart: nichts Vorlaufendes


def test_before_image_comes_from_the_previous_state_and_after_from_the_placement(tmp_path, monkeypatch):
    scene = Scene("P01", [Place(1, S20_POS), Place(2, T20_POS, with_before=False)])
    built = build_dataset(tmp_path, [scene])
    fake = FakeLocator({1: sicher("S20"), 2: sicher("T20", T20_POS)})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out") == 0
    # (Marker vor, Marker nach): vor dem ersten Dart das before-Bild (100+1); der zweite Dart hat keinen
    # eigenen before-Zustand, sein Vorgaenger ist der after-Zustand des ersten (Marker 1).
    assert fake.markers() == [(101, 1), (1, 2)]


@pytest.mark.parametrize("frame", [0, 1, 2])
def test_frame_option_selects_the_burst_image(tmp_path, monkeypatch, frame):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    fake = FakeLocator({1: sicher("S20")})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out", frame=frame) == 0
    (data,) = fake.calls
    assert all(int(img[0, 1, 0]) == frame for img in data.after.values())
    assert all(int(img[0, 1, 0]) == frame for img in data.before.values())


def test_a_locator_can_be_exchanged_by_name(tmp_path, monkeypatch):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    other = FakeLocator({1: make_result("SICHER", "S5", *S5_POS)})
    other.name = "anderes"
    register(monkeypatch, other)
    assert run_cli(built, tmp_path / "out", locator="anderes") == 0
    (row,) = read_rows(tmp_path / "out")
    assert row["outcome"] == "falsch_sicher"
    assert "anderes" in (tmp_path / "out" / "summary.json").read_text(encoding="utf-8")


def test_unknown_locator_name_aborts(tmp_path, monkeypatch):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    out = tmp_path / "out"
    assert run_cli(built, out, locator="gibt_es_nicht") != 0
    assert not (out / "results.jsonl").exists()


# --- Wahrheit fliesst ein ---------------------------------------------------------------------


def test_corrections_and_exclusions_reach_the_results(tmp_path, monkeypatch):
    scene = Scene("P01", [Place(1, S20_POS), Place(2, T20_POS, outcome="unbestimmt"),
                          Place(3, D20_POS)])
    built = build_dataset(tmp_path, [scene])
    correct_dataset(built.path, built.after_id(3), [1, 3], "Dart 2 gefallen", "test")
    register(monkeypatch, FakeLocator({1: sicher("S20"), 3: sicher("D20", D20_POS)}))
    out = tmp_path / "out"
    assert run_cli(built, out) == 0
    rows = read_rows(out)
    assert [r["step_id"] for r in rows] == ["P01-1", "P01-3"]       # unbestimmt nicht bewertet
    assert [r["darts_on_board"] for r in rows] == [1, 2]            # Korrektur: 2 statt 3
    summary = (out / "summary.json").read_text(encoding="utf-8")
    assert "ausgeschlossen" in summary
    assert "unbestimmt" in summary or "outcome" in summary


def test_two_datasets_are_combined_and_keep_their_ids(tmp_path, monkeypatch):
    first = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])], dataset_id="dsA",
                          calib_name="calib")
    second = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])], dataset_id="dsB",
                           calib_name="calib")
    register(monkeypatch, FakeLocator({1: sicher("S20")}))
    out = tmp_path / "out"
    assert run_cli([first, second], out) == 0
    rows = read_rows(out)
    assert sorted(r["dataset_id"] for r in rows) == ["dsA", "dsB"]
    assert {r["state_id"] for r in rows} == {first.after_id(1)}      # gleiche Namen, getrennte Datensaetze


# --- Splits und Holdout -----------------------------------------------------------------------


def test_holdout_scenes_in_the_plan_are_skipped_and_never_read(tmp_path, monkeypatch):
    scenes = [Scene("P01", [Place(1, S20_POS)]), Scene("H01", [Place(7, T20_POS)], split="holdout")]
    built = build_dataset(tmp_path, scenes)
    fake = FakeLocator({1: sicher("S20"), 7: sicher("T20", T20_POS)})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out") == 0
    assert [r["scene_id"] for r in read_rows(tmp_path / "out")] == ["P01"]
    assert not any(m == 7 for _b, m in fake.markers())
    assert not (built.path / "holdout_access.log").exists()


def test_split_of_holdout_is_refused(tmp_path, monkeypatch):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    fake = FakeLocator({1: sicher("S20")})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out", split_of={"dsA": "holdout"}) != 0
    assert fake.calls == []
    assert not (built.path / "holdout_access.log").exists()


def test_split_of_selects_probe_and_is_needed_when_the_plan_is_ambiguous(tmp_path, monkeypatch):
    scenes = [Scene("P01", [Place(1, S20_POS)]), Scene("Q01", [Place(2, T20_POS)], split="probe")]
    built = build_dataset(tmp_path, scenes)
    fake = FakeLocator({1: sicher("S20"), 2: sicher("T20", T20_POS)})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "ambiguous") != 0       # dev und probe: nicht eindeutig
    assert fake.calls == []
    assert run_cli(built, tmp_path / "probe", split_of={"dsA": "probe"}) == 0
    assert [r["scene_id"] for r in read_rows(tmp_path / "probe")] == ["Q01"]
    assert run_cli(built, tmp_path / "dev", split_of={"dsA": "dev"}) == 0
    assert [r["scene_id"] for r in read_rows(tmp_path / "dev")] == ["P01"]


# --- Abbrueche ---------------------------------------------------------------------------------


def test_existing_out_folder_aborts_without_touching_it(tmp_path, monkeypatch):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    fake = FakeLocator({1: sicher("S20")})
    register(monkeypatch, fake)
    out = tmp_path / "out"
    out.mkdir()
    (out / "results.jsonl").write_text("alt\n", encoding="utf-8")
    assert run_cli(built, out) != 0
    assert (out / "results.jsonl").read_text(encoding="utf-8") == "alt\n"
    assert fake.calls == []


@pytest.mark.parametrize("lage", ["szene", "zustand"])
def test_wrong_calibration_hash_aborts_before_any_image_is_read(tmp_path, monkeypatch, lage):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    board = built.calib_dir / "S16" / "board.json"
    board.write_bytes(board.read_bytes() + b"\n")        # gueltiges JSON, anderer Hash
    fake = FakeLocator({1: sicher("S20")})
    register(monkeypatch, fake)
    reads = []
    real_decode, real_read = cv2.imdecode, cv2.imread
    monkeypatch.setattr(cv2, "imdecode", lambda *a, **k: reads.append("imdecode") or real_decode(*a, **k))
    monkeypatch.setattr(cv2, "imread", lambda *a, **k: reads.append("imread") or real_read(*a, **k))
    out = tmp_path / "out"
    assert run_cli(built, out, lage=lage) != 0
    assert reads == []
    assert fake.calls == []
    assert not (out / "results.jsonl").exists()


def test_the_matching_calibration_is_accepted(tmp_path, monkeypatch):
    # Positivkontrolle zum Hash-Abbruch: unveraenderte Kopie laeuft durch.
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    register(monkeypatch, FakeLocator({1: sicher("S20")}))
    assert run_cli(built, tmp_path / "out", lage="keine") == 0


def test_missing_dataset_aborts_cleanly(tmp_path, monkeypatch):
    built = build_dataset(tmp_path, [Scene("P01", [Place(1, S20_POS)])])
    register(monkeypatch, FakeLocator({1: sicher("S20")}))
    (built.path / "dataset.json").unlink()
    assert run_cli(built, tmp_path / "out") != 0


# --- Review Runde 1: known_tips_mm und Entnahmen -------------------------------------------------


def tips_of(fake):
    return [tuple(tuple(tip) for tip in call.known_tips_mm) for call in fake.calls]


def test_known_tips_do_not_depend_on_corrections_of_the_current_occupancy(tmp_path, monkeypatch):
    built = standard(tmp_path)
    answers = {1: sicher("S20"), 2: sicher("T20", T20_POS), 3: sicher("D20", D20_POS)}
    plain = FakeLocator(answers)
    register(monkeypatch, plain)
    assert run_cli(built, tmp_path / "run1") == 0
    assert tips_of(plain) == [(), (S20_POS,), (S20_POS, T20_POS)]
    # Korrektur der Belegung der zweiten Platzierung von (1, 2) auf (2,): gleiche Bilder, gleiche Eingabe.
    correct_dataset(built.path, built.after_id(2), [2], "Dart 1 verdeckt", "test")
    corrected = FakeLocator(answers)
    register(monkeypatch, corrected)
    assert run_cli(built, tmp_path / "run2") == 0
    assert tips_of(corrected) == tips_of(plain)
    # ...und die Zeilen bleiben bei gleichen Bildern in known_tips_mm gleich.
    assert [r["known_tips_mm"] for r in read_rows(tmp_path / "run1")] == [
        r["known_tips_mm"] for r in read_rows(tmp_path / "run2")]


def test_known_tips_ignore_a_correction_that_empties_the_occupancy(tmp_path, monkeypatch):
    built = standard(tmp_path)
    correct_dataset(built.path, built.after_id(3), [3], "nur Dart 3 steckt", "test")
    fake = FakeLocator({1: sicher("S20"), 2: sicher("T20", T20_POS), 3: sicher("D20", D20_POS)})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out") == 0
    assert tips_of(fake) == [(), (S20_POS,), (S20_POS, T20_POS)]


def test_no_old_tips_after_a_removal_even_if_the_next_placement_is_kein_treffer(tmp_path, monkeypatch):
    scene = Scene("P01", [Place(1, S20_POS), Place(2, T20_POS, remove_before=True),
                          Place(3, D20_POS)])
    built = build_dataset(tmp_path, [scene])
    correct_dataset(built.path, built.after_id(3), [1, 3], "Belegung gegen die Entnahme korrigiert", "test")
    fake = FakeLocator({1: sicher("S20"), 2: make_result("KEIN_TREFFER"), 3: sicher("D20", D20_POS)})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out") == 0
    assert tips_of(fake) == [(), (), ()]


def test_no_old_tips_after_a_removal_if_the_next_placement_is_not_evaluated(tmp_path, monkeypatch):
    scene = Scene("P01", [Place(1, S20_POS), Place(2, T20_POS, remove_before=True, outcome="unbestimmt"),
                          Place(3, D20_POS)])
    built = build_dataset(tmp_path, [scene])
    correct_dataset(built.path, built.after_id(3), [1, 3], "Belegung gegen die Entnahme korrigiert", "test")
    fake = FakeLocator({1: sicher("S20"), 3: sicher("D20", D20_POS)})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out") == 0
    assert [r["step_id"] for r in read_rows(tmp_path / "out")] == ["P01-1", "P01-3"]
    assert tips_of(fake) == [(), ()]


def test_tips_survive_when_nothing_is_removed_between_placements(tmp_path, monkeypatch):
    # Gegenfall: eine nicht bewertete Platzierung und ein KEIN_TREFFER loeschen nichts und fuegen nichts hinzu.
    scene = Scene("P01", [Place(1, S20_POS), Place(2, T20_POS, outcome="unbestimmt"),
                          Place(3, D20_POS)])
    built = build_dataset(tmp_path, [scene])
    fake = FakeLocator({1: sicher("S20"), 3: sicher("D20", D20_POS)})
    register(monkeypatch, fake)
    assert run_cli(built, tmp_path / "out") == 0
    assert tips_of(fake) == [(), (S20_POS,)]
