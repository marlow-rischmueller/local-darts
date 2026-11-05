"""Bildzustand je Kamera (CAM-004, CAM-BASE-001, EVT-15, M1b E-5).

Bewertet werden Inhalt und Alter der Bilder, nie der Zustand des Handles: Eine Kamera kann offen
bleiben und pünktlich dasselbe Bild liefern. `observe` läuft im Lesethread und bleibt deshalb
kurz; alle Methoden sind threadsicher.
"""

from __future__ import annotations

import threading
import time
import zlib
from collections import deque
from collections.abc import Callable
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


class FrameStatus(Enum):
    FRISCH = "FRISCH"
    NICHT_FRISCH = "NICHT_FRISCH"
    SCHWARZ = "SCHWARZ"
    BESCHAEDIGT = "BESCHAEDIGT"
    AUSGEFALLEN = "AUSGEFALLEN"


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
        self._repeats = 0
        self._last_frame_at: float | None = None
        self._frame_times: deque[float] = deque(maxlen=FPS_MAX_SAMPLES)
        self._digest: int | None = None
        self._identical_run = 0
        self._chroma: np.ndarray | None = None  # Farbwerte des letzten unbeschädigten Bildes

    def observe(self, frame: np.ndarray | None) -> FrameStatus:
        with self._lock:
            if frame is None:
                return self._fail(FrameStatus.AUSGEFALLEN)
            if frame.size == 0 or frame.dtype != np.uint8:
                return self._fail(FrameStatus.BESCHAEDIGT)

            now = self._clock()
            self._frames += 1
            self._last_frame_at = now
            self._frame_times.append(now)
            self._track_repeats(frame)
            thumbnail = cv2.resize(frame, THUMBNAIL_SIZE, interpolation=cv2.INTER_AREA)
            if float(thumbnail.mean()) < self._black_mean:
                self._status = FrameStatus.SCHWARZ
            elif self._has_magenta_band(thumbnail):
                self._status = FrameStatus.BESCHAEDIGT
            elif self._identical_run > self._freeze_after_frames:
                self._status = FrameStatus.NICHT_FRISCH
            else:
                self._status = FrameStatus.FRISCH
            return self._status

    def status(self) -> FrameStatus:
        with self._lock:
            return self._current_status()

    def snapshot(self) -> dict:
        with self._lock:
            now = self._clock()
            age = None if self._last_frame_at is None else now - self._last_frame_at
            return {"frames": self._frames, "failures": self._failures,
                    "repeats": self._repeats, "fps": self._measured_fps(now),
                    "last_age_s": age, "status": self._current_status().value}

    def _fail(self, status: FrameStatus) -> FrameStatus:
        self._failures += 1
        self._status = status
        return status

    def _track_repeats(self, frame: np.ndarray) -> None:
        # Prüfsumme statt Bildkopie: spart Speicher und bleibt gültig, falls der Aufrufer das
        # Bild später verändert.
        digest = zlib.crc32(np.ascontiguousarray(frame))
        if digest == self._digest:
            self._repeats += 1
            self._identical_run += 1
        else:
            self._digest = digest
            self._identical_run = 1

    def _has_magenta_band(self, thumbnail: np.ndarray) -> bool:
        """Einbruch M1b E-5: Bis zur untersten Zeile sind Cr und Cb über die volle Breite erhöht.

        Verglichen wird mit dem Vorbild statt mit Absolutwerten, damit Magenta im Motiv nicht
        zählt. Die oberste Zeile muss unberührt sein: Ein Farbstich im ganzen Bild ist kein
        Einbruch. Ein beschädigtes Bild wird nie Vergleichsbild, damit auch Folgen auffallen.
        """
        if thumbnail.ndim != 3 or thumbnail.shape[2] != 3:
            return False
        chroma = cv2.cvtColor(thumbnail, cv2.COLOR_BGR2YCrCb)[:, :, 1:].astype(np.int16)
        damaged = False
        if self._chroma is not None:
            shifted = ((chroma - self._chroma) >= MAGENTA_MIN_SHIFT).all(axis=2)
            rows = shifted.mean(axis=1) >= MAGENTA_MIN_ROW_SHARE
            damaged = bool(rows[-1]) and not bool(rows[0])
        if not damaged:
            self._chroma = chroma
        return damaged

    def _current_status(self) -> FrameStatus:
        if (self._status is FrameStatus.FRISCH
                and self._clock() - self._last_frame_at > self._stale_after_s):
            return FrameStatus.NICHT_FRISCH
        return self._status

    def _measured_fps(self, now: float) -> float:
        recent = [t for t in self._frame_times if now - t <= FPS_WINDOW_S]
        span = recent[-1] - recent[0] if len(recent) > 1 else 0.0
        return (len(recent) - 1) / span if span > 0 else 0.0
