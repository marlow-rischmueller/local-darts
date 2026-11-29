"""Windows console shutdown through the CLI and the operator script, with no cameras."""

import json
import runpy
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows console events")
PROBE = Path(__file__).resolve().parents[2] / "vision/tests/t5_console_probe.py"

FAKE_WORKER = '''
import json
import os
import subprocess
import sys
import time
from pathlib import Path

root, mode = Path(sys.argv[1]), sys.argv[2]
subprocess.Popen([sys._base_executable, "-c",
    "from pathlib import Path; import os, sys, time; "
    "Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)",
    str(root / "grandchild.pid")], stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
(root / "worker.pid").write_text(str(os.getpid()))
(root / "worker-launcher.pid").write_text(str(os.getppid()))
print(json.dumps({"type": "hello", "protocol": 1}), flush=True)
if mode == "fallback-closed-stdout":
    sys.stdout.close()
    os.close(1)
    time.sleep(60)
for line in sys.stdin:
    if json.loads(line)["type"] == "stop":
        (root / "stop").touch()
        if mode == "hung-worker":
            time.sleep(60)
        else:
            if mode == "slow-worker":
                time.sleep(3.3)
            (root / "released").touch()
            if mode == "job-fallback":
                # E-94 can only use taskkill while the root of this tree still exists.
                time.sleep(60)
        break
# Deliberately leave the descendant alive. Closing the worker job must remove it.
'''

BLOCKED_SERVER = '''
import threading
import logging
import json
import subprocess
import sys
from pathlib import Path
from localdarts.live.bridge import LiveBridge
from localdarts.server.__main__ import main

mode = sys.argv[-1].split("=", 1)[-1]
if mode == "spawn-gap":
    from localdarts.live.windows_job import WindowsWorkerJob

    def block_before_attach(self, proc):
        root = Path(sys.argv[-2].split("=", 1)[1])
        (root / "worker-launcher.pid").write_text(str(proc.pid))
        threading.Event().wait()
    WindowsWorkerJob.attach_and_resume = block_before_attach
elif mode == "logging-lock":
    def stop(self, **kwargs):
        with logging._lock:
            root = Path(sys.argv[-2].split("=", 1)[1])
            (root / "logging-lock-held").touch()
            threading.Event().wait()
    LiveBridge.stop = stop
elif mode in ("job-fallback", "fallback-hard", "fallback-closed-stdout"):
    from localdarts.live.windows_job import WindowsWorkerJob

    def deny(*args):
        raise PermissionError(13, "simulierte Windows-Job-Beschränkung")
    WindowsWorkerJob._attach = deny
    if mode == "fallback-closed-stdout":
        from localdarts.live import bridge

        bridge._Run._write = lambda self: threading.Event().wait()
        original_shut_down = bridge._shut_down

        def observe_finish(*args, **kwargs):
            root = Path(sys.argv[-2].split("=", 1)[1])
            (root / "finishing").touch()
            return original_shut_down(*args, **kwargs)
        bridge._shut_down = observe_finish
    original_run = subprocess.run

    def observe_taskkill(command, **kwargs):
        if Path(command[0]).name.lower() == "taskkill.exe":
            root = Path(sys.argv[-2].split("=", 1)[1])
            (root / "taskkill.json").write_text(json.dumps(command[1:]))
        return original_run(command, **kwargs)
    subprocess.run = observe_taskkill
    if mode == "fallback-hard":
        LiveBridge.stop = lambda self, **_: threading.Event().wait()
else:
    LiveBridge.stop = lambda self, **_: threading.Event().wait()
    threading.Thread(target=threading.Event().wait).start()
main()
'''


@pytest.mark.parametrize("target,event,mode", [
    ("server", "ctrl-c", "manual"),
    ("server", "close", "manual"),
    ("server", "close", "close-worker"),
    ("server", "break", "venv-manual"),
    ("server", "break", "slow-worker"),
    ("server", "break", "hung-worker"),
    ("server", "break", "blocked-server"),
    ("server", "break", "logging-lock"),
    ("server", "break", "spawn-gap"),
    ("server", "break", "job-fallback"),
    ("server", "break", "fallback-hard"),
    ("server", "break", "fallback-closed-stdout"),
    ("powershell", "ctrl-c", "manual"),
    ("powershell", "ctrl-c", "live-worker"),
    ("powershell", "break", "manual"),
    ("powershell", "break", "browser-wait"),
    ("powershell", "ctrl-c", "before-start"),
    ("powershell", "break", "before-start"),
    ("powershell", "break", "python-startup"),
    ("powershell", "break", "python-startup-hung"),
])
def test_shutdown_from_console(tmp_path, target, event, mode):
    (tmp_path / "fake_worker.py").write_text(FAKE_WORKER, encoding="utf-8")
    (tmp_path / "blocked_server.py").write_text(BLOCKED_SERVER, encoding="utf-8")
    result = runpy.run_path(str(PROBE))["run_probe"](tmp_path, target, event, mode)
    assert result["exit"] == (0xC000013A if event == "close" else 130) and result["elapsed"] < 5, result
    assert not result["alive"] and result["active"] == 0, result
    if mode in ("manual", "venv-manual", "browser-wait", "slow-worker", "close-worker", "job-fallback", "live-worker"):
        assert "Application shutdown complete." in result["log"], result
    if mode in ("slow-worker", "hung-worker", "close-worker", "job-fallback", "live-worker"):
        assert result["stop"], result
        assert result["released"] == (mode != "hung-worker"), result
    if mode in ("hung-worker", "blocked-server", "spawn-gap"):
        assert "Stoppfrist" in result["log"], result
    if mode in ("job-fallback", "fallback-hard", "fallback-closed-stdout"):
        assert "Live-Server startet ohne Job-Objekt" in result["log"], result
        assert "Live-Worker startet ohne Job-Objekt" in result["log"], result
        pid_file = "worker.pid" if mode == "fallback-closed-stdout" else "worker-launcher.pid"
        launcher = (tmp_path / pid_file).read_text()
        assert json.loads((tmp_path / "taskkill.json").read_text()) == ["/T", "/F", "/PID", launcher]
    if mode == "logging-lock":
        assert (tmp_path / "logging-lock-held").exists(), result
    if mode in ("before-start", "python-startup", "python-startup-hung"):
        assert not (tmp_path / "started").exists(), result
    elif target == "powershell":
        assert "Beenden: Strg+C oder Fenster schließen" in result["log"]
        log_file, = (tmp_path / "logs").glob("server-*.log")
        assert "Application shutdown complete." in log_file.read_text(encoding="utf-8-sig")
