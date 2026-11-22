# Meilensteinplan und Abnahme-Gates

**Prinzip:** Ein Meilenstein wird erst abgeschlossen, wenn seine überprüfbaren Kriterien erfüllt sind. Kein Frontend-Ausbau vor nachgewiesener Vision-Baseline. Die Laufzeit des Produkts ist in jedem Meilenstein vollständig lokal und offline.

**Änderung 18.10.2026 (M0-Review):** Reihenfolge präzisiert und neu nummeriert. Aufnahme/Replay (M1a), isolierter Baseline-Test (M2) und eine messwertbasierte Vision-Architekturentscheidung (M3) stehen jetzt **vor** der Integration in die eigene Anwendung. Zuordnung alt → neu: M1 → M1b, M2 → M4, M3 → M5, M4 → M6, M5 → M7, M6 → M8, M7 → M9, M8 → M10.

**Priorisierung 19.10.2026 (Nutzerentscheidung, D-12):**
- Die primäre Strategie ist die **Wiederverwendung einer bestehenden Open-Source-Darterkennung**. Zuerst wird in M2 untersucht, ob ThrowVision übernommen oder gezielt angepasst werden kann, einschließlich Leistung, Funktion und Lizenz von Code und Modellgewichten. M3 entscheidet auf Basis der tatsächlichen Ergebnisse.
- Die Architekturhypothese einer ereignisgesteuerten Erkennung (H-01, `docs/m3/H-01-zustandsbasierte-ereigniserkennung.md`) ist **nachrangig** und kein Auftrag zur Eigenentwicklung.
- Reduzierte Bildraten (5/10/15 fps, O-21) sind nur mögliche spätere Optimierungen. Sie werden **vor M2 nicht als Anforderung festgelegt**.
- Die Meilensteinfolge bleibt unverändert.

| Phase | Ziel | Liefergegenstand / Gate |
|---|---|---|
| M0 | Repository-Audit und technische Bestandsaufnahme | Dokumentenprüfung, Vergleichsmatrix, vorläufige Lizenzbewertung, empfohlene Test-Baseline, Risiken/offene Fragen, vorbereitete Experimente. **Ohne** Hardwaremessungen, Benchmarks, Genauigkeitsnachweise oder Integration fremder Komponenten. Abschluss nach Dokumentationsprüfung und Freigabe durch den Nutzer. |
| M1a | Minimale Aufnahme-/Replay-Grundlage | Aufnahme von bis zu 3 Kamerastreams mit Kamerazuordnung, Zeitstempeln und Aufnahmeparametern; Wiedergabe und reproduzierbare Übergabe an eine Erkennungspipeline; plattformübergreifendes Datenformat; automatisierte Tests auf macOS (Plan: `docs/m0/06-m1a-aufnahme-replay-plan.md`). **Abgeschlossen und fachlich abgenommen am 19.10.2026** (D-11; `docs/m1a/README.md` §18, bekannte Einschränkungen §18.3, Übertrag §18.4) |
| M1b | Hardware- und USB-Diagnose auf dem Dell | 3 × OV9732 parallel über Hub und aktive Verlängerung; Auflösungen/Formate, MJPEG, tatsächliche FPS, Frame-Drops, CPU/RAM, Stabilität, Kamerazuordnung protokolliert; Strom-/Hub-Risiken bewertet; erster Datensatz mit dem M1a-Werkzeug. **Übertrag aus M1a (§18.4):** Backendwahl DSHOW vs. MSMF und Modusaushandlung je Kamera (O-23, R-34), MSMF-Bildwiederholungen (O-22, R-33), effektive ≈ 29 statt 30 fps (O-24), verfügbare niedrigere MJPG-Modi (O-21), PNG-Durchsatz am Dell und O-20-Entscheidung (R-24), virtuelle Kameras/Indexzuordnung (R-36), Python 3.13 auf dem Dell (R-30), W-5-Reste; Kamera-FPS, verschiedene Bilder/s und Aufnahme-FPS getrennt ausweisen |
| M2 | ThrowVision als isolierte Baseline testen | festgehaltener Commit in separater Testumgebung (ADR-0002, D-2); klassische und hybride Erkennung vergleichen, soweit die Implementierung es zulässt; Kalibrierung, Genauigkeit, Latenz, CPU-/Inferenzlast gemessen; Messprotokoll mit Datensatzreferenz; Erkennung bei ausgedünnter Bildrate (30/15/10/5 fps per Replay) vergleichen, Erkennungs-FPS getrennt von Kamera-FPS ausweisen (O-21) |
| M3 | Vision-Architekturentscheidung | ADR auf Basis der M1b/M2-Messwerte: Wiederverwendung von ThrowVision-Komponenten vs. eigene Pipeline; Fusionsverfahren; benötigte Kamera- und Erkennungs-FPS (O-21); Lizenzprüfung der zu übernehmenden Teile |
| M4 | Kalibrierung in der eigenen Anwendung | automatische Kalibrierung mit optionalen Fixpunkten, gespeicherte Wiederverwendung, Kamera-Zuordnung; Messwerte |
| M5 | Treffererkennung (klassisch/ML/hybrid) | reproduzierbare Einzelwurf-/Dreiwurf-Datensätze; Segmentklassifikation, Fusion, Unsicherheit, Board-Leer-Erkennung; erste Fehlermatrix; bei ML gemessene CPU-Inferenzzeit; tatsächlich verarbeitete Erkennungs-FPS je Kamera gemessen (O-21) |
| M6 | Robustheit Vision | Deduplizierung, verdeckte Spitzen, Herausziehen, Bounce-outs, Wiederverbindung, Diagnoseframes, Plausibilität von Backend-Bildern (Schwarz-/Fehlbilder, Wiederholungen; R-33, R-35); Messwerte und Regressionstests (Replay aus M1a) |
| M7 | 501-Spiel-Engine | alle In-/Out-Regeln, Solo/2–4, Profile/Teams, Legs/Sets, Bust, Korrektur, Eventlog, Replay; Unit-Tests |
| M8 | Minimaler End-to-End-MVP | Vision→Backend→responsive Scoreboard, TV/PC/Mobil-Korrektur, Schnellstart, Checkout-Hilfe, Basisstatistik |
| M9 | Windows-Betrieb | Autostart, lokaler Netzwerkzugriff, SSH/RDP, Recovery, Backup, kontrollierte Updates und Rollback |
| M10 | Feldtest und MVP-Abnahme | reale Spielserien, Messung gegen vereinbarte Schwellen, Usability- und Ausfalltests, Dokumentation und Release |
| P1 | Nach MVP | historische Legs auswählbar, Ghost-Gegner-Replay, erweiterte Auswertungen und zusätzliche Themes nach separater Planung |

## Wichtige Abhängigkeiten
- M1a ist plattformunabhängig; Code und Tests entstanden auf macOS, die Windows-Prüfung und die erste echte Kameraaufnahme erfolgen auf dem Windows-Haupt-PC *(geändert 18.10.2026, D-9)*. M1b, M2 und M4–M6 sind ohne Zielhardware nicht abnehmbar; Vorarbeiten mit synthetischen/öffentlichen Daten nur als Vorarbeit kennzeichnen. macOS-Ergebnisse gelten nicht als Windows-Nachweis.
- Die Integration in die eigene Anwendung (ab M4) beginnt erst nach der Architekturentscheidung M3.
- M7 kann unabhängig von Kameras mit simulierten Dart-Ereignissen getestet werden, soll aber Vision nicht verdrängen.
- Vor M10 müssen **messbare Akzeptanzschwellen** für Erkennungsquote, Falschbuchungen, Latenz und Stabilität anhand der Baselines aus M2 und M5/M6 abgestimmt sein.
- Vor Teammodus-Implementierung Teamregeln klären (Pflichtenheft §5, O-07); vor Ghost-Gegner-Implementierung Replay-Semantik klären.

## Entwicklungsumgebung
Drei getrennte Rechner (Einzelheiten: `docs/07-umgebungen.md`): MacBook (Entwicklung bis M1a Schritt 2), **Windows-11-Haupt-PC** (Entwicklung ab der Übergabe vom 18.10.2026, Windows-Kompatibilitätstests, Funktionsproben mit einer Kamera) und **Dell OptiPlex 3090 SFF** mit Windows 11 Pro (Produktivsystem, verbindliche USB-, CPU- und Hardwaretests ab M1b). Haupt-PC und Dell sind verschiedene Rechner; Messwerte vom Haupt-PC gelten nicht für den Dell. Wechsel ausschließlich über das gemeinsame Git-Repository. Fremdsoftwaretests (M2) laufen in einer separaten Testumgebung außerhalb des Projekt-Repositorys.

## Git-Workflow
Feature-Branches, kleine nachvollziehbare Commits, automatische Checks vor Merge, Release-Tags für freigegebene Dell-Versionen. Git-Repository enthält keinen produktiven SQLite-Datenbestand, keine Kamera-Diagnosebilder oder Aufnahmen, keine Fremdmodellgewichte und keine privaten Konfigurationswerte.
