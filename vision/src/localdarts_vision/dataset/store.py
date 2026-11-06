"""Ablage eines Datensatzes (Format `localdarts.dataset/1`).

Reihenfolge der Sicherheit: Burst in einen Tempordner, jedes PNG zurücklesen und gegen die
Quelle prüfen, Ordner umbenennen, dann erst Ereignis `state_published`. Ein Ordner ohne Ereignis
gilt beim Fortsetzen als nicht veröffentlicht und wandert nach `verworfen/`.
`events.jsonl` ist eine Hash-Kette: Jede Zeile trägt den sha256 der Vorzeile.

Bestätigung: Erst `bestaetigung_vorgemerkt` mit dem Hash der neuen Datei, dann `os.replace`, dann
`confirmed`. Nur eine so vorgemerkte Datei eines noch unbestätigten Zustands darf beim Fortsetzen
nachgetragen werden; jede andere Hash-Abweichung bricht ab und legitimiert nie einen neuen Hash.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..cli import find_git_root
from ..recording.format import decode_png, detect_git_commit, encode_png, format_utc, utc_now
from .plan import Plan

DATASET_SCHEMA = "localdarts.dataset/1"
DATASET_FILE = "dataset.json"
PLAN_FILE = "plan.json"
EVENTS_FILE = "events.jsonl"
CORRECTIONS_FILE = "korrekturen.jsonl"
DART_SETS = {"1": "Standard", "2": "kürzer"}
STATE_FILE = "state.json"
STATES = "states"
STATES_HOLDOUT = "states_holdout"
DISCARDED = "verworfen"
STAGING = ".tmp"
HOLDOUT_LOG = "holdout_access.log"
DATASET_WARNING = ("Hand platzierte Darts, keine geworfenen. Ersetzt keine Prüfung mit echten "
                   "Würfen (Einschlagdynamik, Bewegungsunschärfe, Ereignisauslösung).")
PNG_COMPRESSION = 1
ESTIMATED_IMAGE_BYTES = int(1.5 * 1024 * 1024)
FREE_SPACE_FACTOR = 1.5
CALIBRATION_FILES = ("board.json", "baseline.json", "fit-report.json", "overlay.png")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_RENAME_RETRIES = 5


class StoreError(RuntimeError):
    """Ablage verweigert oder inkonsistent."""


class HoldoutLocked(StoreError):
    """Zugriff auf zurückgehaltene Testdaten ohne ausdrückliche Freigabe."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def resolve_root(root: str | Path) -> Path:
    """Datenstamm absolut; nie im Git-Repository (dieselbe Prüfung wie `record`)."""
    resolved = Path(root).expanduser().absolute()
    git_root = find_git_root(resolved)
    if git_root is not None:
        raise StoreError(f"Datenstamm {resolved} liegt im Git-Repository {git_root}. "
                         "Bitte ein Verzeichnis außerhalb wählen.")
    return resolved


def dataset_path(root: str | Path, dataset_id: str) -> Path:
    if not _ID_RE.match(dataset_id):
        raise StoreError(f"Ungültige dataset_id: {dataset_id!r}")
    return resolve_root(root) / "datasets" / dataset_id


def estimate_images(plan: Plan, burst: int, cameras: int = 3) -> int:
    """Obergrenze: je Schritt ein Burst und ein `before`-Burst, je Szene ein Leerbild."""
    steps = sum(len(scene["steps"]) for scene in plan.scenes)
    return (2 * steps + len(plan.scenes)) * burst * cameras


def ensure_free_space(root: Path, plan: Plan, burst: int, cameras: int = 3) -> int:
    """Verlangt das 1,5-Fache von `Bilder × 1,5 MB`; Rückgabe: freie Bytes."""
    probe = Path(root)
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    needed = int(estimate_images(plan, burst, cameras) * ESTIMATED_IMAGE_BYTES * FREE_SPACE_FACTOR)
    if free < needed:
        raise StoreError(f"Zu wenig Speicher unter {probe}: frei {free / 1e9:.1f} GB, "
                         f"nötig {needed / 1e9:.1f} GB")
    return free


def _write_fsync(path: Path, data: bytes) -> None:
    with open(path, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def _json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _replace_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    _write_fsync(tmp, data)
    os.replace(tmp, path)


def _dump_json(path: Path, obj: Any) -> str:
    """Schreibt JSON dauerhaft (Temp + `os.replace`) und gibt den sha256 der Datei zurück."""
    data = _json_bytes(obj)
    _replace_bytes(path, data)
    return sha256_bytes(data)


def _rename(source: Path, target: Path) -> None:
    # Unter Windows können Virenscanner frisch geschriebene Ordner kurz sperren.
    for attempt in range(_RENAME_RETRIES):
        try:
            os.rename(source, target)
            return
        except PermissionError:
            if attempt == _RENAME_RETRIES - 1:
                raise
            time.sleep(0.1 * (attempt + 1))


def frame_stats(image: np.ndarray) -> dict[str, float]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return {"mean": float(gray.mean()),
            "saturated_fraction": float(np.count_nonzero(gray >= 250)) / gray.size,
            "sharpness": float(cv2.Laplacian(gray, cv2.CV_64F).var())}


def _store_frame(folder: Path, name: str, image: np.ndarray, t: float) -> dict[str, Any]:
    """Schreibt ein Originalbild verlustfrei und liest es vor der Veröffentlichung zurück."""
    data = encode_png(image, PNG_COMPRESSION)
    path = folder / name
    _write_fsync(path, data)
    back = path.read_bytes()
    digest = sha256_bytes(data)
    if sha256_bytes(back) != digest:
        raise StoreError(f"{name}: Rücklesen ergab andere Bytes")
    decoded = decode_png(back)
    if decoded is None or not np.array_equal(decoded, image):
        raise StoreError(f"{name}: Rücklesen ergab ein anderes Bild")
    return {"file": name, "sha256": digest, "t": t, **frame_stats(image)}


def check_chain(data: bytes) -> tuple[list[dict], list[str]]:
    """Prüft `seq` und Vorzeilen-Hash; Rückgabe: Ereignisse und Problembeschreibungen."""
    events: list[dict] = []
    problems: list[str] = []
    prev: str | None = None
    expected = 1
    for number, line in enumerate(data.splitlines(), start=1):
        try:
            event = json.loads(line)
        except ValueError:
            problems.append(f"Zeile {number}: kein JSON")
            prev = sha256_bytes(line)
            expected += 1
            continue
        if not isinstance(event, dict):
            problems.append(f"Zeile {number}: JSON-Objekt erwartet")
            prev = sha256_bytes(line)
            expected += 1
            continue
        if event.get("seq") != expected:
            problems.append(f"Zeile {number}: seq {event.get('seq')}, erwartet {expected}")
        if event.get("prev_sha256") != prev:
            problems.append(f"Zeile {number}: Hash der Vorzeile stimmt nicht")
        events.append(event)
        prev = sha256_bytes(line)
        expected += 1
    return events, problems


class EventLog:
    """Append-only mit Hash-Kette; jede Zeile wird sofort auf die Platte geschrieben."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.seq = 0
        self.prev: str | None = None

    def load(self) -> list[dict]:
        """Liest und prüft die Kette. Eine bei einem Absturz zerrissene letzte Zeile wird
        abgeschnitten; ihr Rest bleibt in einer Nebendatei erhalten."""
        data = self.path.read_bytes()
        cut = data.rfind(b"\n") + 1
        if cut < len(data):
            torn = self.path.with_name(f"{self.path.name}.abgeschnitten.{int(time.time())}")
            torn.write_bytes(data[cut:])
            with open(self.path, "r+b") as fh:
                fh.truncate(cut)
                fh.flush()
                os.fsync(fh.fileno())
            data = data[:cut]
        events, problems = check_chain(data)
        if problems:
            raise StoreError(f"{self.path}: Ereigniskette beschädigt: {problems[0]}")
        lines = data.splitlines()
        self.seq = len(lines)
        self.prev = sha256_bytes(lines[-1]) if lines else None
        return events

    def append(self, event: str, **fields: Any) -> dict:
        record = {"seq": self.seq + 1, "t": format_utc(utc_now()), "t_mono": time.monotonic(),
                  "event": event, "prev_sha256": self.prev, **fields}
        line = json.dumps(record, ensure_ascii=False, allow_nan=False).encode("utf-8")
        with open(self.path, "ab") as fh:
            fh.write(line + b"\n")
            fh.flush()
            os.fsync(fh.fileno())
        self.seq += 1
        self.prev = sha256_bytes(line)
        return record


def check_mode(root: str | Path, dataset_id: str, simulate: bool) -> None:
    """Reale und synthetische Aufnahmen dürfen sich nie in einem Datensatz mischen."""
    file = dataset_path(root, dataset_id) / DATASET_FILE
    if not file.is_file():
        return  # `DatasetStore.resume` meldet den fehlenden Datensatz
    stored = json.loads(file.read_text(encoding="utf-8")).get("simuliert")
    if stored is not simulate:
        wanted = "synthetisch" if simulate else "real"
        have = {True: "synthetisch", False: "real"}.get(stored, "unbekannt")
        raise StoreError(f"Datensatzmodus {have} passt nicht zur Quelle {wanted}, Abbruch.")


class DatasetStore:
    def __init__(self, path: Path, plan: Plan) -> None:
        self.path = path
        self.plan = plan
        self.dataset_id = path.name
        self.log = EventLog(path / EVENTS_FILE)
        self._states: dict[str, dict] = {}  # state_id -> Inhalt von state.json, in Reihenfolge
        self._skipped: dict[str, str] = {}
        self._next = 1
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="localdarts-png")

    # --- Anlegen und Fortsetzen -------------------------------------------------------------------

    @classmethod
    def create(cls, root: str | Path, dataset_id: str, plan: Plan,
               meta: Mapping[str, Any]) -> DatasetStore:
        path = dataset_path(root, dataset_id)
        if path.exists():
            raise StoreError(f"Datensatz existiert bereits: {path}. Fortsetzen mit --resume.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.mkdir()
        for sub in (STATES, STATES_HOLDOUT, DISCARDED, STAGING, "calibration"):
            (path / sub).mkdir()
        (path / PLAN_FILE).write_bytes(plan.data)
        document = {"schema": DATASET_SCHEMA, "art": "hand_platziert", "warnung": DATASET_WARNING,
                    "dataset_id": dataset_id, "plan_id": plan.plan_id, "plan_sha256": plan.sha256,
                    "created_at": format_utc(utc_now()), "git": detect_git_commit(),
                    "config": None, "cameras": None, "light": None, "calibration": None, **meta,
                    "dart_sets": DART_SETS}
        _dump_json(path / DATASET_FILE, document)
        store = cls(path, plan)
        store.log.path.touch()
        store.log.append("dataset_created", plan_sha256=plan.sha256)
        return store

    @classmethod
    def resume(cls, root: str | Path, dataset_id: str, plan: Plan,
               calibration: Mapping[str, Any] | None = None) -> DatasetStore:
        path = dataset_path(root, dataset_id)
        if not (path / DATASET_FILE).is_file():
            raise StoreError(f"Datensatz nicht gefunden: {path}")
        document = json.loads((path / DATASET_FILE).read_text(encoding="utf-8"))
        if document.get("plan_sha256") != plan.sha256 or sha256_file(path / PLAN_FILE) != plan.sha256:
            raise StoreError("Plan-Hash weicht vom Datensatz ab, Abbruch.")
        if _calibration_hashes(document.get("calibration")) != _calibration_hashes(calibration):
            if calibration is not None or document.get("calibration"):
                raise StoreError("Kalibrierung weicht vom Datensatz ab, Abbruch.")
        store = cls(path, plan)
        store._restore()
        return store

    def _restore(self) -> None:
        known: dict[str, str] = {}
        confirmed: set[str] = set()
        intents: dict[str, str] = {}
        for event in self.log.load():
            name = event["event"]
            if name == "state_published":
                known[event["state_id"]] = event["state_sha256"]
            elif name == "bestaetigung_vorgemerkt":
                intents[event["state_id"]] = event["state_sha256"]
            elif name == "confirmed":
                known[event["state_id"]] = event["state_sha256"]
                confirmed.add(event["state_id"])
                intents.pop(event["state_id"], None)
            elif name == "verworfen":
                known.pop(event["state_id"], None)
                intents.pop(event["state_id"], None)
            elif name == "step_skipped":
                self._skipped.update(dict.fromkeys(event["steps"], event.get("reason", "")))
        # Erst alles prüfen, dann ändern: Ein Abbruch hinterlässt den Datensatz unverändert.
        interrupted = [state_id for state_id in known
                       if self._interrupted_discard(state_id, known, confirmed)]
        repaired: list[str] = []
        for state_id, expected in known.items():
            if state_id in interrupted:
                continue
            file = self._folder(state_id) / STATE_FILE
            if not file.is_file():
                raise StoreError(f"Veröffentlichter Zustand fehlt: {state_id}")
            digest = sha256_file(file)
            if digest != expected:
                if state_id in confirmed or intents.get(state_id) != digest:
                    raise StoreError(f"state.json weicht vom Ereignis ab: {state_id}")
                repaired.append(state_id)  # Absturz zwischen `os.replace` und Ereignis
        shutil.rmtree(self.path / STAGING, ignore_errors=True)
        (self.path / STAGING).mkdir(exist_ok=True)
        for state_id in interrupted:
            del known[state_id]
            self.log.append("verworfen", state_id=state_id, grund="retake", nachgetragen=True)
        numbers = [0]
        for sub in (STATES, STATES_HOLDOUT, DISCARDED):
            for folder in sorted((self.path / sub).iterdir()):
                if folder.name[:4].isdigit():
                    numbers.append(int(folder.name[:4]))
                if sub != DISCARDED and folder.name not in known:
                    _rename(folder, self.path / DISCARDED / folder.name)
                    self.log.append("verworfen", state_id=folder.name, grund="ohne_ereignis")
        self._next = max(numbers) + 1
        for state_id in known:
            state = json.loads((self._folder(state_id) / STATE_FILE).read_text(encoding="utf-8"))
            if state_id in repaired:
                self.log.append("confirmed", state_id=state_id, state_sha256=intents[state_id],
                                step_id=state["step_id"], nachgetragen=True)
            self._states[state_id] = state
        self.log.append("sitzung_fortgesetzt", states=len(self._states))

    def _interrupted_discard(self, state_id: str, known: Mapping[str, str],
                             confirmed: set[str]) -> bool:
        """Absturz in `discard`: Ordner schon unter `verworfen/`, Inhalt exakt wie veröffentlicht."""
        moved = self.path / DISCARDED / state_id / STATE_FILE
        return (state_id not in confirmed and not (self._folder(state_id) / STATE_FILE).is_file()
                and moved.is_file() and sha256_file(moved) == known[state_id])

    # --- Metadaten --------------------------------------------------------------------------------

    def update_meta(self, **fields: Any) -> None:
        document = json.loads((self.path / DATASET_FILE).read_text(encoding="utf-8"))
        document.update(fields)
        _dump_json(self.path / DATASET_FILE, document)

    def event(self, name: str, **fields: Any) -> None:
        self.log.append(name, **fields)

    def close(self) -> None:
        self._pool.shutdown(wait=True)

    # --- Zustände ---------------------------------------------------------------------------------

    def _folder(self, state_id: str) -> Path:
        for sub in (STATES, STATES_HOLDOUT):
            folder = self.path / sub / state_id
            if folder.is_dir():
                return folder
        return self.path / STATES / state_id

    def state_folder(self, state_id: str) -> Path:
        return self._folder(state_id)

    @property
    def states(self) -> list[dict]:
        return list(self._states.values())

    @property
    def skipped(self) -> dict[str, str]:
        return dict(self._skipped)

    def publish(self, record: Mapping[str, Any],
                bursts: Mapping[str, Sequence[tuple[np.ndarray, float]]],
                devices: Mapping[str, Any] | None = None) -> dict:
        """Veröffentlicht einen vollständigen Burst oder nichts."""
        step_id = record["step_id"]
        state_id = f"{self._next:04d}_{step_id}"
        parent = STATES_HOLDOUT if record.get("split") == "holdout" else STATES
        staging = self.path / STAGING / state_id
        staging.mkdir(parents=True)
        futures: dict[str, list[Future]] = {
            camera: [self._pool.submit(_store_frame, staging, f"{camera}_{i}.png", image, t)
                     for i, (image, t) in enumerate(frames)]
            for camera, frames in bursts.items()}
        wait([future for items in futures.values() for future in items])
        try:
            cameras = {camera: {"device": (devices or {}).get(camera),
                                "frames": [future.result() for future in items]}
                       for camera, items in futures.items()}
            state = {"state_id": state_id, **record, "cameras": cameras,
                     "captured_at": format_utc(utc_now()), "confirmed": None}
            digest = _dump_json(staging / STATE_FILE, state)
            _rename(staging, self.path / parent / state_id)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        self._next += 1
        self._states[state_id] = state
        self.log.append("state_published", state_id=state_id, state_sha256=digest, step_id=step_id,
                        kind=record["kind"])
        return state

    def confirm(self, state_id: str, confirmed: Mapping[str, Any],
                flags: Sequence[str] = (), darts_on_board: Sequence[int] | None = None) -> dict:
        state = dict(self._states[state_id])
        state["confirmed"] = dict(confirmed)
        state["flags"] = list(dict.fromkeys([*state["flags"], *flags]))
        if darts_on_board is not None:
            state["darts_on_board"] = list(darts_on_board)
        data = _json_bytes(state)
        digest = sha256_bytes(data)
        self.log.append("bestaetigung_vorgemerkt", state_id=state_id, state_sha256=digest)
        _replace_bytes(self._folder(state_id) / STATE_FILE, data)
        self._states[state_id] = state
        self.log.append("confirmed", state_id=state_id, state_sha256=digest,
                        step_id=state["step_id"], outcome=confirmed.get("outcome"))
        return state

    def discard(self, state_id: str, reason: str) -> None:
        state = self._states[state_id]
        _rename(self._folder(state_id), self.path / DISCARDED / state_id)
        del self._states[state_id]
        self.log.append("verworfen", state_id=state_id, step_id=state["step_id"], grund=reason)

    def skip(self, steps: Sequence[str], reason: str) -> None:
        self._skipped.update(dict.fromkeys(steps, reason))
        self.log.append("step_skipped", steps=list(steps), reason=reason)

    def read_frames(self, state_id: str, camera: str) -> list[np.ndarray]:
        """Originalbilder eines Zustands in Burst-Reihenfolge."""
        folder = self._folder(state_id)
        images = []
        for frame in self._states[state_id]["cameras"][camera]["frames"]:
            image = decode_png((folder / frame["file"]).read_bytes())
            if image is None:
                raise StoreError(f"{state_id}: {frame['file']} nicht lesbar")
            images.append(image)
        return images

    def install_calibration(self, source: Path, cameras: Sequence[str]) -> dict[str, dict]:
        """Kopiert die Kalibrierung und liefert die Einträge für `dataset.json`."""
        result = {}
        for camera in cameras:
            target = self.path / "calibration" / camera
            target.mkdir(parents=True, exist_ok=True)
            for name in CALIBRATION_FILES:
                if (source / camera / name).is_file():
                    shutil.copy2(source / camera / name, target / name)
            result[camera] = describe_calibration(source / camera)
        return result


def describe_calibration(folder: Path) -> dict[str, Any]:
    board = folder / "board.json"
    data = json.loads(board.read_text(encoding="utf-8"))
    report = folder / "fit-report.json"
    cv_rms = None
    if report.is_file():
        cv = json.loads(report.read_text(encoding="utf-8")).get("cross_validation") or {}
        cv_rms = cv.get("rms_mm")
    return {"path": str(folder), "sha256": sha256_file(board),
            "model": (data.get("projection") or {}).get("model", "homography"), "cv_rms_mm": cv_rms}


def _calibration_hashes(calibration: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not calibration:
        return None
    return {camera: entry.get("sha256") for camera, entry in calibration.items()}


class DatasetView:
    """Lesezugriff für Auswertungen. Holdout nur ausdrücklich, jede Öffnung wird protokolliert."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.meta = json.loads((self.path / DATASET_FILE).read_text(encoding="utf-8"))
        self.plan = json.loads((self.path / PLAN_FILE).read_text(encoding="utf-8"))
        self.split_of = {scene["scene_id"]: scene["split"] for scene in self.plan["scenes"]}

    def states(self, split: str = "dev", allow_holdout: bool = False) -> list[dict]:
        corrections = read_corrections(self.path)
        scenes = {s["scene_id"]: s for s in self.plan["scenes"]}
        if split == "holdout":
            if not allow_holdout:
                raise HoldoutLocked("Holdout gesperrt; nur mit allow_holdout=True")
            with open(self.path / HOLDOUT_LOG, "a", encoding="utf-8") as fh:
                fh.write(f"{format_utc(utc_now())}\tgeöffnet\n")
        folder = self.path / (STATES_HOLDOUT if split == "holdout" else STATES)
        result = []
        for state_dir in sorted(p for p in folder.iterdir() if p.is_dir()):
            file = state_dir / STATE_FILE
            if file.is_file():
                state = json.loads(file.read_text(encoding="utf-8"))
                if self.split_of.get(state["scene_id"]) == split:
                    state["dir"] = str(state_dir)
                    own = [c for c in corrections if c.get("state_id") == state["state_id"]]
                    scene_set = [c for c in corrections if c.get("scene_id") == state["scene_id"]]
                    latest = {key: c for c in own for key in
                              ("darts_on_board", "dart_set", "occlusion") if key in c}
                    occupancy = latest.get("darts_on_board")
                    state["effective_darts_on_board"] = list(
                        occupancy["darts_on_board"] if occupancy else state["darts_on_board"])
                    state["effective_dart_set"] = (
                        scene_set[-1]["dart_set"] if scene_set else
                        latest["dart_set"]["dart_set"] if "dart_set" in latest else
                        state.get("dart_set") or scenes[state["scene_id"]].get("dart_set") or 1)
                    confirmed = state.get("confirmed") or {}
                    if "occlusion" in latest:
                        value, source = latest["occlusion"]["occlusion"], "korrektur"
                    elif (confirmed.get("occlusion_explicit") is True
                          and confirmed.get("occlusion") in ("keine", "teilweise", "stark")):
                        value, source = confirmed["occlusion"], "nutzer"
                    else:
                        value = "erwartet" if (state.get("planned") or {}).get(
                            "occlusion_expected") is True else "unbekannt"
                        source = "plan"
                    state["effective_occlusion"] = {"value": value, "source": source}
                    state["korrigiert"] = bool(own or scene_set)
                    if own or scene_set:
                        state["korrektur"] = occupancy or (own + scene_set)[-1]
                    result.append(state)
        return result


def open_dataset(path: str | Path) -> DatasetView:
    return DatasetView(Path(path))


def _check_correction(record: Mapping[str, Any]) -> None:
    targets = [key for key in ("state_id", "scene_id") if key in record]
    if len(targets) != 1:
        raise StoreError("Korrektur: genau state_id oder scene_id erforderlich")
    kinds = {key for key in ("darts_on_board", "dart_set", "occlusion") if key in record}
    if not kinds:
        raise StoreError("Korrektur: mindestens eine Korrekturart erforderlich")
    if "scene_id" in record and kinds != {"dart_set"}:
        raise StoreError("Korrektur: Szene erlaubt nur dart_set")
    if "darts_on_board" in kinds:
        darts = record["darts_on_board"]
        if (not isinstance(darts, list) or not all(type(d) is int and d in (1, 2, 3) for d in darts)
                or len(set(darts)) != len(darts)):
            raise StoreError("Korrektur: darts_on_board muss eindeutige Dartnummern 1 bis 3 enthalten")
    if "dart_set" in kinds and (type(record["dart_set"]) is not int or record["dart_set"] not in (1, 2)):
        raise StoreError("Korrektur: unbekanntes dart_set")
    if "occlusion" in kinds and record["occlusion"] not in ("keine", "teilweise", "stark"):
        raise StoreError("Korrektur: unbekannte Verdeckung")
    for name in (*targets, "reason", "by"):
        if not isinstance(record.get(name), str) or not record[name].strip():
            raise StoreError(f"Korrektur: {name} fehlt")


def read_corrections(path: str | Path) -> list[dict]:
    file = Path(path) / CORRECTIONS_FILE
    if not file.exists():
        return []
    data = file.read_bytes()
    records, problems = check_chain(data)
    if data and not data.endswith(b"\n"):
        problems.append("unvollständige letzte Zeile")
    if problems:
        raise StoreError(f"{CORRECTIONS_FILE}: {problems[0]}")
    for record in records:
        _check_correction(record)
    return records


def correct_dataset(path: str | Path, state_id: str | None = None,
                    darts_on_board: list[int] | None = None, reason: str = "", by: str = "",
                    *, scene_id: str | None = None, dart_set: int | None = None,
                    occlusion: str | None = None) -> dict:
    """Nur den Korrekturstrom ergänzen; Originalzustände und Ereignisse bleiben unverändert."""
    ds = Path(path)
    if not (ds / DATASET_FILE).is_file():
        raise StoreError(f"Datensatz nicht gefunden: {ds}")
    record = {key: value for key, value in {
        "state_id": state_id, "scene_id": scene_id, "darts_on_board": darts_on_board,
        "dart_set": dart_set, "occlusion": occlusion, "reason": reason, "by": by
    }.items() if value is not None}
    _check_correction(record)
    known = {p.parent.name for sub in (STATES, STATES_HOLDOUT)
             for p in (ds / sub).glob(f"*/{STATE_FILE}")}
    if state_id is not None and state_id not in known:
        raise StoreError(f"Korrektur: unbekannte state_id {state_id}")
    if scene_id is not None:
        plan = json.loads((ds / PLAN_FILE).read_text(encoding="utf-8"))
        if scene_id not in {s["scene_id"] for s in plan["scenes"]}:
            raise StoreError(f"Korrektur: unbekannte scene_id {scene_id}")
    read_corrections(ds)  # Nie eine beschädigte oder zerrissene Kette reparieren/überschreiben.
    log = EventLog(ds / CORRECTIONS_FILE)
    if log.path.exists():
        data = log.path.read_bytes()
        lines = data.splitlines()
        log.seq = len(lines)
        log.prev = sha256_bytes(lines[-1]) if lines else None
    return log.append("korrektur", **record)
