# Aufgaben

Pakete gemäß `docs/PLAN.md` (E-66). Ältere Paketliste PK-01 … PK-19c mit Abschlussständen:
`docs/archiv/TASKS-bis-2026-11-22.md`. Status: `OFFEN`, `VORBEREITET`, `IMPL`, `REVIEW`, `FERTIG`, `BLOCKIERT`.

## Aktiv
- **Erweiterungen E1–E4 (E-161, Nutzerfreigabe 17.12.)**, eigenständig in dieser Reihenfolge; Bedienung per Handy, Piper, CAL-006,
  Live-Überlagerung bleiben zurückgestellt. Erledigte Altpakete unten (HW2/F3.11 abgeschlossen, Stand `PLAN.md`).
| ID | Ziel | Klasse | Abhängig | Status |
|---|---|---|---|---|
| E0 | `TASKS.md`/`STATUS.md` auf aktuellen Stand | Doku | – | FERTIG 17.12. |
| E1 | Feedback-/Fehlermeldefunktion: Knopf in der UI, Freitext + Art (Fehler/Wunsch), Kontext (Seite, Zeit, Spiel-ID), lokal als JSON Lines im Datenstamm, für den Manager auslesbar | Normal | – | FERTIG Merge `ab4847a` (Codex Sol medium `01a28500`, 95k; Manager-Fix `e378457` Revanche-IDs; Python 203, Firefox 53/2 Skip, Node 664). Auslesen: `python -m localdarts.server feedback [--json]` |
| E2 | In-/Out-Regel je Spieler/Team (Straight/Double/Master) zusätzlich zur globalen Regel; Checkout-Hinweise, Bots, Statistik, Setup, Unbeendbarkeit | Kritisch (Spielregeln) | E1 | FERTIG Merge `f1364a0` (E-163); Boardtest in HW5 |
| E3 | Erkennungsqualität messen (nur messen): Kennzahl Eingriffe je 100 Darts (REL-003), Auswertung nach Trefferklasse (DET-009), Draht-Grenzfälle 10/6, 10/15 vom 14.12. | Messung | – | FERTIG Merge `f35a4ed` (Codex `01a28508`, 59k; Manager-Fix WAL-Kopie `991b5d5`); Analyse `docs/analysen/erkennung-kennzahlen-2026-12.md`: 7 Feldkorrekturen in 454 Auto-Darts, alle ≤ 2,5 mm vom Draht, keine Erkennungsänderung nötig |
| E5 | Statistik Checkout-Chancen bei Nicht-Standard-Regeln: 170er-Grenze bei Master-/Straight-Out (Rest > 170 mit Finish), Double-/Master-In-Versuche vor dem Öffnen als Checkout-Versuch gezählt (vorbestehend, aus E2-Review) | Normal (Statistik aus Ereignissen) | – | OFFEN (nicht in E1–E4 enthalten) |
| E4 | Kalibrierversion im Match speichern (DATA-BASE-002) | Kritisch (Datenmodell) | – | FERTIG ohne Code: bereits umgesetzt (`CALIBRATION_BOUND`, `e1f4596`); Abdeckung war veraltet; Echtdaten 16/16 gebunden (E-162) |
| HW5 | Boardtest E1/E2 + Streuung vermessen (`docs/pakete/HW5-testsitzung.md`) | Hardware | Nutzer | FERTIG 30.12. (18/18 OK) |
| HW5-N1 | Straight Out: letzter Dart Single → 25 → Double → Triple → Bull (Rest 15 = S15) | Normal | – | FERTIG 30.12. (`e49163e`…) |
| HW5-N2 | Streuung: Zielfeld hell, übrige abgedunkelt statt Fadenkreuz | Normal | – | FERTIG 30.12. (`652c61a`, `77a6856`) |
| HW5-N3 | Streuung: Zielwechsel ~2,5 s groß anzeigen | Normal | – | FERTIG 30.12. (`99662ea`) |
| HW5-N4 | Auswertungsseite als Trainingshilfe; erst Entwurf, Nutzerfreigabe | Normal | – | FERTIG 31.12. (volle Suite offen) |
| HW5-N5 | Erkennungsfehler 30.12. analysieren (nur messen) → `docs/analysen/hw5-erkennung.md` | Messung | – | FERTIG 30.12. |
| HW5-N6 | Streuung: optionales Dartset-Merkmal je Messung, Auswertung danach filtern/vergleichen (Nutzer 30.12.) | Normal (Speicherung prüfen) | N4 | FERTIG 31.12. (volle Suite offen) |
| HW5-N8 | Streuung: Messungen im Profil einzeln auswählbar; Option „Ziele abwechseln“; Ideen-Brainstorming Terra/Luna | Normal | – | FERTIG 31.12. (volle Suite offen) |
| HW5-N7 | Abschlussbildschirm: Treffer-Heatmap auch außerhalb von X01 (z. B. Highscore); derzeit nur Zeiten (Nutzer 30.12.) | Normal | – | FERTIG 31.12. (volle Suite offen) |

## Abgeschlossen bzw. Altstand
| ID | Ziel | Klasse | Abhängig | Status |
|---|---|---|---|---|
| B0.3 | Ausgangswerte volle Suiten + Testliste | Normal | – | FERTIG (`.local/baseline-2026-11-22/`) |
| D1 | Aufnahme (`record`): Abbruch per Strg+C zwischen Bildzeile und Sitzungszähler → `verify` meldet unvollständig; selten (1 von 12 Läufen) | Normal (Datensatzwerkzeug; betrifft Rohaufnahmen → Codex-Review nachholen) | – | FERTIG `c51af92`, REVIEW ausstehend (ab 27.11.) |
| B0.4 | Replay-Referenz je Bildsatz (Captures 07./13./21.11., Datensätze), Vergleichswerkzeug; ersetzt „Replay-Adapter Bestätigungsexport“ | Normal | – | FERTIG (`.local/baseline-2026-11-22/replay-178929a/`) |
| B2.6 | Doku vereinheitlichen | Doku | – | IMPL |
| Abdeckung | Anforderungen v0.2/Pflichtenheft gegen Code → `docs/ANFORDERUNGEN-ABDECKUNG.md`, Phase-3-Pakete | Doku | – | IMPL |
| P1.1 | Dauerhafter Kamerabetrieb (E-68, `docs/pakete/P1.1-dauerbetrieb.md`) | Kritisch | P1.4 | FERTIG `9e177fe` (E-81, E-82; Codex Sol, Review 3 Opus) |
| P1.2 | Leer-Referenz nur nach Bestätigung (a) + Objektveto (b) (`docs/pakete/P1.2-bestaetigte-leerreferenz.md`, E-69) | Kritisch | P1.4 | a FERTIG `4f0d67f`; b1 FERTIG `bb6cbfb`; b2 FERTIG `e94d116` (inkl. G3); c FERTIG `af29822` (Kamerabilder bei Bestätigung, Standby-Feld, Standby-Ausfall in Statuszeile; E-85 Schreib-Thread) |
| P1.3 | Globale Helligkeitsänderung im Spiel (`docs/pakete/P1.3-helligkeit.md`) | Kritisch | P1.2 | wartet auf HW1-Aufnahmen A10–A13 (Replay-Messung der Häufigkeit; vorhandene Captures enthalten keine gezielten Lichtwechsel) |
| P1.4 | I1: LEER nach Worker-Neustart schließt keinen Durchgang (`docs/pakete/P1.4-i1-neustart-leer.md`) | Kritisch | – | VORBEREITET (Worker reproduziert, Spielseite per Code); FERTIG `e47b794` |
| B2.1 | Ungenutzte Erkennungsoptionen entfernen | Kritisch | B0.4 | ENTFÄLLT (E-72) |
| B2.2 | Ein Replay-/Auswertungswerkzeug; `pk10_*` entfernen | Normal | B0.4 | FERTIG (E-71: Replay-Werkzeuge bleiben getrennt; `da5e787`) |
| B2.3 | `dataset`/`evaluation` vom Live-Pfad trennen | Normal | – | ENTFÄLLT: Live-Worker lädt sie nicht (Messung `sys.modules` 23.11.); nur `cli.find_git_root` via `live_capture`, harmlos |
| B2.4 | Teststruktur nach Verhalten: 26 Runden-Dateien zusammenführen (App: `confirmation_browser_review2–7`→`test_confirmation_browser.py`, `confirmation_review2–7`→`test_confirmation_logic.py`, `storage_review1/2`, `server_review1`, `backup_review_2`, `annotations_review2`, `pk01_nachbesserung`; Vision: `pk16i_review1–4`, `pk16c_review1`, `detection_review1`, 7× `pk16k_band_*`); Nachweis: gleiche Testfunktionen (Namensabbildung) und gleiche Anzahl bestanden vor/nach; Marker `realdata` | Normal | B0.3 | TEIL FERTIG `23d1826`: 19 Nicht-Browser-Dateien zusammengeführt (Node-IDs 1843=1843, `def test_`/`assert`/`raises`/`parametrize` gleich, 1 doppelte zeichengleiche Fixture entfallen; Belege `.local/b24/`). B2.4b: 7 Browser-Runden → `test_confirmation_browser.py`, `test_calibration_review` → `test_calibration_validate` (Edge 47=47, Zählungen gleich). Offen: Marker `realdata` |
| B2.5 | Ein Backup-Weg, inkrementell (E-62) | Kritisch | – | INTEGRIERT mit F3.4 `d4f2e52` (lokal; inkrementell zurückgestellt, E-99) |
| S1 | Replay quadratisch (`GameState._rescore` je Event über alle Visits): 500 Matches à 155 Events → `list_matches` 52,8 s (SIMULIERT); Neuberechnung nur ab aktuellem Visit | Kritisch (Spielzustand) | Codex | FERTIG `f9029c1` (Review 2 FREIGABE ja; Bench 500×155 53,7 → 4,8 s SIMULIERT; Remove-Schleife im offenen Visit bleibt quadratisch, E-76 Nachtrag) |
| T1 | Speicherbedarf Tests: `vision/tests/test_reference_recapture.py` (5,9 GB) und `test_p12a_confirmed_reference.py` (5,4 GB) je Prozess (27.11., vorbestehend) → Ursache (Worker/Bilder je Test nicht freigegeben?) finden, ohne Prüfungen abzuschwächen; Ziel < 1,5 GB | Normal (Test) | Codex | FERTIG `a5e7089`: Referenzzyklus Testquelle↔Worker (Callbacks mit `worker.source`) + Bildhistorie im Teardown; Spitze 1,29 / 1,35 GB (Manager, PeakWorkingSet), 125/13 bestanden wie vorher |
| T2 | Wächter für hängende Bridge-Verarbeitung (Leserthread blockiert z. B. in `session.handle`): Erkennen, Spielzustand `UNBEKANNT`, Worker-Neustart (E-85, Review 4 P1.2c; vorbestehend) | Kritisch | Codex | FERTIG `4bdefb5` (E-86 + Nachträge 1–5; Export-Thread, Datenstamm-Sperre, injektive Dateinamen) |
| T3 | Nicht blockierende Protokollierung (z. B. `QueueHandler`): hängendes `stderr`/Log-Laufwerk darf weder Threads noch Prozessende blockieren (vorbestehend, aus T2-Review 4, E-86 Nachtrag 3) | Normal | Codex | FERTIG `71e4fa4`: `server/log_queue.py` (Queue 10 000, verwerfen+zählen, Listener-Stopp 0,9 s, sonst `os._exit`) |
| T4 | `vision/tools/autofreigabe_replay.py`: doppelte Berichte/Bestätigungen je Spiel (z. B. Altdatei + `h.<hash>.json`) laut ablehnen wie `pk16j_replay` statt nach Sortierung zu wählen (E-86 Nachtrag 5) | Normal | Codex | FERTIG `6d1dbda` (Bestand live501: 0 Duplikate in 14 Berichten / 7 Bestätigungen) |
| L1 | Bewegungs-/Ruheprüfung nur in Board-Umgebung; Diagnose bei Leerbild-Ablehnung; Licht-Hinweis (HW1-Befund) | Kritisch | Codex | INTEGRIERT `e6ce256` (E-90/E-92/E-93: nur Leerbildaufnahme, Spiel unverändert); HW2-Gegentest offen |
| T5 | Sauberes Beenden Server/Worker/HW1-Werkzeug per Strg+C bzw. Fenster schließen | Normal+ | Codex | INTEGRIERT `244ed2c` (E-94; 4 Reviews, Rest nach E-96 als Restrisiko); Strg+C am Dart-PC in HW2 |
| U1 | E-89: ein laufendes Spiel mit Warnung, Knopf Zur Startseite, Desktop-Verknüpfung statt Autostart | Normal+ | Codex | INTEGRIERT `4e6227d` (E-97, E-98; 3 Reviews) |
| HW1 | Hardware-Testsitzung mit Nutzer (Plan `docs/pakete/HW1-testsitzung.md`): Werkzeug `Start-HwSitzung.ps1` vorab (Codex), dann Sitzung A (Aufnahmen Licht/M1), B (Live-Nachweise P1.1/P1.2b/P1.2c), C (Autostart) | Normal (Werkzeug) / Hardware | Codex + Nutzer | Plan + Werkzeug FERTIG `11c428f`; Sitzung 29./30.11. nach Bereitschaftsmeldung |
| A1 | Leerbild-Automatik: M1-Replay-Simulation (Auto-Freigabe per Objektveto über alle Captures; Fehlannahmen, Fehlablehnungen, Zeit bis Freigabe, Randband 170–230 mm), Analyse `docs/analysen/leerbild-automatik.md` | Messung (REPLAY) | Codex | FERTIG `849eabc` (REPLAY: Daten reichen nicht; gezielte Aufnahmesitzung mit Nutzer nötig, siehe Analyse) |
| HW3-N | HW3-Nacharbeit (`docs/pakete/HW3-nacharbeit.md`): H2 Kalibrier-Fit live seriell → H3 Hinweis nach Neustart → H4 Bindung lösen → H1 Teilentnahme/Surround-Leerbild → U2/U3 Korrektur+Marker → U1/U4/U5/U6 Oberfläche; danach HW4 | Kritisch (H1–H3) / Normal (U) | Codex | FERTIG gemergt 06.12. (E-149, Claude-Subagenten); HW4 bestanden 11.12. (E-153; H1-Automatikversuch am Board nicht ausgelöst) |
| HW4-N | HW4-Nacharbeit: 1 Navigation/Anzeige, 2 Spieleinstellungen, 3 Leerbild-Restfall (> 170 mm) + Bridge-Test, 4 Turnierbaum/Löschen, 5 Bingo-Schwierigkeit, 6 Kalibrierung (Fortschritt, Vergleich, Raster, Drift), 7 Diagnosebilder 30 Tage, 8 Endabnahme, 9 Aufbewahrung nach E-159 (HW-Tests geschützt, sonst 7 Tage/2 GiB), 10 Turnier-UI (E-160) | Kritisch (3) / Normal | Codex | FERTIG 12.12. (E-154; 3 verworfen nach E-155, nur Tests; 7 nach E-157 mit Bestandsschutz; Arcade-Modi freigegeben; 9 Merge `a4d560f`, Review Sol high + Manager-Fix); volle Vision-Suite je Datei 4973/0 rot/11 Skip (E-158); Boardtest 12.12. unauffällig, `main` = `08382d7`; 10 Merge (Codex Sol medium, Manager-Diff) |

## Übernommen in Phase 3 (Fertigstellung)
- PK-18d Nachtrag: leeren Slot anklicken, Dart auf virtuellem Board setzen.
- PK-18h Testmodus: Bouncer kennzeichnen; Zähler „korrigiert“ nach späterem „Richtig“.
- PK-16b Folgepunkt: Meldungstexte nennen den Knopf „Nächster Spieler · manuell bestätigen“ noch „Weiter“.
- Weitere Pakete aus der Anforderungsabdeckung (folgt).

## Streuung vermessen (E-164, 28.12.2026)
Pakete: 1 Doku · 2a Modus (kritisch) · 2b Einrichtung/Zielmarke · 3 Rechenkern + Daten · 4 Auswertungsseite · 5 volle Suite + `docs/pakete/streuung-boardtest.md`.

## Zurückgestellt bis nach der MVP-Abnahme (nur messen, nicht ändern)
PK-16e (Gabel-/Schattenmasken), PK-16g (Lageausgleich vor Differenz, 3 `xfail`), PK-12 (Kalibrierung Ringkanten),
PK-16j-b, PK-11g (Umsteck-Pläne), PK-19b (Ringpuffer-Aufnahme), PK-17b–d (Autodarts, E-32).

## Geparkt
PK-18a Live-Sitzung (Branch `feature/pk18a-live-sitzung`, Tag `sicherung-2026-11-22-pk18a-r5`), ersetzt durch P1.1 (E-68).

## Zukünftige Erweiterungen (nicht eingeplant)
- ~~Feedback-/Fehlermeldefunktion~~ → E1. ~~In-/Out-Regel je Spieler~~ → E2 (E-161, 17.12.).
- Zurückgestellt (E-161): Bedienung per Handy/Heimnetz (SEC-003), natürlichere Stimme (Piper), manuelle Kalibrierpunkte (CAL-006), Live-Kamerabild mit Board-Überlagerung (UI-013).
- **Feedback-/Fehlermeldefunktion** (Nutzerwunsch 14.12.): In der Oberfläche Fehler oder Erweiterungswünsche eintragen; die
  Einträge werden lokal gespeichert und können vom Manager (Claude) ausgelesen werden, um sie umzusetzen. Umsetzung noch nicht
  festgelegt (Ort in der UI, Speicherformat, Ablauf); wird zu einem späteren Zeitpunkt geplant. Ausdrücklich jetzt nicht umsetzen.
- **In-/Out-Regel je Spieler als Handicap** (Nutzerwunsch 17.12.): Zusätzlich zum Startwert-Handicap einzelnen Spielern/Teams
  eine abweichende In-/Out-Regel (Straight/Double/Master) geben, z. B. erfahrener Spieler Double-Out, Anfänger Single-Out.
  Heute gelten `in_rule`/`out_rule` global je Spiel (`game/config.py`, `modes/x01.py`). Betrifft Spielregeln (kritisch: Tests
  zuerst, Review), Checkout-Hinweise, Bots, Statistik, Setup-UI und Unbeendbarkeitsprüfung je Spieler. Noch nicht eingeplant.
