**FREIGABE**

Keine Befunde.

- Ohne ausdrückliches `True` bricht `calibrate_fit` vor Pfadprüfung, Bildlesen, Fit und Schreibzugriff ab. Die CLI liefert ohne Flag Exitcode 1.
- Bestätigung hebt keine Ablehnung auf. Qualitätsgrenzen und Fremdobjektprüfung bleiben unverändert.
- `board_empty` steht identisch im Bericht und im `fit`-Block von `board.json`, einschließlich UTC-Zeitstempel und Einschränkung. Der CLI-Erfolgshinweis verlangt die Sichtprüfung.
- Kein weiterer Veröffentlichungsweg ohne Bestätigung gefunden. `fit_projection` bleibt als reine Berechnung ohne Dateizugriffe aufrufbar.
- Bestehende Tests wurden nicht abgeschwächt. Die Anpassungen berücksichtigen Bestätigung und zusätzlichen Zeitstempel.

Die dokumentierte Nutzerbestätigung **aller** Eingabebilder mit anschließender Sichtprüfung von Overlay und Leerreferenz ist für diesen Offline-Ablauf angemessen. Eine weitere einfache technische Prüfung ist keine zwingende Freigabevoraussetzung; die verbleibende Erkennungslücke wird ausdrücklich benannt.

Gezielte Gegenproben ausschließlich im Speicher bestanden: Bestätigungssperre, sechs Ablehnungsfälle und erfolgreicher Artefaktablauf mit ersetztem Fit. Gesamte Vision-Suite wie vereinbart beim Manager. Keine Dateien geändert.