"""T3: Server-Logging bei blockierter Ausgabe (SIMULIERT)."""

import io
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from localdarts.server import Settings, create_app, report
from localdarts.server.log_queue import start_server_logging
from test_live_bridge import wait_for
from test_server_support import make_client, new_match


class BlockingHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.entered = threading.Event()
        self.release = threading.Event()

    def emit(self, record):
        self.entered.set()
        self.release.wait()


@pytest.fixture
def start_logging(monkeypatch):
    root = logging.getLogger()
    uvicorn = logging.getLogger("uvicorn")
    uvicorn_error = logging.getLogger("uvicorn.error")
    original_levels = [(logger, logger.level) for logger in (root, uvicorn, uvicorn_error)]
    for logger, _ in original_levels:
        for attr in ("handlers", "propagate"):
            monkeypatch.setattr(logger, attr, getattr(logger, attr))

    def start(*handlers, capacity=10_000, log_file=None):
        root.handlers = list(handlers)
        root.setLevel(logging.INFO)
        return start_server_logging(capacity=capacity, log_file=log_file)

    try:
        yield start
    finally:
        for logger, level in original_levels:
            logger.setLevel(level)


def test_blocked_output_does_not_delay_export_or_request(tmp_path, monkeypatch, start_logging):
    blocked = BlockingHandler()
    listener = start_logging(blocked)

    def fail():
        raise RuntimeError("simulierter Fehler")

    try:
        app = create_app(Settings(data_dir=tmp_path))
        app.add_api_route("/log-test", fail, methods=["GET"])
        monkeypatch.setattr(report, "save_report", lambda *args, **kwargs: fail())
        with make_client(app) as client:
            mid = new_match(client)["match_id"]
            assert blocked.entered.wait(2)
            wait_for(lambda: app.state.matches.exports.status(mid)["report"] == "not_saved",
                     what="Exportstatus trotz blockierter Log-Ausgabe")

            responses = []
            request = threading.Thread(target=lambda: responses.append(client.get("/log-test")), daemon=True)
            request.start()
            try:
                request.join(0.5)
                assert not request.is_alive()
                assert responses[0].status_code == 500
            finally:
                blocked.release.set()
                request.join(2)
    finally:
        blocked.release.set()
        assert listener.stop()


def test_full_queue_discards_and_counts_without_writing_to_stderr(start_logging, capsys):
    output = io.StringIO()
    blocked = BlockingHandler()
    listener = start_logging(blocked, logging.StreamHandler(output), capacity=1)
    logger = logging.getLogger("localdarts.server")
    try:
        logger.error("erste Meldung")
        assert blocked.entered.wait(2)
        logger.error("wartende Meldung")
        logger.error("verworfene Meldung")
        assert listener.dropped == 1
        assert capsys.readouterr().err == ""
    finally:
        blocked.release.set()
        assert listener.stop()
    assert output.getvalue().splitlines()[:2] == ["erste Meldung", "wartende Meldung"]
    assert len(output.getvalue().splitlines()) == 3
    assert "1 Log-Eintrag" in output.getvalue().splitlines()[-1]


def test_listener_stop_is_bounded_even_with_a_full_queue(start_logging):
    blocked = BlockingHandler()
    listener = start_logging(blocked, capacity=1)
    try:
        logging.error("blockiert")
        assert blocked.entered.wait(2)
        logging.error("Warteschlange voll")
        # Der Wächter lässt auch eine fehlerhafte Implementierung mit unbefristetem Join zurückkehren.
        watchdog = threading.Timer(2, blocked.release.set)
        watchdog.start()
        try:
            start = time.monotonic()
            assert not listener.stop()
            assert time.monotonic() - start <= 1
        finally:
            watchdog.cancel()
    finally:
        blocked.release.set()
        assert listener.stop()


def test_logging_keeps_existing_targets_and_formats(start_logging, capsys):
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
    listener = start_logging(handler)
    try:
        logging.info("ausgefiltert")
        logging.getLogger("localdarts.server").error("Export %s", "A")
        logging.getLogger("uvicorn.error").info("Server %s", "bereit")
    finally:
        assert listener.stop()
    assert output.getvalue() == "ERROR [localdarts.server] Export A\n"
    assert capsys.readouterr().err == "INFO:     Server bereit\n"


def test_cli_exits_even_when_logging_handler_keeps_its_lock(tmp_path):
    script = """
import logging
import threading
import uvicorn
from localdarts.server.__main__ import main

entered = threading.Event()

class Blocked(logging.Handler):
    def emit(self, record):
        entered.set()
        threading.Event().wait()

logging.getLogger().addHandler(Blocked())

def run(self, *args, **kwargs):
    assert self.config.log_config is None
    logging.error('Ausgabe blockiert')
    assert entered.wait(2)

uvicorn.Server.run = run
main()
"""
    result = subprocess.run(
        [sys.executable, "-c", script, "--data-dir", str(tmp_path)],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
        capture_output=True, timeout=5,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")


def test_file_keeps_draining_after_console_blocks(start_logging, tmp_path):
    blocked = BlockingHandler()
    path = tmp_path / "server.log"
    listener = start_logging(blocked, log_file=path)
    try:
        logging.error("erste Meldung")
        assert blocked.entered.wait(2)
        logging.getLogger("uvicorn.error").error("zweite Meldung")
        logging.error("dritte Meldung")
        wait_for(lambda: "dritte Meldung" in path.read_text(encoding="utf-8"), what="Logdatei")
        assert "zweite Meldung" in path.read_text(encoding="utf-8")
    finally:
        blocked.release.set()
        assert listener.stop()


def test_cli_starts_with_console_logging_when_file_open_is_denied(tmp_path):
    path = tmp_path / "server.log"
    script = """
import logging
import sys
from localdarts.server import __main__ as cli

original_stderr = sys.stderr

def denied(handler):
    raise PermissionError(13, "simulierter Öffnungsfehler", handler.baseFilename)

def run(settings, *, log_config, shutdown):
    assert sys.stderr is original_stderr
    logging.getLogger("uvicorn.error").info("Serverstart erreicht")
    shutdown._warn("Notfallwarnung auf der Konsole")

logging.FileHandler._open = denied
cli.run = run
cli.main()
"""
    result = subprocess.run(
        [sys.executable, "-c", script, "--data-dir", str(tmp_path), "--log-file", str(path)],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
             "PYTHONIOENCODING": "utf-8"},
        capture_output=True, timeout=8,
    )
    stderr = result.stderr.decode("utf-8", errors="replace")
    assert result.returncode == 0, stderr
    assert str(path) in stderr and "simulierter Öffnungsfehler" in stderr
    assert "Serverstart erreicht" in stderr and "Notfallwarnung auf der Konsole" in stderr
    assert not path.exists()


def test_cli_saves_raw_stderr_and_uncaught_traceback(tmp_path):
    path = tmp_path / "server.log"
    script = """
import os
import sys
from localdarts.server import __main__ as cli

def fail(*args, **kwargs):
    os.write(2, b'raw stderr\\n')
    print('Python stderr', file=sys.stderr)
    raise RuntimeError('Unbehandelter Startfehler')

cli.run = fail
cli.main()
"""
    result = subprocess.run(
        [sys.executable, "-c", script, "--data-dir", str(tmp_path), "--log-file", str(path)],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
        capture_output=True, timeout=8,
    )
    assert result.returncode == 1, result.stderr.decode(errors="replace")
    saved = path.read_text(encoding="utf-8")
    for line in ("raw stderr", "Python stderr", "Traceback (most recent call last):",
                 "RuntimeError: Unbehandelter Startfehler"):
        assert line in saved


def test_file_write_error_uses_original_stderr_only(tmp_path):
    script = """
import logging
import sys
import threading
from pathlib import Path
from localdarts.server.log_queue import start_server_logging

attempts = []
entered = threading.Event()
repeated = threading.Event()

def broken_file(self, record):
    attempts.append(record.getMessage())
    if len(attempts) > 1:
        repeated.set()
        return
    try:
        raise OSError('simulierter Dateischreibfehler')
    except OSError:
        self.handleError(record)
    entered.set()

logging.FileHandler.emit = broken_file
listener = start_server_logging(log_file=Path(sys.argv[1]), capture_stderr=True)
logging.getLogger("uvicorn.error").error("originaler Eintrag")
assert entered.wait(2)
repeated.wait(0.4)
assert listener.stop()
assert attempts == ["originaler Eintrag"], attempts
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path / "server.log")],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
        capture_output=True, timeout=8,
    )
    stderr = result.stderr.decode(errors="replace")
    assert result.returncode == 0, stderr
    assert stderr.count("simulierter Dateischreibfehler") == 1, stderr
