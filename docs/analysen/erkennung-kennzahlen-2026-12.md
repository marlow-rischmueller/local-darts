# Erkennungskennzahlen Dezember 2026 (E3, REL-003/DET-009)

Stand 17.12.2026. Werkzeug `vision/tools/erkennung_kennzahlen.py` (Merge `f35a4ed`). Status: **AKTUELLE_HARDWARE (Aufzeichnung),
Auswertung offline**. Quelle: Live-DB `%USERPROFILE%\LocalDartsData\live501\app\localdarts.db` + WAL (nur über Kopie gelesen,
SHA-256 von DB und WAL vor/nach gleich). Berichte: `.local/e3/ab-2026-12-01/` und `.local/e3/alle/` (`kennzahlen.json`/`.md`).

**Einschränkung:** Korrekturen sind Nutzerangaben, keine unabhängige Wahrheit. Nicht korrigierte Fehlbuchungen fehlen. „Nachgetragen“
enthält in HW-Sitzungen auch absichtlich geprüfte Fälle (z. B. HW3 06.12.: Worker-Neustart, Bouncer, H1-Tests), ist also kein reines Maß
für übersehene Darts.

## Ergebnis ab 01.12. (Kalibrierungen 02.12., 11.12., 12.12.)
| Auto-Darts | Feld unverändert | Feld korrigiert | nur Position | entfernt | nachgetragen | Eingriffe/100 | Feldkorrekturanteil (Wilson 95 %) |
|---:|---:|---:|---:|---:|---:|---:|---|
| 454 | 445 | 7 | 2 | 0 | 22 | 6,4 | 1,5 % (0,75–3,15 %) |

Je Tag: 02.12. (HW2) 103/3 korrigiert; 06.12. (HW3) 160/2 (16 Nachträge = Testfälle); 11.12. (HW4) 114/0; 14.12. (Boardtest) 75/2.
Gegenprobe: HW2-Match `0722b408` 64 auto / 2 korrigiert / 2 nachgetragen = HW2-Bericht; HW4 114 Darts / 0 Feldkorrekturen = HW4-Bericht.
Zum Vergleich November (ältere Stände, andere Kalibrierungen): Feldkorrekturanteil 12.–13.11. ~12–13 %, 21.11. 2,9 %.

## Trefferklassen (Endsegment, ab 01.12.)
| Klasse | Auto | korrigiert |
|---|---:|---:|
| S | 340 | 3 |
| D | 12 | 1 |
| T | 40 | 3 |
| Single-Bull | 9 | 0 |
| Bull | 2 | 0 |
| Außerhalb | 51 | 0 |

Kleine Zahlen bei D/T/Bull: einzelne Fehler verschieben den Anteil stark; keine Aussage über eine Klassen-Schwäche möglich.

## Drahtnähe und Korrekturarten
- Alle 7 Feldkorrekturen lagen ≤ 2,5 mm vom nächsten Draht (4 davon ≤ 1 mm). Von den unverändert richtigen Darts lagen 19 ≤ 1 mm,
  57 bei 1–2 mm, 84 bei 2–3 mm. **Kein Fehler ab 3 mm Drahtabstand** (285 Darts).
- Arten: 4 Nachbarsektor (radialer Draht), 2 Ringwechsel (S→T), 1 sonst (MISS→D20, Außendraht, 0,2 mm).
- Die Fälle vom 14.12. (Feld 10): S10→S6 bei 0,68 mm und S10→S15 bei 0,27 mm vom Draht, Kalibrierung `2026-12-12_184346`.
  Einordnung: typische Drahtfälle, keine Auffälligkeit von Feld 10.

## Folgerung (Manager)
- Die Erkennung braucht derzeit **keine Änderung**: Fehler gibt es nur direkt am Draht, wo auch die Kalibriergenauigkeit (RMS ~0,6 mm) liegt.
- Ein mögliches späteres Paket wäre eine Drahtnähe-Kennzeichnung (≤ 1 mm) als Hinweis zur Prüfung; erst bei Bedarf und mit mehr Daten
  (Quote richtig ≤ 1 mm heute 19 von 23 = 83 %). Nicht eingeplant.
- Werkzeug nach jedem Boardtest erneut laufen lassen: `vision\.venv\Scripts\python.exe vision\tools\erkennung_kennzahlen.py --db <DB>
  --out .local\e3\<datum> --since <YYYY-MM-DD>`.
