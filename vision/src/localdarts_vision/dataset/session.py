"""Aufnahmeautomat (PK-11 §Zustandsautomat). Rein logisch: keine Threads, keine eigene Uhr.

Der Aufrufer liefert je Tick `update(frames, health, now)`. Die einzige Zeitfunktion ist die Dauer
der Ruhe; ohne echte Änderung oder ausdrückliche Nutzeraktion entsteht keine Nachher-Aufnahme.
Fehlt eine Kamera, friert sie ein oder verliert sie die Identität, gibt es `KAMERA_FEHLER` und
keine Aufnahme, auch keine Bestätigung: Ein Zustand mit weniger als drei Kameras entsteht nie.

`state.json` eines `empty`/`before`-Bursts trägt die künstliche `step_id` `<Szene>-empty` bzw.
`<Schritt>-before`, damit genau eine Datei je Schritt die bestätigte Nachher-Aufnahme ist;
`for_step` nennt den zugehörigen Planschritt.
"""
from __future__ import annotations

import hashlib
import math
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field as dc_field
from typing import Any

import cv2
import numpy as np

from ..calibration.board import segment_at
from ..recording.format import format_utc, utc_now
from .plan import Plan
from .store import DatasetStore

PHASE_TEXT = {
    "STARTEN": "Start",
    "REFERENZ_STABILISIERT": "Board nicht berühren, Referenz wird erfasst",
    "BEREIT": "Bitte Dart stecken",
    "AENDERUNG_ERKANNT": "Änderung erkannt, Bewegung läuft",
    "RUHE_ABWARTEN": "Warte auf Ruhe",
    "AUFNAHME": "Aufnahme läuft, Board nicht berühren",
    "BESTAETIGUNG": "Bitte Aufnahme prüfen und bestätigen",
    "BOARD_ABWEICHUNG": "Board weicht von der letzten Aufnahme ab: Stand wiederherstellen oder "
                        "tatsächliche Belegung bestätigen",
    "SZENE_ENDE": "Szene abgeschlossen",
    "PLAN_ENDE": "Plan abgeschlossen",
    "KAMERA_FEHLER": "Kamerafehler, Aufnahme blockiert",
}
OUTCOMES = ("bestaetigt", "korrigiert", "unbestimmt", "nicht_platziert")
METHODS = ("keine", "sicht_soll", "klick_grafik", "vermessen")
OCCLUSIONS = ("keine", "teilweise", "stark")
MIN_UNCERTAINTY_GRAPHIC_MM = 2.0
VALID_FIELDS = frozenset({f"{ring}{number}" for ring in "SDT" for number in range(1, 21)}
                         | {"S25", "D25", "MISS"})
BOARD_ACCEPTED = "zustand_verschoben_bestaetigt"
ACCEPT_TRIGGER = "abweichung_bestaetigt"


class ConfirmError(ValueError):
    """Ungültige Bestätigung; der Zustand bleibt unverändert."""

    def __init__(self, message: str, conflict: bool = False) -> None:
        super().__init__(message)
        self.conflict = conflict


class CaptureError(RuntimeError):
    """Aktion ist im aktuellen Zustand nicht erlaubt."""


@dataclass(frozen=True)
class CaptureConfig:
    settle_s: float = 1.5
    pixel_threshold: int = 12
    still_fraction: float = 0.0015
    motion_fraction: float = 0.003
    min_change_px: int = 25
    max_change_fraction: float = 0.15
    burst: int = 3
    burst_timeout_s: float = 3.0
    reuse_before_s: float = 120.0
    frozen_after_s: float = 1.0  # gleicher Inhalt länger als das gilt als eingefroren


def reduce_frame(image: np.ndarray) -> np.ndarray:
    """Graubild, Kantenlänge geviertelt, Gaußfilter 5×5."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    height, width = gray.shape[:2]
    small = cv2.resize(gray, (width // 4, height // 4), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(small, (5, 5), 0)


def mean_reduced(images: Sequence[np.ndarray]) -> np.ndarray:
    return np.rint(np.mean([reduce_frame(image) for image in images], axis=0)).astype(np.uint8)


@dataclass
class _Camera:
    last_t: float | None = None
    crc: int | None = None
    changed_at: float | None = None
    reduced: np.ndarray | None = None
    motion: float = 0.0
    changed_px: int = 0
    status: str = "NICHT_FRISCH"
    identity: bool = False
    fps: float | None = None
    reason: str | None = "noch kein Bild"


@dataclass
class _Burst:
    kind: str
    ausloeser: str
    flags: list[str]
    started: float
    frames: dict[str, list] = dc_field(default_factory=dict)
    crcs: dict[str, set] = dc_field(default_factory=dict)
    last_t: dict[str, float] = dc_field(default_factory=dict)
    accepted: dict | None = None  # vom Nutzer genannte Belegung (`accept_reference`)
    basis: dict[str, np.ndarray] | None = None  # Bildstand beim Akzeptieren


@dataclass
class _Capture:
    """Letzte veröffentlichte Aufnahme des aktuellen Boardzustands."""

    state_id: str
    reduced: dict[str, np.ndarray]
    at: float | None  # `None` nach Wiederaufnahme: Alter unbekannt


class CaptureSession:
    def __init__(self, plan: Plan, store: DatasetStore, config: CaptureConfig | None = None, *,
                 cameras: Sequence[str] = ("S15", "S16", "S20"),
                 masks: Mapping[str, np.ndarray] | None = None,
                 devices: Mapping[str, Any] | None = None,
                 annotator: str = "nutzer", only_scene: str | None = None) -> None:
        self.plan = plan
        self.plan_dict = plan.raw
        self.store = store
        self.config = config or CaptureConfig()
        self.cameras = tuple(cameras)
        self.dataset_id = store.dataset_id
        self.annotator = annotator
        self._masks = dict(masks or {})
        self._devices = dict(devices or {})
        self._scenes = [s for s in plan.scenes if only_scene in (None, s["scene_id"])]
        if not self._scenes:
            raise CaptureError(f"Szene {only_scene} steht nicht im Plan")
        self._cams = {camera: _Camera() for camera in self.cameras}
        self.phase = "STARTEN"
        self._now = 0.0
        self._still_since: float | None = None
        self._scene_index = 0
        self._step_index = 0
        self._scene_fresh = True          # Szene braucht noch ihre `empty`-Aufnahme
        self._board: list[int] = []       # tatsächlich steckende Darts
        self._removed: set[int] = set()
        self._confirmed: dict[str, dict] = {}
        self._ref: dict[str, np.ndarray] | None = None
        self._last: _Capture | None = None
        self._empty: dict[str, np.ndarray] | None = None
        # Datensatzweite Leer-Basis: letzte Aufnahme, die das Board nachweislich leer zeigt.
        self._empty_basis: dict[str, np.ndarray] | None = None
        self._empty_basis_id: str | None = None
        self._reported: list[int] | None = None  # gemeldete Darts bei gesperrter Leeraufnahme
        self._burst_repeats: dict[str, int] = {}  # verworfene inkonsistente Bursts je Schritt
        self._pending: dict | None = None
        self._burst: _Burst | None = None
        self._before_flags: list[str] = []
        self._error: str | None = None
        self._fatal: str | None = None
        self._notice: str | None = None
        self._deviation: dict[str, int] | None = None
        if store.states or store.skipped:
            self._restore()

    # --- Wiederaufnahme ---------------------------------------------------------------------------

    def _reduced_of(self, state_id: str) -> dict[str, np.ndarray]:
        return {camera: mean_reduced(self.store.read_frames(state_id, camera))
                for camera in self.cameras}

    def _restore(self) -> None:
        states = self.store.states
        skipped = self.store.skipped
        basis = next((s for s in reversed(states) if s["kind"] == "empty"
                      or (s["kind"] == "removed" and s["confirmed"]
                          and s.get("leer_technisch_bestaetigt")
                          and not s["darts_on_board"])), None)
        if basis is not None:
            self._empty_basis = self._reduced_of(basis["state_id"])
            self._empty_basis_id = basis["state_id"]
        done = {s["step_id"]: s for s in states if s["kind"] in ("after", "removed") and s["confirmed"]}
        open_state = next((s for s in reversed(states)
                           if s["kind"] in ("after", "removed") and not s["confirmed"]), None)
        accepted = {s["for_step"]: s for s in states
                    if s["kind"] == "before" and BOARD_ACCEPTED in s["flags"]}
        for index, scene in enumerate(self._scenes):
            board: list[int] = []
            removed: set[int] = set()
            position = None
            for step_index, step in enumerate(scene["steps"]):
                if step["step_id"] in accepted:
                    named = accepted[step["step_id"]]["darts_on_board"]
                    removed.update(set(board) - set(named))
                    board = list(named)
                if step["step_id"] in skipped:
                    continue
                state = done.get(step["step_id"])
                if state is None:
                    position = step_index
                    break
                self._confirmed[step["step_id"]] = state["confirmed"]
                named = list(state["darts_on_board"])
                removed.update(set(board) - set(named))
                removed.difference_update(named)
                board = named
            if position is not None:
                self._scene_index, self._step_index = index, position
                self._board, self._removed = board, removed
                self._restore_scene(scene, states, open_state)
                return
        self._scene_index = len(self._scenes) - 1
        self._step_index = len(self._scenes[-1]["steps"])
        self.phase = "PLAN_ENDE"

    def _restore_scene(self, scene: dict, states: list[dict], open_state: dict | None) -> None:
        own = [s for s in states if s["scene_id"] == scene["scene_id"]]
        empty = next((s for s in own if s["kind"] == "empty"), None)
        if empty is None:
            return
        self._scene_fresh = False
        self._empty = self._reduced_of(empty["state_id"])
        if open_state is not None and open_state["scene_id"] == scene["scene_id"]:
            self._pending = open_state
            prev = open_state["prev_state_id"]
            self._ref = self._reduced_of(prev) if prev else self._empty
            self._last = _Capture(open_state["state_id"], self._reduced_of(open_state["state_id"]),
                                  None)
            return
        last = own[-1]
        self._last = _Capture(last["state_id"], self._reduced_of(last["state_id"]), None)

    # --- Hilfen ------------------------------------------------------------------------------------

    @property
    def _scene(self) -> dict:
        return self._scenes[self._scene_index]

    @property
    def _step(self) -> dict | None:
        steps = self._scene["steps"]
        if self._step_index >= len(steps):
            return None
        step = steps[self._step_index]
        if step["action"] == "remove":
            darts = [d for d in step["darts"] if d in self._board]
            if darts != step["darts"]:
                stay = [d for d in self._board if d not in darts]
                instruction = "Bitte Darts {} entfernen; {}.".format(
                    ", ".join(map(str, darts)) or "keine",
                    "Darts " + ", ".join(map(str, stay)) + " stecken lassen" if stay
                    else "danach Board leer prüfen")
                return {**step, "darts": darts, "instruction": instruction}
        return step

    def _event(self, name: str, **fields: Any) -> None:
        self.store.event(name, **fields)

    def _diff(self, a: np.ndarray, b: np.ndarray, camera: str) -> tuple[int, float]:
        """Geänderte Pixel im reduzierten Bild und ihr Anteil."""
        changed = cv2.absdiff(a, b) > self.config.pixel_threshold
        mask = self._masks.get(camera)
        if mask is not None:
            changed = changed & mask
            total = int(np.count_nonzero(mask)) or 1
        else:
            total = changed.size
        count = int(np.count_nonzero(changed))
        return count, count / total

    def _stable(self) -> bool:
        return (self._still_since is not None
                and self._now - self._still_since >= self.config.settle_s)

    def _reference_base(self) -> dict[str, np.ndarray] | None:
        """Vergleichsbasis der nächsten Referenz: vor `empty` die Leer-Basis, sonst die letzte Aufnahme."""
        if self._scene_fresh:
            return self._empty_basis
        return None if self._last is None else self._last.reduced

    def _moved_since_last(self) -> dict[str, int] | None:
        """Geänderte Pixel gegen die Vergleichsbasis, wenn eine Kamera `min_change_px` erreicht."""
        base = self._reference_base()
        if base is None:
            return None
        changed = self._changed_against(base)
        return changed if any(v >= self.config.min_change_px for v in changed.values()) else None

    def _max_motion(self) -> float:
        return max(cam.motion for cam in self._cams.values())

    def _changed_against(self, reference: Mapping[str, np.ndarray]) -> dict[str, int]:
        return {camera: self._diff(cam.reduced, reference[camera], camera)[0]
                for camera, cam in self._cams.items() if cam.reduced is not None}

    # --- Tick --------------------------------------------------------------------------------------

    def update(self, frames: Mapping[str, tuple[np.ndarray, float]],
               health: Mapping[str, Mapping[str, Any]], now: float) -> None:
        self._now = now
        new = self._observe(frames, health, now)
        faults = {c: cam.reason for c, cam in self._cams.items() if cam.reason}
        if self._ref is not None:
            for camera, count in self._changed_against(self._ref).items():
                self._cams[camera].changed_px = count
        if self.phase == "PLAN_ENDE":
            return
        if faults or self._fatal:
            self._enter_fault(faults)
            return
        handler = getattr(self, f"_tick_{self.phase.lower()}")
        handler(new)

    def _observe(self, frames, health, now) -> dict[str, tuple[np.ndarray, float, int]]:
        """Aktualisiert Kamerazustand, Bewegung und Ruhe; Rückgabe: neue Bilder dieses Ticks."""
        new: dict[str, tuple[np.ndarray, float, int]] = {}
        moved = False
        for camera, cam in self._cams.items():
            entry = frames.get(camera)
            info = health.get(camera) or {}
            cam.status = str(info.get("status", "AUSGEFALLEN"))
            cam.identity = bool(info.get("identity", False))
            cam.fps = info.get("fps")
            cam.reason = None
            if entry is None:
                cam.reason = info.get("reason") or f"kein frisches Bild ({cam.status})"
            elif cam.status != "FRISCH":
                cam.reason = info.get("reason") or f"Status {cam.status}"
            elif not cam.identity:
                cam.reason = "Identität nicht bestätigt"
            if entry is None:
                moved = True
                continue
            image, t = entry
            crc = zlib.crc32(np.ascontiguousarray(image))
            if crc != cam.crc:
                cam.crc, cam.changed_at = crc, now
            elif cam.changed_at is not None and now - cam.changed_at > self.config.frozen_after_s:
                cam.reason = cam.reason or "eingefroren: Inhalt unverändert"
                cam.status = "EINGEFROREN"
            if cam.changed_at == now and (cam.last_t is None or t > cam.last_t):
                cam.last_t = t
                reduced = reduce_frame(image)
                if cam.reduced is not None:
                    cam.motion = self._diff(reduced, cam.reduced, camera)[1]
                cam.reduced = reduced
                new[camera] = (image, t, crc)
            if cam.reason:
                moved = True
        if moved or self._max_motion() > self.config.still_fraction:
            self._still_since = None
        elif self._still_since is None:
            self._still_since = now
        return new

    # --- Kamerafehler ------------------------------------------------------------------------------

    def _enter_fault(self, faults: Mapping[str, str | None]) -> None:
        reasons = "; ".join(f"{c}: {r}" for c, r in faults.items())
        text = self._fatal or reasons
        self._deviation = None
        if self.phase != "KAMERA_FEHLER":
            self._burst = None
            self.phase = "KAMERA_FEHLER"
            self._event("kamera_fehler", grund=text)
        self._error = text

    def _tick_kamera_fehler(self, new) -> None:
        if not self._stable():
            return
        self._error = None
        self._event("kamera_wieder_bereit")
        self.phase = self._resting_phase()

    def _resting_phase(self) -> str:
        if self._pending is not None:
            return "BESTAETIGUNG"
        return "BEREIT" if self._ref is not None else "REFERENZ_STABILISIERT"

    def fail(self, message: str) -> None:
        """Dauerhafter Fehler (z. B. Tick-Schleife); nur ein Neustart hebt ihn auf."""
        self._fatal = message
        self._enter_fault({})

    # --- Regelablauf -------------------------------------------------------------------------------

    def _tick_starten(self, new) -> None:
        self.phase = "BESTAETIGUNG" if self._pending is not None else "REFERENZ_STABILISIERT"

    def _tick_referenz_stabilisiert(self, new) -> None:
        if self._step is None:
            self._after_step()
            return
        if not self._stable():
            return
        moved = self._moved_since_last()
        if moved is not None:
            self._enter_deviation(moved)
            return
        if self._scene_fresh:
            self._start_burst("empty", "automatisch", [])
            return
        if self._last is None:
            self._start_burst("before", "automatisch", [])
            return
        if self._last.at is None or self._now - self._last.at > self.config.reuse_before_s:
            self._start_burst("before", "automatisch", [])
        else:
            self._ref = self._last.reduced
            self.phase = "BEREIT"

    def _enter_deviation(self, changed: dict[str, int]) -> None:
        self._deviation = changed
        self.phase = "BOARD_ABWEICHUNG"
        self._event("board_abweichung", changed_px=changed, darts_on_board=self._board,
                    step_id=self._step["step_id"])

    def _tick_board_abweichung(self, new) -> None:
        if not self._stable():
            return
        moved = self._moved_since_last()
        if moved is not None:
            self._deviation = moved
            return
        self._deviation = None
        self._reported = None
        self._notice = None
        self._event("board_abweichung_aufgehoben", step_id=self._step["step_id"])
        self.phase = "REFERENZ_STABILISIERT"

    def _tick_bereit(self, new) -> None:
        if (self._max_motion() > self.config.motion_fraction
                or any(self._cams[c].changed_px >= self.config.min_change_px for c in self.cameras)):
            self.phase = "AENDERUNG_ERKANNT"

    def _tick_aenderung_erkannt(self, new) -> None:
        if self._max_motion() <= self.config.still_fraction:
            self.phase = "RUHE_ABWARTEN"

    def _tick_ruhe_abwarten(self, new) -> None:
        if self._max_motion() > self.config.still_fraction:
            self.phase = "AENDERUNG_ERKANNT"
            return
        if not self._stable():
            return
        changed = self._changed_against(self._ref)
        if not any(v >= self.config.min_change_px for v in changed.values()):
            self._event("aenderung_verworfen", changed_px=changed,
                        step_id=self._step["step_id"])
            self.phase = "BEREIT"
            return
        self._start_burst("after" if self._step["action"] == "place" else "removed",
                          "automatisch", [])

    def _tick_szene_ende(self, new) -> None:
        if not self._stable():
            return
        self._scene_index += 1
        self._step_index = 0
        self._board, self._removed = [], set()
        self._ref = self._last = self._empty = None
        self._scene_fresh = True
        self._skip_done_steps()
        self.phase = "REFERENZ_STABILISIERT"

    def _tick_bestaetigung(self, new) -> None:
        pass

    # --- Burst -------------------------------------------------------------------------------------

    def _start_burst(self, kind: str, ausloeser: str, flags: list[str]) -> None:
        self._burst = _Burst(kind, ausloeser, list(flags), self._now,
                             {c: [] for c in self.cameras}, {c: set() for c in self.cameras})
        self.phase = "AUFNAHME"

    def _tick_aufnahme(self, new) -> None:
        burst = self._burst
        size = self.config.burst
        for camera, (image, t, crc) in new.items():
            frames = burst.frames[camera]
            if len(frames) >= size or crc in burst.crcs[camera]:
                continue
            if camera in burst.last_t and t <= burst.last_t[camera]:
                continue
            frames.append((image, t))
            burst.crcs[camera].add(crc)
            burst.last_t[camera] = t
        if self._max_motion() > self.config.still_fraction:
            if burst.ausloeser != "manuell":
                self._abort_burst("bewegung_im_burst")
                return
            if "nicht_stabil" not in burst.flags:
                burst.flags.append("nicht_stabil")
        if all(len(frames) >= size for frames in burst.frames.values()):
            if not self._burst_consistent(burst):
                self._abort_burst("burst_inkonsistent")
            elif (changed := self._accepted_slipped(burst)) is not None:
                self._burst = None
                self._still_since = None
                self._event("referenz_verworfen", changed_px=changed)
                self._enter_deviation(changed)
            elif self._before_slipped(burst):
                self._abort_burst("board_abweichung_im_burst")
            else:
                self._finish_burst()
        elif self._now - burst.started > self.config.burst_timeout_s:
            self._abort_burst("burst_unvollstaendig")

    def _burst_consistent(self, burst: _Burst) -> bool:
        """Alle Bilder eines Bursts zeigen je Kamera paarweise denselben Boardzustand."""
        for camera, frames in burst.frames.items():
            reduced = [reduce_frame(image) for image, _ in frames]
            for i, first in enumerate(reduced):
                for second in reduced[i + 1:]:
                    if self._diff(first, second, camera)[0] >= self.config.min_change_px:
                        return False
        return True

    def _accepted_slipped(self, burst: _Burst) -> dict[str, int] | None:
        """Der Burst muss den Bildstand zeigen, den der Nutzer akzeptiert hat; die Vergleichswerte
        wandern in `state.json`. Rückgabe: geänderte Pixel, wenn er das nicht tut."""
        if burst.basis is None:
            return None
        changed = {c: self._diff(mean_reduced([image for image, _ in burst.frames[c]]),
                                 burst.basis[c], c)[0] for c in self.cameras}
        for camera, count in changed.items():
            burst.accepted["basis"][camera]["changed_px"] = count
        return changed if any(v >= self.config.min_change_px for v in changed.values()) else None

    def _before_slipped(self, burst: _Burst) -> bool:
        """Eine Referenz ohne Nutzerbestätigung muss noch ihre Vergleichsbasis zeigen."""
        base = self._reference_base()
        if burst.kind not in ("empty", "before") or burst.accepted is not None or base is None:
            return False
        return any(self._diff(mean_reduced([image for image, _ in burst.frames[c]]),
                              base[c], c)[0] >= self.config.min_change_px for c in self.cameras)

    def _abort_burst(self, reason: str) -> None:
        kind = self._burst.kind
        self._burst = None
        fields: dict[str, Any] = {}
        if reason == "burst_inkonsistent" and self._step is not None:
            step_id = self._step["step_id"]
            self._burst_repeats[step_id] = self._burst_repeats.get(step_id, 0) + 1
            fields["anzahl"] = self._burst_repeats[step_id]
        self._event(reason, kind=kind, **fields)
        self._still_since = None
        self.phase = "RUHE_ABWARTEN" if kind in ("after", "removed") else "REFERENZ_STABILISIERT"

    def _finish_burst(self) -> None:
        burst = self._burst
        self._burst = None
        reduced = {c: mean_reduced([img for img, _ in burst.frames[c]]) for c in self.cameras}
        step = self._step
        record = self._record(burst, step, reduced)
        try:
            state = self.store.publish(record, burst.frames, self._devices)
        except Exception as exc:  # noqa: BLE001 – nichts veröffentlicht, Grund sichtbar machen
            self._error = f"Speichern fehlgeschlagen: {exc!r}"
            self._still_since = None
            self.phase = "KAMERA_FEHLER"
            self._event("speichern_fehlgeschlagen", grund=repr(exc), kind=burst.kind)
            return
        self._last = _Capture(state["state_id"], reduced, self._now)
        self._burst_repeats.pop(step["step_id"], None)
        if burst.kind in ("empty", "before"):
            if burst.kind == "empty":
                self._empty = reduced
                self._scene_fresh = False
                self._empty_basis, self._empty_basis_id = reduced, state["state_id"]
            self._ref = reduced
            self.phase = "BEREIT"
            if burst.accepted is not None:
                self._apply_accepted(burst.accepted["darts_on_board"])
        else:
            self._pending = state
            self.phase = "BESTAETIGUNG"

    def _apply_accepted(self, darts: list[int]) -> None:
        self._removed.update(set(self._board) - set(darts))
        self._board = list(darts)
        self._deviation = None
        self._reported = None
        self._notice = None
        self._skip_dependents("belegung_korrigiert")
        self._skip_done_steps()
        if self._step is None:
            self._after_step()

    def _record(self, burst: _Burst, step: dict, reduced: dict[str, np.ndarray]) -> dict[str, Any]:
        kind = burst.kind
        flags = list(burst.flags)
        scene = self._scene
        change: dict[str, dict] = {}
        darts = list(self._board)
        extra: dict[str, Any] = {}
        if kind in ("after", "removed") and self._ref is not None:
            for camera in self.cameras:
                count, fraction = self._diff(reduced[camera], self._ref[camera], camera)
                change[camera] = {"changed_px": count, "changed_fraction": fraction}
            hits = [c for c, v in change.items() if v["changed_px"] >= self.config.min_change_px]
            if not hits:
                flags.append("keine_aenderung_gemessen")
            elif len(hits) < len(self.cameras):
                flags.append("aenderung_nicht_in_allen_kameras")
            if any(v["changed_fraction"] > self.config.max_change_fraction for v in change.values()):
                flags.append("grossflaechige_aenderung")
        if kind == "after":
            darts = list(dict.fromkeys([*self._board, step["dart"]]))
            if step["dart"] in self._board:
                flags.append("dart_bereits_gesteckt")
        elif kind == "removed":
            darts = [d for d in self._board if d not in step["darts"]]
            basis = self._empty_basis if self._empty_basis is not None else self._empty
            if basis is not None:
                changed = {c: self._diff(reduced[c], basis[c], c)[0] for c in self.cameras}
                extra["leer_vergleich"] = {"state_id": self._empty_basis_id,
                    "min_change_px": self.config.min_change_px, "changed_px": changed}
                empty = all(px < self.config.min_change_px for px in changed.values())
                extra["leer_technisch_bestaetigt"] = empty
                if darts and empty:
                    flags.append("leer_statt_teilentnahme")
                elif not darts and not empty:
                    flags.append("leer_nicht_bestaetigt")
        if burst.accepted is not None:
            darts = list(burst.accepted["darts_on_board"])
            extra["abweichung"] = burst.accepted
        if kind == "empty" and self._empty_basis is not None:
            extra["leer_basis"] = {
                "state_id": self._empty_basis_id, "min_change_px": self.config.min_change_px,
                "changed_px": {c: self._diff(reduced[c], self._empty_basis[c], c)[0]
                               for c in self.cameras}}
        if kind == "empty":
            step_id = f"{scene['scene_id']}-empty"
        elif kind == "before":
            step_id = f"{step['step_id']}-before"
        else:
            step_id = step["step_id"]
        return {"scene_id": scene["scene_id"], "step_id": step_id, "for_step": step["step_id"],
                "dart_set": scene.get("dart_set"),
                "split": scene["split"], "kind": kind,
                "prev_state_id": self._last.state_id if kind != "empty" and self._last else None,
                "darts_on_board": darts, "ausloeser": burst.ausloeser,
                "flags": list(dict.fromkeys(flags)), "change": change,
                "planned": step if kind in ("after", "removed") else None, **extra}

    # --- Nutzeraktionen ----------------------------------------------------------------------------

    def manual_capture(self, now: float | None = None) -> None:
        """Rückfall: nimmt ohne erkannte Änderung auf, verlangt aber drei frische Kameras."""
        if now is not None:
            self._now = now
        if self.phase in ("KAMERA_FEHLER", "PLAN_ENDE", "BESTAETIGUNG", "AUFNAHME", "SZENE_ENDE",
                          "STARTEN", "BOARD_ABWEICHUNG"):
            raise CaptureError(f"Manuelle Aufnahme in {self.phase} nicht möglich")
        missing = [c for c, cam in self._cams.items() if cam.reason]
        if missing:
            raise CaptureError(f"Kameras nicht frisch: {', '.join(missing)}")
        flags = [] if self._stable() else ["nicht_stabil"]
        if self.phase == "REFERENZ_STABILISIERT":
            kind = "empty" if self._scene_fresh else "before"
            if self._moved_since_last() is not None:
                raise CaptureError("Board weicht von der Vergleichsaufnahme ab")
        else:
            kind = "after" if self._step["action"] == "place" else "removed"
        self._event("manuelle_aufnahme", kind=kind)
        self._start_burst(kind, "manuell", flags)

    def accept_reference(self, payload: Mapping[str, Any]) -> None:
        """Nutzeraktion in `BOARD_ABWEICHUNG`: Das Livebild wird mit der genannten Belegung zur
        neuen Referenz. Darts, die laut Protokoll nicht stecken, lassen sich nicht ergänzen."""
        if self.phase != "BOARD_ABWEICHUNG":
            raise CaptureError(f"Keine Abweichung offen ({self.phase})")
        reason, darts = payload.get("reason"), payload.get("darts_on_board")
        if not isinstance(reason, str) or not reason.strip():
            raise ConfirmError("reason fehlt")
        if not isinstance(darts, list) or not all(type(d) is int for d in darts):
            raise ConfirmError("darts_on_board muss eine Liste von Dart-Nummern sein")
        if len(set(darts)) != len(darts):
            raise ConfirmError(f"darts_on_board {darts} enthält Doppelte")
        if self._scene_fresh and darts:
            # `empty` entsteht nie mit steckenden Darts: Die Meldung hebt die Sperre nicht auf.
            self._reported = darts
            self._notice = "Board ist nicht leer: Darts {} entfernen".format(
                ", ".join(map(str, darts)))
            self._event("darts_gemeldet", reason=reason.strip(), darts_on_board=darts,
                        step_id=self._step["step_id"])
            return
        if not set(darts) <= set(self._board):
            raise ConfirmError(f"darts_on_board {darts} passt nicht zu den Darts {self._board}")
        if not self._stable():
            raise CaptureError("Board noch nicht ruhig")
        basis = {c: self._cams[c].reduced.copy() for c in self.cameras}
        accepted = {"reason": reason.strip(), "darts_on_board": darts,
                    "darts_erwartet": list(self._board), "changed_px": self._deviation,
                    "basis": {c: {"sha256": hashlib.sha256(image.tobytes()).hexdigest(),
                                  "shape": list(image.shape)} for c, image in basis.items()}}
        self._event("referenz_akzeptiert", **accepted, step_id=self._step["step_id"])
        self._start_burst("empty" if self._scene_fresh else "before", ACCEPT_TRIGGER,
                          ["zustand_verschoben", BOARD_ACCEPTED])
        self._burst.accepted = accepted
        self._burst.basis = basis

    def retake(self) -> None:
        """Verwirft die unbestätigte Aufnahme (Ordner bleibt unter `verworfen/`)."""
        if self._pending is None:
            raise CaptureError("Keine unbestätigte Aufnahme vorhanden")
        state_id = self._pending["state_id"]
        prev = self._pending["prev_state_id"]
        self.store.discard(state_id, "retake")
        self._pending = None
        self._last = _Capture(prev, self._ref, None) if prev and self._ref is not None else None
        self._still_since = None
        if self.phase == "BESTAETIGUNG":
            self.phase = "BEREIT"

    def skip_step(self, reason: str) -> None:
        """Überspringt den aktuellen `place`-Schritt und davon abhängige Entnahmen."""
        step = self._step
        if not isinstance(reason, str) or not reason.strip():
            raise CaptureError("skip_step verlangt einen Grund")
        if step is None or self.phase in ("PLAN_ENDE", "SZENE_ENDE", "KAMERA_FEHLER", "STARTEN"):
            raise CaptureError(f"Überspringen in {self.phase} nicht möglich")
        if step["action"] != "place":
            remaining = [d for d in step["darts"] if d in self._board]
            if remaining:
                raise CaptureError(f"Darts {remaining} stecken noch; Entnahme nicht überspringbar")
        if self._pending is not None:
            self.retake()
        self._burst = None
        self._deviation = None
        self._ref = None  # Neue Referenz erzwingen: Ein stehen gebliebener Dart muss auffallen.
        self.store.skip([step["step_id"]], reason)
        self._step_index += 1
        self._skip_dependents(reason)
        self._skip_done_steps()
        self._after_step()

    def _skip_dependents(self, reason: str) -> None:
        """Entnahmen ohne steckenden Dart entfallen, ihr Schritt hat nichts mehr zu messen."""
        skipped = self.store.skipped
        board = set(self._board)
        dependents = []
        for later in self._scene["steps"][self._step_index:]:
            if later["step_id"] in skipped:
                continue
            if later["action"] == "place":
                board.add(later["dart"])
            elif not board & set(later["darts"]):
                dependents.append(later["step_id"])
            else:
                board -= set(later["darts"])
        if dependents:
            self.store.skip(dependents, reason)

    def _skip_done_steps(self) -> None:
        skipped = self.store.skipped
        while self._step is not None and self._step["step_id"] in skipped:
            self._step_index += 1

    def _after_step(self) -> None:
        if self._step is not None:
            self.phase = self._resting_phase()
            return
        if self._scene_index + 1 < len(self._scenes):
            self.phase = "SZENE_ENDE"
        else:
            self.phase = "PLAN_ENDE"
            self._event("plan_ende")

    def confirm(self, payload: Mapping[str, Any]) -> dict:
        if self.phase != "BESTAETIGUNG" or self._pending is None:
            raise ConfirmError(f"Keine Bestätigung möglich in {self.phase}")
        step = self._step
        if payload.get("step_id") != step["step_id"]:
            raise ConfirmError(f"Bestätigung für {payload.get('step_id')}, offen ist {step['step_id']}")
        outcome = payload.get("outcome")
        if outcome not in OUTCOMES:
            raise ConfirmError(f"Unbekanntes Ergebnis: {outcome!r}")
        flags: list[str] = []
        confirmed = {"outcome": outcome, "note": str(payload.get("note") or ""),
                     "annotator": self.annotator, "confirmed_at": format_utc(utc_now())}
        darts = None
        if step["action"] == "place":
            if step["dart"] in self._board and outcome != "nicht_platziert":
                raise ConfirmError(f"Dart {step['dart']} steckt laut bestätigter Belegung noch; "
                                   "Aufnahme wiederholen und tatsächliche Belegung korrigieren")
            self._check_place(payload, step, outcome, confirmed, flags)
            if outcome == "nicht_platziert":
                darts = list(self._board)
        elif outcome in ("unbestimmt", "nicht_platziert"):
            raise ConfirmError("Entnahme kann nur bestätigt oder korrigiert werden")
        else:
            if "leer_statt_teilentnahme" in self._pending["flags"] and "darts_on_board" not in payload:
                raise ConfirmError("darts_on_board ist bei leer_statt_teilentnahme Pflicht")
            if "darts_on_board" in payload:
                darts = payload["darts_on_board"]
                if (not isinstance(darts, list) or not all(type(d) is int for d in darts)
                        or len(set(darts)) != len(darts) or not set(darts) <= set(self._board)):
                    raise ConfirmError("darts_on_board muss eine eindeutige Teilmenge der steckenden Darts sein")
                if set(darts) != set(self._pending["darts_on_board"]):
                    flags.append("belegung_korrigiert")
                confirmed["darts_on_board"] = list(darts)
        previous_board = set(self._board)
        state = self.store.confirm(self._pending["state_id"], confirmed, flags, darts)
        self._confirmed[step["step_id"]] = confirmed
        self._board = list(state["darts_on_board"])
        if state.get("leer_technisch_bestaetigt") and not self._board:
            self._empty_basis, self._empty_basis_id = self._last.reduced, state["state_id"]
        self._removed.update(previous_board - set(self._board))
        self._removed.difference_update(self._board)
        self._pending = None
        self._ref = None
        self._notice = None
        self._step_index += 1
        if outcome == "nicht_platziert" or "belegung_korrigiert" in flags:
            self._skip_dependents("belegung_korrigiert" if "belegung_korrigiert" in flags
                                  else "dart_nicht_platziert")
        self._skip_done_steps()
        if self._step is None:
            self._after_step()
            return {"ok": True, "state_id": state["state_id"]}
        self._prepare_next()
        return {"ok": True, "state_id": state["state_id"]}

    def _prepare_next(self) -> None:
        """Die bestätigte Aufnahme ist die Referenz des nächsten Schritts, solange sie jung ist und
        das Board sich seither nicht verändert hat; sonst neue Referenz samt `before`-Burst."""
        last = self._last
        fresh = last is not None and last.at is not None \
            and self._now - last.at <= self.config.reuse_before_s
        moved = self._moved_since_last() is not None
        if fresh and not moved:
            self._ref = last.reduced
            self.phase = "BEREIT"
        else:
            if moved:
                self._notice = "Board wurde vor der Bestätigung verändert"
            self.phase = "REFERENZ_STABILISIERT"

    def _check_place(self, payload: Mapping[str, Any], step: dict, outcome: str,
                     confirmed: dict, flags: list[str]) -> None:
        field = payload.get("field")
        if field is None:
            if outcome in ("bestaetigt", "korrigiert"):
                raise ConfirmError("field muss ausdrücklich gesetzt werden")
        elif not isinstance(field, str) or field not in VALID_FIELDS:
            raise ConfirmError(f"Unbekanntes Feld: {field!r}")
        occlusion = payload.get("occlusion")
        if occlusion is None and outcome in ("bestaetigt", "korrigiert"):
            raise ConfirmError("occlusion fehlt")
        if occlusion is not None and occlusion not in OCCLUSIONS:
            raise ConfirmError(f"Unbekannte Verdeckung: {occlusion!r}")
        position = _check_position(payload.get("position"))
        if field and position["method"] != "keine":
            actual = segment_at(position["x_mm"], position["y_mm"])
            if actual != field:
                if not payload.get("accept_conflict"):
                    raise ConfirmError(f"Position liegt in {actual}, Feld ist {field}", conflict=True)
                flags.append("feld_position_widerspruch")
        if field and field != step["target"]["field"]:
            flags.append("feld_weicht_von_soll")
        if outcome == "nicht_platziert":
            flags.append("nicht_platziert")
        confirmed.update(field=field, position=position, occlusion=occlusion)

    # --- Abschluss und Zustand ---------------------------------------------------------------------

    def close(self, reason: str = "beendet") -> None:
        self._event("sitzung_ende", grund=reason, phase=self.phase)

    def state(self) -> dict[str, Any]:
        scene = self._scene
        step = self._step
        steps_total = sum(len(s["steps"]) for s in self._scenes)
        steps_before = sum(len(s["steps"]) for s in self._scenes[:self._scene_index])
        pending = self._pending
        repeats = self._burst_repeats.get(step["step_id"], 0) if step is not None else 0
        return {
            "schema": 1, "dataset_id": self.dataset_id, "plan_id": self.plan.plan_id,
            "split": scene["split"], "phase": self.phase, "phase_text": self._phase_text(step),
            "scene": {"scene_id": scene["scene_id"], "index": self._scene_index + 1,
                      "dart_set": scene.get("dart_set"),
                      "dart_set_changed": self._scene_index > 0 and scene.get("dart_set")
                      != self._scenes[self._scene_index - 1].get("dart_set"),
                      "count": len(self._scenes), "tags": scene.get("tags", [])},
            "step": None if step is None else {
                **step, "index": steps_before + self._step_index + 1, "count": steps_total},
            "darts": self._dart_list(scene, step),
            "cameras": {c: {"status": cam.status, "fps": cam.fps, "identity": cam.identity,
                            "motion": cam.motion, "changed_px": cam.changed_px,
                            "reason": cam.reason} for c, cam in self._cams.items()},
            "capture": {"state_id": pending["state_id"] if pending else None,
                        "darts_on_board": list(pending["darts_on_board"]) if pending else [],
                        "darts_before": list(self._board),
                        "leer_vergleich": pending.get("leer_vergleich") if pending else None,
                        "flags": pending["flags"] if pending
                        else ["burst_inkonsistent"] if repeats else [],
                        "ausloeser": pending["ausloeser"] if pending else None,
                        "change": pending["change"] if pending else {}},
            "progress": {"placed": sum(1 for s in self._all_place_steps()
                                       if s["step_id"] in self._confirmed),
                         "planned": len(self._all_place_steps())},
            "error": self._error,
            "notice": f"Bild nicht ruhig, Aufnahme wiederholt, {repeats}-mal" if repeats
            else self._notice,
            "deviation": None if self._deviation is None else {
                "changed_px": self._deviation, "min_change_px": self.config.min_change_px,
                "darts_on_board": list(self._reported or self._board)},
        }

    @property
    def pending_state_id(self) -> str | None:
        return None if self._pending is None else self._pending["state_id"]

    def _all_place_steps(self) -> list[dict]:
        return [s for scene in self._scenes for s in scene["steps"] if s["action"] == "place"]

    def _phase_text(self, step: dict | None) -> str:
        if self.phase == "KAMERA_FEHLER" and self._error:
            return f"{PHASE_TEXT[self.phase]}: {self._error}"
        if self.phase == "BOARD_ABWEICHUNG" and self._scene_fresh:
            return "Board ist nicht leer: Darts entfernen; ist es leer, die Abweichung bestätigen"
        if self.phase == "BEREIT" and step is not None:
            if step["action"] == "place":
                return f"Bitte Dart {step['dart']} stecken"
            return "Bitte Darts {} entnehmen".format(", ".join(map(str, step["darts"])))
        return PHASE_TEXT[self.phase]

    def _dart_list(self, scene: dict, step: dict | None) -> list[dict]:
        pending_step = self._pending["for_step"] if self._pending else None
        result = []
        skipped = self.store.skipped
        latest = {}
        for i, planned in enumerate(scene["steps"]):
            if planned["action"] == "place" and (planned["dart"] not in latest or i <= self._step_index):
                latest[planned["dart"]] = planned
        for planned in latest.values():
            if planned["action"] != "place" or planned["step_id"] in skipped:
                continue
            dart = planned["dart"]
            if dart in self._removed and not (step and step["action"] == "place" and step["dart"] == dart):
                continue
            step_id = planned["step_id"]
            confirmed = self._confirmed.get(step_id)
            if confirmed is not None:
                status = "bestaetigt"
            elif step_id == pending_step:
                status = "gesteckt"
            elif step is not None and step_id == step["step_id"]:
                status = "naechster"
            else:
                status = "offen"
            result.append({"dart": dart, "planned": planned["target"], "confirmed": confirmed,
                           "status": status})
        return result


def _check_position(position: Any) -> dict[str, Any]:
    if position is None:
        position = {"x_mm": None, "y_mm": None, "method": "keine", "uncertainty_mm": None}
    if not isinstance(position, Mapping):
        raise ConfirmError("position muss ein Objekt sein")
    method = position.get("method")
    x, y, unc = position.get("x_mm"), position.get("y_mm"), position.get("uncertainty_mm")
    if method not in METHODS:
        raise ConfirmError(f"Unbekannte Methode: {method!r}")
    if method == "keine":
        if x is not None or y is not None or unc is not None:
            raise ConfirmError('method "keine" verlangt x_mm, y_mm und uncertainty_mm = null')
        return {"x_mm": None, "y_mm": None, "method": method, "uncertainty_mm": None}
    for value, name in ((x, "x_mm"), (y, "y_mm"), (unc, "uncertainty_mm")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ConfirmError(f"{name} fehlt oder ist keine Zahl")
    if unc <= 0:
        raise ConfirmError("uncertainty_mm muss größer als 0 sein")
    if method in ("klick_grafik", "sicht_soll") and unc < MIN_UNCERTAINTY_GRAPHIC_MM:
        raise ConfirmError(f"uncertainty_mm muss bei {method} mindestens "
                           f"{MIN_UNCERTAINTY_GRAPHIC_MM:g} mm sein")
    return {"x_mm": float(x), "y_mm": float(y), "method": method, "uncertainty_mm": float(unc)}


def config_dict(config: CaptureConfig) -> dict[str, Any]:
    return asdict(config)
