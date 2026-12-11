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
    unabhängiges Review in eigener frischer Session (Codex; während Codex-Limit Claude-Subagent, kritisch Opus – E-77).
- **Arbeitsauftrag 23.11. (E-77, `docs/quellen/Nutzerauftrag_2026-11-23_Fertigstellung.md`):** eigenständig in der
  Reihenfolge verifizierter Stand → Phase 1 → Produktgrundlagen → Spielmodi/Funktionen → Systemabnahme; während des
  Codex-Limits Claude-Subagenten (Sonnet normal, Opus komplex/sicherheitskritisch); danach Codex bevorzugt.
  - *Normal* (UI, Werkzeuge, verhaltensneutrale Bereinigung mit Gleichheitsnachweis): Tests + Manager-Diffprüfung.
  - *Doku*: Manager.
  - Höchstens zwei Nachbesserungsrunden, danach Ansatz grundsätzlich prüfen (E-45).
- Kleine, getrennt prüfbare Commits auf `feature/mvp-auto-x01` bzw. kurzlebigen Paketbranches; kein Push, kein `main`.

## Phase 0 – Absichern
| ID | Inhalt | Klasse | Stand |
|---|---|---|---|
| B0.1 | Produktive Kalibrierung in den Datenstamm (E-67) | Normal | FERTIG |
| B0.2 | Git: integrierte Branches/Worktrees entfernt (`docs/BEREINIGUNG.md`) | Normal | FERTIG |
| B0.3 | Ausgangswerte: volle Suiten mit Testliste (JUnit) `.local/baseline-2026-11-22/` | Normal | FERTIG |
| B0.4 | Replay-Referenz je Bildsatz über alle Captures (07./13./21.11.) und Datensätze, als Vergleichsdatei | Normal | FERTIG (Captures; Datensätze über `test_dataset_regressions.py`) |

## Phase 1 – Betriebssicherheit (kritisch; Reihenfolge P1.4 → P1.2a → P1.1 → P1.2b/P1.2c → P1.3, E-69/E-73; sofort mit Claude-Subagenten, E-77)
Vorher: Vergleichspunkt (volle Vision-/App-/Node-Suite auf aktuellem HEAD, bekannte Fehler/Skip/xfail aufgelistet).
Danach: gezielten Hardwaretest vorbereiten (Ablauf, Prüfmenge, Abbruchkriterien); Durchführung nur nach Bereitschaftsmeldung.
| ID | Inhalt | Stand |
|---|---|---|
| P1.1 | Dauerhafter Kamerabetrieb (E-68): Worker bleibt über Spielwechsel und Testende aktiv; Spielwechsel = neue Marke + Neuanlauf des Automaten (wie Prozessstart ohne Kamera-Neustart); ohne Spiel Bereitschaftsmodus ohne Auswertung | FERTIG `9e177fe` (E-81: `rearm` immer unbestätigt; E-82: Bestätigung an Live-Anlauf gebunden) |
| P1.2 | PK-18e: neue Leer-Referenz nur nach Nutzerbestätigung mit drei frischen Bildern + automatisches Objektveto (E-63) | P1.2a FERTIG `4f0d67f` (E-79); P1.2b Schritt 1 FERTIG `bb6cbfb` (E-80); Schritt 2 FERTIG `e94d116` (E-83/E-84); P1.2c FERTIG `af29822` (E-85) |
| P1.3 | PK-18f: globale Helligkeits-/Farbänderung (Start-Weißabgleich) ohne Dauersperre erholen; Ursache Sperre 19:06 | ERLEDIGT ohne eigenes Paket (E-91: Raumlicht stört nicht, Board-Licht aus sperrt sicher; Licht-Hinweis in L1) |
| P1.4 | I1: LEER nach Worker-Ausfall darf keinen Durchgang schließen (zuerst auf Hauptlinie reproduzieren) | FERTIG `e47b794` (E-78) |

## Phase 2 – Bereinigung (verhaltensneutral)
| ID | Inhalt | Klasse | Stand |
|---|---|---|---|
| B2.1 | Ungenutzte Erkennungsoptionen entfernen (`axis_method=hough`, `position_method=end_supported`) mit Replay-Gleichheit | Kritisch (1 Review) | ENTFÄLLT (E-72: nicht tot) |
| B2.2 | Werkzeuge: ein Replay-/Auswertungswerkzeug statt vier; einmalige Analysewerkzeuge (`pk10_*`) entfernen | Normal | FERTIG: Einmalwerkzeuge entfernt `da5e787`; Replay-Werkzeuge bleiben getrennt (E-71) |
| B2.3 | Entwicklungsmodule (`dataset`, `evaluation`) vom Live-Pfad trennen, Abhängigkeiten prüfen | Normal | ENTFÄLLT (nicht im Live-Pfad geladen) |
| B2.4 | Teststruktur: Dateien nach Verhalten statt Review-Runde, Marker (`realdata`, `sweep`, `browser`), schnelle Kernsuite; keine Assertion entfällt (Testliste-Vergleich) | Normal | FERTIG `23d1826` + B2.4b; Echtdaten-Marker = vorhandener `replay` (alle 123 Echtdatentests markiert) |
| B2.5 | Ein Backup-Weg (DB, Kalibrierung, Captures, inkrementell nach Hash; E-62) | Kritisch | FERTIG mit F3.4 `d4f2e52` (inkrementell → späteres Paket, E-99) |
| B2.6 | Doku vereinheitlichen: `CLAUDE.md`, `STATUS`, `TASKS`, `HANDOFF` kompakt; Architektur-Ist-Stand; überholte Pläne ins Archiv | Doku | FERTIG (Basis; laufend pflegen) |

## Phase 3 – Fertigstellung
Grundlage: `docs/ANFORDERUNGEN-ABDECKUNG.md` (136 MUSS: 47 umgesetzt, 39 teilweise, 16 fehlen, 6 unklar, 28 kein Produktmerkmal (Governance/Prozess) – Sichtung,
kein Testnachweis). Reihenfolge nach Nutzen für den Spielbetrieb; offene Details löst der Manager mit einfach
änderbaren Vorgaben (in `DECISIONS.md`).
| ID | Inhalt (Anforderungen) | Klasse | Stand |
|---|---|---|---|
| F3.1 | Korrektur-Rest: Nachtrag per virtuellem Board (ex PK-18d), Testmodus-Zähler (ex PK-18h), Knopftexte | Normal/Buchung kritisch | F3.1a Nachtrag FERTIG `321fbce`; F3.1b FERTIG `5968f51` |
| F3.2 | Profile und Gäste, Spielerauswahl, Schnellstart, Teams (GAME-014, PROF-001, RULE-003, DATA-001) | Kritisch (Datenmodell) | F3.2a FERTIG `772d241` (E-88; Reviews 1–5, Rest UI per Manager-Diff; App 2102/0, Node 471/0); F3.2b Teams FERTIG `9a647e4` (E-104) |
| F3.3 | Statistik: Average, First-9, Checkout-Quote, Verlauf; Export CSV/JSON (STAT-001/002, GAME-015, DATA-004..006) | Normal (aus Ereignissen berechnet) | FERTIG Basis `84bb004`; F3.3b Dauer/Heatmap FERTIG `1fe8570`; F3.3c erweitert (First 12/15, Doppelquote, Trefferhäufigkeit) FERTIG `70fdaa2` |
| F3.4 | Backup im Server verdrahtet, inkrementell, Wiederherstellung im UI; Aufbewahrung/Löschung (BKP-001, PRIV-002/003) – zusammen mit B2.5 | Kritisch | FERTIG `d4f2e52` (E-99: lokale geprüfte Generationen, Restore-CLI, Hauptlinien-Transfer; Reviews 1–4, letzte Punkte per Manager-Diff); PRIV-002-Bereinigung und inkrementeller Transfer später |
| F3.5 | Kamera-Diagnose und -Zuordnung im UI (CAM-003/004/006, DET-008, PERF-003) | Normal (a) / Kritisch (b) | FERTIG (F3.5a, F3.5b1 `61b47a1`, F3.5b2 `10f4146`) |
| F3.6 | Kalibrierung im UI geführt, Versionierung, Kalibrierversion im Match (CAL-001..010, DATA-BASE-002) | Kritisch (Erkennung) | SPEZ `docs/pakete/F3.6-kalibrierung.md`; a FERTIG `fc8965f` (E-102); b FERTIG `6c597d1` (E-105/E-106; Echtlauf nach Bereitschaftsmeldung) |
| F3.7 | Betrieb: Autostart, Update/Rollback lokal, Pause/Unterbrechung, Regelhilfe (OPS-001/002/003/005, GAME-012/013, RULE-002) | Normal | F3.7a Autostart VERWORFEN (E-147, nur Desktop-Verknüpfung); F3.7b FERTIG `a1a3eee` (vereinfacht E-103; Einrichten auf dem Dell mit Nutzer); F3.7c Diagnose-Export FERTIG `2f06eca` |
| F3.8 | UI: TV/Mobil-Feinschliff, S/D/T-Kürzel, Barrierefreiheit (UI-001/002/005/007/008/011/014) | Normal | F3.8a Tastatur FERTIG `234158c`; F3.8b FERTIG (Hilfe, Anzeigeoptionen, kompakte Karten, Viewport-Matrix, E-75); F3.8c Konfig vom Server FERTIG `d340e7c`; F3.8d FERTIG `a650d7c` (Touch-Ziele ≥ 44 px, E-128) |
| F3.9 | Bots (BOT-001) | Kritisch (Buchung) | FERTIG `8600059` (E-101) |
| F3.10 | SOLL/KANN-Modi (Cricket, Around the Clock u. a.) und weitere Statistiken – nach MVP-Abnahme, Pflicht bis zur endgültigen Fertigstellung (E-73) | Kritisch (Spielzustand) | SPEZ `docs/pakete/F3.10-spielmodi.md`; F3.10a FERTIG `8bdf461` (modular, Count Up Vorschau, E-111/E-113); F3.10b1 FERTIG `eeae584` (Around the Clock, Bob's 27, Segment Training, Vorschau); F3.10b2 FERTIG `3529bf0` (Round the World, 121/Random Checkout, 170er-Finish, Vorschau); F3.10c1 FERTIG `7c0e825` (Cricket Standard/Cut-Throat/No Score, Vorschau); F3.10c2 FERTIG `3ddadf4` (Tactics/Random/Hidden); F3.10d FERTIG `b10dd8a` (Catch 40, Highscore, Target/Checkout Training); F3.10e1 FERTIG `fa61bc9` (Shanghai, Halve-It, Bermuda); F3.10e2 FERTIG `d917c06` (Killer, Gotcha, Elimination); F3.10f FERTIG `16ef8b1` (Ausbullen manuell); F3.10g FERTIG `b7ca02e` (Turnier K.-o., Schema 4); F3.10h1 FERTIG `897bfb4` (Spielerstatistik); F3.10i1 FERTIG `4b2ad33` (Arcade); F3.10h2 FERTIG `cbfc7c7` (Trainingsverlauf/Ziele); F3.10i2 FERTIG `57dec42` (Ghost-Bot); Regelblätter alle freigegeben (E-133, Statusumstellung Paket R nach HW2); MODE-008 (KANN) als prototypische Regelblätter `docs/regeln/arcade-entwuerfe.md` erfüllt (03.12.), Umsetzung als Modi = Nutzerentscheidung |
| F3.11 | Startreihenfolge (A), automatisches Ausbullen (B), Spielerzahl (C, bis 16 nach E-139), freier Startwert (X), Turnier-Baukasten (D1, D1+, D2 Swiss, D3 Double Elimination) | A normal, B/C/X/D kritisch | SPEZ `docs/pakete/F3.11-reihenfolge-ausbullen-spieler-turnier.md`; A, B, C (`cb8b8f5`), X (`a77b6a7`), D1 (`8fa9092`), Grenzen 16 (`e5c2644`), D1+ (`4494271`), D1+b (`c2c0637`), D2 Swiss (`6b4c1af`), D3 Double Elimination (`eabed2e`) FERTIG |
| F3.12 | Nach D3 (E-140): Punkteansage offline DE/EN (SND-001), Spielstärke Elo je Profil, Meilensteine, Handicap-Vorschlag; danach MODE-008 (KANN, neue Arcade-Spiele) | Normal (Ansage/Anzeige), Elo/Vorschlag normal (aus Ereignissen berechnet) | FERTIG: F3.12a Punkteansage (`48c5369`), F3.12b Elo + Handicap-Vorschlag (`95339b9`), F3.12c Meilensteine (`d833a0b`); MODE-008 per Regelblatt-Entwürfen (E-141) |
| F3.13 | Nach E-142/E-143: Umschalten `/` → neue Oberfläche (alte unter `/alt` als Fallback) vor HW3; Arcade-Modi A1 Bingo+Golf, A2 Schatzsuche+Weltraum, A3 Schiffe (3 Stufen); danach S1 Selbsttest beim Start, R1 Revanche, N1 Netzlaufwerk-Sicherung per Klick | Arcade/Revanche kritisch (Spielzustand), Rest normal | SW FERTIG `d612aab`; A1 `178dbaf`, A2, A3 FERTIG (Vorschau, Nutzertest offen); S1 `38aae44`, R1 `11bb37f`, N1 `bcc28b2` FERTIG (N1 Echtlauf auf Z: in HW3 06.12. erfolgreich) |
| U2 | Oberfläche überarbeiten: intuitiv, wenige Klicks, Apple-Designprinzipien (Nutzerauftrag 30.11., E-108) | Normal (UI) | FERTIG: U2a `d59b029`, U2b `95b3bd0` (Screenshots `.local/u2/`) |
| U3 | Produktreife: Übersichtsseite, Beenden, Spielseite ohne Test-Anmutung, Kalibrierung erklärt (E-112) | Normal (UI) | FERTIG `aa4236f` (Screenshots `.local/u3/`; Nutzerabnahme in HW2) |

Hardwareabhängige MUSS-Nachweise (Latenz, Dauerbetrieb, Offline am Dell; PERF-001/004/005, REL-001, NFR-001, OFF-002)
werden in Phase 4 gemessen.

## Phase 4 – Abnahme
Live-Test 2 nach Bereitschaftsmeldung des Nutzers mit vorab eingefrorener Prüfmenge; Kern-Akzeptanzfälle ausführen;
MVP-Abnahme (Zwischenziel, E-73); danach F3.10 und Restfunktionen bis zur endgültigen Fertigstellung; Merge nach `main` nur auf Nutzerfreigabe.

## Blocker
- Codex-Wochenlimit bis 27.11.2026 12:21 → kein Blocker mehr: Umsetzung mit Claude-Subagenten (E-77).
- Hardware: echte Kameratests nur nach Bereitschaftsmeldung.
