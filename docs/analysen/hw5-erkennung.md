# HW5 (30.12.2026): drei korrigierte Darts

Status `AKTUELLE_HARDWARE`, nur gemessen, nichts an Erkennung/Kalibrierung geändert. Kalibrierung `2026-12-12_184346`.
Quellen: `live501\captures\2026-12-30T202527-140694Z-…\events.jsonl` (`seq` 93, 100, 130), Spiel-DB (`DART_CORRECTED`), nur lesend;
Auswertung `.local/hw5/n5.py`. Korrigierte Lagen sind Tipps des Nutzers auf dem Bildschirmboard (keine vermessene Wahrheit).

**Keine Bilder:** Diagnosebilder waren aus (`context.captures=false`). Es gibt nur die Messwerte je Kamera und 7 Referenzaufnahmen,
also kein Bild-Replay dieser Würfe.

## Fälle
| Fall | Automatik → Korrektur | Abstand | Kameras |
|---|---|---|---|
| A: X01 v0008-d1 (seq 93) | S16 → S8 | 31,6 mm | alle 3 sauber, Achsrest 0,15 mm |
| B: Streuung v0001-d3 (seq 100) | D5 → S5 | 17,7 mm | S16 ohne Befund (`nicht_laenglich`), S20 `mehrdeutig`, S15 sauber |
| C: Streuung v0007-d3 (seq 130) | S5 → S20 | 32,4 mm | S15 sauber, aber ausgeschlossen; S16 und S20 `mehrdeutig` |

Abstand der erkannten Spitzen je Kamera zur Korrektur:
- B: S15 9,5 mm, S20 7,9 mm; verbuchte Lage (Achsenschnitt S15×S20) 17,7 mm, `spread_mm` 26,9.
- C: S16 3,5 mm, S15 9,9 mm, S20 (verschmolzen, `core_width_mm` 40 statt 5–8) etwa 38 mm; verbucht 32,4 mm, `axis_residual_mm` 33,9.

## Befund
- B und C: dritter Dart dicht bei den anderen; mindestens eine Kamera sieht verschmolzene Darts. Beide wurden als `UNSICHER`
  gemeldet (kein falsches `SICHER`), die verbuchte Lage liegt aber deutlich neben den Spitzen der brauchbaren Kameras.
- C: Die Fusion (`detection/fuse.py`) nutzt das Paar mit dem verschmolzenen S20-Bild und lässt die saubere S15 weg.
- A: Die Geometrie spricht für S16 (drei unabhängige Sichten, 11 mm vom Draht). Ohne Bild nicht klärbar.

## Vorschlag (eigenes kritisches Paket, noch nicht begonnen)
1. Beim nächsten Boardbesuch **Diagnosebilder einschalten** (System), damit solche Fälle per Replay prüfbar sind.
2. Offline auf den vorhandenen bestätigten Echtdaten prüfen: Liegt bei `mehrdeutig`/`sicht_widerspruch` der Achsenschnitt weit
   außerhalb der erkannten Spitzen, ob die Spitze der sauberen Sicht näher an der Wahrheit liegt. Zwei Fälle reichen nicht als
   Grund für eine Änderung; Holdout bleibt unberührt.
