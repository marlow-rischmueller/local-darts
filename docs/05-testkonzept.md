# Testkonzept

## 1. Messbarer Vision-Datensatz
Auf realer Hardware Datensätze mit **drei synchron zuordenbaren Kameraperspektiven** erfassen. Je Fall Ground Truth dokumentieren: Segment/Multiplikator, physische Dart-Reihenfolge, Boardzustand, Beleuchtung, Kameraposition, Verdeckung, Bounce-out, Entfernen und Fehlersituation. Relevante Frames mit Zeitstempeln und eindeutiger Fall-ID speichern; persönliche Daten vermeiden.

**Abdeckung:** Singles/Doubles/Triples, Bull/Outer Bull, Segmentgrenzen, dunkle/helle Felder, dicht gruppierte Darts, Spitze verdeckt, ein/mehrere Kameras unbrauchbar, 1–3 Darts, Darts entfernen, Dart fällt heraus, Nicht-Treffer, Lichtänderung, Kamera-Neuverbindung.

## 2. Metriken
- **Segment- und Multiplikatorgenauigkeit:** korrekte Klasse / gelabelte Würfe.
- **False positives:** fälschlich gebuchte Treffer pro Zeit/Turn.
- **Missed detections:** nicht gebuchte reale Würfe.
- **Latenz:** Zeit von physischem Ereignis bis UI-Aktualisierung (Median, P95).
- **Kalibrierung:** Erfolgsquote, Zeit, Stabilität nach Neustart/Verstellen.
- **Board-Leer-Erkennung:** falsch/zu spät erkannt, Doppelbuchungen beim Herausziehen.
- **Systemlast:** FPS pro Kamera, Frame-Drops, CPU, RAM, USB-Disconnects auf Dell.

**Keine erfundenen Schwellenwerte:** M3 ermittelt die Baseline, danach werden messbare Mindestwerte gemeinsam freigegeben. Datensätze in Training/Entwicklung und unabhängige Abnahmefälle trennen, auch ohne ML, um Overfitting durch manuelle Parameteroptimierung zu verhindern.

## 3. Automatische Tests
- **Unit:** 501, In-/Out-Regeln, Bull, Bust, Checkout, Legs/Sets, Solo/Teams, Revisionen, Average.
- **Integration:** Vision-Event→Spielstand; Wiederholung/Deduplizierung; Reconnect; Datenbankmigration; Wiederherstellung nach Absturz.
- **Vision-Regression:** identische Frames/Clips → erwartete Segmentkandidaten, Kalibrierung und Board-Leer-Zustände; toleranzbewusste Geometrieprüfung.
- **Browser/E2E:** Responsive Layouts in Hoch-/Quer-/Teilfenster/Mobil; Spielstart, Korrektur Dart 1–3, Bedienbarkeit über Maus und Touch, Mehrgeräte-Synchronisierung.
- **Betrieb:** Offline-Start, Autostart, Update, Datenbackup und Rollback, Firewall-/LAN-Beschränkung.

## 4. Kritische Szenarien
1. Dart 1 wird nach Dart 3 geändert → Punkte, Bust, Checkout und Average neu berechnet.
2. Dart 2 wird als Treffer nachgetragen → kein zusätzlicher Dartindex.
3. Checkout mit Dart 1 → nachfolgende Erkennungsereignisse nicht als reguläre Würfe zählen.
4. USB-Verbindung fällt während Turn aus → klarer Status, manueller Fallback, Wiederverbindung ohne Doppelbuchung.
5. Neustart bei drei noch steckenden Darts → Zustand rekonstruieren, keine automatische Doppelzählung.
6. Gleichzeitige Korrektur von TV und Handy → Konfliktkontrolle/Revision, keine stillschweigende Überschreibung.
7. 4 Spieler/Teams und Best-of-Legs/Sets → Reihenfolge und Sieger korrekt.
8. Kamera-IDs wechseln nach Neustart → Zuordnung erkannt oder visuell korrigierbar.

## 5. Abnahmebericht
Für jeden Test: Hardware-/Softwareversion, Repo-Commit, Kamera-Setup, Datensatzversion, Testanleitung, erwartetes/ist-Ergebnis, Messwerte, Logs, Fehler-ID und Freigabestatus dokumentieren.
