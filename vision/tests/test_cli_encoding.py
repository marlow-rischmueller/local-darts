"""Ausgabe der Kommandozeile bei umgeleiteter Ausgabe (W-3, `docs/m1a/README.md` §15).

Unter Windows kodiert Python stdout/stderr bei Umleitung in eine Datei oder Pipe mit der
ANSI-Codepage (z. B. cp1252, Fehlerbehandlung `strict`). Die Tests bilden das mit einem strikten
cp1252-Strom nach (auf jedem Betriebssystem) und prüfen den echten Einstieg als Subprozess.
"""

import io
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from fake_camera import FakeCapture, FakeFactory
from helpers import fixed_wall_clock
from localdarts_vision import cli
from localdarts_vision.cli import main
from localdarts_vision.recording import SyntheticSource, record

NOTE = "Prüfung ≈ × – Ω"  # ≈ und Ω gibt es in cp1252 nicht, ×, – und ü schon
ESCAPE = re.compile(rb"\\u[0-9a-f]{4}")


def _cp1252_stream() -> io.TextIOWrapper:
    return io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict", newline="")


def _redirect(monkeypatch):
    """stdout/stderr wie bei Umleitung unter Windows; liefert eine Funktion → (out, err) als Bytes.

    Im Testkörper aufrufen: pytest setzt sys.stdout/sys.stderr zu Beginn der Testphase neu.
    """
    out, err = _cp1252_stream(), _cp1252_stream()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)

    def read() -> tuple[bytes, bytes]:
        out.flush()
        err.flush()
        return out.buffer.getvalue(), err.buffer.getvalue()

    return read


def _session(root: Path, notes: str) -> Path:
    source = SyntheticSource(("cam_a", "cam_b"), num_frames=5, drops={"cam_b": [2]})
    return record(source, root, session_id="s1", notes=notes, wall_clock=fixed_wall_clock,
                  sequence_digest=True)


@pytest.mark.parametrize("argv", [["info"], ["verify"], ["replay", "--list", "--tolerance-ms", "5"]])
def test_non_cp1252_characters_do_not_crash_redirected_output(tmp_path, monkeypatch, argv):
    session = _session(tmp_path / "Daten Ω", NOTE)  # auch im Pfad
    redirected = _redirect(monkeypatch)
    assert main([argv[0], str(session), *argv[1:]]) == 0
    out, _ = redirected()
    out.decode("cp1252")  # gültig kodiert
    if argv[0] == "info":
        assert "Prüfsumme:".encode("cp1252") in out
        assert "Notiz:        Prüfung \\u2248 × – \\u03a9".encode("cp1252") in out
    if argv[0] == "verify":
        assert b"OK: " in out and b"Daten \\u03a9" in out


def test_info_json_writes_session_json_bytes_unchanged(tmp_path, monkeypatch):
    session = _session(tmp_path, NOTE)
    redirected = _redirect(monkeypatch)
    assert main(["info", str(session), "--json"]) == 0
    out, _ = redirected()
    assert out == (session / "session.json").read_bytes()  # UTF-8, nicht cp1252
    assert NOTE.encode("utf-8") in out


def test_record_summary_with_non_cp1252_data_dir_does_not_crash(tmp_path, monkeypatch):
    redirected = _redirect(monkeypatch)
    root = tmp_path / "Daten Ω"
    factory = FakeFactory({0: FakeCapture()})
    assert main(["record", "--frames", "4", "--data-dir", str(root), "--session-id", "r1",
                 "--notes", NOTE], capture_factory=factory) == 0
    out, err = redirected()
    assert b"Status: complete" in out and b"Daten \\u03a9" in out
    assert b"Aufnahme l\xe4uft" in err  # cp1252


def test_fixed_texts_are_representable_in_cp1252(tmp_path, monkeypatch):
    """Eigene Texte kommen ohne Ersatzdarstellung aus; nur fremde Daten (Notiz, Pfad) brauchen sie."""
    redirected = _redirect(monkeypatch)
    root = tmp_path / "daten"
    factory = FakeFactory({0: FakeCapture(fail_reads={2}), 1: FakeCapture()})
    assert main(["record", "-c", "cam_a=0", "-c", "cam_b=1", "--frames", "6", "--data-dir",
                 str(root), "--session-id", "r1"], capture_factory=factory) == 0
    session = root / "r1"
    for argv in (["info", str(session)], ["verify", str(session)],
                 ["replay", str(session), "--list", "--tolerance-ms", "5"],
                 ["info", str(tmp_path / "gibt-es-nicht")]):
        main(argv)
    out, err = redirected()
    assert not ESCAPE.search(out), ESCAPE.findall(out)
    assert not ESCAPE.search(err), ESCAPE.findall(err)
    assert "Prüfsumme stimmt".encode("cp1252") in out
    assert b"ca. " in out and b"ca. " in err


def test_robust_output_streams_keeps_encoding_and_respects_other_handlers(monkeypatch):
    strict = _cp1252_stream()
    custom = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="replace")
    monkeypatch.setattr(sys, "stdout", strict)
    monkeypatch.setattr(sys, "stderr", custom)
    cli.robust_output_streams()
    assert (strict.encoding, strict.errors) == ("cp1252", "backslashreplace")
    assert custom.errors == "replace"  # bewusst gewählte Behandlung bleibt


@pytest.mark.parametrize("io_encoding", ["cp1252", None])
def test_module_entry_point_with_redirected_output(tmp_path, io_encoding):
    """Echter Prozess mit umgeleiteter Ausgabe (Pipe); None = Voreinstellung des Systems."""
    session = _session(tmp_path / "Daten Ω", NOTE)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env["PYTHONPATH"] = str(Path(cli.__file__).resolve().parents[1])
    if io_encoding:
        env["PYTHONIOENCODING"] = io_encoding
    for argv, exit_code, expected in ((["info", str(session)], 0, b"Notiz:"),
                                      (["verify", str(session)], 0, b"OK: "),
                                      (["info", "fehlt-Ω"], 2, b"")):
        result = subprocess.run([sys.executable, "-m", "localdarts_vision", *argv],
                                capture_output=True, env=env, timeout=60)
        assert b"Traceback" not in result.stderr, result.stderr
        assert result.returncode == exit_code
        assert expected in result.stdout
