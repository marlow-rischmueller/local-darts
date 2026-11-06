"""Echte Kameras für das Aufnahmewerkzeug: Rig, Identität, Messwerte, Tick-Schleife.

`LiveCameras` bildet Geräte auf Kamera-IDs ab und gibt der Sitzung nur Bilder mit gültiger
Identität der aktuellen Generation frei. Eine neue Generation (Lesefehler, Ausfall) macht die
Identität ungültig; bei inhaltlicher Zuordnung wird sie im Hintergrund neu geprüft, eine manuelle
Zuordnung lässt sich nicht automatisch wiederherstellen.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import traceback
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from ..cameras import CameraRig, IdentityStatus, Reference, identify, open_dshow
from ..recording.format import encode_png
from ..recording.live import decode_fourcc
from .store import DatasetStore

DEVICES = (0, 1, 2)
WAIT_FRESH_S = 10.0
IDENTITY_SETTLE_S = 5.0  # Belichtung regelt direkt nach dem Öffnen noch nach
FPS_SETTLE_S = 2.2
TICK_HZ = 12.0
RECHECK_INTERVAL_S = 5.0
PREVIEW_WIDTH = 640
LIVE_PREVIEW_MAX_AGE_S = 0.15
PREVIEW_CACHE = 48
TARGET_SIZE = (1280, 720)
TARGET_FOURCC = "MJPG"
MIN_FPS = 20.0
DARK_MEAN = 60.0
BRIGHT_MEAN = 200.0
MAX_SATURATED = 0.05
SATURATED_LEVEL = 250


class CameraError(RuntimeError):
    """Kameras nicht nutzbar; die Meldung ist für den Nutzer bestimmt."""


class FrameSource(Protocol):
    cameras: tuple[str, ...]

    def start(self) -> None: ...
    def stop(self) -> None: ...
    def poll(self) -> tuple[dict, dict]: ...
    def image(self, camera: str) -> np.ndarray | None: ...
    def info(self) -> dict[str, dict]: ...
    def devices(self) -> dict[str, Any]: ...


def parse_assign(text: str | None) -> dict[int, str] | None:
    """`0=S16,1=S20,2=S15` → {0: "S16", ...}."""
    if not text:
        return None
    result: dict[int, str] = {}
    for part in text.split(","):
        device, _, camera = part.partition("=")
        if not device.strip().isdigit() or not camera.strip():
            raise CameraError(f"--assign nicht lesbar: {part!r}, erwartet z. B. 0=S16")
        result[int(device)] = camera.strip()
    return result


class LiveCameras:
    def __init__(self, references: Mapping[str, Reference], assign: Mapping[int, str] | None = None,
                 devices: Sequence[int] = DEVICES) -> None:
        self.references = dict(references)
        self.cameras = tuple(sorted(self.references))
        self.assign = dict(assign) if assign else None
        self._device_list = tuple(devices)
        self._device_of: dict[str, int] = {}
        self._identity: dict[str, dict] = {}
        self._opened: dict[int, dict] = {}
        self._rig: CameraRig | None = None
        self._recheck: threading.Thread | None = None
        self._last_recheck = 0.0
        if self.assign is not None:
            if (set(self.assign) != set(devices)
                    or sorted(self.assign.values()) != sorted(self.cameras)):
                raise CameraError(f"--assign muss alle Geräte {list(devices)} genau einmal auf "
                                  f"{list(self.cameras)} abbilden")

    def _open(self, device: int) -> Any:
        capture = open_dshow(device)
        if capture.isOpened():
            self._opened[device] = {
                "backend": "dshow",
                "fourcc": decode_fourcc(capture.get(cv2.CAP_PROP_FOURCC)),
                "width": int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)),
                "height": int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                "fps_nominal": float(capture.get(cv2.CAP_PROP_FPS))}
        return capture

    def start(self) -> None:
        rig = CameraRig(self._device_list, self._open)
        self._rig = rig
        rig.start()
        try:
            self._identify_settled(rig)
            time.sleep(FPS_SETTLE_S)  # Fenster der FPS-Messung füllen
        except BaseException:
            rig.stop()
            raise

    def _wait_fresh(self, rig: CameraRig) -> tuple[dict[int, int | None], dict]:
        deadline = time.monotonic() + WAIT_FRESH_S
        while time.monotonic() < deadline:
            generations = {d: rig.generation(d) for d in self._device_list}  # vor den Bildern lesen
            frames = rig.frames()
            if frames is not None:
                return generations, frames
            time.sleep(0.05)
        states = {d: (s["status"], s["error"]) for d, s in rig.snapshot().items()}
        raise CameraError(f"Nicht alle Kameras liefern nach {WAIT_FRESH_S:g} s frische Bilder: "
                          f"{states}")

    def _identify_settled(self, rig: CameraRig) -> None:
        """Prüft ab den ersten frischen Bildern bis `IDENTITY_SETTLE_S` lang neue Bilder, bis der
        Bildinhalt eindeutig ist."""
        generations, frames = self._wait_fresh(rig)
        deadline = time.monotonic() + IDENTITY_SETTLE_S
        while True:
            result = identify({d: entry[0] for d, entry in frames.items()}, self.references)
            if result.status is IdentityStatus.EINDEUTIG or time.monotonic() >= deadline:
                self._identify(rig, generations, result)
                return
            seen = {d: entry[1] for d, entry in frames.items()}
            while time.monotonic() < deadline:
                time.sleep(0.05)
                generations, frames = self._wait_fresh(rig)
                if all(frames[d][1] != t for d, t in seen.items()):
                    break

    def _identify(self, rig: CameraRig, generations: Mapping[int, int | None],
                  result: Any) -> None:
        matches = {m.device: m for m in result.matches}
        certain = result.status is IdentityStatus.EINDEUTIG
        if certain:
            device_of = dict(result.assignment)
            if self.assign is not None and {d: c for c, d in device_of.items()} != self.assign:
                raise CameraError(f"--assign widerspricht dem Bildinhalt: {device_of}")
            method = "bildinhalt"
        elif self.assign is not None:
            device_of = {camera: device for device, camera in self.assign.items()}
            method = "manuell_zugewiesen"
        else:
            detail = ", ".join(f"Gerät {m.device}: {m.camera_id} mit {m.inliers} Inliern "
                               f"(nächste {m.runner_up})" for m in result.matches)
            raise CameraError(f"Kameraidentität unsicher ({result.status.value}): {detail}. "
                              "Referenzen prüfen oder --assign setzen.")
        for camera, device in device_of.items():
            if not rig.confirm_identity(device, generations[device]):
                raise CameraError(f"Gerät {device} fiel während der Identifikation aus")
            match = matches[device]
            self._identity[camera] = {"method": method, "inliers": match.inliers,
                                      "runner_up": match.runner_up, "drift_px": match.drift_px}
        self._device_of = device_of

    def _recheck_identity(self) -> None:
        rig = self._rig
        generations = {d: rig.generation(d) for d in self._device_list}
        frames = rig.frames()
        if frames is None:
            return
        result = identify({d: entry[0] for d, entry in frames.items()}, self.references)
        if result.status is IdentityStatus.EINDEUTIG and dict(result.assignment) == self._device_of:
            for device in self._device_list:
                rig.confirm_identity(device, generations[device])

    def _maybe_recheck(self, valid: bool) -> None:
        method_ok = all(i["method"] == "bildinhalt" for i in self._identity.values())
        now = time.monotonic()
        running = self._recheck is not None and self._recheck.is_alive()
        if valid or not method_ok or running or now - self._last_recheck < RECHECK_INTERVAL_S:
            return
        self._last_recheck = now
        self._recheck = threading.Thread(target=self._recheck_identity, daemon=True,
                                         name="localdarts-dataset-identity")
        self._recheck.start()

    def poll(self) -> tuple[dict, dict]:
        rig = self._rig
        current = rig.read_consistent()  # Bild und Identität aus demselben Lock
        frames, health = {}, {}
        for camera, device in self._device_of.items():
            info = current[device]
            if info["frame"] is not None and info["identity_valid"]:
                frames[camera] = info["frame"]
            reason = info["error"]
            if not info["identity_valid"]:
                reason = "Identität ungültig (Gerät neu geöffnet)"
                if self._identity[camera]["method"] != "bildinhalt":
                    reason += "; manuelle Zuordnung, Neustart mit --resume nötig"
            if info["reader_stuck"]:
                reason = "Lesethread hängt, Neustart nötig"
            health[camera] = {"status": info["status"], "identity": info["identity_valid"],
                              "fps": info["fps"], "reason": reason}
        self._maybe_recheck(all(current[d]["identity_valid"] for d in self._device_of.values()))
        return frames, health

    def image(self, camera: str) -> np.ndarray | None:
        entry = self._rig.latest(self._device_of[camera])
        return None if entry is None else entry[0]

    def devices(self) -> dict[str, int]:
        return dict(self._device_of)

    def info(self) -> dict[str, dict]:
        snapshot = self._rig.snapshot()
        return {camera: {"device": device, **self._opened.get(device, {}),
                         "fps_measured": snapshot[device]["fps"],
                         "identity": self._identity[camera]}
                for camera, device in self._device_of.items()}

    def stop(self) -> None:
        if self._rig is not None:
            self._rig.stop()


class TickLoop(threading.Thread):
    """Führt die Sitzung mit 10 bis 15 Hz. `lock` trennt sie von den HTTP-Threads."""

    def __init__(self, source: FrameSource, session: Any, lock: Any, hz: float = TICK_HZ) -> None:
        super().__init__(name="localdarts-dataset-tick", daemon=True)
        self.source, self.session, self.lock = source, session, lock
        self.period = 1.0 / hz
        self.halt = threading.Event()

    def run(self) -> None:
        while not self.halt.is_set():
            started = time.monotonic()
            try:
                frames, health = self.source.poll()
                with self.lock:
                    self.session.update(frames, health, time.monotonic())
            except Exception as exc:  # noqa: BLE001 – Sitzung sperren statt still weiterlaufen
                traceback.print_exc(file=sys.stderr)
                with self.lock:
                    self.session.fail(f"Interner Fehler: {exc!r}")
                return
            self.halt.wait(max(0.0, self.period - (time.monotonic() - started)))

    def stop(self) -> None:
        self.halt.set()
        self.join(timeout=5.0)


class Previews:
    """JPEG-Vorschau des gerade zu prüfenden Bursts (`v=<state_id>`) oder des Live-Bilds.

    Andere gespeicherte Zustände werden nie ausgeliefert: Das Live-Bild gehört zur laufenden Szene,
    frühere Aufnahmen könnten dagegen Holdout-Daten sein und liefen an `allow_holdout` vorbei.
    """

    def __init__(self, source: FrameSource, store: DatasetStore, lock: Any, session: Any) -> None:
        self.source, self.store, self.lock, self.session = source, store, lock, session
        self._saved: dict[tuple[str, str], bytes] = {}
        self._live: dict[str, tuple[float, bytes]] = {}

    @staticmethod
    def _encode(image: np.ndarray) -> bytes:
        height, width = image.shape[:2]
        if width > PREVIEW_WIDTH:
            size = (PREVIEW_WIDTH, round(height * PREVIEW_WIDTH / width))
            image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            raise CameraError("JPEG-Kodierung fehlgeschlagen")
        return data.tobytes()

    def __call__(self, camera: str, version: str) -> bytes | None:
        if camera not in self.source.cameras:
            return None
        if version == "live":
            now = time.monotonic()
            cached = self._live.get(camera)
            if cached is not None and now - cached[0] < LIVE_PREVIEW_MAX_AGE_S:
                return cached[1]
            image = self.source.image(camera)
            if image is None:
                return None
            data = self._encode(image)
            self._live[camera] = (now, data)
            return data
        key = (version, camera)
        with self.lock:
            if version != self.session.pending_state_id:
                return None
            image = None if key in self._saved else self.store.read_frames(version, camera)[-1]
        if image is not None:
            if len(self._saved) >= PREVIEW_CACHE:
                self._saved.pop(next(iter(self._saved)))
            self._saved[key] = self._encode(image)
        return self._saved[key]


def image_metrics(image: np.ndarray) -> dict[str, float]:
    """Helligkeit gesamt, Sättigung im zentralen Boardbereich, Laplace-Varianz als Messwert."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    center = gray[height // 4:height * 3 // 4, width // 4:width * 3 // 4]
    return {"mean": float(gray.mean()),
            "saturated_center": float(np.count_nonzero(center >= SATURATED_LEVEL)) / center.size,
            "sharpness_laplace_var": float(cv2.Laplacian(gray, cv2.CV_64F).var())}


def run_check(references: Mapping[str, Reference], assign: Mapping[int, str] | None,
              seconds: float, out: Path) -> int:
    source = LiveCameras(references, assign)
    source.start()
    try:
        rig = source._rig
        before = rig.snapshot()
        seen: dict[str, list[float]] = {camera: [] for camera in source.cameras}
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            for camera, device in source.devices().items():
                entry = rig.latest(device)
                if entry is not None and (not seen[camera] or entry[1] != seen[camera][-1]):
                    seen[camera].append(entry[1])
            time.sleep(0.004)
        after = rig.snapshot()
        out.mkdir(parents=True, exist_ok=True)
        report: dict[str, Any] = {"seconds": seconds, "cameras": {}}
        info = source.info()
        passed = True
        for camera, device in source.devices().items():
            times = seen[camera]
            span = times[-1] - times[0] if len(times) > 1 else 0.0
            fps = (len(times) - 1) / span if span > 0 else 0.0
            repeats = after[device]["repeats"] - before[device]["repeats"]
            image = source.image(camera)
            entry = {**info[camera], "unique_frames": len(times), "fps": fps, "repeats": repeats,
                     "status": after[device]["status"], "warnings": []}
            good = image is not None
            if image is not None:
                metrics = image_metrics(image)
                entry.update(metrics, size=[image.shape[1], image.shape[0]])
                good = (image.shape[1], image.shape[0]) == TARGET_SIZE
                if not DARK_MEAN <= metrics["mean"] <= BRIGHT_MEAN:
                    entry["warnings"].append(f"Helligkeit {metrics['mean']:.0f} außerhalb "
                                             f"{DARK_MEAN:.0f} bis {BRIGHT_MEAN:.0f}")
                if metrics["saturated_center"] > MAX_SATURATED:
                    entry["warnings"].append("Sättigung im Boardbereich über 5 %")
                (out / f"{camera}.png").write_bytes(encode_png(image))
            good = (good and entry.get("fourcc") == TARGET_FOURCC and fps >= MIN_FPS
                    and repeats == 0)
            entry["ok"] = good
            passed = passed and good
            report["cameras"][camera] = entry
            print(f"{camera}: Gerät {device}, {entry.get('size')}, {entry.get('fourcc')}, "
                  f"{fps:.1f} FPS, {repeats} Wiederholungen, Identität "
                  f"{entry['identity']['method']}, Helligkeit {entry.get('mean', 0):.0f}, "
                  f"Schärfe {entry.get('sharpness_laplace_var', 0):.0f}: "
                  f"{'OK' if good else 'NICHT OK'}")
            for warning in entry["warnings"]:
                print(f"  Warnung: {warning}")
        report["ok"] = passed
        (out / "check.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                        encoding="utf-8")
        print(f"Bericht: {out / 'check.json'}")
        return 0 if passed else 1
    finally:
        source.stop()
