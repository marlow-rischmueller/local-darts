# Plan: Bereinigung, Vereinfachung, Fertigstellung (ab 22.11.2026, E-66)

Einziger gültiger Arbeitsplan. Ältere Pläne (`docs/archiv/04-entwicklungsplan-historisch.md`, `docs/archiv/TASKS-bis-2026-11-22.md`) sind
historisch. Stand der Pakete: `docs/TASKS.md`; laufende Arbeit: `docs/HANDOFF.md`.

## Ziel
Einfache, zuverlässige, wartbare Dartssoftware mit allen Funktionen aus Pflichtenheft (`docs/01-pflichtenheft.md`) und
Anforderungen v0.2 – nicht möglichst viel neuer Code.

## Ausgangslage (Analyse 22.11.)
- Erkennung Live-Test 1 (21.11.): 105 Würfe, 101 Feld richtig, 0 übersehen, 0 Phantom, 0 falsch `SICHER`.
- Engpass ist Komplexität: Buchungsfreigabe verteilt auf Worker, Bridge und Spielzustand; viele Review-Runden je Paket;
  Entwicklungswerkzeuge im Produktpaket; Tests nach Review-Runden statt Verhalten; Doku mit überholten Schichten.
- Reale Defekte aus Live-Test 1: Leerbild mit Hand angenommen (B5), Start-Sperre durch Weißabgleich, Kamera-Neustart bei
  jedem Spielwechsel; aus Analyse: I1 (LEER nach Worker-Absturz schließt Durchgang).

## Leitplanken
- **Nicht verschlechtern:** Funktionen, Erkennungsqualität, Sicherheit, Datenintegrität. Prüfmaßstab je Änderung:
  bestehende Tests grün, Replay-Ergebnis je Bildsatz identisch (bei verhaltensneutralen Änderungen) bzw. gemessen nicht
  schlechter, Safety-Sweep grün, kein falsches `SICHER`.
- **Prüfaufwand nach Risiko (E-66):**
  - *Kritisch* (Erkennung, Kameraverwaltung, Spielzustand/Buchung, Datenintegrität): Tests zuerst, Implementierung,
    unabhängiges Codex-Review in eigener Session.
  - *Normal* (UI, Werkzeuge, verhaltensneutrale Bereinigung mit Gleichheitsnachweis): Tests + Manager-Diffprüfung.
  - *Doku*: Manager.
  - Höchstens zwei Nachbesserungsrunden, danach Ansatz grundsätzlich prüfen (E-45).
- Kleine, getrennt prüfbare Commits auf `feature/mvp-auto-x01` bzw. kurzlebigen Paketbranches; kein Push, kein `main`.

## Phase 0 – Absichern
| ID | Inhalt | Klasse | Stand |
|---|---|---|---|
| B0.1 | Produktive Kalibrierung in den Datenstamm (E-67) | Normal | FERTIG |
| B0.2 | Git: integrierte Branches/Worktrees entfernt (`docs/BEREINIGUNG.md`) | Normal | FERTIG |
| B0.3 | Ausgangswerte: volle Suiten mit Testliste (JUnit) `.local/baseline-2026-11-22/` | Normal | LÄUFT |
| B0.4 | Replay-Referenz je Bildsatz über alle Captures (07./13./21.11.) und Datensätze, als Vergleichsdatei | Normal | OFFEN |

## Phase 1 – Betriebssicherheit (kritisch, Codex ab 27.11.)
| ID | Inhalt | Stand |
|---|---|---|
| P1.1 | Dauerhafter Kamerabetrieb (E-68): Worker bleibt über Spielwechsel und Testende aktiv; Spielwechsel = neue Marke + Neuanlauf des Automaten (wie Prozessstart ohne Kamera-Neustart); ohne Spiel Bereitschaftsmodus ohne Auswertung | OFFEN |
| P1.2 | PK-18e: neue Leer-Referenz nur nach Nutzerbestätigung mit drei frischen Bildern + automatisches Objektveto (E-63) | OFFEN |
| P1.3 | PK-18f: globale Helligkeits-/Farbänderung (Start-Weißabgleich) ohne Dauersperre erholen; Ursache Sperre 19:06 | OFFEN |
| P1.4 | I1: LEER nach Worker-Ausfall darf keinen Durchgang schließen (zuerst auf Hauptlinie reproduzieren) | OFFEN |

## Phase 2 – Bereinigung (verhaltensneutral)
| ID | Inhalt | Klasse | Stand |
|---|---|---|---|
| B2.1 | Ungenutzte Erkennungsoptionen entfernen (`axis_method=hough`, `position_method=end_supported`) mit Replay-Gleichheit | Kritisch (1 Review) | OFFEN |
| B2.2 | Werkzeuge: ein Replay-/Auswertungswerkzeug statt vier; einmalige Analysewerkzeuge (`pk10_*`) entfernen | Normal | OFFEN |
| B2.3 | Entwicklungsmodule (`dataset`, `evaluation`) vom Live-Pfad trennen, Abhängigkeiten prüfen | Normal | OFFEN |
| B2.4 | Teststruktur: Dateien nach Verhalten statt Review-Runde, Marker (`realdata`, `sweep`, `browser`), schnelle Kernsuite; keine Assertion entfällt (Testliste-Vergleich) | Normal | OFFEN |
| B2.5 | Ein Backup-Weg (DB, Kalibrierung, Captures, inkrementell nach Hash; E-62) | Kritisch | OFFEN |
| B2.6 | Doku vereinheitlichen: `CLAUDE.md`, `STATUS`, `TASKS`, `HANDOFF` kompakt; Architektur-Ist-Stand; überholte Pläne ins Archiv | Doku | FERTIG (Basis; laufend pflegen) |

## Phase 3 – Fertigstellung
Funktionsumfang aus der Anforderungsabdeckung (`docs/ANFORDERUNGEN-ABDECKUNG.md`, folgt). Reihenfolge: zuerst was den
Spielbetrieb vervollständigt (PK-18d Nachtrag per Board, PK-18h, Schnellstart, Profile/Statistik), dann Betrieb
(Kamera-/Kalibrierdiagnose im UI, Autostart, Update/Rollback), dann Teams und weitere Modi. Offene Detailentscheidungen
löst der Manager mit einfach änderbaren Vorgaben und dokumentiert sie.

## Phase 4 – Abnahme
Live-Test 2 nach Bereitschaftsmeldung des Nutzers mit vorab eingefrorener Prüfmenge; Kern-Akzeptanzfälle ausführen;
MVP-Abnahme; Merge nach `main` nur auf Nutzerfreigabe.

## Blocker
- Codex-Wochenlimit bis 27.11.2026 12:21 → Phase 1, B2.1, B2.5 bis dahin nur vorbereitet (Spezifikation, Tests, Aufträge).
- Hardware: echte Kameratests nur nach Bereitschaftsmeldung.
