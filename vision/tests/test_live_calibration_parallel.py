"""V1: Kalibrier-Fit der Kameras parallel in eigenen Prozessen, Ergebnisse gleich dem seriellen Ablauf."""
from __future__ import annotations

import importlib.util
import multiprocessing
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from calib_helpers import IMAGE_SIZE, tilted_homography, write_board_json
from localdarts_vision import live_calibration
from localdarts_vision.calibration import CalibrationError, fit_cli
from test_calibration_projection import _render

_spec = importlib.util.spec_from_file_location(
    "calibration_fit_compare", Path(__file__).parents[1] / "tools" / "calibration_fit_compare.py")
compare = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(compare)


def _images(folder: Path, frames) -> Path:
    folder.mkdir(parents=True)
    for index, frame in enumerate(frames):
        assert cv2.imwrite(str(folder / f"{index:02d}.png"), frame)
    return folder


def _serial(jobs):
    """Ablauf vor V1: Kamera für Kamera im selben Prozess."""
    return {cid: live_calibration.fit_camera(cid, *job) for cid, job in jobs.items()}


def _jobs(root: Path, out: Path) -> dict:
    board = _images(root / "board", [_render(), _render(textured=True)]) if not (root / "board").exists() \
        else root / "board"
    gray = root / "gray"
    if not gray.exists():
        _images(gray, [np.full((IMAGE_SIZE[1], IMAGE_SIZE[0], 3), 90 + i, np.uint8) for i in range(2)])
    starts = {cid: root / "start" / f"{cid}.json" for cid in ("S15", "S20")}
    for cid, path in starts.items():
        if not path.exists():
            write_board_json(path, tilted_homography(), cid)
    return {
        "S15": (board, starts["S15"], out / "S15"),                    # angenommen
        "S16": (board, root / "start" / "fehlt.json", out / "S16"),    # Startkalibrierung fehlt
        "S20": (gray, starts["S20"], out / "S20"),                     # vom Fit abgelehnt
    }


def test_parallel_processes_match_serial_results_and_artifacts(tmp_path):
    assert live_calibration.FIT_IN_PROCESSES is True
    serial = _serial(_jobs(tmp_path, tmp_path / "seriell"))
    parallel = live_calibration.fit_cameras(_jobs(tmp_path, tmp_path / "parallel"), threading.Event())

    assert list(parallel.items()) == list(serial.items())  # Werte, Meldungen und Kamerareihenfolge
    assert parallel["S15"]["ok"] is True
    assert parallel["S16"]["ok"] is False and "fehlt.json" in parallel["S16"]["reason"]
    assert parallel["S20"]["ok"] is False and "Sektorabdeckung" in parallel["S20"]["reason"]
    # Nur die angenommene Kamera hat einen Zielordner; keine halb geschriebenen Staging-Reste.
    assert sorted(p.name for p in (tmp_path / "parallel").iterdir()) == ["S15"]
    assert compare.differences(tmp_path / "seriell", tmp_path / "parallel") == []
    assert len(compare.normalized(tmp_path / "parallel")) == 5
    assert multiprocessing.active_children() == []


def test_unexpected_error_surfaces_in_camera_order_after_all_fits(tmp_path, monkeypatch):
    monkeypatch.setattr(live_calibration, "FIT_IN_PROCESSES", False)
    called, finished = [], []

    def fit(*, camera, images, start, out, confirm_board_empty):
        called.append(camera)
        if camera == "S16":
            time.sleep(0.3)  # S20 scheitert zeitlich zuerst, gemeldet wird wie seriell S16
            finished.append(camera)
            raise RuntimeError(f"Absturz {camera}")
        if camera == "S20":
            finished.append(camera)
            raise RuntimeError(f"Absturz {camera}")
        time.sleep(0.5)
        finished.append(camera)
        raise CalibrationError("abgelehnt")

    monkeypatch.setattr(fit_cli, "calibrate_fit", fit)
    jobs = {cid: (tmp_path, tmp_path / "start.json", tmp_path / cid) for cid in ("S15", "S16", "S20")}
    with pytest.raises(RuntimeError, match="Absturz S16"):
        live_calibration.fit_cameras(jobs, threading.Event())
    assert sorted(called) == sorted(finished) == ["S15", "S16", "S20"]


def test_stop_terminates_running_fit_processes_without_artifacts(tmp_path):
    board = _images(tmp_path / "board", [_render(), _render(textured=True)] * 4)
    jobs = {cid: (board, write_board_json(tmp_path / "start" / f"{cid}.json", tilted_homography(), cid),
                  tmp_path / "out" / cid) for cid in ("S15", "S16", "S20")}
    (tmp_path / "out").mkdir()
    stop = threading.Event()
    threading.Timer(1.0, stop.set).start()
    began = time.monotonic()
    with pytest.raises(CalibrationError, match="Worker wird beendet"):
        live_calibration.fit_cameras(jobs, stop)
    assert time.monotonic() - began < 5
    assert multiprocessing.active_children() == []
    assert not any((tmp_path / "out" / cid).exists() for cid in jobs)


def test_fit_deadline_terminates_hanging_processes(tmp_path, monkeypatch):
    # Stellvertretend für einen abgestürzten Pool-Prozess, dessen Ergebnis nie eintrifft.
    monkeypatch.setattr(live_calibration, "FIT_TIMEOUT_S", 0.5)
    board = _images(tmp_path / "board", [_render(), _render(textured=True)] * 4)
    jobs = {cid: (board, write_board_json(tmp_path / "start" / f"{cid}.json", tilted_homography(), cid),
                  tmp_path / "out" / cid) for cid in ("S15", "S16")}
    with pytest.raises(CalibrationError, match="nicht innerhalb von 0.5 s"):
        live_calibration.fit_cameras(jobs, threading.Event())
    assert multiprocessing.active_children() == []
    assert not any((tmp_path / "out" / cid).exists() for cid in jobs)


def test_stop_before_fit_starts_no_pool(tmp_path, monkeypatch):
    stop = threading.Event()
    stop.set()
    monkeypatch.setattr(multiprocessing, "get_context", lambda *_: pytest.fail("Pool trotz Stopp"))
    with pytest.raises(CalibrationError, match="Worker wird beendet"):
        live_calibration.fit_cameras({"S15": (tmp_path, tmp_path, tmp_path / "S15")}, stop)


_STDOUT_PROBE = r"""
import multiprocessing, os, sys
from localdarts_vision import live_calibration

def probe(_):
    print("KIND-STDOUT")
    os.write(1, b"KIND-FD1\n")
    return 1

if __name__ == "__main__":
    pool = multiprocessing.get_context("spawn").Pool(1, initializer=live_calibration._init_fit_process)
    with pool:
        assert pool.apply_async(probe, (0,)).get(60) == 1
    print("ELTERN-OK")
"""


def test_fit_process_cannot_write_to_worker_stdout(tmp_path):
    """V1-Review Auflage 1: Ausgaben eines Fit-Prozesses landen nie im JSON-Lines-Kanal (stdout) des Workers."""
    import subprocess
    import sys
    script = tmp_path / "probe.py"
    script.write_text(_STDOUT_PROBE, encoding="utf-8")
    import os
    env = dict(os.environ, PYTHONPATH=str(Path(live_calibration.__file__).parents[1]))
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=120, env=env)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "ELTERN-OK"
    assert "KIND-STDOUT" in done.stderr and "KIND-FD1" in done.stderr
