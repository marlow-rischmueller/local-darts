"""Geführte HW1-Aufnahme und lesende Zusammenfassung der Sitzungsdaten."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import sys
import tempfile
import threading
import time
from collections import Counter, deque
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from localdarts_vision.calibration import CalibrationError, load_calibrations  # noqa: E402
from localdarts_vision.cameras.health import FrameHealth, FrameStatus, Observation  # noqa: E402
from localdarts_vision.cameras.identity import IdentityStatus, identify, load_references  # noqa: E402
from localdarts_vision.cameras.rig import CameraRig, open_dshow  # noqa: E402
from localdarts_vision.cli import ConfigError, find_git_root, resolve_data_dir  # noqa: E402
from localdarts_vision.detection.object_veto import evaluate_object_veto, prepare_contexts  # noqa: E402
from localdarts_vision.live import DEFAULT_DEVICES  # noqa: E402
from localdarts_vision.recording.format import (  # noqa: E402
    RecordingError, decode_png, detect_git_commit, detect_git_commit_files, encode_png, format_utc, utc_now,
    write_bytes_atomic, write_json_atomic,
)
from localdarts_vision.recording.recorder import new_session_id  # noqa: E402

CAMERAS = ("S15", "S16", "S20")
FRAME_SHAPE = (720, 1280, 3)
FPS = 5
PNG_COMPRESSION = 1
MAX_BYTES = 8_000_000_000
BLOCK_RESERVE = 4096  # je PNG für Dateisystem und Index
METADATA_RESERVE = 16 * 1024 * 1024
START_TIMEOUT_S = 35
CALIBRATION_NAME = "2026-11-06_abend"
VERSION = "1.1"
WRITERS = 2
QUEUE_SIZE = 50
DRAIN_TIMEOUT_S = 15
BENCH_SETS = 40
BENCH_TARGET = 6.0  # 20 % Durchsatzreserve gegenüber der Aufnahmerate


class SessionError(Exception):
    pass


class DrainTimeout(SessionError):
    pass


@dataclass(frozen=True)
class Step:
    number: int
    prompt: str
    duration_s: int
    board: str
    zone: str
    licht: str

    @property
    def id(self):
        return f"A{self.number}"

    @property
    def labels(self):
        return dict(board=self.board, zone=self.zone, licht=self.licht)


STEPS = (
    Step(1, "Board leer, normales Raum- und Board-Licht. Niemand steht davor.", 60, "leer", "–", "normal"),
    Step(2, "Board leer. Während der Aufnahme zweimal langsam davor vorbeigehen (Schatten).",
         30, "bewegung", "–", "normal"),
    Step(3, "Während der Aufnahme die Hand flach aufs Board halten, nach 5 s wegnehmen und wiederholen.",
         30, "hand", "board", "normal"),
    Step(4, "1 Dart: Mitte des grünen Bull-Rings (25), z. B. oberhalb des roten Bullseye.", 20, "belegt", "board", "normal"),
    Step(5, "Dart aus A4 bleibt. 2. Dart: Mitte des Feldes Triple 20 (T20, oben).",
         20, "belegt", "board", "normal"),
    Step(6, "Darts aus A4 und A5 bleiben. 3. Dart: außerhalb des Doppelrings im Zahlenring, in die Ziffer 3 (unten).",
         20, "belegt", "randband", "normal"),
    Step(7, "Darts aus Bull und T20 ziehen. Nur der Dart in der Ziffer 3 (Zahlenring) bleibt stecken.",
         20, "belegt", "randband", "normal"),
    Step(8, "Dart aus der Ziffer 3 ziehen. 1 Dart ganz außen: im Surround bzw. außerhalb der Ziffern, links neben der 11.",
         20, "belegt", "aussen", "normal"),
    Step(9, "Alle Darts ziehen. Board leer, Licht normal.", 30, "leer", "–", "normal"),
    Step(10, "Board leer. Raumlicht aus, Board-Licht an.", 30, "leer", "–", "raum_aus"),
    Step(11, "Board leer. Raumlicht an, Board-Licht aus oder auf andere Einstellung schalten.",
         30, "leer", "–", "board_aus"),
    Step(12, "Board leer. Raumlicht an lassen. Board-Licht zu Beginn aus, dann bei jeder Ansage alle 5 s umschalten.",
         30, "leer", "–", "wechsel"),
    Step(13, "Beide Lichter an. 1 Dart: Mitte des Feldes Doppel 16 (D16, links unten). Bei der Ansage das Raumlicht ausschalten.",
         30, "belegt", "board", "wechsel"),
    Step(14, "Dart ziehen. Board leer, Raum- und Board-Licht wieder normal.", 30, "leer", "–", "normal"),
)


def announce(step):
    print(f"\n=== Schritt {step.number}/{len(STEPS)} ({step.id}) | {step.duration_s} s ===")
    print(step.prompt)
    if step.board == "belegt":
        print("Darts von Hand stecken (nicht werfen).")
    print("Zuerst den Zustand herstellen – dafür gibt es keine Zeitbegrenzung. Erst dann Enter: "
          "die Aufnahme läuft danach automatisch, die Restzeit wird angezeigt.")


class AcquisitionHealth(FrameHealth):
    """Rig-Zeitstempel pro erfolgreichem read, auch bei Dunkelheit oder identischen Bildern.

    CameraRig serialisiert diese Aufrufe mit seinem Lock. Die Eindeutigkeit der
    optischen Zuordnung wird beim Start mit der unveränderten Live-Identifikation geprüft.
    """

    def __init__(self):
        self.received = None
        self.state = FrameStatus.NICHT_FRISCH

    def observe_detailed(self, frame):
        if frame is None or frame.shape != FRAME_SHAPE or frame.dtype != np.uint8:
            self.state = FrameStatus.AUSGEFALLEN if frame is None else FrameStatus.BESCHAEDIGT
            return Observation(self.state, False, None, True)
        self.received = time.monotonic()
        self.state = FrameStatus.FRISCH
        return Observation(self.state, True, self.received, False)

    def observe(self, frame):
        return self.observe_detailed(frame).status

    def status(self):
        if self.state is FrameStatus.FRISCH and time.monotonic() - self.received > 0.5:
            return FrameStatus.NICHT_FRISCH
        return self.state

    def snapshot(self):
        return {"status": self.status().value}


def make_rig():
    return CameraRig(DEFAULT_DEVICES, open_dshow, health_factory=AcquisitionHealth)


def load_inputs(directory):
    calibrations = load_calibrations(directory)
    references = load_references(directory)
    if set(calibrations) != set(CAMERAS) or set(references) != set(CAMERAS):
        raise SessionError(f"Kalibrierung für genau {', '.join(CAMERAS)} erforderlich: {directory}")
    contexts = prepare_contexts(calibrations, {cid: references[cid].image for cid in CAMERAS})
    hashes = {f"{cid}/{name}": hashlib.sha256((directory / cid / name).read_bytes()).hexdigest()
              for cid in CAMERAS for name in ("board.json", "board_reference.png")}
    return references, contexts, {"name": directory.name, "sha256": hashes}


def identify_rig(rig, references, clock, sleep):
    deadline = clock() + START_TIMEOUT_S
    while True:
        entries = rig.read_consistent()
        frames = {device: entries[device]["frame"] for device in DEFAULT_DEVICES}
        missing = [device for device, frame in frames.items() if frame is None]
        if not missing:
            break
        if clock() >= deadline or any(entries[d].get("error") for d in missing):
            details = ", ".join(f"Gerät {d}: {entries[d].get('error') or entries[d]['status']}" for d in missing)
            raise SessionError(f"Kamera fehlt oder liefert kein gültiges Bild (1280 × 720 BGR): {details}")
        sleep(0.05)
    result = identify({device: frame[0] for device, frame in frames.items()}, references)
    if (result.status is not IdentityStatus.EINDEUTIG or set(result.assignment) != set(CAMERAS)
            or set(result.assignment.values()) != set(DEFAULT_DEVICES)):
        raise SessionError(f"Kameras nicht eindeutig S15/S16/S20 zugeordnet ({result.status.value}). "
                           "Sicht aufs Board und produktive Kalibrierung prüfen.")
    for device in DEFAULT_DEVICES:
        if not rig.confirm_identity(device, entries[device]["generation"]):
            raise SessionError(f"Gerät {device} fiel während der Kamerazuordnung aus.")
    return result, {cid: frames[device][0] for cid, device in result.assignment.items()}


def storage_check(directory, estimate, spent):
    needed = estimate + METADATA_RESERVE
    if spent + needed > MAX_BYTES:
        raise SessionError(f"Speicherbudget von 8 GB überschritten (bisher {spent:,} Bytes, "
                           f"geschätzter zusätzlicher Bedarf {needed:,} Bytes inkl. Reserve).")
    existing = next(path for path in (directory, *directory.parents) if path.exists())
    free = shutil.disk_usage(existing).free
    if free < needed:
        raise SessionError(f"Zu wenig freier Speicher ({free:,} Bytes; geschätzter Bedarf {needed:,} Bytes).")


def answer(ask, prompt, options):
    while True:
        reply = ask(prompt).strip().lower()
        if reply in options:
            return reply
        print("Bitte eine der angezeigten Tasten drücken und mit Enter bestätigen.")


class _WindowsConsoleInput:
    """Keep the main thread responsive while Windows waits in a console or pipe read."""

    def __init__(self):
        self.reader = None

    def __call__(self, prompt):
        result = Future()

        def read():
            try:
                result.set_result(input(prompt))
            except BaseException as exc:
                result.set_exception(exc)

        self.reader = threading.Thread(target=read, name="hw1-input", daemon=True)
        self.reader.start()
        while True:
            try:
                return result.result(timeout=0.05)
            except TimeoutError:
                if result.done():
                    return result.result()

    def is_blocked(self):
        return self.reader is not None and self.reader.is_alive()


def wait_until(target, clock, sleep):
    delay = target - clock()
    if delay > 0:
        sleep(delay)


def utc_stamp():
    return format_utc(utc_now())


def mono_ns(seconds):
    return round(seconds * 1_000_000_000)


class Session:
    def __init__(self, directory, result, calibration, estimate, clock):
        now = utc_now()
        session_id = new_session_id(now)
        self.directory = directory / session_id
        self.directory.mkdir(parents=True)
        evidence = {match.device: asdict(match) for match in result.matches}
        self.metadata = {
            "format": "localdarts-hw1", "format_version": 1, "session_id": session_id,
            "status": "recording", "created_utc": format_utc(now), "closed_utc": None,
            "clock": {"source": "monotonic", "unit": "ns", "t0_mono_ns": mono_ns(clock()),
                      "frame_timestamp": "Bildübernahme im Kameralesethread"},
            "tool": {"name": "hw_sitzung", "version": VERSION,
                     "git": detect_git_commit() or detect_git_commit_files()},
            "calibration": calibration, "sample_fps_per_camera": FPS, "storage": "lossless PNG",
            "storage_estimate_bytes": estimate + METADATA_RESERVE,
            "cameras": {cid: {"device": result.assignment[cid], "backend": "DirectShow",
                             "width": FRAME_SHAPE[1], "height": FRAME_SHAPE[0], "pixel_format": "bgr24",
                             "requested_fps": 30, "requested_fourcc": "MJPG",
                             "identity_method": "bildinhalt", "identity_evidence": evidence.get(result.assignment[cid])}
                        for cid in CAMERAS},
            "steps": [{"id": step.id, "prompt": step.prompt, "labels": step.labels,
                       "duration_s": step.duration_s, "attempts": []} for step in STEPS],
        }
        self.rows = []
        self.hashes = {}
        self.spent = 0
        write_json_atomic(self.directory / "session.json", self.metadata)
        (self.directory / "steps.jsonl").touch()

    def record_attempt(self, step, row):
        self.rows.append(row)
        self.metadata["steps"][step.number - 1]["attempts"].append(
            {key: value for key, value in row.items() if key not in ("step", "labels", "samples")})
        self.write_journal()

    def write_journal(self):
        payload = "".join(json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n" for item in self.rows)
        write_bytes_atomic(self.directory / "steps.jsonl", payload.encode("utf-8"), fsync=True)

    def close(self, reason):
        self.write_journal()
        status = "incomplete" if reason else "complete"
        if reason == "Strg+C":
            status = "interrupted"
        self.metadata.update(status=status, closed_utc=utc_stamp(), reason=reason)
        write_json_atomic(self.directory / "session.json", self.metadata)
        for name in ("session.json", "steps.jsonl"):
            self.hashes[name] = hashlib.sha256((self.directory / name).read_bytes()).hexdigest()
        payload = "".join(f"{digest}  {name}\n" for name, digest in sorted(self.hashes.items()))
        write_bytes_atomic(self.directory / "SHA256SUMS", payload.encode("ascii"), fsync=True)
        latest = {row["step"]: row["status"] for row in self.rows}
        counts = Counter(latest.values())
        size = sum((self.directory / name).stat().st_size for name in (*self.hashes, "SHA256SUMS"))
        print(f"\nSitzung {self.metadata['status']}: {counts['complete']} aufgenommen, "
              f"{counts['skipped']} übersprungen, {len(STEPS) - counts['complete'] - counts['skipped']} offen. "
              f"Datenmenge {size:,} Bytes.\n{self.directory}")


@dataclass(frozen=True)
class WrittenSample:
    stage: Path
    index: int
    timestamps: dict
    hashes: dict
    size: int
    means: dict


class SampleWriter:
    """Zwei Schreiber mit begrenztem Rückstau. Nur der Aufrufer veröffentlicht Sätze.

    Temporäre Satzordner liegen neben der Sitzung auf demselben Dateisystem. Nach
    Ablauf der Frist kann ein blockierter Schreiber dort noch aufräumen, ohne die
    bereits abgeschlossene Sitzung zu ändern.
    """

    def __init__(self, session_dir, spent=0):
        self.stage_parent = session_dir.parent
        self.spent = spent
        self.condition = threading.Condition()
        self.pending = deque()
        self.written = []
        self.errors = []
        self.active = 0
        self.closing = False
        self.expired = False
        for index in range(WRITERS):
            threading.Thread(target=self._work, name=f"hw1-writer-{index}", daemon=True).start()

    def submit(self, index, frames):
        with self.condition:
            if self.errors:
                return False
            if len(self.pending) >= QUEUE_SIZE:
                self.errors.append((index, SessionError(f"Schreibwarteschlange voll ({QUEUE_SIZE} Sätze).")))
                return False
            self.pending.append((index, frames))
            self.condition.notify()
            return True

    def failed(self):
        with self.condition:
            return bool(self.errors)

    def _write(self, index, frames):
        encoded = {cid: encode_png(frame, PNG_COMPRESSION) for cid, (frame, _) in frames.items()}
        size = sum(len(png) + BLOCK_RESERVE for png in encoded.values())
        with self.condition:
            if self.expired:
                return None
            if self.spent + size + METADATA_RESERVE > MAX_BYTES:
                raise SessionError("Speicherbudget von 8 GB während der Aufnahme erreicht.")
            self.spent += size
        if shutil.disk_usage(self.stage_parent).free < size + METADATA_RESERVE:
            raise SessionError("Zu wenig freier Speicher für weitere Bilder.")
        stage = Path(tempfile.mkdtemp(prefix=".hw1-satz-", dir=self.stage_parent))
        try:
            for cid, png in encoded.items():
                (stage / cid).mkdir()
                write_bytes_atomic(stage / cid / f"{index:06d}.png", png)
            return WrittenSample(
                stage, index, {cid: mono_ns(stamp) for cid, (_, stamp) in frames.items()},
                {cid: hashlib.sha256(png).hexdigest() for cid, png in encoded.items()}, size,
                {cid: cv2.mean(frame)[:3] for cid, (frame, _) in frames.items()},
            )
        except BaseException:
            shutil.rmtree(stage)
            raise

    def _work(self):
        while True:
            with self.condition:
                while not self.pending and not self.closing:
                    self.condition.wait()
                if not self.pending:
                    return
                index, frames = self.pending.popleft()
                self.active += 1
            result = None
            try:
                result = self._write(index, frames)
            except (Exception, KeyboardInterrupt) as exc:
                with self.condition:
                    self.errors.append((index, exc))
                    self.pending.clear()
            finally:
                del frames
                with self.condition:
                    late = self.expired
                    if result is not None and not late:
                        self.written.append(result)
                    self.active -= 1
                    self.condition.notify_all()
                if result is not None and late:
                    shutil.rmtree(result.stage)

    def finish(self):
        """Sammelt fertige Sätze. Wartet höchstens bis zur Frist."""
        deadline = time.perf_counter() + DRAIN_TIMEOUT_S
        with self.condition:
            self.closing = True
            self.condition.notify_all()
            while self.pending or self.active:
                left = deadline - time.perf_counter()
                if left <= 0:
                    self.expired = True
                    self.pending.clear()
                    self.errors.append((-1, DrainTimeout(f"Schreibpool nach {DRAIN_TIMEOUT_S:g} s nicht geleert.")))
                    break
                self.condition.wait(left)
            # Nach Ablauf können späte Schreiber keine Ergebnisse mehr hinzufügen.
            return sorted(self.written, key=lambda sample: sample.index), tuple(self.errors)


def publish_samples(written, session_dir, directory, interrupt_index=float("inf")):
    samples = []
    errors = []
    for sample in written:
        if sample.index >= interrupt_index:
            shutil.rmtree(sample.stage)
            continue
        target = directory / f"{sample.index:06d}"
        try:
            sample.stage.replace(target)
        except OSError as exc:
            errors.append((sample.index, exc))
            shutil.rmtree(sample.stage)
            continue
        cameras = {}
        hashes = {}
        for cid in CAMERAS:
            path = (target / cid / f"{sample.index:06d}.png").relative_to(session_dir).as_posix()
            cameras[cid] = {"file": path, "t_mono_ns": sample.timestamps[cid]}
            hashes[path] = sample.hashes[cid]
        samples.append(({"index": sample.index, "cameras": cameras}, hashes, sample.size, sample.means))
    return samples, errors


@contextmanager
def defer_sigint():
    """Konsolenabbruch während der Übernahme merken, damit Journal und Bildpfade zusammenpassen."""
    interrupted = []
    if threading.current_thread() is not threading.main_thread():
        yield interrupted
        return
    signals = [signal.SIGINT]
    if hasattr(signal, "SIGBREAK"):
        signals.append(signal.SIGBREAK)
    handlers = {sig: signal.signal(sig, lambda *_: interrupted.append(True)) for sig in signals}
    try:
        yield interrupted
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)


def read_sample(rig, assignment, previous, slot_start, deadline, clock, sleep):
    while clock() < deadline:
        entries = rig.read_consistent()
        frames = {}
        for cid, device in assignment.items():
            entry = entries[device]
            if entry["confirmed_generation"] != entry["generation"]:
                raise SessionError(f"Kamera {cid} (Gerät {device}) ausgefallen: "
                                   f"{entry.get('error') or entry['status']}. Sitzung neu starten.")
            frame = entry["frame"]
            if frame is not None and frame[1] > previous[cid] and slot_start <= frame[1] < deadline:
                frames[cid] = frame
        if len(frames) == len(assignment) and clock() < deadline:
            return frames
        sleep(min(0.01, max(0, deadline - clock())))
    return None


def capture(session, row, step, rig, assignment, contexts, clock, sleep):
    directory = session.directory / "images" / step.id / f"{row['attempt']:03d}"
    directory.mkdir(parents=True)
    writer = SampleWriter(session.directory, session.spent)
    slots = step.duration_s * FPS
    missed = row["missed_slot_times_ns"]
    last_frames = None
    try:
        started = clock()
        row.update(started_utc=utc_stamp(), started_mono_ns=mono_ns(started))
        previous = dict.fromkeys(CAMERAS, started)
        for index in range(slots):
            if writer.failed():
                break
            elapsed = index / FPS
            slot_start = started + elapsed
            if step.number == 12 and index and index % (5 * FPS) == 0:
                wait_until(started + elapsed, clock, sleep)
                print(f"\n{elapsed:g} s – Board-Licht jetzt {'an' if index % (10 * FPS) else 'aus'}!", flush=True)
            if step.number == 13 and index == 15 * FPS:
                wait_until(started + elapsed, clock, sleep)
                print("\n15 s – Raumlicht jetzt ausschalten!", flush=True)
            if index % FPS == 0:
                wait_until(started + elapsed, clock, sleep)
                print(f"\r  Aufnahme läuft – noch {step.duration_s - index // FPS:3d} s ", end="", flush=True)
            wait_until(started + elapsed + 0.5 / FPS, clock, sleep)
            frames = read_sample(rig, assignment, previous, slot_start, started + (index + 1) / FPS, clock, sleep)
            if frames is None:
                missed.append(mono_ns(slot_start))
                continue
            if not writer.submit(index, frames):
                break
            last_frames = {cid: frame for cid, (frame, _) in frames.items()}
            previous = {cid: timestamp for cid, (_, timestamp) in frames.items()}
        if not writer.failed():
            wait_until(started + step.duration_s, clock, sleep)
            print("\r\aAufnahme beendet.                       ", flush=True)
        row["status"] = "complete"
    except (KeyboardInterrupt, EOFError):
        row["status"] = "interrupted"
        raise
    except Exception as exc:
        row.update(status="failed", error=str(exc))
        raise
    finally:
        finalize_attempt(session, row, step, directory, writer, slots, last_frames, contexts, clock)


def finalize_attempt(session, row, step, directory, writer, slots, last_frames, contexts, clock):
    with defer_sigint() as sigint:
        missed = len(row["missed_slot_times_ns"])
        row.update(ended_utc=utc_stamp(), ended_mono_ns=mono_ns(clock()), missed_slots=missed)
        written, writer_errors = writer.finish()
        interrupt_index = min((index for index, error in writer_errors if isinstance(error, KeyboardInterrupt)),
                              default=float("inf"))
        samples, publish_errors = publish_samples(written, session.directory, directory, interrupt_index)
        errors = writer_errors + tuple(publish_errors)
        interrupted = bool(sigint) or interrupt_index != float("inf")
        if interrupted:
            row["status"] = "interrupted"
        elif row["status"] == "complete":
            if errors:
                row.update(status="failed", error=f"Schreibpool: {errors[0][1]}")
            elif missed * 10 > slots:
                row.update(status="failed", error=f"{missed} von {slots} Zeitfenstern fehlen (mehr als 10 %).")
        row["samples"] = [sample for sample, _, _, _ in samples]
        for _, hashes, size, _ in samples:
            session.hashes.update(hashes)
            session.spent += size
        row["image_count"] = len(samples) * len(CAMERAS)
        if samples:
            for cid in CAMERAS:
                b, g, r = np.mean([means[cid] for _, _, _, means in samples], axis=0).tolist()
                row["statistics"][cid] = {"mean_bgr": [b, g, r],
                                          "brightness": 0.114 * b + 0.587 * g + 0.299 * r}
        if row["status"] == "complete":
            try:
                row["veto"] = asdict(evaluate_object_veto(last_frames, contexts))
            except KeyboardInterrupt:
                interrupted = True
                row["status"] = "interrupted"
            except Exception as exc:
                row["veto"] = {"decision": "error", "error": str(exc)}
        if sigint:
            row.update(status="interrupted", veto=None)
        session.record_attempt(step, row)
    if interrupted or sigint:
        raise KeyboardInterrupt
    if writer.expired and row["status"] != "interrupted":
        raise next(error for _, error in writer_errors if isinstance(error, DrainTimeout))


def run_steps(session, rig, assignment, contexts, set_estimate, ask, clock, sleep):
    for step in STEPS:
        attempt = 0
        action = None
        while True:
            announce(step)
            if action != "s":
                action = answer(ask, "Enter startet, s + Enter überspringt: ", {"", "s"})
            attempt += 1
            row = {"step": step.id, "attempt": attempt, "labels": step.labels, "samples": [],
                   "image_count": 0, "statistics": {}, "veto": None, "missed_slots": 0, "missed_slot_times_ns": []}
            if action == "s":
                row.update(status="skipped", ended_utc=utc_stamp(), ended_mono_ns=mono_ns(clock()))
                session.record_attempt(step, row)
                break
            try:
                storage_check(session.directory, set_estimate * step.duration_s * FPS, session.spent)
            except SessionError as exc:
                row.update(status="failed", error=str(exc), ended_utc=utc_stamp(), ended_mono_ns=mono_ns(clock()))
                session.record_attempt(step, row)
            else:
                capture(session, row, step, rig, assignment, contexts, clock, sleep)
            if row["status"] == "failed":
                print(f"{step.id} fehlgeschlagen: {row['error']}", file=sys.stderr)
            action = answer(ask, "Enter weiter, w + Enter wiederholen, s + Enter als übersprungen markieren: ",
                            {"", "w", "s"})
            if action == "":
                break


def record_session(args, ask, clock, sleep):
    root = resolve_data_dir(args.data_dir, os.environ)
    directory = (root / "hw1").resolve()
    git = find_git_root(root) or find_git_root(directory)
    if git:
        raise SessionError(f"Datenstamm liegt im Git-Repository: {git}")
    calibration_dir = args.calibration_dir or root / "calibration" / CALIBRATION_NAME
    references, contexts, calibration = load_inputs(calibration_dir)
    print("Kamerazuordnung startet. Board frei halten und normales Licht einschalten.", flush=True)
    rig = make_rig()
    session = None
    reason = None
    try:
        rig.start()
        result, probe = identify_rig(rig, references, clock, sleep)
        set_estimate = sum(round(len(encode_png(frame, PNG_COMPRESSION)) * 1.25) + BLOCK_RESERVE
                           for frame in probe.values())
        estimate = set_estimate * sum(step.duration_s * FPS for step in STEPS)
        storage_check(directory, estimate, 0)
        with defer_sigint() as starting_interrupted:
            session = Session(directory, result, calibration, estimate, clock)
        if starting_interrupted:
            raise KeyboardInterrupt
        print(f"Aufnahmeordner: {session.directory}\nSpeicherschätzung: {estimate + METADATA_RESERVE:,} Bytes.")
        run_steps(session, rig, result.assignment, contexts, set_estimate, ask, clock, sleep)
        latest = {row["step"]: row["status"] for row in session.rows}
        if "failed" in latest.values():
            raise SessionError("Mindestens ein Schritt ist fehlgeschlagen.")
    except KeyboardInterrupt:
        reason = "Strg+C"
        raise
    except EOFError:
        reason = "Eingabe beendet"
        raise
    except Exception as exc:
        reason = str(exc)
        raise
    finally:
        with defer_sigint() as closing_interrupted:
            try:
                rig.stop()
            finally:
                if session is not None:
                    close_reason = "Strg+C" if closing_interrupted else reason
                    session.close(close_reason)
                    if closing_interrupted and close_reason != "Strg+C":
                        session.close("Strg+C")
        if closing_interrupted:
            raise KeyboardInterrupt


def summary(directory):
    meta = json.loads((directory / "session.json").read_text(encoding="utf-8"))
    if meta.get("format") != "localdarts-hw1" or meta.get("format_version") != 1:
        raise SessionError("Unbekanntes HW1-Sitzungsformat.")
    with (directory / "steps.jsonl").open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    print(f"Sitzung {meta['session_id']} ({meta['status']})")
    for step in meta["steps"]:
        labels = " / ".join(step["labels"][name] for name in ("board", "zone", "licht"))
        attempts = [row for row in rows if row["step"] == step["id"]]
        if not attempts:
            print(f"{step['id']} | {labels} | offen | 0 Bilder")
        for row in attempts:
            brightness = ", ".join(f"{cid} {v['brightness']:.1f}" for cid, v in row["statistics"].items()) or "–"
            veto = (row["veto"] or {}).get("decision", "–")
            print(f"{step['id']} Versuch {row['attempt']} | {labels} | {row['status']} | "
                  f"{row['image_count']} Bilder | {row.get('missed_slots', 0)} verpasste Zeitfenster | "
                  f"Helligkeit: {brightness} | Veto: {veto}")


def bench(image_path, directory):
    data = image_path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise SessionError(f"Benchmark-Datei ist kein PNG: {image_path}")
    image = decode_png(data)
    if image is None or image.shape != FRAME_SHAPE or image.dtype != np.uint8:
        raise SessionError("Benchmark benötigt ein BGR-PNG mit 1280 × 720 Pixeln und 8 Bit je Kanal.")
    with tempfile.TemporaryDirectory(prefix="hw1-bench-", dir=directory) as tmp:
        root = Path(tmp)
        target = root / "images"
        target.mkdir()
        frames = {cid: (image, 0.0) for cid in CAMERAS}
        started = time.perf_counter()
        with defer_sigint() as interrupted:
            writer = SampleWriter(root)
            try:
                for index in range(BENCH_SETS):
                    if interrupted or not writer.submit(index, frames):
                        break
            finally:
                written, errors = writer.finish()
                samples, publish_errors = publish_samples(written, root, target)
        if interrupted:
            raise KeyboardInterrupt
        errors += tuple(publish_errors)
        if errors:
            raise SessionError(f"Benchmark fehlgeschlagen: {errors[0][1]}")
        rate = len(samples) / (time.perf_counter() - started)
    print(f"Benchmark: {rate:.2f} Sätze/s ({BENCH_SETS} Sätze, je {len(CAMERAS)} PNGs, {WRITERS} Schreiber).")
    print(f"5 Sätze/s mit Reserve (Ziel ≥ {BENCH_TARGET:g}): {'JA' if rate >= BENCH_TARGET else 'NEIN'}")
    return 0 if rate >= BENCH_TARGET else 1


def main(argv=None, *, ask=None, clock=time.monotonic, sleep=time.sleep):
    # Ansagen enthalten Umlaute/„≥“; eine Nicht-UTF-8-Konsole darf die Sitzung nicht abbrechen.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-only", action="store_true", help="Ansagen ohne Kameras anzeigen")
    parser.add_argument("--data-dir", help="Datenstamm außerhalb von Git (oder LOCALDARTS_DATA_DIR)")
    parser.add_argument("--calibration-dir", type=Path, help="Produktiver Kalibrierordner")
    parser.add_argument("--bench", action="store_true", help="Schreibpool ohne Kameras messen")
    parser.add_argument("--bench-image", type=Path, help="PNG für --bench (1280 × 720 BGR)")
    commands = parser.add_subparsers(dest="command")
    overview = commands.add_parser("summary", help="Sitzung zusammenfassen")
    overview.add_argument("session", type=Path)
    args = parser.parse_args(argv)
    if args.bench != (args.bench_image is not None) or (args.bench and (args.plan_only or args.command)):
        parser.error("--bench und --bench-image gemeinsam und als eigenen Modus verwenden")
    console_input = _WindowsConsoleInput() if ask is None and os.name == "nt" else None
    if ask is None:
        ask = console_input or input
    breaks = hasattr(signal, "SIGBREAK") and threading.current_thread() is threading.main_thread()
    if breaks:
        break_handler = signal.signal(signal.SIGBREAK, signal.default_int_handler)
    try:
        if args.command == "summary":
            summary(args.session)
        elif args.plan_only:
            print("HW1 – Planmodus | 5 Bilder/s je Kamera | Enter startet, w wiederholt, s überspringt.")
            for step in STEPS:
                announce(step)
        elif args.bench:
            return bench(args.bench_image, args.data_dir)
        else:
            record_session(args, ask, clock, sleep)
    except KeyboardInterrupt:
        print("\nHW1 mit Strg+C beendet.", file=sys.stderr, flush=True)
        if console_input is not None and console_input.is_blocked():
            # The session and rig are closed. Interpreter finalization could wait on stdin's
            # buffer lock, which the abandoned input() owns until another line arrives.
            sys.stdout.flush()
            os._exit(130)
        return 130
    except (SessionError, CalibrationError, ConfigError, RecordingError, EOFError, OSError, ValueError, cv2.error) as exc:
        print(f"HW1 abgebrochen: {exc or 'Eingabe beendet'}", file=sys.stderr)
        return 1
    finally:
        if breaks:
            signal.signal(signal.SIGBREAK, break_handler)
    return 0


if __name__ == "__main__":
    sys.exit(main())
