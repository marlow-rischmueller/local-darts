# HW2 – Hardware-Testsitzung mit dem Nutzer (geplant Mi 02.12.2026 abends, E-110)

Ziel: ca. 1,5–2 h am Board. Abnahme der seit HW1 gebauten Funktionen auf echter Hardware und Live-Test 2 (Phase 4,
Kern-Akzeptanz) mit vorab eingefrorener Prüfmenge. Der Nutzer führt Handgriffe aus und notiert nur Abweichungen;
Messwerte entstehen aus Journal, Captures und Bestätigungsexport (Status `AKTUELLE_HARDWARE`, Auswertung danach `REPLAY`).
Teile sind einzeln abbrechbar; Reihenfolge nach Wichtigkeit.

## Vorbereitung (Manager, bis 02.12. nachmittags, ohne Hardware)
1. Hauptlinie vollständig grün: Vision-Suite mit Echtdaten, App-Suite, Node, alle Edge-Dateien seriell.
2. Auswertewerkzeug Latenz/Erkennungsquote aus Journal + Bestätigungsexport (`vision/tools/`, falls noch nicht vorhanden;
   Tests mit vorhandenen Live-Daten), Ausgabe je Dart: Bild-Zeitstempel → Buchung im Server.
3. Diese Checkliste als Druck-/Handyansicht (`.local/hw2/checkliste.html`) im Stil der Oberfläche.
4. Sicherung der aktuellen produktiven Kalibrierung prüfen (Kopie + SHA256 vorhanden, E-67), bevor Teil A sie ersetzen könnte.

## Vom Nutzer benötigt
- 3 Darts, ca. 2 h, Handy für die Mobil-Ansicht. Bereitschaftsmeldung „HW2 bereit“ – erst dann Kamerazugriff.
- Live-Server vorher beenden (Strg+C bzw. „Beenden“).

## Teil A – Geführte Kalibrierung, Echtlauf (ca. 15–20 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| A1 | Übersicht → System → Kalibrierung → „Neu kalibrieren“, Board leer bestätigen | geführte Aufnahme, Fortschritt sichtbar | F3.6b |
| A2 | Ergebnis abwarten | Ampel + Klartext, Werte innerhalb der Grenzen (E-104) oder klare Ablehnung | F3.6, U3c |
| A3 | Bei Erfolg: übernehmen; bei Zweifel: alte behalten | Version im Spiel sichtbar, alte Version bleibt wiederherstellbar | CAL-Versionierung |
| A4 | 6 Kontrollwürfe (2× S20, 2× T20, 1× D16, 1× Bull) im Testmodus | korrekt gebucht | Kalibrierqualität |

## Teil B – Live-Test 2 im Testmodus (ca. 45–60 min, Prüfmenge eingefroren)
Testmodus an (Menü → Service → Testmodus/Bestätigung): jeder Dart wird nach dem Durchgang bestätigt oder korrigiert = Ground
Truth. Captures werden im Testmodus immer gespeichert (E-109).

**Prüfmenge (vor der Sitzung eingefroren, nicht nachträglich ändern):** 20 Durchgänge à 3 Darts = 60 Darts, 501 Double Out,
2 Spieler im Wechsel (Nutzer wirft für beide). Zielvorgaben je Durchgang gemischt: Singles (20), Triples (15), Doubles (10),
Bull/Outer Bull (5), bewusst nah am Draht (5), außerhalb Doppelring/Surround (3), Abpraller/Bouncer falls er auftritt (frei).
Die konkrete Zielfolge steht in `.local/hw2/pruefmenge.json` (vom Manager vorab erzeugt, SHA256 im Bericht).

| # | Handlung | Erwartet | Misst |
|---|---|---|---|
| B1 | Start per Desktop-Verknüpfung, Übersicht, „Neues Spiel“ X01 | Leerbild-Bestätigung mit drei Bildern | P1.2c, U3a |
| B2 | Prüfmenge werfen, je Durchgang bestätigen/korrigieren, Darts ziehen | Buchung, Durchgang schließt bei leerem Board | Erkennungsquote, Fehlbuchungen |
| B3 | Während B2 nichts weiter tun | Statuszeile in Klartext, kein falsches „sicher“ | Latenz Bild → Anzeige |
| B4 | Nach Durchgang 10: Raumlicht aus/an | keine Fehlbuchung; ggf. Sperre mit Hinweis | Licht (E-91) |
| B5 | Nach Durchgang 15: Erkennungsprozess im Taskmanager beenden | Neustart, Leerbild nötig, kein Dart verloren/doppelt | P1.1 |
| B6 | Mobil-Ansicht parallel öffnen und eine Korrektur dort ausführen | synchron auf TV und Handy | UI-001 |

## Teil C – Neue Funktionen kurz (ca. 20–25 min, Ergänzung C7–C10 vom 01.12.; Prüfmenge Teil B unverändert)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| C1 | Count Up, 2 Spieler, 3 Runden | Summe/Runde statt Rest, Sieger bzw. Unentschieden | F3.10a |
| C2 | Weitere fertige Trainingsmodi (falls bis dahin integriert) je 1 kurzes Spiel | Regeln wie Regelblatt | F3.10b |
| C3 | Teams 2×2 X01, 2 Durchgänge | Reihenfolge je Team | F3.2b |
| C4 | Service → Diagnoseaufnahmen-Schalter, Kameras (Aussetzer, CPU/RAM) | sinnvolle Werte | F3.5 |
| C5 | Sicherungen: Sicherung jetzt anlegen | Erfolg, Liste aktualisiert | F3.4 |
| C7 | Handy: Spielstart und Profilstatistik öffnen | Knöpfe gut treffbar (≥ 44 px), nichts verdeckt | F3.8d |
| C8 | Ausbullen vor X01, dann Turnier 4 Gäste X01 301 nur Halbfinale 1 spielen | Startreihenfolge übernommen, Turnierbaum aktualisiert | F3.10f/g |
| C9 | Profil → Statistik (Zeitraum, Modus), Ziel setzen | Werte plausibel, Ziel sichtbar | F3.10h |
| C10 | Monster Hunt 1 Runde mit Kamera | Treffer an echter Position, Monsteranzeige passt | F3.10i1 |
| C6 | Übersicht → „Beenden“ (zuletzt) | Server und Erkennung enden, Seite meldet „beendet“ | U3a |

## Teil D – Autostart und Update (ca. 10–15 min)
| # | Handlung | Erwartet |
|---|---|---|
| D1 | `tools\Install-Autostart.ps1` | Eintrag angelegt |
| D2 | Abmelden/anmelden | Server startet, Browser öffnet Übersicht |
| D3 | `tools\Update-LocalDarts.ps1` mit Rücksetzen (Anleitung im Skript) | Update und Rollback funktionieren, Daten unverändert |

## Optional – Dauerbetrieb (unbeaufsichtigt, danach)
System läuft mit leerem Board im Standby über Nacht weiter; am Morgen kurzer Blick: Status ok, CPU/RAM stabil (F3.5-Werte),
keine Fehler im Log. Misst REL-001/PERF-004.

## Danach (Manager, ohne Nutzer)
- Auswertung: Erkennungsquote (automatisch korrekt / korrigiert / fehlend / Fehlbuchung), Latenz (Median, 95. Perzentil),
  Verhalten bei Licht und Worker-Neustart → Bericht im Stil der Oberfläche; Status in `STATUS.md` (`AKTUELLE_HARDWARE`).
- Fehler werden Pakete; Rohaufnahmen und bestätigte Ground Truth nie ändern; Pfade und SHA256 im Bericht.
