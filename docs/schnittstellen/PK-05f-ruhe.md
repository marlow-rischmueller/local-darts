# PK-05f Bewegung und Ruhe auf echten Bildern (Version 1)

Anlass (PK-05e, Messung): Echte aufeinanderfolgende Burstbilder lösen `DetectionMachine._moved` in 726 von 726 Kamera-Bildpaaren aus (Median 722 gepoolte Werte, Grenze `motion_min_px` 3). Das Replay überdeckt das, weil es das letzte Bild wiederholt. **Live würde nie Ruhe eintreten, also weder Auswertung noch `LEER`.** MVP-Blocker.

## Vorgabe
Das Aufnahmewerkzeug trennt Ruhe und Bewegung auf derselben Hardware bereits zuverlässig (`docs/schnittstellen/PK-11-datensatz.md`, Abschnitt Bewegung und Differenz): Graubild, zweimal halbiert (Faktor 4), Gaußfilter 5×5, Betrag über `pixel_threshold=12`, Anteil im reduzierten Bild, `still_fraction=0.0015`, `motion_fraction=0.003`, 150 s Ruhemessung ohne Änderung, 85 von 85 Platzierungen automatisch ausgelöst. `_moved` übernimmt dieses Verfahren oder ein gleichwertiges, messbar begründetes; Max-Pooling verstärkt Rauschen.

## Abnahme
- Echte Burstpaare aller Zustände (Dev, Probe, nie Holdout): 0 Bewegung in `empty`, `after`, `removed`.
- Vorher → Nachher jeder der 85 Platzierungen: Bewegung in mindestens einer Kamera. Vollständige und teilweise Entnahmen ebenso.
- Echtes Replay **ohne** Bildwiederholung: Die drei Burstbilder laufen zyklisch weiter, damit Ruhe auf echtem Rauschen eintreten muss; Automat mit `--modus automat` liefert gleiche Treffer und `entnahme` wie bisher (32 von 32, 0 falsch).
- Laufzeit je Bildsatz, drei Kameras, gemessen auf dem Dell.
- `settle_s`, `motion_threshold`-Bedeutung und Vertrag `PK-05` angepasst.

## Umsetzung (PK-05f, 07.11.2026)
**Messung** (reduziertes Differenzbild wie die Aufnahmesitzung, `motion_threshold` 12, je Kamera geänderte Pixel im Bild 320 x 180; Skript `.local/pk14/pk05f/measure.py`, Dev und Probe, nie Holdout):

| Paarart | Paare | Minimum | Median | Maximum |
|---|---|---|---|---|
| Burst `empty` | 62 | 0 | 0 | 2 |
| Burst `after` | 170 | 0 | 0 | 11 |
| Burst `removed` | 70 | 0 | 0 | 15 |
| Platzierung vorher -> nachher | 85 | 534 | 843 | 2021 |
| Entnahme voll | 32 | 694 | 1993 | 2735 |
| Entnahme teilweise | 3 | 665 | 964 | 1316 |

Größter Wert je Paar über die drei Kameras. Rauschen höchstens 15, jede echte Veränderung mindestens 534. `motion_min_px = 40` liegt dazwischen (Faktor 2,7 über dem Rauschen; ein synthetischer 5 px breiter Dart in nur einer Kamera erreicht 112 bis 176). Die 726 von 726 Rauschpaare des Max-Poolings sind damit 0 von 302.

**Verfahren** (`DetectionMachine._moved`): Bild je Kamera mit `scale_divisor` (4) per Flächenmittel (`INTER_AREA`) verkleinert, Gaußfilter 5 x 5, Betragsdifferenz je Farbkanal, stärkster Kanal über `motion_threshold` zählt; Bewegung ab `motion_min_px` Pixeln in mindestens einer Kamera. Abweichung vom Aufnahmewerkzeug: Die Farbkanäle bleiben getrennt statt Graubild, damit eine Farbänderung gleicher Grauhelligkeit sichtbar bleibt (PK-05b-Test). Die verkleinerten Bilder des letzten Bildsatzes werden gemerkt: ein Bildsatz wird nur einmal verkleinert.

**Bedeutung der Parameter** (Änderung gegenüber PK-05b): `motion_threshold` (12) ist nicht mehr die Farbdifferenz eines Max-Pooling-Blocks, sondern die Differenz im geglätteten, verkleinerten Bild. `motion_min_px` (40) zählt Pixel des verkleinerten Bilds, nicht gepoolte Blöcke. `scale_divisor` ist die Verkleinerung, nicht die Poolgröße. `settle_s` (0,3 s) bleibt; da Rauschen allein keine Bewegung mehr ist, endet die Ruhephase auch ohne wiederholtes Bild.

**Replay ohne Bildwiederholung** (`.local/pk14/pk05f/replay_zyklisch.py`, `--modus automat`, pk05c, Szene, Dev + Probe, 121 Zustände, die drei Burstbilder zyklisch): alle 121 Zustände enden in `RUHE`; 84 von 85 Platzierungen mit `DartDetected` (nicht erkannt: `0019_H20C-02`, wie bisher); Entnahme `leer_gemeldet` 32 von 32; 0 `LEER` in Zuständen mit Darts (die zwei Teilentnahmen melden `teilentnahme`); 2 Ereignisse ohne Platzierung wie bisher; 0 falsch sichere Treffer. Die Felder weichen gegenüber dem Lauf mit wiederholtem letztem Bild in 10 von 85 Zeilen ab (vier besser, zwei schlechter, eine von `SICHER` nach `UNSICHER`), weil die Auswertung nun ein anderes Burstbild mit eigenem Rauschen sieht; Feld korrekt 84,7 % statt 82,4 %.

**Laufzeit Dell** (i3-10100, Rechner im Leerlauf, 2 % Last): `_moved` für drei Kameras 1280 x 720, Median 5,4 ms im Live-Takt (Cache), 10,1 ms ohne Cache. `feed` insgesamt über 2178 Bildsätze: Median 13 bis 16 ms, P95 46 bis 58 ms, Maximum 412 bis 456 ms (die einmalige Auswertung nach der Ruhe).
