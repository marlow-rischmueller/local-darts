"""PK-16c §4: SIMULIERT, öffentliche Ereignisse und Boardzustände.

Die Bildgeneratoren bleiben die vorhandenen PK-05-Helfer. Keine Hardware,
keine Holdouts. Nummern im Testnamen entsprechen dem Entwurf vom 11.11.2026.
"""
from dataclasses import fields

import cv2
import numpy as np
import pytest

from localdarts_vision.detection import BoardObservation as B, DetectionMachine, MachineConfig
from machine_helpers import CAMERAS, EMPTY, S3, S6, S20, Dart, Scene, make_calibrations, render_all
from test_detection_empty import Rig, boards, empties, hits, start, throw


def config_with(**changes):
    """Neue Vertragsfelder fehlen in RED als lesbare Assertion, niemals TypeError."""
    missing = changes.keys() - {f.name for f in fields(MachineConfig)}
    assert not missing, f"PK-16c MachineConfig noch nicht implementiert: {sorted(missing)}"
    return MachineConfig(**changes)


@pytest.mark.parametrize("count", [1, 2, 3])
def test_01_known_darts_block_empty_for_ten_noisy_seconds(count):
    rig = start()
    darts = throw(rig, *(S20, S6, S3)[:count])
    assert len(hits(rig.events)) == count
    rig.events.clear()
    rig.hold(Scene(darts), 10.0)  # render_all liefert je Frame zyklisches Sensorrauschen
    assert not hits(rig.events) and not empties(rig.events)
    assert rig.machine.board is B.BELEGT
    assert not rig.machine.confirmed_empty


def test_02_partial_removal_keeps_remaining_darts_known():
    rig = start()
    throw(rig, S20, S6, S3)
    rig.events.clear()
    rig.hold(Scene((S6, S3)), 2.0)
    assert boards(rig.events, B.TEILENTNAHME)
    assert not hits(rig.events) and not empties(rig.events)
    # Die beiden übrigen Darts werden auch beim nächsten Entfernen nicht neu gemeldet.
    rig.events.clear()
    rig.hold(Scene((S3,)), 2.0)
    assert not hits(rig.events) and not empties(rig.events)
    rig.hold(EMPTY, 2.0)
    assert rig.machine.confirmed_empty


def test_03_full_removal_confirms_only_after_rest_and_within_two_seconds():
    rig = start(confirm=1.0)
    throw(rig, S20, S6, S3)
    rig.events.clear()
    gone = rig.now
    rig.hold(EMPTY, 0.9)
    assert not rig.machine.confirmed_empty and not empties(rig.events)
    rig.hold(EMPTY, 1.1)
    assert not hits(rig.events)
    assert len(empties(rig.events)) == 1
    assert gone + 1.0 <= empties(rig.events)[0].at <= gone + 2.0
    assert rig.machine.confirmed_empty


@pytest.mark.parametrize("occupied", [False, True])
def test_04_hand_blocks_hits_and_empty_until_uncovered(occupied):
    rig = start()
    darts = throw(rig, S20) if occupied else ()
    rig.events.clear()
    rig.hold(Scene(darts, hand=True), 2.0)
    assert not hits(rig.events) and not empties(rig.events)
    assert not rig.machine.confirmed_empty
    rig.hold(Scene(darts), 2.0)
    assert not hits(rig.events)
    assert rig.machine.board is (B.BELEGT if occupied else B.LEER)
    assert rig.machine.confirmed_empty is (not occupied)


_JUMP_LIMIT = pytest.mark.xfail(strict=True, reason=(
    "Bekannte Grenze wie vor PK-16c (Entwurf §8): Ein plötzlicher Lagesprung ab 0,7 px bei steckenden Darts ohne "
    "neuen Dart kann einen Zusatztreffer bzw. UNBEKANNT erzeugen. Der Schalter K′ wurde verworfen, weil er dünne "
    "Folgedarts verschluckt; Folgearbeit PK-16g (Lageausgleich vor der Differenz). strict meldet jede Verbesserung."))


@pytest.mark.parametrize("shift,offset,occupied", [
    (0.3, -3, False), (0.7, 3, False), (1.0, -3, False), (1.5, 3, False), (0.3, -3, True),
    pytest.param(0.7, 3, True, marks=_JUMP_LIMIT), pytest.param(1.0, -3, True, marks=_JUMP_LIMIT),
    pytest.param(1.5, 3, True, marks=_JUMP_LIMIT)])
def test_05_small_drift_and_light_preserve_board(shift, offset, occupied):
    rig = start()
    darts = throw(rig, S20) if occupied else ()
    rig.events.clear()
    rig.shift, rig.offset = (shift, 0.0), offset
    rig.hold(Scene(darts), 2.0)
    assert not hits(rig.events)
    if occupied:
        assert not empties(rig.events) and not rig.machine.confirmed_empty
        assert rig.machine.board is B.BELEGT
    else:
        assert rig.machine.confirmed_empty


def test_06_stale_timeout_is_configurable():
    assert config_with(stale_after_s=1.5).stale_after_s == 1.5


@pytest.mark.parametrize("offset", [-20, 20])
def test_06_moderate_light_change_never_hangs_or_invents_darts(offset):
    """Manager-Präzisierung 11.11.: ±20 liegt unter der Differenzschwelle. Zulässig sind genau zwei Ausgänge:
    flächenfrei leer (LEER, Referenz läuft mit) oder einmalig `referenz_veraltet`. Nie Dart, nie stiller Hänger."""
    cfg = MachineConfig()
    stale_after = getattr(cfg, "stale_after_s", 5.0)
    rig = Rig(DetectionMachine(make_calibrations(), cfg))
    rig.set_reference()
    rig.hold(EMPTY, 2.0)
    assert rig.machine.confirmed_empty
    rig.events.clear()
    rig.offset = offset
    rig.hold(EMPTY, stale_after + 3.0)
    assert not hits(rig.events)
    stale = [e for e in boards(rig.events, B.UNBEKANNT) if e.evidence == "referenz_veraltet"]
    if rig.machine.confirmed_empty:
        assert not stale and rig.machine.board is B.LEER
    else:
        assert len(stale) == 1 and rig.machine.board is B.UNBEKANNT, rig.events


@pytest.mark.parametrize("shift,offset", [(4.0, 0), (0.0, -60), (0.0, 60)])
def test_06_invalid_drift_reports_stale_once_without_hit_or_empty(shift, offset):
    cfg = MachineConfig()
    # RED-Basis besitzt noch keine Frist; 5 s ist nur die Wartezeit dieses
    # Tests. Sobald verfuegbar, bestimmt die konfigurierte Frist den Ablauf.
    stale_after = getattr(cfg, "stale_after_s", 5.0)
    rig = Rig(DetectionMachine(make_calibrations(), cfg))
    rig.set_reference()
    rig.hold(EMPTY, 2.0)
    assert rig.machine.confirmed_empty
    rig.events.clear()
    rig.shift, rig.offset = (shift, 0.0), offset
    rig.hold(EMPTY, stale_after + 3.0)
    assert not hits(rig.events) and not empties(rig.events)
    stale = [e for e in boards(rig.events, B.UNBEKANNT) if e.evidence == "referenz_veraltet"]
    assert len(stale) == 1, rig.events
    assert rig.machine.board is B.UNBEKANNT and not rig.machine.confirmed_empty
    rig.events.clear()
    rig.hold(EMPTY, stale_after + 2.0)
    assert not rig.events, "Veraltete Referenz darf nicht fortlaufend erneut gemeldet werden"


@pytest.mark.parametrize("invalid", [None, {}, {"S16": np.zeros((2, 2, 3), np.uint8)}])
def test_07_missing_reference_or_camera_locks_and_recovers_without_phantom(invalid):
    machine = DetectionMachine(make_calibrations())
    assert boards(machine.feed(render_all(EMPTY, 3, 0), 0.0), B.UNBEKANNT)
    if invalid is not None:
        with pytest.raises(ValueError):
            machine.set_empty_reference(invalid)
        events = machine.feed(render_all(EMPTY, 3, 0), 0.1)
        assert not hits(events) and machine.board is B.UNBEKANNT
    rig = start()
    throw(rig, S20)
    events = rig.hold_frames(invalid, 0.5)
    assert boards(events, B.UNBEKANNT) and not hits(events)
    assert not rig.machine.confirmed_empty
    events = rig.hold(Scene((S20,)), 2.0)
    assert not hits(events) and not empties(events)
    # Nach Ausfall darf UNBEKANNT bis zu einem neuen Nachweis bleiben.


def scattered_empty(reference):
    """200 helle Pixel je Kamera, isolierte 2×3-Blobs (max. 6), innerhalb des Boards."""
    frames = {cid: image.copy() for cid, image in reference.items()}
    for cid, image in frames.items():
        mask = np.zeros(image.shape[:2], np.uint8)
        # Zentrum liegt in allen synthetischen Ansichten innerhalb des Prüfkreises.
        h, w = mask.shape
        candidates = [
            (y, x)
            for y in range(h // 2 - 70, h // 2 + 71, 10)
            for x in range(w // 2 - 100, w // 2 + 101, 10)
            if reference[cid][y - 2:y + 4, x - 2:x + 5].max() <= 200
        ]
        assert len(candidates) >= 34, "Bildhelfer bietet zu wenige dunkle Rauschpositionen"
        for y, x in candidates[:33]:
            mask[y:y + 2, x:x + 3] = 1
        y, x = candidates[33]
        mask[y, x:x + 2] = 1
        image[mask > 0] = 255
        assert cv2.countNonZero(mask) == 200
        _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
        assert stats[1:, cv2.CC_STAT_AREA].max() == 6
    return frames


def test_08_scattered_aged_empty_reference_does_not_stick_in_partial_removal():
    rig = start()
    reference = render_all(EMPTY, rig.seed, 0)
    throw(rig, S20, S6, S3)
    rig.events.clear()
    rig.hold_frames(scattered_empty(reference), 2.0)
    assert not hits(rig.events)
    assert rig.machine.confirmed_empty, f"Leeres Board bleibt {rig.machine.board}"
    assert len(empties(rig.events)) == 1


def test_09_next_visit_reports_exactly_one_new_dart_after_empty():
    rig = start()
    throw(rig, S20, S6, S3)
    rig.hold(EMPTY, 2.0)
    assert rig.machine.confirmed_empty
    rig.machine.reset_visit()
    rig.events.clear()
    rig.hold(Scene((S6,)), 2.0)
    assert len(hits(rig.events)) == 1
    assert rig.machine.board is B.BELEGT and not rig.machine.confirmed_empty


@pytest.mark.parametrize("radius", [210.0, 250.0])
def test_10_outer_dart_is_evaluated_and_blocks_empty(radius):
    rig = start()
    rig.hold(Scene((Dart(0.0, -radius),)), 2.0)
    assert len(hits(rig.events)) == 1, f"Außentreffer bei {radius} mm nicht ausgewertet"
    rig.events.clear()
    rig.hold(Scene((Dart(0.0, -radius),)), 10.0)
    assert not empties(rig.events) and not rig.machine.confirmed_empty
    assert rig.machine.board is B.BELEGT


def test_10_far_surround_dart_is_evaluated_and_blocks_empty():
    rig = start()
    events = rig.hold(Scene((Dart(0.0, -320.0),)), 2.0)
    # Die eingefrorene Fusion muss jenseits ihres Plausibilitaetsradius
    # keinen Treffer liefern. Eine Auswertung muss die Leermeldung sperren.
    assert boards(events, B.BELEGT) or boards(events, B.UNBEKANNT)
    rig.hold(Scene((Dart(0.0, -320.0),)), 10.0)
    assert not empties(rig.events) and not rig.machine.confirmed_empty


def test_11_reference_follows_thirty_empty_visits_without_burning_in_darts():
    rig = start()
    for visit in range(1, 31):
        rig.shift = (visit * 0.05, 0.0)
        rig.machine.reset_visit()
        rig.events.clear()
        rig.hold(Scene((S20,)), 0.7)
        assert len(hits(rig.events)) == 1, f"Aufnahme {visit}: Dart fehlt"
        rig.hold(Scene((S20,)), 1.5)
        assert not rig.machine.confirmed_empty and not empties(rig.events)
        rig.events.clear()
        rig.hold(EMPTY, 2.0)
        assert rig.machine.confirmed_empty, f"Aufnahme {visit}: Entnahme fehlt"
        assert not hits(rig.events)
    # Beobachtbarer Nachweis einer Erneuerung: alte Startreferenz muss jetzt
    # außerhalb ihrer Toleranz liegen, aktuelle Referenz bleibt innerhalb.
    rig.shift = (3.0, 0.0)
    rig.events.clear()
    rig.hold(EMPTY, 2.0)
    assert rig.machine.confirmed_empty, "Leerreferenz folgt bestätigten Entnahmen nicht"
    assert not hits(rig.events)


def test_12_five_percent_residual_cannot_become_a_full_known_dart():
    rig = start()
    reference = render_all(EMPTY, rig.seed, 0)
    dart = render_all(Scene((S20,)), rig.seed, 0)
    throw(rig, S20)
    # Feste, verteilte Reihenfolge: Rest ist Rauschen innerhalb der alten
    # Silhouette, kein zusammenhängender Restdart. Kein Zugriff auf _known.
    rng = np.random.default_rng(16)
    pixels = {}
    for cid in CAMERAS:
        delta = np.abs(dart[cid].astype(int) - reference[cid].astype(int)).max(axis=2)
        pixels[cid] = rng.permutation(np.flatnonzero(delta >= MachineConfig().detection.diff_threshold))
    for fraction in [0.8 ** n for n in range(1, 14)] + [0.05]:
        frames = {cid: image.copy() for cid, image in reference.items()}
        for cid, image in frames.items():
            selected = pixels[cid][:round(len(pixels[cid]) * fraction)]
            image.reshape(-1, 3)[selected] = dart[cid].reshape(-1, 3)[selected]
        rig.hold_frames(frames, 0.5)
        rig.machine.reset_visit()
    rig.events.clear()
    rig.hold_frames(frames, 2.0)
    assert not hits(rig.events)
    assert rig.machine.confirmed_empty, "5-%-Reste sperren LEER durch geschrumpften Präsenznenner"
