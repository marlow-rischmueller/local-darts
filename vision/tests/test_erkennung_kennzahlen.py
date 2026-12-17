"""Offline-Kennzahlen mit synthetischen Spiel-Events im Produktionsformat."""

from contextlib import closing
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from localdarts_vision.calibration.board import sector_point

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
import erkennung_kennzahlen as tool


TAG_1 = datetime.fromisoformat("2026-12-14T23:59:50+00:00").timestamp()
TAG_2 = TAG_1 + 20
TAG_3 = TAG_2 + 86400


def insert_events(db, match, ereignisse):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)", (
            (match, seq, typ, zeit, f"cmd-{seq}", json.dumps(daten))
            for seq, (typ, zeit, daten) in enumerate(ereignisse, 1)
        ))


@pytest.fixture
def db(tmp_path):
    db = tmp_path / "Spiel #1 & Daten.db"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("""CREATE TABLE events (
            match_id TEXT NOT NULL, seq INTEGER NOT NULL, type TEXT NOT NULL,
            at REAL NOT NULL, command_id TEXT NOT NULL, data_json TEXT NOT NULL,
            PRIMARY KEY (match_id, seq)
        )""")
    return db


def dart(dart_id, segment, position=None, *, zeit=TAG_1, source="AUTOMATISCH"):
    return ("DART_RECORDED", zeit, dict(dart_id=dart_id, segment=segment, source=source,
                                      position=position, uncertain=False))


def korrektur(dart_id, segment, position=None, *, zeit=TAG_2):
    return ("DART_CORRECTED", zeit, dict(dart_id=dart_id, segment=segment, position=position))


@pytest.fixture
def spiel_db(db):
    insert_events(db, "alpha-live", [
        ("MATCH_STARTED", TAG_1, {"rules_version": "x01-v1"}),
        ("CALIBRATION_BOUND", TAG_1, {"calibration": {"dir": "cal/alt", "sha256": "alt"}}),
        dart("nachbar", "S10", sector_point(10, 98.9)),
        dart("ring", "S10", sector_point(10, 97.9)),
        dart("reset", "S20", (0, 94.9)),
        dart("wiederhergestellt", "MISS", (0, 172.5)),
        dart("phantom", "S6"),
        ("CALIBRATION_BOUND", TAG_2, {"calibration": {"dir": "cal/neu", "sha256": "neu"}}),
        korrektur("nachbar", "S6", (0, 10)),
        korrektur("ring", "T10"),
        korrektur("reset", "D20"),
        # Replay nach seq, auch wenn ein Zeitstempel rückwärts springt.
        ("DART_CORRECTION_RESET", TAG_1, {"dart_id": "reset"}),
        korrektur("wiederhergestellt", "D25"),
        ("DART_REMOVED", TAG_2, {"dart_id": "wiederhergestellt"}),
        ("DART_RESTORED", TAG_2, {"dart_id": "wiederhergestellt"}),
        korrektur("phantom", "D6"),
        ("DART_REMOVED", TAG_2, {"dart_id": "phantom"}),
        dart("position", "S10", (10, 30), zeit=TAG_2),
        korrektur("position", "S10", (11, 30)),
        dart("selbes-feld", "D20", (0, 169.5), zeit=TAG_2),
        korrektur("selbes-feld", "D20"),
        dart("sb", "S25", (0, 11), zeit=TAG_2),
        dart("manuell", "S1", zeit=TAG_3, source="MANUELL"),
        dart("manuell-weg", "S20", zeit=TAG_3, source="MANUELL"),
        ("DART_REMOVED", TAG_3, {"dart_id": "manuell-weg"}),
        dart("bot", "S20", zeit=TAG_3, source="BOT"),
    ])
    insert_events(db, "beta-test", [
        ("MATCH_STARTED", TAG_2, {"rules_version": "cricket-v1"}),
        dart("b1", "D25", zeit=TAG_2),
        korrektur("b1", "MISS"),
    ])
    insert_events(db, "manual-only", [dart("m1", "S9", zeit=TAG_2, source="MANUELL")])
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("CREATE TABLE annotations (match_id TEXT, seq INTEGER, kind TEXT, data_json TEXT)")
        conn.executemany("INSERT INTO annotations VALUES (?, ?, 'session_meta', ?)", [
            ("beta-test", 2, '{"confirmation_mode":true}'),
            ("beta-test", 1, '{"confirmation_mode":false}'),
        ])
    return db


def bericht(db, out, *filter_args):
    assert tool.main(["--db", str(db), "--out", str(out), *filter_args]) == 0
    assert {datei.name for datei in out.iterdir()} == {"kennzahlen.json", "kennzahlen.md"}
    return json.loads((out / "kennzahlen.json").read_text(encoding="utf-8"))


def test_endzustaende_kennzahlen_und_bericht(spiel_db, tmp_path):
    vorher = sha256(spiel_db.read_bytes()).hexdigest()
    out = tmp_path / "berichte"
    ergebnis = bericht(spiel_db, out)
    assert ergebnis["datenstand"]["sha256"] == vorher == sha256(spiel_db.read_bytes()).hexdigest()
    assert ergebnis["datenstand"]["db_pfad"] == str(spiel_db.resolve())
    assert (ergebnis["datenstand"]["von_utc"], ergebnis["datenstand"]["bis_utc"]) == ("2026-12-14", "2026-12-16")
    assert ergebnis["status"] == "AKTUELLE_HARDWARE (Aufzeichnung), Auswertung offline"
    assert zaehler(ergebnis["gesamt"]) == [9, 3, 4, 1, 1, 1]
    assert ergebnis["gesamt"]["eingriffe_je_100_auto"] == pytest.approx(200 / 3)
    assert ergebnis["gesamt"]["wilson_95_feldkorrekturanteil"] == pytest.approx([0.18878, 0.73335], abs=0.00001)
    alpha, beta = ergebnis["pro_match"].values()
    assert set(ergebnis["pro_match"]) == {"alpha-live", "beta-test"}
    assert zaehler(alpha) == [8, 3, 3, 1, 1, 1]
    assert zaehler(beta) == [1, 0, 1, 0, 0, 0]
    assert (alpha["modus"], alpha["testmodus"]) == ("x01-v1", False)
    assert (beta["modus"], beta["testmodus"]) == ("cricket-v1", True)
    assert zaehler(ergebnis["pro_tag"]["2026-12-14"]) == [5, 1, 3, 0, 1, 0]
    assert zaehler(ergebnis["pro_tag"]["2026-12-15"]) == [4, 2, 1, 1, 0, 0]
    assert zaehler(ergebnis["pro_tag"]["2026-12-16"]) == [0, 0, 0, 0, 0, 1]
    assert ergebnis["pro_tag"]["2026-12-16"]["eingriffe_je_100_auto"] is None
    assert ergebnis["korrekturarten"] == {"Nachbarsektor": 1, "Ringwechsel gleicher Sektor": 1, "sonst": 2}
    assert ergebnis["trefferklassen"] == {
        "S": {"auto": 3, "korrigiert": 1}, "D": {"auto": 1, "korrigiert": 0},
        "T": {"auto": 1, "korrigiert": 1}, "SB": {"auto": 1, "korrigiert": 0},
        "DB": {"auto": 1, "korrigiert": 1}, "Außerhalb": {"auto": 1, "korrigiert": 1},
    }
    assert list(ergebnis["drahtnaehe_mm"]["feld_unveraendert"].values()) == [1, 0, 0, 2, 0, 0]
    assert list(ergebnis["drahtnaehe_mm"]["feld_korrigiert"].values()) == [1, 1, 1, 0, 0, 1]
    nachbar, ring, wiederhergestellt, beta_korrektur = ergebnis["feldkorrekturen"]
    assert (nachbar["auto"], nachbar["korrigiert"], nachbar["kalibrierordner"]) == ("S10", "S6", "cal/alt")
    assert nachbar["drahtabstand_mm"] == pytest.approx(0.5)
    assert nachbar["korrekturzeit_utc"].startswith("2026-12-15")
    assert ring["art"] == "Ringwechsel gleicher Sektor"
    assert wiederhergestellt["korrigiert"] == "D25"
    assert beta_korrektur["kalibrierordner"] is None
    md = (out / "kennzahlen.md").read_text(encoding="utf-8")
    for inhalt in (vorher, "Nutzerangaben", "S10 → S6", "cal/alt", ergebnis["status"], "66.67"):
        assert inhalt in md
    assert {pfad.name for pfad in tmp_path.iterdir()} == {spiel_db.name, out.name}


def zaehler(gruppe):
    return [gruppe[key] for key in ("auto", "feld_unveraendert", "feld_korrigiert", "nur_position_korrigiert",
                                    "entfernt", "nachgetragen")]


def test_filter_buchungstag_und_mehrere_praefixe(spiel_db, tmp_path):
    out = tmp_path / "berichte"
    ergebnis = bericht(spiel_db, out, "--since", "2026-12-15", "--match", "alph", "--match", "beta")
    assert zaehler(ergebnis["gesamt"]) == [4, 2, 1, 1, 0, 1]
    assert set(ergebnis["pro_match"]) == {"alpha-live", "beta-test"}
    assert set(ergebnis["pro_tag"]) == {"2026-12-15", "2026-12-16"}
    ergebnis = bericht(spiel_db, out, "--match", "beta")
    assert set(ergebnis["pro_match"]) == {"beta-test"}


def test_leere_db_ueber_cli(db, tmp_path):
    out = tmp_path / "leer"
    subprocess.run([sys.executable, "-B", tool.__file__, "--db", str(db), "--out", str(out)], check=True)
    ergebnis = json.loads((out / "kennzahlen.json").read_text(encoding="utf-8"))
    assert zaehler(ergebnis["gesamt"]) == [0] * 6
    assert ergebnis["gesamt"]["wilson_95_feldkorrekturanteil"] is None
    assert ergebnis["gesamt"]["eingriffe_je_100_auto"] is None
    assert ergebnis["datenstand"]["von_utc"] is None
    assert "keine einbezogenen Buchungen" in (out / "kennzahlen.md").read_text(encoding="utf-8")


def test_wal_db_ohne_nebenwirkungen(db, tmp_path):
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    vor = db.read_bytes()
    bericht(db, tmp_path / "wal-berichte")
    assert db.read_bytes() == vor
    assert sorted(pfad.name for pfad in tmp_path.iterdir()) == sorted((db.name, "wal-berichte"))


def test_db_mit_offenem_wal_wird_ueber_kopie_ausgewertet(db, tmp_path):
    """Nach hartem Serverende liegen Buchungen noch im WAL: sie zählen mit, die Quelle bleibt unverändert."""
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        with conn:
            conn.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)",
                         ("wal-match", 1, "DART_RECORDED", TAG_1, "cmd-1", json.dumps(
                             dict(dart_id="d1", segment="S20", source="AUTOMATISCH", position=[0, 100], uncertain=False))))
        wal = db.with_name(db.name + "-wal")
        assert wal.stat().st_size
        vorher = (db.read_bytes(), wal.read_bytes())
        assert tool.main(["--db", str(db), "--out", str(tmp_path / "berichte")]) == 0
        assert (db.read_bytes(), wal.read_bytes()) == vorher
    ergebnis = json.loads((tmp_path / "berichte" / "kennzahlen.json").read_text(encoding="utf-8"))
    assert ergebnis["gesamt"]["auto"] == 1
    assert "+-wal:" in ergebnis["datenstand"]["sha256"]


def test_ausgabe_darf_db_nicht_ueberschreiben(db, tmp_path, capsys):
    ziel = tmp_path / "kennzahlen.json"
    db.rename(ziel)
    vorher = ziel.read_bytes()
    with pytest.raises(SystemExit) as fehler:
        tool.main(["--db", str(ziel), "--out", str(tmp_path)])
    assert fehler.value.code == 1
    assert "verweist auf die Datenbank" in capsys.readouterr().err
    assert ziel.read_bytes() == vorher
