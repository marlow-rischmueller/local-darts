"""PK-03: Bildzustand je Kamera (CAM-004, CAM-BASE-001, EVT-15, M1b E-5)."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from localdarts_vision.cameras.health import (
    COLD_START_CLEAN_FRAMES,
    FrameHealth,
    FrameStatus,
)

STALE_AFTER_S = 0.5
FRAME_STEP_S = 1 / 30


@pytest.fixture(autouse=True)
def no_real_camera(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("Tests dürfen keine echte Kamera öffnen")

    monkeypatch.setattr(cv2, "VideoCapture", forbidden)


class ManualClock:
    """Injizierte Uhr: läuft nur, wenn der Test sie weiterstellt."""

    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock()


@pytest.fixture
def health(clock: ManualClock) -> FrameHealth:
    return FrameHealth(clock=clock)


def scene(seed: int = 5, width: int = 640, height: int = 360) -> np.ndarray:
    """Farbneutrale, strukturierte Szene mit mittlerer Helligkeit."""
    coarse = np.random.default_rng(seed).integers(90, 171, size=(height // 8, width // 8),
                                                  dtype=np.uint8)
    gray = cv2.resize(coarse, (width, height), interpolation=cv2.INTER_LINEAR)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def with_noise(image: np.ndarray, seed: int, amplitude: int = 3) -> np.ndarray:
    """Dieselbe Szene als neues Kamerabild: bitgenau verschieden, sichtbar gleich."""
    noise = np.random.default_rng(seed).integers(-amplitude, amplitude + 1,
                                                 size=image.shape[:2] + (1,))
    return np.clip(image.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def live_frames(count: int, base: np.ndarray | None = None, start_seed: int = 0) -> list:
    base = scene() if base is None else base
    return [with_noise(base, start_seed + i) for i in range(count)]


def feed(health: FrameHealth, clock: ManualClock, frames: list) -> list[FrameStatus]:
    results = []
    for frame in frames:
        results.append(health.observe(frame))
        clock.advance(FRAME_STEP_S)
    return results


def warm(health: FrameHealth, clock: ManualClock, base: np.ndarray | None = None) -> None:
    """Kaltstart beenden: genug neue, saubere Bilder; die Uhr steht danach auf dem letzten Bild."""
    for index, frame in enumerate(live_frames(COLD_START_CLEAN_FRAMES, base, start_seed=500)):
        if index:
            clock.advance(FRAME_STEP_S)
        health.observe(frame)
    assert health.status() is FrameStatus.FRISCH


def magenta_from_row(image: np.ndarray, row: int, d_cr: int, d_cb: int) -> np.ndarray:
    """Beobachtetes Fehlerbild M1b: Ab `row` bis unten magenta, feines Gitter, Struktur bleibt."""
    ycrcb = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb).astype(np.int16)
    height, width = image.shape[:2]
    y_grid, x_grid = np.mgrid[0:height, 0:width]
    grid = ((x_grid % 4 == 0) | (y_grid % 4 == 0)).astype(np.int16) * 6
    ycrcb[row:, :, 0] += grid[row:]
    ycrcb[row:, :, 1] += d_cr
    ycrcb[row:, :, 2] += d_cb
    return cv2.cvtColor(np.clip(ycrcb, 0, 255).astype(np.uint8), cv2.COLOR_YCrCb2BGR)


def status_name(value: object) -> str:
    """Ob `snapshot` das Enum oder dessen Text führt, ist nicht festgelegt."""
    if isinstance(value, FrameStatus):
        return value.name
    return str(value).rsplit(".", 1)[-1].upper()


# --- Vertrag und Frische ------------------------------------------------------------------------


def test_status_members_match_contract() -> None:
    assert {s.name for s in FrameStatus} == {"FRISCH", "NICHT_FRISCH", "SCHWARZ", "BESCHAEDIGT",
                                             "AUSGEFALLEN"}


def test_without_any_frame_nothing_is_fresh(health: FrameHealth) -> None:
    assert health.status() is not FrameStatus.FRISCH


def test_new_frames_are_fresh(health: FrameHealth, clock: ManualClock) -> None:
    results = feed(health, clock, live_frames(5))

    # Geändert (Kaltstart): Die ersten Bilder ohne vertrauenswürdiges Vorbild sind nicht frisch.
    cold = COLD_START_CLEAN_FRAMES - 1
    assert results == [FrameStatus.NICHT_FRISCH] * cold + [FrameStatus.FRISCH] * (5 - cold)
    assert health.status() is FrameStatus.FRISCH


def test_status_call_changes_nothing(health: FrameHealth, clock: ManualClock) -> None:
    feed(health, clock, live_frames(3))

    assert [health.status() for _ in range(5)] == [FrameStatus.FRISCH] * 5
    assert health.snapshot()["frames"] == 3


# --- Altersgrenze -------------------------------------------------------------------------------


def test_frame_stays_fresh_just_below_age_limit(health: FrameHealth, clock: ManualClock) -> None:
    warm(health, clock)
    clock.advance(STALE_AFTER_S - 0.01)

    assert health.status() is FrameStatus.FRISCH


def test_open_handle_without_new_frames_is_not_fresh(
        health: FrameHealth, clock: ManualClock) -> None:
    """EVT-15: Nichts kommt mehr an; das letzte Bild war gültig, das Handle gilt als offen."""
    warm(health, clock)  # Verschärft: erst nachgewiesener Normalbetrieb, dann Stillstand.
    clock.advance(STALE_AFTER_S + 0.01)

    assert health.status() is FrameStatus.NICHT_FRISCH


def test_age_limit_is_configurable(clock: ManualClock) -> None:
    health = FrameHealth(stale_after_s=2.0, clock=clock)
    warm(health, clock)

    clock.advance(1.9)
    assert health.status() is FrameStatus.FRISCH
    clock.advance(0.2)
    assert health.status() is FrameStatus.NICHT_FRISCH


def test_new_frame_after_gap_is_fresh_again(health: FrameHealth, clock: ManualClock) -> None:
    second = live_frames(1, start_seed=900)[0]
    warm(health, clock)
    clock.advance(5.0)
    assert health.status() is FrameStatus.NICHT_FRISCH

    assert health.observe(second) is FrameStatus.FRISCH
    assert health.status() is FrameStatus.FRISCH


def test_default_clock_is_usable_without_injection() -> None:
    health = FrameHealth()

    results = [health.observe(frame) for frame in live_frames(COLD_START_CLEAN_FRAMES)]

    assert results[-1] is FrameStatus.FRISCH


# --- Eingefrorenes Bild (EVT-15) ----------------------------------------------------------------


def test_identical_frames_at_full_rate_are_not_fresh(clock: ManualClock) -> None:
    """Formal gültige Bilder treffen pünktlich ein, zeigen aber nichts Neues.

    Die große Altersgrenze belegt: Hier entscheidet der Inhalt, nicht das Alter."""
    health = FrameHealth(stale_after_s=100.0, clock=clock)
    warm(health, clock)
    clock.advance(FRAME_STEP_S)
    frozen = live_frames(1, start_seed=700)[0]

    results = feed(health, clock, [frozen.copy() for _ in range(20)])

    assert results[:10] == [FrameStatus.FRISCH] * 10
    assert results[-1] is FrameStatus.NICHT_FRISCH
    assert health.status() is FrameStatus.NICHT_FRISCH


def test_freeze_is_detected_for_the_same_array_object(
        health: FrameHealth, clock: ManualClock) -> None:
    warm(health, clock)
    clock.advance(FRAME_STEP_S)
    frozen = live_frames(1, start_seed=700)[0]

    results = feed(health, clock, [frozen] * 20)

    assert results[-1] is FrameStatus.NICHT_FRISCH


def test_freeze_limit_is_configurable(clock: ManualClock) -> None:
    health = FrameHealth(freeze_after_frames=3, clock=clock)
    warm(health, clock)
    clock.advance(FRAME_STEP_S)
    frozen = live_frames(1, start_seed=700)[0]

    results = feed(health, clock, [frozen.copy() for _ in range(8)])

    assert results[0] is FrameStatus.FRISCH
    assert results[-1] is FrameStatus.NICHT_FRISCH


def test_new_content_ends_freeze(health: FrameHealth, clock: ManualClock) -> None:
    frozen, moved = live_frames(2, start_seed=700)
    warm(health, clock)
    clock.advance(FRAME_STEP_S)
    feed(health, clock, [frozen.copy() for _ in range(20)])

    assert health.observe(moved) is FrameStatus.FRISCH
    assert health.status() is FrameStatus.FRISCH


def test_static_scene_with_slight_sensor_noise_is_not_frozen(
        health: FrameHealth, clock: ManualClock) -> None:
    """Ruhendes Board: Nur wenige Pixel ändern sich. Das ist kein eingefrorenes Bild."""
    base = scene()
    frames = []
    for seed in range(30):
        rng = np.random.default_rng(seed)
        frame = base.copy()
        rows = rng.integers(0, base.shape[0], size=2300)
        cols = rng.integers(0, base.shape[1], size=2300)
        frame[rows, cols] = np.clip(frame[rows, cols].astype(np.int16) + 2, 0, 255).astype(
            np.uint8)
        frames.append(frame)

    # Geändert (Kaltstart): erst nach COLD_START_CLEAN_FRAMES neuen Bildern frisch, dann stets.
    cold = COLD_START_CLEAN_FRAMES - 1
    assert feed(health, clock, frames) == ([FrameStatus.NICHT_FRISCH] * cold
                                           + [FrameStatus.FRISCH] * (30 - cold))


# --- Schwarz ------------------------------------------------------------------------------------


@pytest.mark.parametrize("level", [0, 3, 7])
def test_dark_frame_is_black(health: FrameHealth, level: int) -> None:
    assert health.observe(np.full((360, 640, 3), level, dtype=np.uint8)) is FrameStatus.SCHWARZ
    assert health.status() is FrameStatus.SCHWARZ


def test_dark_noise_below_limit_is_black(health: FrameHealth) -> None:
    image = np.random.default_rng(1).integers(0, 13, size=(360, 640, 3), dtype=np.uint8)

    assert health.observe(image) is FrameStatus.SCHWARZ


def test_dim_scene_above_limit_is_not_black(health: FrameHealth) -> None:
    image = np.random.default_rng(2).integers(10, 31, size=(360, 640, 3), dtype=np.uint8)

    assert health.observe(image) is not FrameStatus.SCHWARZ


def test_black_limit_is_configurable(clock: ManualClock) -> None:
    health = FrameHealth(black_mean=50.0, clock=clock)
    image = np.random.default_rng(3).integers(20, 41, size=(360, 640, 3), dtype=np.uint8)

    assert health.observe(image) is FrameStatus.SCHWARZ


def test_recovery_after_black_frame(health: FrameHealth, clock: ManualClock) -> None:
    warm(health, clock)
    clock.advance(FRAME_STEP_S)
    good = live_frames(1, start_seed=800)[0]
    health.observe(np.zeros_like(good))
    clock.advance(FRAME_STEP_S)

    assert health.observe(good) is FrameStatus.FRISCH


def test_repeated_black_frames_are_never_fresh(health: FrameHealth, clock: ManualClock) -> None:
    black = np.zeros((360, 640, 3), dtype=np.uint8)

    results = feed(health, clock, [black.copy() for _ in range(20)])

    assert FrameStatus.FRISCH not in results
    assert health.status() is not FrameStatus.FRISCH


def test_black_frame_stays_unfresh_when_aged(health: FrameHealth, clock: ManualClock) -> None:
    health.observe(np.zeros((360, 640, 3), dtype=np.uint8))
    clock.advance(STALE_AFTER_S + 1.0)

    assert health.status() is not FrameStatus.FRISCH


# --- Magenta-Einbruch (M1b E-5) -----------------------------------------------------------------


@pytest.mark.parametrize(("row", "d_cr", "d_cb"), [(64, 43, 54), (256, 30, 45), (600, 22, 36)],
                         ids=["oben-stark", "mitte", "unten-schwach"])
def test_magenta_from_a_row_is_damaged(
        health: FrameHealth, clock: ManualClock, row: int, d_cr: int, d_cb: int) -> None:
    """Startzeilen und Farbabweichung aus den Messungen in `docs/m1b/07-tauschtest-p9-a4.md`."""
    base = scene(width=1280, height=720)
    feed(health, clock, live_frames(6, base))

    result = health.observe(magenta_from_row(with_noise(base, 99), row, d_cr, d_cb))

    assert result is FrameStatus.BESCHAEDIGT
    assert health.status() is FrameStatus.BESCHAEDIGT


def test_damage_does_not_latch(health: FrameHealth, clock: ManualClock) -> None:
    """Die Nachbarbilder eines beschädigten Bildes sind unauffällig (M1b)."""
    base = scene(width=1280, height=720)
    feed(health, clock, live_frames(6, base))
    health.observe(magenta_from_row(with_noise(base, 99), 256, 30, 45))
    clock.advance(FRAME_STEP_S)

    assert health.observe(with_noise(base, 100)) is FrameStatus.FRISCH
    assert health.status() is FrameStatus.FRISCH


def test_damaged_frame_stays_unfresh_when_aged(health: FrameHealth, clock: ManualClock) -> None:
    base = scene(width=1280, height=720)
    feed(health, clock, live_frames(6, base))
    health.observe(magenta_from_row(with_noise(base, 99), 256, 30, 45))
    clock.advance(STALE_AFTER_S + 1.0)

    assert health.status() is not FrameStatus.FRISCH


def test_real_magenta_object_in_scene_is_not_damage(
        health: FrameHealth, clock: ManualClock) -> None:
    """Das Motiv darf Magenta enthalten; nur der Einbruch über die volle Breite zählt."""
    base = scene(width=1280, height=720)
    cv2.rectangle(base, (500, 400), (760, 700), (200, 40, 220), -1)

    cold = COLD_START_CLEAN_FRAMES - 1  # Geändert (Kaltstart), sonst unverändert.
    assert feed(health, clock, live_frames(12, base)) == ([FrameStatus.NICHT_FRISCH] * cold
                                                          + [FrameStatus.FRISCH] * (12 - cold))


def test_brightness_change_is_not_damage(health: FrameHealth, clock: ManualClock) -> None:
    base = scene(width=1280, height=720)
    feed(health, clock, live_frames(6, base))

    brighter = np.clip(base.astype(np.int16) + 25, 0, 255).astype(np.uint8)

    assert health.observe(with_noise(brighter, 77)) is FrameStatus.FRISCH


# --- Ausfall ------------------------------------------------------------------------------------


def test_none_is_failure(health: FrameHealth, clock: ManualClock) -> None:
    feed(health, clock, live_frames(3))

    assert health.observe(None) is FrameStatus.AUSGEFALLEN
    assert health.status() is FrameStatus.AUSGEFALLEN


def test_none_as_first_observation_is_failure(health: FrameHealth) -> None:
    assert health.observe(None) is FrameStatus.AUSGEFALLEN


def test_failure_stays_unfresh_when_aged(health: FrameHealth, clock: ManualClock) -> None:
    health.observe(None)
    clock.advance(STALE_AFTER_S + 1.0)

    assert health.status() is not FrameStatus.FRISCH


def test_failed_reads_do_not_reset_frame_age(health: FrameHealth, clock: ManualClock) -> None:
    health.observe(live_frames(1)[0])
    for _ in range(3):
        clock.advance(0.1)
        health.observe(None)

    assert health.snapshot()["last_age_s"] == pytest.approx(0.3)


def test_recovery_after_failure(health: FrameHealth, clock: ManualClock) -> None:
    second = live_frames(1, start_seed=900)[0]
    warm(health, clock)
    health.observe(None)
    clock.advance(FRAME_STEP_S)

    assert health.observe(second) is FrameStatus.FRISCH


def test_empty_array_is_not_fresh(health: FrameHealth) -> None:
    """CAM-004: leeres Bild. Der genaue Fehlerzustand ist nicht festgelegt."""
    result = health.observe(np.empty((0, 0, 3), dtype=np.uint8))

    assert result is not FrameStatus.FRISCH
    assert health.status() is not FrameStatus.FRISCH


# --- snapshot -----------------------------------------------------------------------------------


def test_snapshot_has_all_fields_before_first_frame(health: FrameHealth) -> None:
    snapshot = health.snapshot()

    assert {"frames", "failures", "repeats", "fps", "last_age_s", "status"} <= set(snapshot)
    assert snapshot["frames"] == 0
    assert snapshot["failures"] == 0
    assert snapshot["repeats"] == 0
    assert not snapshot["fps"]
    assert snapshot["last_age_s"] is None
    assert status_name(snapshot["status"]) != "FRISCH"


def test_snapshot_counts_frames_and_failures(health: FrameHealth, clock: ManualClock) -> None:
    for frame in live_frames(3):
        health.observe(frame)
        health.observe(None)
    health.observe(None)

    snapshot = health.snapshot()

    assert snapshot["frames"] == 3
    assert snapshot["failures"] == 4
    assert status_name(snapshot["status"]) == "AUSGEFALLEN"


def test_snapshot_counts_repeats(health: FrameHealth, clock: ManualClock) -> None:
    frozen = live_frames(1)[0]

    feed(health, clock, [frozen.copy() for _ in range(3)])

    assert health.snapshot()["repeats"] == 2


def test_snapshot_measures_fps_with_injected_clock(
        health: FrameHealth, clock: ManualClock) -> None:
    for frame in live_frames(11):
        health.observe(frame)
        clock.advance(0.1)

    assert health.snapshot()["fps"] == pytest.approx(10.0, abs=1.5)


def test_snapshot_reports_age_and_status(health: FrameHealth, clock: ManualClock) -> None:
    warm(health, clock)

    assert status_name(health.snapshot()["status"]) == "FRISCH"
    clock.advance(0.25)
    assert health.snapshot()["last_age_s"] == pytest.approx(0.25)
    clock.advance(0.5)
    assert health.snapshot()["last_age_s"] == pytest.approx(0.75)
    assert status_name(health.snapshot()["status"]) == "NICHT_FRISCH"


def test_snapshot_status_shows_freeze(health: FrameHealth, clock: ManualClock) -> None:
    warm(health, clock)  # Verschärft: Einfrieren erst nach nachgewiesenem Normalbetrieb.
    clock.advance(FRAME_STEP_S)
    frozen = live_frames(1, start_seed=700)[0]

    feed(health, clock, [frozen.copy() for _ in range(20)])

    assert status_name(health.snapshot()["status"]) == "NICHT_FRISCH"


# --- Inhaltsfrische statt Empfangsfrische (Review 1, Befund 2) ----------------------------------


def test_identical_repeat_after_long_gap_does_not_renew_freshness(
        health: FrameHealth, clock: ManualClock) -> None:
    """Gegenfall: Nach zehn Sekunden ist das Bild alt; dieselben Bytes erneut sind nicht frisch."""
    warm(health, clock)
    last = live_frames(1, start_seed=500 + COLD_START_CLEAN_FRAMES - 1)[0]
    clock.advance(10.0)
    assert health.status() is FrameStatus.NICHT_FRISCH

    result = health.observe(last.copy())

    assert result is FrameStatus.NICHT_FRISCH
    assert health.status() is FrameStatus.NICHT_FRISCH
    snapshot = health.snapshot()
    assert snapshot["last_age_s"] == pytest.approx(10.0)
    assert snapshot["received_age_s"] == pytest.approx(0.0)


def test_slowly_repeated_identical_frame_turns_stale_by_time(clock: ManualClock) -> None:
    """Niedrige Wiederholrate: Die Freeze-Zählung (15 Bilder) greift nie, die Zeit schon."""
    health = FrameHealth(stale_after_s=STALE_AFTER_S, freeze_after_frames=1000, clock=clock)
    warm(health, clock)
    frozen = live_frames(1, start_seed=700)[0]
    assert health.observe(frozen.copy()) is FrameStatus.FRISCH

    results = []
    for _ in range(6):
        clock.advance(0.3)
        results.append(health.observe(frozen.copy()))

    assert results[0] is FrameStatus.FRISCH
    assert results[-1] is FrameStatus.NICHT_FRISCH
    assert health.snapshot()["repeats"] == 6
    assert health.snapshot()["last_age_s"] == pytest.approx(1.8)


def test_new_content_renews_freshness_after_identical_repeats(
        health: FrameHealth, clock: ManualClock) -> None:
    warm(health, clock)
    frozen, moved = live_frames(2, start_seed=700)
    health.observe(frozen)
    clock.advance(2.0)
    assert health.observe(frozen.copy()) is FrameStatus.NICHT_FRISCH

    assert health.observe(moved) is FrameStatus.FRISCH
    assert health.snapshot()["last_age_s"] == pytest.approx(0.0)


def test_observation_reports_content_time_separately(
        health: FrameHealth, clock: ManualClock) -> None:
    warm(health, clock)
    frame = live_frames(1, start_seed=700)[0]
    first = health.observe_detailed(frame)
    clock.advance(1.0)
    repeat = health.observe_detailed(frame.copy())

    assert first.new_content and not repeat.new_content
    assert repeat.content_at == first.content_at
    assert not first.failed
    assert health.observe_detailed(None).failed


# --- Kaltstart ohne vertrauenswürdiges Vorbild (Review 1, Befund 5) -----------------------------


def damaged_scene(seed: int, row: int = 256, d_cr: int = 30, d_cb: int = 45) -> np.ndarray:
    return magenta_from_row(with_noise(scene(width=1280, height=720), seed), row, d_cr, d_cb)


def test_damaged_first_frame_is_not_fresh(health: FrameHealth) -> None:
    assert health.observe(damaged_scene(1)) is not FrameStatus.FRISCH
    assert health.status() is not FrameStatus.FRISCH


def test_damaged_first_frame_is_reported_damaged(health: FrameHealth) -> None:
    assert health.observe(damaged_scene(1)) is FrameStatus.BESCHAEDIGT


@pytest.mark.parametrize(("row", "d_cr", "d_cb"), [(64, 43, 54), (256, 30, 45), (600, 22, 36)])
def test_damaged_startup_sequence_never_becomes_fresh(
        health: FrameHealth, clock: ManualClock, row: int, d_cr: int, d_cb: int) -> None:
    """Gegenfall: Lauter gleichartig beschädigte Bilder dürfen nicht zur Farbbasis werden."""
    frames = [damaged_scene(seed, row, d_cr, d_cb) for seed in range(12)]

    results = feed(health, clock, frames)

    assert FrameStatus.FRISCH not in results
    assert health.snapshot()["baseline_trusted"] is False


def test_weak_damage_missed_by_absolute_check_is_found_by_following_frames(
        health: FrameHealth, clock: ManualClock) -> None:
    """Das Motiv ist grünlich: Absolut fällt der Einbruch nicht auf, der Vergleich mit dem
    folgenden sauberen Bild aber schon (Gegenrichtung des Bandmusters)."""
    base = scene(width=1280, height=720).astype(np.int16)
    base[:, :, 1] += 40
    base = np.clip(base, 0, 255).astype(np.uint8)
    damaged = magenta_from_row(with_noise(base, 1), 256, 22, 36)
    clean = [with_noise(base, seed) for seed in range(2, 2 + COLD_START_CLEAN_FRAMES + 1)]

    results = feed(health, clock, [damaged, *clean])

    assert FrameStatus.FRISCH not in results[:COLD_START_CLEAN_FRAMES]
    assert results[-1] is FrameStatus.FRISCH


def test_cold_start_needs_consecutive_clean_frames(
        health: FrameHealth, clock: ManualClock) -> None:
    base = scene(width=1280, height=720)
    clean = live_frames(COLD_START_CLEAN_FRAMES, base)

    results = feed(health, clock, [*clean[:-1], damaged_scene(50), *clean])

    assert results[COLD_START_CLEAN_FRAMES - 1] is FrameStatus.BESCHAEDIGT
    assert FrameStatus.FRISCH not in results[:COLD_START_CLEAN_FRAMES]
    assert results[-1] is FrameStatus.FRISCH
    assert results.index(FrameStatus.FRISCH) >= COLD_START_CLEAN_FRAMES + 1


def test_identical_repeats_do_not_complete_cold_start(
        health: FrameHealth, clock: ManualClock) -> None:
    frame = live_frames(1)[0]

    results = feed(health, clock, [frame.copy() for _ in range(10)])

    assert FrameStatus.FRISCH not in results
    assert health.snapshot()["baseline_trusted"] is False


def test_absolute_magenta_band_without_reference_is_damage(health: FrameHealth) -> None:
    """Ohne jedes Vorbild: untere Zeilenbänder mit hohem R und B bei niedrigem G."""
    image = scene(width=1280, height=720)
    image[600:, :, 1] = 40
    image[600:, :, 0] = 200
    image[600:, :, 2] = 200

    assert health.observe(image) is FrameStatus.BESCHAEDIGT


def test_magenta_object_at_bottom_does_not_block_cold_start(
        health: FrameHealth, clock: ManualClock) -> None:
    """Gegenfall zum absoluten Test: Ein magenta Gegenstand deckt nur einen Teil der Breite."""
    base = scene(width=1280, height=720)
    cv2.rectangle(base, (300, 560), (700, 719), (200, 40, 220), -1)

    results = feed(health, clock, live_frames(COLD_START_CLEAN_FRAMES + 2, base))

    assert results[-1] is FrameStatus.FRISCH
    assert health.snapshot()["baseline_trusted"] is True


def test_black_frame_restarts_cold_start(health: FrameHealth, clock: ManualClock) -> None:
    clean = live_frames(COLD_START_CLEAN_FRAMES)

    results = feed(health, clock, [*clean[:-1], np.zeros((360, 640, 3), dtype=np.uint8), *clean])

    assert FrameStatus.FRISCH not in results[:COLD_START_CLEAN_FRAMES]
    assert results[-1] is FrameStatus.FRISCH
