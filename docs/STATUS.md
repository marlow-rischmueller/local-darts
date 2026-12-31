# Status

Nur der aktuelle Stand. Frühere Stände: `docs/archiv/STATUS-bis-2026-11-22.md`. Ältere Abschnitte unten sind historisch.

## 30.12.2026 spät – zweite Streuungsmessung (AKTUELLE_HARDWARE)
- Partie `2ee125b8` (T20/Bull/T19 je 51, 152 gewertet, 1 korrigiert), silbernes Barrel, kurzer Schaft, neue Flights; Diagnosebilder
  an, Aufnahmen geschützt. Streuung 28×33 mm (erste Messung `6881eea3`: 31×37 mm). Server regulär beendet, DB integrity ok.

## 30.12.2026 – HW5 bestanden (AKTUELLE_HARDWARE)
- Checkliste 18/18 OK (E1/E2, „Streuung vermessen“), Kalibrierung `2026-12-12_184346`, 3 Kameras ohne Aussetzer; Aufnahmen
  geschützt `captures\2026-12-30T202527-140694Z-…`. Server regulär beendet, DB integrity ok.
- Befunde: N1 Checkout Straight Out, N2 Zielfeld statt Fadenkreuz, N3 Zielwechsel groß, N4 Auswertungsseite als Trainingshilfe,
  N5 Erkennung eng steckender Darts (Vermessung D5→S5, S5→S20; laut Nutzer beides echte Fehler). X01: eine Korrektur S16→S8.
  Analyse `analysen/hw5-erkennung.md` (keine Bilder je Dart, Diagnosebilder waren aus). Modus bleibt „Vorschau“ bis N4 abgenommen.

## 30.12.2026 – HW5 vorbereitet
- Boardtest E1/E2 + „Streuung vermessen“: `docs/pakete/HW5-testsitzung.md`, NOT_RUN. Gezielte Tests 183 + Node 679 grün (SIMULIERT).

## 29.12.2026 – Streuung vermessen (E-164)
- Modus „Streuung vermessen“ (Vorschau) mit Auswertung und Zielkarte auf `feature/mvp-auto-x01`; nicht in `main`, kein Push.
- Tests (SIMULIERT/REPLAY): Vision 4990/0 rot, Node 679/0; App 173 Dateien je Datei, lastbedingt rote Dateien bei freier CPU einzeln grün wiederholt.
- Offen: Boardtest `docs/pakete/streuung-boardtest.md` durch den Nutzer (NOT_RUN).

## 17.12.2026 – Aktueller Stand
- Phasen 0–3 aus `PLAN.md` abgeschlossen (F3.1–F3.13, U2, U3, HW3-N, HW4-N 1–10). `main` = `origin/main` mit HW4-N 10 (`937d4ad`) + Doku.
- **Hardware:** HW4 11.12. bestanden (114 Darts automatisch, 0 Feldkorrekturen, 0 Kameraausfälle, AKTUELLE_HARDWARE); Boardtests HW4-N
  12.12. und HW4-N 10 14.12. bestanden (14.12.: 2 Korrekturen am Draht von Feld 10, Grenze zu 6 bzw. 15). Aktive Kalibrierung `2026-12-12_184346`.
- **E1–E4 fertig** (E-161–E-163) auf `feature/mvp-auto-x01` (Code `9871e96`): Feedback (E1), In-/Out je Spieler (E2), Erkennungskennzahlen
  (E3, `docs/analysen/erkennung-kennzahlen-2026-12.md`), Kalibrierversion im Match (E4, vorhanden). Noch nicht in `main`; Boardtest
  `docs/pakete/E-boardtest.md` offen (NOT_RUN). Folgepaket E5 (Statistik bei Nicht-Standard-Regeln) offen.
- **Tests zuletzt** (17.12., Code `9871e96`, SIMULIERT/REPLAY, volle Suite je Datei, `.local/verify-e1e4/`): Vision 89 Dateien 4990/0 rot/
  11 Skip; App 170 Dateien 3840/0 rot/7 Skip (inkl. Firefox-Browsertests); Node 666/0.
- **Bekannte Restrisiken:** Leerbild-Restfall > 170 mm (E-155, nur Tests); H1-Automatikversuch am Board nie ausgelöst; Wettlauf Prüfung→Löschung
  bei der Aufbewahrung (HW4-N 7); zwei Touch-Fälle nur simuliert.
- **Nächste Schritte:** Boardtest E1/E2 durch Nutzer, danach Merge nach `main` nur mit Freigabe; E5 nach Beauftragung.

## 22.11.2026 – Bereinigung und Fertigstellung gestartet (E-66)
- **Integrationsbranch:** `feature/mvp-auto-x01`. Letzter Code-Stand vor der Bereinigung: PK-18g (`b23296f`); seither
  Doku, Skript-Pfade (Kalibrierung, E-67) und Git-Bereinigung.
- **Erkennung, zuletzt gemessen** (Live-Test 1, 21.11., AKTUELLE_HARDWARE, Code `01eb114`): 105 bestätigte Würfe,
  101 Feld richtig, 4 korrigiert, 0 übersehen, 0 Phantom, 0 falsch `SICHER` (`docs/m3/PK-19-livetest-1-ergebnis.md`).
- **Tests, Ausgangsmessung B0.3** (22./23.11., Code `178929a`, SIMULIERT/REPLAY, `.local/baseline-2026-11-22/`):
  Vision 83 Dateien 4 671 bestanden, 3 Skip, 4 erwartete `xfail`, **1 Fehlschlag** (`test_live.py::
  test_user_interrupt_during_api_recording_closes_cleanly`, danach 10/10 + Datei grün → nicht deterministisch); Safety-Sweep
  94 + 1 Skip (10:42 min); App 1 791 bestanden/4 Skip (12:13 min); Node 364/364. JUnit je Datei als Testliste.
- **Replay-Referenz B0.4** (23.11., Code `04184c7`, REPLAY, `.local/baseline-2026-11-22/replay-178929a/`): 443 Darts aus
  allen Captures (07./12./13./21.11.); bestätigt Feld 19/25 + 17/18 + 35/35 richtig, **0 falsch SICHER**; 314 Abweichungen
  zum Live-Ergebnis (bekannte Grenze des Standbild-Replays, `docs/m3/PK-16j-replay-werkzeug.md`). Vergleich künftiger
  Stände: `pk16j_replay.py compare <referenz> <neu>`; maßgeblich ist Gleichheit je Dart, nicht die Live-Trefferquote.
- **Bekannte Defekte:** Leerbild mit Hand angenommen (B5 → P1.2), Start-Sperre durch Weißabgleich (P1.3), Kamera-Neustart
  bei Spielwechsel (P1.1), I1 (P1.4, aus Analyse, noch nicht auf Hauptlinie reproduziert).
- **Blocker:** Codex-Wochenlimit bis 27.11.2026 12:21; Hardwaretests nur nach Bereitschaftsmeldung.

## Stand je Ebene
| Ebene | Inhalt |
|---|---|
| Implementiert | X01-Kern mit Korrektur/Legs/Sets/In-Out, Ereignisspeicher, Backup/Restore, Server, TV-UI (Hoch/Quer), Kamerabetrieb, Kalibrierung, Erkennung mit Entnahme, Live-Worker/Bridge, Bestätigungsmodus, Checkout-Vorschläge |
| Unabhängig geprüft | alle integrierten Pakete bis PK-18g (Reviews `docs/reviews/`, `.local/reviews/`) |
| Am Board nachgewiesen | Live-Test 1 (21.11.): vollständige Spiele mit automatischer Erkennung, Entnahme, Korrektur |
| Nicht nachgewiesen | Kern-Akzeptanzfälle (NOT_RUN), Funktionen der Phase 3, Dauerbetrieb über Spielwechsel |

## Verifikation 23.11.2026 (Stand `a247132`/`6cc5c0f`, `.local/verify-a247132/`)
- App-Suite allein: 1835 bestanden, 4 Skip, 2 rot (`test_ui_flows.py`, Testproxy nach F3.1a) → korrigiert `6cc5c0f`,
  Datei danach 15/15. Node 413/413. Vision allein mit Echtdaten: 4677 bestanden, 3 Skip, 4 xfail, 0 rot.
- Neu seit B0.3: F3.3 Statistik, F3.7a Autostart (Werkzeug), F3.8a Tastatur, F3.1a Nachtrag, F3.5a Kameraanzeige,
  B2.4 Testzusammenführung, D1. Erkennung unverändert (Replay-Vergleich nicht nötig).

## Vergleichspunkt 23.11.2026 (E-77, Code `bfebe23` = `2b500da`, SIMULIERT/REPLAY, `.local/verify-bfebe23/`)
- Vision allein mit Echtdaten: **4677 bestanden, 3 Skip, 4 xfail, 0 rot** (55 min; JUnit `vision.xml`).
- App allein: **1915 bestanden, 4 Skip, 1 rot** = Flake `test_camera_status_browser.py::test_collapsed_camera_panel_
  does_not_shift_layout_when_cameras_change` (Einzelläufe ~1/4–1/2 rot; erste Karte kompakt 37 px vs. normal 58 px,
  F3.8b-Kompaktansicht zeitabhängig) → in Bearbeitung. Skips: 4 × DB-Symlink unter Windows (`test_backup.py`).
- Node: **433/433**.
- Bekannte xfail (4, Vision): bestehende dokumentierte Erkennungsgrenzen (u. a. Lagesprung ≥ 0,7 px, PK-16g).
- D1: `test_recorder.py` 26/26, früherer Fehlfall in `test_live.py` 5/5 grün.

## Phase 1 Fortschritt
- P1.4 integriert (`e47b794`, E-78, drei Opus-Reviews, drittes Freigabe): geschützter Durchgang nach Worker-Neustart oder
  Leerbild mit Treffern ist vollständig manuell bis „Weiter“; Hinweis im Status.
- P1.2a integriert (`4f0d67f`, Opus-Review + Nachbesserung 1, Manager-Diff): Leer-Referenz nach Start/Neustart erst nach
  Nutzerbestätigung („Leerbild neu aufnehmen“), Einregelzeit 8 s ab erstem Bildsatz (E-79). Nach Merge einzeln grün:
  Vision p12a 13, live_worker 57, reference_recapture 125, pk19c 18, live 69; App confirm 2, restart_guard 13, live_bridge
  70, reference_recapture 73, server_api 111, pk16k 36; Node 437.
- P1.2b Schritt 1 integriert (`bb6cbfb`, Opus-Review Freigabe, E-80): reine Funktion `detection/object_veto.py`,
  Messwerkzeug `vision/tools/veto_measure.py`; noch nicht im Live-Betrieb angebunden (Schritt 2).
- P1.1 integriert (`9e177fe`, Codex Sol high, Reviews: 2 Codex vom Inhaltsfilter abgebrochen nach Befunden E-81/E-82,
  Review 3 Opus Freigabe nach Testfix): ein Worker über Spielwechsel/Testende (`rearm`/`standby`), Referenz nach
  `rearm` immer unbestätigt (E-81), Bestätigung an Live-Anlauf gebunden (E-82). Gesamtprüfung `9e177fe` (SIMULIERT/
  REPLAY, dateiweise, `.local/verify-9e177fe/`): Vision 4719/3 Skip/4 xfail, App 1942/4 Skip, Node 440, 0 rot.
  Hardware-/Langzeitnachweis NOT_RUN.
- P1.2b Schritt 2 integriert (`e94d116`, Codex Sol high, 4 Reviews, E-83/E-84): jede Leerbildaufnahme wird per Objektveto
- P1.2c integriert (`af29822`, Codex Sol high, 4 Reviews + Nachreview FREIGABE, E-85): Leerbild-Bestätigung zeigt bis zu drei Kamerabilder (320 px, nur Speicher, `GET /api/live/snapshot`, 2-s-Polling), `standby` als Feld, Kameraausfall im Standby in der Statuszeile; Worker-Ausgabe über einen Schreib-Thread (begrenzte Warteschlange, fail-closed Exitcode 4). Snapshot ~66 KB JSONL SIMULIERT. Hardware NOT_RUN. Offen: T2 Bridge-Wächter (vorbestehend).
  gegen K geprüft (Hilfsthread, fail-closed), Austausch nur über ein Schlusstor (autorisierender Satz nach Veto/Archiv,
  Kamerabilder ≤ `max_frame_gap_s` alt, Vollbild leer); G3: nach Worker-Neustart wartet die Bridge auf neues LEER.
  Gemessen (SIMULIERT) Aufnahme bis Erfolg 7,1–7,5 s, REPLAY 4,2 s; Frist 12 s. Lichtwechsel-Robustheit NOT_RUN.

## Vergleichspunkt 27.11.2026 (Code `bb6cbfb` = `dfbd0c8` + P1.2b, SIMULIERT/REPLAY, `.local/verify-dfbd0c8/`)
Jede Testdatei in eigenem Prozess, seriell (Speicherschutz; freier RAM ≥ 10 GB), 09:57–11:07, Summen aus JUnit je Datei.
- Vision mit Echtdaten (74 Dateien inkl. Safety-Sweep): **4704 bestanden, 3 Skip, 4 xfail, 0 rot**.
- App (60 Dateien, davon 2 Hilfsdateien ohne Tests): **1932 bestanden, 4 Skip, 1 rot** = Timing-Flake
  `test_keyboard_entry_browser.py::test_single_digit_sends_immediately_and_multiplier_resets` (Datei danach 5/5 grün,
  `keyboard-wdh.txt`). Node **437/437**.
- Vorlauf `42a7d6b` (26.11.): Vision vollständig, 4 rot in `test_pk16j_replay.py` durch `git rev-parse` Exit `0xC0000142`
  (Prozessstart bei Speichermangel), einzeln 56/56 grün; App abgebrochen (Speicherschutz) → durch diesen Lauf ersetzt.
| T2 Export-Entkopplung (E-86) | FERTIG `4bdefb5` | App 1977 bestanden / 0 fehlgeschlagen / 4 Skip, Node 463/0 (`.local/verify-4bdefb5/`, SIMULIERT/Tests); Hardware NOT_RUN |
| S1 Replay linear (E-76) | FERTIG `f9029c1` | App 2008 bestanden/3 rot (T3-Testregression `test_live_supervisor`, behoben `3977823`, 22/22)/4 Skip, Node 463/0 (`.local/verify-s1/`); Orakel mit Kopie der echten DB grün; Bench SIMULIERT |

## HW2 02.12.2026 (Code `e268d53`, Kalibrierung `2026-12-02_172728`, AKTUELLE_HARDWARE; Auswertung REPLAY)
- Bericht `.local/hw2/auswertung-2026-12-02/auswertung.{html,json}` (Match `0722b408…`, Prüfmenge SHA `69a017cc…`, Quellen unverändert, Inventar-SHA `60f3d9d3…`).
- 66 Darts (60 Prüfmenge grob gezielt + 6 Extra/B5): 62 automatisch korrekt (93,9 %), 2 korrigiert (1 Draht, 1 außerhalb), 2 fehlend nachgetragen
  (B5-Restart, still verworfen), **0 Fehlbuchungen**. S/T/D/Bull je 100 % automatisch korrekt. Latenz Bild → Buchung Median 654 ms, p95 682 ms, max 708 ms (n=64).
- Qualitätsanzeige: 73 von 75 Erkennungen `UNSICHER`, 2 `SICHER` (capture.json beider Läufe) → Befund „unsicher“-Logik zu streng.
- Kalibrierung A: RMS Fit 0,55–0,68 mm, CV 0,70–0,76 mm, ~22 s. Licht (B4) bestanden. Worker-Neustart (B5) teilweise: kein Verlust/Doppel, aber stille Sperre ohne Hinweis.
