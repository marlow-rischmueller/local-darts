# Arbeitsregeln für Claude Code

## Auftrag
Baue eine lokale, offlinefähige, benutzerfreundliche Steel-Darts-Anwendung. Drei OV9732-Kameras und **klassische Bildverarbeitung** sind verbindliche Zielrichtung. Prüfe zuerst bewährte Open-Source-Lösungen; entwickle nicht neu, was zuverlässig und lizenzkonform übernommen werden kann.

## Unverhandelbare Leitplanken
- **Vision first:** Repository-Audit → gleichzeitiger Kamerabetrieb → Kalibrierung → reproduzierbare Treffererkennung → Spiel-Engine → UI.
- Kein ML-/KI-Modell für die Treffererkennung ohne explizite neue Nutzerentscheidung.
- Lokal/offline zur Laufzeit; keine verpflichtende Cloud, kein Konto, keine Telemetrie.
- Windows 11 Pro auf Dell OptiPlex 3090 SFF als Zielsystem; Entwicklung auf separatem Windows-PC.
- Drei OV9732 USB 720p/30fps/100° Kameras; tatsächliche Betriebsparameter, Treiber und Hub prüfen.
- TV/PC und Mobilbrowser sind gleichberechtigte, responsive Bedienoberflächen.
- Jeder Dart des aktuellen Durchgangs ist bis zur Board-Leer-Erkennung individuell korrigierbar; Spielstand danach deterministisch neu berechnen.
- Jede akzeptierte Wurfentscheidung, Korrektur und Zustandsänderung persistieren; Wiederherstellung nach Absturz ermöglichen.
- Quellcode und Lizenzbedingungen fremder Projekte vor Übernahme prüfen; keine fremden Dateien ungeprüft kopieren.
- Keine ungefragten Architekturwechsel, größeren Abhängigkeiten, GPL-/Lizenzbindungen, Cloud-Dienste oder riskanten Updates.

## Vorgehensweise pro Meilenstein
1. Bestehenden Stand und Dokumente lesen.
2. Plan mit Ziel, Abnahmekriterien, Risiken und betroffenen Modulen schreiben.
3. Kleinste sinnvolle Implementierung erstellen; Schnittstellen explizit halten.
4. Relevante automatisierte Tests und, wo möglich, manuelle Reproduktion durchführen.
5. Ergebnisse, offene Fragen, Messwerte und Befehle dokumentieren.
6. Git-Commit/Tag erst nach erfolgreichen Checks; bei nicht erfüllten Kriterien nicht als fertig markieren.
7. Für wesentliche Entscheidungen Freigabe anfordern; kleine technische Details selbst entscheiden.

## Qualitätsregeln
- Keine behaupteten Messwerte ohne Messung und Datensatzreferenz.
- Keine erfundenen Treffer bei fehlenden/uneindeutigen Kameradaten; im Zweifel klarer Fehlerzustand mit schneller Korrektur.
- Erkennung und Spielregeln strikt trennen; Vision kann per Replay-Daten ersetzt werden.
- Deterministische X01-Regeln inklusive Bust, In-/Out-Regeln und rückwirkender Korrekturen testen.
- Diagnosebilder optional, begrenzt, lokal, abschaltbar; standardmäßig keine dauerhafte Videoaufnahme.
- Keine Secrets, Kamerabilder, Datenbanken, Profile oder Maschinenkonfigurationen in Git.
- Updates nur nach manueller Freigabe, mit Backup, Health-Check und Rollback.

## Dokumentationspflicht
Architekturentscheidungen als ADRs, API-/Eventänderungen versionieren, Lizenz- und Herkunftsnachweise pflegen, Installations- und Wiederherstellungsschritte reproduzierbar halten. Bei widersprüchlichen Anforderungen erst Konflikt und Optionen darstellen.

## Startanweisung
**Beginne ausschließlich mit M0 (Repository-/Lizenz-/Machbarkeitsaudit) aus `docs/04-entwicklungsplan.md`.** Präsentiere eine Bewertungsmatrix, technische Risiken, den bevorzugten klassischen Vision-Ansatz und einen minimalen Kameratestplan. Implementiere noch kein umfangreiches Frontend.
