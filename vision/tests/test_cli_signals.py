"""Echtes Strg+C gegen einen laufenden `record`-Prozess (W-4, `docs/m1a/README.md` §15).

Anders als test_cli.py (Signal im eigenen Prozess per `signal.raise_signal`) läuft die Aufnahme hier
als eigener Prozess mit simulierten Kameras. Unter Windows sendet `ctrl_c_probe.py` ein
CTRL_C_EVENT über eine eigene, versteckte Konsole, also denselben Weg wie ein Tastendruck.
"""

import json
import subprocess
import sys
from pathlib import Path

from helpers import read_json
from localdarts_vision.recording.verify import verify_session

PROBE = Path(__file__).with_name("ctrl_c_probe.py")


def _run_probe(tmp_path: Path, mode: str) -> tuple[dict, Path]:
    data_root = tmp_path / "daten"
    result_path = tmp_path / "probe.json"
    kwargs: dict = {}
    if sys.platform == "win32":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0  # SW_HIDE
        kwargs = {"creationflags": subprocess.CREATE_NEW_CONSOLE, "startupinfo": startupinfo}
    subprocess.run([sys.executable, str(PROBE), str(data_root), "s1", mode, str(result_path)],
                   check=True, timeout=180, **kwargs)
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["running_before_signal"], result
    assert not result["timeout"], result
    return result, data_root / "s1"


def _assert_cameras_released_and_readable(session: Path) -> dict:
    meta = read_json(session / "session.json")
    for cam in meta["capture"]["cameras"].values():
        assert cam["released"] is True
        assert cam["reader_stuck"] is False
    assert not list(session.rglob("*.tmp"))
    assert verify_session(session).ok
    return meta


def test_real_ctrl_c_once_stops_recording_cleanly(tmp_path):
    result, session = _run_probe(tmp_path, "once")
    assert result["returncode"] == 0, result
    meta = _assert_cameras_released_and_readable(session)
    assert meta["status"] == "complete"
    assert meta["capture"]["stop_reason"] == "interrupted"
    assert meta["cameras"][0]["frames"]["total"] >= result["frames_before_signal"]
    assert "Status: complete; Stopgrund: interrupted" in result["stdout"]
    assert "Strg+C" in result["stderr"]
    assert "Traceback" not in result["stderr"]


def test_real_ctrl_c_twice_aborts_immediately(tmp_path):
    result, session = _run_probe(tmp_path, "twice")
    assert result["returncode"] == 130, result
    meta = _assert_cameras_released_and_readable(session)
    assert meta["status"] == "aborted"
    assert meta["capture"]["stop_reason"] == "interrupted"
    assert "Sofortiger Abbruch" in result["stderr"]
    assert "Traceback" not in result["stderr"]
