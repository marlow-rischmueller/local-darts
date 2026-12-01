"""HW2-Auswertung mit Mini-Ereignisspeicher und echtem Journalformat."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
import hw2_auswertung as hw2


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def journal(source, run, messages):
    path = source / "captures" / run / "events.jsonl"
    path.parent.mkdir(parents=True)
    previous = None
    with path.open("wb") as stream:
        for seq, (at, direction, message) in enumerate(messages, 1):
            line = (json.dumps(dict(at=at, direction=direction, message=message,
                                    event_seq=seq, prev_sha256=previous)) + "\n").encode()
            stream.write(line)
            previous = hashlib.sha256(line).hexdigest()


@pytest.fixture
def mini(tmp_path):
    source, plan, out = (tmp_path / name for name in ("live501", "pruefmenge.json", "ausgabe"))
    export = source / "app/confirmations/m.json"
    start = 1_800_000_000
    events = []

    def event(kind, at=None, command=None, match="m", **data):
        events.append((match, len(events) + 1, kind, at if at is not None else start,
                       command or f"c{len(events)}", json.dumps(data)))

    def dart(visit, slot, segment, seq=None, run=1, ordinal=None):
        visit_id = f"v{visit:04}"
        dart_id = f"{visit_id}-d{ordinal or slot}"
        event("DART_RECORDED", start + (seq or 0), f"live:boot:{run}:{seq}" if seq else None,
              dart_id=dart_id, visit_id=visit_id, slot=slot, segment=segment,
              source="AUTOMATISCH" if seq else "MANUELL")
        return dart_id

    event("MATCH_STARTED", start - 100, match="z-older")
    event("MATCH_STARTED")
    good = dart(1, 1, "D2", 1)
    fixed = dart(1, 2, "S12", 2)
    event("DART_CORRECTED", dart_id=fixed, segment="T12")
    phantom = dart(1, 3, "S14", 3)
    event("DART_REMOVED", dart_id=phantom)
    manual = dart(1, 3, "S9", ordinal=4)
    event("VISIT_FINALIZED", visit_id="v0001")
    event("BOARD_OBSERVED", start + 5, "live:boot:1:4", board="UNBEKANNT",
          visit_id="v0002", evidence="lichtaenderung")
    event("BOARD_OBSERVED", start + 6, "live:boot:1:end", board="UNBEKANNT", visit_id="v0002")
    bouncer = dart(2, 1, "MISS", 7, run=2)
    open_dart = dart(2, 2, "BULL", 8, run=2)
    event("VISIT_FINALIZED", visit_id="v0002")

    write_json(plan, {"durchgänge": [
        {"durchgang": 2, "spieler": "B", "ziele": ["AUSSERHALB:Zahlenring", "BULL", "FREI"]},
        {"durchgang": 1, "spieler": "A", "ziele": ["S20", "DRAHT:T12", "S9"]},
    ]})
    write_json(export, {"match_id": "m", "match": {"started_at": start}, "darts": [
        {"dart_id": good, "verdict": "richtig", "confirmed_field": "D2", "dart_rev": 3},
        {"dart_id": fixed, "verdict": "richtig", "confirmed_field": "T12", "dart_rev": 5},
        {"dart_id": manual, "verdict": "richtig", "confirmed_field": "S9", "dart_rev": 8},
        {"dart_id": bouncer, "verdict": "offen", "bouncer": True, "final_field": "MISS", "dart_rev": 12},
        {"dart_id": open_dart, "verdict": "offen", "dart_rev": 13},
    ]})
    with sqlite3.connect(source / "app/localdarts.db", autocommit=False) as con:
        con.execute("CREATE TABLE events (match_id, seq, type, at, command_id, data_json)")
        con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?)", events)
    con.close()

    def bind(run, visit, at):
        return (at, "input", dict(type="reset_visit", binding=2, context=dict(
            match_id="m", visit_id=visit, command_prefix=f"live:boot:{run}:")))

    journal(source, "run-a", [
        bind(1, "v0001", start),
        (start + .9, "output", dict(type="dart", binding=2, seq=1, segment="D2",
                                     image_at="2027-01-15T07:59:59.750Z")),
        (start + 1.9, "output", dict(type="dart", binding=2, seq=2, segment="S12",
                                      image_at="2027-01-15T08:00:01.500Z")),
        (start + 2.9, "output", dict(type="dart", binding=2, seq=3, segment="S14")),
        bind(1, "v0002", start + 4),
        (start + 4.9, "output", dict(type="board", binding=2, seq=4, board="UNBEKANNT",
                                      evidence="lichtaenderung")),
    ])
    journal(source, "run-b", [
        bind(2, "v0002", start + 6.5),
        (start + 6.9, "output", dict(type="dart", binding=2, seq=7, segment="MISS",
                                      image_at="2027-01-15T08:00:06.750Z")),
        (start + 7.9, "output", dict(type="dart", binding=2, seq=8, segment="BULL", capture_ref={
            "run_id": "run-b", "capture_id": "binding-2-seq-8", "binding": 2, "seq": 8})),
    ])
    write_json(source / "captures/run-b/binding-2-seq-8/capture.json", dict(
        run_id="run-b", capture_id="binding-2-seq-8", binding=2, seq=8, after_at=123.4,
        captured_at="2027-01-15T08:00:07.800Z",
        context=dict(match_id="m", visit_id="v0002", command_prefix="live:boot:2:")))
    return source, plan, out


def bytes_by_file(root):
    return {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def test_auswertung_klassifiziert_und_misst_nur_belegte_zeiten(mini):
    source, plan, out = mini
    before = bytes_by_file(source)
    report = hw2.auswerten(source, "letztes", plan, out)
    assert report["match_id"] == "m"
    assert json.loads((out / "auswertung.json").read_text(encoding="utf-8")) == report
    html = (out / "auswertung.html").read_text(encoding="utf-8")
    assert all(text in html for text in ("HW2", "DRAHT:T12", "NOT_RUN", "--bg: #141518"))
    assert bytes_by_file(source) == before
    assert report["quellen"]["unveraendert"] is True
    assert report["quellen"]["pruefmenge"]["sha256"] == hashlib.sha256(plan.read_bytes()).hexdigest()

    rows = report["darts"]
    slots = [row for row in rows if row["ziel"] is not None]
    assert [(row["durchgang"], row["slot"], row["klasse"]) for row in slots] == [
        (1, 1, "automatisch korrekt"), (1, 2, "korrigiert"), (1, 3, "nachgetragen-fehlend"),
        (2, 1, "Bouncer"), (2, 2, "NOT_RUN"), (2, 3, "NOT_RUN"),
    ]
    assert (slots[0]["ziel"], slots[0]["erkannt"], slots[0]["ground_truth"]) == ("S20", "D2", "D2")
    assert (slots[1]["erkannt"], slots[1]["ground_truth"]) == ("S12", "T12")
    assert (slots[2]["erkannt"], slots[2]["ground_truth"]) == (None, "S9")
    assert slots[3]["ground_truth"] == "MISS"
    assert slots[4]["ground_truth"] is None
    assert slots[4]["latenz"]["status"] == "NOT_RUN"
    assert slots[5]["latenz"]["status"] == "NOT_RUN"
    assert [row["klasse"] for row in rows if row["ziel"] is None] == ["Fehlbuchung"]
    assert report["zusammenfassung"]["klassen"]["automatisch korrekt"] == {"anzahl": 1, "quote": .2}
    assert report["zusammenfassung"]["zielarten"]["Draht"]["klassen"]["korrigiert"]["quote"] == 1
    assert report["zusammenfassung"]["zielarten"]["Bull"]["klassen"]["automatisch korrekt"]["quote"] is None
    latency = report["zusammenfassung"]["latenz"]
    assert (latency["anzahl"], latency["median_ms"], latency["p95_ms"], latency["max_ms"]) == (3, 500, 1250, 1250)
    timeline = report["ereignisse"]
    assert sum(item["art"] == "Sperre" and item["grund"] == "lichtaenderung" for item in timeline) == 1
    assert sum(item["art"] == "Worker-Neustart" for item in timeline) == 1


def test_fehlender_ereignisspeicher_liefert_keine_geschaetzte_latenz(mini):
    source, plan, out = mini
    (source / "app/localdarts.db").unlink()
    export = source / "app/confirmations/m.json"
    write_json(export, {"match_id": "m", "match": {"started_at": 1800000000}, "darts": [
        dict(dart_id="v0001-d1", visit_id="v0001", slot=1, source="AUTOMATISCH",
             detected_field="D2", final_field="D2", confirmed_field="D2", verdict="richtig",
             command_id="live:boot:1:1", recorded_at=1800000001),
    ]})
    report = hw2.auswerten(source, "letztes", plan, out)
    assert report["darts"][0]["klasse"] == "automatisch korrekt"
    assert report["darts"][0]["latenz"]["status"] == "NOT_RUN"
    assert report["zusammenfassung"]["latenz"]["status"] == "NOT_RUN"


def test_fehlender_export_laesst_nur_wirksame_korrekturen_als_ground_truth_zu(mini):
    source, plan, out = mini
    (source / "app/confirmations/m.json").unlink()
    report = hw2.auswerten(source, "m", plan, out)
    slots = [row for row in report["darts"] if row["ziel"] is not None]
    assert slots[0]["klasse"] == "NOT_RUN"
    assert slots[0]["ground_truth"] is None
    assert slots[1]["ground_truth"] == "T12"


def test_manifest_mit_expliziter_utc_bildzeit(mini):
    source, plan, out = mini
    path = source / "captures/run-b/binding-2-seq-8/capture.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    write_json(path, {**data, "after_at_utc": "2027-01-15T08:00:07.500Z"})
    report = hw2.auswerten(source, "m", plan, out)
    row = next(row for row in report["darts"] if row["dart_id"] == "v0002-d2")
    assert row["latenz"]["status"] == "REPLAY"
    assert row["latenz"]["ms"] == 500
    assert row["latenz"]["bildbeleg"] == "captures/run-b/binding-2-seq-8/capture.json"


def test_unklar_bleibt_nach_spaeterer_korrektur_ohne_ground_truth(mini):
    source, plan, out = mini
    path = source / "app/confirmations/m.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["darts"][1].update(verdict="unklar", confirmed_field=None, dart_rev=4)
    write_json(path, doc)
    report = hw2.auswerten(source, "m", plan, out)
    row = next(row for row in report["darts"] if row["dart_id"] == "v0001-d2")
    assert (row["ground_truth"], row["gebucht"], row["klasse"]) == (None, "T12", "NOT_RUN")


def test_fehlendes_journal_laesst_keine_latenz_zu(mini):
    source, plan, out = mini
    for path in (source / "captures").glob("*/events.jsonl"):
        path.unlink()
    report = hw2.auswerten(source, "m", plan, out)
    assert report["darts"][0]["klasse"] == "automatisch korrekt"
    assert report["darts"][0]["latenz"]["buchungsbeleg"]
    assert report["zusammenfassung"]["latenz"]["status"] == "NOT_RUN"


def test_quellveraenderung_verhindert_veroeffentlichung(mini, monkeypatch):
    source, plan, out = mini
    original = hw2.read_database_snapshot

    def changed(*args):
        result = original(*args)
        write_json(plan, {"durchgänge": []})
        return result

    monkeypatch.setattr(hw2, "read_database_snapshot", changed)
    with pytest.raises(ValueError, match="verändert"):
        hw2.auswerten(source, "m", plan, out)
    assert not (out / "auswertung.json").exists()
    assert not (out / "auswertung.html").exists()


@pytest.mark.replay
def test_vorhandene_live501_daten(tmp_path):
    value = os.environ.get("LOCALDARTS_LIVE501_DATA")
    if not value:
        pytest.skip("LOCALDARTS_LIVE501_DATA fehlt")
    source = Path(value)
    if not (source / "app/localdarts.db").is_file():
        pytest.skip("Kein Live501-Ereignisspeicher unter LOCALDARTS_LIVE501_DATA")
    exports = sorted(path for path in (source / "app/confirmations").glob("*.json")
                     if path.is_file())
    documents = [json.loads(path.read_text(encoding="utf-8")) for path in exports]
    candidates = [doc for doc in documents if any(dart.get("confirmed_field") and dart.get("capture")
                                                  for dart in doc["darts"])]
    if not candidates:
        pytest.skip("Kein Bestätigungsexport mit bestätigten Live-Captures")
    doc = max(candidates, key=lambda item: len(item["darts"]))
    # Nur die Schnittstellen prüfen. Die historischen Ziele sind unbekannt.
    visits = sorted({dart["visit_no"] for dart in doc["darts"] if dart["visit_no"] is not None})
    plan = tmp_path / "historisch-ohne-zielvorgabe.json"
    write_json(plan, {"durchgänge": [{"durchgang": visit, "ziele": ["FREI"] * 3} for visit in visits]})
    report = hw2.auswerten(source, doc["match_id"], plan, tmp_path / "out")
    assert report["quellen"]["unveraendert"] is True
    assert report["quellen"]["dateien"]["app/localdarts.db"]["sha256"]
    assert any(row["klasse"] == "automatisch korrekt" and row["ground_truth"] == row["erkannt"]
               for row in report["darts"])
    assert any(row["latenz"].get("journalbeleg") and row["latenz"].get("buchungsbeleg")
               for row in report["darts"])
