"""SIMULIERT: Worker inklusive CaptureStore ohne Git-Prozesse starten."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from test_git_metadata import fake_git
from test_live_worker import calibration_dir, isolated, make_worker


def test_start_forbids_subprocess(monkeypatch, make_worker, tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("Unterprozess im Worker-Start")
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    worker = make_worker(extra_args=["--test-data-dir", str(tmp_path / "capture")])
    worker.arm()
    worker.wait_ready()
    assert worker.messages("hello")
    worker.send(type="stop")
    worker.finish()
    assert worker.code == 0
    manifest = next((tmp_path / "capture").glob("*/run.json"))
    metadata = json.loads(manifest.read_text())["git"]
    assert metadata is None or (metadata["source"] == "git_files" and "dirty" not in metadata)


def test_worker_deadline_with_hanging_git(fake_git, calibration_dir, tmp_path):
    # Own process, real CLI entry point through Worker, simulated frame source only.
    script = '''
import json, sys, time, subprocess, shutil
from pathlib import Path
from pytest import MonkeyPatch
from test_live_worker import Worker
# Windows CreateProcess does not apply PATHEXT to bare "git". Resolve the
# permitted .cmd fixture through PATH, also when exercising the old run() code.
native_run = subprocess.run
def path_run(argv, *args, **kwargs):
 if argv[0] == "git":
  argv = [shutil.which("git"), *argv[1:]]
 return native_run(argv, *args, **kwargs)
subprocess.run = path_run
patch = MonkeyPatch()
worker = Worker(patch, Path(sys.argv[1]), extra_args=["--test-data-dir", sys.argv[2]])
started = time.monotonic()
try:
 worker.start()
 worker.wait_for(lambda ms: any(m["type"] == "hello" for m in ms), "hello")
 hello = time.monotonic() - started
 worker.arm()
 worker.wait_ready()
 assert worker.messages("hello")
 elapsed = time.monotonic() - started
 print(json.dumps({"hello_seconds": hello, "ready_seconds": elapsed}), flush=True)
 assert hello < 3
 assert elapsed < 3
 worker.send(type="stop")
 worker.finish()
 assert worker.code == 0
finally:
 worker.close()
 patch.undo()
'''
    env = os.environ.copy()
    vision = Path(__file__).resolve().parents[1]
    env["PYTHONPATH"] = os.pathsep.join([str(vision / "src"), str(vision / "tests")])
    started = time.monotonic()
    out_path, err_path = tmp_path / "stdout", tmp_path / "stderr"
    with out_path.open("w") as out, err_path.open("w") as err:
        proc = subprocess.Popen([sys.executable, "-c", script, str(calibration_dir), str(tmp_path / "capture")],
                                env=env, stdout=out, stderr=err)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            print(f"Worker nach {time.monotonic() - started:.3f}s noch nicht bereit")
            raise
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(3)
    print(out_path.read_text())
    assert proc.returncode == 0, err_path.read_text()
    elapsed = time.monotonic() - started
    print(f"Prozessstart bis Bereitschaft und sauberem Ende: {elapsed:.3f}s")
    assert elapsed < 15
    assert not fake_git.exists(), "Worker hat Git gestartet"
