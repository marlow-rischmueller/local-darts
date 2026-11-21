# Status

## 21.11.2026, 17:40: LIVE-TEST VORBEREITET (SIMULIERT/REPLAY geprüft, Hardwareprüfung ausstehend)
`feature/mvp-auto-x01` Code-Stand `01eb114`: PK-19a Bestätigungsmodus (`bbd53ec`, E-58), PK-16k Kameraausfall/Zuordnung
Regel B R10 (`1033cb8`, E-56/E-59/E-60), PK-19c Capture bei unklarer Zuordnung (`303e99d`), Layout-Fix `18568ab`. Alle
Pakete unabhängig freigegeben. Abschlusslauf seriell (`.local/integ-final/summary.txt`): Vision alle 81 Dateien grün
(4627, Safety-Sweep 94 + 1 Skip, 4 bekannte xfail), App 1791 grün/4 Skip, Node 364/364. Anleitung
`docs/m3/PK-19-livetest-anleitung.md`, Aufnahmeplan `docs/m3/PK-19-aufnahmebedarf.md`. Nächstes: Hardwareprüfung nach
Bereitschaftsmeldung; danach PK-19b, Replay-Adapter.

## 20.11.2026: Entwicklung wieder aufgenommen (E-43)
PK-16k Runde 4 läuft (Codex, gleiche Session), PK-18c parallel (Sonnet, nur App). Aufnahmebedarf: `docs/m3/PK-19-aufnahmebedarf.md`. PK-18c Checkout-Vorschläge integriert `644e462` (Review FREIGABE; App 1231 grün, Node 298 grün). Vision-Code unverändert seit `88618a8`. Keine Hardware.

## 14.11.2026, 11:00: PAUSE bis Codex-Reset 20.11. 02:42 (E-42); PK-16k nicht integriert
Integrierter Stand `feature/mvp-auto-x01` = `88618a8` (PK-16i-2) + Doku, alle Tests grün, spielbar. PK-16k
(Kameraausfall-Matrix, SIMULIERT) nach 3 Runden und 2 Reviews (NACHBESSERN) mitten in Runde 4 durch das
Codex-Wochenlimit unterbrochen; WIP `f542cd4` im Worktree `pk16k`, ungeprüft. Offene Review-Befunde: Rauschen
verhindert im Live-Zeitpfad Ruhe (HOCH), Doppelbuchung bei langer Kameraverzögerung (HOCH). E-41: Restsperre bei
schnellem Sichtwechsel und bis +0,4 s Latenz vorläufig angenommen. Danach: PK-18c, PK-18b, PK-18a, PK-16j-b, PK-16g.

## 14.11.2026, 01:30: PK-16i-2 integriert (REPLAY/SIMULIERT, kein Hardwaretest)
Fusion nutzt Spitzen je Kamera als gewichtete Messung, grobe Fehllagen werden als prüfbedürftig gekennzeichnet
(`88618a8`, Review FREIGABE). Replay Baseline `4a7a2fa` → jetzt (bestätigte Felder richtig/falsch): Schwarz
3/13 → 14/2, Silber 49/4 → 51/2, 07.11. 1/4 → 5/0, Hand 70/15 → 78/7; kein falsches `SICHER`; Entnahmen 32/32;
Mehrlaufzeit ≤ +4 ms je Bildsatz. Gesamttests dateiweise grün (3994). Spieltest am Board steht aus (Kamerasperre).
Nächstes: PK-16k Kameraausfall-Matrix (Simulation).

## 13.11.2026, 20:05: PK-16h, PK-16j-a, PK-16i-1 integriert (REPLAY/SIMULIERT, kein Hardwaretest)
Stand `60bf21b` auf `feature/mvp-auto-x01`, jeweils mit unabhängiger Codex-FREIGABE: PK-16h (Leerbild-Neuaufnahme,
Schlussprüfung), PK-16j-a (Replay-Messwerkzeug), **PK-16i-1 (Bruchstücke zusammenführen; fünf Reviewrunden, E-40/E-40a:
zusammengeführte Beobachtungen nie `SICHER`)**. Gemessen per Replay auf gespeicherten Captures (bestätigte Felder
richtig/falsch, vorher → jetzt): Schwarz 3/13 → 14/2, Silber 49/4 → 50/3, 07.11. 1/4 → 5/0, Hand 85 70/15 → 78/7;
kein falsches `SICHER`, Entnahmen 32/32. Laufzeit: 78 von 262 Bildsätzen über +10 ms (max. +45 ms, Median ~90 ms).
Gesamtsuiten vom Manager am 13.11. auf dem Dell, dateiweise mit Echtdaten: Vision alle Dateien grün (3 `xfail`
bekannte Grenze Lagesprung, 1 `xfail` E-33, 1 Skip frischer Seed; `.local/pk16j/integration-3b25a80/`), App 1183
grün, 4 übersprungen. Offen: Silber 3 statt ≤ 2 Feldfehler, grobe Fehllagen nur `UNSICHER` statt eigens
gekennzeichnet (→ PK-16i-2, läuft), Laufzeitbudget. Nicht nachgewiesen: alles am echten Board (Kamerasperre bis
Nutzermeldung).


## 13.11.2026, 01:15: Zweiter Live-Spieltest am Dell (HARDWARE, gemessen)
Stand `dc2010f`. Zwei vollständige 501-Double-Out-Spiele, 34 Aufnahmen, 90 automatische Darts. **Bestanden:**
Entnahmeerkennung (34 von 34 Aufnahmen durch Entnahme bestätigt, kein Zusatztreffer beim Ziehen), Teilentnahme,
Hand vor dem Board, Fehlwurf, Korrektur, Bust/Checkout/Sieg/Bericht. **Nicht bestanden:** Leerbild-Neuaufnahme
(Ursache geklärt, PK-16h). **Treffergenauigkeit ungenügend:** 14 von 90 Feldern falsch (Untergrenze), stark
abhängig vom Kamera-Spread; Nutzerbewertung „inakzeptabel“ (PK-16i). Bericht `docs/m3/PK-16-spieltest-2-ergebnis.md`.
Sicherung auf `Z:` ausstehend (Ziel nicht erreichbar).

## 12.11.2026, abends: PK-16b integriert, Software bereit für den zweiten Spieltest
Aktuell, SIMULIERT und REPLAY, kein Hardwaretest. `feature/mvp-auto-x01` enthält mit `df41192` alle vier Pakete
PK-16a, b, c, d, jeweils mit unabhängiger Codex-FREIGABE (PK-16b: sieben Reviewrunden, E-37).
Gemessen vom Manager am 12.11. auf dem Dell auf `df41192`: volle Vision-Suite mit Echtdaten und Live-Captures
(38 min): 2404 grün, 1 übersprungen, 4 `xfail` (E-33 Replaytest; 3 bekannte Grenze Lagesprung);
Ausgabe `.local/pk16b/vision-voll-df41192.txt`. App 1183 grün, 4 übersprungen (Symlink-Recht). Node 296 grün.
Nicht nachgewiesen: alles am echten Board (Entnahme PK-16c, Leerbild-Neuaufnahme PK-16b, vollständiges 501 mit
Checkout). Testanleitung: `docs/m3/PK-16-spieltest-anleitung.md`.

## 12.11.2026, 14:20: Zwischenstand (überholt)
Aktuell, SIMULIERT und REPLAY, kein Hardwaretest. Integriert in `feature/mvp-auto-x01` (`3ea26a5`), jeweils mit
Codex-FREIGABE: PK-16a (Auswertungswerkzeug), PK-16d (Statuszeile), **PK-16c (Entnahmeerkennung, Leerradius wieder
350 mm)**. **Nicht integriert:** PK-16b (Leerbild-Neuaufnahme, Nachbesserung läuft).
Gemessen vom Manager am 12.11. auf dem Dell: PK-16c-Branch `be4ffc5`, volle Vision-Suite mit Echtdaten (39 min):
2311 grün, 1 rot (bekannter Replaytest, im Hauptbranch `xfail`, E-33), 1 übersprungen, 3 `xfail` (bekannte Grenze
Lagesprung bei steckenden Darts). Integrierter Stand: 79 gezielte Vision-Tests grün, 4 `xfail`; App 1112 grün,
4 übersprungen. Datensatz Dev und Probe (85 handplatzierte Darts, Automat): alle Ergebnisse identisch zum Stand vor
PK-16c (70 Feld korrekt, 1 `SICHER`, 0 falsch `SICHER`, Entnahme 32 von 32). Echte R1-Entnahme aus dem Live-Test im
Replay: kein Phantomtreffer, `LEER` nach 1,1 s. Nicht nachgewiesen: alles am echten Board.

## 11.11.2026: Auswertung des Live-Tests, Ursache der Entnahmeprobleme
Aktuell, REPLAY an Originalcaptures, kein Hardwaretest. 36 Captures (nicht 38: zwei `calibration`-Ordner mitgezählt),
34 gewertete Darts, 2 vom Spiel abgelehnt; 6 vom Nutzer korrigiert, 26 unkorrigiert akzeptiert, keine Ground Truth,
keine Trefferquote. Entnahmefehler reproduziert und erklärt, Entwurf festgelegt (`docs/m3/PK-16c-entnahme-entwurf.md`,
E-31). Reviews Runde 1 zu PK-16a, PK-16b, Statuszeile und 190 mm: alle NACHBESSERN (`docs/reviews/PK-16.md`), nichts
davon integriert. 190 mm (`4840fc6`) ist im Branch noch aktiv und wird mit PK-16c zurückgenommen.

**Suiten Hauptbranch `f6864d4`, 11.11.2026, Dell, aktuell gemessen:** `app` 1109 grün, 4 übersprungen (Windows-Symlink).
`vision` mit `LOCALDARTS_TEST_DATA` (30 min): 2262 grün, **2 rot**, 1 übersprungen, 1 `xfail` (E-33). Rot:
`test_detection_motion.py::test_real_replay_without_repeating_the_last_frame_reaches_rest` (`LEER` fehlt bei 1 von 32
Entnahmen, `probe-2026-11-06/0011_P02-04`; am 07.11. vor der 190-mm-Änderung 32 von 32, Zusammenhang naheliegend, nicht
einzeln nachgewiesen) und `test_live.py::test_user_interrupt_during_api_recording_closes_cleanly` (bereits früher
sporadisch, Ursache offen).

## Historisch – 07.11.2026 Abend: erster Live-501-Test durchgeführt
Drei OV9732 live betrieben; Board-UI, Mauskorrektur, Scoreboard, Bestätigung grundsätzlich funktionsfähig.
38 Wurf-Captures (2 Läufe), ~193 MB, gesichert nach `Z:` (Manifest mit SHA-256). Trefferkorrektheit noch nicht
ausgewertet. Entnahmeerkennung hing teils bei Teilentnahme; Nachbesserung Leerradius 190 mm (`4840fc6`), nur simuliert
geprüft. Reviews ausstehend, Replaytest 20/130 rot, kein Checkout-Spiel abgeschlossen. Details: `docs/HANDOFF.md`.

## Historisch – Vorbereitung 07.11.2026: erster Live-501-Test

Codex koordiniert gemäß neuem Nutzerauftrag; Plan `docs/m3/PK-15-live501-spieltest.md`.
UI/Spielkommandos und Worker/Bildarchiv in zwei isolierten Worktrees in Arbeit,
unabhängiges Review läuft. Noch keine aktuelle Hardwareprüfung oder MVP-Abnahme.
Gezielte Nachprüfung der unveränderten Erkennung auf Basis `5a3c8d4` mit vorhandenen
Replaydaten: **152 bestanden, 1 fehlgeschlagen** (351,44 s; DetectionMachine,
Leererkennung, bekannter Mehrdeutigkeits-Replaytest). Fehler bestätigt: 20/130 statt
höchstens 10 % mehrdeutig. Schwellen und Test unverändert; diagnostischer Spieltest
bleibt mit vorläufiger UNSICHER-Wertung und manueller Korrektur vorgesehen.

**Stand:** 07.11.2026, Branch `feature/mvp-auto-x01`. Die reale Repository- und Testlage hat Vorrang vor diesem Text.

## Umgebung (AKTUELLE_HARDWARE)
Dell OptiPlex 3090, i3-10100, 16 GB, UHD 630, Windows 11 Pro 26200, Python 3.13.16, Node 24.22.1, Codex CLI 0.166.0 (ausführbar geprüft).
Das Repo entspricht exakt dem Snapshot vom 25.10.2026 (`diff -rq` leer); `main` = `7b922d9`.

## Ergebnisse
| Prüfung | Status | Ergebnis |
|---|---|---|
| `vision`-Suite | AKTUELLE_HARDWARE, Commit `01a4cfb` | 288 passed (vorher 2 failed, Ursache: geerbtes Strg+C-Attribut, E-05) |
| 3 Kameras parallel, 8 s, DSHOW, MJPG 1280×720 | AKTUELLE_HARDWARE | 29,83 / 29,51 / 28,98 fps, 0 Fehler, 0 Wiederholbilder |
| Identität per SIFT gegen Referenzbild | AKTUELLE_HARDWARE, 1 Einzelbild je Kamera | DSHOW 0 = S16 (594 Inlier), 1 = S20 (587), 2 = S15 (631); Fremdpaare ≤ 69 |
| Abweichung gegen Kalibrierung vom 24.10. | AKTUELLE_HARDWARE | maximal 3,4 / 3,4 / 5,3 px an den Kalibrierpunkten |
| dartscore-Upstream-Tests | NOT_RUN | Ausführung externen Codes blockiert |
| dartscore 501-Spiel, 45 Darts | HISTORISCH_BERICHTET | keine Soll-Liste, keine Trefferquote |
| 51 Kern-Akzeptanzfälle | NOT_RUN | siehe `TASKS.md` |
| 3 Kameras, Lichtring an, `dataset check` | AKTUELLE_HARDWARE, 06.11.2026 | je 29,7 FPS, MJPG, 1280×720, 0 Wiederholbilder, Identität per Bildinhalt; S16 0, S20 1, S15 2 |
| Kalibrierung `2026-11-06_abend` | AKTUELLE_HARDWARE | ANGENOMMEN, CV-RMS 0,69 / 0,70 / 0,78 mm, vorläufig abgenommen, nicht produktiv |
| Datensatz hand_platziert | AKTUELLE_HARDWARE | 85 Platzierungen, `verify` OK, Bericht `docs/m3/PK-11-abschlussbericht-2026-11-06.md`; Erkennung darauf NOT_RUN |
| Erkennung Dev und Probe, 85 hand platziert, Commit `c5bb6ff` | REPLAY | Feld korrekt 75 / 75 / 77 von 85 auf Bild 0 / 1 / 2, Automat 70; `SICHER` 1 / 0 / 0, Automat 1; 0 falsch `SICHER`; Entnahme 32 von 32, 0 falsche `LEER` (`.local/pk14/final-1/`, `docs/m3/PK-14-baseline-2026-11-06.md`). Baseline vorher 50 / 56 / 59 |
| Sicherheits-Sweep je 2.000 Einzeldarts, 650 Paare | SIMULIERT | Frischer Kontrollseed 88419026: 0 falsche Felder, 0 Fehler über Unsicherheit, 0 Paare `SICHER` |

Die Zuordnung DSHOW ↔ Kamera hat sich gegenüber dem 24.10. erneut geändert (damals 0 = S15, 2 = S16).

## Stand je Ebene
| Ebene | Inhalt |
|---|---|
| Historisch | M0, M1a abgenommen; M1b offen |
| Implementiert | X01-Kern, Persistenz, Backup, Server, TV-UI, Kamerabetrieb, Kalibrierung, Erkennung, Live-Worker, App-Anbindung; Live-Strecke nur mit Fakes geprüft |
| Getestet | SIMULIERT und REPLAY; 07.11.2026, Dell: Commit `c5bb6ff`: `vision` 2243 grün, 1 rot (`test_real_single_throws_are_not_flagged_wholesale_as_ambiguous`: 20 von 130 Kamerasichten `mehrdeutig` statt höchstens 10 %), 1 übersprungen; `app` 1049 grün, 4 übersprungen; Node UI 24 grün |
| Unabhängig geprüft | PK-01 bis PK-11, PK-11f, PK-14 mit Codex-FREIGABE, PK-05c, e, f mit Manager-Grenzen und begrenztem Abschlussreview |
| Nutzerabnahme | ADR-0005 bestätigt; MVP offen |
| Nicht nachgewiesen | automatisches Spiel am Board, Trefferquote bei echten Würfen, Latenz live, echte Bildquelle mit Hardware |
