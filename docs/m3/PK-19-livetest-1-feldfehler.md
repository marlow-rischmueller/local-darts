# Live-Test 1: Analyse der vier Feldfehler (Phase 3.1, nur Analyse)

Stand 21.11.2026, Manager. Daten: Bestätigungsexporte und Captures aus `PK-19-livetest-1-ergebnis.md` (nur gelesen, nichts
verändert). Keine Erkennungsänderung abgeleitet (E-61: erst Ursache, Vergleichsmessung, unabhängige Freigabe).

## Einzelkamera-Spitzen gegen fusionierte Lage (Polar: r in mm vom Bull, Winkel in Grad, 90° = 20)

| Dart | erkannt → wahr | Qualität | Fusion r / ° | S15 | S16 | S20 | Drahtabstand | Lageunsicherheit | `spread_mm` |
|---|---|---|---|---|---|---|---:|---:|---:|
| Spiel 3 `v0001-d3` | S5 → T5 | UNSICHER (`textur_unbekannt`) | 99,1 / 109,2 | 91,6 / 106,1 | 99,8 / 111,3 | 101,9 / 106,7 | 0,29 | 13,8 | 2,69 |
| Spiel 3 `v0002-d1` | S5 → T5 | UNSICHER (`textur_unbekannt`) | 107,5 / 102,1 | 99,9 / 99,8 | 103,7 / 105,0 | 107,6 / 102,1 | 0,15 | 7,7 | 0,08 |
| Spiel 3 `v0014-d1` | S12 → S9 | UNSICHER (`textur_unbekannt`) | 151,7 / 135,0 | 145,0 / 134,7 | 150,5 / 136,9 | 151,7 / 134,9 | 0,03 | 6,7 | 0,03 |
| Spiel 2 `v0002-d3` | MISS → S3 | (Widerspruch S15/S16) | – | – | – | – | – | – | 152,6 |

Triple-Ring ≈ 99–107 mm, Grenze 12/9 bei 135°.

## Befunde
1. **Keiner der Fehler war `SICHER`.** Alle vier tragen UNSICHER bzw. Widerspruch; die gemeldete Lageunsicherheit
   (6,7–13,8 mm) ist um Größenordnungen größer als der Drahtabstand (0,03–0,29 mm).
2. **Alle drei Kontrast-Fehler sind Grenzfälle direkt auf dem Draht.** Die Einzelkameras liegen 4–10 mm auseinander und
   verteilen sich auf beide Seiten des Drahts (z. B. `v0002-d1`: S15 und S16 im Triple, S20 knapp außerhalb; Fusion ≈ S20).
3. **`spread_mm` ist als Gütemaß irreführend:** 0,03–2,7 mm, obwohl die Einzelspitzen bis 10 mm abweichen (die Fusion fällt
   praktisch auf eine Kamera). Die Streuung allein belegt keine zuverlässige Lage (Nutzerhinweis E-61 bestätigt).
4. **Kein klarer systematischer Versatz je Set:** Mittlere radiale Abweichung Einzelkamera − Fusion (alle Darts, mm,
   Mittel/Std): schwarz S15 +1,2/2,8, S16 −2,5/35,6, S20 +1,2/4,5; silber S15 −5,2/22,9, S16 +1,4/5,3, S20 −7,1/22,8;
   Kontrast S15 −2,3/5,8, S16 −1,1/6,3, S20 −1,3/10,7. Bei den drei Fehlern liegt S15 jeweils 7–8 mm weiter innen – zu wenige
   Fälle, um Kalibrier- von Segmentierungsversatz zu trennen.
5. **Fehlende Wahrheit für die Lage:** Die Korrekturen erfolgten über das Feld; `corrected_position_mm` ≈ erkannte Lage,
   `tip_position_mm` leer. Ein Lageversatz ist daher aus den Daten nicht messbar.
6. **Keine Prüfmarkierung:** `review_flags` leer, obwohl Drahtabstand ≪ Lageunsicherheit.

## Schluss und nächste Schritte (ohne Erkennungsänderung)
- Ursache nach heutigem Stand: echte Mehrkamera-Uneinigkeit von mehreren mm an Drahtgrenzen, keine falsche SICHER-Einstufung.
  Ein systematischer Kalibrierfehler ist nicht belegt und nicht ausgeschlossen.
- Live-Test 2: bei drahtnahen Darts **„Spitze setzen“** verwenden, damit Lagewahrheit entsteht (Ablaufpunkt).
- Replay-Adapter (Phase 3.2) wertet Einzelkameraspitzen gegen bestätigte Felder/Lagen über alle Daten aus; erst danach
  Entscheidung über Fusion/Kalibrierung.
- Vorschlag zur Prüfung (keine Umsetzung ohne Freigabe): Prüfmarkierung „drahtnah“, wenn Drahtabstand < Lageunsicherheit;
  `spread_mm` in Diagnose um Einzelspitzenspanne ergänzen.
