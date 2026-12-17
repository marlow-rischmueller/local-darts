"""Erkennungskennzahlen aus einer offline vorliegenden Spiel-DB berechnen.

Mit der Vision-Umgebung ausführen. Tagesgrenzen und --since beziehen sich auf
die UTC-Buchungszeit des Darts. Für seinen Endzustand zählt die ganze Historie.
"""
from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from hashlib import file_digest
import json
from math import sqrt
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from localdarts_vision.calibration.board import SEGMENT_ORDER, wire_distance_mm


STATUS = "AKTUELLE_HARDWARE (Aufzeichnung), Auswertung offline"
HINWEIS = "Korrekturen sind Nutzerangaben, keine unabhängige Wahrheit."
KLASSEN = ("S", "D", "T", "SB", "DB", "Außerhalb")
KORREKTURARTEN = ("Nachbarsektor", "Ringwechsel gleicher Sektor", "sonst")
DRAHTKLASSEN = ("0–1", "1–2", "2–3", "3–5", "> 5", "ohne Position")
ZAEHLER = ("auto", "feld_unveraendert", "feld_korrigiert", "nur_position_korrigiert", "entfernt", "nachgetragen")
REGELFELD = re.compile(r"[SDT](?:[1-9]|1[0-9]|20)")


@dataclass
class Dart:
    zeit: datetime
    ursprungssegment: str
    position: tuple[float, float] | None
    quelle: str
    kalibrierordner: str | None
    korrektur: tuple[datetime, str, tuple[float, float] | None] | None = None
    entfernt: bool = False

    @property
    def endsegment(self):
        return self.korrektur[1] if self.korrektur else self.ursprungssegment


@dataclass
class Match:
    modus: str | None = None
    testmodus: bool = False
    kalibrierordner: str | None = None
    darts: dict[str, Dart] = field(default_factory=dict)

    def ereignis(self, typ, zeit, daten):
        if typ == "MATCH_STARTED":
            self.modus = daten.get("rules_version", daten.get("mode", "x01-v1"))
            self.testmodus = bool(daten.get("test_mode", daten.get("confirmation_mode", False)))
        elif typ == "CALIBRATION_BOUND":
            self.kalibrierordner = daten["calibration"]["dir"]
        elif typ == "DART_RECORDED":
            self.darts[daten["dart_id"]] = Dart(
                zeit, daten["segment"], position(daten), daten["source"], self.kalibrierordner,
            )
        else:
            dart = self.darts[daten["dart_id"]]
            if typ == "DART_CORRECTED":
                dart.korrektur = (zeit, daten["segment"], position(daten))
            elif typ == "DART_CORRECTION_RESET":
                dart.korrektur = None
            else:
                dart.entfernt = typ == "DART_REMOVED"


def position(daten):
    wert = daten.get("position")
    return tuple(wert) if wert is not None else None


def zeit_utc(wert):
    if isinstance(wert, (int, float)):
        return datetime.fromtimestamp(wert, timezone.utc)
    zeit = datetime.fromisoformat(wert)
    if zeit.tzinfo is None:
        zeit = zeit.replace(tzinfo=timezone.utc)
    return zeit.astimezone(timezone.utc)


def datei_hash(pfad):
    with pfad.open("rb") as datei:
        return file_digest(datei, "sha256").hexdigest()


def quellen_hash(db):
    """SHA-256 über DB und, falls vorhanden, WAL/Journal (Reihenfolge fest)."""
    teile = [datei_hash(db)]
    for suffix in ("-wal", "-journal"):
        journal = db.with_name(db.name + suffix)
        if journal.exists() and journal.stat().st_size:
            teile.append(f"{suffix}:{datei_hash(journal)}")
    return "+".join(teile)


def lese_matches(db, praefixe):
    # Die Quelle wird nie geöffnet: DB und WAL werden in einen Temp-Ordner kopiert, nur die Kopie wird gelesen.
    # So zählen auch Buchungen, die nach einem harten Serverende noch im WAL liegen.
    sha256 = quellen_hash(db)
    matches = {}
    with TemporaryDirectory(prefix="kennzahlen-db-") as ablage:
        kopie = Path(ablage) / "kopie.db"
        kopie.write_bytes(db.read_bytes())
        wal = db.with_name(db.name + "-wal")
        if wal.exists() and wal.stat().st_size:
            kopie.with_name("kopie.db-wal").write_bytes(wal.read_bytes())
        with closing(sqlite3.connect(kopie)) as conn:
            for match_id, typ, at, daten in conn.execute("""
                SELECT match_id, type, at, data_json FROM events
                WHERE type IN ('MATCH_STARTED', 'CALIBRATION_BOUND', 'DART_RECORDED', 'DART_CORRECTED',
                               'DART_CORRECTION_RESET', 'DART_REMOVED', 'DART_RESTORED')
                ORDER BY match_id, seq
            """):
                if not praefixe or match_id.startswith(praefixe):
                    if match_id not in matches:
                        matches[match_id] = Match()
                    matches[match_id].ereignis(typ, zeit_utc(at), json.loads(daten))

            # Der produktive Eventstore führt den Testmodus in Sitzungsannotationen.
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='annotations'").fetchone():
                for match_id, daten in conn.execute("""
                    SELECT match_id, data_json FROM annotations
                    WHERE kind='session_meta' ORDER BY match_id, seq
                """):
                    if match_id in matches:
                        matches[match_id].testmodus = bool(json.loads(daten).get("confirmation_mode", False))

    if quellen_hash(db) != sha256:
        raise ValueError("Die DB-Dateien haben sich während des Lesens geändert.")
    return matches, sha256


def trefferklasse(segment):
    if REGELFELD.fullmatch(segment):
        return segment[0]
    return {"S25": "SB", "D25": "DB", "MISS": "Außerhalb"}[segment]


def korrekturart(auto, ende):
    if REGELFELD.fullmatch(auto) and REGELFELD.fullmatch(ende):
        alt, neu = int(auto[1:]), int(ende[1:])
        if alt == neu:
            return "Ringwechsel gleicher Sektor"
        abstand = abs(SEGMENT_ORDER.index(alt) - SEGMENT_ORDER.index(neu))
        if auto[0] == ende[0] and abstand in (1, len(SEGMENT_ORDER) - 1):
            return "Nachbarsektor"
    return "sonst"


def wilson(korrigiert, auto):
    """Zweiseitiges 95-%-Wilson-Intervall auf der Anteilsskala 0 bis 1."""
    if not auto:
        return None
    z = 1.959963984540054
    anteil = korrigiert / auto
    nenner = 1 + z**2 / auto
    mitte = (anteil + z**2 / (2 * auto)) / nenner
    halbbreite = z * sqrt(anteil * (1 - anteil) / auto + z**2 / (4 * auto**2)) / nenner
    return [max(0.0, mitte - halbbreite), min(1.0, mitte + halbbreite)]


def auswerten(matches, db, sha256, seit, praefixe):
    pro_match = {}
    pro_tag = defaultdict(lambda: dict.fromkeys(ZAEHLER, 0))
    gesamt = dict.fromkeys(ZAEHLER, 0)
    klassen = {klasse: {"auto": 0, "korrigiert": 0} for klasse in KLASSEN}
    arten = dict.fromkeys(KORREKTURARTEN, 0)
    histogramm = {art: dict.fromkeys(DRAHTKLASSEN, 0) for art in ("feld_unveraendert", "feld_korrigiert")}
    korrekturen = []
    for match_id, match in matches.items():
        darts = [(dart_id, dart) for dart_id, dart in match.darts.items()
                 if seit is None or dart.zeit.date() >= seit]
        if not any(dart.quelle == "AUTOMATISCH" for _, dart in darts):
            continue
        pro_match[match_id] = {"modus": match.modus, "testmodus": match.testmodus, **dict.fromkeys(ZAEHLER, 0)}
        for dart_id, dart in darts:
            if dart.quelle == "AUTOMATISCH":
                status = auto_status(dart)
            elif dart.quelle == "MANUELL" and not dart.entfernt:
                status = "nachgetragen"
            else:
                continue
            tag = dart.zeit.date().isoformat()
            for gruppe in (gesamt, pro_match[match_id], pro_tag[tag]):
                gruppe[status] += 1
                gruppe["auto"] += dart.quelle == "AUTOMATISCH"

            if status in ("nachgetragen", "entfernt"):
                continue
            klasse = klassen[trefferklasse(dart.endsegment)]
            klasse["auto"] += 1
            if status not in histogramm:
                continue
            abstand = wire_distance_mm(*dart.position) if dart.position is not None else None
            index = bisect_left((1, 2, 3, 5), abstand) if abstand is not None else -1
            histogramm[status][DRAHTKLASSEN[index]] += 1
            if status == "feld_korrigiert":
                klasse["korrigiert"] += 1
                art = korrekturart(dart.ursprungssegment, dart.endsegment)
                arten[art] += 1
                korrekturen.append({
                    "match_id": match_id, "dart_id": dart_id, "buchungszeit_utc": dart.zeit.isoformat(),
                    "korrekturzeit_utc": dart.korrektur[0].isoformat(), "auto": dart.ursprungssegment,
                    "korrigiert": dart.endsegment, "art": art, "drahtabstand_mm": abstand,
                    "kalibrierordner": dart.kalibrierordner,
                })

    for gruppe in (gesamt, *pro_match.values(), *pro_tag.values()):
        auto, korrigiert = gruppe["auto"], gruppe["feld_korrigiert"]
        eingriffe = korrigiert + gruppe["entfernt"] + gruppe["nachgetragen"]
        gruppe["eingriffe_je_100_auto"] = 100 * eingriffe / auto if auto else None
        gruppe["wilson_95_feldkorrekturanteil"] = wilson(korrigiert, auto)
    return {
        "datenstand": {"db_pfad": str(db), "sha256": sha256, "von_utc": min(pro_tag, default=None),
                      "bis_utc": max(pro_tag, default=None), "seit_utc": seit.isoformat() if seit else None,
                      "match_praefixe": list(praefixe)},
        "status": STATUS, "hinweis": HINWEIS,
        "gesamt": gesamt, "pro_match": pro_match, "pro_tag": dict(sorted(pro_tag.items())),
        "trefferklassen": klassen, "korrekturarten": arten, "drahtnaehe_mm": histogramm,
        "feldkorrekturen": korrekturen,
    }


def auto_status(dart):
    if dart.entfernt:
        return "entfernt"
    if dart.ursprungssegment != dart.endsegment:
        return "feld_korrigiert"
    if dart.korrektur and dart.korrektur[2] is not None and dart.korrektur[2] != dart.position:
        return "nur_position_korrigiert"
    return "feld_unveraendert"


def md_wert(wert):
    if wert is None:
        return "–"
    return re.sub(r"([\\|`*_<>&~\[\]])", r"\\\1", str(wert)).replace("\r", " ").replace("\n", " ")


def tabelle(kopf, zeilen):
    return ["| " + " | ".join(kopf) + " |", "| " + " | ".join("---" for _ in kopf) + " |",
            *("| " + " | ".join(map(md_wert, zeile)) + " |" for zeile in zeilen)]


def kennzahlzeile(gruppe):
    quote = gruppe["eingriffe_je_100_auto"]
    intervall = gruppe["wilson_95_feldkorrekturanteil"]
    return [*(gruppe[key] for key in ZAEHLER), f"{quote:.2f}" if quote is not None else None,
            " bis ".join(f"{wert:.2%}" for wert in intervall) if intervall else None]


def markdown(bericht):
    stand = bericht["datenstand"]
    von, bis = stand["von_utc"], stand["bis_utc"]
    zeitraum = f"{von} bis {bis}" if von else "keine einbezogenen Buchungen"
    kopf = ["Auto", "Unverändert", "Feld korrigiert", "Nur Position", "Entfernt", "Nachgetragen",
            "Eingriffe je 100 Auto", "Wilson 95 % Feldkorrekturanteil"]
    return "\n".join([
        "# Erkennungskennzahlen", "", f"- DB-Datei: {md_wert(stand['db_pfad'])}",
        f"- SHA-256: `{stand['sha256']}`", f"- Zeitraum (UTC): {zeitraum}",
        f"- Buchungen ab (UTC): {md_wert(stand['seit_utc'])}",
        f"- Matchpräfixe: {md_wert(', '.join(stand['match_praefixe']) or 'alle')}",
        f"- Status: {bericht['status']}", "", bericht["hinweis"], "",
        "Die Auswertung gruppiert nach Buchungstag (UTC) und verwendet den Endzustand aus der gesamten Eventfolge. "
        "Einbezogen sind Matches mit automatischen Buchungen im Filterzeitraum. Der Testmodus gibt den letzten "
        "gespeicherten Stand an. Nachträge zählen, wenn sie im Endzustand vorhanden sind.", "",
        "## Gesamt", "", *tabelle(kopf, [kennzahlzeile(bericht["gesamt"])]), "",
        "## Je Match", "", *tabelle(["Match", "Modus", "Testmodus", *kopf], (
            [match_id, gruppe["modus"], "ja" if gruppe["testmodus"] else "nein", *kennzahlzeile(gruppe)]
            for match_id, gruppe in bericht["pro_match"].items()
        )), "", "## Je Tag (UTC)", "", *tabelle(["Tag", *kopf], (
            [tag, *kennzahlzeile(gruppe)] for tag, gruppe in bericht["pro_tag"].items()
        )), "", "## Trefferklassen des Endsegments", "",
        "Entfernte Darts haben keinen gewerteten Endtreffer.", "",
        *tabelle(["Trefferklasse", "Auto", "Feld korrigiert"], (
            [klasse, werte["auto"], werte["korrigiert"]] for klasse, werte in bericht["trefferklassen"].items()
        )), "", "## Korrekturarten", "", *tabelle(["Art", "Anzahl"], bericht["korrekturarten"].items()),
        "", "## Drahtnähe der automatischen Position", "",
        "Intervalle bis einschließlich der Obergrenze. Reine Positionskorrekturen werden separat gezählt.", "",
        *tabelle(["Abstand (mm)", "Unverändert", "Feld korrigiert"], (
            [intervall, bericht["drahtnaehe_mm"]["feld_unveraendert"][intervall],
             bericht["drahtnaehe_mm"]["feld_korrigiert"][intervall]] for intervall in DRAHTKLASSEN
        )), "", "## Feldkorrekturen", "",
        *tabelle(["Match", "Dart", "Buchung (UTC)", "Korrektur (UTC)", "Auto → korrigiert",
                  "Art", "Drahtabstand (mm)", "Kalibrierordner bei Buchung"], (
            [k["match_id"], k["dart_id"], k["buchungszeit_utc"], k["korrekturzeit_utc"],
             f"{k['auto']} → {k['korrigiert']}", k["art"],
             f"{k['drahtabstand_mm']:.2f}" if k["drahtabstand_mm"] is not None else None, k["kalibrierordner"]]
            for k in bericht["feldkorrekturen"]
        )), "",
    ])


def datum(wert):
    try:
        tag = date.fromisoformat(wert)
        if tag.isoformat() == wert:
            return tag
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Datum im Format YYYY-MM-DD erwartet.")


def schreibe_berichte(out, json_text, md_text):
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".kennzahlen-", dir=out) as ablage:
        ablage = Path(ablage)
        texte = {"kennzahlen.json": json_text, "kennzahlen.md": md_text}
        for name, inhalt in texte.items():
            (ablage / name).write_text(inhalt, encoding="utf-8")
        for name in texte:
            (ablage / name).replace(out / name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="Pfad zur geschlossenen Spiel-DB")
    parser.add_argument("--out", type=Path, required=True, help="Ordner für kennzahlen.json und kennzahlen.md")
    parser.add_argument("--since", type=datum, help="Buchungstag (UTC) ab YYYY-MM-DD")
    parser.add_argument("--match", action="append", default=[], metavar="PRÄFIX", help="Match-ID-Präfix (wiederholbar)")
    args = parser.parse_args(argv)
    try:
        db = args.db.resolve(strict=True)
        out = args.out.resolve()
        # Auch DB-Dateien namens kennzahlen.json/.md und Dateialiasse schützen.
        quellen = [db.with_name(db.name + suffix) for suffix in ("", "-wal", "-shm", "-journal")]
        json_pfad, md_pfad = out / "kennzahlen.json", out / "kennzahlen.md"
        for ziel in (json_pfad, md_pfad):
            if ziel.is_symlink() or any(
                ziel == quelle or ziel.exists() and quelle.exists() and ziel.samefile(quelle)
                for quelle in quellen
            ):
                raise ValueError(f"Berichtspfad ist ein Dateilink oder verweist auf die Datenbank: {ziel}")
            if ziel.exists() and not ziel.is_file():
                raise ValueError(f"Berichtspfad ist keine reguläre Datei: {ziel}")
        if json_pfad.exists() and md_pfad.exists() and json_pfad.samefile(md_pfad):
            raise ValueError("Die beiden Berichtspfade verweisen auf dieselbe Datei.")
        praefixe = tuple(args.match)
        matches, sha256 = lese_matches(db, praefixe)
        bericht = auswerten(matches, db, sha256, args.since, praefixe)
        json_text = json.dumps(bericht, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        md_text = markdown(bericht)
        schreibe_berichte(out, json_text, md_text)
    except (OSError, sqlite3.Error, ValueError, KeyError) as exc:
        parser.exit(1, f"Auswertung fehlgeschlagen: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
