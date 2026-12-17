import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier

from localdarts.server.feedback import Feedback, FeedbackStore
from localdarts.server.__main__ import main


def test_appends_utf8_with_context_and_skips_damaged_lines(tmp_path):
    log = FeedbackStore(tmp_path, app_version="0.1.0")
    path = tmp_path / "feedback" / "feedback.jsonl"
    assert log.listing() == {"entries": [], "skipped": 0}
    assert not path.parent.exists()
    first = log.append(Feedback.model_validate({
        "kind": "wunsch", "text": "  Größere Schrift\nbitte  ", "context": {"page": "#/start"},
    }))
    with path.open("ab") as file:
        file.write(b'invalid\n[]\n{}\n\xff')
    second = log.append(Feedback.model_validate({
        "kind": "fehler", "text": "Dart fehlt", "context": {"page": "#/spiel/m1", "match_id": "m1"},
    }))
    entries = log.listing()
    assert entries["skipped"] == 4
    latest, earliest = entries["entries"]
    assert first != second
    assert earliest == {
        "id": first, "created_at": earliest["created_at"], "kind": "wunsch",
        "text": "Größere Schrift\nbitte", "context": {"page": "#/start", "app_version": "0.1.0"},
        "status": "neu",
    }
    assert datetime.fromisoformat(earliest["created_at"]).utcoffset() is not None
    assert latest["id"] == second
    assert latest["context"] == {"page": "#/spiel/m1", "match_id": "m1", "app_version": "0.1.0"}
    assert "Größere".encode() in path.read_bytes()


def test_concurrent_writes_complete_and_sync_under_lock(tmp_path, monkeypatch):
    log = FeedbackStore(tmp_path)
    path = tmp_path / "feedback" / "feedback.jsonl"
    start = Barrier(8)
    synced = []

    def sync(_fd):
        assert log._lock.locked()
        synced.append(json.loads(path.read_bytes().splitlines()[-1])["id"])

    monkeypatch.setattr("localdarts.server.feedback.os.fsync", sync)

    def append(i):
        start.wait(timeout=5)
        return log.append(Feedback.model_validate({
            "kind": "fehler", "text": f"{i} " + "🎯" * 1900, "context": {"page": "#/start"},
        }))

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = set(pool.map(append, range(8)))

    listing = log.listing()
    assert len(ids) == len(synced) == 8
    assert listing["skipped"] == 0
    assert [entry["id"] for entry in listing["entries"]] == synced[::-1]
    assert set(synced) == ids
    assert all(entry["context"] == {"page": "#/start"} for entry in listing["entries"])


def test_cli_reads_only_and_reports_damaged_lines(tmp_path, monkeypatch, capsys):
    log = FeedbackStore(tmp_path, app_version="0.1.0")
    entry_id = log.append(Feedback.model_validate({
        "kind": "fehler", "text": "Dart fehlt\nBitte prüfen", "context": {"page": "#/spiel/m1", "match_id": "m1"},
    }))
    path = tmp_path / "feedback" / "feedback.jsonl"
    with path.open("ab") as file:
        file.write(b'invalid\n')
    original = path.read_bytes()
    monkeypatch.setenv("LOCALDARTS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["localdarts.server", "feedback"])
    main()
    output = capsys.readouterr().out
    assert entry_id in output and "Fehler" in output and "Dart fehlt\n  Bitte prüfen" in output
    assert "Spiel m1" in output and "Version 0.1.0" in output and "Übersprungene Zeilen: 1" in output
    sys.argv.append("--json")
    main()
    assert json.loads(capsys.readouterr().out) == log.listing()
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path.parent]
