# Nutzerauftrag 23.11.2026 – Fertigstellung mit frischer Manager-Session (wörtlich)

Umsetzung: E-77 (`docs/DECISIONS.md`), Plan `docs/PLAN.md`, Übergabe `docs/HANDOFF.md`.

---

Ich möchte die Entwicklung von CustomDartSoftware mit einer frischen Claude-Code-Manager-Session fortsetzen.

Bitte sichere zunächst den vollständigen aktuellen Entwicklungsstand in Git, dokumentiere offene Arbeiten und aktualisiere die Übergabeunterlagen. Anschließend werde ich selbst `/handoff` auslösen.

Der neue Manager soll die Entwicklung anhand des folgenden Plans eigenständig fortsetzen.

## Übergeordnetes Ziel

Die vollständige Fertigstellung von CustomDartSoftware mit allen vorgesehenen Produktfunktionen.

Die Software soll möglichst einfach, zuverlässig, leistungsfähig, benutzerfreundlich und wartbar sein.

Bestehende Funktionalität, Erkennungsqualität, Sicherheit und Datenintegrität dürfen sich nicht verschlechtern.

Vermeide unnötige Komplexität, überflüssige Abstraktionen und wiederholte Nachbesserungsschleifen. Hinterfrage bestehende Lösungen, wenn ein einfacherer und nachweislich besserer Ansatz möglich ist.

## 1. Aktuellen Entwicklungsstand verifizieren

Prüfe nach dem Sessionwechsel den tatsächlichen Git-Stand und die laufenden beziehungsweise offenen Arbeiten.

Führe die erforderlichen Regressionstests auf dem neuesten integrierten Stand aus und dokumentiere einen eindeutigen Vergleichspunkt für die weitere Entwicklung.

Bekannte Fehler, übersprungene Tests und `xfail`-Fälle müssen nachvollziehbar bleiben. Ein grüner Testlauf darf nicht mit vollständiger Fehlerfreiheit gleichgesetzt werden.

## 2. Betriebssicherheit priorisieren

Bearbeite anschließend die kritischen Kamerapakete in sinnvoller Reihenfolge:

- P1.4: Fehlerhafte Zustandsübergänge nach einem Kameraprozess-Absturz verhindern.
- P1.2a: Sichere Leerbildaufnahme mit automatischer Prüfung und Objektveto.
- P1.1: Kameras beim normalen Softwarestart aktivieren und über Spielwechsel hinweg betriebsbereit halten.
- P1.2b/P1.2c: Sichere Leerbildbestätigung einschließlich Anzeige aller drei Kamerabilder.
- P1.3: Zuverlässige Erholung nach Weißabgleich und unnötigen Sperrzuständen.

Berücksichtige die Erkenntnisse und Regressionstests aus PK-18a, ohne dessen komplexe Architektur ungeprüft zu übernehmen.

Wähle möglichst einfache, robuste Lösungen. Ein vollständiger Architekturumbau ist nur sinnvoll, wenn sein tatsächlicher Nutzen und seine Sicherheit nachvollziehbar sind.

Nach Abschluss dieser Arbeiten soll ein gezielter Hardwaretest vorbereitet werden, bevor umfangreiche weitere Entwicklungen auf der neuen Kameraarchitektur aufbauen.

## 3. Gemeinsame Produktgrundlagen fertigstellen

Anschließend sollen insbesondere folgende Bereiche abgeschlossen werden:

- Spielerprofile, Gäste und Teams
- Backup, Wiederherstellung und Datenaufbewahrung
- Kameradiagnose und Kalibrierung über die Benutzeroberfläche
- Installation, Autostart, Updates und Rollback
- Noch fehlende grundlegende Bedienungs- und Statistikfunktionen

Die Reihenfolge darf anhand tatsächlicher technischer Abhängigkeiten angepasst werden.

Mögliche Performanceprobleme sollen zunächst gemessen und nur bei nachgewiesenem Bedarf optimiert werden.

## 4. Weitere Spielmodi und Produktfunktionen

Nach Fertigstellung der gemeinsamen Grundlagen sollen die weiteren vorgesehenen Funktionen und Spielmodi umgesetzt werden.

Dazu gehören insbesondere Cricket, Around the Clock, Bots und weitere Funktionen gemäß Pflichtenheft und Anforderungsplanung.

Gemeinsame Komponenten sollen sinnvoll wiederverwendet werden, ohne unnötig komplexe Universalarchitekturen aufzubauen.

Die MVP-Abnahme bleibt ein Zwischenziel. Das übergeordnete Ziel ist die vollständige Dartssoftware.

## 5. Systematische Gesamtprüfung

Die endgültige Abnahme umfasst alle vorgesehenen Pflichtfunktionen sowie reale Hardwaretests, längere Spielsitzungen, Spielwechsel, Wiederherstellung nach Fehlern, Bedienbarkeit und Ressourcenverbrauch auf dem Dell.

Vorherige Echtdaten und geschützte Prüfmengen dürfen nicht unkontrolliert zur Optimierung verwendet werden.

## 6. Eigenständige Entwicklungsarbeit und Subagenten

Du bist als Claude Opus Medium der Entwicklungsmanager und verantwortlich für Planung, Delegation, Qualitätskontrolle, Integration und Dokumentation.

**Solange Codex sein Wochenlimit erreicht hat, darfst und sollst du geeignete Claude-Subagenten für die Umsetzung einsetzen.**

Wähle die Modelle anhand der Aufgabe:

- **Sonnet** für überschaubare Implementierungen, UI, Werkzeuge, Tests und normale Entwicklungsarbeiten.
- **Opus** für komplexe Architekturfragen, schwierige Ursachenanalysen, Zustandsmaschinen und besonders anspruchsvolle sicherheitskritische Aufgaben.

Unabhängige Reviews erfolgen in getrennten, frischen Sessions. Besonders sicherheitskritische Änderungen benötigen entsprechend gründliche Prüfungen.

Sobald Codex wieder verfügbar ist, soll Codex Sol bevorzugt für Implementierung und unabhängige Reviews eingesetzt werden.

Nutze Modellkontingente effizient. Auf dem Dell dürfen ressourcenintensive Agenten und Tests nicht unkontrolliert parallel laufen.

Falls eine Lösung nach wiederholten Nachbesserungen weiterhin Probleme verursacht, untersuche die grundlegende Ursache, statt immer neue kleine Patches hinzuzufügen.

## 7. Arbeitsweise und Freigaben

Arbeite den Plan **kontinuierlich und eigenständig** ab.

Ich werde nicht immer am PC sein. Deshalb sollst du notwendige technische Entscheidungen selbst treffen und dokumentieren, ohne nach jedem Arbeitspaket auf meine Zustimmung zu warten.

Du darfst geeignete Änderungen implementieren, testen, unabhängig prüfen und nach erfolgreicher Freigabe in den Entwicklungsbranch integrieren.

Informiere mich bei wichtigen Meilensteinen über Fortschritt, Testergebnisse und Risiken. Die Berichte sollen deine Arbeit nicht unterbrechen.

Folgende Grenzen bleiben verbindlich:

- Keine echten Kamerazugriffe oder Hardwaretests ohne meine ausdrückliche Bereitschaftsmeldung.
- Keine Veränderungen an Rohaufnahmen oder bestätigter Ground Truth.
- Kein Push und kein Merge nach `main`.
- Keine destruktiven Git-Aktionen, die benötigte Entwicklungsstände oder Wiederherstellungspunkte gefährden.
- Auf dem Netzwerklaufwerk `Z:` ausschließlich lesen oder neue Dateien unter eindeutigen Namen hinzufügen. Vorhandene Dateien und Ordner dürfen niemals gelöscht, verändert, überschrieben, verschoben oder umbenannt werden.
- Keine eigenständige Einlösung zusätzlicher kostenfreier Codex-Limit-Resets.
- Nur ich löse `/handoff` aus.

Wenn eine Aufgabe wegen fehlender Hardwarefreigabe oder anderer verbindlicher Grenzen nicht durchgeführt werden kann, dokumentiere sie und arbeite eigenständig an anderen sinnvollen Aufgaben weiter.

## 8. Priorisierung

Die Reihenfolge lautet grundsätzlich:

1. Verifizierten Entwicklungsstand herstellen.
2. Betriebssicherheit und Kameraverwaltung abschließen.
3. Gemeinsame Produktgrundlagen fertigstellen.
4. Weitere Spielmodi und Funktionen entwickeln.
5. Vollständige Systemabnahme durchführen.

Diese Reihenfolge ist eine Orientierung und darf bei sinnvollen technischen Abhängigkeiten angepasst werden.

**Wichtig: Du hast die Freigabe, diesen Plan eigenständig umzusetzen. Es ist kein erneutes GO nach jedem Abschnitt erforderlich.**

Arbeite auf eine vollständig funktionsfähige, zuverlässige und langfristig wartbare Dartssoftware hin – nicht auf möglichst viele Commits, neue Komponenten oder zusätzliche Tests.
