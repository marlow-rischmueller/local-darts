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
