"""Bildquelle des Live-Workers: CameraRig plus Identitätsprüfung (E-03, PK-08b).

DSHOW-Indizes haben keine eigene Bedeutung. Deshalb liefert die Quelle Bildsätze nur unter Kamera-IDs, und nur,
solange `identify` jedes Gerät eindeutig einer Referenz zugeordnet hat und die Bestätigung zur aktuellen Generation
des Geräts gehört (`CameraRig.confirm_identity`). Fällt ein Gerät aus oder wird es neu geöffnet, steigt seine
Generation, und die Quelle liefert erst nach erneuter Prüfung wieder Bilder.

Schnittstelle (docs/schnittstellen/PK-08-live.md): `start()`, `stop()`, `frames()` (blockiert begrenzt; Dict
Kamera-ID -> Bild oder `None`, wenn kein vollständiger neuer Satz da ist), `status()`.
"""
from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime

import numpy as np

from .identity import IdentityResult, IdentityStatus, Reference, identify
from .rig import CameraHandle, CameraRig, open_dshow

FRAME_WAIT_S = 0.5          # so lange wartet `frames()` auf einen vollständigen neuen Satz
IDENTIFY_INTERVAL_S = 2.0   # frühester Abstand zweier Identitätsprüfungen (SIFT ist teuer)
POLL_S = 0.01
UNCONFIRMED = "IDENTITAET_UNBESTAETIGT"


class IdentifiedRigSource:
    def __init__(self, devices: Sequence[int], references: dict[str, Reference], *,
                 open_camera: Callable[[int], CameraHandle] = open_dshow,
                 rig: CameraRig | None = None,
                 identify_fn: Callable[[dict[int, np.ndarray], dict[str, Reference]], IdentityResult] = identify,
                 clock: Callable[[], float] = time.monotonic,
                 frame_wait_s: float = FRAME_WAIT_S,
                 identify_interval_s: float = IDENTIFY_INTERVAL_S) -> None:
        self._devices = list(devices)
        self._references = references
        self._rig = rig if rig is not None else CameraRig(self._devices, open_camera)
        self._identify = identify_fn
        self._clock = clock
        self._frame_wait_s = frame_wait_s
        self._identify_interval_s = identify_interval_s
        self._stop = threading.Event()
        self._assignment: dict[str, int] = {}
        self._last_stamp: tuple[float, ...] | None = None
        self._last_identify: float | None = None
        self._seen_generations: dict[int, int | None] | None = None  # Stand der letzten Auslieferung
        self.identity_note = ""
        # Letzter bestätigter Stand. Jede Bestätigung ersetzt das Dict, auch bei gleichen Indizes.
        self.camera_assignment: dict[str, dict] | None = None

    def start(self) -> None:
        self._rig.start()

    @contextmanager
    def identity_reference_update(self, references: dict[str, Reference]):
        """Übergibt der nächsten Identitätsprüfung die neuen Referenzen nach erfolgreichem Zeigerwechsel."""
        yield
        self._references = references

    def stop(self) -> None:
        self._stop.set()
        self._rig.stop()

    def frames(self) -> dict[str, np.ndarray] | None:
        deadline = self._clock() + self._frame_wait_s
        outage = False  # Ausfall seit der letzten Auslieferung beobachtet: erst `None`, dann wieder Bilder
        while not self._stop.is_set():
            generations = {device: self._rig.generation(device) for device in self._devices}  # VOR den Bildern
            seen = self._seen_generations
            if seen is not None and generations != seen:
                outage = True
            raw = self._rig.frames()
            if raw is None:
                outage = outage or seen is not None
            else:
                if not all(self._rig.identity_valid(device) for device in self._devices):
                    if not self._check_identity(raw, generations):
                        return None  # Generationswechsel während der Identifikation: neue Prüfung im nächsten Aufruf
                if all(self._rig.identity_valid(device) for device in self._devices) and self._assignment:
                    stamp = tuple(raw[device][1] for device in sorted(raw))
                    # Ein neuer Satz braucht neuen Inhalt JEDER Kamera. Ein
                    # verändertes Tupel allein ließ stehende/rückläufige Einzel-
                    # zeiten zusammen mit frischen Nachbarkameras passieren.
                    advances = (all(math.isfinite(t) for t in stamp)
                                and (self._last_stamp is None or generations != seen or
                                     all(t > old for t, old in zip(stamp, self._last_stamp))))
                    if advances and not self._stop.is_set():
                        if generations != seen:
                            at = datetime.now(UTC).isoformat()
                            self.camera_assignment = {
                                camera: {"device_index": device, "device_name": None, "source": "identity", "at": at}
                                for camera, device in self._assignment.items()
                            }
                        self._last_stamp = stamp
                        self._seen_generations = generations
                        if outage:
                            return None
                        return {camera: raw[device][0] for camera, device in self._assignment.items()}
            if self._clock() >= deadline:
                return None
            self._stop.wait(POLL_S)
        return None

    def status(self) -> dict[str, dict]:
        names = {device: camera for camera, device in self._assignment.items()}
        result: dict[str, dict] = {}
        for device, entry in self._rig.snapshot().items():
            state = str(entry.get("status"))
            if state == "FRISCH" and not entry.get("identity_valid"):
                state = UNCONFIRMED
            fps = entry.get("fps")
            result[names.get(device, f"device_{device}")] = {
                "status": state, "fps": float(fps) if isinstance(fps, (int, float)) else 0.0,
                "dropouts": entry.get("dropouts")}
        return result

    def _check_identity(self, raw: dict[int, tuple[np.ndarray, float]], generations: dict[int, int | None]) -> bool:
        """Falsch, wenn sich während der Prüfung die Generation eines Geräts geändert hat."""
        now = self._clock()
        if self._last_identify is not None and now - self._last_identify < self._identify_interval_s:
            return True
        self._last_identify = now
        try:
            result = self._identify({device: raw[device][0] for device in self._devices}, self._references)
        except Exception as exc:  # noqa: BLE001 - keine Zuordnung, kein Bild
            self._assignment = {}
            self.identity_note = f"Identitätsprüfung fehlgeschlagen: {exc!r}"
            return True
        if result.status is not IdentityStatus.EINDEUTIG:
            self._assignment = {}
            self.identity_note = f"Kameras nicht eindeutig zugeordnet ({result.status.value})"
            return True
        self._assignment = dict(result.assignment)
        self.identity_note = ""
        for device in self._devices:
            generation = generations[device]
            if generation is None or not self._rig.confirm_identity(device, generation):
                self._assignment = {}  # Gerät ist zwischenzeitlich ausgefallen: erneut prüfen
                self._last_identify = None
                return False
        return True
