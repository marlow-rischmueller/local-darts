# Nutzerauftrag 06.11.2026: Kalibrierung, Ground-Truth-Datensatz, autonome Weiterentwicklung

**Status:** verbindlich, ergänzt `Initialauftrag_2026-11-05.md`. Inhaltlich vollständige, gekürzte Wiedergabe durch den Manager; Bisherige Entwicklungs- und Autonomieregeln gelten weiter.

## Frist
Bis 06.11.2026, 19:00 MEZ technische Vorbereitung für gemeinsame Kalibrierung und Datensatzerstellung abgeschlossen. Nutzer voraussichtlich 18:00 bis 19:00 am Board. Vorrang vor allen anderen Aufgaben. Bei Zeitnot Rangfolge: 1. Kameraaufnahme, 2. Kalibrierung, 3. grafische Dartposition, 4. Speicherung vollständiger Datensätze, 5. manuelle Bestätigung als Fallback. Einschränkungen ehrlich dokumentieren.

## 1 Ziel
Reproduzierbarer Datensatz mit gezielt **von Hand gesteckten** Darts (nicht geworfen), für Bewertung und Vergleich der Verfahren. Bisherige Aufnahmen haben keine dokumentierte Wahrheit.

## 2 Grafisches Dartboard (verbindlich)
Gezeichnete SVG-Grafik (kein Foto) in lokaler Browseroberfläche, möglichst vorhandene Komponenten, keine Frameworks.
- Maßstabsgetreu, 20 Sektoren korrekt (20 oben, Uhrzeigersinn), inneres/äußeres Single, Triple, Double, 25, 50, Sektor- und Ringgrenzen.
- Deutlicher Punkt an der **konkreten Position** im Feld, auch nah an Sektorgrenzen und Drähten; einheitliches Board-Koordinatensystem, maschinenlesbar; bei Grenztests Seite der Grenze erkennbar.
- Bis zu drei Darts gleichzeitig: platzierte Darts sichtbar, nächster hervorgehoben, Nummern 1 bis 3, Cluster und weit verteilte Darts erkennbar, Reihenfolge klar, platziert ≠ nächste Zielposition. Nach Bestätigung nächster Dart; nach allen Darts Übergang zur nächsten Aufnahme bzw. Entnahme.
- Kurze Textanweisung ergänzend, z. B. „Dart 2 von 3: Bitte D20 nahe der inneren Ringgrenze platzieren, möglichst 5 mm neben Dart 1.“ Vorübergehend reine Textführung als Rückfall zulässig, die Grafik darf aber nicht dauerhaft entfallen.
- Unterscheiden: 1. Sollposition, 2. bestätigtes Trefferfeld, 3. tatsächliche Position im Feld soweit dokumentierbar, 4. ggf. exakt vermessene Position. Abweichungen bestätigen oder korrigieren; Klick auf die Grafik zulässig, ist aber ohne Messung keine mm-genaue Wahrheit. Genauigkeit/Unsicherheit immer speichern. **Sollposition nie ungeprüft als Treffer übernehmen.**
- Lokal, offline, ohne Cloud, flüssig auf dem Dell, Maus, verschiedene Bildschirmgrößen, Hoch- und Querformat. Funktionales Werkzeug, nicht Produktoberfläche.

## 3 Automatische Aufnahme
Ablauf: Platzierung anzeigen → Referenz stabil erfassen → Dart platzieren → Änderung erkennen → Ruhe abwarten (möglichst alle drei Kameras) → stabilen Zustand und Referenzbilder speichern → Nutzer bestätigt/korrigiert → nächste Platzierung.
Sicherheit: Nie nur per Zeitablauf; echte Änderung nötig; eingefrorene Frames nie als neue Aufnahme; Kameraausfälle sichtbar; unvollständige Aufnahmen nie still gültig; jede Aufnahme eindeutig dem Boardzustand zugeordnet; manuelle Aufnahme/Bestätigung als Fallback. Vorhandene Kamera-/Replay-Komponenten nutzen.

## 4 Belegungszustände
Ein Dart: Singles, Doubles, Triples, Bull, Ring- und Sektorgrenzen. Zwei: selbes Segment, verschiedene Segmente, dicht, weit, teilverdeckt, nahe derselben Ringgrenze. Drei: enger Cluster, alle im selben Segment, verschiedene Segmente, zwei nah + einer weit, Teilverdeckung, verschiedene Ringbereiche. Folge: leer → Dart 1 → stabil → Dart 2 → stabil → Dart 3 → stabil → alle entfernen → leer bestätigen und aufnehmen. Bei Bedarf Teilentnahmen. Vorher- und Nachher-Zustand verknüpfen.

## 5 Probedatensatz
15 bis 25 Platzierungen zur technischen Validierung, Reihenfolge vor Ankunft fertig, effizient. Enthält: verschiedene Singles, einige Double/Triple, Bull, nahe Ring- und Sektorgrenzen, mehrere Darts, mindestens ein enger Cluster, mindestens ein weit verteilter Drei-Dart-Zustand, vollständige Entnahme. Danach prüfen: Bildqualität, Kamerazuordnung, Metadaten, Stabilitätserkennung, Ground-Truth-Eingaben, fehlende/beschädigte Aufnahmen. Hauptdatensatz erst bei ausreichender Zuverlässigkeit.

## 6 Hauptdatensatz
Systematischer Plan für 120 bis 150 Platzierungen insgesamt (einschließlich geeigneter Probeaufnahmen): Sektoren, inneres/äußeres Single, Doubles, Triples, 25, 50, Miss, Sektor-/Ringgrenzen, Cluster, Verdeckungen, 1 bis 3 Darts. Gezielt schwierig: Double vs. Single, Triple vs. Single, Nachbarsektoren, Spitze nahe Draht, überlappende Schäfte, unterschiedliche Perspektiven. Trennung **Entwicklungsdaten** / **zurückgehaltene Testdaten**, Aufteilung vor Aufnahme festgelegt und dokumentiert; Testdaten nicht fortlaufend zur Optimierung nutzen.

## 7 Datenformat
Methodenunabhängig. Originalbilder aller drei Kameras, Zustände vor und nach jeder Platzierung, verlustfrei soweit sinnvoll, Kameraidentitäten, Aufnahmeparameter, Kalibrierungsdaten und -version, Lichtzustand, Zeitstempel, geplante Position, Board-Koordinaten der Sollposition, bestätigtes Feld, dokumentierte Position, Genauigkeit, Anzahl steckender Darts, Identität und Reihenfolge, Cluster/Verdeckung, erkannter Aufnahmezustand, Qualitäts-/Fehlerkennzeichen. Nicht nur Differenzbilder. Nutzbar für PCA, Hough, Achsenfusion, unabhängige Spitzenschätzung, Maskenverfahren, kompakte ML-Ansätze. Große Rohdaten nicht ungeprüft ins Git.

## 8 Kalibrierung vorbereiten
PK-10b inkl. Codex-Befunden abschließen. Vorbereiten: Kamerazuordnung, MJPG/Auflösung/Bildrate, Bildqualität, Belichtung/Beleuchtung, Linsenentzerrung, geometrische Passung, Speicherung, Dokumentation der Kamerapositionen. Board muss tatsächlich leer sein; Leerbild nicht ungeprüft übernehmen; ggf. ausdrückliche Bestätigung, die aber keine technische Prüfung der Geometrie ersetzt. **Keine Neukalibrierung beginnen**, bis der Nutzer bestätigt: am Board, Lichtring an, Board leer, Kalibrierung darf beginnen.

## 9 Datensatz-Charakter
Überwiegend händisch platziert. Geeignet für Lokalisierung, Kamerageometrie, Achsenfindung, Ring-/Sektorgrenzen, Cluster, Verdeckung, Unsicherheit. Ersetzt keine Prüfung mit echten Würfen (Einschlagdynamik, Bewegungsunschärfe, Ereignisauslösung, zeitliche Stabilisierung). Datensatz entsprechend kennzeichnen.

## 10 Weitere Erkennungsentwicklung (nach Datengrundlage)
1. PCA gegen Hough vergleichen. 2. Sicherheitsprobleme der Achsenfusion beheben. 3. Ausreißerfeste Achsenauswahl. 4. Gemeinsame Schnittstelle für Lokalisierungsverfahren. 5. Zweites Verfahren mit unabhängiger Spitzenschätzung je Kamera (orientiert am dartscore-Prinzip). 6. Vergleich auf identischen Daten. Achsenschnitt bleibt vorläufig Hauptkandidat, Alternative nicht unbegrenzt verschieben. Bewerten: Trefferfeldkorrektheit, falsch SICHER, Anteil sicher, Positionsabweichung, Laufzeit Dell, CPU, Cluster, Ringgrenzen. Keine Trefferquote ohne Ground Truth.

## 11, 14 Prioritäten bis zur Ankunft
1. PK-10b, 2. Aufnahmewerkzeug, 3. grafisches Dartboard, 4. bis zu drei Dartpositionen, 5. automatische Aufnahme, 6. Probe-/Hauptplan, 7. Test mit synthetischen/vorhandenen Daten, 8. Sonstiges (danach PK-08, PK-09). Aufnahmebereitschaft muss erhalten bleiben. Bei Bereitschaftsmeldung Entwicklung am sicheren Punkt unterbrechen und interaktiv führen.

## 12, 13 Codex und Agenten
Codex bis 07.11.2026, 00:16 MEZ aktiv auch für Tests, Implementierung, Fehlerbehebung, Refactoring, Untersuchungen, Reviews; Review in getrennter Session. Bei erschöpftem Kontingent keine unnötigen Wiederholungen, Arbeit dokumentieren, Claude-Aufgaben nutzen. Kontingentreset nicht selbst einlösen. Opus Manager, Sonnet/Opus Subagenten, TDD mit getrennten Agenten, max. 1 Claude- und 1 Codex-Entwicklungsagent, lokale Commits auf Feature-Branches, keine Merges nach `main`, keine Pushes. Handoff regelmäßig; Aufnahmeablauf und geplante Positionen so dokumentieren, dass eine neue Session direkt fortfahren kann.

## Abendablauf
1. Nutzer bestätigt Lichtring und leeres Board. 2. Führung durch Kalibrierung. 3. Qualitätsprüfung. 4. Probedatensatz starten. 5. Grafik zeigt nächsten Punkt. 6. Dart platzieren. 7. Kameras erkennen Änderung, warten auf Ruhe. 8. Bilder speichern. 9. Nutzer bestätigt Position. 10. Nächste Position. 11. Datenqualität prüfen. 12. Bei ausreichender Qualität Hauptdatensatz. Fehler möglichst selbst lösen; Integrität hat Vorrang vor Automatisierung.
