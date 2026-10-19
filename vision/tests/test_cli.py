"""Kommandozeile: Argumente, Datenverzeichnis, record/info/verify/replay, Abbruch."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from fake_camera import FakeCapture, FakeFactory
from helpers import THREE_CAMS, read_json, read_lines, write_json, write_lines
from localdarts_vision import cli
from localdarts_vision.cli import ENV_DATA_DIR, ConfigError, main, parse_camera_arg, resolve_data_dir


@pytest.fixture
def env_data_dir(tmp_path, monkeypatch):
    root = tmp_path / "daten"
    monkeypatch.setenv(ENV_DATA_DIR, str(root))
    return root


def _record(argv, captures):
    return main(["record", *argv], capture_factory=FakeFactory(captures))


def _only_session(root):
    sessions = [p for p in root.iterdir() if p.is_dir()]
    assert len(sessions) == 1
    return sessions[0]


# --- Argumente und Datenverzeichnis -------------------------------------------------------

@pytest.mark.parametrize("value, position, expected", [
    ("cam_a=0", 0, ("cam_a", 0)),
    ("links=3", 0, ("links", 3)),
    ("2", 1, ("cam_b", 2)),
])
def test_parse_camera_arg(value, position, expected):
    assert parse_camera_arg(value, position) == expected


@pytest.mark.parametrize("value", ["cam_a=", "Cam=0", "cam_a=x", "cam_a=-1", "=0", "con=0"])
def test_parse_camera_arg_rejects_invalid(value):
    with pytest.raises(ConfigError):
        parse_camera_arg(value, 0)


def test_cli_data_dir_has_priority_over_environment(tmp_path):
    env = {ENV_DATA_DIR: str(tmp_path / "env")}
    assert resolve_data_dir(str(tmp_path / "cli"), env) == (tmp_path / "cli").resolve()
    assert resolve_data_dir(None, env) == (tmp_path / "env").resolve()


@pytest.mark.parametrize("env", [{}, {ENV_DATA_DIR: ""}, {ENV_DATA_DIR: "   "}])
def test_missing_data_dir_is_a_clear_error(env):
    with pytest.raises(ConfigError, match=ENV_DATA_DIR):
        resolve_data_dir(None, env)


def test_record_without_data_dir_exits_with_message(monkeypatch, capsys):
    monkeypatch.delenv(ENV_DATA_DIR, raising=False)
    assert _record(["--frames", "1"], {0: FakeCapture()}) == 2
    assert "Kein Datenverzeichnis" in capsys.readouterr().err


def test_record_refuses_data_dir_inside_git_repository(tmp_path, capsys):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    target = tmp_path / "repo" / "data"
    assert _record(["--frames", "1", "--data-dir", str(target)], {0: FakeCapture()}) == 2
    assert "Git-Repository" in capsys.readouterr().err
    assert not target.exists()
    assert _record(["--frames", "1", "--data-dir", str(target), "--allow-inside-git"],
                   {0: FakeCapture()}) == 0


@pytest.mark.parametrize("argv", [
    [],                                          # weder --duration noch --frames
    ["--duration", "1", "--frames", "2"],        # beides
    ["--frames", "1", "--backend", "foo"],
    ["--frames", "1", "--png-compression", "10"],
])
def test_invalid_record_arguments_exit_with_usage_error(argv, env_data_dir):
    with pytest.raises(SystemExit) as exc:
        _record(argv, {0: FakeCapture()})
    assert exc.value.code == 2


@pytest.mark.parametrize("argv", [
    ["--frames", "0"],
    ["--duration", "-1"],
    ["--frames", "1", "--width", "0"],                 # Höhe ohne Breite
    ["--frames", "1", "--fourcc", "MJPEG"],
    ["--frames", "1", "--camera", "cam_a=0", "--camera", "cam_a=1"],
    ["--frames", "1", "--buffer-frames", "0"],
])
def test_invalid_record_values_exit_with_config_error(argv, env_data_dir, capsys):
    assert _record(argv, {0: FakeCapture(), 1: FakeCapture()}) == 2
    assert capsys.readouterr().err.startswith("Fehler:")


# --- record -------------------------------------------------------------------------------

def test_record_writes_verified_session_and_reports_parameters(env_data_dir, capsys):
    factory = FakeFactory({0: FakeCapture(), 1: FakeCapture(), 2: FakeCapture()})
    code = main(["record", "-c", "cam_a=0", "-c", "cam_b=1", "-c", "cam_c=2", "--frames", "8",
                 "--backend", "avfoundation", "--notes", "Test", "--quiet"],
                capture_factory=factory)
    out = capsys.readouterr()
    assert code == 0, out.err
    session = _only_session(env_data_dir)
    meta = read_json(session / "session.json")
    assert meta["status"] == "complete" and meta["notes"] == "Test"
    assert [c["id"] for c in meta["cameras"]] == list(THREE_CAMS)
    assert meta["cameras"][0]["requested"] == {"width": 1280, "height": 720, "fps": 30.0,
                                               "fourcc": "MJPG", "backend": "avfoundation"}
    assert meta["capture"]["stop_reason"] == "frame_limit"
    assert "sequence_digest" in meta
    assert [d for d, _ in factory.calls] == [0, 1, 2]
    assert "angefordert: 1280×720, 30 fps, FourCC MJPG" in out.err
    assert "erstes Bild: 16×12" in out.err
    assert "Status: complete" in out.out and "cam_b: 8 Frames (8 ok" in out.out
    assert main(["verify", str(session)]) == 0


def test_record_dshow_requests_fourcc_last_and_stores_set_results_in_order(env_data_dir,
                                                                          capsys):
    import cv2  # noqa: PLC0415

    cap = FakeCapture(size_resets_fourcc=cv2.VideoWriter_fourcc(*"YUY2"))
    assert _record(["--frames", "2", "--backend", "dshow", "-q"], {0: cap}) == 0
    assert [prop for prop, _ in cap.set_calls] == [
        cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FPS, cv2.CAP_PROP_FOURCC]
    cam = read_json(_only_session(env_data_dir) / "session.json")["cameras"][0]
    assert cam["requested"] == {"width": 1280, "height": 720, "fps": 30.0, "fourcc": "MJPG",
                                "backend": "dshow"}
    assert list(cam["parameters"]["set_accepted"]) == ["width", "height", "fps", "fourcc"]
    assert cam["parameters"]["reported"]["fourcc"] == "MJPG"
    assert cam["width"] == 16  # tatsächliche Bildgröße, nicht die angeforderte
    assert "gemeldet:    1280×720, 30 fps, FourCC MJPG" in capsys.readouterr().err


def test_record_without_digest(env_data_dir):
    assert _record(["--frames", "2", "--no-digest", "-q"], {0: FakeCapture()}) == 0
    assert "sequence_digest" not in read_json(_only_session(env_data_dir) / "session.json")


def test_record_with_missing_camera_fails_without_creating_session(env_data_dir, capsys):
    assert _record(["--frames", "2", "-c", "cam_a=5"], {0: FakeCapture()}) == 1
    err = capsys.readouterr().err
    assert "nicht geöffnet" in err and "Hinweis" in err
    assert not env_data_dir.exists() or not any(env_data_dir.iterdir())


def test_record_camera_failure_gives_aborted_but_readable_session(env_data_dir, capsys):
    cap = FakeCapture(fail_from=4)
    assert _record(["--duration", "10", "-q"], {0: cap}) == 1
    session = _only_session(env_data_dir)
    assert read_json(session / "session.json")["status"] == "aborted"
    assert "Lesefehler" in capsys.readouterr().err
    assert cap.release_calls == 1
    assert main(["verify", str(session)]) == 0  # Daten konsistent, nur Warnung


def test_first_ctrl_c_stops_recording_cleanly(env_data_dir, capsys):
    def interrupt(n):
        if n == 5:
            signal.raise_signal(signal.SIGINT)

    before = signal.getsignal(signal.SIGINT)
    cap = FakeCapture(on_read=interrupt, read_delay_s=0.002)
    assert _record(["--duration", "30", "-q"], {0: cap}) == 0
    assert signal.getsignal(signal.SIGINT) is before  # Handler wiederhergestellt
    meta = read_json(_only_session(env_data_dir) / "session.json")
    assert meta["status"] == "complete"
    assert meta["capture"]["stop_reason"] == "interrupted"
    assert cap.release_calls == 1
    assert "Strg+C" in capsys.readouterr().err


def test_second_ctrl_c_during_stop_raises_keyboard_interrupt(env_data_dir, monkeypatch):
    """Zweites Strg+C, während die Aufnahme noch geordnet beendet wird → sofortiger Abbruch."""
    original_stop = cli.LiveSource.stop

    def stop_and_interrupt(self, reason="stop_requested"):
        original_stop(self, reason)
        if reason == "interrupted":
            signal.raise_signal(signal.SIGINT)  # Standard-Handler ist jetzt wieder aktiv

    monkeypatch.setattr(cli.LiveSource, "stop", stop_and_interrupt)

    def interrupt(n):
        if n == 3:
            signal.raise_signal(signal.SIGINT)

    cap = FakeCapture(on_read=interrupt, read_delay_s=0.002)
    assert _record(["--duration", "30", "-q"], {0: cap}) == 130
    assert read_json(_only_session(env_data_dir) / "session.json")["status"] == "aborted"
    assert cap.release_calls == 1


# --- info / verify / replay ---------------------------------------------------------------

@pytest.fixture
def session(make_recording):
    session_dir, _ = make_recording(camera_ids=THREE_CAMS, num_frames=5, drops={"cam_c": [1]})
    return session_dir


@pytest.fixture
def live_session(env_data_dir):
    assert _record(["--frames", "6", "-q", "--session-id", "live1"],
                   {0: FakeCapture(fail_reads={3})}) == 0
    return env_data_dir / "live1"


def test_info_shows_metadata(session, capsys):
    assert main(["info", str(session)]) == 0
    out = capsys.readouterr().out
    assert "Sitzung:      test-session" in out
    assert "Status:       complete" in out
    assert "Kamera cam_c" in out and "Frames:       5 (4 ok, 1 fehlend)" in out
    assert "Übernahmezeitpunkt" in out


def test_info_of_live_session_shows_requested_reported_and_capture(live_session, capsys):
    assert main(["info", "live1"]) == 0  # Sitzungs-ID über LOCALDARTS_DATA_DIR
    out = capsys.readouterr().out
    assert "Angefordert:  1280×720, 30 fps, FourCC MJPG" in out
    assert "Gemeldet:" in out and "kein Nachweis" in out
    assert "Lesefehler 1" in out
    assert "Prüfsumme:    vorhanden" in out


def test_info_json_outputs_session_json(session, capsys):
    assert main(["info", str(session), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["session_id"] == "test-session"


def test_info_of_unreadable_session(session, capsys):
    (session / "session.json").write_text("{", encoding="utf-8")
    assert main(["info", str(session)]) == 1
    assert "nicht lesbar" in capsys.readouterr().err


def test_unknown_session_is_usage_error(tmp_path, capsys):
    assert main(["verify", str(tmp_path / "gibt-es-nicht")]) == 2
    assert "nicht gefunden" in capsys.readouterr().err


def test_verify_ok_and_corrupted(session, capsys):
    assert main(["verify", str(session)]) == 0
    assert "OK:" in capsys.readouterr().out
    png = session / "cam_b" / "00000003.png"
    png.write_bytes(png.read_bytes()[:-20])
    assert main(["verify", str(session)]) == 1
    out = capsys.readouterr().out
    assert "FEHLER:" in out and "00000003.png" in out and "Prüfung fehlgeschlagen" in out


def test_verify_detects_manipulated_live_recording(live_session, capsys):
    assert main(["verify", str(live_session)]) == 0
    assert "Prüfsumme stimmt" in capsys.readouterr().out
    meta = read_json(live_session / "session.json")
    meta["capture"]["cameras"]["cam_a"]["delivered"]["ok"] += 1
    write_json(live_session / "session.json", meta)
    assert main(["verify", str(live_session)]) == 1
    assert "Erfassung meldet" in capsys.readouterr().out


def test_verify_incomplete_session_requires_flag(session, capsys):
    meta = read_json(session / "session.json")
    meta["status"] = "recording"
    write_json(session / "session.json", meta)
    assert main(["verify", str(session)]) == 1
    assert main(["verify", str(session), "--allow-incomplete"]) == 0


def test_replay_without_window_reports_counts_and_order(session, capsys):
    assert main(["replay", str(session), "--list", "--tolerance-ms", "5"]) == 0
    out = capsys.readouterr().out
    assert "cam_c: 5 Frames wiedergegeben (4 ok, 1 fehlend)" in out
    assert "Bildnummern je Kamera lückenlos" in out
    assert "Prüfsumme: nicht gespeichert" in out
    assert "Frame-Sätze (Toleranz 5 ms): 5, davon vollständig 4" in out
    frame_lines = [line for line in out.splitlines() if line.strip().endswith(("ok", "missing"))
                   and " ms " in line]
    times = [float(line.split()[0]) for line in frame_lines]
    assert len(frame_lines) == 15 and times == sorted(times)


def test_replay_of_live_session_confirms_digest(live_session, capsys):
    assert main(["replay", str(live_session)]) == 0
    out = capsys.readouterr().out
    assert "cam_a: 6 Frames wiedergegeben (5 ok, 1 fehlend)" in out
    assert "Prüfsumme: identisch zur Aufnahme" in out


def test_replay_detects_changed_timestamps(live_session, capsys):
    index = live_session / "cam_a" / "frames.csv"
    lines = read_lines(index)
    idx, status, t_mono, t_rel, file = lines[2].split(",")
    lines[2] = ",".join([idx, status, str(int(t_mono) + 1), str(int(t_rel) + 1), file])
    write_lines(index, lines)  # LF wie im Format v1; write_text() schriebe unter Windows CRLF
    assert main(["replay", str(live_session)]) == 1
    assert "Prüfsumme weicht ab für cam_a" in capsys.readouterr().out


def test_replay_of_corrupted_image_fails(session, capsys):
    (session / "cam_a" / "00000002.png").write_bytes(b"")
    assert main(["replay", str(session)]) == 1
    assert "00000002.png" in capsys.readouterr().err


def test_replay_rejects_invalid_options(session):
    assert main(["replay", str(session), "--speed", "0"]) == 2
    assert main(["replay", str(session), "--tolerance-ms", "-1"]) == 2


def test_module_entry_point_shows_help():
    src = Path(cli.__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(src)}
    result = subprocess.run([sys.executable, "-m", "localdarts_vision", "--help"],
                            capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 0
    assert "record" in result.stdout and "replay" in result.stdout
