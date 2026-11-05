"""Hilfsskript für test_cli_signals.py: echtes Strg+C gegen eine laufende simulierte Aufnahme.

Startet `tools/fake_record.py` (Kommandozeile `record` mit simulierten Kameras) als eigenen
Prozess, wartet auf die ersten gespeicherten Bilder und sendet dann Strg+C:
- Windows: `GenerateConsoleCtrlEvent(CTRL_C_EVENT, 0)` an alle Prozesse der eigenen Konsole,
  also derselbe Weg wie ein Tastendruck. Das Skript muss deshalb in einer eigenen Konsole laufen
  (der Test startet es mit CREATE_NEW_CONSOLE) und ignoriert SIGINT selbst.
- sonst: SIGINT an den Aufnahmeprozess.

Aufruf: python ctrl_c_probe.py DATENSTAMM SITZUNGS_ID once|twice ERGEBNIS_JSON
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

VISION = Path(__file__).resolve().parents[1]


def send_ctrl_c(child: subprocess.Popen) -> None:
    if sys.platform == "win32":
        import ctypes  # noqa: PLC0415

        if not ctypes.windll.kernel32.GenerateConsoleCtrlEvent(0, 0):  # CTRL_C_EVENT
            raise OSError("GenerateConsoleCtrlEvent fehlgeschlagen")
    else:
        child.send_signal(signal.SIGINT)


def main() -> None:
    data_root, session_id, mode, result_path = sys.argv[1:5]
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    if sys.platform == "win32":
        # Startet der aufrufende Prozess (IDE, CI, Agent) Kinder mit deaktiviertem Strg+C, erben
        # Probe und Aufnahme dieses Attribut, und CTRL_C_EVENT käme nie an. Hier zurücksetzen,
        # damit das Attribut nicht an den Aufnahmeprozess weitergegeben wird.
        import ctypes  # noqa: PLC0415

        ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env["PYTHONPATH"] = str(VISION / "src")
    argv = [sys.executable, str(VISION / "tools" / "fake_record.py"), "--duration", "60", "-q",
            "--data-dir", data_root, "--session-id", session_id]
    if mode == "twice":
        # Langsames Speichern füllt den Puffer: Das zweite Strg+C trifft das geordnete Beenden.
        argv += ["--sim-size", "1280x720", "--png-compression", "9"]
    out_path = Path(result_path).with_suffix(".out")
    err_path = Path(result_path).with_suffix(".err")
    index = Path(data_root) / session_id / "cam_a" / "frames.csv"
    result: dict = {"mode": mode}
    with open(out_path, "wb") as out, open(err_path, "wb") as err:
        child = subprocess.Popen(argv, cwd=VISION, env=env, stdout=out, stderr=err,
                                 stdin=subprocess.DEVNULL)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and child.poll() is None:
            if index.exists() and index.read_bytes().count(b"\n") > 5:
                break
            time.sleep(0.02)
        result["frames_before_signal"] = (index.read_bytes().count(b"\n") - 1
                                          if index.exists() else None)
        result["running_before_signal"] = child.poll() is None
        send_ctrl_c(child)
        sent = time.monotonic()
        if mode == "twice":
            time.sleep(0.2)
            send_ctrl_c(child)
        try:
            result["returncode"] = child.wait(timeout=30)
            result["timeout"] = False
        except subprocess.TimeoutExpired:
            child.kill()
            result["returncode"] = child.wait()
            result["timeout"] = True
        result["exit_after_s"] = round(time.monotonic() - sent, 3)
    result["stdout"] = out_path.read_bytes().decode("utf-8", "replace")
    result["stderr"] = err_path.read_bytes().decode("utf-8", "replace")
    Path(result_path).write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
