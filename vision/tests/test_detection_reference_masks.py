"""SIMULIERT: Review 1 und Festlegungen H/I, ausschließlich öffentliche Ergebnisse.

Feste Reviewbilder: Seed 3 / Index 0. Keine Hardware, Daten oder privaten
Maschinenattribute; ein zweiter Wurf bzw. das ursprüngliche Leerbild weist
beobachtbar nach, dass eine Struktur nicht zur Leerreferenz geworden ist.
"""
# ==== aus test_pk16c_review1.py (Review 1, PK-16c; Datei umbenannt) ====
import math

import cv2
import numpy as np
import pytest

import machine_helpers as mh
from localdarts_vision.detection import BoardObservation as B, DetectionMachine, MachineConfig
from machine_helpers import CAMERAS, EMPTY, S3, S6, S20, Dart, Scene, render_all
from test_detection_empty import Rig, boards, empties, hits


def fixed(scene=EMPTY):
    return render_all(scene, 3, 0)


def ready():
    rig = Rig(DetectionMachine(mh.make_calibrations()))
    reference = fixed()
    rig.machine.set_empty_reference(reference)
    rig.hold_frames(reference, 1.6)
    assert rig.machine.confirmed_empty
    rig.events.clear()
    return rig


def stale(events):
    return [e for e in boards(events, B.UNBEKANNT) if e.evidence == "referenz_veraltet"]


def test_01_review_blocker_thin_outer_dart_and_second_visit(monkeypatch):
    monkeypatch.setattr(mh, "DART_WIDTH_PX", 3)
    monkeypatch.setattr(mh, "DART_COLOR", (120, 120, 120))
    rig = ready()
    dart = Dart(0, -230, tilt_deg=30, azimuth_deg=0)
    for visit in range(2):
        rig.events.clear()
        rig.hold_frames(fixed(Scene(hand=True)), 0.2)
        rig.hold_frames(fixed(Scene((dart,))), 2.0)
        assert len(hits(rig.events)) == 1, f"Durchlauf {visit + 1}: Außentreffer fehlt"
        rig.hold_frames(fixed(Scene((dart,))), 10.0)
        assert len(hits(rig.events)) == 1
        assert not empties(rig.events) and not rig.machine.confirmed_empty
        assert rig.machine.board is B.BELEGT
        rig.events.clear()
        rig.hold_frames(fixed(), 2.0)
        assert not hits(rig.events)
        assert len(empties(rig.events)) == 1 and rig.machine.confirmed_empty
        # Zweiter Durchlauf mit derselben Szene muss erneut einen Dart liefern.
        rig.machine.reset_visit()


@pytest.mark.parametrize("dart,width", [(Dart(1, 130), 5), (Dart(0, 132), 5),
                                        (Dart(0, -230), 2)],
                         ids=["nah_1_130", "nah_0_132", "aussen_2px"])
def test_02_review_followup_dart_is_never_swallowed(monkeypatch, dart, width):
    rig = ready()
    rig.hold_frames(fixed(Scene((S20,))), 0.7)
    assert len(hits(rig.events)) == 1
    old = fixed(Scene((S20,)))
    with monkeypatch.context() as patch:
        patch.setattr(mh, "DART_WIDTH_PX", width)
        new_only = fixed(Scene((dart,)))
    # Der Altdart bleibt bitgleich und hat weiterhin Standardbreite 5.
    reference = fixed()
    combined = {cid: image.copy() for cid, image in old.items()}
    for cid in CAMERAS:
        changed = np.any(new_only[cid] != reference[cid], axis=2)
        combined[cid][changed] = new_only[cid][changed]
    if width == 5:
        combined = fixed(Scene((S20, dart)))  # exakte Review-Szene
    rig.events.clear()
    rig.hold_frames(combined, 2.0)
    assert not empties(rig.events) and not rig.machine.confirmed_empty
    assert rig.machine.board is B.BELEGT
    assert len(hits(rig.events)) == 1, "Folgedart durch Frühausstieg verschluckt"


def test_02b_review2_parallel_thin_followup_five_mm_beside_old_dart(monkeypatch):
    """Review Runde 2: getrennter, paralleler 3-px-Folgedart 5 mm neben einem 5-px-Altdart (tolerante Flächen 12/0/0)."""
    rig = ready()
    old_dart = Dart(0, -130, tilt_deg=20, azimuth_deg=180)
    rig.hold_frames(fixed(Scene((old_dart,))), 2.0)
    assert len(hits(rig.events)) == 1
    # Review Runde 3: Beide Darts auf dasselbe rauschfreie Bild zeichnen und das Rauschen genau einmal addieren
    # (Seed 3, Index 0). Eine nachträgliche Pixelüberlagerung ergäbe 12/31/0 statt 12/0/0 toleranter Fläche und
    # würde den Fehler aus Runde 2 nicht nachstellen.
    new_dart = Dart(0, -135, tilt_deg=20, azimuth_deg=175)
    combined = {}
    for cid in CAMERAS:
        image = mh._empty_image(cid).copy()
        for dart, width in ((old_dart, mh.DART_WIDTH_PX), (new_dart, 3)):
            cv2.line(image, mh.project(cid, (dart.x, dart.y, 0.0)), mh.project(cid, dart.end_mm()),
                     mh.DART_COLOR, width, cv2.LINE_AA)
        plus, minus = mh._noise(cid, 3, 0)
        combined[cid] = cv2.subtract(cv2.add(image, plus), minus)
    rig.events.clear()
    rig.hold_frames(combined, 2.0)
    assert len(hits(rig.events)) == 1, "Paralleler dünner Folgedart verschluckt"
    assert not empties(rig.events) and rig.machine.board is B.BELEGT


def test_03_review_forty_pixel_steps_never_burn_in():
    rig = ready()
    reference, target = fixed(), fixed(Scene((S3,)))
    pixels = {cid: np.flatnonzero(np.any(target[cid] != reference[cid], axis=2)) for cid in CAMERAS}
    frames = {cid: image.copy() for cid, image in reference.items()}
    all_events = []
    for step in range(1, math.ceil(max(map(len, pixels.values())) / 40) + 1):
        for cid in CAMERAS:
            selected = pixels[cid][(step - 1) * 40:step * 40]
            frames[cid].reshape(-1, 3)[selected] = target[cid].reshape(-1, 3)[selected]
        rig.events.clear()
        rig.hold_frames(fixed(Scene(hand=True)), 0.1)
        rig.hold_frames(frames, 1.7)
        all_events.extend(rig.events)
        # Manager-Präzisierung 12.11. (Entwurf §6): Frühe Schritte sind für die tolerante Maske unsichtbar, wie vor
        # PK-16c. Geprüft wird das Ergebnis: kein Einbrennen, kein stiller Hänger.
    assert all(np.array_equal(frames[cid], target[cid]) for cid in CAMERAS)
    rig.events.clear()
    rig.hold_frames(target, MachineConfig().stale_after_s + 2.0)
    all_events.extend(rig.events)
    full_is_empty = rig.machine.confirmed_empty
    rig.events.clear()
    rig.hold_frames(reference, 2.0)
    recovered = rig.machine.confirmed_empty and bool(empties(rig.events))
    assert not full_is_empty, "Vollständiger Dart wurde zur Leerreferenz"
    assert len(hits(all_events)) <= 1, "Schrittweise Struktur erzeugt mehrere Treffer"
    assert hits(all_events) or stale(all_events), "Struktur hängt ohne Treffer und ohne referenz_veraltet"
    assert recovered, "Ursprüngliches Leerbild wird nach Ruhe nicht wieder LEER"


def masks_for(reference, occupied):
    """Dunkle, kantenfreie Plätze; erste Fläche am Rand, übrige verstreut.

    Keine Überlappung mit S20/S6/S3. 14 getrennte 2×7-Flächen plus 2×2
    ergeben genau 200 Pixel; reservierte kompakte Fläche separat.
    """
    noise, structure = {}, {}
    for cid, image in reference.items():
        h, w = image.shape[:2]
        candidates = []
        for y in range(h // 2 - 70, h // 2 + 71, 10):
            for x in range(w // 2 - 100, w // 2 + 101, 10):
                window = np.s_[y - 2:y + 4, x - 2:x + 9]
                if image[window].max() <= 200 and np.array_equal(image[window], occupied[cid][window]):
                    candidates.append((y, x))
        assert len(candidates) >= 15, "Zu wenige kantenfreie Rauschplätze"
        noise[cid] = np.zeros((h, w), np.uint8)
        for y, x in candidates[:14]:
            noise[cid][y:y + 2, x:x + 7] = 1
        y, x = candidates[14]
        noise[cid][y:y + 2, x:x + 2] = 1
        assert cv2.countNonZero(noise[cid]) == 200
        _, _, stats, _ = cv2.connectedComponentsWithStats(noise[cid])
        assert stats[1:, cv2.CC_STAT_AREA].max() == 14
        edge = []
        for wy in range(-280, 281, 20):
            for wx in range(-280, 281, 20):
                if not 200 <= math.hypot(wx, wy) <= 280:
                    continue
                x, y = mh.project(cid, (wx, wy, 0))
                if not (3 <= y < h - 13 and 3 <= x < w - 13):
                    continue
                window = np.s_[y - 3:y + 13, x - 3:x + 13]
                if (image[window].max() <= 200 and not noise[cid][window].any()
                        and np.array_equal(image[window], occupied[cid][window])):
                    edge.append((y, x))
        assert edge, "Kein kantenfreier Strukturplatz am Boardrand"
        structure[cid] = edge[0]
    return noise, structure


def overlay(frames, noise, positions=None, shape=(8, 10)):
    result = {cid: image.copy() for cid, image in frames.items()}
    for cid, image in result.items():
        image[noise[cid] > 0] = 255
        if positions is not None:
            y, x = positions[cid]
            image[y:y + shape[0], x:x + shape[1]] = 255
    return result


def test_04_removal_with_200_noise_pixels_and_largest_blob_fourteen():
    rig = ready()
    darts = (S20, S6, S3)
    for count in range(1, 4):
        rig.hold_frames(fixed(Scene(darts[:count])), 0.7)
    assert len(hits(rig.events)) == 3
    noise, _ = masks_for(fixed(), fixed(Scene(darts)))
    rig.events.clear()
    gone = rig.now
    rig.hold_frames(overlay(fixed(), noise), 2.0)
    assert not hits(rig.events)
    assert len(empties(rig.events)) == 1
    assert empties(rig.events)[0].at <= gone + 2.0
    assert rig.machine.confirmed_empty


@pytest.mark.parametrize("occupied", [False, True], ids=["leer", "belegt"])
def test_05_temporary_compact_edge_structure_with_aged_reference(occupied):
    rig = ready()
    darts = (S20, S6) if occupied else ()
    for count in range(1, len(darts) + 1):
        rig.hold_frames(fixed(Scene(darts[:count])), 0.7)
    assert len(hits(rig.events)) == len(darts)
    scene = fixed(Scene(darts))
    noise, positions = masks_for(fixed(), fixed(Scene((S20, S6, S3))))
    rig.events.clear()
    rig.hold_frames(overlay(scene, noise, positions), 2.0)
    assert not hits(rig.events) and not empties(rig.events)
    assert not rig.machine.confirmed_empty
    rig.events.clear()
    rig.hold_frames(overlay(scene, noise), 2.0)
    assert not hits(rig.events)
    assert rig.machine.board is (B.BELEGT if occupied else B.LEER)
    assert rig.machine.confirmed_empty is (not occupied)
    if occupied:
        assert not empties(rig.events)
        # Altdarts bleiben bekannt: Ruhe meldet sie nicht erneut; Entnahme gelingt.
        rig.hold_frames(overlay(scene, noise), 2.0)
        assert not hits(rig.events)
        rig.events.clear()
        rig.hold_frames(overlay(fixed(Scene((S6,))), noise), 2.0)
        assert not hits(rig.events) and not empties(rig.events)
        assert boards(rig.events, B.TEILENTNAHME), "Altdarts sind nach Struktur nicht mehr bekannt"
        assert not rig.machine.confirmed_empty
        rig.events.clear()
        rig.hold_frames(overlay(fixed(), noise), 2.0)
        assert not hits(rig.events) and len(empties(rig.events)) == 1
        assert rig.machine.confirmed_empty


def test_06_persistent_thirty_pixel_structure_reports_stale_once_then_recovers():
    rig = ready()
    noise, positions = masks_for(fixed(), fixed(Scene((S20, S6, S3))))
    frames = overlay(fixed(), noise, positions, shape=(5, 6))
    appeared = rig.now
    delay = MachineConfig().stale_after_s
    # Rauschen und Struktur erscheinen gemeinsam: keine zwischenzeitliche
    # Leerbestätigung darf die gealterte Referenz vorab erneuern.
    rig.hold_frames(frames, delay + 2.0)
    assert not hits(rig.events) and not empties(rig.events)
    assert not rig.machine.confirmed_empty
    reports = stale(rig.events)
    assert len(reports) == 1, "Genau ein referenz_veraltet statt stillem Hänger"
    assert appeared + delay <= reports[0].at <= appeared + delay + 2.0
    assert rig.machine.board is B.UNBEKANNT
    rig.events.clear()
    rig.hold_frames(frames, delay + 2.0)
    assert not hits(rig.events) and not empties(rig.events) and not stale(rig.events)
    rig.events.clear()
    rig.hold_frames(overlay(fixed(), noise), 2.0)
    assert not hits(rig.events) and len(empties(rig.events)) == 1
    assert rig.machine.confirmed_empty


@pytest.mark.parametrize("shift,offset", [(0.7, -3), (0.7, 3), (1.5, -3), (1.5, 3)])
def test_07_drift_and_light_together_with_real_followup_dart(shift, offset):
    rig = ready()
    rig.hold_frames(fixed(Scene((S20,))), 0.7)
    assert len(hits(rig.events)) == 1
    rig.events.clear()
    rig.shift, rig.offset = (shift, 0.0), offset
    rig.hold(Scene((S20, S6)), 2.0)
    assert not empties(rig.events) and not rig.machine.confirmed_empty
    if shift >= 1.5:
        # Manager-Präzisierung 12.11.: Ein Sprung um 1,5 px zugleich mit einem neuen Dart überschreitet die bestehende
        # Schutzgrenze "große Abdeckung". Zulässig sind genau ein Treffer oder ein sichtbares UNBEKANNT, nie ein
        # stiller Verlust (BELEGT ohne Treffer) und nie zwei Treffer.
        assert len(hits(rig.events)) <= 1
        if not hits(rig.events):
            assert rig.machine.board is B.UNBEKANNT, "Folgedart still verloren"
        return
    assert len(hits(rig.events)) == 1, "Lage-/Lichtwechsel verschluckt oder verdoppelt Folgedart"
    assert rig.machine.board is B.BELEGT
