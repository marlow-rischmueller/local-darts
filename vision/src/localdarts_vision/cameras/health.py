"""Bildzustand je Kamera (CAM-004, CAM-BASE-001, EVT-15, M1b E-5).

Bewertet werden Inhalt und Alter der Bilder, nie der Zustand des Handles: Eine Kamera kann offen
bleiben und pünktlich dasselbe Bild liefern. Empfangszeit und Zeit des letzten NEUEN Inhalts
werden getrennt geführt; nur neuer Inhalt hält ein Bild frisch. `observe` läuft im Lesethread und
bleibt deshalb kurz; alle Methoden sind threadsicher.
"""

from __future__ import annotations

import threading
import time
import zlib
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np

FPS_WINDOW_S = 2.0
FPS_MAX_SAMPLES = 128

# Vorschaubild für Helligkeit und Farbe. 45 Zeilen entsprechen den 16-px-Streifen der M1b-Messung
# bei 720p (docs/m1b/07-tauschtest-p9-a4.md §4.1); das Verkleinern glättet das Fehlergitter.
THUMBNAIL_SIZE = (80, 45)
# Unauffällige Bilder wichen in M1b um höchstens 2,5 Graustufen ab, beschädigte im stärksten
# Streifen um mindestens +21,6 (Cr) und +36,4 (Cb). 8 ist der Diagnosewert aus M1b.
MAGENTA_MIN_SHIFT = 8
MAGENTA_MIN_ROW_SHARE = 0.75
# Kaltstart (kein vertrauenswürdiges Vorbild): Erst diese Zahl aufeinanderfolgender neuer Bilder
# ohne Bandmuster macht das Vorbild vertrauenswürdig; vorher ist kein Bild FRISCH. Gleiche
# Wiederholungen zählen nicht, sonst würde ein eingefrorenes beschädigtes Bild vertrauenswürdig.
COLD_START_CLEAN_FRAMES = 3
# Absoluter Magentatest ohne Vorbild: Ein Pixel ist magenta, wenn Rot und Blau (BGR) beide um
# mindestens diesen Betrag über Grün liegen. Der Einbruch aus M1b liefert bei neutralem Motiv
# R-G > 50 und B-G > 60; neutrale und gesunde Motive liegen bei etwa 0 bis 15 (mit Rauschen).
MAGENTA_ABS_MIN_EXCESS = 30
# Anteil magenta Pixel je Zeile (Vorschaubild), den ein Band mindestens haben muss.
MAGENTA_ABS_ROW_SHARE = 0.75
# So viele unterste Zeilen des Vorschaubilds (je 16 px bei 720p) müssen alle magenta sein.
MAGENTA_ABS_BAND_ROWS = 3


class FrameStatus(Enum):
    FRISCH = "FRISCH"
    NICHT_FRISCH = "NICHT_FRISCH"
    SCHWARZ = "SCHWARZ"
    BESCHAEDIGT = "BESCHAEDIGT"
    AUSGEFALLEN = "AUSGEFALLEN"


@dataclass(frozen=True)
class Observation:
    """Ergebnis von `observe_detailed`.

    `content_at`: Uhrzeit (Uhr der FrameHealth) des letzten NEUEN Inhalts. Identische
    Wiederholungen erneuern sie nicht. `failed`: Lesefehler (None, leeres oder fehlerhaftes
    Array); `content_at` bleibt dann unverändert.
    """

    status: FrameStatus
    new_content: bool
    content_at: float | None
    failed: bool


class FrameHealth:
    def __init__(self, stale_after_s: float = 0.5, freeze_after_frames: int = 15,
                 black_mean: float = 8.0, clock: Callable[[], float] = time.monotonic) -> None:
        self._stale_after_s = stale_after_s
        self._freeze_after_frames = freeze_after_frames
        self._black_mean = black_mean
        self._clock = clock
        self._lock = threading.Lock()
        self._status = FrameStatus.NICHT_FRISCH
        self._frames = 0
        self._failures = 0
        self._dropouts = 0
        self._in_dropout = False
        self._repeats = 0
        self._last_received_at: float | None = None  # letzter erfolgreicher Empfang
        self._last_content_at: float | None = None   # letzter neuer Inhalt
        self._frame_times: deque[float] = deque(maxlen=FPS_MAX_SAMPLES)
        self._digest: int | None = None
        self._identical_run = 0
        self._chroma: np.ndarray | None = None  # Farbwerte des letzten unbeschädigten Bildes
        self._clean_run = 0                     # neue Bilder ohne Bandmuster seit dem Start
        self._trusted = False                   # Vorbild vertrauenswürdig (Kaltstart beendet)

    def observe(self, frame: np.ndarray | None) -> FrameStatus:
        return self.observe_detailed(frame).status

    def observe_detailed(self, frame: np.ndarray | None) -> Observation:
        with self._lock:
            if frame is None:
                return self._fail(FrameStatus.AUSGEFALLEN)
            if frame.size == 0 or frame.dtype != np.uint8:
                return self._fail(FrameStatus.BESCHAEDIGT)

            now = self._clock()
            # Auch ohne Statusabfrage kann das vorige Bild vor diesem Empfang veraltet sein.
            self._current_status(now)
            self._frames += 1
            self._last_received_at = now
            self._frame_times.append(now)
            new_content = self._track_repeats(frame)
            if new_content:
                self._last_content_at = now
            thumbnail = cv2.resize(frame, THUMBNAIL_SIZE, interpolation=cv2.INTER_AREA)
            if float(thumbnail.mean()) < self._black_mean:
                self._status = FrameStatus.SCHWARZ
                self._restart_cold_start()
            elif self._has_magenta_band(thumbnail):
                self._status = FrameStatus.BESCHAEDIGT
                self._restart_cold_start()
            else:
                if new_content and not self._trusted:
                    self._clean_run += 1
                    self._trusted = self._clean_run >= COLD_START_CLEAN_FRAMES
                if not self._trusted or self._identical_run > self._freeze_after_frames:
                    self._status = FrameStatus.NICHT_FRISCH
                else:
                    self._status = FrameStatus.FRISCH
            return Observation(self._current_status(), new_content, self._last_content_at, False)

    def status(self) -> FrameStatus:
        with self._lock:
            return self._current_status()

    def snapshot(self) -> dict:
        """`last_age_s`: Alter des letzten NEUEN Inhalts; `received_age_s`: des letzten Empfangs."""
        with self._lock:
            now = self._clock()
            status = self._current_status()
            return {"frames": self._frames, "failures": self._failures, "dropouts": self._dropouts,
                    "repeats": self._repeats, "fps": self._measured_fps(now),
                    "last_age_s": self._age(now, self._last_content_at),
                    "received_age_s": self._age(now, self._last_received_at),
                    "baseline_trusted": self._trusted,
                    "status": status.value}

    @staticmethod
    def _age(now: float, moment: float | None) -> float | None:
        return None if moment is None else now - moment

    def _fail(self, status: FrameStatus) -> Observation:
        self._failures += 1
        self._status = status
        self._restart_cold_start()
        return Observation(self._current_status(), False, self._last_content_at, True)

    def _restart_cold_start(self) -> None:
        # Vor dem ersten vertrauenswürdigen Vorbild müssen die Bilder wieder lückenlos sauber sein.
        if not self._trusted:
            self._clean_run = 0

    def _track_repeats(self, frame: np.ndarray) -> bool:
        """Zählt Wiederholungen; wahr, wenn der Inhalt neu ist."""
        # Prüfsumme statt Bildkopie: spart Speicher und bleibt gültig, falls der Aufrufer das
        # Bild später verändert.
        digest = zlib.crc32(np.ascontiguousarray(frame))
        if digest == self._digest:
            self._repeats += 1
            self._identical_run += 1
            return False
        self._digest = digest
        self._identical_run = 1
        return True

    def _has_magenta_band(self, thumbnail: np.ndarray) -> bool:
        """Einbruch M1b E-5: Bis zur untersten Zeile sind Cr und Cb über die volle Breite erhöht.

        Mit Vorbild wird gegen dieses verglichen statt gegen Absolutwerte, damit Magenta im Motiv
        nicht zählt. Die oberste Zeile muss unberührt sein: Ein Farbstich im ganzen Bild ist kein
        Einbruch. Ein beschädigtes Bild wird nie Vergleichsbild, damit auch Folgen auffallen.

        Ohne vertrauenswürdiges Vorbild (Kaltstart) gilt zusätzlich: Die untersten Zeilen dürfen
        nicht absolut von Magenta dominiert sein, und das Bandmuster wird auch in der Gegenrichtung
        gesucht. Ein negatives Muster heißt, dass das bisherige Vergleichsbild beschädigt war; das
        aktuelle Bild ersetzt es, und der Kaltstart beginnt von vorn.
        """
        if thumbnail.ndim != 3 or thumbnail.shape[2] != 3:
            return False
        chroma = cv2.cvtColor(thumbnail, cv2.COLOR_BGR2YCrCb)[:, :, 1:].astype(np.int16)
        damaged = False
        previous_damaged = False
        if self._chroma is not None:
            delta = chroma - self._chroma
            damaged = self._band(delta >= MAGENTA_MIN_SHIFT)
            if not self._trusted:
                previous_damaged = self._band(delta <= -MAGENTA_MIN_SHIFT)
        if not self._trusted and not damaged:
            damaged = self._absolute_magenta_band(thumbnail)
        if not damaged:
            self._chroma = chroma
        if previous_damaged and not damaged:
            self._clean_run = 0
        return damaged

    @staticmethod
    def _band(shifted: np.ndarray) -> bool:
        rows = shifted.all(axis=2).mean(axis=1) >= MAGENTA_MIN_ROW_SHARE
        return bool(rows[-1]) and not bool(rows[0])

    @staticmethod
    def _absolute_magenta_band(thumbnail: np.ndarray) -> bool:
        """Ohne Vorbild: untere Zeilenbänder dominiert von hohem R und B bei niedrigem G."""
        blue, green, red = (thumbnail[:, :, i].astype(np.int16) for i in range(3))
        magenta = (((red - green) >= MAGENTA_ABS_MIN_EXCESS)
                   & ((blue - green) >= MAGENTA_ABS_MIN_EXCESS))
        rows = magenta.mean(axis=1) >= MAGENTA_ABS_ROW_SHARE
        return bool(rows[-MAGENTA_ABS_BAND_ROWS:].all()) and not bool(rows[0])

    def _current_status(self, now: float | None = None) -> FrameStatus:
        status = self._status
        if status is FrameStatus.FRISCH:
            now = self._clock() if now is None else now
            if now - self._last_content_at > self._stale_after_s:
                status = FrameStatus.NICHT_FRISCH
        if status is FrameStatus.FRISCH:
            self._in_dropout = False
        elif not self._in_dropout and (self._trusted or status is not FrameStatus.NICHT_FRISCH):
            # Beim Kaltstart zählt eine tatsächliche Störung, sobald sie erkennbar ist.
            self._dropouts += 1
            self._in_dropout = True
        return status

    def _measured_fps(self, now: float) -> float:
        recent = [t for t in self._frame_times if now - t <= FPS_WINDOW_S]
        span = recent[-1] - recent[0] if len(recent) > 1 else 0.0
        return (len(recent) - 1) / span if span > 0 else 0.0
