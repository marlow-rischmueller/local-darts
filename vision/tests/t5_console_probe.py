"""Isolated Windows console for the T5 subprocess tests in app and vision."""

import _winapi
import ctypes
import hashlib
import json
import os
import re
import runpy
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from ctypes import wintypes
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
CREATE_SUSPENDED = 4
SYNCHRONIZE = 0x00100000
BLOCKED_MODES = ("blocked-server", "logging-lock", "spawn-gap", "job-fallback", "fallback-hard",
                 "fallback-closed-stdout")

LAUNCH_PROBE = """
param($Source, $Bootstrap, $Python, $Root, $Mode)
$ErrorActionPreference = 'Stop'
Add-Type -Path $Source
$launcher = [LocalDartsConsoleProcess]::new()
try {
    if ($Mode -eq 'before-start') {
        New-Item -ItemType File -Path (Join-Path $Root 'launcher-ready') | Out-Null
        while (-not $launcher.CancellationRequested) { Start-Sleep -Milliseconds 10 }
    }
    $env:PYTHONPATH = $Root
    $env:T5_LAUNCH_PROBE = $Root
    $env:T5_LAUNCH_MODE = $Mode
    $code = $launcher.Run($Python, $Python, @($Bootstrap, (Join-Path $Root 'payload.py'),
        (Join-Path $Root 'started')))
    exit $code
} finally { $launcher.Dispose() }
"""

PYTHON_STARTUP = """
import _winapi
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

callback = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_ulong)(lambda event: event in (0, 1))
assert ctypes.windll.kernel32.SetConsoleCtrlHandler(callback, True)
# Simulate a control event missed by the child during interpreter startup.
hang = os.environ["T5_LAUNCH_MODE"] == "python-startup-hung"
if hang:
    subprocess.Popen([sys._base_executable, "-S", "-c", "import time; time.sleep(60)"],
                     creationflags=subprocess.CREATE_NO_WINDOW)
Path(os.environ["T5_LAUNCH_PROBE"], "launcher-ready").touch()
event = _winapi.OpenEventW(_winapi.SYNCHRONIZE, False, os.environ["LOCALDARTS_CONSOLE_CANCEL"])
_winapi.WaitForSingleObject(event, 10000)
_winapi.CloseHandle(event)
if hang:
    time.sleep(6)
"""

class JobAccounting(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int64) for name in ("user_time", "kernel_time", "period_user_time",
                                                    "period_kernel_time")] + [
        (name, wintypes.DWORD) for name in ("page_faults", "total", "active", "terminated")
    ]


def active_processes(job):
    query = job.kernel.QueryInformationJobObject
    query.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
    counts = JobAccounting()
    assert query(job.handle, 1, ctypes.byref(counts), ctypes.sizeof(counts), None)
    return counts.active


def run_probe(tmp_path, target, event, mode):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    result = subprocess.run(
        [sys._base_executable, __file__, sys.executable, str(tmp_path), target, event, mode],
        creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=startup,
        capture_output=True, timeout=35,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    return json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))


def wait_for(predicate, child):
    deadline = time.monotonic() + 16
    while child.poll() is None and time.monotonic() < deadline:
        if value := predicate():
            return value
        time.sleep(0.025)
    raise AssertionError(f"Target did not become ready (exit={child.poll()})")


def image_hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.glob("hw1/*/images/A1/*/*/*/*.png")}


def send_control(kernel, child, event):
    if event == "close":
        kernel.GetConsoleWindow.restype = wintypes.HWND
        window = kernel.GetConsoleWindow()
        assert window and kernel.FreeConsole()
        post_message = ctypes.WinDLL("user32", use_last_error=True).PostMessageW
        post_message.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        assert post_message(window, 0x10, 0, 0)  # WM_CLOSE on the isolated console
    else:
        assert kernel.GenerateConsoleCtrlEvent(1 if event == "break" else 0,
                                               child.pid if event == "break" else 0)


def script_checkout(tmp_path, python, name):
    """Run the real PowerShell scripts against an isolated project with test-only vision entry points."""
    root = tmp_path / "checkout"
    tools = root / "tools"
    tools.mkdir(parents=True)
    for file in (name, "LocalDarts.Common.ps1", "LocalDarts.ConsoleProcess.cs", "console_python.py"):
        shutil.copyfile(ROOT / "tools" / file, tools / file)
    vision = root / "vision"
    vision.mkdir()
    _winapi.CreateJunction(str(Path(python).parents[1].resolve()), str(vision / ".venv"))
    return root


def probe(python, tmp_path, target, event, mode):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handler = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_ulong)(lambda _: 1)
    assert kernel.SetConsoleCtrlHandler(None, False)
    assert kernel.SetConsoleCtrlHandler(handler, True)
    job_type = runpy.run_path(str(ROOT / "vision/src/localdarts_vision/recording/git_process.py"))["_WindowsJob"]
    job = job_type()
    data = tmp_path / "data"
    output = tmp_path / "console.log"
    env = {**os.environ, "LOCALDARTS_DATA_DIR": str(data), "PYTHONIOENCODING": "utf-8",
           "PYTHONUNBUFFERED": "1", "PYTHONPATH": str(ROOT / "app/src")}
    env.pop("__PYVENV_LAUNCHER__", None)
    env.pop("LOCALDARTS_VISION_PYTHON", None)
    tracked = {}
    child = None
    use_worker = mode in ("slow-worker", "hung-worker", "close-worker", "live-worker", *BLOCKED_MODES)
    startup_case = mode in ("before-start", "python-startup", "python-startup-hung")
    hw1 = target in ("hw1", "hw1-powershell")

    def track(name, pid):
        tracked[name] = _winapi.OpenProcess(SYNCHRONIZE, False, pid)

    def log():
        return output.read_text(encoding="utf-8", errors="replace")

    try:
        if hw1:
            env["PYTHONPATH"] = os.pathsep.join(map(str, (ROOT / "vision", ROOT / "vision/src",
                                                        ROOT / "vision/tests")))
            if target == "hw1-powershell":
                name = "Start-HwSitzung.ps1"
                root = script_checkout(tmp_path, python, name)
                (root / "vision/tools").mkdir()
                shutil.copyfile(tmp_path / "fake_hw1.py", root / "vision/tools/hw_sitzung.py")
                wrapper = tmp_path / "hw1-test.ps1"
                wrapper.write_text("function global:Get-CimInstance {}\n"
                                   "& $args[0] -DataRoot $args[1]\nexit $LASTEXITCODE\n", encoding="ascii")
                cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper),
                       str(root / "tools" / name), str(data)]
            else:
                env["__PYVENV_LAUNCHER__"] = python
                cmd = [sys._base_executable, str(tmp_path / "fake_hw1.py"), str(data)]
        else:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            if startup_case:
                wrapper = tmp_path / "prelaunch.ps1"
                wrapper.write_text(LAUNCH_PROBE, encoding="ascii")
                (tmp_path / "payload.py").write_text(
                    "from pathlib import Path\nimport sys\nPath(sys.argv[1]).touch()\n", encoding="ascii",
                )
                if mode != "before-start":
                    (tmp_path / "sitecustomize.py").write_text(PYTHON_STARTUP, encoding="ascii")
                cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper),
                       str(ROOT / "tools/LocalDarts.ConsoleProcess.cs"), str(ROOT / "tools/console_python.py"),
                       sys._base_executable, str(tmp_path), mode]
            elif target == "powershell":
                script = ROOT / "tools/Start-Live501.ps1"
                args = []
                if mode == "live-worker":
                    root = script_checkout(tmp_path, python, script.name)
                    (root / "app").mkdir()
                    _winapi.CreateJunction(str(Path(python).parents[1].resolve()), str(root / "app/.venv"))
                    _winapi.CreateJunction(str(ROOT / "app/src"), str(root / "app/src"))
                    package = root / "vision/src/localdarts_vision"
                    package.mkdir(parents=True)
                    (package / "__init__.py").touch()
                    worker = tmp_path / "fake_worker.py"
                    (package / "live.py").write_text(
                        f"import runpy, sys\nsys.argv = [{str(worker)!r}, {str(tmp_path)!r}, {mode!r}]\n"
                        f"runpy.run_path({str(worker)!r}, run_name='__main__')\n", encoding="utf-8",
                    )
                    calibration = tmp_path / "test-calibration"
                    for camera in ("S15", "S16", "S20"):
                        folder = calibration / camera
                        folder.mkdir(parents=True)
                        for name in ("board.json", "board_reference.png"):
                            (folder / name).touch()
                    script = root / "tools" / script.name
                    args = ["-Live", "-CalibrationDir", str(calibration)]
                cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                       str(script), "-Port", str(port), "-DataRoot", str(data),
                       "-LogDir", str(tmp_path / "logs"), *args]
                if mode == "browser-wait":
                    env["LOCALDARTS_TEST_HEALTH"] = "down"
                    cmd.append("-OpenBrowser")
            else:
                # Run the interpreter itself so CTRL_BREAK targets the CLI, independent of the
                # venv redirector's signal behavior. The worker still uses the venv redirector.
                interpreter = python if mode == "venv-manual" else sys._base_executable
                if interpreter != python:
                    env["__PYVENV_LAUNCHER__"] = python
                entry = (["-c", (tmp_path / "blocked_server.py").read_text(encoding="utf-8")]
                         if mode in BLOCKED_MODES else ["-m", "localdarts.server"])
                cmd = [interpreter, *entry, "--data-dir", str(data), "--port", str(port)]
                if use_worker:
                    worker_python = sys._base_executable if mode == "fallback-closed-stdout" else python
                    cmd += ["--live-worker-arg=" + value for value in
                            (worker_python, str(tmp_path / "fake_worker.py"), str(tmp_path), mode)]

        with output.open("wb") as out:
            flags = CREATE_SUSPENDED | (subprocess.CREATE_NEW_PROCESS_GROUP if event == "break" else 0)
            child = subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=out, stderr=out,
                                     creationflags=flags)
            job.attach_and_resume(child)
            if hw1:
                child.stdin.write(b"\n" if mode == "prompt" else b"\n\n\n")
                child.stdin.flush()
                marker = "Enter weiter" if mode == "prompt" else "noch   6 s"
                if target == "hw1-powershell":
                    wait_for((tmp_path / "writer-active").exists, child)
                else:
                    wait_for(lambda: marker in log(), child)
                before = image_hashes(data)
                assert before, "First attempt must have committed PNGs before the signal"
            elif startup_case:
                wait_for((tmp_path / "launcher-ready").exists, child)
            else:
                def healthy():
                    try:
                        with urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.25) as result:
                            return result.status == 200 and re.search(r"Started server process \[(\d+)\]", log())
                    except OSError:
                        return None

                server = wait_for(healthy, child)
                track("server", int(server[1]))
                if use_worker:
                    worker_processes = ("worker-launcher",) if mode == "spawn-gap" else (
                        "worker-launcher", "worker", "grandchild"
                    )
                    for name in worker_processes:
                        pid_file = tmp_path / f"{name}.pid"
                        pid = wait_for(lambda: pid_file.read_text() if pid_file.exists() else "", child)
                        track(name, int(pid))
                if mode == "fallback-closed-stdout":
                    wait_for((tmp_path / "finishing").exists, child)

            start = time.monotonic()
            limit = 13 if target == "hw1-powershell" else 2 if hw1 else 4.99
            send_control(kernel, child, event)
            try:
                code = child.wait(timeout=limit)
            except subprocess.TimeoutExpired:
                code = None
            alive = [name for name, handle in tracked.items()
                     if _winapi.WaitForSingleObject(handle, max(0, int((start + limit - time.monotonic()) * 1000)))
                     != _winapi.WAIT_OBJECT_0]
            active = active_processes(job)
            while active and code is not None and time.monotonic() < start + limit - 0.01:
                time.sleep(0.01)
                active = active_processes(job)
            result = {
                "exit": code, "elapsed": time.monotonic() - start, "log": log(), "alive": alive, "active": active,
                "stop": (tmp_path / "stop").exists(), "released": (tmp_path / "released").exists(),
            }
            if hw1:
                result.update(before=before, after=image_hashes(data))
            (tmp_path / "result.json").write_text(json.dumps(result), encoding="utf-8")
    finally:
        job.close()  # Auch bei einem fehlgeschlagenen Test den gesamten Test-Prozessbaum beenden.
        if child is not None:
            child.wait(timeout=5)
            child.stdin.close()
        for handle in tracked.values():
            _winapi.CloseHandle(handle)


if __name__ == "__main__":
    python, path, target, event, mode = sys.argv[1:]
    probe(python, Path(path), target, event, mode)
