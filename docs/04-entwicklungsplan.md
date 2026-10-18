# Meilensteinplan und Abnahme-Gates

**Prinzip:** Ein Meilenstein wird erst abgeschlossen, wenn seine überprüfbaren Kriterien erfüllt sind. Kein Frontend-Ausbau vor nachgewiesener Vision-Baseline.

| Phase | Ziel | Liefergegenstand / Gate |
|---|---|---|
| M0 | Repository-/Lizenz-Audit | Vergleichsmatrix, dokumentierte Build-/Lizenzlage, bevorzugte klassische Vision-Baseline; **Freigabe vor Integration** |
| M1 | Hardware- und USB-Diagnose | 3 Kameras parallel auf Ziel-PC; FPS/Frame-Drops/USB-Stabilität/CPU/RAM protokolliert; Strom-/Hub-Risiken bewertet |
| M2 | Kalibrierung | automatische Kalibrierung versucht und gemessen; optionale Fixpunkte, gespeicherte Wiederverwendung, Kamera-Zuordnung und Testbilder |
| M3 | Klassische Treffererkennung | reproduzierbare Einzelwurf-/Dreiwurf-Datensätze; Segmentklassifikation, Fusion, Unsicherheit, Board-Leer-Erkennung; erste Fehlermatrix |
| M4 | Robustheit Vision | Deduplizierung, verdeckte Spitzen, Herausziehen, Bounce-outs, Wiederverbindung, Diagnoseframes; Messwerte und Regressionstests |
| M5 | 501-Spiel-Engine | alle In-/Out-Regeln, Solo/2–4, Profile/Teams, Legs/Sets, Bust, Korrektur, Eventlog, Replay; Unit-Tests |
| M6 | Minimaler End-to-End-MVP | Vision→Backend→responsive Scoreboard, TV/PC/Mobil-Korrektur, Schnellstart, Checkout-Hilfe, Basisstatistik |
| M7 | Windows-Betrieb | Autostart, lokaler Netzwerkzugriff, SSH/RDP, Recovery, Backup, kontrollierte Updates und Rollback |
| M8 | Feldtest und MVP-Abnahme | reale Spielserien, Messung gegen vereinbarte Schwellen, Usability- und Ausfalltests, Dokumentation und Release |
| P1 | Nach MVP | historische Legs auswählbar, Ghost-Gegner-Replay, erweiterte Auswertungen und zusätzliche Themes nach separater Planung |

## Wichtige Abhängigkeiten
- Ohne Hardware sind M1–M4 nicht vollständig abnehmbar; bis dahin synthetische/öffentliche Beispiele nur als Vorarbeit kennzeichnen.
- M5 kann unabhängig von Kameras mit simulierten Dart-Ereignissen getestet werden, soll aber Vision nicht verdrängen.
- Vor M8 müssen **messbare Akzeptanzschwellen** für Erkennungsquote, Falschbuchungen, Latenz und Stabilität anhand M3/M4-Baseline abgestimmt sein.
- Vor Teammodus-Implementierung Teamregeln klären; vor Ghost-Gegner-Implementierung Replay-Semantik klären.

## Git-Workflow
Feature-Branches, kleine nachvollziehbare Commits, automatische Checks vor Merge, Release-Tags für freigegebene Dell-Versionen. Git-Repository enthält keinen produktiven SQLite-Datenbestand, keine Kamera-Diagnosebilder und keine privaten Konfigurationswerte.
