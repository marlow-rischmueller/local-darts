**FREIGABE**

Befund 1 und 2 aus Runde 3 sind behoben. Eigene Gegenproben bestätigen:

- Stehengebliebene Darts sperren die nächste Leeraufnahme, auch nach Wiederaufnahme. `darts_gemeldet` hebt die Sperre nicht auf; nach Entfernen läuft die Aufnahme weiter.
- Leer-Basis, bestätigte Entnahme und ausdrücklich akzeptierte Lichtänderung überstehen die Wiederaufnahme korrekt.
- Unverändertes Board blockiert den Normalablauf nicht. Burst-Verwerfungen erscheinen mit Zähler und Flag im Banner; nach erfolgreicher Aufnahme verschwinden sie.
- Bestehende Tests wurden nicht abgeschwächt.

**MITTEL:** [verify.py:194](C:/Users/Darts/Projects/CustomDartSoftware/.local/worktrees/pk-11a/vision/src/localdarts_vision/dataset/verify.py:194) prüft die Kameravollständigkeit von `leer_basis.changed_px` nicht. Gegenprobe: Eine spätere Leeraufnahme mit korrekter Basis-ID, Grenze 25 und ausschließlich `{"S15": 0}` besteht diese Prüfung; Vergleichswerte für S16 und S20 fehlen. Die aktuelle Aufnahmeimplementierung schreibt alle drei Werte, daher kein Freigabehindernis.

Keine BLOCKER/HOCH gefunden. Keine Dateien geändert, keine Testsuiten ausgeführt; Gegenproben vollständig im Speicher.