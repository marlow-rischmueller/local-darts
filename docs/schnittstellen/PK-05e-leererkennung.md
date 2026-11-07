# PK-05e Leererkennung auf echten Bildern (Version 1)

Anlass: `docs/m3/PK-14-baseline-2026-11-06.md`: 0 von 32 vollständigen Entnahmen als `LEER` gemeldet. Messung gegen das Szenen-Leerbild (Maximalkamera): leer Median 360, P90 551, Ausreißer 7.560 bis 40.564 px in `P01`, `P02`, `H01A`; belegt mindestens 6.866 px. `empty_max_full_px = 60` stammt aus synthetischen Daten. Hypothese: Ausreißer entstehen durch Lageverschiebung gegen das Leerbild, ungeprüft. Rohdaten `.local/pk14/leer_trennung.json`, Skripte `.local/pk14/scripts/leer_*.py`.

## Ziel
`DetectionMachine` meldet eine vollständige Entnahme als `LEER`, auch bei leichter Lageverschiebung gegenüber der Leerreferenz, und nie bei noch steckendem Dart. **Ein falsches `LEER` wechselt den Spieler und ist schlimmer als ein ausbleibendes.**

## Vorgaben
- Erst Ursache der Ausreißer messen (Versatz je Kamera, gleiche Zustände mit und ohne Ausrichtung), dann Lösung wählen. Zulässig: Translation je Kamera vor dem Vergleich, Vergleich mit Leerbild plus Kantenabschwächung, Beleg über verschwundene bekannte Darts (`removal_min_px`, `presence_min`), oder eine Kombination. Kein neues Paket, Laufzeit im Live-Takt tragbar: Volle Prüfung läuft pro Bildsatz, solange das Board nicht als leer gilt.
- Schwellen aus Daten begründen, keine Werte, die nur auf 121 Zuständen passen. `LEER` bleibt an `empty_confirm_s` gebunden.
- Verdeckung, wenig Änderung in einer Kamera: Ein Dart, den eine Kamera kaum sieht, muss in den anderen reichen; `LEER` verlangt alle Kameras.

## Abnahme
Auf Dev und Probe, nie Holdout, mit `--modus automat`: `entnahme.leer_gemeldet` nahe 32 von 32, Fehlmeldungen benennen. Harte Abnahme: 0 falsche `LEER` auf allen 121 Zuständen, zusätzlich Spielzustände aus Teilentnahmen. Synthetisch: Verschiebung 0,3 bis 1,5 px mit und ohne Dart; ein kleiner Restdart in nur zwei Kameras; Lichtänderung bleibt `UNBEKANNT` oder `BELEGT`. Ergebnis auf `.local/pk14/pk05e/`.
