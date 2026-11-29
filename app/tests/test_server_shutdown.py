"""Windows console shutdown through the CLI and the operator script, with no cameras."""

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
print(json.dumps({"type": "hello", "protocol": 1}), flush=True)
for line in sys.stdin:
    if json.loads(line)["type"] == "stop":
        (root / "stop").touch()
        if mode == "hung-worker":
            time.sleep(60)
        else:
            time.sleep(3.3)
            (root / "released").touch()
        break
# Deliberately leave the descendant alive. Closing the worker job must remove it.
'''

BLOCKED_SERVER = '''
import threading
from localdarts.live.bridge import LiveBridge
from localdarts.server.__main__ import main
LiveBridge.stop = lambda self: threading.Event().wait()
threading.Thread(target=threading.Event().wait).start()
main()
'''


@pytest.mark.parametrize("target,event,mode", [
    ("server", "ctrl-c", "manual"),
    ("server", "break", "slow-worker"),
    ("server", "break", "hung-worker"),
    ("server", "break", "blocked-server"),
    ("powershell", "ctrl-c", "manual"),
    ("powershell", "break", "manual"),
])
def test_shutdown_from_console(tmp_path, target, event, mode):
    (tmp_path / "fake_worker.py").write_text(FAKE_WORKER, encoding="utf-8")
    (tmp_path / "blocked_server.py").write_text(BLOCKED_SERVER, encoding="utf-8")
    result = runpy.run_path(str(PROBE))["run_probe"](tmp_path, target, event, mode)
    assert result["exit"] not in (None, 0) and result["elapsed"] < 5, result
    assert not result["alive"], result
    if mode in ("manual", "slow-worker"):
        assert "Application shutdown complete." in result["log"], result
    if mode in ("slow-worker", "hung-worker"):
        assert result["stop"], result
        assert result["released"] == (mode == "slow-worker"), result
    if mode in ("hung-worker", "blocked-server"):
        assert "Stoppfrist" in result["log"], result
    if target == "powershell":
        assert "Beenden: Strg+C oder Fenster schlie" in result["log"]
        log_file, = (tmp_path / "logs").glob("server-*.log")
        assert "Application shutdown complete." in log_file.read_text(encoding="utf-8-sig")
